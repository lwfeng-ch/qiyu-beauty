from datetime import date

from sqlalchemy import func, select

from app.db import Session
from app.db.demo import seed_demo
from app.db.models import Account, Appointment, Event, Person, Service, Store
from conftest import auth, body, q


REGISTRATION = {'shop': 'hx', 'name': '林知夏', 'username': 'QiyuGuest', 'password': 'fictional-guest-password'}
DETAILS = {'steps': '沟通偏好、清洁、补水', 'includes': '基础清洁和护理', 'extras': '无加项', 'notes': '到店前咨询店员'}
WINDOW = {'service': '1', 'day': '2027-03-05', 'earliest': '18:30', 'latest': '19:30', 'budgetFen': 0}
WAIT = '/concierge/waitlist'


def test_self_registration_uses_new_password_only_identity(client, monkeypatch):
    assert client.post('/entry/register', json=REGISTRATION).status_code == 404
    seed_demo(date(2027, 3, 1))
    for bad in ({'role': 'manager'}, {'customer': 'DEMO_C1'}, {'password': 'short'}, {'name': ' '}):
        rejected = client.post('/entry/register', json={**REGISTRATION, **bad})
        assert rejected.status_code == 422 and REGISTRATION['password'] not in rejected.text
    result = client.post('/entry/register', json=REGISTRATION)
    assert result.status_code == 200, result.text
    token = result.json()['token']
    headers = {'Authorization': 'Bearer ' + token}
    me = client.get('/me', headers=headers).json()
    assert me['id'] != 'DEMO_C1' and me['name'] == REGISTRATION['name']
    assert me['role'] == 'customer' and me['store'] == 'DEMO_HX' and not me['canManageAccess']
    assert me['sessionKind'] == 'password' and me['mustChangePassword'] is False
    assert client.get('/benefits/DEMO_C1', headers=headers).status_code == 403
    assert client.get('/benefits/' + me['id'], headers=headers).json()['cards'] == []
    assert client.post('/dev/login', json={'account': me['id'], 'password': 'qiyu-demo'}).status_code == 401
    duplicate = client.post('/entry/register', json={**REGISTRATION, 'username': 'qiyuguest'})
    assert duplicate.status_code == 409 and me['id'] not in duplicate.text
    with Session() as s:
        account = s.scalar(select(Account).where(Account.actor == me['id']))
        assert account.password_hash != REGISTRATION['password']
        assert s.scalar(select(func.count()).select_from(Person).where(Person.id.like('GC-%'))) == 1
    assert client.post('/auth/logout', headers=headers).status_code == 200
    monkeypatch.setenv('DEV_LOGIN', 'false')
    assert client.post('/entry/store', json={'shop': 'hx'}).status_code == 404
    credentials = {key: REGISTRATION[key] for key in ('username', 'password')}
    login = client.post('/auth/login', json=credentials).json()
    assert client.get('/me', headers={'Authorization': 'Bearer ' + login['token']}).json()['id'] == me['id']


def test_public_store_only_with_scoped_manager_opt_in(client):
    manager = auth(client, 'M1')
    access = {'current': None, 'enabled': True}
    assert client.post('/entry/store', json={'shop': 'H1'}).status_code == 404
    for pid in ('C1', 'E1'):
        headers = auth(client, pid)
        assert client.get('/entry/profiles', headers=headers).status_code == 403
        assert client.post('/entry/access', headers=headers, json=access).status_code == 403
    code = client.post('/entry/access', headers=manager, json=access).json()['shop']
    assert client.post('/entry/store', json={'shop': code}).json() == {'name': '杭州湖滨店'}
    assert client.post('/entry/access', headers=manager, json=access).status_code == 409
    account = client.post('/entry/register', json={**REGISTRATION, 'shop': code}).json()
    assert client.get('/me', headers={'Authorization': 'Bearer ' + account['token']}).json()['store'] == 'H1'
    with Session.begin() as s:
        store = s.get(Store, 'H1')
        store.data = {**store.data, 'status': 'paused'}
    assert client.post('/entry/register', json={**REGISTRATION, 'shop': code}).status_code == 404
    with Session.begin() as s:
        store = s.get(Store, 'H1')
        store.data = {**store.data, 'status': 'active'}
    closed = client.post('/entry/access', headers=manager, json={'current': code, 'enabled': False})
    assert closed.status_code == 200 and closed.json()['shop'] is None
    assert client.post('/concierge/preview', json={'shop': code}).status_code == 404
    assert client.post('/entry/access', headers=manager, json=access).json()['shop'] != code


