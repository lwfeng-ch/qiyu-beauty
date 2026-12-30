"""Append-only store trade ledger: orders, payments, refunds; amounts in integer fen."""
from hashlib import sha256
from sqlalchemy import select, func
from app.db.models import Person, Service, LedgerOrder, LedgerPayment, LedgerRefund, Event
from app.services import booking, role_mapping

MAX_AMOUNT_FEN = 100_000_000


def derived_id(prefix, *parts):
    key = parts[-1]
    if key:
        digest = sha256('|'.join(str(p) for p in parts).encode('utf-8')).hexdigest()[:24]
        return f'{prefix}-{digest}'
    return f'{prefix}-{booking.uid()[:24]}'


def _key(value):
    text = (value or '').strip()
    return text or None


def _tz(value):
    return value.isoformat() if value else None


def get_order(s, actor, order_id):
    order = s.get(LedgerOrder, order_id)
    if not order or order.store != actor.store:
        booking.fail('NOT_FOUND', '订单不存在', 404)
    return order


def _sums(s, order_id):
    paid = s.scalar(select(func.coalesce(func.sum(LedgerPayment.amount_fen), 0)).where(LedgerPayment.order_id == order_id))
    refunded = s.scalar(select(func.coalesce(func.sum(LedgerRefund.amount_fen), 0)).where(LedgerRefund.order_id == order_id))
    return int(paid or 0), int(refunded or 0)


def _status(order, paid, refunded):
    if paid == 0:
        return 'unpaid'
    if refunded >= paid:
        return 'refunded'
    if refunded > 0:
        return 'partial_refund'
    if paid < order.amount_fen:
        return 'partial_paid'
    return 'paid'


def order_view(s, order):
    paid, refunded = _sums(s, order.id)
    data = order.data or {}
    return {'id': order.id, 'store': order.store, 'customer': order.customer,
            'serviceId': data.get('serviceId'), 'serviceName': data.get('serviceName'),
            'amountFen': order.amount_fen, 'paidFen': paid, 'refundedFen': refunded,
            'netFen': paid - refunded, 'status': _status(order, paid, refunded),
            'note': data.get('note'), 'createdAt': _tz(order.created_at)}


def payment_view(payment):
    data = payment.data or {}
    return {'id': payment.id, 'orderId': payment.order_id, 'amountFen': payment.amount_fen,
            'channel': payment.channel, 'voucher': payment.voucher, 'note': data.get('note'),
            'createdAt': _tz(payment.created_at)}


def refund_view(refund):
    data = refund.data or {}
    return {'id': refund.id, 'orderId': refund.order_id, 'paymentId': refund.payment_id,
            'amountFen': refund.amount_fen, 'reason': refund.reason, 'note': data.get('note'),
            'createdAt': _tz(refund.created_at)}


def list_orders(s, actor):
    rows = s.scalars(select(LedgerOrder).where(LedgerOrder.store == actor.store)
                     .order_by(LedgerOrder.created_at.desc(), LedgerOrder.id.desc()).limit(200))
    return [order_view(s, row) for row in rows]


def create_order(s, actor, data):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'ledger.write')
    key = _key(data.get('requestKey'))
    oid = derived_id('ORD', actor.store, key or booking.uid())
    existing = s.get(LedgerOrder, oid)
    if existing:
        return order_view(s, existing)
    service = s.get(Service, data['serviceId'])
    if not service or service.store != actor.store:
        booking.fail('INVALID_LEDGER', '服务项目不存在或不属于本店', 422)
    if not (service.data or {}).get('active', False):
        booking.fail('INVALID_LEDGER', '服务项目已停用，不能登记订单', 422)
    customer = data.get('customer')
    if customer:
        person = s.get(Person, customer)
        if not person or person.store != actor.store or person.role != 'customer':
            booking.fail('INVALID_LEDGER', '顾客不存在或不属于本店', 422)
    amount = int((service.data or {}).get('priceFen') or 0)
    if not 0 <= amount <= MAX_AMOUNT_FEN:
        booking.fail('INVALID_LEDGER', '服务项目价格异常，不能登记订单', 422)
    order = LedgerOrder(id=oid, store=actor.store, customer=customer, amount_fen=amount,
                        data={'serviceId': service.id, 'serviceName': (service.data or {}).get('name'),
                              'note': data.get('note'), 'requestKey': key, 'operator': actor.id},
                        created_at=booking.now())
    s.add(order)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='ledger.order.created', store=actor.store,
                data={'order': order.id, 'amountFen': amount, 'serviceId': service.id}))
    return order_view(s, order)


