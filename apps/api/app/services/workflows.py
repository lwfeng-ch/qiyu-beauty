"""Workflow canvas definitions: draft, validation, publish snapshots (P5)."""
from hashlib import sha256
from sqlalchemy import select
from app.db.models import AgentProfile, Event, Workflow
from app.services import booking, role_mapping

NODE_TYPES = ('trigger', 'condition', 'action', 'reply')
STATUSES = ('draft', 'published', 'archived')
MAX_NODES = 50
MAX_EDGES = 100
CONDITION_OPS = ('eq', 'contains')
EDGE_LABELS = (None, '', 'true', 'false')


def _key(value):
    text = (value or '').strip()
    return text or None


def _derived_id(prefix, store, key):
    if key:
        digest = sha256(f'{store}|{key}'.encode('utf-8')).hexdigest()[:24]
        return f'{prefix}-{digest}'
    return f'{prefix}-{booking.uid()[:24]}'


def _bad(message):
    booking.fail('INVALID_WORKFLOW', message, 422)


def validate_canvas(s, store_id, nodes, edges):
    errors = []
    warnings = []

    def err(field, code, message):
        errors.append({'field': field, 'code': code, 'message': message})

    nodes = list(nodes or [])
    edges = list(edges or [])
    if not nodes:
        err('nodes', 'EMPTY', '画布至少需要一个节点')
    if len(nodes) > MAX_NODES:
        err('nodes', 'TOO_MANY', f'节点数量超过上限 {MAX_NODES}')
    if len(edges) > MAX_EDGES:
        err('edges', 'TOO_MANY', f'连线数量超过上限 {MAX_EDGES}')
    by_id = {}
    order = []
    triggers = 0
    for index, node in enumerate(nodes):
        nid = (node.get('id') or '').strip()
        label = f'nodes[{index}]'
        if not nid:
            err(label + '.id', 'EMPTY_ID', '节点 ID 不能为空')
            continue
        if len(nid) > 32:
            err(label + '.id', 'TOO_LONG', f'节点 ID 过长：{nid}')
        if nid in by_id:
            err(label + '.id', 'DUPLICATE_ID', f'节点 ID 重复：{nid}')
            continue
        ntype = node.get('type')
        if ntype not in NODE_TYPES:
            err(label + '.type', 'NODE_TYPE', f'不支持的节点类型：{ntype}')
        if node.get('label') and len(node['label']) > 80:
            err(label + '.label', 'TOO_LONG', '节点标签超过 80 字')
        cfg = node.get('config') or {}
        if ntype == 'trigger':
            triggers += 1
        elif ntype == 'condition':
            field = cfg.get('field')
            op = cfg.get('op')
            if not isinstance(field, str) or not field.strip() or len(field) > 32:
                err(label + '.config.field', 'CONDITION_FIELD', '条件节点缺少字段（1-32 字符）')
            if op not in CONDITION_OPS:
                err(label + '.config.op', 'CONDITION_OP', '条件运算符只能是 eq 或 contains')
            if 'value' not in cfg:
                err(label + '.config.value', 'CONDITION_VALUE', '条件节点缺少比较值')
        elif ntype == 'action':
            action = (node.get('action') or '').strip()
            agent_id = (node.get('agentId') or '').strip()
            if not action:
                err(label + '.action', 'ACTION_MISSING', '动作节点缺少动作名')
            if not agent_id:
                err(label + '.agentId', 'AGENT_MISSING', '动作节点缺少智能体引用')
            elif action:
                agent = s.get(AgentProfile, agent_id)
                if not agent or agent.store != store_id:
                    err(label + '.agentId', 'AGENT_UNAVAILABLE', f'智能体不存在或不属于本店：{agent_id}')
                elif agent.status != 'active':
                    err(label + '.agentId', 'AGENT_DISABLED', f'智能体未启用：{agent_id}')
                elif action not in list((agent.data or {}).get('actions') or []):
                    err(label + '.action', 'ACTION_NOT_ALLOWED',
                        f'动作不在智能体 {agent_id} 的白名单内：{action}')
        elif ntype == 'reply':
            text = node.get('text') or cfg.get('text') or ''
            if not str(text).strip():
                err(label + '.text', 'REPLY_TEXT', '回复节点缺少文本')
        by_id[nid] = node
        order.append(nid)

    if triggers == 0 and nodes:
        err('nodes', 'NO_TRIGGER', '画布至少需要一个触发器节点（trigger）')

    valid_edges = []
    seen_edges = set()
    adjacency = {}
    for index, edge in enumerate(edges):
        label = f'edges[{index}]'
        source = (edge.get('from') or '').strip()
        target = (edge.get('to') or '').strip()
        edge_label = edge.get('label')
        if edge_label not in EDGE_LABELS:
            err(label + '.label', 'EDGE_LABEL', '连线标签只能是 true 或 false')
        if source not in by_id or target not in by_id:
            err(label, 'EDGE_NODE_MISSING', f'连线引用了不存在的节点：{source} → {target}')
            continue
        if source == target:
            err(label, 'SELF_LOOP', f'连线不能指向自身：{source}')
            continue
        signed = (source, target, edge_label or '')
        if signed in seen_edges:
            err(label, 'DUPLICATE_EDGE', f'连线重复：{source} → {target}')
            continue
        seen_edges.add(signed)
        valid_edges.append((source, target))
        adjacency.setdefault(source, []).append(target)

    if order:
        reachable = set()
        starts = [nid for nid in order if by_id[nid].get('type') == 'trigger']
        queue = list(starts)
        while queue:
            current = queue.pop(0)
            if current in reachable:
                continue
            reachable.add(current)
            for target in adjacency.get(current, []):
                if target not in reachable:
                    queue.append(target)
        for nid in order:
            if nid not in reachable:
                err('nodes', 'UNREACHABLE', f'节点 {nid} 未从触发器可达')
        indegree = {nid: 0 for nid in order}
        for source, target in valid_edges:
            indegree[target] += 1
        queue = [nid for nid in order if indegree[nid] == 0]
        visited_count = 0
        while queue:
            current = queue.pop(0)
            visited_count += 1
            for target in adjacency.get(current, []):
                indegree[target] -= 1
                if indegree[target] == 0:
                    queue.append(target)
        if visited_count < len(order):
            err('edges', 'CYCLE', '画布存在环路，工作流不能成环')

    kinds = {by_id[nid].get('type') for nid in order}
    if nodes and 'reply' not in kinds:
        warnings.append({'code': 'NO_REPLY', 'message': '画布没有回复节点，运行时不会产出回复文本'})
    if nodes and 'action' not in kinds:
        warnings.append({'code': 'NO_ACTION', 'message': '画布没有动作节点，运行时不会产出待确认动作'})
    return errors, warnings


