"""Store-scoped collaboration. Store locks serialize writes with booking and settlement."""
from datetime import date, datetime, time, timedelta
from hashlib import sha256
import json

from sqlalchemy import and_, func, or_, select

from app.db.models import (
    AgentProfile, Appointment, Event, LedgerOrder, LedgerPayment, LedgerRefund,
    Person, Store, Workflow, WorkflowRun,
)
from app.db.operations import OperationRecord as Record
from app.services import booking, role_mapping
from app.services.analytics import ZONE
from app.services.booking import fail

HANDOVER = ('核对项目与时长', '准备本次护理用品', '当面确认护理偏好', '复核离店时间')
WORK = {
    'escalate_human': '转人工核对', 'send_followup_draft': '检查回访草稿',
    'reply_customer': '核对回复内容', 'record_publish': '检查发布记录',
    'create_appointment_draft': '核对预约需求',
}
ACTIVE = ('scheduled', 'arrived', 'in_service')
REQUESTS = ('team.leave', 'team.swap')
KINDS = (*REQUESTS, 'team.dispatch', 'team.handover', 'team.workflow', 'team.assignment', 'team.commission')


def _key(*values):
    return sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def _manager(s, p):
    # Legacy manager accounts without a mapping or any delegation include read-only users.
    return (p.role == 'manager' and role_mapping.role_code(p) == 'store_manager'
            and (p.role_code is not None or p.can_manage_access or p.can_book)
            and role_mapping.has_permission(p, 'masterdata.manage', s))


def _actor(s, actor, role=None, *, lock=True):
    if lock:
        booking.lock_store(s, actor)
    p = booking.current_actor(s, actor)
    role_mapping.require_permission(s, p, 'schedule.view')
    role_mapping.require_permission(s, p, 'appointment.view')
    if (role and p.role != role) or (p.role != 'staff' and not _manager(s, p)):
        fail('FORBIDDEN', '仅本店店长或当班员工可以处理', 403)
    return p


def _admin(s, p):
    return (p.role == 'manager' and p.can_manage_access
            and role_mapping.has_permission(p, 'access.manage', s)
            and role_mapping.has_permission(p, 'analytics.view', s)
            and role_mapping.has_permission(p, 'analytics.manage', s))


def _staff(s, store, pid):
    p = s.scalar(select(Person).where(Person.store == store, Person.id == pid,
                                      Person.role == 'staff', Person.active.is_(True)).with_for_update())
    if not p:
        fail('NOT_FOUND', '本店没有该在岗员工', 404)
    return p


def _event(s, p, kind, **data):
    s.add(Event(id=booking.uid(), store=p.store, kind=kind, actor=p.id, data=data))


def _summary(row):
    return {'id': row.id, 'version': row.version, 'status': row.status}


def _new(s, p, kind, subject, data, *, status='pending', rid=None, version=1):
    stamp = booking.now()
    row = Record(id=rid or booking.uid(), store=p.store, actor=p.id, kind=kind, subject=subject,
                 status=status, version=version, data=data, created_at=stamp, updated_at=stamp)
    s.add(row)
    _event(s, p, kind + '.created', record=row.id, status=status)
    s.flush()
    return _summary(row)


def _update(s, p, row, status, **data):
    row.status = status
    row.version += 1
    row.updated_at = booking.now()
    row.data = {**row.data, **data}
    _event(s, p, row.kind + '.' + status, record=row.id, version=row.version)
    s.flush()
    return _summary(row)


def _grants(p):
    value = p.data.get('briefReadStores', [])
    return {i for i in value if isinstance(i, str) and i} if isinstance(value, list) else set()


def _branches(s, p):
    if not _admin(s, p):
        return {}
    home = s.get(Store, p.store)
    return {x.id: x.data.get('name', x.id) for x in s.scalars(select(Store).where(
        Store.tenant == home.tenant, Store.id.in_(_grants(p) - {p.store})).order_by(Store.id))}


