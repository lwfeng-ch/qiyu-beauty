"""Append-only store trade ledger: orders, payments, refunds; amounts in integer fen."""
from datetime import datetime, time, timedelta
from hashlib import sha256
import json
from sqlalchemy import select, func
from app.db.models import Person, Service, LedgerOrder, LedgerPayment, LedgerRefund, Event
from app.db.operations import OperationRecord
from app.services import booking, reconciliation, role_mapping, schedule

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


def order_status(order, paid, refunded, returned=False):
    method = (order.data or {}).get('settlementMethod')
    if method == 'pass':
        return 'returned' if returned else 'redeemed'
    if method == 'waiver':
        return 'waived'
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
    returned = (data.get('settlementMethod') == 'pass'
                and s.get(OperationRecord, derived_id('RESTORE', order.store, order.id)) is not None)
    return {'id': order.id, 'store': order.store, 'customer': order.customer,
            'appointmentId': data.get('appointmentId'), 'method': data.get('settlementMethod'),
            'serviceId': data.get('serviceId'), 'serviceName': data.get('serviceName'),
            'amountFen': order.amount_fen, 'paidFen': paid, 'refundedFen': refunded,
            'netFen': paid - refunded, 'status': order_status(order, paid, refunded, returned),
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


def record_payment(s, actor, order_id, data, *, reviewed=False):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'ledger.write')
    order = get_order(s, actor, order_id)
    if order.data.get('appointmentId') and not reviewed:
        booking.fail('REVIEW_REQUIRED', '关联预约需在完工结算中核对')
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


def record_refund(s, actor, order_id, data, *, reviewed=False):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'ledger.write')
    order = get_order(s, actor, order_id)
    if order.data.get('appointmentId') and not reviewed:
        booking.fail('REVIEW_REQUIRED', '关联预约需在完工结算中核对')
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
    returned = set(s.scalars(select(OperationRecord.subject).where(
        OperationRecord.store == actor.store, OperationRecord.kind == 'settle.return')))
    total_paid = total_refunded = 0
    for order in orders:
        paid = paid_by.get(order.id, 0)
        refunded = refund_by.get(order.id, 0)
        total_paid += paid
        total_refunded += refunded
        status = order_status(order, paid, refunded, order.id in returned)
        counts[status] = counts.get(status, 0) + 1
    return {'ordersCount': len(orders), 'paidFen': total_paid, 'refundedFen': total_refunded,
            'netFen': total_paid - total_refunded, 'statusCounts': counts}


def shift(s, actor, day=None, start='00:00', end='24:00'):
    """Cash flows follow their own timestamps, including refunds on later business days."""
    role_mapping.require_permission(s, actor, 'ledger.view')
    today = booking.now().astimezone(schedule.ZONE).date()
    day = day or today
    if day > today or day.year < 1900:
        booking.fail('INVALID_SHIFT', '请选择已发生的营业日期', 422)
    midnight = datetime.combine(day, time.min, schedule.ZONE)
    try:
        lower = datetime.combine(day, datetime.strptime(start, '%H:%M').time(), schedule.ZONE)
        upper = (midnight + timedelta(days=1) if end == '24:00'
                 else datetime.combine(day, datetime.strptime(end, '%H:%M').time(), schedule.ZONE))
        if lower >= upper:
            raise ValueError
    except ValueError:
        booking.fail('INVALID_SHIFT', '请选择同一天内起止时间，结束可为 24:00', 422)
    rows = []
    for model, kind in ((LedgerPayment, 'payment'), (LedgerRefund, 'refund')):
        query = select(model, LedgerOrder).join(LedgerOrder, LedgerOrder.id == model.order_id).where(
            model.store == actor.store, LedgerOrder.store == actor.store,
            model.created_at >= lower, model.created_at < upper)
        for row, order in s.execute(query):
            rows.append({'id': row.id, 'kind': kind, 'orderId': order.id,
                         'appointmentId': order.data.get('appointmentId'), 'amountFen': row.amount_fen,
                         'time': row.created_at.astimezone(schedule.ZONE).isoformat(),
                         **({'voucher': row.voucher, 'channel': row.channel} if kind == 'payment' else
                            {'paymentId': row.payment_id, 'reason': row.reason})})
    rows.sort(key=lambda x: (x['time'], x['id']))
    paid = sum(r['amountFen'] for r in rows if r['kind'] == 'payment')
    refunded = sum(r['amountFen'] for r in rows if r['kind'] == 'refund')
    snapshot = {'day': day.isoformat(), 'start': start, 'end': end, 'paidFen': paid,
                'refundedFen': refunded, 'netFen': paid - refunded, 'rows': rows}
    digest = sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
    history = s.scalars(select(OperationRecord).where(
        OperationRecord.store == actor.store, OperationRecord.kind == 'settle.close',
        OperationRecord.subject == day.isoformat()).order_by(OperationRecord.created_at.desc()))
    return {**snapshot, 'snapshot': digest, 'history': [
        {'id': row.id, 'name': row.data['sourceName'], 'createdAt': _tz(row.created_at),
         'current': row.data['snapshot'] == digest} for row in history]}