def error_text(errors):
    return '；'.join(f"{e['message']}（{e['field']}）" for e in errors[:5])


def view(row):
    data = row.data or {}
    published = data.get('published') or None
    return {'id': row.id, 'store': row.store, 'name': row.name, 'status': row.status,
            'version': row.version, 'nodes': list(row.nodes or []), 'edges': list(row.edges or []),
            'published': bool(published),
            'publishedVersion': published.get('version') if published else None,
            'publishedAt': published.get('publishedAt') if published else None,
            'createdAt': row.created_at.isoformat() if row.created_at else None,
            'updatedAt': data.get('updatedAt'), 'archivedAt': data.get('archivedAt')}


def list_workflows(s, actor, status=None):
    role_mapping.require_permission(s, actor, 'workflow.view')
    if status is not None and status not in STATUSES:
        _bad('状态只能是 draft / published / archived')
    query = select(Workflow).where(Workflow.store == actor.store)
    if status:
        query = query.where(Workflow.status == status)
    rows = s.scalars(query.order_by(Workflow.created_at.desc(), Workflow.id.desc()).limit(200))
    return [view(r) for r in rows]


def get_workflow(s, actor, wid):
    role_mapping.require_permission(s, actor, 'workflow.view')
    row = s.get(Workflow, wid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '工作流不存在', 404)
    return row


