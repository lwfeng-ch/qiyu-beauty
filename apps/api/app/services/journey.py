"""Join verified local entry links, repeat visits and order facts without exporting identities."""
from datetime import timedelta
from collections import defaultdict

from sqlalchemy import select

from app.db.models import Appointment, Event, FollowUpTask, LedgerOrder, LedgerPayment, LedgerRefund, Person, Service, Store
from app.db.operations import OperationRecord
from app.services import booking, customer_profile, publishing, role_mapping, schedule

CHANNELS = {'dy': '抖音', 'wx': '视频号', 'xhs': '小红书', 'moment': '朋友圈', 'store': '店内展示'}
ARRIVED = ('arrived', 'in_service', 'completed')


def audit(s, actor, kind, **fields):
    s.add(Event(id=booking.uid(), actor=actor.id, store=actor.store, kind=kind, data=fields))


def same_store(s, actor, cls, rid):
    row = s.scalar(select(cls).where(cls.id == rid, cls.store == actor.store))
    if not row:
        booking.fail('NOT_FOUND', '记录不存在或不属于本店', 404)
    return row


def _visible_catalog(s, store):
    from app.services import concierge, entry
    rows = list(s.scalars(select(Service).where(Service.store == store.id)))
    profiles = entry.published(s,store.id,rows)
    return {r.id:r.data['name'] for r in rows if r.data.get('active')
            and (profiles[r.id] or concierge._sample(store,r))}


def validate_links(s, actor, c):
    if not c.get('source') and not c.get('originAppointment'):
        return
    if actor.role != 'customer' or c['customer'] != actor.id:
        booking.fail('FORBIDDEN', '仅顾客本人可携带来源或复约', 403)
    if c.get('source'):
        from app.services.entry import shop_code
        rec = same_store(s, actor, OperationRecord, c['source'])
        active_shop = shop_code(s, s.get(Store, actor.store))
        if (not active_shop or active_shop != rec.data.get('shop')
                or rec.subject not in _visible_catalog(s,s.get(Store,actor.store))):
            booking.fail('SOURCE_CHANGED','门店入口已关闭或更换，请解除来源后重查')
        if rec.kind != 'growth.campaign' or rec.status != 'active' or rec.subject != c['service']:
            booking.fail('SOURCE_CHANGED', '来源已停用或项目不同，请从项目目录重新选择')
        if booking.now() >= rec.created_at + timedelta(days=rec.data['days']):
            booking.fail('SOURCE_EXPIRED', '活动已到期，请从项目目录重新选择')
    if c.get('originAppointment'):
        old = same_store(s, actor, Appointment, c['originAppointment'])
        if old.customer != actor.id or old.status != 'completed' or old.data['service'] != c['service']:
            booking.fail('INVALID_ORIGIN', '只能再次预约本人已完成的同一项目', 403)


def link_visit(s, actor, row, c):
    validate_links(s, actor, c)
    # A single source survives rescheduling. Do not guess based on customer names.
    if c.get('source') or c.get('originAppointment'):
        row.data = {**row.data, 'campaignId': c.get('source'), 'originAppointment': c.get('originAppointment')}
    if actor.role != 'customer':
        return
    recent = s.scalars(select(FollowUpTask).where(
        FollowUpTask.store == row.store, FollowUpTask.customer == row.customer,
        FollowUpTask.status == 'confirmed').order_by(FollowUpTask.created_at.desc()))
    for follow in recent:
        data = follow.data
        if (data.get('outcome') == 'interested' and not data.get('nextAppointment')
                and data.get('outcomeAt') and data['outcomeAt'] >= (booking.now()-timedelta(days=30)).isoformat()):
            follow.data = {**data, 'nextAppointment': row.id}
            follow.revision += 1
            audit(s, actor, 'return.linked', followup=follow.id, appointment=row.id)
            break


