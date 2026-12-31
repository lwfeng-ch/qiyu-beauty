from datetime import datetime, timedelta

from sqlalchemy import select

from app.db import Session
from app.db.models import Appointment, Event, Message, Person, RoleMapping, Service
from app.db.operations import OperationRecord
from app.services import booking
from conftest import auth, body, q

START = datetime.fromisoformat('2027-03-05T18:30:00+08:00')
REGISTRATION = {'day': '2027-03-05', 'customer': 'C1', 'service': '1', 'note': '请安排靠窗床位',
                'key': 'walkin-one', 'confirmed': True}
APPROVE = {'version': 1, 'confirmed': True}


def at(monkeypatch, instant):
    monkeypatch.setattr(booking, 'now', lambda: instant)


def register(client, headers, **extra):
    result = client.post('/walkins', headers=headers, json={**REGISTRATION, **extra})
    assert result.status_code == 200, result.text
    return result.json()


def desk(client, headers):
    result = client.get('/walkins', headers=headers)
    assert result.status_code == 200, result.text
    return result.json()


def test_queue_registration_replay_and_cancellation(client, monkeypatch):
    at(monkeypatch, START - timedelta(hours=3))
    h = auth(client, 'M1')
    for changes in ({'confirmed': False}, {'confirmed': 1}, {'confirmed': 'true'},
                    {'store': 'H2'}, {'note': '长' * 161}):
        assert client.post('/walkins', headers=h, json={**REGISTRATION, **changes}).status_code == 422
    first = register(client, h)
    assert first == register(client, h)
    assert first['version'] == 1 and first['status'] == 'waiting' and first['note'] == REGISTRATION['note']
    for changes in ({'service': '6'}, {'key': 'another'}, {'key': 'another', 'service': '6'}):
        result = client.post('/walkins', headers=h, json={**REGISTRATION, **changes})
        assert result.status_code == 409
    assert desk(client, h)['queue'] == [first]
    assert client.get('/appointments', headers=h).json() == []
    cancel = '/walkins/' + first['id'] + '/cancel'
    assert client.post(cancel, headers=h, json={**APPROVE, 'version': 2}).status_code == 409
    assert client.post(cancel, headers=h, json={**APPROVE, 'version': True}).status_code == 422
    closed = client.post(cancel, headers=h, json=APPROVE).json()
    assert closed['status'] == 'cancelled' and closed['version'] == 2
    assert register(client, h) == closed
    assert desk(client, h)['queue'] == []
    with Session() as s:
        assert sorted(s.scalars(select(Event.kind).where(Event.kind.like('walkin.%')))) == [
            'walkin.cancelled', 'walkin.registered']
    assert register(client, h, key='return')['id'] != first['id']


def test_queue_scopes_and_current_permissions(client, monkeypatch):
    at(monkeypatch, START - timedelta(hours=3))
    h = auth(client, 'M1')
    row = register(client, h)
    with Session.begin() as s:
        s.get(Person, 'MH2').can_book = True
        s.add(Person(id='FD', role='manager', store='H1', name='前台', can_book=True, role_code='front_desk'))
        s.get(Person, 'C2').active = False
        s.add(Service(id='foreign', store='H2', data={'active': True, 'name': '外店项目'}))
        service = s.get(Service, '6')
        service.data = {**service.data, 'active': False}
    for actor in ('C1', 'E1', 'M2', 'FD'):
        denied = auth(client, actor)
        assert client.get('/walkins', headers=denied).status_code == 403
        assert client.post('/walkins', headers=denied, json=REGISTRATION).status_code == 403
    other = auth(client, 'MH2')
    assert desk(client, other)['queue'] == []
    assert client.post('/walkins/' + row['id'] + '/cancel', headers=other, json=APPROVE).status_code == 404
    snapshot = desk(client, h)
    assert not {'C2', 'CH2', 'M1'} & {p['id'] for p in snapshot['customers']}
    assert not {'6', 'foreign'} & {p['id'] for p in snapshot['services']}
    for changes, code in (({'customer': 'CH2'}, 403), ({'customer': 'E1'}, 403),
                          ({'customer': 'C2'}, 409), ({'service': 'foreign'}, 404), ({'service': '6'}, 409)):
        payload = {**REGISTRATION, **changes, 'key': 'new'}
        assert client.post('/walkins', headers=h, json=payload).status_code == code
    with Session.begin() as s:
        mapping = s.get(RoleMapping, 'store_manager')
        mapping.permissions = [p for p in mapping.permissions if p != 'appointment.view']
    assert client.get('/walkins', headers=h).status_code == 403
    assert client.post('/walkins/' + row['id'] + '/cancel', headers=h, json=APPROVE).status_code == 403