def _shift_gaps(actual, body):
    """Keep individual differences even when opposite adjustments leave the total unchanged."""
    gaps = []
    rows = {(r['kind'], r['id']): r for r in actual['rows']}
    counts = {'payment': body.paidFen, 'refund': body.refundedFen}
    adjusted = {'payment': actual['paidFen'], 'refund': actual['refundedFen']}
    labels = {'payment': '实收', 'refund': '实退'}
    for line in body.lines:
        row = rows.pop((line.kind, line.id), None)
        if not row:
            booking.fail('INVALID_SHIFT_LINE', '流水不属于本班次或已重复填写', 422)
        counts[line.kind] -= line.countedFen
        if counts[line.kind] < 0:
            booking.fail('INVALID_SHIFT_LINE', '逐笔核对金额不能超过对应线下总额', 422)
        delta = line.countedFen - row['amountFen']
        if delta:
            adjusted[line.kind] += delta
            gaps.append({'label': labels[line.kind], 'flowId': row['id'], 'orderId': row['orderId'],
                         'statementFen': line.countedFen, 'ledgerFen': row['amountFen']})
    for kind, total, field in (('payment', body.paidFen, 'paidFen'), ('refund', body.refundedFen, 'refundedFen')):
        if total != adjusted[kind]:
            label = labels[kind] if adjusted[kind] == actual[field] else labels[kind] + '（仍有未定位差额）'
            gaps.append({'label': label, 'statementFen': total, 'ledgerFen': actual[field],
                         'remainingGapFen': total - adjusted[kind]})
    return gaps


def close_shift(s, actor, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'ledger.write')
    rid = derived_id('SHIFT', actor.store, actor.id, body.requestKey)
    prior = s.get(OperationRecord, rid)
    data = body.model_dump(mode='json')
    if prior:
        if prior.actor != actor.id or prior.store != actor.store or prior.data['request'] != data:
            booking.fail('KEY_REUSED', '请求标识已被另一份日结使用')
        return check_view(s, actor, rid)
    actual = shift(s, actor, body.day, body.start, body.end)
    if not body.confirmed or actual['snapshot'] != body.snapshot:
        booking.fail('STALE', '请刷新并重新确认本班次的收退款明细')
    if any(h['current'] for h in actual.pop('history')):
        booking.fail('ALREADY_CHECKED', '本班次已有核对记录，账本未变化，请查看原记录')
    gaps = _shift_gaps(actual, body)
    name = f'{body.day} · {body.start}–{body.end}'
    now = booking.now()
    s.add(OperationRecord(id=rid, kind='settle.close', actor=actor.id, store=actor.store,
                          subject=body.day.isoformat(), status='done', created_at=now, updated_at=now,
                          data={**actual, 'sourceName': name, 'request': data, 'shiftGaps': gaps}))
    s.add(Event(id=booking.uid(), actor=actor.id, store=actor.store, kind='ledger.shift.checked',
                data={'record': rid, 'differences': len(gaps)}))
    s.flush()
    return check_view(s, actor, rid)


