from sqlalchemy import select, func
from app.db import Session
from app.db.models import (AgentProfile, Appointment, Event, FollowUpTask, LedgerOrder,
                           MarketingContent, Person, Task, Workflow, WorkflowRun)
from conftest import auth

AGENT = {'name': '接待智能体', 'kind': 'reception',
         'systemPrompt': '你是门店接待助手，只回答门店服务与预约相关的问题。',
         'actions': ['reply_customer', 'create_appointment_draft', 'escalate_human']}


def front_desk(client):
    with Session.begin() as s:
        s.add(Person(id='P5FD1', store='H1', name='前台小周', role='manager', can_book=False,
                     can_manage_access=False, role_code='front_desk', data={}))
    return auth(client, 'P5FD1')


def make_agent(client, headers, key='p5-ag-1'):
    r = client.post('/agents', headers=headers, json={**AGENT, 'requestKey': key})
    assert r.status_code == 200, r.text
    return r.json()


def canvas(agent_id, suffix=''):
    nodes = [
        {'id': 't1', 'type': 'trigger', 'label': '顾客咨询触发'},
        {'id': 'c1', 'type': 'condition', 'label': '是否预约意向',
         'config': {'field': 'intent', 'op': 'eq', 'value': 'book'}},
        {'id': 'a1', 'type': 'action', 'label': '生成预约草稿待确认', 'agentId': agent_id,
         'action': 'create_appointment_draft', 'config': {'customerId': 'C1', 'note': '工作流建议'}},
        {'id': 'r1', 'type': 'reply', 'label': '回复文案', 'text': '已记录您的预约意向，稍后由门店同事为您确认。'},
    ]
    edges = [{'from': 't1', 'to': 'c1'}, {'from': 'c1', 'to': 'a1', 'label': 'true'},
             {'from': 'c1', 'to': 'r1', 'label': 'false'}, {'from': 'a1', 'to': 'r1'}]
    return {'name': '预约接待流程' + suffix, 'nodes': nodes, 'edges': edges}


