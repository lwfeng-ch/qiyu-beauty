from datetime import datetime, timedelta

from sqlalchemy import select

from app.db import Session
from app.db.models import Appointment
from app.services import booking
from conftest import auth, send


def test_reception_sla_queue_marks_overdue_and_recall_draft_respects_prefs(client, monkeypatch):
    manager = auth(client, 'M1')
    guest = auth(client, 'C1')
    thread = send(client, guest, '联系店员')
    future = booking.now() + timedelta(minutes=4)
    monkeypatch.setattr(booking, 'now', lambda: future)
    queue = client.get('/reception/sla', headers=manager)
    assert queue.status_code == 200, queue.text
    assert queue.json()['overdue'] >= 1
    assert queue.json()['items'][0]['id'] == thread['id']

    with Session.begin() as s:
        appointment = s.scalar(select(Appointment).where(Appointment.customer == 'C1'))
        if appointment:
            appointment.status = 'completed'
            appointment.service_started_at = appointment.start
            appointment.service_completed_at = appointment.end
    candidates = client.get('/retention/recall-candidates', headers=manager)
    assert candidates.status_code == 200, candidates.text
    assert 'C1' not in {item['customer'] for item in candidates.json()['items']}
    unallowed = client.post('/retention/recall-draft/C1', headers=manager,
                            json={'confirmed': True})
    assert unallowed.status_code == 409
    assert unallowed.json()['detail']['code'] == 'MARKETING_NOT_ALLOWED'
    if candidates.json()['items']:
        customer = candidates.json()['items'][0]['customer']
        draft = client.post('/retention/recall-draft/' + customer, headers=manager,
                            json={'confirmed': True, 'note': '请在站内核对后处理'} )
        assert draft.status_code == 200, draft.text
        assert draft.json()['kind'] == 'recall'

    denied = client.post('/customers/C1/contact-prefs', headers=manager,
                         json={'denied': True, 'note': '拒绝营销'})
    assert denied.status_code == 200
    blocked = client.post('/retention/recall-draft/C1', headers=manager,
                          json={'confirmed': True})
    assert blocked.status_code == 409