def _scope_rows(s, p):
    # Include legacy grants and prior revocations. Never return an ungranted directory.
    home = s.get(Store, p.store)
    changes = {r.subject: r for r in s.scalars(select(Record).where(
        Record.store == p.store, Record.kind == 'team.scope'))}
    rows = []
    for person in s.scalars(select(Person).join(Store, Person.store == Store.id).where(
            Store.tenant == home.tenant, Store.id != home.id, Person.role == 'manager')):
        allowed = p.store in _grants(person)
        prior = changes.get(person.id)
        if allowed or prior:
            rows.append({'managerId': person.id, 'allow': allowed, 'version': prior.version if prior else 1})
    return rows


def scope(s, actor, body):
    """Only an administrator of the source store may share its own summary."""
    p = _actor(s, actor, 'manager')
    if not _admin(s, p) or p.id == body.managerId:
        fail('FORBIDDEN', '需要门店授权管理员，不能修改自己的汇总范围', 403)
    target = s.scalar(select(Person).where(Person.id == body.managerId).with_for_update())
    home = s.get(Store, p.store)
    if (not target or target.store == p.store or target.role != 'manager'
            or s.get(Store, target.store).tenant != home.tenant
            or (body.allow and (not target.active or not _manager(s, target)
                                or not role_mapping.has_permission(target, 'analytics.view', s)
                                or not role_mapping.has_permission(target, 'analytics.manage', s)))):
        fail('NOT_FOUND', '未找到同一企业的其他门店店长', 404)
    rid = _key('team.scope', p.store, target.id)
    row = s.get(Record, rid)
    grants = _grants(target)
    if body.version != (row.version if row else 1) or body.allow == (p.store in grants):
        fail('STALE_SCOPE', '授权范围或版本已变化，请刷新后核对')
    if body.allow:
        grants.add(p.store)
    else:
        grants.discard(p.store)
        for task in s.scalars(select(Record).where(
                Record.kind == 'team.dispatch', Record.store == target.store, Record.subject == p.store,
                Record.actor == target.id, Record.status == 'pending').with_for_update()):
            _update(s, p, task, 'cancelled', receipt='门店已收回汇总授权')
    target.data = {**target.data, 'briefReadStores': sorted(grants)}
    status = 'granted' if body.allow else 'revoked'
    _event(s, p, 'team.scope.changed', target=target.id, status=status, reason=body.reason)
    if row:
        return _update(s, p, row, status, reason=body.reason)
    # The initial implicit state has version 1. Even the first write must advance it.
    return _new(s, p, 'team.scope', target.id, {'reason': body.reason}, status=status, rid=rid, version=2)


def dispatch(s, actor, body):
    """Dispatch an internal note, without granting write access to the receiving store."""
    p = _actor(s, actor, 'manager')
    # Serialize with a concurrent revocation by the receiving administrator.
    s.refresh(p, with_for_update=True)
    stores = _branches(s, p)
    if body.store not in stores:
        fail('FORBIDDEN', '只能向已授权的同一企业门店派单', 403)
    rid = _key('team.dispatch', p.store, p.id, body.requestKey)
    prior = s.get(Record, rid)
    template = body.template.model_dump() if body.template else None
    if prior:
        if (prior.subject != body.store or prior.data['note'] != body.note
                or prior.data.get('template') != template):
            fail('KEY_REUSED', '请求标识已用于其他经营事项')
        return _summary(prior)
    home = s.get(Store, p.store)
    if template and any(home.data.get(key) != value for key, value in template.items()):
        fail('STALE_TEMPLATE', '本店营业时间或预约间隔已变更，请刷新后核对')
    return _new(s, p, 'team.dispatch', body.store, {
        'title': f"{home.data.get('name', p.store)} → {stores[body.store]}", 'note': body.note,
        'template': template,
    }, rid=rid)


def _window(day):
    if day in (date.min, date.max):
        fail('INVALID_DATE', '日期超出范围', 422)
    start = datetime.combine(day, time.min, ZONE)
    return start, start + timedelta(days=1)


def _future(day):
    if day < booking.now().astimezone(ZONE).date():
        fail('INVALID_DATE', '无法变更过去的班次', 422)
    _window(day)


def _plan(person, day):
    intervals = sorted([{'start': x['start'][:5], 'end': x['end'][:5]}
                        for x in person.data.get('shifts', []) if x['date'] == day],
                       key=lambda x: x['start'])
    return {'intervals': intervals, 'leave': day in person.data.get('leaveDates', [])}


