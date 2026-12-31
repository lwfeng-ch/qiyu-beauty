from sqlalchemy import select

from app.db import Session
from app.db.models import Event, Person


def login(client, actor):
    response = client.post('/dev/login', json={'account': actor, 'password': 'qiyu-demo'})
    assert response.status_code == 200, response.text
    return {'Authorization': 'Bearer ' + response.json()['token']}


def test_customer_export_and_deletion_preview_are_non_destructive(client):
    headers = login(client, 'C1')
    export = client.get('/privacy/export-preview/C1', headers=headers)
    assert export.status_code == 200, export.text
    assert export.json()['previewOnly'] is True
    blocked = client.post('/privacy/deletion-preview', json={'customerId': 'C1', 'confirmed': False}, headers=headers)
    assert blocked.status_code == 422
    preview = client.post('/privacy/deletion-preview', json={'customerId': 'C1', 'confirmed': True}, headers=headers)
    assert preview.status_code == 200, preview.text
    assert preview.json()['previewOnly'] is True
    assert '账本' in ''.join(preview.json()['preservedFacts'])
    with Session() as s:
        assert s.get(Person, 'C1') is not None


def test_consent_requires_confirmation_and_manager_summary_is_scoped(client):
    headers = login(client, 'C1')
    denied = client.post('/privacy/consent', json={'customerId': 'C1', 'allowMarketing': True, 'confirmed': False}, headers=headers)
    assert denied.status_code == 422
    allowed = client.post('/privacy/consent', json={'customerId': 'C1', 'allowMarketing': True, 'confirmed': True}, headers=headers)
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()['contactPrefs']['allowMarketing'] is True
    manager = login(client, 'M1')
    summary = client.get('/privacy/summary', headers=manager)
    assert summary.status_code == 200, summary.text
    assert summary.json()['dataMode'] == 'synthetic'
    with Session() as s:
        assert s.scalar(select(Event).where(Event.kind == 'privacy.consent.updated')) is not None
