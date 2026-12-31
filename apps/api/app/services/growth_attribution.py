"""Privacy-safe local campaign events, attribution and manual receipts."""
from collections import defaultdict
from hashlib import sha256

from sqlalchemy import select

from app.db.models import Appointment, LedgerOrder, LedgerPayment, LedgerRefund
from app.db.operations import OperationRecord
from app.services import booking, customer_profile, journey, publishing, role_mapping

EVENT_KIND = 'growth.event'
RECEIPT_KIND = 'growth.receipt'
EVENT_TYPES = {
    'entry_viewed', 'consult_started', 'project_selected', 'slot_checked',
    'quote_created', 'appointment_confirmed', 'arrived', 'completed', 'paid', 'refunded',
}
CLIENT_EVENT_TYPES = {
    'entry_viewed', 'consult_started', 'project_selected', 'slot_checked', 'quote_created',
}
SERVER_EVENT_TYPES = EVENT_TYPES - CLIENT_EVENT_TYPES
RECEIPT_STATES = {'submitted', 'accepted', 'unknown', 'rejected', 'observed'}


def _manager(s, actor):
    current = booking.current_actor(s, actor)
    if current.role != 'manager' or current.store != actor.store:
        booking.fail('FORBIDDEN', '仅本店经营人员可查看增长归因', 403)
    role_mapping.require_permission(s, current, 'analytics.view')
    role_mapping.require_permission(s, current, 'content.manage')
    role_mapping.require_permission(s, current, 'publish.manage')
    return current


def _hash(value):
    return sha256(str(value or '').encode('utf-8')).hexdigest()[:32]


def _campaign(s, actor, campaign_id, *, active=False):
    if not campaign_id:
        return None
    row = s.scalar(select(OperationRecord).where(
        OperationRecord.id == campaign_id,
        OperationRecord.store == actor.store,
        OperationRecord.kind == 'growth.campaign',
    ))
    if not row:
        booking.fail('NOT_FOUND', '活动不存在或不属于本店', 404)
    if active and row.status != 'active':
        booking.fail('CAMPAIGN_UNAVAILABLE', '活动已停用，不能继续归因', 409)
    return row


def record_event(s, actor, *, event_type, campaign_id=None, session_key=None,
                 channel=None, appointment_id=None, order_id=None, dedupe_key=None,
                 server_fact=False):
    if event_type not in EVENT_TYPES:
        booking.fail('INVALID_EVENT', '不支持的增长事件', 422)
    if event_type in SERVER_EVENT_TYPES and not server_fact:
        booking.fail('SERVER_FACT_ONLY', '到店、完工、收款和退款事件只能由服务端事实生成', 403)
    if not server_fact and (appointment_id or order_id):
        booking.fail('SERVER_FACT_ONLY', '前端事件不能携带预约或订单事实', 403)
    _campaign(s, actor, campaign_id, active=True)
    if appointment_id:
        appointment = s.get(Appointment, appointment_id)
        if not appointment or appointment.store != actor.store:
            booking.fail('NOT_FOUND', '预约不存在或不属于本店', 404)
    if order_id:
        order = s.get(LedgerOrder, order_id)
        if not order or order.store != actor.store:
            booking.fail('NOT_FOUND', '订单不存在或不属于本店', 404)
    session_hash = _hash(session_key) if session_key else None
    dedupe = dedupe_key or _hash('|'.join(str(x or '') for x in (
        campaign_id, session_hash, event_type, appointment_id, order_id)))
    previous = s.scalar(select(OperationRecord).where(
        OperationRecord.store == actor.store,
        OperationRecord.kind == EVENT_KIND,
        OperationRecord.subject == dedupe,
    ))
    if previous:
        return {'eventId': previous.id, 'deduped': True, 'eventType': previous.data.get('eventType')}
    data = {
        'eventType': event_type,
        'campaignId': campaign_id,
        'sessionHash': session_hash,
        'channel': channel or 'unknown',
        'appointmentId': appointment_id,
        'orderId': order_id,
    }
    row = OperationRecord(
        id='GE-' + booking.uid(), store=actor.store, actor=actor.id,
        kind=EVENT_KIND, subject=dedupe, status='observed', data=data,
    )
    s.add(row)
    return {'eventId': row.id, 'deduped': False, 'eventType': event_type}


def _net_by_appointment(s, store):
    orders = {o.id: o.data.get('appointmentId') for o in s.scalars(
        select(LedgerOrder).where(LedgerOrder.store == store)
    ) if o.data.get('appointmentId')}
    net = defaultdict(int)
    for model, sign in ((LedgerPayment, 1), (LedgerRefund, -1)):
        rows = s.execute(select(model.order_id, model.amount_fen).where(model.store == store))
        for order_id, amount in rows:
            appointment_id = orders.get(order_id)
            if appointment_id:
                net[appointment_id] += sign * amount
    return net