def _apply(s, staff, day, plan):
    lo, hi = _window(day)
    for visit in s.scalars(select(Appointment).where(
            Appointment.store == staff.store, Appointment.staff == staff.id,
            Appointment.status.in_(ACTIVE), Appointment.start < hi, Appointment.end > lo)):
        start, end = visit.start.astimezone(ZONE), visit.end.astimezone(ZONE)
        if plan['leave'] or not any(
                start >= datetime.combine(day, time.fromisoformat(x['start']), ZONE)
                and end <= datetime.combine(day, time.fromisoformat(x['end']), ZONE)
                for x in plan['intervals']):
            fail('SHIFT_CONFLICT', '班次与现有预约冲突，请先改期或改派后重试')
    key = day.isoformat()
    shifts = [x for x in staff.data.get('shifts', []) if x['date'] != key]
    shifts.extend({'date': key, 'staffId': staff.id, **x} for x in plan['intervals'])
    leave = set(staff.data.get('leaveDates', [])) - {key}
    if plan['leave']:
        leave.add(key)
    staff.data = {**staff.data, 'shifts': shifts, 'leaveDates': sorted(leave)}


def shift(s, actor, body):
    """Replace the displayed day plan under the same store lock as booking."""
    p = _actor(s, actor, 'manager')
    _future(body.day)
    employee = _staff(s, p.store, body.staff)
    hours = s.get(Store, p.store).data
    before = _plan(employee, body.day.isoformat())
    if body.before != _key(before):
        fail('STALE_SHIFT', '当前排班已变更，请刷新后重试')
    if body.rest:
        if body.start or body.end:
            fail('INVALID_SHIFT', '休息日不能填写工作时段', 422)
        intervals = []
    elif not body.start or not body.end or not hours['opens'] <= body.start < body.end <= hours['closes']:
        fail('INVALID_SHIFT', '请在营业时间内选择有效班次', 422)
    else:
        intervals = [{'start': body.start, 'end': body.end}]
    plan = {'intervals': intervals, 'leave': body.rest}
    _apply(s, employee, body.day, plan)
    _event(s, p, 'team.shift.updated', target=employee.id, day=body.day.isoformat(), before=before, after=plan)
    return plan


def request_change(s, actor, body):
    """A swap needs the other employee's acknowledgement before manager approval."""
    p = _actor(s, actor, 'staff')
    _future(body.day)
    day = body.day.isoformat()
    plan = _plan(p, day)
    if plan['leave'] or not plan['intervals']:
        fail('NO_SHIFT', '当天没有可申请变更的班次')
    if (body.kind == 'swap') != bool(body.colleague) or body.colleague == p.id:
        fail('INVALID_SWAP', '换班需选择本店另一位同事，请假无需选择', 422)
    data = {'day': day, 'title': p.name + ' · 请假', 'note': body.reason, 'before': plan}
    if body.colleague:
        peer = _staff(s, p.store, body.colleague)
        other = _plan(peer, day)
        if other['leave'] or other == plan:
            fail('INVALID_SWAP', '同事已休假或班次相同，请选择其他同事')
        data.update(title=f'{p.name} 与 {peer.name} · 换班', other=other)
    involved = [p.id] + ([body.colleague] if body.colleague else [])
    pending = s.scalars(select(Record).where(
        Record.store == p.store, Record.kind.in_(REQUESTS), Record.status.in_(['pending', 'offered']),
        or_(Record.actor.in_(involved), Record.subject.in_(involved))))
    if any(x.data['day'] == day for x in pending):
        fail('PENDING_REQUEST', '当天已有待处理的申请，请先处理或撤销')
    return _new(s, p, 'team.' + body.kind, body.colleague, data,
                status='offered' if body.colleague else 'pending')


def _approve_change(s, row):
    day = row.data['day']
    target = date.fromisoformat(day)
    _future(target)
    staff = _staff(s, row.store, row.actor)
    if _plan(staff, day) != row.data['before']:
        fail('STALE_SHIFT', '原班次已改变，请退回重新申请')
    if row.kind == 'team.swap':
        peer = _staff(s, row.store, row.subject)
        if _plan(peer, day) != row.data['other']:
            fail('STALE_SHIFT', '对方班次已改变，请退回重新申请')
        _apply(s, peer, target, row.data['before'])
        _apply(s, staff, target, row.data['other'])
    else:
        _apply(s, staff, target, {**row.data['before'], 'leave': True})


