"""HTTP-level guards for the assistant task and quality routes."""

from conftest import auth


def test_copilot_tasks_get_dismiss_and_idempotent(client):
    headers = auth(client, 'C1')
    response = client.get('/copilot/tasks', headers=headers)
    assert response.status_code == 200, response.text
    tasks = response.json()['tasks']
    assert tasks and len(tasks) <= 5
    task_id = tasks[0]['id']

    dismissed = client.post(f'/copilot/tasks/{task_id}/dismiss', headers=headers)
    assert dismissed.status_code == 200, dismissed.text
    assert dismissed.json()['status'] == 'dismissed'

    repeated = client.post(f'/copilot/tasks/{task_id}/dismiss', headers=headers)
    assert repeated.status_code == 404
    remaining = client.get('/copilot/tasks', headers=headers)
    assert remaining.status_code == 200
    assert task_id not in {item['id'] for item in remaining.json()['tasks']}


def test_copilot_tasks_requires_session_and_keeps_role_scope(client):
    assert client.get('/copilot/tasks').status_code in (401, 403)
    staff = client.get('/copilot/tasks', headers=auth(client, 'E1'))
    assert staff.status_code == 200, staff.text
    assert all(item['source'] in {'appointment', 'rebook'} for item in staff.json()['tasks'])


def test_ai_quality_and_growth_routes_are_manager_scoped(client):
    manager = auth(client, 'M1')
    quality = client.get('/ai-quality/summary', headers=manager)
    assert quality.status_code == 200, quality.text
    assert quality.json()['store'] == 'H1'

    attribution = client.get('/growth/attribution', headers=manager)
    assert attribution.status_code == 200, attribution.text
    assert attribution.json()['localOnly'] is True

    customer = auth(client, 'C1')
    assert client.get('/ai-quality/summary', headers=customer).status_code == 403
    assert client.get('/growth/attribution', headers=customer).status_code == 403

