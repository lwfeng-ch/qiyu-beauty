# -*- coding: utf-8 -*-
"""P5 quick acceptance: agent profiles, workflow canvas and deterministic runs (qiyu_test, repeatable)."""
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ['DATABASE_URL'] = 'postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/qiyu_test'
os.environ['DEV_LOGIN'] = 'true'
os.environ['MODEL_MODE'] = 'stub'
os.environ.setdefault('PUBLISH_STORAGE_DIR', str(Path(tempfile.gettempdir()) / 'qiyu-p5-accept-publishing'))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from sqlalchemy import select, func
from app.main import app
from app.db import Session
from app.db.models import (AgentProfile, Appointment, FollowUpTask, LedgerOrder,
                           MarketingContent, Person, Task, Workflow, WorkflowRun)
from app.db.seed import seed


def login(client, account):
    r = client.post('/dev/login', json={'account': account, 'password': 'qiyu-demo'})
    assert r.status_code == 200, (account, r.status_code, r.text)
    return {'Authorization': 'Bearer ' + r.json()['token']}


def cleanup():
    with Session.begin() as s:
        for row in list(s.scalars(select(WorkflowRun))):
            s.delete(row)
        s.flush()
        for row in list(s.scalars(select(Workflow))):
            s.delete(row)
        s.flush()
        for row in list(s.scalars(select(AgentProfile))):
            s.delete(row)


def business_counts():
    with Session() as s:
        return {model.__name__: s.scalar(select(func.count()).select_from(model))
                for model in (Appointment, Task, FollowUpTask, LedgerOrder, MarketingContent)}


