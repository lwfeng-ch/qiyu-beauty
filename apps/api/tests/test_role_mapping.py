from sqlalchemy import select
from app.db import Session
from app.db.models import Person, RoleMapping, Task
from app.services import role_mapping
from conftest import auth


def front_desk(client):
    with Session.begin() as s:
        s.add(Person(id='F1', store='H1', name='前台小周', role='manager', can_book=False,
                     can_manage_access=False, role_code='front_desk', data={}))
    return auth(client, 'F1')


def test_default_role_mappings_seeded_and_overview(client):
    h = auth(client, 'M1')
    r = client.get('/master-data/role-mappings', headers=h)
    assert r.status_code == 200, r.text
    data = {x['id']: x for x in r.json()}
    assert set(data) >= {'store_manager', 'front_desk', 'beautician', 'customer'}
    assert data['front_desk']['targetRole'] == 'manager'
    assert 'reception.reply' not in data['front_desk']['permissions']
    assert 'masterdata.manage' not in data['front_desk']['permissions']
    assert 'reception.reply' in data['store_manager']['permissions']
    assert data['beautician']['targetRole'] == 'staff'
    assert data['customer']['targetRole'] == 'customer'
    with Session() as s:
        assert s.scalar(select(RoleMapping).where(RoleMapping.id == 'front_desk')) is not None


def test_permission_points_and_legacy_fallback():
    assert len(role_mapping.PERMISSIONS) == 25

    class Legacy:
        role = 'manager'
        role_code = None

    class Desk:
        role = 'manager'
        role_code = 'front_desk'

    class Staff:
        role = 'staff'
        role_code = 'beautician'

    assert 'reception.reply' in role_mapping.permissions_for(Legacy())
    assert role_mapping.has_permission(Desk(), 'reception.view')
    assert not role_mapping.has_permission(Desk(), 'reception.reply')
    assert 'care.write' in role_mapping.permissions_for(Staff())
    assert 'masterdata.view' not in role_mapping.permissions_for(Staff())


def test_me_adds_role_code_and_permissions(client):
    h = auth(client, 'M1')
    me = client.get('/me', headers=h).json()
    assert me['roleCode'] == 'store_manager'
    assert 'reception.reply' in me['permissions']
    h2 = front_desk(client)
    me2 = client.get('/me', headers=h2).json()
    assert me2['roleCode'] == 'front_desk'
    assert 'reception.reply' not in me2['permissions']
    c = auth(client, 'C1')
    assert 'masterdata.view' not in client.get('/me', headers=c).json()['permissions']


def test_front_desk_view_reception_but_cannot_reply(client):
    with Session.begin() as s:
        s.add(Task(id='TASK_HUMAN_1', store='H1', actor='C1', version=1, status='待人工', conditions={}, human=True, result={}))
    h = front_desk(client)
    r = client.get('/handoffs', headers=h)
    assert r.status_code == 200, r.text
    assert [t['id'] for t in r.json()] == ['TASK_HUMAN_1']
    r2 = client.post('/handoffs/TASK_HUMAN_1/reply', headers=h, json={'text': '您好', 'clientId': 'c1', 'version': 1})
    assert r2.status_code == 403, r2.text
    m = auth(client, 'M1')
    r3 = client.post('/handoffs/TASK_HUMAN_1/reply', headers=m, json={'text': '您好', 'clientId': 'c1', 'version': 1})
    assert r3.status_code == 200, r3.text
    staff = auth(client, 'E1')
    assert client.get('/handoffs', headers=staff).status_code == 403
