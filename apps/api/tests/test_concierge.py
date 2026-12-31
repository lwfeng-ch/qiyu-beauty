from datetime import date

from sqlalchemy import func, select

from app.db import Session
from app.db.demo import seed_demo
from app.db.models import Appointment, Person, Quote, Service
from conftest import auth, body, q


WINDOW = {'service': '6', 'day': '2027-03-05', 'earliest': '18:30', 'latest': '19:30'}


def test_guide_uses_local_prices_without_booking(client):
    h = auth(client)
    question = '只有 40 分钟，预算 300 元，不办卡，周五18:30到19:30，先了解'
    answer = client.post('/concierge/guide', headers=h, json={'text': question}).json()
    assert answer['day'] == WINDOW['day'] and answer['latest'] == '19:30'
    assert answer['budgetFen'] == 30000 and answer['minutes'] == 40
    assert answer['allowExistingCard'] is True and answer['noNewCard'] is True
    assert '眼周奢润护理' in answer['answer'] and '298 元' in answer['answer']
    assert answer['services'][0]['sampleSteps'] is None
    assert answer['services'][1]['extraFen'] == 0
    assert answer['services'][1]['reason'] == '多需 20 分钟'
    no_card = client.post('/concierge/guide', headers=h, json={'text': question + '，不用已有次卡'}).json()
    assert no_card['allowExistingCard'] is False
    assert '超预算 98 元' in no_card['services'][1]['reason']
    time_only = client.post('/concierge/guide', headers=h, json={'text': '周五 18:30 到 19:30 有空吗？'}).json()
    assert '18:30–19:30' in time_only['answer'] and time_only['minutes'] == 60
    for text in ('眼周过敏能做吗', '转人工', '我想投诉', '承诺疗效吗'):
        reply = client.post('/concierge/guide', headers=h, json={'text': text}).json()
        assert reply['human'] and not reply['services']
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Quote)) == 0
        assert s.scalar(select(func.count()).select_from(Appointment)) == 0


def test_preview_is_only_for_synthetic_public_catalog(client, monkeypatch):
    assert client.post('/concierge/preview', json={}).status_code == 404
    seed_demo(date(2027, 3, 1))
    with Session.begin() as s:
        row = s.get(Service, 'DEMO_S2')
        row.data = {**row.data, 'private': 'internal-note'}
        hidden = s.get(Service, 'DEMO_S1')
        hidden.data = {**hidden.data, 'active': False}
    response = client.post('/concierge/preview', json={'text': '眼周护理步骤'})
    assert response.status_code == 200 and 'internal-note' not in response.text
    assert 'customer' not in response.json() and 'DEMO_S1' not in response.text
    assert '体验示例' in response.json()['answer']
    assert client.post('/concierge/preview', json={'store': 'H1'}).status_code == 422
    monkeypatch.setenv('DEV_LOGIN', 'false')
    assert client.post('/concierge/preview', json={}).status_code == 404


def test_slots_are_advisory_and_rechecked_by_quotes(client):
    h = auth(client)
    response = client.post('/concierge/slots', headers=h, json=WINDOW)
    assert response.status_code == 200, response.text
    options = response.json()['slots']
    assert [row['start'][11:16] for row in options] == ['18:30', '19:00']
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Quote)) == 0
    candidate = {k: options[0][k] for k in ('start', 'staff')}
    quote = q(client, h, service='6', **candidate)
    assert client.post('/appointments', headers=h, json=body(client, h, quote)).status_code == 200
    remaining = client.post('/concierge/slots', headers=h, json=WINDOW).json()['slots']
    assert remaining == options[1:]
    assert client.post('/quotes', headers=h, json={
        'customer': 'C1', 'service': '6', **candidate}).status_code == 409


def test_slots_reject_invalid_scope_and_enforce_schedule(client):
    h = auth(client)
    assert client.post('/concierge/slots', json=WINDOW).status_code == 401
    for actor in ('E1', 'M1'):
        other = auth(client, actor)
        assert client.post('/concierge/guide', headers=other, json={}).status_code == 403
        assert client.post('/concierge/slots', headers=other, json=WINDOW).status_code == 403
    assert client.post('/concierge/slots', headers=auth(client, 'CH2'), json=WINDOW).status_code == 409
    for override in ({'customer': 'C2'}, {'day': '2027-02-01'}, {'latest': '28:00'}, {'earliest': '1１:00'}, {'latest': '18:30'}):
        assert client.post('/concierge/slots', headers=h, json={**WINDOW, **override}).status_code == 422
    for override in ({'earliest': '09:00', 'latest': '11:00'}, {'latest': '18:59'}):
        assert client.post('/concierge/slots', headers=h, json={**WINDOW, **override}).json()['slots'] == []
    with Session.begin() as s:
        staff = s.get(Person, 'E1')
        staff.data = {**staff.data, 'leaveDates': ['2027-03-05']}
    assert client.post('/concierge/slots', headers=h, json=WINDOW).json()['slots'] == []
