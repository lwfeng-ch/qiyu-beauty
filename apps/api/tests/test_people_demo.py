import pytest

from app.db import Session
from app.db.demo import STORE, seed_demo
from app.db.models import Person, Store
from app.db.people_demo import seed_people_demo
from conftest import auth


def test_synthetic_customers_reach_existing_views_without_reset(client):
    seed_demo()
    assert seed_people_demo() == 5
    headers = auth(client, 'DEMO_M1')
    customers = client.get('/customers', headers=headers).json()
    levels = {row['id']: row['riskLevel'] for row in customers if row['id'].startswith('DEMO_P')}
    assert levels == {
        'DEMO_P01': 'none', 'DEMO_P02': 'ok', 'DEMO_P03': 'watch',
        'DEMO_P04': 'risk', 'DEMO_P05': 'churn',
    }
    assert not any(row['id'] in levels for row in client.get('/customers', headers=auth(client, 'M1')).json())
    messages = client.get('/conversations/DEMO_P01_ASK/messages', headers=headers).json()
    assert '300 元' in messages[0]['text']
    waiting = client.get('/waitlist', headers=headers).json()
    assert {row['startTime'] for row in waiting} == {None, '15:00'}
    assert len(waiting) == 2 and all(row['wantDate'] == '2027-03-02' for row in waiting)
    drafts = client.get('/follow-ups', headers=headers).json()
    assert len(drafts) == 1 and drafts[0]['customer'] == 'DEMO_P04' and drafts[0]['status'] == 'draft'
    denied = client.post('/follow-ups', headers=headers, json={'customer': 'DEMO_P05', 'summary': '预约提醒'})
    assert denied.status_code == 409 and denied.json()['detail']['code'] == 'CONTACT_DENIED'

    assert client.post(f"/waitlist/{waiting[0]['id']}/cancel", headers=headers, json={}).status_code == 200
    with Session.begin() as session:
        session.get(Person, 'DEMO_P02').name = '样本改名'
    assert seed_people_demo() == 0
    assert len(client.get('/waitlist?status=waiting', headers=headers).json()) == 1
    assert client.get('/customers/DEMO_P02/profile', headers=headers).json()['name'] == '样本改名'


def test_people_demo_guards_scope_and_rolls_back_reserved_key_collision():
    with pytest.raises(ValueError, match='样板店'):
        seed_people_demo()
    seed_demo()
    with Session.begin() as session:
        session.add(Person(id='DEMO_P05', store=STORE, role='customer', name='既有记录', data={}))
    with pytest.raises(ValueError, match='标识冲突'):
        seed_people_demo()
    with Session.begin() as session:
        assert session.get(Person, 'DEMO_P01') is None
        assert session.get(Person, 'DEMO_P05').name == '既有记录'
        session.get(Store, STORE).tenant = 'OTHER'
    with pytest.raises(ValueError, match='样板店'):
        seed_people_demo()

