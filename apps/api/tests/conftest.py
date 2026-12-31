import os
# Store fixtures assert UTC database timestamps regardless of the local cluster timezone.
os.environ['PGTZ']='UTC'
os.environ['DATABASE_URL']='postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu_test'
os.environ['DEV_LOGIN']='true'
os.environ['MODEL_MODE']='stub'
os.environ['QIYU_COPILOT_MODE']='local'
os.environ['QIYU_DOUYIN_LIVE']='0'
os.environ['QIYU_DRAFT_ASSIST']='false'
import pytest
from datetime import datetime
from sqlalchemy import text
from fastapi.testclient import TestClient
from app.db import engine,Session
from app.db.seed import seed
from app.main import app

_test_guard=None

def pytest_sessionstart(session):
    global _test_guard
    _test_guard=engine.connect()
    if not _test_guard.scalar(text('SELECT pg_try_advisory_lock(48201321)')):
        _test_guard.close();_test_guard=None
        raise pytest.UsageError('qiyu_test 已有测试运行；请等待该轮结束再重试')

def pytest_sessionfinish(session,exitstatus):
    global _test_guard
    if _test_guard is not None:
        _test_guard.execute(text('SELECT pg_advisory_unlock(48201321)'))
        _test_guard.close();_test_guard=None

@pytest.fixture(autouse=True)
def fresh(monkeypatch,tmp_path):
    assert engine.url.database=='qiyu_test'
    monkeypatch.setenv('PUBLISH_STORAGE_DIR',str(tmp_path/'publishing'))
    with engine.begin() as c:
        c.execute(text('TRUNCATE operation_records, dashboards, workflow_runs, workflows, agent_profiles, publish_records, marketing_assets, marketing_contents, follow_up_tasks, appointment_waitlist, ledger_reconciliations, ledger_refunds, ledger_payments, ledger_orders, messages, events, receipts, appointments, reviews, quotes, tasks, logins, services, people, stores, role_mappings CASCADE'))
    seed()
    monkeypatch.setattr('app.services.booking.now',lambda:datetime.fromisoformat('2027-03-01T10:00:00+08:00'))
    monkeypatch.setattr('app.agents.workflow.clock',lambda:datetime.fromisoformat('2027-03-01T10:00:00+08:00'))

@pytest.fixture
def client(): return TestClient(app)

def auth(client,actor='C1'):
    r=client.post('/dev/login',json={'account':actor,'password':'qiyu-demo'})
    assert r.status_code==200,r.text
    return {'Authorization':'Bearer '+r.json()['token']}

def q(client,h,**extra):
    r=client.post('/quotes',headers=h,json={'customer':'C1','service':'1','staff':'E1','start':'2027-03-05T18:30:00+08:00',**extra})
    assert r.status_code==200,r.text
    return r.json()

def body(client,h,quote,key='test'):
    r=client.post('/reviews',headers=h,json={'quoteId':quote['id'],'version':quote['version']})
    assert r.status_code==200,r.text
    return {'quoteId':quote['id'],'version':quote['version'],'reviewId':r.json()['reviewId'],'key':key}

def send(client,h,text,t=None):
    from uuid import uuid4
    if t is None: t=client.post('/conversations',headers=h,json={}).json()
    r=client.post('/conversations/'+t['id']+'/messages',headers=h,json={'text':text,'clientId':uuid4().hex,'version':t['version']})
    assert r.status_code==200,r.text
    return r.json()
