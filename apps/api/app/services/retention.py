"""Customer contact preferences, in-store follow-up drafts and retention hints (P3).

No outbound messaging: follow-ups are in-store drafts only and must be confirmed by staff.
"""
from datetime import date, timedelta, timezone
from hashlib import sha256
from sqlalchemy import select
from app.db.models import Event, FollowUpTask, Person
from app.services import booking, customer_profile, role_mapping

ZONE = timezone(timedelta(hours=8))
KINDS = ('care', 'recall', 'manual')
STATUSES = ('draft', 'confirmed', 'ignored', 'cancelled')
SUGGESTIONS = {
    'churn': '较长时间未到店，可人工电话或到店关怀，勿自动营销',
    'risk': '一段时间未到店，可安排人工回访了解需求',
    'watch': '可关注近期护理与复约安排，按许可人工跟进',
}


def _key(value):
    text = (value or '').strip()
    return text or None


def _bad(code, message, status=422):
    booking.fail(code, message, status)


def _customer(s, actor, cid):
    person = s.get(Person, cid)
    if not person or person.store != actor.store or person.role != 'customer':
        _bad('INVALID_CUSTOMER', '顾客不存在或不属于本店', 422)
    return person


def _derived_id(prefix, store, key):
    if key:
        return f'{prefix}-{sha256((store + "|" + key).encode("utf-8")).hexdigest()[:24]}'
    return f'{prefix}-{booking.uid()[:24]}'


def _followup_view(row):
    data = row.data or {}
    return {'id': row.id, 'store': row.store, 'customer': row.customer,
            'customerName': data.get('customerName'), 'kind': row.kind, 'status': row.status,
            'dueDate': row.due_date, 'summary': data.get('summary'), 'note': data.get('note'),
            'revision': row.revision, 'createdAt': row.created_at.isoformat() if row.created_at else None,
            'confirmedAt': data.get('confirmedAt'), 'cancelledAt': data.get('cancelledAt'),
            'outcome': data.get('outcome'), 'resultNote': data.get('resultNote'),
            'nextAppointment': data.get('nextAppointment')}


def update_prefs(s, actor, cid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'customer.manage')
    person = _customer(s, actor, cid)
    before = customer_profile.prefs_view(person)
    prefs = dict((person.data or {}).get('contactPrefs') or {})
    denied = prefs.get('denied', False) if body.get('denied') is None else bool(body['denied'])
    allow = prefs.get('allowMarketing', False) if body.get('allowMarketing') is None else bool(body['allowMarketing'])
    if denied:
        if body.get('allowMarketing') is True:
            _bad('INVALID_PREFS', '顾客已登记拒联，不能开启营销许可')
        allow = False
        if not prefs.get('denied'):
            prefs['deniedAt'] = booking.now().isoformat()
        prefs['denied'] = True
    else:
        prefs['denied'] = False
        if body.get('denied') is False:
            prefs['deniedAt'] = None
    if body.get('manualTakeover') is not None:
        prefs['manualTakeover'] = bool(body['manualTakeover'])
    if body.get('note') is not None:
        prefs['note'] = body['note']
    prefs['allowMarketing'] = allow
    person.data = {**(person.data or {}), 'contactPrefs': prefs}
    s.flush()
    after = customer_profile.prefs_view(person)
    s.add(Event(id=booking.uid(), actor=actor.id, kind='customer.prefs.updated', store=actor.store,
                data={'customer': person.id, 'before': before, 'after': after}))
    return {'customer': person.id, 'contactPrefs': after}


def create_followup(s, actor, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'customer.manage')
    person = _customer(s, actor, body['customer'])
    kind = body.get('kind') or 'manual'
    if kind not in KINDS:
        _bad('INVALID_FOLLOWUP', '随访类型无效')
    due = body.get('dueDate')
    if due is not None:
        try:
            parsed = date.fromisoformat(due)
        except ValueError:
            _bad('INVALID_FOLLOWUP', '计划日期格式应为 YYYY-MM-DD')
        if parsed < booking.now().astimezone(ZONE).date():
            _bad('INVALID_FOLLOWUP', '计划日期不能早于今天')
    summary = (body.get('summary') or '').strip()
    if not summary:
        _bad('INVALID_FOLLOWUP', '随访内容不能为空')
    prefs = customer_profile.prefs_view(person)
    if prefs['denied']:
        _bad('CONTACT_DENIED', '顾客已登记拒联，不能生成随访草稿', 409)
    key = _key(body.get('requestKey'))
    fid = _derived_id('FU', actor.store, key) if key else None
    if fid:
        existing = s.get(FollowUpTask, fid)
        if existing:
            return _followup_view(existing)
    candidates = list(s.scalars(select(FollowUpTask).where(
        FollowUpTask.store == actor.store, FollowUpTask.customer == person.id,
        FollowUpTask.kind == kind, FollowUpTask.due_date == due, FollowUpTask.status == 'draft')))
    for row in candidates:
        if (row.data or {}).get('summary') == summary:
            return _followup_view(row)
    row = FollowUpTask(id=fid or _derived_id('FU', actor.store, None), store=actor.store, customer=person.id,
                       kind=kind, status='draft', due_date=due, revision=1,
                       data={'summary': summary, 'note': body.get('note'), 'operator': actor.id,
                             'requestKey': key, 'customerName': person.name},
                       created_at=booking.now())
    s.add(row)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='followup.created', store=actor.store,
                data={'followup': row.id, 'customer': person.id, 'kind': kind, 'dueDate': due}))
    return _followup_view(row)


