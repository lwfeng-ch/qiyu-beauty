from sqlalchemy import select

from app.db import Session
from app.db.models import Appointment, Event, LedgerOrder, LedgerPayment, LedgerRefund, Person, Store
from app.db.operations import OperationRecord
from conftest import auth, body, q

DAY = '2027-03-05'


def board(client, headers, day=DAY):
    result = client.get('/team-ops', headers=headers, params={'day': day})
    assert result.status_code == 200, result.text
    return result.json()


def post(client, headers, path, expected=200, **fields):
    r = client.post('/team-ops/' + path, headers=headers, json={'confirmed': True, **fields})
    assert r.status_code == expected, r.text
    return r.json()


def resolve(client, headers, row, action, expected=200, receipt=''):
    return post(client, headers, row['id'] + '/resolve', expected, version=row['version'],
                action=action, receipt=receipt)


def visit(client):
    customer = auth(client)
    result = client.post('/appointments', headers=customer, json=body(client, customer, q(client, customer)))
    assert result.status_code == 200, result.text
    return result.json()['id']


def test_team_scope_only_source_admin_and_revoke_pending(client):
    with Session.begin() as s:
        for pid in ('MH2', 'MH3'):
            s.get(Person, pid).can_manage_access = True
        s.add(Person(id='FRONT', role='manager', role_code='front_desk', store='H1', name='前台'))
    m, branch, third = [auth(client, who) for who in ('M1', 'MH2', 'MH3')]
    for who in ('C1', 'M2', 'FRONT'):
        assert client.get('/team-ops', headers=auth(client, who)).status_code == 403
    request = dict(managerId='M1', allow=True, version=1, reason='本店授权')
    post(client, m, 'scope', 403, **request)
    post(client, third, 'scope', 404, **request)
    dispatch = dict(store='H2', note='复核当日预约', requestKey='day')
    post(client, m, 'dispatch', 403, **dispatch)
    grant = post(client, branch, 'scope', **request)
    assert set(board(client, m)['branches']) == {'H2'}
    post(client, m, 'dispatch', 403, **{**dispatch, 'store': 'H3'})
    hours = {'opens': '09:00', 'closes': '21:00', 'step': 30}
    post(client, m, 'dispatch', 409, **dispatch, template={**hours, 'step': 15})
    with Session.begin() as s:
        receiving = s.get(Store, 'H2')
        receiving.data = {**receiving.data, 'step': 15}
    dispatch['template'] = hours
    task = post(client, m, 'dispatch', **dispatch)
    assert post(client, m, 'dispatch', **dispatch) == task
    incoming = board(client, branch)
    assert incoming['items'][0]['actions'] == ['complete']
    assert incoming['items'][0]['template'] == hours and incoming['store']['step'] == 15
    resolve(client, third, task, 'complete', 404)
    resolve(client, m, task, 'complete', 403)
    resolve(client, branch, task, 'complete', 422)
    resolve(client, branch, task, 'complete', receipt='已核对')
    assert board(client, m)['items'][0]['receipt'] == '已核对'
    pending = post(client, m, 'dispatch', **{**dispatch, 'requestKey': 'second'})
    post(client, branch, 'scope', managerId='M1', allow=False, reason='结束协作', version=grant['version'])
    assert not board(client, m)['items'] and not board(client, m)['branches']
    resolve(client, branch, pending, 'complete', 404, '处理')
    with Session() as s:
        assert s.get(Person, 'M1').data['briefReadStores'] == []
        assert s.get(OperationRecord, pending['id']).status == 'cancelled'
        assert s.scalar(select(Event).where(Event.kind == 'team.scope.changed'))


