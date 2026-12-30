from concurrent.futures import ThreadPoolExecutor
from datetime import date
import pytest
from sqlalchemy import select, func
from app.db import Session
from app.db.demo import seed_demo, STORE, DATASET
from app.db.models import Store, Person, Service, Appointment, Quote, Task
from app.db.publishing import PublishGrant
from conftest import auth, body, send


def counts():
    with Session() as s:
        return {model.__name__: s.scalar(select(func.count()).select_from(model))
                for model in (Store, Person, Service, Appointment, Quote, Task)}


def test_demo_seed_is_repeatable_and_keeps_original_store():
    with Session() as s:
        original = {model.__name__: [(x.id, dict(x.data)) for x in s.scalars(select(model))]
                    for model in (Store, Person, Service)}
    first = seed_demo()
    before = counts()
    assert first['insertedAppointments'] == 42
    assert seed_demo()['insertedAppointments'] == 0
    assert counts() == before
    with Session() as s:
        for model in (Store, Person, Service):
            for key, value in original[model.__name__]:
                assert s.get(model, key).data == value
        assert s.get(Appointment, 'HXDEMO2027030101').data['sampleDataset'] == DATASET


def test_demo_preserves_edited_facts_revoked_grants_and_removed_shifts():
    seed_demo()
    with Session.begin() as s:
        person = s.get(Person, 'DEMO_C1');person.name = '编辑后的体验顾客'
        employee = s.get(Person, 'DEMO_E1');employee.data = {**employee.data, 'shifts': []}
        service = s.get(Service, 'DEMO_S1');service.data = {**service.data, 'priceFen': 99900}
        grant = s.get(PublishGrant, (STORE, 'DEMO_M1'));grant.allowed = False
        s.get(Person, 'DEMO_M1').can_book = False
    seed_demo()
    with Session() as s:
        assert s.get(Person, 'DEMO_C1').name == '编辑后的体验顾客'
        assert s.get(Person, 'DEMO_E1').data['shifts'] == []
        assert s.get(Service, 'DEMO_S1').data['priceFen'] == 99900
        assert not s.get(PublishGrant, (STORE, 'DEMO_M1')).allowed
        assert not s.get(Person, 'DEMO_M1').can_book
    seed_demo(date(2027, 3, 8))
    with Session() as s:
        new = s.get(Appointment, 'HXDEMO2027030801')
        assert new.data['customerName'] == '编辑后的体验顾客'
        assert new.data['priceFen'] == 99900


def test_demo_seed_concurrent_calls_insert_once():
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: seed_demo(), range(2)))
    assert sorted(x['insertedAppointments'] for x in results) == [0, 42]
    assert counts()['Appointment'] == 42


def test_reserved_identity_collision_rolls_back_all_new_rows():
    with Session.begin() as s:
        s.add(Person(id='DEMO_C1', store='H1', name='保留用户记录', role='customer', data={}))
    before = counts()
    with pytest.raises(ValueError, match='collision'):
        seed_demo()
    assert counts() == before
    with Session() as s:
        assert s.get(Person, 'DEMO_C1').name == '保留用户记录'
        assert s.get(Store, STORE) is None


def test_seed_skips_conflicting_user_booking(client):
    seed_demo()
    h = auth(client, 'DEMO_M1')
    # Reserve the first slot of a future seed week using the normal booking service.
    with Session.begin() as s:
        p = s.get(Person, 'DEMO_E1')
        p.data = {**p.data, 'shifts': p.data['shifts'] + [{'date': '2027-03-08', 'start': '09:00', 'end': '21:00'}]}
    quote = client.post('/quotes', headers=h, json={'customer':'DEMO_C1','service':'DEMO_S1',
                        'staff':'DEMO_E1','start':'2027-03-08T10:00:00+08:00'}).json()
    result = client.post('/appointments', headers=h, json=body(client, h, quote)).json()
    seeded = seed_demo(date(2027, 3, 8))
    assert seeded['skippedConflicts'] == 1 and seeded['insertedAppointments'] == 41
    with Session() as s:
        assert s.get(Appointment, result['id']) is not None
        assert s.get(Appointment, 'HXDEMO2027030801') is None


@pytest.mark.parametrize('who,expected,options', [('DEMO_M1',6,3),('DEMO_C1',2,3),('DEMO_E1',2,0)])
def test_workspace_scopes_metrics_options_and_private_fields(client, who, expected, options):
    seed_demo()
    r = client.get('/workspace', headers=auth(client, who))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data['todayTotal'] == expected
    assert data['metrics'][0]['value'] == expected
    assert data['store']['sampleData'] and data['store']['id'] == STORE
    assert len(data['options']['services']) == options
    assert data['activity'][-1]['appointments'] == expected
    assert sum(x['appointments'] for x in data['activity']) == expected
    assert 'balanceFen' not in r.text and 'cards' not in r.text and 'shifts' not in r.text
    assert 'C2"' not in r.text.replace('DEMO_C2"','')
    if who == 'DEMO_M1':
        assert data['humanCount'] == 1 and len(data['options']['customers']) == 3
        assert data['canBook']
    else:
        assert data['options']['customers'] == []
        assert data['humanCount'] == 0
        assert all(x['customer'] == who for x in data['appointments']) if who == 'DEMO_C1' else all(x['staff'] == who for x in data['appointments'])
    if who == 'DEMO_E1':
        assert data['options']['staff'] == [] and not data['canBook']
        assert 'extraFen' not in r.text and 'priceFen' not in r.text and 'actor' not in r.text


def test_workspace_requires_identity_and_obeys_live_permission(client):
    seed_demo()
    assert client.get('/workspace').status_code == 401
    h = auth(client, 'DEMO_M1')
    with Session.begin() as s:s.get(Person, 'DEMO_M1').can_book = False
    assert not client.get('/workspace', headers=h).json()['canBook']
    original = client.get('/workspace', headers=auth(client, 'M1')).json()
    assert original['store']['id'] == 'H1' and not original['store']['sampleData']
    assert original['todayTotal'] == 0 and original['humanCount'] == 0
    assert all(not x['id'].startswith('DEMO_') for x in original['options']['customers'])


def test_demo_manual_booking_and_workflow_use_same_real_service(client):
    seed_demo()
    h = auth(client, 'DEMO_M1')
    task = send(client, h, '查林知夏的权益')
    assert task['result']['benefits']['customer'] == 'DEMO_C1'
    task = send(client, h, '帮她约周五苏棠做水光', task)
    task = send(client, h, '改到下午五点，其他不变', task)
    assert task['result']['quote']['customer'] == 'DEMO_C1'
    assert task['result']['quote']['staff'] == 'DEMO_E1'
    quote = client.post('/quotes', headers=h, json={'customer':'DEMO_C1','service':'DEMO_S1',
                        'staff':'DEMO_E1','start':'2027-03-05T09:00:00+08:00'}).json()
    assert quote['extraFen'] == 0 and quote['plannedCard']['remaining'] == 3
    confirmation = body(client, h, quote)
    created = client.post('/appointments', headers=h, json=confirmation).json()
    again = client.post('/appointments', headers=h, json=confirmation).json()
    assert created['id'] == again['id']
    for who in ('DEMO_M1','DEMO_C1','DEMO_E1'):
        rows = client.get('/schedule?fromDate=2027-03-05', headers=auth(client, who)).json()['appointments']
        assert created['id'] in [x['id'] for x in rows]
    with Session() as s:
        assert s.get(Person, 'DEMO_C1').data['cards'][0]['remaining'] == 3
