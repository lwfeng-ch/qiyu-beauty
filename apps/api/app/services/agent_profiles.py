"""Rule/template agent profiles: create, list, update, archive (P5; no real model calls)."""
from hashlib import sha256
from sqlalchemy import select
from app.db.models import AgentProfile, Event
from app.services import booking, role_mapping

KINDS = ('reception', 'followup', 'reminder', 'custom')
STATUSES = ('active', 'disabled', 'archived')
MAX_ACTIONS = 10
ALLOWED_ACTIONS = ('create_appointment_draft', 'send_followup_draft', 'record_publish',
                   'reply_customer', 'escalate_human')


def _key(value):
    text = (value or '').strip()
    return text or None


def _derived_id(prefix, store, key):
    if key:
        digest = sha256(f'{store}|{key}'.encode('utf-8')).hexdigest()[:24]
        return f'{prefix}-{digest}'
    return f'{prefix}-{booking.uid()[:24]}'


def _bad(message):
    booking.fail('INVALID_AGENT', message, 422)


def _normalize_actions(actions):
    out = []
    for item in actions or []:
        action = (item or '').strip()
        if not action:
            continue
        if action not in ALLOWED_ACTIONS:
            _bad(f'不支持的动作名：{action}')
        if action not in out:
            out.append(action)
    if len(out) > MAX_ACTIONS:
        _bad(f'动作白名单不能超过 {MAX_ACTIONS} 项')
    return out


def view(row):
    data = row.data or {}
    return {'id': row.id, 'store': row.store, 'name': row.name, 'kind': row.kind, 'status': row.status,
            'systemPrompt': data.get('systemPrompt'), 'actions': list(data.get('actions') or []),
            'revision': row.revision,
            'createdAt': row.created_at.isoformat() if row.created_at else None,
            'updatedAt': data.get('updatedAt'), 'archivedAt': data.get('archivedAt')}


def create(s, actor, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'agent.manage')
    name = (body.get('name') or '').strip()
    if not name or len(name) > 80:
        _bad('智能体名称需为 1-80 字符')
    kind = body.get('kind') or 'reception'
    if kind not in KINDS:
        _bad('智能体类型无效')
    prompt = (body.get('systemPrompt') or '').strip()
    if len(prompt) > 500:
        _bad('角色设定不能超过 500 字')
    actions = _normalize_actions(body.get('actions'))
    key = _key(body.get('requestKey'))
    aid = _derived_id('AG', actor.store, key) if key else None
    if aid:
        existing = s.get(AgentProfile, aid)
        if existing:
            return view(existing)
    candidates = list(s.scalars(select(AgentProfile).where(
        AgentProfile.store == actor.store, AgentProfile.name == name, AgentProfile.kind == kind,
        AgentProfile.status != 'archived').limit(20)))
    for row in candidates:
        data = row.data or {}
        if data.get('systemPrompt') == prompt and list(data.get('actions') or []) == actions:
            return view(row)
    row = AgentProfile(id=aid or _derived_id('AG', actor.store, None), store=actor.store, name=name, kind=kind,
                       status='active', revision=1, created_at=booking.now(),
                       data={'systemPrompt': prompt, 'actions': actions, 'requestKey': key,
                             'operator': actor.id, 'note': body.get('note')})
    s.add(row)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='agent.created', store=actor.store,
                data={'agent': row.id, 'kind': kind, 'actions': actions}))
    return view(row)


def list_agents(s, actor, status=None, kind=None):
    role_mapping.require_permission(s, actor, 'agent.view')
    if status is not None and status not in STATUSES:
        _bad('状态只能是 active / disabled / archived')
    if kind is not None and kind not in KINDS:
        _bad('智能体类型无效')
    query = select(AgentProfile).where(AgentProfile.store == actor.store)
    if status:
        query = query.where(AgentProfile.status == status)
    if kind:
        query = query.where(AgentProfile.kind == kind)
    rows = s.scalars(query.order_by(AgentProfile.created_at.desc(), AgentProfile.id.desc()).limit(200))
    return [view(r) for r in rows]


def get_agent(s, actor, aid):
    role_mapping.require_permission(s, actor, 'agent.view')
    row = s.get(AgentProfile, aid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '智能体不存在', 404)
    return row


def update(s, actor, aid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'agent.manage')
    row = s.get(AgentProfile, aid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '智能体不存在', 404)
    if row.status == 'archived':
        booking.fail('INVALID_STATE', '已归档智能体不能更新', 409)
    if body.get('name') is not None:
        name = (body.get('name') or '').strip()
        if not name or len(name) > 80:
            _bad('智能体名称需为 1-80 字符')
        row.name = name
    if body.get('kind') is not None:
        if body['kind'] not in KINDS:
            _bad('智能体类型无效')
        row.kind = body['kind']
    data = dict(row.data or {})
    if body.get('systemPrompt') is not None:
        prompt = (body.get('systemPrompt') or '').strip()
        if len(prompt) > 500:
            _bad('角色设定不能超过 500 字')
        data['systemPrompt'] = prompt
    if body.get('actions') is not None:
        data['actions'] = _normalize_actions(body.get('actions'))
    if body.get('active') is not None:
        row.status = 'active' if body['active'] else 'disabled'
    if body.get('note') is not None:
        data['updateNote'] = body['note']
    data['updatedAt'] = booking.now().isoformat()
    data['updatedBy'] = actor.id
    row.data = data
    row.revision += 1
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='agent.updated', store=actor.store,
                data={'agent': row.id, 'revision': row.revision, 'status': row.status}))
    return view(row)


def archive(s, actor, aid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'agent.manage')
    row = s.get(AgentProfile, aid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '智能体不存在', 404)
    if row.status == 'archived':
        return view(row)
    row.status = 'archived'
    row.revision += 1
    data = dict(row.data or {})
    data.update({'archivedAt': booking.now().isoformat(), 'archivedBy': actor.id, 'archiveNote': body.get('note')})
    row.data = data
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='agent.archived', store=actor.store,
                data={'agent': row.id, 'revision': row.revision}))
    return view(row)
