"""Dashboard configuration with published snapshots (P6)."""
from hashlib import sha256
from sqlalchemy import select
from app.db.models import Dashboard, Event
from app.services import analytics, booking, role_mapping

STATUSES = ('draft', 'published')
MAX_CARDS = 12


def _key(value):
    text = (value or '').strip()
    return text or None


def _derived_id(prefix, store, key):
    if key:
        return f'{prefix}-{sha256(f"{store}|{key}".encode("utf-8")).hexdigest()[:24]}'
    return f'{prefix}-{booking.uid()[:24]}'


def _bad(message):
    booking.fail('INVALID_DASHBOARD', message, 422)


def _name(value):
    name = (value or '').strip()
    if not name or len(name) > 80:
        _bad('看板名称需为 1-80 字符')
    return name


def normalize_cards(cards):
    cards = list(cards or [])
    if not cards:
        _bad('看板至少需要一张卡片')
    if len(cards) > MAX_CARDS:
        _bad(f'看板卡片不能超过 {MAX_CARDS} 张')
    out = []
    seen = set()
    for index, card in enumerate(cards):
        metric = (card.get('metric') or '').strip()
        if metric not in analytics.METRIC_KEYS:
            _bad(f'不支持的指标：{metric}')
        if metric in seen:
            _bad(f'指标重复：{metric}')
        seen.add(metric)
        title = (card.get('title') or '').strip() or analytics.METRIC_LABELS[metric]
        if len(title) > 80:
            _bad('卡片标题不能超过 80 字')
        order = card.get('order')
        out.append({'metric': metric, 'title': title, 'order': index if order is None else int(order)})
    return out


def view(row):
    data = row.data or {}
    published = data.get('published') or None
    return {'id': row.id, 'store': row.store, 'name': row.name, 'status': row.status,
            'version': row.version, 'cards': [dict(c) for c in (data.get('cards') or [])],
            'published': bool(published),
            'publishedVersion': published.get('version') if published else None,
            'publishedAt': published.get('publishedAt') if published else None,
            'createdAt': row.created_at.isoformat() if row.created_at else None,
            'updatedAt': data.get('updatedAt')}


def list_dashboards(s, actor, status=None):
    role_mapping.require_permission(s, actor, 'analytics.view')
    if status is not None and status not in STATUSES:
        _bad('状态只能是 draft 或 published')
    query = select(Dashboard).where(Dashboard.store == actor.store)
    if status:
        query = query.where(Dashboard.status == status)
    rows = s.scalars(query.order_by(Dashboard.created_at.desc(), Dashboard.id.desc()).limit(200))
    return [view(r) for r in rows]


def get_dashboard(s, actor, did):
    role_mapping.require_permission(s, actor, 'analytics.view')
    row = s.get(Dashboard, did)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '看板不存在', 404)
    return row


def create(s, actor, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'analytics.manage')
    name = _name(body.get('name'))
    cards = normalize_cards(body.get('cards'))
    key = _key(body.get('requestKey'))
    did = _derived_id('DB', actor.store, key) if key else None
    if did:
        existing = s.get(Dashboard, did)
        if existing:
            return view(existing)
    candidates = list(s.scalars(select(Dashboard).where(
        Dashboard.store == actor.store, Dashboard.name == name).limit(20)))
    for row in candidates:
        if list((row.data or {}).get('cards') or []) == cards:
            return view(row)
    row = Dashboard(id=did or _derived_id('DB', actor.store, None), store=actor.store, name=name,
                    status='draft', version=1, created_at=booking.now(),
                    data={'cards': cards, 'requestKey': key, 'operator': actor.id, 'note': body.get('note')})
    s.add(row)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='dashboard.created', store=actor.store,
                data={'dashboard': row.id, 'cards': len(cards)}))
    return view(row)


def update(s, actor, did, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'analytics.manage')
    row = s.get(Dashboard, did)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '看板不存在', 404)
    name = _name(body.get('name')) if body.get('name') is not None else row.name
    data = dict(row.data or {})
    cards = normalize_cards(body.get('cards')) if body.get('cards') is not None else list(data.get('cards') or [])
    if not cards:
        _bad('看板至少需要一张卡片')
    row.name = name
    data['cards'] = cards
    data['updatedAt'] = booking.now().isoformat()
    data['updatedBy'] = actor.id
    if body.get('note') is not None:
        data['updateNote'] = body['note']
    row.data = data
    if row.status == 'published':
        row.status = 'draft'
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='dashboard.updated', store=actor.store,
                data={'dashboard': row.id, 'status': row.status, 'version': row.version}))
    return view(row)


def publish(s, actor, did, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'analytics.manage')
    row = s.get(Dashboard, did)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '看板不存在', 404)
    data = dict(row.data or {})
    cards = normalize_cards(data.get('cards'))
    previous = data.get('published') or {}
    version = int(previous.get('version') or 0) + 1
    data['published'] = {'version': version, 'name': row.name, 'cards': cards,
                         'publishedAt': booking.now().isoformat(), 'publishedBy': actor.id,
                         'note': body.get('note')}
    row.data = data
    row.version = version
    row.status = 'published'
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='dashboard.published', store=actor.store,
                data={'dashboard': row.id, 'version': version}))
    return view(row)
