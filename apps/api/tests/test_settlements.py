from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from sqlalchemy import func, select

from app.db import Session
from app.db.models import Appointment, LedgerOrder, LedgerPayment, Person, Service
from app.db.operations import OperationRecord
from app.services import booking
from conftest import auth, body, q


def visit(client, complete=True, **options):
    h = auth(client)
    response = client.post('/appointments', headers=h, json=body(client, h, q(client, h, **options)))
    assert response.status_code == 200, response.text
    aid = response.json()['id']
    if complete:
        with Session.begin() as s:
            a = s.get(Appointment, aid)
            a.status, a.service_started_at, a.service_completed_at = 'completed', a.start, a.end
            a.revision = 4
    return '/settlements/' + aid


def propose(client, headers, path, action, **fields):
    return client.post(path + '/review', headers=headers, json={
        'action': action, 'version': 4, 'priceFen': 39800, **fields})


def confirm(client, headers, path, review, key='test', confirmed=True):
    assert review.status_code == 200, review.text
    return client.post(path + '/confirm', headers=headers, json={
        'reviewId': review.json()['reviewId'], 'confirmed': confirmed, 'requestKey': key})


def remaining():
    with Session() as s:
        return s.get(Person, 'C1').data['cards'][0]['remaining']


def test_redeem_and_restore_once_with_scoped_receipt(client):
    m, customer = auth(client, 'M1'), auth(client)
    path = visit(client)
    assert client.get('/settlements', headers=m).json()['items'][0]['status'] == 'pending'
    for person in ('C2', 'E2', 'MH2'):
        assert client.get(path, headers=auth(client, person)).status_code == 404
    for person in ('C1', 'E1'):
        assert propose(client, auth(client, person), path, 'pass', cardId='K1').status_code == 403
    assert propose(client, m, path, 'pass', cardId='unknown').status_code == 409
    first = propose(client, m, path, 'pass', cardId='K1')
    other = propose(client, m, path, 'pass', cardId='K1')
    assert remaining() == 2
    assert confirm(client, m, path, first, confirmed='true').status_code == 422
    assert confirm(client, m, path, first, confirmed=False).status_code == 422
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: confirm(client, m, path, first), range(2)))
    assert [r.status_code for r in results] == [200, 200], results[0].text
    receipt = results[0].json()
    assert receipt == results[1].json()
    assert receipt['usage']['after'] == remaining() == 1
    assert confirm(client, m, path, other, 'other').status_code == 409
    assert client.get('/ledger/summary', headers=m).json()['paidFen'] == 0
    url = '/ledger/orders/' + receipt['orderId']
    assert client.post(url + '/payments', headers=m, json={'amountFen': 100}).status_code == 409
    staff = client.get(path, headers=auth(client, 'E1')).json()
    assert set(staff) == {'serviceName', 'appointmentId', 'completedAt', 'status'}
    assert staff['status'] == 'settled'
    reverse = propose(client, m, path, 'return', reason='误核销')
    assert confirm(client, m, path, reverse, 'restore').json()['status'] == 'returned'
    assert confirm(client, m, path, reverse, 'restore').json()['restoration']['after'] == remaining() == 2
    assert propose(client, m, path, 'return', reason='再退').status_code == 409
    assert propose(client, m, path, 'pass', cardId='K1').status_code == 409
    personal = client.get(path, headers=customer).json()
    assert personal['status'] == 'returned' and '误核销' not in str(personal)
    assert client.get(url, headers=m).json()['status'] == 'returned'
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(LedgerOrder)) == 1
        assert s.scalar(select(func.count()).select_from(OperationRecord).where(
            OperationRecord.kind == 'settle.return')) == 1