def test_team_shift_conflict_and_recheck_on_approval(client):
    m, e = auth(client, 'M1'), auth(client, 'E1')
    leave = post(client, e, 'requests', day=DAY, kind='leave', reason='事假')
    post(client, e, 'requests', 409, day=DAY, kind='leave', reason='重复申请')
    visit(client)
    resolve(client, m, leave, 'approve', 409)
    assert resolve(client, m, leave, 'reject')['status'] == 'rejected'
    person = next(x for x in board(client, m)['people'] if x['id'] == 'E1')
    change = dict(before=person['before'], day=DAY, staff='E1', rest=False, start='12:00', end='17:00')
    post(client, e, 'shift', 403, **change)
    post(client, m, 'shift', 409, **change)
    change['end'] = '19:30'
    post(client, m, 'shift', **change)
    post(client, m, 'shift', 409, **change)
    other = '2027-04-03'
    leave = post(client, e, 'requests', day=other, kind='leave', reason='调休')
    resolve(client, m, leave, 'approve')
    assert board(client, e, other)['people'][0]['leave']
    r = client.post('/quotes', headers=auth(client), json={
        'customer': 'C1', 'service': '1', 'staff': 'E1', 'start': other + 'T18:30:00+08:00'})
    assert r.status_code == 409 and r.json()['detail']['code'] == 'UNAVAILABLE'


def test_team_swap_requires_peer_then_manager_and_rejects_stale(client):
    m, e, other = [auth(client, who) for who in ('M1', 'E1', 'E2')]
    request = dict(kind='swap', colleague='E2', reason='申请对调')
    task = post(client, e, 'requests', day=DAY, **request)
    resolve(client, m, task, 'approve', 403)
    resolve(client, e, task, 'accept', 403)
    accepted = resolve(client, other, task, 'accept')
    resolve(client, m, task, 'approve', 409)
    resolve(client, m, accepted, 'approve')
    assert not board(client, e)['people'][0]['intervals']
    assert board(client, other)['people'][0]['intervals'] == [{'start': '12:00', 'end': '21:00'}]
    task = post(client, e, 'requests', day='2027-04-03', **request)
    accepted = resolve(client, other, task, 'accept')
    with Session.begin() as s:
        p = s.get(Person, 'E1')
        p.data = {**p.data, 'leaveDates': ['2027-04-03']}
    resolve(client, m, accepted, 'approve', 409)


def test_team_handover_scoped_and_hidden_after_reassignment(client):
    m, e, other = [auth(client, who) for who in ('M1', 'E1', 'E2')]
    aid = visit(client)
    data = board(client, e)
    assert len(data['people']) == 1
    assert not {'customerName', 'customer', 'priceFen'} & data['visits'][0].keys()
    fields = dict(appointment=aid, revision=1, item=data['handover'][0])
    post(client, other, 'handover', 404, **fields)
    post(client, e, 'handover', 422, **{**fields, 'item': '其他备注'})
    task = post(client, e, 'handover', **fields)
    assert not board(client, other)['items']
    resolve(client, m, task, 'complete')
    back = post(client, m, 'handover', **fields)
    with Session.begin() as s:
        a = s.get(Appointment, aid)
        a.staff = 'E2'
        a.revision += 1
    resolve(client, e, back, 'complete', 409)
    assert not board(client, e)['items'] and not board(client, other)['items']


def test_team_workflow_confirm_once_and_cancel(client):
    m, e = auth(client, 'M1'), auth(client, 'E1')
    agent = client.post('/agents', headers=m, json={
        'name': '交接规则', 'actions': ['escalate_human']}).json()
    flow = client.post('/workflows', headers=m, json={
        'name': '交接待办', 'nodes': [{'id': 't', 'type': 'trigger'},
            {'id': 'a', 'type': 'action', 'agentId': agent['id'], 'action': 'escalate_human'}],
        'edges': [{'from': 't', 'to': 'a'}]})
    root = '/workflows/' + flow.json()['id']
    assert client.post(root + '/publish', headers=m, json={}).status_code == 200
    for action in ('complete', 'cancel'):
        run = client.post(root + '/runs', headers=m, json={'input': {'private': '不可下发'}}).json()
        fields = dict(runId=run['id'], nodeId='a', staff='E1', note='核实接待事项')
        assert board(client, m)['suggestions'][0]['runId'] == run['id']
        post(client, e, 'workflow', 403, **fields)
        post(client, m, 'workflow', 422, confirmed='true', **fields)
        post(client, m, 'workflow', 422, confirmed=False, **fields)
        task = post(client, m, 'workflow', **fields)
        assert post(client, m, 'workflow', **fields) == task
        assert not board(client, m)['suggestions']
        assert '不可下发' not in str(board(client, e))
        resolve(client, e if action == 'complete' else m, task, action, receipt='已核实')
        resolve(client, e, task, 'complete', 409, '再次提交')


