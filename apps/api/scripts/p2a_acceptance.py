# -*- coding: utf-8 -*-
"""P2a quick acceptance: trade ledger and reconciliation against qiyu_test (repeatable)."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ['DATABASE_URL'] = 'postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu_test'
os.environ['DEV_LOGIN'] = 'true'
os.environ['MODEL_MODE'] = 'stub'
os.environ.setdefault('PUBLISH_STORAGE_DIR', str(Path(tempfile.gettempdir()) / 'qiyu-p2a-accept-publishing'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app
from app.db import Session
from app.db.models import Person
from app.db.seed import seed


def login(client, account):
    r = client.post('/dev/login', json={'account': account, 'password': 'qiyu-demo'})
    assert r.status_code == 200, (account, r.status_code, r.text)
    return {'Authorization': 'Bearer ' + r.json()['token']}


def main():
    seed()
    with Session.begin() as s:
        p = s.get(Person, 'P2A_F1')
        if p is None:
            s.add(Person(id='P2A_F1', store='H1', name='前台样例', role='manager', can_book=False,
                         can_manage_access=False, role_code='front_desk', data={}))
        else:
            p.role_code = 'front_desk'
            p.active = True
    client = TestClient(app)
    m = login(client, 'M1')
    f = login(client, 'P2A_F1')

    order_resp = client.post('/ledger/orders', headers=m,
                             json={'serviceId': '1', 'customer': 'C1', 'note': '验收单', 'requestKey': 'p2a-acc-ord'})
    assert order_resp.status_code == 200, order_resp.text
    order = order_resp.json()
    oid = order['id']
    assert order['status'] == 'unpaid' and order['amountFen'] > 0
    replay = client.post('/ledger/orders', headers=m,
                         json={'serviceId': '1', 'customer': 'C1', 'note': '验收单', 'requestKey': 'p2a-acc-ord'})
    assert replay.status_code == 200 and replay.json()['id'] == oid

    pay1 = client.post('/ledger/orders/' + oid + '/payments', headers=m,
                       json={'amountFen': 10000, 'channel': 'cash', 'voucher': 'P2A-V1', 'requestKey': 'p2a-acc-pay1'})
    assert pay1.status_code == 200, pay1.text
    assert pay1.json()['payment']['amountFen'] == 10000
    pay2 = client.post('/ledger/orders/' + oid + '/payments', headers=m,
                       json={'amountFen': 5000, 'channel': 'wechat', 'voucher': 'P2A-V2', 'requestKey': 'p2a-acc-pay2'})
    assert pay2.status_code == 200, pay2.text
    pay_replay = client.post('/ledger/orders/' + oid + '/payments', headers=m,
                             json={'amountFen': 10000, 'channel': 'cash', 'voucher': 'P2A-V1', 'requestKey': 'p2a-acc-pay1'})
    assert pay_replay.status_code == 200 and pay_replay.json()['payment']['id'] == pay1.json()['payment']['id']
    dup = client.post('/ledger/orders/' + oid + '/payments', headers=m,
                      json={'amountFen': 1000, 'voucher': 'P2A-V1', 'requestKey': 'p2a-acc-dup'})
    assert dup.status_code == 409, dup.text

    refund1 = client.post('/ledger/orders/' + oid + '/refunds', headers=m,
                          json={'amountFen': 4000, 'reason': '部分退款', 'requestKey': 'p2a-acc-ref1'})
    assert refund1.status_code == 200, refund1.text
    refund2 = client.post('/ledger/orders/' + oid + '/refunds', headers=m,
                          json={'amountFen': 11000, 'reason': '退完余额', 'requestKey': 'p2a-acc-ref2'})
    assert refund2.status_code == 200, refund2.text
    assert refund2.json()['order']['status'] == 'refunded'
    over = client.post('/ledger/orders/' + oid + '/refunds', headers=m,
                       json={'amountFen': 1, 'reason': '超额', 'requestKey': 'p2a-acc-ref3'})
    assert over.status_code == 422, over.text

    assert client.get('/ledger/orders', headers=login(client, 'C1')).status_code == 403
    assert client.get('/ledger/orders', headers=login(client, 'E1')).status_code == 403
    assert client.get('/ledger/orders', headers=f).status_code == 200
    assert client.get('/ledger/summary', headers=f).status_code == 200
    fwrite = client.post('/ledger/orders', headers=f, json={'serviceId': '1', 'requestKey': 'p2a-acc-fd'})
    assert fwrite.status_code == 403, fwrite.text
    other = client.get('/ledger/orders/' + oid, headers=login(client, 'MH2'))
    assert other.status_code == 404, other.text

    csv_text = ('voucher,amountFen,channel\n'
                'P2A-V1,10000,cash\n'
                'P2A-V2,4000,wechat\n'
                'P2A-VX,3000,alipay\n'
                'P2A-V1,10000,cash\n')
    rec = client.post('/ledger/reconciliations/import', headers=m,
                      json={'sourceName': '验收CSV', 'csvText': csv_text, 'requestKey': 'p2a-acc-rec'})
    assert rec.status_code == 200, rec.text
    rec = rec.json()
    assert rec['rows'] == 4 and rec['uniqueVouchers'] == 3 and rec['duplicates'] == ['P2A-V1']
    matched = [x['voucher'] for x in rec['matched']]
    assert 'P2A-V1' in matched, matched
    mismatched = {x['voucher']: x for x in rec['mismatched']}
    assert mismatched['P2A-V2']['statementFen'] == 4000 and mismatched['P2A-V2']['ledgerFen'] == 5000
    assert 'P2A-VX' in [x['voucher'] for x in rec['missingInLedger']]
    rec2 = client.post('/ledger/reconciliations/import', headers=m,
                       json={'sourceName': '验收CSV', 'csvText': csv_text, 'requestKey': 'p2a-acc-rec'})
    assert rec2.status_code == 200 and rec2.json()['id'] == rec['id']
    bad = client.post('/ledger/reconciliations/import', headers=m,
                      json={'sourceName': 'bad', 'csvText': 'voucher,amountFen\nP2A-V1,12.5\n', 'requestKey': 'p2a-acc-bad'})
    assert bad.status_code == 422, bad.text
    assert client.post('/ledger/reconciliations/import', headers=login(client, 'E1'),
                       json={'csvText': csv_text}).status_code == 403

    summary = client.get('/ledger/summary', headers=m).json()
    assert summary['paidFen'] >= 15000 and summary['refundedFen'] >= 15000
    assert 'ordersCount' in summary and 'statusCounts' in summary
    print(json.dumps({
        'ok': True,
        'orderId': oid,
        'orderAmountFen': order['amountFen'],
        'orderStatusAfterRefunds': refund2.json()['order']['status'],
        'overRefundStatus': over.status_code,
        'duplicateVoucherStatus': dup.status_code,
        'customerListStatus': 403,
        'frontDeskListStatus': 200,
        'frontDeskWriteStatus': 403,
        'reconciliation': {'id': rec['id'], 'rows': rec['rows'], 'duplicates': rec['duplicates'],
                           'matched': matched, 'mismatched': [x['voucher'] for x in rec['mismatched']],
                           'missingInLedger': [x['voucher'] for x in rec['missingInLedger']]},
        'badCsvStatus': bad.status_code,
        'summary': summary,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