def list_followups(s, actor, status=None, customer=None):
    role_mapping.require_permission(s, actor, 'retention.view')
    if status is not None and status not in STATUSES:
        _bad('INVALID_FOLLOWUP', '状态只能是 draft / confirmed / ignored / cancelled', 422)
    query = select(FollowUpTask).where(FollowUpTask.store == actor.store)
    if status:
        query = query.where(FollowUpTask.status == status)
    if customer:
        query = query.where(FollowUpTask.customer == customer)
    rows = s.scalars(query.order_by(FollowUpTask.created_at.desc(), FollowUpTask.id.desc()).limit(200))
    return [_followup_view(r) for r in rows]


def confirm_followup(s, actor, fid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'customer.manage')
    row = s.get(FollowUpTask, fid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '随访记录不存在', 404)
    if row.status == 'confirmed':
        return _followup_view(row)
    if row.status in ('cancelled', 'ignored'):
        _bad('INVALID_STATE', '随访记录已关闭，不能确认', 409)
    person = s.get(Person, row.customer)
    if not person or person.store != actor.store or person.role != 'customer':
        _bad('INVALID_CUSTOMER', '顾客不存在或不属于本店', 422)
    if customer_profile.prefs_view(person)['denied']:
        _bad('CONTACT_DENIED', '顾客已登记拒联，不能确认随访', 409)
    row.status = 'confirmed'
    row.revision += 1
    data = dict(row.data or {})
    data.update({'confirmedAt': booking.now().isoformat(), 'confirmedBy': actor.id, 'confirmNote': body.get('note')})
    row.data = data
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='followup.confirmed', store=actor.store,
                data={'followup': row.id, 'revision': row.revision}))
    return _followup_view(row)


def cancel_followup(s, actor, fid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'customer.manage')
    row = s.get(FollowUpTask, fid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '随访记录不存在', 404)
    if row.status == 'cancelled':
        return _followup_view(row)
    row.status = 'cancelled'
    row.revision += 1
    data = dict(row.data or {})
    data.update({'cancelledAt': booking.now().isoformat(), 'cancelledBy': actor.id, 'cancelNote': body.get('note')})
    row.data = data
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='followup.cancelled', store=actor.store,
                data={'followup': row.id, 'revision': row.revision}))
    return _followup_view(row)


def risks(s, actor):
    role_mapping.require_permission(s, actor, 'retention.view')
    today = booking.now().astimezone(ZONE).date()
    rows = s.scalars(select(Person).where(Person.store == actor.store, Person.role == 'customer',
                                          Person.active.is_(True)).order_by(Person.id))
    out = []
    counts = {'watch': 0, 'risk': 0, 'churn': 0, 'ok': 0, 'none': 0}
    for person in rows:
        last = customer_profile.last_visit(s, person)
        level, days = customer_profile.risk_of(last, today)
        counts[level] = counts.get(level, 0) + 1
        if level == 'none':
            continue
        prefs = customer_profile.prefs_view(person)
        out.append({'customer': person.id, 'name': person.name,
                    'lastVisitDate': last.isoformat() if last else None,
                    'daysSinceLastVisit': days, 'riskLevel': level, 'denied': prefs['denied'],
                    'allowMarketing': prefs['allowMarketing'], 'manualTakeover': prefs['manualTakeover']})
    out.sort(key=lambda x: (-(x['daysSinceLastVisit'] or 0), x['customer']))
    return {'date': today.isoformat(),
            'thresholds': {'watchDays': customer_profile.WATCH_DAYS,
                           'riskDays': customer_profile.RISK_DAYS,
                           'churnDays': customer_profile.CHURN_DAYS},
            'counts': counts, 'customers': out,
            'notice': '仅按规则分层提示，不自动营销、不自动外发；联系前请核对联系许可与拒联登记。'}


def suggestions(s, actor):
    data = risks(s, actor)
    items = []
    for entry in data['customers']:
        level = entry['riskLevel']
        if level not in SUGGESTIONS:
            continue
        if entry['denied']:
            action = '顾客已登记拒联：仅保留人工回访记录，不发起营销联系'
        elif entry['manualTakeover']:
            action = '人工接管中：仅由人工跟进，不自动生成随访草稿'
        else:
            action = SUGGESTIONS[level]
        items.append({'customer': entry['customer'], 'name': entry['name'], 'riskLevel': level,
                      'daysSinceLastVisit': entry['daysSinceLastVisit'], 'suggestion': action,
                      'canAutoDraft': not entry['denied'] and not entry['manualTakeover']})
    return {'date': data['date'], 'suggestions': items,
            'notice': '仅提示，不自动营销、不自动外发；生成随访草稿需人工操作且顾客未登记拒联。'}