def handover(s, actor, body):
    """Use a closed checklist scoped to the current appointment and assigned staff."""
    p = _actor(s, actor)
    visit = s.get(Appointment, body.appointment)
    if (not visit or visit.store != p.store or (p.role == 'staff' and visit.staff != p.id)):
        fail('NOT_FOUND', '找不到本次服务', 404)
    if visit.status not in ACTIVE or visit.revision != body.revision:
        fail('STALE_VISIT', '预约状态或指派已变更，请刷新后核对')
    if body.item not in HANDOVER:
        fail('INVALID_HANDOVER', '请选择本次服务的必要交接项', 422)
    key = _key('team.handover', visit.id, visit.staff, p.role, body.item, visit.revision)
    prior = s.get(Record, key)
    if prior:
        return _summary(prior)
    return _new(s, p, 'team.handover', visit.staff, {
        'appointment': visit.id, 'item': body.item, 'fromStaff': p.role == 'staff',
        'start': visit.start.astimezone(ZONE).isoformat(), 'end': visit.end.astimezone(ZONE).isoformat(),
    }, rid=key)


def _suggestions(s, p, run_id=None):
    """Project only the run/node identity and approved action label, never workflow inputs."""
    runs = select(WorkflowRun, Workflow).join(Workflow, Workflow.id == WorkflowRun.workflow_id).where(
        WorkflowRun.store == p.store, Workflow.store == p.store, Workflow.status != 'archived',
        WorkflowRun.status == 'completed', Workflow.version == WorkflowRun.workflow_version)
    if run_id:
        runs = runs.where(WorkflowRun.id == run_id)
    rows = s.execute(runs.order_by(WorkflowRun.created_at.desc(), WorkflowRun.id).limit(200))
    agents = {x.id: x for x in s.scalars(select(AgentProfile).where(
        AgentProfile.store == p.store, AgentProfile.status == 'active'))}
    used = set(s.scalars(select(Record.id).where(Record.store == p.store, Record.kind == 'team.workflow')))
    result = []
    for run, flow in rows:
        published = flow.data.get('published') or {}
        if published.get('version') != run.workflow_version:
            continue
        for step in run.data.get('pendingActions', []):
            agent = agents.get(step.get('agentId'))
            action = step.get('action')
            rid = _key('team.workflow', p.store, run.id, step['nodeId'])
            if (rid in used or step.get('status') != 'pending_confirmation' or not agent
                    or action not in WORK or action not in agent.data.get('actions', [])):
                continue
            result.append({'runId': run.id, 'nodeId': step['nodeId'], 'label': WORK[action],
                           'flow': published['name'], 'time': run.created_at.astimezone(ZONE).isoformat()})
    return result


def workflow(s, actor, body):
    """Convert one still-valid suggestion into one staff task, even on retries."""
    p = _actor(s, actor, 'manager')
    role_mapping.require_permission(s, p, 'workflow.manage')
    rid = _key('team.workflow', p.store, body.runId, body.nodeId)
    prior = s.get(Record, rid)
    if prior:
        if prior.subject != body.staff or prior.data['note'] != body.note:
            fail('DUPLICATE_ACTION', '这条建议已生成任务，请查看原任务')
        return _summary(prior)
    choice = next((x for x in _suggestions(s, p, body.runId) if x['nodeId'] == body.nodeId), None)
    if not choice:
        fail('STALE_SUGGESTION', '建议已失效，请重新运行本店工作流')
    employee = _staff(s, p.store, body.staff)
    return _new(s, p, 'team.workflow', employee.id, {
        'title': choice['label'] + ' · ' + employee.name, 'note': body.note,
        'runId': body.runId, 'nodeId': body.nodeId, 'flow': choice['flow'],
    }, rid=rid)


def _balances(s, store):
    return dict(s.execute(select(Record.subject, func.sum(Record.data['delta'].as_integer())).where(
        Record.store == store, Record.kind == 'team.stock').group_by(Record.subject)).all())