def create_campaign(s, actor, body):
    from app.services.entry import shop_code
    store = booking.lock_store(s, actor)
    publishing.authorize(s, actor, write=True)
    service = same_store(s, actor, Service, body.service)
    if service.id not in _visible_catalog(s,store):
        booking.fail('INACTIVE','请先核准本项目的公开资料并确认在售')
    code = shop_code(s, store)
    if not code:
        booking.fail('NO_SHOP', '请先在项目资料页设置门店码')
    details = {'name': body.name, 'channel': body.channel, 'costFen': body.costFen, 'days': body.days,
               'serviceName': service.data['name'], 'shop':code, 'key': body.key, 'versionLabel': body.versionLabel}
    previous = s.scalar(select(OperationRecord).where(
        OperationRecord.store == store.id, OperationRecord.kind == 'growth.campaign',
        OperationRecord.actor == actor.id, OperationRecord.data['key'].as_string() == body.key))
    if previous:
        if previous.data != details or previous.subject != service.id:
            booking.fail('KEY_REUSED', '同一请求不可替换活动资料')
        return {'id': previous.id}
    row = OperationRecord(id='SRC-' + booking.uid(), store=actor.store, kind='growth.campaign',
                          actor=actor.id, subject=service.id, status='active', data=details, created_at=booking.now())
    s.add(row)
    audit(s, actor, 'growth.created', campaign=row.id, service=service.id)
    return {'id': row.id}


def campaigns(s, actor):
    from app.services.entry import shop_code
    role_mapping.require_permission(s, actor, 'analytics.view')
    store = s.get(Store, actor.store)
    code = shop_code(s, store)
    rows = list(s.scalars(select(OperationRecord).where(
        OperationRecord.store == actor.store, OperationRecord.kind == 'growth.campaign'
    ).order_by(OperationRecord.created_at.desc())))
    catalog = _visible_catalog(s,store)
    appointments = list(s.scalars(select(Appointment).where(Appointment.store == actor.store)
                                  .order_by(Appointment.start, Appointment.id)))
    first = {}
    per_source = defaultdict(list)
    for a in appointments:
        if a.status in ARRIVED:
            first.setdefault(a.customer, a.id)
        per_source[a.data.get('campaignId')].append(a)
    links = {o.id: o.data['appointmentId'] for o in s.scalars(select(LedgerOrder).where(
        LedgerOrder.store == actor.store)) if o.data.get('appointmentId')}
    net = defaultdict(int)
    for model, sign in ((LedgerPayment, 1), (LedgerRefund, -1)):
        for oid, value in s.execute(select(model.order_id, model.amount_fen).where(model.store == actor.store)):
            if oid in links:
                net[links[oid]] += sign * value
    linked_visits = set(links.values())
    output = []
    for campaign in rows:
        data = campaign.data
        visits = per_source[campaign.id]
        live = [a for a in visits if a.status != 'cancelled']
        arrived = [a for a in live if a.status in ARRIVED]
        new_count = sum(first[a.customer] == a.id for a in arrived)
        expiry = campaign.created_at + timedelta(days=data['days'])
        status = campaign.status
        if status == 'active' and (expiry <= booking.now() or campaign.subject not in catalog or not code or code != data.get('shop')):
            status = 'unavailable'
        output.append({
            'id': campaign.id, 'name': data['name'], 'service': campaign.subject, 'serviceName': data['serviceName'],
            'status': status, 'channel': CHANNELS[data['channel']], 'versionLabel': data['versionLabel'],
            'costFen': data['costFen'], 'until': expiry.astimezone(schedule.ZONE).date().isoformat(),
            'scheduled': len(live), 'cancelled': len(visits)-len(live), 'arrived': len(arrived), 'new': new_count,
            'unmatched': sum(a.id not in linked_visits for a in arrived),
            'netFen': sum(net[a.id] for a in arrived),
            'costPerNewFen': round(data['costFen'] / new_count) if new_count else None,
        })
    return {'items': output, 'shop': code, 'services': catalog,
            'unknown': sum(a.status != 'cancelled' for a in per_source[None])}