def record_payment(s, actor, order_id, data):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'ledger.write')
    order = get_order(s, actor, order_id)
    key = _key(data.get('requestKey'))
    pid = derived_id('PAY', actor.store, order.id, key or booking.uid())
    existing = s.get(LedgerPayment, pid)
    if existing:
        return {'payment': payment_view(existing), 'order': order_view(s, order)}
    amount = int(data['amountFen'])
    if amount <= 0 or amount > MAX_AMOUNT_FEN:
        booking.fail('INVALID_LEDGER', '收款金额必须为正整数分', 422)
    paid, _ = _sums(s, order.id)
    if paid + amount > order.amount_fen:
        booking.fail('PAYMENT_EXCEEDS_ORDER', '收款金额超过订单金额', 422)
    voucher = _key(data.get('voucher'))
    if voucher:
        dup = s.scalar(select(LedgerPayment).where(LedgerPayment.store == actor.store, LedgerPayment.voucher == voucher))
        if dup:
            booking.fail('DUPLICATE_VOUCHER', '凭证号已登记', 409)
    payment = LedgerPayment(id=pid, order_id=order.id, store=actor.store, amount_fen=amount,
                            channel=_key(data.get('channel')), voucher=voucher,
                            data={'requestKey': key, 'note': data.get('note'), 'operator': actor.id},
                            created_at=booking.now())
    s.add(payment)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='ledger.payment.recorded', store=actor.store,
                data={'order': order.id, 'payment': payment.id, 'amountFen': amount}))
    return {'payment': payment_view(payment), 'order': order_view(s, order)}


def record_refund(s, actor, order_id, data):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'ledger.write')
    order = get_order(s, actor, order_id)
    key = _key(data.get('requestKey'))
    rid = derived_id('REF', actor.store, order.id, key or booking.uid())
    existing = s.get(LedgerRefund, rid)
    if existing:
        return {'refund': refund_view(existing), 'order': order_view(s, order)}
    amount = int(data['amountFen'])
    if amount <= 0 or amount > MAX_AMOUNT_FEN:
        booking.fail('INVALID_LEDGER', '退款金额必须为正整数分', 422)
    reason = (data.get('reason') or '').strip()
    if not reason:
        booking.fail('INVALID_LEDGER', '退款必须填写原因', 422)
    payment_id = data.get('paymentId')
    if payment_id:
        source = s.get(LedgerPayment, payment_id)
        if not source or source.order_id != order.id:
            booking.fail('INVALID_LEDGER', '退款关联的收款记录不属于该订单', 422)
    paid, refunded = _sums(s, order.id)
    if paid == 0:
        booking.fail('REFUND_WITHOUT_PAYMENT', '订单尚未收款，不能登记退款', 422)
    if refunded + amount > paid:
        booking.fail('REFUND_EXCEEDS_PAID', '退款金额超过订单实收金额', 422)
    refund = LedgerRefund(id=rid, order_id=order.id, payment_id=payment_id, store=actor.store,
                          amount_fen=amount, reason=reason,
                          data={'requestKey': key, 'note': data.get('note'), 'operator': actor.id},
                          created_at=booking.now())
    s.add(refund)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='ledger.refund.recorded', store=actor.store,
                data={'order': order.id, 'refund': refund.id, 'amountFen': amount}))
    return {'refund': refund_view(refund), 'order': order_view(s, order)}


def summary(s, actor):
    orders = list(s.scalars(select(LedgerOrder).where(LedgerOrder.store == actor.store)))
    paid_rows = s.execute(select(LedgerPayment.order_id, func.coalesce(func.sum(LedgerPayment.amount_fen), 0))
                          .where(LedgerPayment.store == actor.store).group_by(LedgerPayment.order_id)).all()
    refund_rows = s.execute(select(LedgerRefund.order_id, func.coalesce(func.sum(LedgerRefund.amount_fen), 0))
                            .where(LedgerRefund.store == actor.store).group_by(LedgerRefund.order_id)).all()
    paid_by = {row[0]: int(row[1] or 0) for row in paid_rows}
    refund_by = {row[0]: int(row[1] or 0) for row in refund_rows}
    counts = {'unpaid': 0, 'partial_paid': 0, 'paid': 0, 'partial_refund': 0, 'refunded': 0}
    total_paid = total_refunded = 0
    for order in orders:
        paid = paid_by.get(order.id, 0)
        refunded = refund_by.get(order.id, 0)
        total_paid += paid
        total_refunded += refunded
        counts[_status(order, paid, refunded)] += 1
    return {'ordersCount': len(orders), 'paidFen': total_paid, 'refundedFen': total_refunded,
            'netFen': total_paid - total_refunded, 'statusCounts': counts}