def stock(s, actor, body):
    """Append a stock movement. A request key can represent only one movement."""
    p = _actor(s, actor, 'manager')
    rid = _key('team.stock', p.store, p.id, body.requestKey)
    delta = body.quantity if body.direction == 'in' else -body.quantity
    prior = s.get(Record, rid)
    if prior:
        if prior.subject != body.item or prior.data['delta'] != delta:
            fail('KEY_REUSED', '请求标识已用于其他库存变动')
        return _summary(prior)
    balance = _balances(s, p.store).get(body.item, 0) + delta
    if balance < 0:
        fail('OUT_OF_STOCK', '领用数量超过库存，请核对后再试')
    return _new(s, p, 'team.stock', body.item, {'delta': delta, 'balance': balance}, status='posted', rid=rid)


def _performance(s, store, day, staff):
    """Count completions separately from settled, non-refunded piecework."""
    start, end = _window(day)
    finished = func.coalesce(Appointment.service_completed_at, Appointment.end)
    rows = s.execute(select(Appointment.staff, LedgerOrder).select_from(Appointment).outerjoin(
        LedgerOrder, and_(LedgerOrder.store == store, LedgerOrder.customer == Appointment.customer,
                          LedgerOrder.data['appointmentId'].as_string() == Appointment.id)
    ).where(Appointment.store == store, Appointment.staff.in_(staff), Appointment.status == 'completed',
            finished >= start, finished < end)).all()
    order_ids = [order.id for _, order in rows if order]
    paid = dict(s.execute(select(LedgerPayment.order_id, func.sum(LedgerPayment.amount_fen)).where(
        LedgerPayment.store == store, LedgerPayment.order_id.in_(order_ids)
    ).group_by(LedgerPayment.order_id)).all())
    reversed_ids = set(s.scalars(select(LedgerRefund.order_id).where(
        LedgerRefund.store == store, LedgerRefund.order_id.in_(order_ids))))
    reversed_ids.update(s.scalars(select(Record.subject).where(
        Record.store == store, Record.kind == 'settle.return', Record.subject.in_(order_ids))))
    completed = {sid: 0 for sid in staff}
    eligible = {sid: [] for sid in staff}
    for sid, order in rows:
        completed[sid] += 1
        if not order or order.id in reversed_ids:
            continue
        method = order.data.get('settlementMethod')
        if method == 'pass' or (method == 'cash' and paid.get(order.id, 0) >= order.amount_fen > 0):
            eligible[sid].append(order.id)
    return {sid: {'completed': completed[sid], 'eligible': len(ids), 'basis': _key(sorted(ids))}
            for sid, ids in eligible.items()}


def commission(s, actor, body):
    """A manager proposes a piece rate, the staff member verifies it before final review."""
    p = _actor(s, actor, 'manager')
    role_mapping.require_permission(s, p, 'ledger.write')
    staff = _staff(s, p.store, body.staff)
    facts = _performance(s, p.store, body.day, [staff.id])[staff.id]
    if facts['eligible'] != body.count or facts['basis'] != body.before:
        fail('STALE_SETTLEMENT', '已结算项目有变化，请刷新后核对')
    day = body.day.isoformat()
    prior = s.scalar(select(Record).where(
        Record.store == p.store, Record.kind == 'team.commission', Record.subject == staff.id,
        Record.status.in_(['offered', 'pending', 'approved']), Record.data['day'].as_string() == day))
    if prior:
        fail('DUPLICATE_COMMISSION', '当天已有提成单，请先核对原单')
    return _new(s, p, 'team.commission', staff.id, {
        'day': day, 'title': staff.name + ' · 计件提成', 'unitFen': body.unitFen,
        'count': body.count, 'amountFen': body.unitFen * body.count, 'basis': body.before,
    }, status='offered')


def _actions(s, p, row, stale=False):
    manager = p.role == 'manager'
    own = row.actor == p.id
    assigned = row.subject == p.id
    if row.status == 'approved' and row.kind == 'team.commission' and stale and manager:
        return ['cancel']
    if row.status not in ('pending', 'offered'):
        return []
    if row.kind == 'team.dispatch':
        return ['complete'] if row.subject == p.store else ['cancel']
    if row.kind in ('team.workflow','team.assignment'):
        return ['cancel'] if manager else ['complete']
    if row.kind == 'team.handover':
        return ['complete'] if manager == row.data['fromStaff'] else ['cancel']
    if row.kind in REQUESTS:
        if own:
            return ['cancel']
        if row.status == 'offered':
            return ['accept', 'reject'] if assigned else ['reject']
        return ['approve', 'reject'] if manager else []
    if row.kind == 'team.commission':
        if manager:
            if not role_mapping.has_permission(p, 'ledger.write', s):
                return []
            return ['cancel'] if stale or row.status == 'offered' else ['approve', 'reject']
        if assigned and row.status == 'offered':
            return ['reject'] if stale else ['accept', 'reject']
    return []