def test_queue_closes_only_on_matching_booking_and_rolls_back_conflicts(client, monkeypatch):
    at(monkeypatch, START - timedelta(hours=3))
    h = auth(client, 'M1')
    queue_id = register(client, h)['id']
    for changes in ({'customer': 'C2'}, {'service': '6'}):
        payload = body(client, h, q(client, h, queueId=queue_id, **changes))
        result = client.post('/appointments', headers=h, json=payload)
        assert result.status_code == 409 and result.json()['detail']['code'] == 'QUEUE_MISMATCH'
    assert client.get('/appointments', headers=h).json() == []
    payload = body(client, h, q(client, h, queueId=queue_id))
    assert desk(client, h)['queue'][0]['status'] == 'waiting'
    receipt = client.post('/appointments', headers=h, json=payload)
    assert receipt.status_code == 200, receipt.text
    aid = receipt.json()['id']
    assert client.post('/appointments', headers=h, json=payload).json()['id'] == aid
    assert desk(client, h)['queue'] == []
    with Session() as s:
        row = s.get(OperationRecord, queue_id)
        assert row.status == 'booked' and row.version == 2 and row.data['appointment'] == aid
        assert s.get(Appointment, aid).data['queueId'] == queue_id
        assert len(s.scalars(select(Event).where(Event.kind == 'walkin.booked')).all()) == 1


def test_queue_midnight_and_cancelled_review_cannot_create_appointment(client, monkeypatch):
    at(monkeypatch, START - timedelta(days=1))
    h = auth(client, 'M1')
    previous = register(client, h, day='2027-03-04')
    payload = body(client, h, q(client, h, queueId=previous['id']))
    assert client.post('/appointments', headers=h, json=payload).status_code == 409
    at(monkeypatch, datetime.fromisoformat('2027-03-04T16:00:00+00:00'))
    assert desk(client, h)['day'] == '2027-03-05'
    assert desk(client, h)['queue'] == []
    cancel = '/walkins/' + previous['id'] + '/cancel'
    assert client.post(cancel, headers=h, json=APPROVE).status_code == 409
    row = register(client, h, key='today')
    payload = body(client, h, q(client, h, queueId=row['id']))
    assert client.post('/walkins/' + row['id'] + '/cancel', headers=h, json=APPROVE).status_code == 200
    assert client.post('/appointments', headers=h, json=payload).status_code == 409
    assert client.get('/appointments', headers=h).json() == []


def test_reminders_respect_window_consent_store_and_appointment_revision(client, monkeypatch):
    h = auth(client, 'M1')
    receipt = client.post('/appointments', headers=h, json=body(client, h, q(client, h)))
    assert receipt.status_code == 200, receipt.text
    aid = receipt.json()['id']
    path = '/walkins/reminders/' + aid
    at(monkeypatch, START - timedelta(hours=24, seconds=1))
    assert desk(client, h)['reminders'] == []
    assert client.post(path, headers=h, json=APPROVE).status_code == 409
    at(monkeypatch, START - timedelta(hours=24))
    assert desk(client, h)['reminders'][0]['remindedAt'] is None
    with Session.begin() as s:
        s.get(Person, 'MH2').can_book = True
        customer = s.get(Person, 'C1')
        customer.data = {**customer.data, 'contactPrefs': {'denied': True}}
    other = auth(client, 'MH2')
    assert desk(client, other)['reminders'] == []
    assert client.post(path, headers=other, json=APPROVE).status_code == 404
    assert desk(client, h)['reminders'][0]['denied']
    assert client.post(path, headers=h, json=APPROVE).json()['detail']['code'] == 'CONTACT_DENIED'
    with Session.begin() as s:
        customer = s.get(Person, 'C1')
        customer.data = {**customer.data, 'contactPrefs': {'denied': False}}
    result = client.post(path, headers=h, json=APPROVE)
    assert result.status_code == 200, result.text
    assert client.post(path, headers=h, json=APPROVE).json() == result.json()
    assert desk(client, h)['reminders'][0]['remindedAt'] == result.json()['remindedAt']
    with Session.begin() as s:
        assert len(s.scalars(select(Event).where(Event.kind == 'walkin.reminded')).all()) == 1
        assert s.scalar(select(Message)) is None
        appointment = s.get(Appointment, aid)
        assert appointment.revision == 1 and appointment.status == 'scheduled'
        appointment.start -= timedelta(minutes=30)
        appointment.end -= timedelta(minutes=30)
        appointment.revision += 1
    assert desk(client, h)['reminders'][0]['remindedAt'] is None
    assert client.post(path, headers=h, json=APPROVE).status_code == 409
    at(monkeypatch, START - timedelta(minutes=30))
    assert desk(client, h)['reminders'] == []
    assert client.post(path, headers=h, json={**APPROVE, 'version': 2}).status_code == 409
