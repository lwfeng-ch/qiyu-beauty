from sqlalchemy import select, func
from app.db import Session
from app.db.models import LedgerReconciliation, Event
from conftest import auth


def seed_ledger(client, h):
    order = client.post('/ledger/orders', headers=h, json={'serviceId': '1', 'customer': 'C1', 'requestKey': 'rec-order'})
    assert order.status_code == 200, order.text
    oid = order.json()['id']
    for voucher, amount in (('V-A', 10000), ('V-B', 5000), ('V-C', 4000)):
        r = client.post(f'/ledger/orders/{oid}/payments', headers=h,
                        json={'amountFen': amount, 'channel': 'cash', 'voucher': voucher, 'requestKey': 'rec-' + voucher})
        assert r.status_code == 200, r.text
    return oid


def test_reconciliation_dedup_differences_and_idempotency(client):
    m = auth(client, 'M1')
    seed_ledger(client, m)
    csv_text = 'voucher,amountFen,channel\nV-A,10000,cash\nV-B,4500,wechat\nV-X,3000,alipay\nV-A,10000,cash\n'
    r = client.post('/ledger/reconciliations/import', headers=m,
                    json={'sourceName': '收银机CSV', 'csvText': csv_text, 'requestKey': 'rec-1'})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out['rows'] == 4 and out['uniqueVouchers'] == 3
    assert out['duplicates'] == ['V-A']
    assert [x['voucher'] for x in out['matched']] == ['V-A']
    assert out['mismatched'][0]['voucher'] == 'V-B'
    assert out['mismatched'][0]['statementFen'] == 4500 and out['mismatched'][0]['ledgerFen'] == 5000
    assert [x['voucher'] for x in out['missingInLedger']] == ['V-X']
    assert [x['voucher'] for x in out['missingInStatement']] == ['V-C']
    assert out['matchedFen'] == 10000
    assert out['statementTotalFen'] == 17500 and out['ledgerTotalFen'] == 19000
    again = client.post('/ledger/reconciliations/import', headers=m,
                        json={'sourceName': '收银机CSV', 'csvText': csv_text, 'requestKey': 'rec-1'})
    assert again.status_code == 200 and again.json()['id'] == out['id']
    listing = client.get('/ledger/reconciliations', headers=m)
    assert listing.status_code == 200 and [x['id'] for x in listing.json()] == [out['id']]
    detail = client.get('/ledger/reconciliations/' + out['id'], headers=m)
    assert detail.status_code == 200 and detail.json()['matched'] == out['matched']
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(LedgerReconciliation)) == 1
        assert s.scalar(select(Event).where(Event.kind == 'ledger.reconciled')) is not None
    other = auth(client, 'MH2')
    assert client.get('/ledger/reconciliations/' + out['id'], headers=other).status_code == 404
    front = client.post('/ledger/reconciliations/import', headers=auth(client, 'E1'), json={'csvText': csv_text})
    assert front.status_code == 403


def test_reconciliation_invalid_csv_rolls_back(client):
    m = auth(client, 'M1')
    seed_ledger(client, m)
    cases = [
        '',
        'voucher,amountFen\nV-A,12.5\n',
        'foo,bar\n1,2\n',
        'voucher,amountFen\nV-A,0\n',
    ]
    for i, csv_text in enumerate(cases):
        r = client.post('/ledger/reconciliations/import', headers=m,
                        json={'sourceName': 'bad', 'csvText': csv_text, 'requestKey': 'bad-' + str(i)})
        assert r.status_code == 422, (i, r.status_code, r.text)
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(LedgerReconciliation)) == 0