def _visible(s, p, row, branches):
    if row.kind == 'team.dispatch':
        if p.role != 'manager':
            return False
        if row.store == p.store:
            return row.actor == p.id and row.subject in branches
        if row.subject != p.store:
            return False
        sender = s.get(Person, row.actor)
        return bool(sender and sender.store == row.store and sender.active and _manager(s, sender)
                    and p.store in _branches(s, sender))
    if row.store != p.store or row.kind not in KINDS:
        return False
    if p.role == 'manager':
        if row.kind in ('team.workflow','team.assignment'):
            return role_mapping.has_permission(p, 'workflow.manage', s)
        if row.kind == 'team.commission':
            return role_mapping.has_permission(p, 'ledger.write', s)
        return True
    return row.subject == p.id or (row.kind in REQUESTS and row.actor == p.id)


def _current_visit(row, visit):
    return (visit and visit.store == row.store and visit.staff == row.subject
            and visit.start.astimezone(ZONE).isoformat() == row.data.get('start')
            and visit.end.astimezone(ZONE).isoformat() == row.data.get('end')
            and visit.status in ACTIVE)


def resolve(s, actor, record_id, body):
    """Recheck the receiver, role, version and current business facts under lock."""
    p = _actor(s, actor)
    row = s.scalar(select(Record).where(Record.id == record_id, Record.kind.in_(KINDS), or_(
        Record.store == p.store, and_(Record.kind == 'team.dispatch', Record.subject == p.store)
    )).with_for_update())
    if not row or not _visible(s, p, row, _branches(s, p)):
        fail('NOT_FOUND', '协作事项不存在或已撤权', 404)
    if body.version != row.version:
        fail('STALE_RECORD', '事项已处理或更新，请刷新查看')
    stale = False
    if row.kind == 'team.commission':
        day = date.fromisoformat(row.data['day'])
        facts = _performance(s, p.store, day, [row.subject])[row.subject]
        stale = facts['basis'] != row.data['basis']
        if stale and body.action in ('accept', 'approve'):
            fail('STALE_SETTLEMENT', '结算已变更，需撤销后重新核算')
    if body.action not in _actions(s, p, row, stale):
        fail('INVALID_ACTION', '当前身份或事项状态不支持此操作', 403)
    if row.kind == 'team.handover':
        if not _current_visit(row, s.get(Appointment, row.data['appointment'])):
            fail('STALE_VISIT', '本次服务已结束、取消或改派')
        if body.receipt:
            fail('INVALID_HANDOVER', '交接只允许勾选确认', 422)
    if body.action == 'complete' and row.kind in ('team.dispatch', 'team.workflow','team.assignment') and not body.receipt:
        fail('MISSING_RECEIPT', '请填写处理结果', 422)
    if body.action == 'approve' and row.kind in REQUESTS:
        _approve_change(s, row)
    status = {'approve': 'approved', 'reject': 'rejected', 'complete': 'completed',
              'cancel': 'cancelled', 'accept': 'pending'}[body.action]
    return _update(s, p, row, status, receipt=body.receipt, resolvedBy=p.id)


