"""Deterministic workflow runs: steps and pending actions only, no side effects (P5)."""
from hashlib import sha256
from sqlalchemy import select
from app.db.models import AgentProfile, Event, Workflow, WorkflowRun
from app.services import booking, role_mapping


def _key(value):
    text = (value or '').strip()
    return text or None


def _derived_id(prefix, store, key):
    if key:
        digest = sha256(f'{store}|{key}'.encode('utf-8')).hexdigest()[:24]
        return f'{prefix}-{digest}'
    return f'{prefix}-{booking.uid()[:24]}'


def run_view(row):
    data = row.data or {}
    return {'id': row.id, 'store': row.store, 'workflowId': row.workflow_id,
            'workflowVersion': row.workflow_version, 'status': row.status,
            'input': data.get('input') or {}, 'steps': list(data.get('steps') or []),
            'pendingActions': list(data.get('pendingActions') or []),
            'outputs': list(data.get('outputs') or []),
            'createdAt': row.created_at.isoformat() if row.created_at else None}


def _lookup(value, path):
    current = value
    for part in str(path or '').split('.'):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _match(actual, op, expected):
    if op == 'eq':
        if actual == expected:
            return True
        return actual is not None and str(actual) == str(expected)
    if op == 'contains':
        if isinstance(actual, (list, tuple, set)):
            return expected in actual
        return expected is not None and str(expected) in ('' if actual is None else str(actual))
    return False


def run(s, actor, wid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'workflow.manage')
    row = s.get(Workflow, wid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '工作流不存在', 404)
    if row.status == 'archived':
        booking.fail('WORKFLOW_ARCHIVED', '工作流已归档，不能运行', 409)
    snapshot = (row.data or {}).get('published')
    if not snapshot:
        booking.fail('WORKFLOW_NOT_PUBLISHED', '工作流尚未发布，不能运行', 409)
    key = _key(body.get('requestKey'))
    rid = _derived_id('RUN', actor.store, key) if key else None
    if rid:
        existing = s.get(WorkflowRun, rid)
        if existing:
            return run_view(existing)
    nodes = list(snapshot.get('nodes') or [])
    edges = list(snapshot.get('edges') or [])
    by_id = {node['id']: node for node in nodes}
    outgoing = {}
    for edge in edges:
        outgoing.setdefault(edge.get('from'), []).append(edge)
    for source in outgoing:
        outgoing[source].sort(key=lambda e: (e.get('to') or '', e.get('label') or ''))
    triggers = sorted((node for node in nodes if node.get('type') == 'trigger'), key=lambda n: n['id'])
    if not triggers:
        booking.fail('WORKFLOW_INVALID', '工作流缺少触发器节点', 422)
    run_input = dict(body.get('input') or {})
    steps = []
    pending = []
    outputs = []
    visited = set()
    queue = [triggers[0]]
    while queue:
        node = queue.pop(0)
        nid = node.get('id')
        if nid in visited:
            continue
        visited.add(nid)
        ntype = node.get('type')
        config = node.get('config') or {}
        next_edges = []
        if ntype == 'trigger':
            steps.append({'nodeId': nid, 'type': 'trigger', 'label': node.get('label'), 'outcome': 'started'})
            next_edges = outgoing.get(nid, [])
        elif ntype == 'condition':
            actual = _lookup(run_input, config.get('field'))
            passed = _match(actual, config.get('op'), config.get('value'))
            steps.append({'nodeId': nid, 'type': 'condition', 'label': node.get('label'),
                          'field': config.get('field'), 'op': config.get('op'),
                          'expected': config.get('value'), 'actual': actual,
                          'outcome': 'passed' if passed else 'failed'})
            candidates = outgoing.get(nid, [])
            labelled = [edge for edge in candidates if edge.get('label') in ('true', 'false')]
            if labelled:
                next_edges = [edge for edge in labelled if edge.get('label') == ('true' if passed else 'false')]
            else:
                next_edges = candidates if passed else []
        elif ntype == 'action':
            agent = s.get(AgentProfile, node.get('agentId') or '')
            if not agent or agent.store != actor.store:
                booking.fail('AGENT_UNAVAILABLE', f"智能体不可用：{node.get('agentId')}", 409)
            if agent.status != 'active':
                booking.fail('AGENT_DISABLED', f'智能体未启用：{agent.id}', 409)
            action = node.get('action')
            if action not in list((agent.data or {}).get('actions') or []):
                booking.fail('ACTION_NOT_ALLOWED', f'动作不在智能体白名单内：{action}', 409)
            pending.append({'nodeId': nid, 'agentId': agent.id, 'agentName': agent.name,
                            'action': action, 'params': dict(config), 'status': 'pending_confirmation'})
            steps.append({'nodeId': nid, 'type': 'action', 'label': node.get('label'),
                          'action': action, 'agentId': agent.id, 'outcome': 'pending_confirmation'})
            next_edges = outgoing.get(nid, [])
        elif ntype == 'reply':
            text = node.get('text') or config.get('text') or ''
            outputs.append({'nodeId': nid, 'text': text})
            steps.append({'nodeId': nid, 'type': 'reply', 'label': node.get('label'), 'outcome': 'replied'})
            next_edges = outgoing.get(nid, [])
        for edge in next_edges:
            target = by_id.get(edge.get('to'))
            if target and target.get('id') not in visited:
                queue.append(target)
    record = WorkflowRun(id=rid or _derived_id('RUN', actor.store, None), store=actor.store,
                         workflow_id=row.id, workflow_version=int(snapshot.get('version') or row.version),
                         status='completed', created_at=booking.now(),
                         data={'input': run_input, 'steps': steps, 'pendingActions': pending,
                               'outputs': outputs, 'requestKey': key, 'operator': actor.id})
    s.add(record)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='workflow.run.completed', store=actor.store,
                data={'run': record.id, 'workflow': row.id, 'version': record.workflow_version,
                      'steps': len(steps), 'pendingActions': len(pending)}))
    return run_view(record)


def list_runs(s, actor, wid):
    role_mapping.require_permission(s, actor, 'workflow.view')
    row = s.get(Workflow, wid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '工作流不存在', 404)
    rows = s.scalars(select(WorkflowRun).where(WorkflowRun.store == actor.store,
                                               WorkflowRun.workflow_id == wid)
                     .order_by(WorkflowRun.created_at.desc(), WorkflowRun.id.desc()).limit(200))
    return [run_view(r) for r in rows]


def get_run(s, actor, rid):
    role_mapping.require_permission(s, actor, 'workflow.view')
    row = s.get(WorkflowRun, rid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '运行记录不存在', 404)
    return run_view(row)