def main():
    seed()
    cleanup()
    with Session.begin() as s:
        p = s.get(Person, 'P5_F1')
        if p is None:
            s.add(Person(id='P5_F1', store='H1', name='前台样例', role='manager', can_book=False,
                         can_manage_access=False, role_code='front_desk', data={}))
        else:
            p.role_code = 'front_desk'
            p.active = True
    client = TestClient(app)
    m = login(client, 'M1')
    f = login(client, 'P5_F1')
    c = login(client, 'C1')
    e = login(client, 'E1')
    other = login(client, 'MH2')

    agent_body = {'name': '验收接待智能体', 'kind': 'reception',
                  'systemPrompt': '你是门店验收用的接待助手。',
                  'actions': ['reply_customer', 'create_appointment_draft', 'escalate_human'],
                  'requestKey': 'p5-acc-ag'}
    ar = client.post('/agents', headers=m, json=agent_body)
    assert ar.status_code == 200, ar.text
    agent = ar.json()
    aid = agent['id']
    assert agent['status'] == 'active' and agent['revision'] == 1
    replay = client.post('/agents', headers=m, json=agent_body)
    assert replay.status_code == 200 and replay.json()['id'] == aid
    bad_action = client.post('/agents', headers=m, json={**agent_body, 'actions': ['transfer_money']})
    assert bad_action.status_code == 422 and bad_action.json()['detail']['code'] == 'INVALID_AGENT'

    nodes = [
        {'id': 't1', 'type': 'trigger', 'label': '顾客咨询触发'},
        {'id': 'c1', 'type': 'condition', 'label': '是否预约意向',
         'config': {'field': 'intent', 'op': 'eq', 'value': 'book'}},
        {'id': 'a1', 'type': 'action', 'label': '生成预约草稿待确认', 'agentId': aid,
         'action': 'create_appointment_draft', 'config': {'customerId': 'C1', 'note': '验收建议'}},
        {'id': 'r1', 'type': 'reply', 'label': '回复文案', 'text': '已记录您的预约意向，稍后由门店同事为您确认。'},
    ]
    edges = [{'from': 't1', 'to': 'c1'}, {'from': 'c1', 'to': 'a1', 'label': 'true'},
             {'from': 'c1', 'to': 'r1', 'label': 'false'}, {'from': 'a1', 'to': 'r1'}]
    wf_body = {'name': '验收预约接待流程', 'nodes': nodes, 'edges': edges, 'requestKey': 'p5-acc-wf'}
    wr = client.post('/workflows', headers=m, json=wf_body)
    assert wr.status_code == 200, wr.text
    wf = wr.json()
    wid = wf['id']
    assert wf['status'] == 'draft' and wf['version'] == 1 and wf['published'] is False
    replay_wf = client.post('/workflows', headers=m, json=wf_body)
    assert replay_wf.status_code == 200 and replay_wf.json()['id'] == wid
    val = client.post('/workflows/' + wid + '/validate', headers=m)
    assert val.status_code == 200 and val.json()['valid'] is True, val.text
    run_before = client.post('/workflows/' + wid + '/runs', headers=m, json={'input': {'intent': 'book'}})
    assert run_before.status_code == 409 and run_before.json()['detail']['code'] == 'WORKFLOW_NOT_PUBLISHED'
    pub = client.post('/workflows/' + wid + '/publish', headers=m, json={'note': '验收发布'})
    assert pub.status_code == 200, pub.text
    assert pub.json()['status'] == 'published' and pub.json()['version'] == 1 and pub.json()['published'] is True

    before_counts = business_counts()
    with Session() as s:
        before_runs = s.scalar(select(func.count()).select_from(WorkflowRun))
    run_body = {'input': {'intent': 'book', 'customerId': 'C1'}, 'requestKey': 'p5-acc-run-1'}
    rr = client.post('/workflows/' + wid + '/runs', headers=m, json=run_body)
    assert rr.status_code == 200, rr.text
    out = rr.json()
    assert out['status'] == 'completed' and out['workflowId'] == wid and out['workflowVersion'] == 1
    assert [x['nodeId'] for x in out['steps']] == ['t1', 'c1', 'a1', 'r1']
    assert out['steps'][1]['outcome'] == 'passed'
    assert out['pendingActions'][0]['action'] == 'create_appointment_draft'
    assert out['pendingActions'][0]['status'] == 'pending_confirmation'
    assert out['outputs'][0]['text'].startswith('已记录您的预约意向')
    replay_run = client.post('/workflows/' + wid + '/runs', headers=m, json=run_body)
    assert replay_run.status_code == 200 and replay_run.json()['id'] == out['id']
    other_input = client.post('/workflows/' + wid + '/runs', headers=m, json={'input': {'intent': 'price'}})
    assert other_input.status_code == 200, other_input.text
    branch = other_input.json()
    assert [x['nodeId'] for x in branch['steps']] == ['t1', 'c1', 'r1'] and branch['pendingActions'] == []
    assert branch['steps'][1]['outcome'] == 'failed'
    assert business_counts() == before_counts
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(WorkflowRun)) == before_runs + 2
    runs_list = client.get('/workflows/' + wid + '/runs', headers=m)
    assert runs_list.status_code == 200 and len(runs_list.json()) >= 2
    detail = client.get('/workflow-runs/' + out['id'], headers=m)
    assert detail.status_code == 200 and detail.json()['steps'] == out['steps']

    upd = client.post('/workflows/' + wid + '/update', headers=m, json={'name': '验收预约接待流程 v2'})
    assert upd.status_code == 200 and upd.json()['status'] == 'draft' and upd.json()['published'] is True, upd.text
    still = client.post('/workflows/' + wid + '/runs', headers=m, json={'input': {'intent': 'book'}})
    assert still.status_code == 200 and still.json()['workflowVersion'] == 1, still.text
    pub2 = client.post('/workflows/' + wid + '/publish', headers=m, json={})
    assert pub2.status_code == 200 and pub2.json()['version'] == 2 and pub2.json()['status'] == 'published', pub2.text

    cyc_nodes = [{'id': 't1', 'type': 'trigger', 'label': '触发'},
                 {'id': 'r1', 'type': 'reply', 'label': '问候', 'text': '您好'},
                 {'id': 'r2', 'type': 'reply', 'label': '回访', 'text': '再会'}]
    cyc_edges = [{'from': 't1', 'to': 'r1'}, {'from': 'r1', 'to': 'r2'}, {'from': 'r2', 'to': 'r1'}]
    bad_upd = client.post('/workflows/' + wid + '/update', headers=m, json={'nodes': cyc_nodes, 'edges': cyc_edges})
    assert bad_upd.status_code == 200
    bad_val = client.post('/workflows/' + wid + '/validate', headers=m)
    assert bad_val.status_code == 200 and bad_val.json()['valid'] is False
    assert any(x['code'] == 'CYCLE' for x in bad_val.json()['errors'])
    bad_pub = client.post('/workflows/' + wid + '/publish', headers=m, json={})
    assert bad_pub.status_code == 422 and bad_pub.json()['detail']['code'] == 'WORKFLOW_INVALID'

    assert client.get('/agents', headers=c).status_code == 403
    assert client.get('/workflows', headers=e).status_code == 403
    assert client.get('/workflows', headers=f).status_code == 200
    fd_create = client.post('/workflows', headers=f, json={**wf_body, 'requestKey': 'p5-acc-fd'})
    assert fd_create.status_code == 403, fd_create.text
    fd_run = client.post('/workflows/' + wid + '/runs', headers=f, json={'input': {'intent': 'book'}})
    assert fd_run.status_code == 403, fd_run.text
    assert client.get('/workflows/' + wid, headers=other).status_code == 404
    assert client.get('/workflow-runs/' + out['id'], headers=other).status_code == 404
    assert client.get('/workflows', headers=other).json() == []
    assert client.get('/agents', headers=other).json() == []

    good_upd = client.post('/workflows/' + wid + '/update', headers=m, json={'nodes': nodes, 'edges': edges})
    assert good_upd.status_code == 200
    pub3 = client.post('/workflows/' + wid + '/publish', headers=m, json={})
    assert pub3.status_code == 200 and pub3.json()['version'] == 3, pub3.text
    dis = client.post('/agents/' + aid + '/update', headers=m, json={'active': False})
    assert dis.status_code == 200 and dis.json()['status'] == 'disabled', dis.text
    blocked_run = client.post('/workflows/' + wid + '/runs', headers=m, json={'input': {'intent': 'book'}})
    assert blocked_run.status_code == 409 and blocked_run.json()['detail']['code'] == 'AGENT_DISABLED', blocked_run.text
    assert business_counts() == before_counts

    print(json.dumps({
        'ok': True,
        'agent': {'id': aid, 'name': agent['name'], 'actions': agent['actions'], 'statusAfterDisable': dis.json()['status']},
        'workflow': {'id': wid, 'status': pub3.json()['status'], 'version': pub3.json()['version']},
        'run': {'id': out['id'], 'workflowVersion': out['workflowVersion'],
                'steps': [x['nodeId'] + ':' + x['outcome'] for x in out['steps']],
                'pendingActions': [{k: v for k, v in x.items() if k != 'params'} for x in out['pendingActions']],
                'outputs': out['outputs']},
        'branchSteps': [x['nodeId'] + ':' + x['outcome'] for x in branch['steps']],
        'cycleErrors': [x['code'] for x in bad_val.json()['errors']],
        'permissions': {'customerAgentsStatus': 403, 'staffWorkflowsStatus': 403,
                        'frontDeskListStatus': 200, 'frontDeskCreateStatus': fd_create.status_code,
                        'frontDeskRunStatus': fd_run.status_code, 'crossStoreStatus': 404},
        'disabledAgentRunStatus': blocked_run.status_code,
        'disabledAgentRunCode': blocked_run.json()['detail']['code'],
        'businessCountsUnchanged': business_counts() == before_counts,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