def _record_view(s, p, row, visits, stats):
    data = row.data
    result = {**_summary(row), 'kind': row.kind[5:], 'title': data.get('title', ''),
              'note': data.get('note', ''), 'receipt': data.get('receipt', ''),
              'day': data.get('day'), 'created': row.created_at.astimezone(ZONE).isoformat(),
              'updated': row.updated_at.astimezone(ZONE).isoformat()}
    stale = False
    if row.kind == 'team.handover':
        visit = visits.get(data['appointment'])
        if not _current_visit(row, visit):
            return None
        result.update(title=visit.start.astimezone(ZONE).strftime('%H:%M ') + visit.data['serviceName'],
                      note=data['item'], appointment=visit.id)
    elif row.kind == 'team.dispatch' and data.get('template'):
        result.update(template=data['template'], incoming=row.subject == p.store)
    elif row.kind in REQUESTS:
        result.update(before=data['before'], other=data.get('other'))
    elif row.kind == 'team.workflow' and p.role == 'manager':
        result.update(runId=data['runId'], nodeId=data['nodeId'], flow=data['flow'])
    elif row.kind == 'team.commission':
        stale = data['basis'] != stats.get(row.subject, {}).get('basis')
        result.update(count=data['count'], unitFen=data['unitFen'], amountFen=data['amountFen'],
                      staff=row.subject, stale=stale and row.status not in ('rejected', 'cancelled'))
    result['actions'] = _actions(s, p, row, stale)
    return result


def board(s, actor, day):
    """Return minimal, role-specific facts. Staff only see their own visits and earnings."""
    p = _actor(s, actor, lock=False)
    manager = p.role == 'manager'
    home = s.get(Store, p.store)
    today = booking.now().astimezone(ZONE).date()
    day = day or today
    lo, hi = _window(day)
    roster = list(s.scalars(select(Person).where(
        Person.store == p.store, Person.role == 'staff', Person.active.is_(True)
    ).order_by(Person.name, Person.id)))
    ids = [x.id for x in roster if manager or x.id == p.id]
    visits = {a.id: a for a in s.scalars(select(Appointment).where(
        Appointment.store == p.store, Appointment.staff.in_(ids), Appointment.status.in_(ACTIVE),
        Appointment.start >= lo, Appointment.start < hi).order_by(Appointment.start, Appointment.id))}
    stats = _performance(s, p.store, day, ids)
    people = []
    for member in roster:
        if member.id not in stats:
            continue
        plan = _plan(member, day.isoformat())
        people.append({'id': member.id, 'name': member.name, **plan, 'before': _key(plan),
                       **stats[member.id]})
    branches = _branches(s, p)
    local = Record.store == p.store
    if manager:
        local = or_(local, and_(Record.kind == 'team.dispatch', Record.subject == p.store))
    else:
        local = and_(local, or_(Record.subject == p.id, Record.actor == p.id))
    rows = s.scalars(select(Record).where(local, Record.kind.in_(KINDS), or_(
        Record.kind != 'team.commission', Record.data['day'].as_string() == day.isoformat()
    )).order_by(Record.updated_at.desc(), Record.id))
    items = []
    for row in rows:
        if _visible(s, p, row, branches):
            view = _record_view(s, p, row, visits, stats)
            if view:
                items.append(view)
    result = {
        'day': day.isoformat(), 'today': today.isoformat(), 'manager': manager,
        'store': {'id': p.store, 'name': home.data.get('name', p.store),
                  'opens': home.data['opens'], 'closes': home.data['closes'], 'step': home.data['step']},
        'people': people, 'items': items, 'handover': HANDOVER,
        'peers': [{'id': x.id, 'name': x.name} for x in roster if not manager and x.id != p.id],
        'visits': [{'id': a.id, 'staff': a.staff, 'revision': a.revision,
                    'name': a.data['serviceName'], 'start': a.start.astimezone(ZONE).strftime('%H:%M'),
                    'end': a.end.astimezone(ZONE).strftime('%H:%M')} for a in visits.values()],
    }
    if manager:
        admin = _admin(s, p)
        can_workflow = role_mapping.has_permission(p, 'workflow.manage', s)
        result.update(admin=admin, branches=branches, grants=_scope_rows(s, p) if admin else [],
                      workflow=can_workflow, suggestions=_suggestions(s, p) if can_workflow else [],
                      balances=_balances(s, p.store), canCommission=role_mapping.has_permission(p, 'ledger.write', s),
                      movements=[{'item': x.subject, 'delta': x.data['delta'], 'balance': x.data['balance'],
                                  'time': x.created_at.astimezone(ZONE).isoformat()}
                                 for x in s.scalars(select(Record).where(
                                     Record.kind == 'team.stock', Record.store == p.store
                                 ).order_by(Record.created_at.desc(), Record.id).limit(20))])
    return result