def make_workflow(client, headers, agent_id, key='p5-wf-1', suffix=''):
    body = {**canvas(agent_id, suffix), 'requestKey': key}
    r = client.post('/workflows', headers=headers, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def business_counts():
    with Session() as s:
        return {model.__name__: s.scalar(select(func.count()).select_from(model))
                for model in (Appointment, Task, FollowUpTask, LedgerOrder, MarketingContent)}


def test_agent_profile_lifecycle_and_permissions(client):
    m = auth(client, 'M1')
    agent = make_agent(client, m)
    assert agent['status'] == 'active' and agent['kind'] == 'reception' and agent['revision'] == 1
    assert agent['actions'] == AGENT['actions'] and agent['systemPrompt'] == AGENT['systemPrompt']
    replay = client.post('/agents', headers=m, json={**AGENT, 'requestKey': 'p5-ag-1'})
    assert replay.status_code == 200 and replay.json()['id'] == agent['id']
    dup = client.post('/agents', headers=m, json={**AGENT, 'requestKey': 'p5-ag-1b'})
    assert dup.status_code == 200 and dup.json()['id'] == agent['id']
    listing = client.get('/agents', headers=m)
    assert listing.status_code == 200 and [x['id'] for x in listing.json()] == [agent['id']]
    assert client.get('/agents', headers=m, params={'kind': 'reception'}).json()[0]['id'] == agent['id']
    assert client.get('/agents', headers=m, params={'kind': 'followup'}).json() == []
    detail = client.get('/agents/' + agent['id'], headers=m)
    assert detail.status_code == 200 and detail.json()['name'] == AGENT['name']
    upd = client.post('/agents/' + agent['id'] + '/update', headers=m,
                      json={'actions': ['reply_customer'], 'note': '收敛动作'})
    assert upd.status_code == 200, upd.text
    assert upd.json()['revision'] == 2 and upd.json()['actions'] == ['reply_customer']
    bad = client.post('/agents', headers=m, json={**AGENT, 'actions': ['transfer_money'], 'requestKey': 'p5-ag-bad'})
    assert bad.status_code == 422 and bad.json()['detail']['code'] == 'INVALID_AGENT'
    arch = client.post('/agents/' + agent['id'] + '/archive', headers=m, json={'note': '下线'})
    assert arch.status_code == 200 and arch.json()['status'] == 'archived' and arch.json()['revision'] == 3
    arch2 = client.post('/agents/' + agent['id'] + '/archive', headers=m, json={})
    assert arch2.status_code == 200 and arch2.json()['revision'] == 3
    blocked = client.post('/agents/' + agent['id'] + '/update', headers=m, json={'name': '改名'})
    assert blocked.status_code == 409 and blocked.json()['detail']['code'] == 'INVALID_STATE'
    c = auth(client, 'C1')
    e = auth(client, 'E1')
    assert client.get('/agents', headers=c).status_code == 403
    assert client.post('/agents', headers=e, json=AGENT).status_code == 403
    fd = front_desk(client)
    me = client.get('/me', headers=fd).json()
    assert 'agent.view' in me['permissions'] and 'agent.manage' not in me['permissions']
    assert client.get('/agents', headers=fd).status_code == 200
    assert client.post('/agents', headers=fd, json={**AGENT, 'requestKey': 'p5-ag-fd'}).status_code == 403
    other = auth(client, 'MH2')
    assert client.get('/agents/' + agent['id'], headers=other).status_code == 404
    assert client.get('/agents', headers=other).json() == []
    with Session() as s:
        kinds = {row.kind for row in s.scalars(select(Event))}
        assert {'agent.created', 'agent.updated', 'agent.archived'} <= kinds


def test_workflow_validation_publish_and_versions(client):
    m = auth(client, 'M1')
    agent = make_agent(client, m)
    wf = make_workflow(client, m, agent['id'])
    assert wf['status'] == 'draft' and wf['version'] == 1 and wf['published'] is False
    assert [n['id'] for n in wf['nodes']] == ['t1', 'c1', 'a1', 'r1']
    assert len(wf['edges']) == 4
    replay = client.post('/workflows', headers=m, json={**canvas(agent['id']), 'requestKey': 'p5-wf-1'})
    assert replay.status_code == 200 and replay.json()['id'] == wf['id']
    detail = client.get('/workflows/' + wf['id'], headers=m)
    assert detail.status_code == 200 and detail.json()['name'] == wf['name']
    assert client.get('/workflows', headers=m, params={'status': 'draft'}).json()[0]['id'] == wf['id']
    val = client.post('/workflows/' + wf['id'] + '/validate', headers=m)
    assert val.status_code == 200, val.text
    assert val.json()['valid'] is True and val.json()['errors'] == []
    before = client.post('/workflows/' + wf['id'] + '/runs', headers=m, json={'input': {'intent': 'book'}})
    assert before.status_code == 409 and before.json()['detail']['code'] == 'WORKFLOW_NOT_PUBLISHED'
    pub = client.post('/workflows/' + wf['id'] + '/publish', headers=m, json={'note': '首次发布'})
    assert pub.status_code == 200, pub.text
    assert pub.json()['status'] == 'published' and pub.json()['version'] == 1 and pub.json()['published'] is True
    upd = client.post('/workflows/' + wf['id'] + '/update', headers=m, json={'name': '预约接待流程 v2'})
    assert upd.status_code == 200, upd.text
    assert upd.json()['status'] == 'draft' and upd.json()['version'] == 1 and upd.json()['published'] is True
    still = client.post('/workflows/' + wf['id'] + '/runs', headers=m, json={'input': {'intent': 'book'}})
    assert still.status_code == 200 and still.json()['workflowVersion'] == 1
    pub2 = client.post('/workflows/' + wf['id'] + '/publish', headers=m, json={})
    assert pub2.status_code == 200 and pub2.json()['version'] == 2 and pub2.json()['status'] == 'published'
    dup_nodes = [{'id': 't1', 'type': 'trigger', 'label': 'A'}, {'id': 't1', 'type': 'reply', 'label': 'B', 'text': '您好'}]
    dup = client.post('/workflows/' + wf['id'] + '/update', headers=m, json={'nodes': dup_nodes, 'edges': []})
    assert dup.status_code == 200
    dup_val = client.post('/workflows/' + wf['id'] + '/validate', headers=m).json()
    assert dup_val['valid'] is False and any(e['code'] == 'DUPLICATE_ID' for e in dup_val['errors'])
    cyc_nodes = [{'id': 't1', 'type': 'trigger', 'label': '触发'},
                 {'id': 'r1', 'type': 'reply', 'label': '问候', 'text': '您好'},
                 {'id': 'r2', 'type': 'reply', 'label': '回访', 'text': '再会'}]
    cyc_edges = [{'from': 't1', 'to': 'r1'}, {'from': 'r1', 'to': 'r2'}, {'from': 'r2', 'to': 'r1'}]
    upd2 = client.post('/workflows/' + wf['id'] + '/update', headers=m, json={'nodes': cyc_nodes, 'edges': cyc_edges})
    assert upd2.status_code == 200
    cyc_val = client.post('/workflows/' + wf['id'] + '/validate', headers=m).json()
    assert cyc_val['valid'] is False and any(e['code'] == 'CYCLE' for e in cyc_val['errors'])
    bad_pub = client.post('/workflows/' + wf['id'] + '/publish', headers=m, json={})
    assert bad_pub.status_code == 422 and bad_pub.json()['detail']['code'] == 'WORKFLOW_INVALID'
    c = auth(client, 'C1')
    e = auth(client, 'E1')
    assert client.get('/workflows', headers=c).status_code == 403
    assert client.get('/workflows', headers=e).status_code == 403
    fd = front_desk(client)
    me = client.get('/me', headers=fd).json()
    assert 'workflow.view' in me['permissions'] and 'workflow.manage' not in me['permissions']
    assert client.get('/workflows', headers=fd).status_code == 200
    assert client.post('/workflows', headers=fd, json={**canvas(agent['id']), 'requestKey': 'p5-wf-fd'}).status_code == 403
    other = auth(client, 'MH2')
    assert client.get('/workflows', headers=other).json() == []
    assert client.get('/workflows/' + wf['id'], headers=other).status_code == 404
    arch = client.post('/workflows/' + wf['id'] + '/archive', headers=m, json={'note': '验收归档'})
    assert arch.status_code == 200 and arch.json()['status'] == 'archived'
    arch2 = client.post('/workflows/' + wf['id'] + '/archive', headers=m, json={})
    assert arch2.status_code == 200 and arch2.json()['status'] == 'archived'
    gone = client.post('/workflows/' + wf['id'] + '/runs', headers=m, json={'input': {'intent': 'book'}})
    assert gone.status_code == 409 and gone.json()['detail']['code'] == 'WORKFLOW_ARCHIVED'
    assert client.post('/workflows/' + wf['id'] + '/update', headers=m, json={'name': 'x'}).status_code == 409


def test_workflow_run_is_deterministic_and_side_effect_free(client):
    m = auth(client, 'M1')
    agent = make_agent(client, m)
    wf = make_workflow(client, m, agent['id'])
    pub = client.post('/workflows/' + wf['id'] + '/publish', headers=m, json={})
    assert pub.status_code == 200 and pub.json()['version'] == 1
    before = business_counts()
    r = client.post('/workflows/' + wf['id'] + '/runs', headers=m,
                    json={'input': {'intent': 'book', 'customerId': 'C1'}, 'requestKey': 'p5-run-1'})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out['status'] == 'completed' and out['workflowId'] == wf['id'] and out['workflowVersion'] == 1
    assert [x['nodeId'] for x in out['steps']] == ['t1', 'c1', 'a1', 'r1']
    assert out['steps'][1]['outcome'] == 'passed' and out['steps'][1]['actual'] == 'book'
    assert out['pendingActions'] == [{'nodeId': 'a1', 'agentId': agent['id'], 'agentName': AGENT['name'],
                                      'action': 'create_appointment_draft',
                                      'params': {'customerId': 'C1', 'note': '工作流建议'},
                                      'status': 'pending_confirmation'}]
    assert out['outputs'] == [{'nodeId': 'r1', 'text': '已记录您的预约意向，稍后由门店同事为您确认。'}]
    assert business_counts() == before
    replay = client.post('/workflows/' + wf['id'] + '/runs', headers=m,
                         json={'input': {'intent': 'book', 'customerId': 'C1'}, 'requestKey': 'p5-run-1'})
    assert replay.status_code == 200 and replay.json()['id'] == out['id']
    again = client.post('/workflows/' + wf['id'] + '/runs', headers=m,
                        json={'input': {'intent': 'book', 'customerId': 'C1'}, 'requestKey': 'p5-run-1b'})
    assert again.status_code == 200 and again.json()['id'] != out['id'] and again.json()['steps'] == out['steps']
    branch_resp = client.post('/workflows/' + wf['id'] + '/runs', headers=m, json={'input': {'intent': 'price'}})
    assert branch_resp.status_code == 200, branch_resp.text
    branch = branch_resp.json()
    assert [x['nodeId'] for x in branch['steps']] == ['t1', 'c1', 'r1']
    assert branch['pendingActions'] == [] and branch['steps'][1]['outcome'] == 'failed'
    assert branch['outputs'] == [{'nodeId': 'r1', 'text': '已记录您的预约意向，稍后由门店同事为您确认。'}]
    assert business_counts() == before
    listing = client.get('/workflows/' + wf['id'] + '/runs', headers=m)
    assert listing.status_code == 200 and {x['id'] for x in listing.json()} >= {out['id'], branch['id']}
    detail = client.get('/workflow-runs/' + out['id'], headers=m)
    assert detail.status_code == 200 and detail.json()['steps'] == out['steps']
    dis = client.post('/agents/' + agent['id'] + '/update', headers=m, json={'active': False})
    assert dis.status_code == 200 and dis.json()['status'] == 'disabled'
    blocked = client.post('/workflows/' + wf['id'] + '/runs', headers=m, json={'input': {'intent': 'book'}})
    assert blocked.status_code == 409 and blocked.json()['detail']['code'] == 'AGENT_DISABLED'
    shrink = client.post('/agents/' + agent['id'] + '/update', headers=m,
                         json={'active': True, 'actions': ['reply_customer']})
    assert shrink.status_code == 200 and shrink.json()['status'] == 'active'
    denied = client.post('/workflows/' + wf['id'] + '/runs', headers=m, json={'input': {'intent': 'book'}})
    assert denied.status_code == 409 and denied.json()['detail']['code'] == 'ACTION_NOT_ALLOWED'
    fd = front_desk(client)
    assert client.get('/workflows/' + wf['id'] + '/runs', headers=fd).status_code == 200
    assert client.post('/workflows/' + wf['id'] + '/runs', headers=fd, json={'input': {}}).status_code == 403
    c = auth(client, 'C1')
    e = auth(client, 'E1')
    assert client.get('/workflows/' + wf['id'] + '/runs', headers=c).status_code == 403
    assert client.post('/workflows/' + wf['id'] + '/runs', headers=e, json={'input': {}}).status_code == 403
    assert client.get('/workflow-runs/' + out['id'], headers=c).status_code == 403
    other = auth(client, 'MH2')
    assert client.get('/workflow-runs/' + out['id'], headers=other).status_code == 404
    assert client.get('/workflows/' + wf['id'] + '/runs', headers=other).status_code == 404
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(WorkflowRun)) == 3
        assert s.scalar(select(Event).where(Event.kind == 'workflow.run.completed')) is not None
        assert s.scalar(select(func.count()).select_from(AgentProfile)) == 1