def _rate(numerator, denominator):
    return round(numerator / denominator, 4) if denominator else None


def attribution(s, actor, *, campaign_id=None, channel=None):
    _manager(s, actor)
    _campaign(s, actor, campaign_id) if campaign_id else None
    events = list(s.scalars(select(OperationRecord).where(
        OperationRecord.store == actor.store, OperationRecord.kind == EVENT_KIND,
    )))
    campaigns = list(s.scalars(select(OperationRecord).where(
        OperationRecord.store == actor.store, OperationRecord.kind == 'growth.campaign',
    )))
    appointments = list(s.scalars(select(Appointment).where(Appointment.store == actor.store)))
    net = _net_by_appointment(s, actor.store)
    buckets = defaultdict(lambda: {'entryViewed': 0, 'consultStarted': 0, 'projectSelected': 0,
                                   'slotChecked': 0, 'quoteCreated': 0, 'appointmentConfirmed': 0,
                                   'arrived': 0, 'completed': 0, 'paid': 0, 'refunded': 0,
                                   'scheduled': 0, 'cancelled': 0, 'netFen': 0, 'costFen': 0,
                                   'campaignId': None, 'channel': 'unknown', 'name': '未知来源'})
    for row in campaigns:
        data = row.data or {}
        if campaign_id and row.id != campaign_id:
            continue
        if channel and data.get('channel') != channel:
            continue
        bucket = buckets[row.id]
        bucket.update(campaignId=row.id, channel=data.get('channel', 'unknown'),
                      name=data.get('name', row.id), costFen=int(data.get('costFen', 0)))
    for row in events:
        data = row.data or {}
        key = data.get('campaignId') or 'unknown'
        if campaign_id and key != campaign_id:
            continue
        if channel and data.get('channel') != channel:
            continue
        bucket = buckets[key]
        if key == 'unknown':
            bucket['channel'] = data.get('channel', 'unknown')
        field = {
            'entry_viewed': 'entryViewed', 'consult_started': 'consultStarted',
            'project_selected': 'projectSelected', 'slot_checked': 'slotChecked',
            'quote_created': 'quoteCreated', 'appointment_confirmed': 'appointmentConfirmed',
            'arrived': 'arrived', 'completed': 'completed', 'paid': 'paid', 'refunded': 'refunded',
        }[data['eventType']]
        bucket[field] += 1
    for appointment in appointments:
        data = appointment.data or {}
        key = data.get('campaignId') or 'unknown'
        if campaign_id and key != campaign_id:
            continue
        bucket = buckets[key]
        if appointment.status == 'cancelled':
            bucket['cancelled'] += 1
        else:
            bucket['scheduled'] += 1
        if appointment.status in journey.ARRIVED:
            bucket['arrived'] += 1
        if appointment.status == 'completed':
            bucket['completed'] += 1
        bucket['netFen'] += net.get(appointment.id, 0)
    items = []
    for bucket in buckets.values():
        bucket['appointmentRate'] = _rate(bucket['appointmentConfirmed'], bucket['slotChecked'])
        bucket['arrivalRate'] = _rate(bucket['arrived'], bucket['appointmentConfirmed'] or bucket['scheduled'])
        bucket['netRate'] = _rate(bucket['netFen'], bucket['costFen']) if bucket['costFen'] else None
        bucket['sampleEnough'] = bucket['appointmentConfirmed'] >= 5
        items.append(bucket)
    items.sort(key=lambda item: (item['campaignId'] is None, item['name']))
    return {'store': actor.store, 'items': items, 'localOnly': True,
            'notice': '本机活动统计，不代表平台官方回执。'}


def receipt(s, actor, campaign_id, *, state, platform, note='', evidence=None,
            version=None, platform_verified=False):
    current = _manager(s, actor)
    _campaign(s, actor, campaign_id)
    if state not in RECEIPT_STATES:
        booking.fail('INVALID_RECEIPT', '不支持的发布回执状态', 422)
    if state == 'accepted':
        booking.fail('PLATFORM_UNVERIFIED', '本机人工回填不能标记平台已接受', 422)
    publishing.authorize(s, current, write=True)
    key = _hash('|'.join((campaign_id, platform, state, str(version or ''), note)))
    existing = s.scalar(select(OperationRecord).where(
        OperationRecord.store == actor.store, OperationRecord.kind == RECEIPT_KIND,
        OperationRecord.subject == key,
    ))
    if existing:
        return {'receiptId': existing.id, 'deduped': True, **existing.data}
    data = {'campaignId': campaign_id, 'platform': platform, 'state': state,
            'note': note, 'evidence': evidence or None, 'version': version,
            'platformVerified': False, 'localOnly': True}
    row = OperationRecord(id='GR-' + booking.uid(), store=actor.store, actor=actor.id,
                          kind=RECEIPT_KIND, subject=key, status=state, data=data)
    s.add(row)
    return {'receiptId': row.id, 'deduped': False, **data}