def _differences(report):
    for key, label in (('mismatched', '金额差异'), ('missingInLedger', '账本缺失'),
                       ('missingInStatement', '对账缺失'), ('duplicates', '重复凭证'),
                       ('shiftGaps', '班次差异')):
        for index, entry in enumerate(report.get(key, [])):
            details = {'voucher': entry} if key == 'duplicates' else entry
            yield {'id': f'{key}-{index}', 'category': label, **details}


def check_view(s, actor, rid):
    role_mapping.require_permission(s, actor, 'ledger.view')
    if rid.startswith('SHIFT-'):
        row = s.get(OperationRecord, rid)
        if not row or row.store != actor.store or row.kind != 'settle.close':
            booking.fail('NOT_FOUND', '班次记录不存在', 404)
        report = row.data
        summary = {'paidFen': report['paidFen'], 'refundedFen': report['refundedFen'],
                   'actualPaidFen': report['request']['paidFen'], 'actualRefundedFen': report['request']['refundedFen'],
                   'entries': report['rows']}
    else:
        report = reconciliation.get_reconciliation(s, actor, rid)
        summary = {'statementTotalFen': report['statementTotalFen'], 'ledgerTotalFen': report['ledgerTotalFen']}
    issues = {r.data['issueId']: r for r in s.scalars(select(OperationRecord).where(
        OperationRecord.store == actor.store, OperationRecord.kind == 'settle.issue',
        OperationRecord.subject == rid))}
    entries = []
    for item in _differences(report):
        issue = issues.get(item['id'])
        entries.append({**item, 'status': issue.status if issue else 'open',
                        'version': issue.version if issue else 0,
                        'history': issue.data['history'] if issue else []})
    owners = [{'id': p.id, 'name': p.name} for p in s.scalars(select(Person).where(
        Person.store == actor.store, Person.active.is_(True), Person.role == 'manager').order_by(Person.name))
        if role_mapping.has_permission(p, 'ledger.view', s)]
    return {'id': rid, 'sourceName': report['sourceName'], 'issues': entries, 'owners': owners, **summary}


def update_issue(s, actor, rid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'ledger.write')
    check = check_view(s, actor, rid)
    item = next((x for x in check['issues'] if x['id'] == body.issueId), None)
    if not item:
        booking.fail('NOT_FOUND', '对账差异不存在', 404)
    if not body.confirmed or item['version'] != body.version or item['status'] == 'closed':
        booking.fail('STALE', '差异状态已变化，请刷新并重新核对')
    owner = next((p for p in check['owners'] if p['id'] == body.owner), None)
    if body.action == 'assign' and not owner:
        booking.fail('INVALID_OWNER', '请选择有本店账本查看权限的负责人', 422)
    if body.action == 'close' and (body.owner or item['status'] != 'assigned'):
        booking.fail('INVALID_STATE', '请先指派负责人，再复核结案')
    oid = derived_id('GAP', actor.store, rid, body.issueId)
    row = s.get(OperationRecord, oid)
    now = booking.now()
    if not row:
        row = OperationRecord(id=oid, store=actor.store, actor=actor.id, kind='settle.issue',
                              subject=rid, created_at=now)
        s.add(row)
    entry = {'action': body.action, 'actor': actor.name, 'at': now.astimezone(schedule.ZONE).isoformat(),
             'owner': owner, 'note': body.note}
    row.status = 'assigned' if body.action == 'assign' else 'closed'
    row.data = {'issueId': body.issueId, 'history': [*item['history'], entry]}
    row.version, row.updated_at = item['version'] + 1, now
    s.add(Event(id=booking.uid(), actor=actor.id, store=actor.store, kind='ledger.issue.' + body.action,
                data={'record': rid, 'issue': body.issueId, 'owner': body.owner, 'version': row.version}))
    s.flush()
    return check_view(s, actor, rid)