def test_team_stock_replay_and_commission_recheck_after_refund(client):
    m, e = auth(client, 'M1'), auth(client, 'E1')
    stock = dict(item='一次性手套', direction='in', quantity=10, requestKey='gloves')
    post(client, e, 'stock', 403, **stock)
    movement = post(client, m, 'stock', **stock)
    assert post(client, m, 'stock', **stock) == movement
    post(client, m, 'stock', 409, **{**stock, 'quantity': 11})
    post(client, m, 'stock', 409, **{**stock, 'requestKey': 'out', 'direction': 'out', 'quantity': 11})
    assert board(client, m)['balances'] == {'一次性手套': 10}
    aid = visit(client)
    with Session.begin() as s:
        appointment = s.get(Appointment, aid)
        appointment.status = 'completed'
        appointment.service_started_at = appointment.start
        appointment.service_completed_at = appointment.end
    assert board(client, e)['people'][0]['eligible'] == 0
    with Session.begin() as s:
        s.add(LedgerOrder(id='order', store='H1', customer='C1', amount_fen=39800,
                          data={'appointmentId': aid, 'settlementMethod': 'cash'}))
        s.flush()
        s.add(LedgerPayment(id='pay', order_id='order', store='H1', amount_fen=39800))
    person = board(client, e)['people'][0]
    assert person['completed'] == person['eligible'] == 1
    fields = dict(staff='E1', day=DAY, count=1, unitFen=1000, before=person['basis'])
    post(client, e, 'commission', 403, **fields)
    task = post(client, m, 'commission', **fields)
    post(client, m, 'commission', 409, **fields)
    accepted = resolve(client, e, task, 'accept')
    with Session.begin() as s:
        s.add(LedgerRefund(id='ref', store='H1', order_id='order', payment_id='pay',
                           amount_fen=100, reason='部分退款'))
    resolve(client, m, accepted, 'approve', 409)
    assert board(client, m)['items'][0]['stale']
    resolve(client, m, accepted, 'cancel')
    assert board(client, e)['people'][0]['eligible'] == 0


def test_team_approved_commission_needs_review_after_pass_return(client):
    m, e = auth(client, 'M1'), auth(client, 'E1')
    aid = visit(client)
    with Session.begin() as s:
        appointment = s.get(Appointment, aid)
        appointment.status = 'completed'
        appointment.service_started_at = appointment.start
        appointment.service_completed_at = appointment.end
        s.add(LedgerOrder(id='used', store='H1', customer='C1', amount_fen=39800,
                          data={'appointmentId': aid, 'settlementMethod': 'pass',
                                'usage': {'cardId': 'card', 'before': 2, 'after': 1}}))
    facts = board(client, e)['people'][0]
    task = post(client, m, 'commission', day=DAY, count=1, staff='E1', unitFen=500, before=facts['basis'])
    resolve(client, m, task, 'approve', 403)
    checked = resolve(client, e, task, 'accept')
    approved = resolve(client, m, checked, 'approve')
    assert approved['status'] == 'approved'
    with Session.begin() as s:
        s.add(OperationRecord(id='restore', store='H1', kind='settle.return', subject='used',
                              actor='M1', status='done', data={}))
    current = board(client, m)['items'][0]
    assert current['stale'] and current['actions'] == ['cancel']
    assert not board(client, auth(client, 'E2'))['items']
    resolve(client, m, approved, 'cancel')
