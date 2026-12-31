"""HTTP regression coverage for the P1 in-store and channel policy routes."""
from sqlalchemy import select

from app.db import Session
from app.db.models import Appointment
from conftest import auth, body, q


def _complete_customer_visit(client, manager):
    with Session.begin() as session:
        appointment = session.scalar(
            select(Appointment).where(Appointment.store == 'H1', Appointment.customer == 'C1')
            .order_by(Appointment.start).limit(1)
        )
    if appointment is None:
        created = client.post('/appointments', headers=manager,
                              json=body(client, manager, q(client, manager,
                                                           start='2027-03-05T18:30:00+08:00')))
        assert created.status_code == 200, created.text
        with Session() as session:
            appointment = session.get(Appointment, created.json()['id'])
    with Session.begin() as session:
        appointment = session.get(Appointment, appointment.id)
        appointment.status = 'completed'
        appointment.service_started_at = appointment.start
        appointment.service_completed_at = appointment.end
        return appointment.id


def test_sla_and_recall_routes_are_role_scoped_and_contact_safe(client):
    manager = auth(client, 'M1')
    customer = auth(client, 'C1')
    readonly = auth(client, 'M2')

    assert client.get('/reception/sla', headers=manager).status_code == 200
    assert client.get('/reception/sla', headers=customer).status_code == 403
    assert client.get('/reception/sla', headers=readonly).status_code == 200

    _complete_customer_visit(client, manager)
    candidates = client.get('/retention/recall-candidates', headers=manager)
    assert candidates.status_code == 200, candidates.text
    assert isinstance(candidates.json()['items'], list)

    denied = client.post('/customers/C1/contact-prefs', headers=manager,
                         json={'denied': True, 'note': '不接受营销触达'})
    assert denied.status_code == 200, denied.text
    blocked = client.post('/retention/recall-draft/C1', headers=manager,
                          json={'confirmed': True, 'note': '站内核对'})
    assert blocked.status_code == 409, blocked.text
    assert client.get('/retention/recall-candidates', headers=customer).status_code == 403


def test_frontdesk_and_channel_policy_routes_keep_store_boundaries(client):
    manager = auth(client, 'M1')
    customer = auth(client, 'C1')
    readonly = auth(client, 'M2')

    assert client.post('/frontdesk/preview', headers=customer,
                       json={'text': '林知夏 水光沁润补水护理'}).status_code == 403
    preview = client.post('/frontdesk/preview', headers=manager,
                          json={'text': '林知夏 水光沁润补水护理'})
    assert preview.status_code == 200, preview.text
    assert preview.json()['needsConfirmation'] is True

    summary = client.get('/channel-policy/summary', headers=manager)
    assert summary.status_code == 200, summary.text
    data = summary.json()
    assert data['writableStores'] == ['H1'] and data['localOnly'] is True
    assert client.get('/channel-policy/summary', headers=readonly).status_code == 200
    assert client.get('/channel-policy/summary', headers=customer).status_code == 403

    readable = [store['id'] for store in data['readableStores']]
    other_store = next((store for store in readable if store != 'H1'), None)
    if other_store:
        allowed = client.post('/channel-policy/check', headers=manager,
                              json={'operation': 'read', 'storeId': other_store, 'channel': 'mock'})
        assert allowed.status_code == 200, allowed.text
        denied_write = client.post('/channel-policy/check', headers=manager,
                                   json={'operation': 'write', 'storeId': other_store, 'channel': 'mock'})
        assert denied_write.status_code == 403, denied_write.text

    fake = client.post('/channel-policy/fake/authorize', headers=manager,
                       json={'channel': 'mock', 'account': '本机演示账号', 'scopes': ['content.submit']})
    assert fake.status_code == 200, fake.text
    assert fake.json()['mode'] == 'fake'
    assert client.post('/channel-policy/fake/authorize', headers=readonly,
                       json={'channel': 'mock'}).status_code == 403


def test_recall_draft_requires_confirmation_and_fake_channel_rejects_unknown_channel(client):
    manager = auth(client, 'M1')
    _complete_customer_visit(client, manager)
    denied_confirmation = client.post('/retention/recall-draft/C1', headers=manager,
                                      json={'confirmed': False})
    assert denied_confirmation.status_code == 422
    unsupported = client.post('/channel-policy/check', headers=manager,
                              json={'operation': 'read', 'channel': 'unknown-channel'})
    assert unsupported.status_code == 422
