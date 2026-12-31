"""Settlements are derived from completed visits. Booking alone never charges a customer."""
from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import and_, select

from app.db.models import Appointment, Event, LedgerOrder, LedgerPayment, LedgerRefund, Person, Service
from app.db.operations import OperationRecord
from app.services import booking, ledger, role_mapping, schedule


def _stamp(value):
    return value.astimezone(schedule.ZONE).isoformat() if value else None


def _writer(s, actor):
    booking.lock_store(s, actor)
    current = role_mapping.require_permission(s, actor, 'ledger.write')
    if current.role != 'manager' or role_mapping.role_code(current) != 'store_manager':
        booking.fail('FORBIDDEN', '仅本店有结算权限的店长可操作', 403)
    return current


def _card_options(customer, appointment, *, returning=None):
    """Return to the exact original card even after expiry. Never extend its validity."""
    if not customer or customer.role != 'customer' or customer.store != appointment.store:
        return []
    data = appointment.data
    planned = data.get('plannedCard') or {}
    if not returning and (data.get('conditions') or {}).get('allowExistingCard') is False:
        return []
    wanted = returning or planned.get('id')
    cards = [x for x in customer.data.get('cards', []) if isinstance(x, dict) and x.get('id')]
    ids = [str(x['id']) for x in cards]
    result = []
    valid_on = max(booking.now().astimezone(schedule.ZONE).date(), appointment.start.astimezone(schedule.ZONE).date())
    for card in cards:
        cid = str(card['id'])
        if ids.count(cid) != 1 or (wanted and str(wanted) != cid):
            continue
        if str(card.get('serviceId')) != str(data.get('service')):
            continue
        remaining = card.get('remaining')
        if type(remaining) is not int or remaining < 0:
            continue
        if not returning:
            if card not in booking.eligible_cards(customer, data['service'], valid_on):
                continue
            if planned and str(planned.get('serviceId')) != str(card['serviceId']):
                continue
        result.append({'id': cid, 'remaining': remaining, 'validThrough': card.get('validThrough')})
    return result


def _receipt(order, payments, refunds, returned, internal):
    method = order.data['settlementMethod']
    paid = sum(x.amount_fen for x in payments)
    refunded = sum(x.amount_fen for x in refunds)
    result = {
        'orderId': order.id, 'settledAt': _stamp(order.created_at),
        'method': method, 'status': ledger.order_status(order, paid, refunded, returned is not None),
        'paidFen': paid, 'refundedFen': refunded, 'netFen': paid - refunded,
        'refunds': [{'id': x.id, 'amountFen': x.amount_fen, 'at': _stamp(x.created_at),
                     **({'reason': x.reason} if internal else {})} for x in refunds],
        'payments': [{'id': x.id, 'amountFen': x.amount_fen, 'at': _stamp(x.created_at),
                      'channel': x.channel, **({'voucher': x.voucher} if internal else {})} for x in payments],
    }
    if internal:
        result.update(reason=order.data.get('reason'), operator=order.data['operator'],
                      currentAtSettlementFen=order.data.get('currentPriceFen'))
    if method == 'pass':
        result['usage'] = order.data['usage']
        if returned:
            result['restoration'] = {**returned.data['usage'], 'at': _stamp(returned.created_at),
                                     **({'reason': returned.data['reason']} if internal else {})}
    return result


def _related(s, store, order_ids):
    payments, refunds, returns = defaultdict(list), defaultdict(list), {}
    if order_ids:
        for model, by_order in ((LedgerPayment, payments), (LedgerRefund, refunds)):
            for row in s.scalars(select(model).where(
                    model.store == store, model.order_id.in_(order_ids)).order_by(model.created_at, model.id)):
                by_order[row.order_id].append(row)
        for row in s.scalars(select(OperationRecord).where(
                OperationRecord.store == store, OperationRecord.kind == 'settle.return',
                OperationRecord.subject.in_(order_ids))):
            returns[row.subject] = row
    return payments, refunds, returns


