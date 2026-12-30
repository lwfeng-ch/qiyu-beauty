from sqlalchemy import select
from app.db import Session
from app.db.models import Store, Person, Service, Event
from conftest import auth

BUNDLE = {
    'store': {
        'phone': '0571-0000 0000',
        'address': '湖滨路 1 号（虚构）',
        'skillTags': [{'code': 'hydra', 'name': '补水'}, {'code': 'eye', 'name': '眼周'}],
        'rooms': [{'id': 'R1', 'name': '水光室', 'bedIds': ['B1']}],
    },
    'services': [
        {'id': '1', 'category': '面部', 'skillTags': ['hydra'], 'code': 'FACIAL-1'},
        {'id': 'NEW_S1', 'name': '颈肩舒缓', 'priceFen': 19800, 'minutes': 30, 'active': True, 'code': 'NECK-1', 'skillTags': ['hydra']},
    ],
    'people': [
        {'id': 'E1', 'jobTitle': '高级美容师', 'skills': ['hydra', 'eye'], 'services': ['1', 'NEW_S1'], 'roleCode': 'beautician'},
    ],
}


def test_master_data_views_and_customer_denied(client):
    h = auth(client, 'M1')
    store = client.get('/master-data/store', headers=h)
    assert store.status_code == 200, store.text
    data = store.json()
    assert data['id'] == 'H1' and 'B1' in data['beds']
    people = client.get('/master-data/people', headers=h).json()
    ids = {p['id']: p for p in people}
    assert 'M1' in ids and 'E1' in ids and 'C1' not in ids
    assert 'password' not in str(people).lower()
    services = client.get('/master-data/services', headers=h).json()
    assert any(x['id'] == '1' for x in services)
    rooms = client.get('/master-data/rooms', headers=h).json()
    assert rooms['beds'] == ['B1']
    assert isinstance(client.get('/master-data/skills', headers=h).json(), list)
    c = auth(client, 'C1')
    assert client.get('/master-data/store', headers=c).status_code == 403
    e = auth(client, 'E1')
    assert client.get('/master-data/store', headers=e).status_code == 403


def test_validate_reports_errors_without_writing(client):
    h = auth(client, 'M1')
    bad = {
        'store': {'skillTags': [{'code': 'Bad Code', 'name': ''}], 'rooms': [{'id': 'R1', 'name': '水光室', 'bedIds': ['B9']}]},
        'services': [{'id': 'NEW_S2', 'name': '', 'priceFen': 100, 'minutes': 30, 'active': True, 'skillTags': ['missing']}],
        'people': [{'id': 'X9', 'roleCode': 'ghost', 'skills': ['missing']}],
    }
    r = client.post('/master-data/validate', headers=h, json=bad)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out['valid'] is False
    fields = {e['field'] for e in out['errors']}
    assert any(f.startswith('store.skillTags') for f in fields)
    assert any(f.startswith('store.rooms') for f in fields)
    assert any(f.startswith('services[0]') for f in fields)
    assert any(f.startswith('people[0]') for f in fields)
    with Session() as s:
        assert s.get(Service, 'NEW_S2') is None
        assert not (s.get(Store, 'H1').data or {}).get('rooms')


def test_import_is_idempotent_and_store_scoped(client):
    h = auth(client, 'M1')
    r = client.post('/master-data/import', headers=h, json=BUNDLE)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out['valid'] is True
    assert out['counts']['created'] >= 3 and out['counts']['updated'] >= 1
    with Session() as s:
        store = s.get(Store, 'H1')
        assert {x['code'] for x in store.data['skillTags']} == {'hydra', 'eye'}
        assert store.data['rooms'] == [{'id': 'R1', 'name': '水光室', 'bedIds': ['B1']}]
        assert s.get(Person, 'E1').data['jobTitle'] == '高级美容师'
        assert s.get(Person, 'E1').role_code == 'beautician'
        assert s.get(Service, 'NEW_S1').data['code'] == 'NECK-1'
        assert s.get(Service, '1').data['category'] == '面部'
        assert s.get(Store, 'H2').data.get('skillTags') is None
        assert s.get(Store, 'H3').data.get('rooms') is None
        assert s.scalar(select(Event).where(Event.kind == 'masterdata.imported')) is not None
    again = client.post('/master-data/import', headers=h, json=BUNDLE).json()
    assert again['counts']['created'] == 0 and again['counts']['updated'] == 0
    assert again['counts']['unchanged'] >= 4
    changed = {'services': [{'id': 'NEW_S1', 'priceFen': 22800}]}
    upd = client.post('/master-data/import', headers=h, json=changed).json()
    assert upd['counts']['updated'] == 1 and upd['counts']['created'] == 0
    with Session() as s:
        assert s.get(Service, 'NEW_S1').data['priceFen'] == 22800


def test_import_validation_and_permission_boundaries(client):
    h = auth(client, 'M1')
    bad = {'store': {'rooms': [{'id': 'R1', 'name': '水光室', 'bedIds': ['B9']}]}}
    r = client.post('/master-data/import', headers=h, json=bad)
    assert r.status_code == 422, r.text
    with Session() as s:
        assert not (s.get(Store, 'H1').data or {}).get('rooms')
    cross = {'people': [{'id': 'MH2', 'jobTitle': '越店'}]}
    assert client.post('/master-data/import', headers=h, json=cross).status_code == 422
    with Session() as s:
        assert (s.get(Person, 'MH2').data or {}).get('jobTitle') is None
    with Session.begin() as s:
        s.add(Person(id='F1', store='H1', name='前台小周', role='manager', can_book=False,
                     can_manage_access=False, role_code='front_desk', data={}))
    f = auth(client, 'F1')
    assert client.get('/master-data/store', headers=f).status_code == 200
    assert client.post('/master-data/import', headers=f, json={'services': [{'id': 'NEW_S3', 'name': 'x', 'priceFen': 1, 'minutes': 10, 'active': True}]}).status_code == 403


def test_role_code_must_match_target_role(client):
    h = auth(client, 'M1')
    bad = {'people': [{'id': 'E1', 'roleCode': 'store_manager'}]}
    out = client.post('/master-data/validate', headers=h, json=bad).json()
    assert out['valid'] is False
    assert any(e['field'].endswith('roleCode') for e in out['errors'])