def test_workflow_edge_errors_and_warnings(client):
    m = auth(client, 'M1')
    agent = make_agent(client, m)
    wf = make_workflow(client, m, agent['id'])
    bad_edges = [{'from': 't1', 'to': 'ghost'}, {'from': 't1', 'to': 't1'},
                 {'from': 't1', 'to': 'c1', 'label': 'maybe'},
                 {'from': 't1', 'to': 'c1'}, {'from': 't1', 'to': 'c1'}]
    upd = client.post('/workflows/' + wf['id'] + '/update', headers=m, json={'edges': bad_edges})
    assert upd.status_code == 200, upd.text
    val = client.post('/workflows/' + wf['id'] + '/validate', headers=m).json()
    assert val['valid'] is False
    codes = [e['code'] for e in val['errors']]
    for expected in ('EDGE_NODE_MISSING', 'SELF_LOOP', 'EDGE_LABEL', 'DUPLICATE_EDGE', 'UNREACHABLE'):
        assert expected in codes, (expected, codes)
    minimal = {'name': '仅动作流程', 'nodes': [
        {'id': 't1', 'type': 'trigger', 'label': '触发'},
        {'id': 'a1', 'type': 'action', 'label': '动作', 'agentId': agent['id'], 'action': 'reply_customer'},
    ], 'edges': [{'from': 't1', 'to': 'a1'}], 'requestKey': 'p5-wf-min'}
    w2 = client.post('/workflows', headers=m, json=minimal)
    assert w2.status_code == 200, w2.text
    v2 = client.post('/workflows/' + w2.json()['id'] + '/validate', headers=m).json()
    assert v2['valid'] is True and any('回复' in w['message'] for w in v2['warnings'])
    dis = client.post('/agents/' + agent['id'] + '/update', headers=m, json={'active': False})
    assert dis.status_code == 200
    v3 = client.post('/workflows/' + w2.json()['id'] + '/validate', headers=m).json()
    assert v3['valid'] is False and any(e['code'] == 'AGENT_DISABLED' for e in v3['errors'])
    pub = client.post('/workflows/' + w2.json()['id'] + '/publish', headers=m, json={})
    assert pub.status_code == 422 and pub.json()['detail']['code'] == 'WORKFLOW_INVALID'