def own_activity(s, actor):
    customer = booking.person(s, actor, actor.id)
    if actor.role != 'customer':
        booking.fail('FORBIDDEN', '仅供顾客本人使用', 403)
    rows = list(s.scalars(select(Appointment).where(
        Appointment.store == actor.store, Appointment.customer == actor.id
    ).order_by(Appointment.start.desc())))
    upcoming = [r for r in rows if r.status == 'scheduled' and r.start > booking.now()]
    completed = [r for r in rows if r.status == 'completed']
    replies = {r.subject: r.data for r in s.scalars(select(OperationRecord).where(
        OperationRecord.store == actor.store, OperationRecord.actor == actor.id, OperationRecord.kind == 'visit.feedback'))}
    prefs = customer_profile.prefs_view(customer)
    return {'denied': prefs['denied'], 'allowMarketing': prefs['allowMarketing'],
            'upcoming': [{'id': r.id, 'name': r.data['serviceName'], 'start': r.start.astimezone(schedule.ZONE).isoformat(),
                          'staffName': r.data['staffName']} for r in reversed(upcoming)][:5],
            'items': [{'id': r.id, 'name': r.data['serviceName'], 'start': r.start.astimezone(schedule.ZONE).date().isoformat(),
                       'service': r.data['service'], 'staff': r.data['staffName'], 'feedback': replies.get(r.id),
                       'repeat': bool(r.data.get('originAppointment'))} for r in completed[:50]]}


def set_contact(s, actor, choice):
    booking.lock_store(s, actor)
    if actor.role != 'customer':
        booking.fail('FORBIDDEN', '只能变更本人联系偏好', 403)
    row = booking.person(s, actor, actor.id)
    prefs = dict(row.data.get('contactPrefs') or {})
    prefs.update(allowMarketing=choice == 'allow', denied=choice == 'deny',
                 deniedAt=booking.now().isoformat() if choice == 'deny' else None)
    row.data = {**row.data, 'contactPrefs': prefs}
    audit(s, actor, 'contact.self', choice=choice)
    return {'choice': choice}


def feedback(s, actor, aid, body):
    booking.lock_store(s, actor)
    a = same_store(s, actor, Appointment, aid)
    if actor.role != 'customer' or a.customer != actor.id or a.status != 'completed':
        booking.fail('FORBIDDEN', '仅能评价本人已完成的预约', 403)
    rid = 'FB-' + aid
    existing = s.get(OperationRecord, rid)
    details = {'rating': body.rating, 'comment': body.comment}
    if existing:
        if existing.actor != actor.id or existing.data != details:
            booking.fail('REVIEWED', '该次服务已经评价')
        return existing.data
    s.add(OperationRecord(id=rid, store=actor.store, kind='visit.feedback', subject=aid, actor=actor.id,
                          data=details, status='submitted'))
    audit(s, actor, 'visit.feedback', appointment=aid)
    return details


def followup_result(s, actor, fid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'customer.manage')
    row = same_store(s, actor, FollowUpTask, fid)
    if row.status != 'confirmed':
        booking.fail('FOLLOWUP_STATE', '请先确认随访任务')
    p = same_store(s, actor, Person, row.customer)
    prefs = customer_profile.prefs_view(p)
    if body.outcome in ('contacted','interested') and (prefs['denied'] or (
            row.kind == 'recall' and not prefs['allowMarketing'])):
        booking.fail('CONTACT_DENIED', '当前联系偏好不允许该项触达，请仅登记未联系')
    if row.data.get('outcome'):
        if row.data.get('outcome') == body.outcome and row.data.get('resultNote') == body.note:
            return {'outcome': body.outcome}
        booking.fail('RECORDED', '已记录跟进结果，请刷新')
    row.data = {**row.data, 'outcome': body.outcome, 'outcomeAt': booking.now().isoformat(),
                'resultNote': body.note, 'recordedBy': actor.id}
    row.revision += 1
    audit(s, actor, 'followup.result', followup=fid, outcome=body.outcome)
    return {'outcome': body.outcome}