def items(s, actor, aid=None):
    current, _, query = schedule.scoped(s, actor)
    manager = current.role == 'manager'
    role_mapping.require_permission(s, current, 'ledger.view' if manager else 'appointment.view')
    if aid is not None:
        query = query.where(Appointment.id == aid)
    # The left join is also the pending queue. Finishing an appointment writes no money facts.
    query = query.where(Appointment.status == 'completed').outerjoin(LedgerOrder, and_(
        LedgerOrder.store == current.store, LedgerOrder.customer == Appointment.customer,
        LedgerOrder.data['appointmentId'].as_string() == Appointment.id))
    visits = s.execute(query.add_columns(LedgerOrder).order_by(
        LedgerOrder.id.is_not(None), Appointment.service_completed_at.desc(), Appointment.id)).all()
    if current.role == 'staff':
        return [{'appointmentId': a.id, 'serviceName': a.data['serviceName'],
                 'completedAt': _stamp(a.service_completed_at or a.end),
                 'status': 'settled' if order else 'pending'} for a, order in visits]

    payments, refunds, returns = _related(s, current.store, [o.id for _, o in visits if o])
    pending = [a for a, o in visits if not o] if manager else []
    customers, services = {}, {}
    if pending:
        customers = {p.id: p for p in s.scalars(select(Person).where(
            Person.store == current.store, Person.id.in_({a.customer for a in pending})))}
        services = {x.id: x for x in s.scalars(select(Service).where(
            Service.store == current.store, Service.id.in_({str(a.data.get('service')) for a in pending})))}
    rows = []
    for a, order in visits:
        row = {'appointmentId': a.id, 'serviceName': a.data.get('serviceName'),
               'customerName': a.data.get('customerName'), 'staffName': a.data.get('staffName'),
               'version': a.revision, 'completedAt': _stamp(a.service_completed_at or a.end),
               'priceFen': a.data.get('priceFen'), 'status': 'pending'}
        if order:
            row.update(serviceName=order.data['serviceName'], priceFen=order.amount_fen)
            row.update(_receipt(order, payments[order.id], refunds[order.id], returns.get(order.id), manager))
        elif manager:
            service = services.get(str(a.data.get('service')))
            row.update(currentPriceFen=service.data.get('priceFen') if service else None,
                       plannedCardId=(a.data.get('plannedCard') or {}).get('id'),
                       cards=_card_options(customers.get(a.customer), a))
        rows.append(row)
    return rows


def _snapshot(s, actor, aid, data):
    a = s.scalar(select(Appointment).where(
        Appointment.store == actor.store, Appointment.id == aid).with_for_update())
    if not a:
        booking.fail('NOT_FOUND', '本店没有此预约', 404)
    if a.status != 'completed':
        booking.fail('NOT_COMPLETED', '服务尚未完成，不能结算')
    if a.revision != data['version'] or a.data.get('priceFen') != data['priceFen']:
        booking.fail('STALE', '预约版本或价格已变化，请刷新核对')
    service = s.get(Service, str(a.data.get('service')), with_for_update=True)
    customer = s.get(Person, a.customer, with_for_update=True)
    if not service or service.store != actor.store or not customer or customer.store != actor.store or customer.role != 'customer':
        booking.fail('INVALID_SETTLEMENT', '预约的顾客或项目不属于本店')
    if (a.data.get('customer') != a.customer or a.data.get('staff') != a.staff
            or type(a.data.get('priceFen')) is not int):
        booking.fail('INVALID_SETTLEMENT', '预约资料不一致，请先核实')
    item = items(s, actor, aid)[0]
    action, amount = data['action'], data['amountFen']
    if action in ('cash', 'pass', 'waiver') and item['status'] != 'pending':
        booking.fail('ALREADY_SETTLED', '该预约已有结算结论，请查看原单')
    if action in ('waiver', 'refund', 'return') and not data['reason']:
        booking.fail('REASON_REQUIRED', '免单、退款或退次必须填写原因', 422)
    if data['voucher'] and action != 'cash' or data['cardId'] and action != 'pass':
        booking.fail('INVALID_SETTLEMENT', '当前操作不接受此凭证或次卡', 422)
    if action not in ('cash', 'refund') and amount != 0:
        booking.fail('INVALID_SETTLEMENT', '次卡及免单操作的现金金额须为零', 422)
    usage = None
    if action == 'cash':
        if amount <= 0 or amount != a.data['priceFen']:
            booking.fail('INVALID_AMOUNT', '请按预约原价核对实际收款', 422)
        if item.get('plannedCardId') and not data['reason']:
            booking.fail('REASON_REQUIRED', '原计划使用次卡，请注明改收现金的原因', 422)
    elif action == 'refund':
        if item.get('method') != 'cash' or not 0 < amount <= item['netFen']:
            booking.fail('INVALID_AMOUNT', '请核对原单实收与可退余额', 422)
    elif action in ('pass', 'return'):
        if action == 'return' and item['status'] != 'redeemed':
            booking.fail('NOT_REDEEMED', '没有可退回的原核销记录')
        original = item['usage']['cardId'] if action == 'return' else None
        card = next((c for c in _card_options(customer, a, returning=original)
                     if c['id'] == (original or data['cardId'])), None)
        if not card:
            booking.fail('CARD_CHANGED', '原次卡不可用，请核对卡号、次数、项目和有效期')
        usage = {'cardId': card['id'], 'before': card['remaining'],
                 'after': card['remaining'] + (1 if original else -1), 'validThrough': card['validThrough']}
    return customer, {'item': item, 'input': data, 'usage': usage, 'customer': customer.id,
                      'service': service.id, 'staff': a.staff, 'plannedCard': a.data.get('plannedCard')}