def test_cash_review_snapshot_refunds_and_permissions(client):
    m = auth(client, 'M1')
    path = visit(client, allowExistingCard=False)
    with Session.begin() as s:
        s.add(Person(id='F1', role_code='front_desk', role='manager', store='H1', name='前台', data={}))
    front = auth(client, 'F1')
    assert client.get(path, headers=front).status_code == 200
    assert propose(client, front, path, 'cash', amountFen=39800).status_code == 403
    assert propose(client, m, path, 'pass', cardId='K1').status_code == 409
    assert propose(client, m, path, 'cash', amountFen=100).status_code == 422
    assert propose(client, m, path, 'cash', priceFen=1).status_code == 409
    stale = propose(client, m, path, 'cash', amountFen=39800)
    with Session.begin() as s:
        service = s.get(Service, '1')
        service.data = {**service.data, 'priceFen': 49900}
    assert confirm(client, m, path, stale).status_code == 409
    reviewed = propose(client, m, path, 'cash', amountFen=39800, voucher='cash-test')
    assert reviewed.json()['item']['currentPriceFen'] == 49900
    assert confirm(client, auth(client, 'MH2'), path, reviewed).status_code == 404
    paid = confirm(client, m, path, reviewed).json()
    assert paid['netFen'] == 39800 and paid['priceFen'] == 39800
    ledger = '/ledger/orders/' + paid['orderId']
    assert client.get(ledger, headers=m).json()['appointmentId'] == paid['appointmentId']
    assert client.post(ledger + '/refunds', headers=m, json={'amountFen': 1, 'reason': '越过核对'}).status_code == 409
    one = propose(client, m, path, 'refund', amountFen=100, reason='差价')
    two = propose(client, m, path, 'refund', amountFen=200, reason='退回')
    assert confirm(client, m, path, one).status_code == 409
    assert confirm(client, m, path, one, 'r1').json()['netFen'] == 39700
    assert confirm(client, m, path, one, 'r1').json()['status'] == 'partial_refund'
    assert confirm(client, m, path, two, 'r2').status_code == 409
    assert propose(client, m, path, 'refund', amountFen=39800, reason='超退').status_code == 422
    all_back = propose(client, m, path, 'refund', amountFen=39700, reason='退回')
    assert confirm(client, m, path, all_back, 'r3').json()['netFen'] == 0
    customer = client.get(path, headers=auth(client)).json()
    assert customer['status'] == 'refunded' and len(customer['refunds']) == 2
    assert 'cash-test' not in str(customer) and '差价' not in str(customer)
    assert remaining() == 2


def test_invalid_states_and_expiry(client, monkeypatch):
    m = auth(client, 'M1')
    path = visit(client, complete=False)
    assert client.get('/settlements', headers=m).json()['items'] == []
    assert propose(client, m, path, 'waiver', reason='体验').status_code == 409
    with Session.begin() as s:
        a = s.get(Appointment, path.split('/')[-1])
        a.status, a.service_started_at, a.service_completed_at = 'completed', a.start, a.end
        a.revision = 4
    assert propose(client, m, path, 'waiver', reason='  ').status_code == 422
    assert propose(client, m, path, 'waiver', reason='体验', version=2).status_code == 409
    assert propose(client, m, path, 'cash', amountFen=39800).status_code == 422
    trial = propose(client, m, path, 'waiver', reason='首单体验')
    later = booking.now() + timedelta(minutes=11)
    monkeypatch.setattr(booking, 'now', lambda: later)
    assert confirm(client, m, path, trial).status_code == 409
    stale = propose(client, m, path, 'pass', cardId='K1')
    with Session.begin() as s:
        customer = s.get(Person, 'C1')
        customer.data = {**customer.data, 'cards': [{**customer.data['cards'][0], 'remaining': 0}]}
    assert confirm(client, m, path, stale).status_code == 409
    reviewed = propose(client, m, path, 'waiver', reason='体验')
    receipt = confirm(client, m, path, reviewed).json()
    assert receipt['status'] == 'waived' and receipt['paidFen'] == 0
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(LedgerPayment)) == 0