def create(s, actor, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'workflow.manage')
    name = (body.get('name') or '').strip()
    if not name or len(name) > 80:
        _bad('工作流名称需为 1-80 字符')
    nodes = list(body.get('nodes') or [])
    edges = list(body.get('edges') or [])
    key = _key(body.get('requestKey'))
    wid = _derived_id('WF', actor.store, key) if key else None
    if wid:
        existing = s.get(Workflow, wid)
        if existing:
            return view(existing)
    candidates = list(s.scalars(select(Workflow).where(
        Workflow.store == actor.store, Workflow.name == name, Workflow.status != 'archived').limit(20)))
    for row in candidates:
        if list(row.nodes or []) == nodes and list(row.edges or []) == edges:
            return view(row)
    row = Workflow(id=wid or _derived_id('WF', actor.store, None), store=actor.store, name=name,
                   status='draft', version=1, nodes=nodes, edges=edges, created_at=booking.now(),
                   data={'requestKey': key, 'operator': actor.id, 'note': body.get('note')})
    s.add(row)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='workflow.created', store=actor.store,
                data={'workflow': row.id, 'nodes': len(nodes), 'edges': len(edges)}))
    return view(row)


def update(s, actor, wid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'workflow.manage')
    row = s.get(Workflow, wid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '工作流不存在', 404)
    if row.status == 'archived':
        booking.fail('INVALID_STATE', '已归档工作流不能更新', 409)
    if body.get('name') is not None:
        name = (body.get('name') or '').strip()
        if not name or len(name) > 80:
            _bad('工作流名称需为 1-80 字符')
        row.name = name
    if body.get('nodes') is not None:
        row.nodes = list(body.get('nodes') or [])
    if body.get('edges') is not None:
        row.edges = list(body.get('edges') or [])
    if row.status == 'published':
        row.status = 'draft'
    data = dict(row.data or {})
    data['updatedAt'] = booking.now().isoformat()
    data['updatedBy'] = actor.id
    if body.get('note') is not None:
        data['updateNote'] = body['note']
    row.data = data
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='workflow.updated', store=actor.store,
                data={'workflow': row.id, 'status': row.status, 'version': row.version}))
    return view(row)


def validate(s, actor, wid):
    role_mapping.require_permission(s, actor, 'workflow.view')
    row = s.get(Workflow, wid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '工作流不存在', 404)
    errors, warnings = validate_canvas(s, actor.store, row.nodes, row.edges)
    return {'valid': not errors, 'errors': errors, 'warnings': warnings}


def publish(s, actor, wid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'workflow.manage')
    row = s.get(Workflow, wid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '工作流不存在', 404)
    if row.status == 'archived':
        booking.fail('INVALID_STATE', '已归档工作流不能发布', 409)
    errors, warnings = validate_canvas(s, actor.store, row.nodes, row.edges)
    if errors:
        booking.fail('WORKFLOW_INVALID', '画布校验未通过：' + error_text(errors), 422)
    data = dict(row.data or {})
    previous = data.get('published') or {}
    version = int(previous.get('version') or 0) + 1
    data['published'] = {'version': version, 'name': row.name,
                         'nodes': list(row.nodes or []), 'edges': list(row.edges or []),
                         'publishedAt': booking.now().isoformat(), 'publishedBy': actor.id,
                         'note': body.get('note')}
    row.data = data
    row.version = version
    row.status = 'published'
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='workflow.published', store=actor.store,
                data={'workflow': row.id, 'version': version}))
    return view(row)


def archive(s, actor, wid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'workflow.manage')
    row = s.get(Workflow, wid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '工作流不存在', 404)
    if row.status == 'archived':
        return view(row)
    row.status = 'archived'
    data = dict(row.data or {})
    data.update({'archivedAt': booking.now().isoformat(), 'archivedBy': actor.id, 'archiveNote': body.get('note')})
    row.data = data
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='workflow.archived', store=actor.store,
                data={'workflow': row.id}))
    return view(row)