def review(s, actor, aid, data):
    actor = _writer(s, actor)
    _, snapshot = _snapshot(s, actor, aid, data)
    now = booking.now()
    expires = (now + timedelta(minutes=10)).isoformat()
    row = OperationRecord(id=booking.uid(), store=actor.store, actor=actor.id, kind='settle.review',
                          subject=aid, status='open', data={'snapshot': snapshot, 'expires': expires},
                          created_at=now, updated_at=now)
    s.add(row)
    s.flush()
    return {'reviewId': row.id, 'expires': expires, 'item': snapshot['item'],
            'input': data, 'usage': snapshot['usage']}


def _apply(s, actor, snapshot, review_id):
    item, data, usage = snapshot['item'], snapshot['input'], snapshot['usage']
    aid, action, now = item['appointmentId'], data['action'], booking.now()
    if action in ('cash', 'pass', 'waiver'):
        order = LedgerOrder(
            id=ledger.derived_id('VISIT', actor.store, aid), store=actor.store,
            customer=snapshot['customer'], amount_fen=item['priceFen'], created_at=now,
            data={'appointmentId': aid, 'appointmentVersion': item['version'], 'reviewId': review_id,
                  'serviceId': snapshot['service'], 'serviceName': item['serviceName'],
                  'settlementMethod': action, 'operator': actor.id, 'reason': data['reason'],
                  'currentPriceFen': item['currentPriceFen'], 'usage': usage})
        s.add(order)
        s.flush()
        if action == 'cash':
            ledger.record_payment(s, actor, order.id, {
                'amountFen': data['amountFen'], 'channel': 'cash',
                'voucher': data['voucher'], 'requestKey': review_id}, reviewed=True)
        order_id = order.id
    else:
        order_id = item['orderId']
        if action == 'refund':
            ledger.record_refund(s, actor, order_id, {
                'paymentId': item['payments'][0]['id'], 'amountFen': data['amountFen'],
                'reason': data['reason'], 'requestKey': review_id}, reviewed=True)
        else:
            s.add(OperationRecord(
                id=ledger.derived_id('RESTORE', actor.store, order_id),
                store=actor.store, actor=actor.id, kind='settle.return', subject=order_id,
                status='done', data={'usage': usage, 'reviewId': review_id, 'reason': data['reason']},
                created_at=now, updated_at=now))
    s.add(Event(id=booking.uid(), actor=actor.id, store=actor.store, kind='ledger.settle.' + action,
                data={'appointment': aid, 'order': order_id, 'review': review_id,
                      'amountFen': data['amountFen'], 'usage': usage}))
    s.flush()


def confirm(s, actor, aid, review_id, key):
    actor = _writer(s, actor)
    row = s.get(OperationRecord, review_id, with_for_update=True)
    if (not row or row.kind != 'settle.review' or row.store != actor.store
            or row.actor != actor.id or row.subject != aid):
        booking.fail('NOT_FOUND', '核对单不存在或无权操作', 404)
    if row.status == 'done':
        if row.data['requestKey'] != key:
            booking.fail('ALREADY_CONFIRMED', '该核对单已提交，请查看原单')
        return row.data['result']
    used = s.scalar(select(OperationRecord.id).where(
        OperationRecord.store == actor.store, OperationRecord.actor == actor.id,
        OperationRecord.kind == 'settle.review', OperationRecord.data['requestKey'].as_string() == key))
    if used:
        booking.fail('KEY_REUSED', '本次请求标识已用于另一张核对单')
    if row.status != 'open' or datetime.fromisoformat(row.data['expires']) <= booking.now():
        booking.fail('EXPIRED', '核对单已过期，请重新核对')
    previous = row.data['snapshot']
    customer, snapshot = _snapshot(s, actor, aid, previous['input'])
    if previous != snapshot:
        booking.fail('STALE', '预约、价格、次卡或账本已变化，请刷新后重新核对')
    usage = snapshot['usage']
    if usage:
        customer.data = {**customer.data, 'cards': [
            {**card, 'remaining': usage['after']} if isinstance(card, dict) and str(card.get('id')) == usage['cardId']
            else card for card in customer.data['cards']]}
    _apply(s, actor, snapshot, review_id)
    result = items(s, actor, aid)[0]
    row.status, row.version, row.updated_at = 'done', row.version + 1, booking.now()
    row.data = {**row.data, 'requestKey': key, 'result': result}
    s.flush()
    return result