def test_shift_snapshot_scope_and_refund_gaps(client, monkeypatch):
    manager = auth(client, 'M1')
    path = visit(client, allowExistingCard=False)
    paid = propose(client, manager, path, 'cash', amountFen=39800)
    assert confirm(client, manager, path, paid).status_code == 200
    shifts = '/ledger/shifts'
    assert client.get(shifts, headers=auth(client, 'C1')).status_code == 403
    assert client.get(shifts + '?start=12:00&end=11:00', headers=manager).status_code == 422
    assert client.get(shifts + '?end=10:00', headers=manager).json()['rows'] == []
    day1 = client.get(shifts + '?start=10:00', headers=manager).json()
    assert day1['paidFen'] == 39800
    monkeypatch.setattr(booking, 'now', lambda: datetime.fromisoformat('2027-03-02T10:00:00+08:00'))
    before = client.get(shifts, headers=manager).json()
    refund = propose(client, manager, path, 'refund', amountFen=600, reason='优惠')
    assert confirm(client, manager, path, refund, key='refund').status_code == 200
    data = {k: before[k] for k in ('day', 'start', 'end', 'snapshot')}
    data.update(paidFen=0, refundedFen=500, confirmed=True, requestKey='close')
    assert client.post(shifts, headers=manager, json=data).status_code == 409
    current = client.get(shifts, headers=manager).json()
    assert current['netFen'] == -600
    assert current['rows'][0]['appointmentId'] == path.split('/')[-1]
    data['snapshot'] = current['snapshot']
    data['lines'] = [{'kind': 'refund', 'id': current['rows'][0]['id'], 'countedFen': 500}]
    assert client.post(shifts, headers=manager, json={**data, 'lines': data['lines'] * 2}).status_code == 422
    report = client.post(shifts, headers=manager, json=data)
    assert report.status_code == 200, report.text
    assert client.post(shifts, headers=manager, json=data).json() == report.json()
    assert client.post(shifts, headers=manager, json={**data, 'requestKey': 'repeat'}).status_code == 409
    assert client.get('/ledger/checks/' + report.json()['id'], headers=auth(client, 'MH2')).status_code == 404
    issue = report.json()['issues'][0]
    assert issue['flowId'] == current['rows'][0]['id']
    assert issue['label'] == '实退' and issue['statementFen'] == 500 and issue['ledgerFen'] == 600
    assert client.get(shifts + '?day=2027-03-01', headers=manager).json()['refundedFen'] == 0


def test_csv_issue_assign_review_and_close_without_rewriting_ledger(client):
    manager = auth(client, 'M1')
    payload = {'csvText': 'voucher,amountFen\nmissing,600\nmissing,600\n'}
    report = client.post('/ledger/reconciliations/import', headers=manager, json=payload).json()
    url = '/ledger/checks/' + report['id']
    result = client.get(url, headers=manager).json()
    assert len(result['issues']) == 2
    assert {x['category'] for x in result['issues']} == {'账本缺失', '重复凭证'}
    issue = result['issues'][0]
    data = {'issueId': issue['id'], 'version': 0, 'action': 'close', 'confirmed': True, 'note': '复核'}
    assert client.post(url + '/issues', headers=manager, json=data).status_code == 409
    data.update(action='assign', owner='MH2')
    assert client.post(url + '/issues', headers=manager, json=data).status_code == 422
    data.update(owner='M1')
    assert client.post(url + '/issues', headers=auth(client, 'MH2'), json=data).status_code == 404
    assigned = client.post(url + '/issues', headers=manager, json=data)
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()['issues'][0]['status'] == 'assigned'
    assert client.post(url + '/issues', headers=manager, json=data).status_code == 409
    data.update(version=1, action='close', owner=None, note='核实重复导入')
    closed = client.post(url + '/issues', headers=manager, json=data).json()['issues'][0]
    assert closed['status'] == 'closed' and len(closed['history']) == 2
    assert client.get('/ledger/summary', headers=manager).json()['ordersCount'] == 0
    assert client.get('/ledger/reconciliations/' + report['id'], headers=manager).json() == report
