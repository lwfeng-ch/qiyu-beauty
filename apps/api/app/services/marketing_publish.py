"""Manual publish records and pre-publish checks; no outbound publishing (P4)."""
from hashlib import sha256
from sqlalchemy import select
from app.db.models import Event, MarketingContent, PublishRecord
from app.services import booking, marketing_assets, marketing_content, role_mapping

STATUSES = ('recorded', 'voided')


def _key(value):
    text = (value or '').strip()
    return text or None


def _bad(message):
    booking.fail('INVALID_PUBLISH', message, 422)


def _derived_id(prefix, store, key):
    if key:
        digest = sha256(f'{store}|{key}'.encode('utf-8')).hexdigest()[:24]
        return f'{prefix}-{digest}'
    return f'{prefix}-{booking.uid()[:24]}'


def record_view(row):
    data = row.data or {}
    return {'id': row.id, 'store': row.store, 'contentId': row.content_id,
            'platform': row.platform, 'status': row.status, 'publishedAt': row.published_at,
            'link': data.get('link'), 'screenshot': data.get('screenshot'),
            'note': data.get('note'), 'correction': data.get('correction'),
            'voidedAt': data.get('voidedAt'), 'voidNote': data.get('voidNote'),
            'revision': row.revision,
            'createdAt': row.created_at.isoformat() if row.created_at else None}


def create_record(s, actor, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'content.manage')
    platform = (body.get('platform') or '').strip()
    if not platform:
        _bad('发布平台不能为空')
    content_id = _key(body.get('contentId'))
    if content_id:
        content = s.get(MarketingContent, content_id)
        if not content or content.store != actor.store:
            _bad('关联内容不存在或不属于本店')
        if content.status != 'approved':
            booking.fail('CONTENT_NOT_APPROVED', '内容未审批通过，不能登记发布记录', 409)
        checked = marketing_content.precheck(content.title, content.body, content.channel)
        if not checked['ok']:
            booking.fail('PRECHECK_FAILED', '发布前核对未通过：' + marketing_content.error_text(checked['errors']), 422)
    screenshot = _key(body.get('screenshot'))
    if screenshot and not marketing_assets.valid_relative_path(screenshot):
        _bad('截图路径必须是本地相对路径')
    key = _key(body.get('requestKey'))
    rid = _derived_id('PR', actor.store, key) if key else None
    if rid:
        existing = s.get(PublishRecord, rid)
        if existing:
            return record_view(existing)
    if content_id:
        existing = s.scalar(select(PublishRecord).where(
            PublishRecord.store == actor.store, PublishRecord.content_id == content_id,
            PublishRecord.platform == platform, PublishRecord.status == 'recorded').limit(1))
        if existing:
            return record_view(existing)
    row = PublishRecord(id=rid or _derived_id('PR', actor.store, None), store=actor.store,
                        content_id=content_id, platform=platform, status='recorded',
                        published_at=_key(body.get('publishedAt')),
                        data={'link': body.get('link'), 'screenshot': screenshot,
                              'note': body.get('note'), 'requestKey': key, 'operator': actor.id},
                        revision=1, created_at=booking.now())
    s.add(row)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='publish.record.created', store=actor.store,
                data={'record': row.id, 'content': content_id, 'platform': platform}))
    return record_view(row)


def list_records(s, actor, status=None, platform=None, content_id=None):
    role_mapping.require_permission(s, actor, 'content.view')
    if status is not None and status not in STATUSES:
        _bad('状态只能是 recorded 或 voided')
    query = select(PublishRecord).where(PublishRecord.store == actor.store)
    if status:
        query = query.where(PublishRecord.status == status)
    if platform:
        query = query.where(PublishRecord.platform == platform)
    if content_id:
        query = query.where(PublishRecord.content_id == content_id)
    rows = s.scalars(query.order_by(PublishRecord.created_at.desc(), PublishRecord.id.desc()).limit(200))
    return [record_view(r) for r in rows]


def void_record(s, actor, rid, body):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'content.manage')
    row = s.get(PublishRecord, rid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '发布记录不存在', 404)
    if row.status == 'voided':
        return record_view(row)
    row.status = 'voided'
    row.revision += 1
    data = dict(row.data or {})
    data.update({'voidedAt': booking.now().isoformat(), 'voidedBy': actor.id,
                 'voidNote': body.get('note'), 'correction': body.get('correction')})
    row.data = data
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='publish.record.voided', store=actor.store,
                data={'record': row.id, 'revision': row.revision, 'correction': body.get('correction')}))
    return record_view(row)
