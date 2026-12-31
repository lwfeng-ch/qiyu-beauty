from sqlalchemy import select

from app.db import Session
from app.db.models import Event
from app.services import ai_observability
from app.agents import salon_planner



def login(client, actor):
    response = client.post('/dev/login', json={'account': actor, 'password': 'qiyu-demo'})
    assert response.status_code == 200, response.text
    return {'Authorization': 'Bearer ' + response.json()['token']}


def test_record_stores_only_bounded_safe_fields():
    with Session.begin() as s:
        actor = s.get(__import__('app.db.models', fromlist=['Person']).Person, 'M1')
        ai_observability.record(s, actor, {
            'status': 'success', 'live': True, 'model': 'qwen/model', 'latencyMs': 42,
            'intent': 'manager.review', 'prompt': '顾客电话 13800138000',
            'response': '这是不应写入数据库的原文',
        })
    with Session() as s:
        row = s.scalar(select(Event).where(Event.kind == ai_observability.MODEL_CALL))
        assert row is not None
        assert row.data['status'] == 'success'
        assert row.data['latencyMs'] == 42
        assert 'prompt' not in row.data and 'response' not in row.data
        assert '13800138000' not in str(row.data)


def test_quality_summary_is_store_scoped_and_manager_only(client):
    with Session.begin() as s:
        actor = s.get(__import__('app.db.models', fromlist=['Person']).Person, 'M1')
        for status, latency in [('success', 100), ('timeout', 900)]:
            ai_observability.record(s, actor, {'status': status, 'live': True, 'latencyMs': latency})
    result = client.get('/ai-quality/summary?days=30', headers=login(client, 'M1'))
    assert result.status_code == 200, result.text
    body = result.json()
    assert body['calls'] == 2
    assert body['fallback'] == 1
    assert body['statuses']['success'] == 1
    assert body['p95LatencyMs'] == 900
    assert client.get('/ai-quality/summary', headers=login(client, 'C1')).status_code == 403


def test_local_planner_observation_is_explicit_and_fast(monkeypatch):
    plan, observation = salon_planner.infer_with_observation('customer', None)
    assert plan == {}
    assert observation['status'] == 'skipped'
    assert observation['live'] is False
    assert observation['fallback'] is False
