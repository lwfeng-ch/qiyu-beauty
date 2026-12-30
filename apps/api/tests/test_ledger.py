from sqlalchemy import select
from app.db import Session
from app.db.models import Person, Event, LedgerRefund
from conftest import auth


def create_order(client, h, **extra):
    r = client.post('/ledger/orders', headers=h, json={'serviceId': '1', 'customer': 'C1', **extra})
    assert r.status_code == 200, r.text
    return r.json()


def pay(client, h, order_id, amount, **extra):
    return client.post(f'/ledger/orders/{order_id}/payments', headers=h,
                       json={'amountFen': amount, **extra})


def test_order_payment_idempotent_and_summary(client):
    m = auth(client, 'M1')
    order = create_order(client, m, requestKey='ord-1', note='现金单')
    assert order['amountFen'] > 0
    assert order['status'] == 'unpaid'
    replay = create_order(client, m, requestKey='ord-1', note='现金单')
    assert replay['id'] == order['id']

    first = pay(client, m, order['id'], 10000, channel='cash', voucher='V-1', requestKey='pay-1')
    assert first.status_code == 200, first.text
    assert first.json()['order']['status'] == 'partial_paid'
    assert first.json()['payment']['amountFen'] == 10000
    second = pay(client, m, order['id'], order['amountFen'] - 10000, channel='wechat', voucher='V-2', requestKey='pay-2')
    assert second.status_code == 200, second.text
    assert second.json()['order']['status'] == 'paid'
    replay_pay = pay(client, m, order['id'], 10000, channel='cash', voucher='V-1', requestKey='pay-1')
    assert replay_pay.status_code == 200, replay_pay.text
    assert replay_pay.json()['payment']['id'] == first.json()['payment']['id']

    summary = client.get('/ledger/summary', headers=m)
    assert summary.status_code == 200, summary.text
    data = summary.json()
    assert data['paidFen'] == order['amountFen']
    assert data['refundedFen'] == 0
    assert data['statusCounts']['paid'] == 1


def test_refund_rules_and_over_refund(client):
    m = auth(client, 'M1')
    order = create_order(client, m, requestKey='ord-refund')
    no_payment = client.post(f"/ledger/orders/{order['id']}/refunds", headers=m,
                             json={'amountFen': 100, 'reason': '未收款退款'})
    assert no_payment.status_code == 422, no_payment.text
    over = pay(client, m, order['id'], order['amountFen'] + 1, voucher='OVER-1', requestKey='over-1')
    assert over.status_code == 422, over.text
    paid = pay(client, m, order['id'], 10000, voucher='R-1', requestKey='refund-pay')
    assert paid.status_code == 200, paid.text
    first = client.post(f"/ledger/orders/{order['id']}/refunds", headers=m,
                        json={'amountFen': 4000, 'reason': '部分退款', 'requestKey': 'ref-1'})
    assert first.status_code == 200, first.text
    assert first.json()['order']['status'] == 'partial_refund'
    second = client.post(f"/ledger/orders/{order['id']}/refunds", headers=m,
                         json={'amountFen': 6000, 'reason': '退完余额', 'requestKey': 'ref-2'})
    assert second.status_code == 200, second.text
    assert second.json()['order']['status'] == 'refunded'
    extra = client.post(f"/ledger/orders/{order['id']}/refunds", headers=m,
                        json={'amountFen': 1, 'reason': '超额', 'requestKey': 'ref-3'})
    assert extra.status_code == 422, extra.text
    replay = client.post(f"/ledger/orders/{order['id']}/refunds", headers=m,
                         json={'amountFen': 4000, 'reason': '部分退款', 'requestKey': 'ref-1'})
    assert replay.status_code == 200 and replay.json()['refund']['id'] == first.json()['refund']['id']
    summary = client.get('/ledger/summary', headers=m).json()
    assert summary['paidFen'] == 10000 and summary['refundedFen'] == 10000 and summary['netFen'] == 0
    with Session() as s:
        assert len(list(s.scalars(select(LedgerRefund)))) == 2
        assert s.scalar(select(Event).where(Event.kind == 'ledger.refund.recorded')) is not None


def test_voucher_duplicate_permission_and_store_isolation(client):
    m = auth(client, 'M1')
    order = create_order(client, m, requestKey='ord-iso')
    p1 = pay(client, m, order['id'], 5000, voucher='DUP-1', requestKey='dup-1')
    assert p1.status_code == 200, p1.text
    p2 = pay(client, m, order['id'], 5000, voucher='DUP-1', requestKey='dup-2')
    assert p2.status_code == 409, p2.text

    customer = auth(client, 'C1')
    staff = auth(client, 'E1')
    assert client.get('/ledger/orders', headers=customer).status_code == 403
    assert client.post('/ledger/orders', headers=customer, json={'serviceId': '1'}).status_code == 403
    assert client.get('/ledger/orders', headers=staff).status_code == 403

    other_store = auth(client, 'MH2')
    assert client.get(f"/ledger/orders/{order['id']}", headers=other_store).status_code == 404

    with Session.begin() as s:
        s.add(Person(id='FD1', store='H1', name='前台小周', role='manager', can_book=False,
                     can_manage_access=False, role_code='front_desk', data={}))
    front = auth(client, 'FD1')
    me = client.get('/me', headers=front).json()
    assert 'ledger.view' in me['permissions'] and 'ledger.write' not in me['permissions']
    assert client.get('/ledger/orders', headers=front).status_code == 200
    assert client.post('/ledger/orders', headers=front, json={'serviceId': '1'}).status_code == 403
    assert client.get('/ledger/summary', headers=front).status_code == 200
