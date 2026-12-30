"""Marketing asset library metadata: register, filter, update and archive (P4)."""
from hashlib import sha256
from sqlalchemy import select
from app.db.models import Event, MarketingAsset, Service
from app.services import booking, role_mapping

KINDS = ('image', 'copy', 'script', 'template')
STATUSES = ('active', 'archived')


def _key(value):
    text = (value or '').strip()
    return text or None


def _bad(message):
    booking.fail('INVALID_ASSET', message, 422)


def _derived_id(prefix, store, key):
    if key:
        digest = sha256(f'{store}|{key}'.encode('utf-8')).hexdigest()[:24]
        return f'{prefix}-{digest}'
    return f'{prefix}-{booking.uid()[:24]}'


def valid_relative_path(value):
    text = value.strip()
    if not text or len(text) > 200:
        return False
    if '\x00' in text:
        return False
    if text.startswith('/') or text.startswith(chr(92)):
        return False
    if ':' in text:
        return False
    if any(part == '..' for part in text.replace(chr(92), '/').split('/')):
        return False
    return True


def _normalize_tags(tags):
    out = []
    for item in tags or []:
        tag = (item or '').strip()
        if not tag:
            continue
        if len(tag) > 20:
            _bad('标签长度不能超过 20 字')
        if tag not in out:
            out.append(tag)
    if len(out) > 20:
        _bad('标签数量不能超过 20 个')
    return out


def _check_service(s, store_id, service_id):
    if not service_id:
        return None
    service = s.get(Service, service_id)
    if not service or service.store != store_id:
        _bad('服务项目不存在或不属于本店')
    return service_id


def asset_view(row):
    data = row.data or {}
    return {'id': row.id, 'store': row.store, 'kind': row.kind, 'title': row.title,
            'path': row.path, 'status': row.status, 'tags': list(data.get('tags') or []),
            'serviceId': data.get('serviceId'), 'text': data.get('text'), 'note': data.get('note'),
            'revision': row.revision,
            'createdAt': row.created_at.isoformat() if row.created_at else None,
            'updatedAt': data.get('updatedAt'), 'archivedAt': data.get('archivedAt')}


def create_asset(s, actor, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'content.manage')
    kind = body.get('kind') or 'image'
    if kind not in KINDS:
        _bad('素材类型无效')
    title = (body.get('title') or '').strip()
    if not title:
        _bad('素材标题不能为空')
    path = _key(body.get('path'))
    if path and not valid_relative_path(path):
        _bad('素材路径必须是本地相对路径，不能为绝对路径或包含 .. 段')
    service_id = _check_service(s, actor.store, _key(body.get('serviceId')))
    tags = _normalize_tags(body.get('tags'))
    text = body.get('text')
    key = _key(body.get('requestKey'))
    aid = _derived_id('MA', actor.store, key) if key else None
    if aid:
        existing = s.get(MarketingAsset, aid)
        if existing:
            return asset_view(existing)
    candidates = list(s.scalars(select(MarketingAsset).where(
        MarketingAsset.store == actor.store, MarketingAsset.kind == kind,
        MarketingAsset.title == title, MarketingAsset.status == 'active',
        MarketingAsset.path == path).limit(20)))
    for row in candidates:
        data = row.data or {}
        if (list(data.get('tags') or []) == tags and data.get('serviceId') == service_id
                and data.get('text') == text and data.get('note') == body.get('note')):
            return asset_view(row)
    row = MarketingAsset(id=aid or _derived_id('MA', actor.store, None), store=actor.store,
                         kind=kind, title=title, path=path, status='active',
                         data={'tags': tags, 'serviceId': service_id, 'text': text,
                               'note': body.get('note'), 'requestKey': key, 'operator': actor.id},
                         revision=1, created_at=booking.now())
    s.add(row)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='marketing.asset.created', store=actor.store,
                data={'asset': row.id, 'kind': kind}))
    return asset_view(row)


def list_assets(s, actor, kind=None, tag=None, service_id=None, include_archived=False):
    role_mapping.require_permission(s, actor, 'content.view')
    if kind is not None and kind not in KINDS:
        _bad('素材类型无效')
    query = select(MarketingAsset).where(MarketingAsset.store == actor.store)
    if kind:
        query = query.where(MarketingAsset.kind == kind)
    if not include_archived:
        query = query.where(MarketingAsset.status == 'active')
    rows = list(s.scalars(query.order_by(MarketingAsset.created_at.desc(), MarketingAsset.id.desc()).limit(200)))
    out = [asset_view(r) for r in rows]
    if service_id:
        out = [v for v in out if v['serviceId'] == service_id]
    if tag:
        out = [v for v in out if tag in (v.get('tags') or [])]
    return out


def update_asset(s, actor, aid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'content.manage')
    row = s.get(MarketingAsset, aid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '素材不存在', 404)
    if row.status == 'archived':
        booking.fail('INVALID_STATE', '已归档素材不能更新', 409)
    if body.get('title') is not None:
        title = body['title'].strip()
        if not title:
            _bad('素材标题不能为空')
        row.title = title
    if body.get('path') is not None:
        path = body['path'].strip()
        if not valid_relative_path(path):
            _bad('素材路径必须是本地相对路径，不能为绝对路径或包含 .. 段')
        row.path = path
    data = dict(row.data or {})
    if body.get('tags') is not None:
        data['tags'] = _normalize_tags(body['tags'])
    if body.get('serviceId') is not None:
        data['serviceId'] = _check_service(s, actor.store, _key(body['serviceId']))
    if body.get('text') is not None:
        data['text'] = body['text']
    if body.get('note') is not None:
        data['note'] = body['note']
    data['updatedAt'] = booking.now().isoformat()
    data['updatedBy'] = actor.id
    row.data = data
    row.revision += 1
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='marketing.asset.updated', store=actor.store,
                data={'asset': row.id, 'revision': row.revision}))
    return asset_view(row)


def archive_asset(s, actor, aid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'content.manage')
    row = s.get(MarketingAsset, aid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '素材不存在', 404)
    if row.status == 'archived':
        return asset_view(row)
    row.status = 'archived'
    row.revision += 1
    data = dict(row.data or {})
    data.update({'archivedAt': booking.now().isoformat(), 'archivedBy': actor.id, 'archiveNote': body.get('note')})
    row.data = data
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='marketing.asset.archived', store=actor.store,
                data={'asset': row.id, 'revision': row.revision}))
    return asset_view(row)