def test_profile_draft_review_change_and_withdrawal(client):
    manager, other = auth(client, 'M1'), auth(client, 'MH2')
    code = client.post('/entry/access', headers=manager, json={'current': None, 'enabled': True}).json()['shop']
    url = '/entry/profiles/1'
    save = {'action': 'save', 'version': 0, 'profile': DETAILS}
    approve = {'action': 'approve', 'version': 1, 'confirmed': True}

    def preview():
        return client.post('/concierge/preview', json={'shop': code}).json()['services']

    assert client.post(url, headers=other, json=save).status_code == 404
    assert client.post(url, headers=manager, json=save).json()['version'] == 1
    assert client.post(url, headers=manager, json=save).status_code == 409
    assert preview() == []
    assert DETAILS['steps'] not in client.get('/catalog', headers=auth(client)).text
    assert client.post(url, headers=manager, json={**approve, 'confirmed': 1}).status_code == 422
    assert client.post(url, headers=manager, json=approve).status_code == 200
    assert [row['profile'] for row in preview()] == [DETAILS]
    edited = {**save, 'version': 2, 'profile': {**DETAILS, 'notes': '未审核草稿'}}
    assert client.post(url, headers=manager, json=edited).status_code == 200
    assert preview()[0]['profile'] == DETAILS
    with Session.begin() as s:
        service = s.get(Service, '1')
        service.data = {**service.data, 'priceFen': 39900}
    assert preview() == []
    assert client.post(url, headers=manager, json={**approve, 'version': 3}).status_code == 409
    assert client.post(url, headers=manager, json={**edited, 'version': 3}).status_code == 200
    assert client.post(url, headers=manager, json={**approve, 'version': 4}).status_code == 200
    assert preview()[0]['priceFen'] == 39900
    withdrawn = client.post(url, headers=manager, json={**approve, 'action': 'withdraw', 'version': 5})
    assert withdrawn.status_code == 200 and preview() == []


def test_budget_uses_same_day_and_existing_card_as_quote(client):
    guest = auth(client)
    guide = client.post('/concierge/guide', headers=guest, json={'text': '周五，预算 0 元，不办卡'}).json()
    first = guide['services'][0]
    assert first['id'] == '1' and first['extraFen'] == 0 and not first['reason']
    result = client.post('/concierge/slots', headers=guest, json=WINDOW).json()
    assert result['extraFen'] == q(client, guest, budgetFen=0)['extraFen'] == 0
    assert len(result['slots']) == 1 and not result['canWait']
    for override in ({'allowExistingCard': False}, {'day': '2027-04-09'}):
        result = client.post('/concierge/slots', headers=guest, json={**WINDOW, **override}).json()
        assert result['overBudget'] and result['extraFen'] == 39800 and result['slots'] == []
        assert not result['canWait']


def test_customer_waitlist_rechecks_scope_and_skips_available_or_invalid_windows(client):
    guest, other, staff = auth(client), auth(client, 'C2'), auth(client, 'E1')
    request = {**WINDOW, 'requestKey': 'wait-a'}
    assert client.post(WAIT, headers=guest, json=request).status_code == 409
    assert client.post(WAIT, headers=guest, json={**request, 'customer': 'C2'}).status_code == 422
    assert client.post(WAIT, headers=guest, json={**request, 'latest': '19:00'}).status_code == 422
    assert client.post(WAIT, headers=staff, json=request).status_code == 403
    slot = {**request, 'day': '2027-03-02'}
    row = client.post(WAIT, headers=guest, json=slot).json()
    assert row['status'] == 'waiting'
    for key in ('wait-a', 'wait-b'):
        assert client.post(WAIT, headers=guest, json={**slot, 'requestKey': key}).json()['id'] == row['id']
    assert client.post(WAIT, headers=guest, json=request).status_code == 409
    assert client.get(WAIT, headers=other).json() == []
    assert client.get(WAIT, headers=guest).json() == [row]
    cancel = WAIT + '/' + row['id'] + '/cancel'
    assert client.post(cancel, headers=other, json={'version': 1}).status_code == 404
    assert client.post(cancel, headers=guest, json={'version': 2}).status_code == 409
    for _ in range(2):
        assert client.post(cancel, headers=guest, json={'version': 1}).json()['status'] == 'cancelled'


def test_waitlist_release_recheck_and_match_only_after_confirmation(client):
    guest, manager = auth(client), auth(client, 'M1')
    with Session.begin() as s:
        staff = s.get(Person, 'E1')
        staff.data = {**staff.data, 'leaveDates': [WINDOW['day']]}
    request = {**WINDOW, 'requestKey': 'wait-b'}
    row = client.post(WAIT, headers=guest, json=request).json()
    manual = client.post('/waitlist', headers=manager, json={
        'customer': 'C2', 'serviceId': '1', 'wantDate': WINDOW['day'], 'note': '仅员工可见'}).json()
    assert '仅员工可见' not in client.get(WAIT, headers=auth(client, 'C2')).text
    with Session.begin() as s:
        staff = s.get(Person, 'E1')
        staff.data = {**staff.data, 'leaveDates': []}
    hints = client.get('/waitlist/matches?date=' + WINDOW['day'], headers=manager).json()
    assert next(e for e in hints['entries'] if e['id'] == row['id'])['offerStart'] == '18:30'
    available = client.post('/concierge/slots', headers=guest, json=WINDOW).json()
    slot = available['slots'][0]
    quote = q(client, guest, staff=slot['staff'], start=slot['start'], budgetFen=0)
    confirm = body(client, guest, quote)
    fresh_wait = client.get(WAIT, headers=guest).json()[0]
    assert fresh_wait['status'] == 'waiting' and fresh_wait['availableStart'] == '18:30'
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Appointment)) == 0
    for _ in range(2):
        appointment = client.post('/appointments', headers=guest, json=confirm).json()
    matched = client.get('/waitlist?status=matched', headers=manager).json()
    assert len(matched) == 1 and matched[0]['matchedAppointment'] == appointment['id']
    assert client.get('/waitlist?status=waiting', headers=manager).json()[0]['id'] == manual['id']
    assert client.post('/waitlist/' + row['id'] + '/cancel', headers=manager, json={}).status_code == 409
    assert client.post(WAIT + '/' + row['id'] + '/cancel', headers=guest, json={'version': 1}).status_code == 409
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Event).where(Event.kind == 'waitlist.matched')) == 1
