from datetime import datetime

from conftest import auth, body, q
from app.db import Session
from app.db.models import Appointment


def test_frontdesk_preview_arrival_is_scoped_and_idempotent(client, monkeypatch):
    now = datetime.fromisoformat('2027-03-05T10:00:00+08:00')
    monkeypatch.setattr('app.services.booking.now', lambda: now)
    manager = auth(client, 'M1')
    created = client.post('/appointments', headers=manager,
                          json=body(client, manager, q(client, manager,
                                                       start='2027-03-05T18:30:00+08:00')))
    assert created.status_code == 200, created.text
    aid = created.json()['id']
    with Session() as session:
        revision = session.get(Appointment, aid).revision
    preview = client.post('/frontdesk/preview', headers=manager,
                          json={'text': '林知夏 水光沁润补水护理'})
    assert preview.status_code == 200, preview.text
    assert any(row['appointment'] == aid for row in preview.json()['matches'])
    denied = client.get('/frontdesk/prepare', headers=manager)
    assert denied.status_code == 403
    monkeypatch.setattr('app.services.booking.now', lambda: datetime.fromisoformat('2027-03-05T19:00:00+08:00'))
    arrival = client.post('/frontdesk/arrive', headers=manager, json={
        'appointmentId': aid, 'revision': revision, 'requestKey': 'arrive-1', 'confirmed': True,
    })
    assert arrival.status_code == 200, arrival.text
    assert arrival.json()['status'] == 'arrived'
    assert client.post('/frontdesk/arrive', headers=manager, json={
        'appointmentId': aid, 'revision': revision, 'requestKey': 'arrive-1', 'confirmed': True,
    }).json()['deduped'] is True


def test_staff_preparation_is_personal(client, monkeypatch):
    now = datetime.fromisoformat('2027-03-05T10:00:00+08:00')
    monkeypatch.setattr('app.services.booking.now', lambda: now)
    staff = auth(client, 'E1')
    result = client.get('/frontdesk/prepare', headers=staff)
    assert result.status_code == 200, result.text
    assert 'checklist' in result.json()
    assert client.post('/frontdesk/arrive', headers=staff, json={
        'appointmentId': 'missing', 'revision': 1, 'requestKey': 'x', 'confirmed': True,
    }).status_code == 403
