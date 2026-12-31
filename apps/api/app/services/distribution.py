"""Single-work Douyin publishing. Only an explicit confirmation may call create_video.

The server supplies an approved OAuth grant per store. Never persist the token, raw
open_id, upload id, or unfiltered platform responses. A committed reservation also
survives a crash between the external call and the receipt transaction.
"""
import hashlib
import json
import os
import re

import httpx
from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select

from app.db import Session
from app.db.models import Event, Login
from app.db.operations import OperationRecord
from app.db.publishing import PublishJob, PublishReview, PublishWork
from app.services import marketing_content, publish_storage, publishing, role_mapping
from app.services.booking import fail, now, uid

KIND = 'dist.douyin'
BLOCKING = ('sending', 'unknown', 'accepted', 'matched')
MAX_VIDEO_BYTES = 50_000_000
API = 'https://open.douyin.com/api/douyin/v1/video/'


class Grant(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, hide_input_in_errors=True)
    openId: str = Field(min_length=8, max_length=128, pattern=r'^[a-zA-Z0-9_-]+$')
    account: str = Field(min_length=1, max_length=100)
    accessToken: SecretStr
    expiresAt: AwareDatetime
    agreementId: str = Field(min_length=1, max_length=128)
    scopes: list[str]

    @property
    def binding(self):
        return publishing.hashed([self.openId, self.account, self.agreementId])

    @property
    def label(self):
        return f'{self.account}（标识尾号 {self.openId[-4:]}）'


def _configuration(actor):
    if os.getenv('QIYU_DOUYIN_LIVE') != '1':
        return None, '本机未开启平台直发。'
    if os.getenv('DEV_LOGIN') == 'true' or getattr(actor, '_session_kind', None) != 'password':
        return None, '演示环境或开发登录不可直发，请使用正式环境的独立账号。'
    try:
        accounts = json.loads(os.getenv('QIYU_DOUYIN_ACCOUNTS', '{}'))
        grant = Grant.model_validate(accounts[actor.store])
        if not re.fullmatch(r'act\.[!-~]+', grant.accessToken.get_secret_value()):
            return None, '请更新本店平台授权凭据。'
    except (KeyError, TypeError, ValueError):
        return None, '本店尚未配置有效的企业内部或签约账号授权。'
    if grant.expiresAt <= now():
        return None, '授权已过期，请重新授权。'
    if 'video.create.bind' not in grant.scopes:
        return None, '本店未获得代发视频权限。'
    return grant, ''


def _access(session, actor, *, lock=False):
    if lock:
        publishing.lock_scope(session, actor)
    else:
        publishing.authorize(session, actor, write=True)
    role_mapping.require_permission(session, actor, 'publish.manage')


def _grant(session, actor, binding=None):
    grant, reason = _configuration(actor)
    if grant is None:
        fail('CHANNEL_UNAVAILABLE', reason, 403)
    if binding and grant.binding != binding:
        fail('CHANNEL_CHANGED', '签约信息或目标账号已变更，请重新核对。')
    login = session.get(Login, actor._session_digest)
    if not login or login.actor != actor.id or login.expires <= now() or login.kind != 'password':
        fail('UNAUTHORIZED', '身份已失效，请重新登录。', 401)
    return grant


def _record(session, actor, rid, *, lock=False):
    row = session.get(OperationRecord, rid, with_for_update=lock)
    if not row or row.kind != KIND or row.store != actor.store:
        fail('NOT_FOUND', '分发记录不存在。', 404)
    return row


def _view(row):
    data = row.data
    return {
        'id': row.id, 'actor': row.actor, 'account': data['account'], 'work': data['work'],
        'status': row.status, 'version': row.version, 'updatedAt': row.updated_at.isoformat(),
        'message': data.get('message'), 'videoId': data.get('videoId'),
        'acceptedAt': data.get('acceptedAt'), 'matchedAt': data.get('matchedAt'),
        'observations': data.get('observations', []),
    }


def dashboard(session, actor):
    _access(session, actor)
    grant, reason = _configuration(actor)
    works = session.scalars(select(PublishWork).where(
        PublishWork.store == actor.store, PublishWork.actor == actor.id
    ).order_by(PublishWork.id))
    manual = session.scalars(select(PublishJob).where(
        PublishJob.store == actor.store, PublishJob.mode == 'manual'
    ).order_by(PublishJob.created.desc()))
    rows = session.scalars(select(OperationRecord).where(
        OperationRecord.store == actor.store, OperationRecord.kind == KIND,
        OperationRecord.status != 'reviewed'
    ).order_by(OperationRecord.updated_at.desc()))
    can_query = bool(grant and 'posting.behavior' in grant.scopes)
    return {
        'ready': grant is not None, 'reason': reason, 'canQuery': can_query,
        'account': grant.label if grant else None,
        'expires': grant.expiresAt.isoformat() if grant else None,
        'works': [{'id': work.id, 'version': work.version, 'title': work.data['title'],
                   'channels': work.data['channels']} for work in works
                  if work.data['channels'] and set(work.data['channels']) <= {'dy', 'wx'}
                  and not work.data.get('destinations')],
        'manual': [{'id': job.id, 'channels': list(job.rows), 'title': job.snapshot['title'],
                    'createdAt': job.created.isoformat()} for job in manual],
        'records': [{**_view(row), 'canQuery': bool(can_query and row.data.get('item')
                     and row.data['binding'] == grant.binding)} for row in rows],
    }


def reject_direct_duplicate(session, store, content_hash):
    # Both the manual and direct routes check under the same publishing scope lock.
    if session.scalar(select(OperationRecord.id).where(
        OperationRecord.store == store, OperationRecord.kind == KIND,
        OperationRecord.subject == content_hash, OperationRecord.status.in_(BLOCKING)
    ).limit(1)):
        fail('DUPLICATE_CONTENT', '同一内容已有抖音直发记录，请先核实原任务。')


def _facts(session, actor, work_id, version, review_id):
    w = publishing.work_owned(session, actor, work_id, write=True)
    base = session.get(PublishReview, review_id)
    assets, store_hash, content_hash, fp = publishing.facts(session, actor, w)
    if (not base or base.work != w.id or base.actor != actor.id or base.consumed
            or base.fingerprint != fp or base.store_hash != store_hash
            or w.version != version or base.version != version):
        fail('STALE_VERSION', '作品或门店资料已变化，请重新核对。')
    if base.expires <= now():
        fail('REVIEW_EXPIRED', '核对单已过期，请重新预览。')
    if w.data['channels'] != ['dy'] or w.data.get('destinations') or not w.data.get('offer'):
        fail('DIRECT_WORK_REQUIRED', '请从推广制作保存带在售项目的作品，仅选择抖音并清除执行端绑定。', 422)
    publishing.check_offer(session, actor, w.data['offer'])
    errors = publishing.problems(w, assets)
    if (errors or len(assets) != 1 or assets[0].mime != 'video/mp4'
            or assets[0].size > MAX_VIDEO_BYTES):
        fail('DIRECT_MEDIA_REQUIRED', '请使用一条不超过 50 MB 的 MP4 视频并检查文案。', 422)
    title, caption = w.data['title'].strip(), w.data['caption'].strip()
    check = marketing_content.precheck(title, caption, 'douyin')
    if not check['ok']:
        fail('CONTENT_PRECHECK', marketing_content.error_text(check['errors']), 422)
    if len(title + '\n' + caption) > 1000:
        fail('CONTENT_TOO_LONG', '标题、换行和正文合计不可超过 1000 字。', 422)
    return base, content_hash, publishing.work_view(session, actor, w)


def review(actor, work_id, version):
    with Session() as session:
        _access(session, actor)
        grant = _grant(session, actor)
    reviewed = publishing.review_work(actor, work_id, version)
    if reviewed['problems']:
        fail('INVALID_WORK', '；'.join(reviewed['problems']), 422)
    with Session.begin() as session:
        _access(session, actor, lock=True)
        grant = _grant(session, actor, grant.binding)
        base, fingerprint, work = _facts(session, actor, work_id, version, reviewed['reviewId'])
        rid = uid()
        session.add(OperationRecord(
            id=rid, kind=KIND, actor=actor.id, store=actor.store, subject=fingerprint,
            status='reviewed', data={'base': base.id, 'work': work,
                                     'binding': grant.binding, 'account': grant.label},
        ))
        return {'reviewId': rid, 'work': work, 'account': grant.label,
                'expires': min(base.expires, grant.expiresAt).isoformat()}


def _media(asset):
    # Upload exactly the checked bytes, even if the original file changes later.
    try:
        with publish_storage.resolve(asset.path).open('rb') as source:
            data = source.read(MAX_VIDEO_BYTES + 1)
    except OSError:
        fail('ASSET_CHANGED', '无法读取视频，请重新上传。')
    if len(data) != asset.size or hashlib.sha256(data).hexdigest() != asset.hash:
        fail('ASSET_CHANGED', '视频内容已变化，请重新上传。')
    return data


def _update(session, row, actor_id, status, message, **details):
    row.version += 1
    row.status = status
    row.data = {**row.data, 'message': message, **details}
    session.add(Event(id=uid(), store=row.store, actor=actor_id, kind='publishing.distribution',
                      data={'record': row.id, 'status': status, 'version': row.version}))
    session.flush()
    return _view(row)


class ChannelError(Exception):
    """Only explicit platform rejections can release an attempted creation."""


def _client():
    return httpx.Client(timeout=30, trust_env=False, follow_redirects=False)


def _post(grant, operation, **kwargs):
    # The credentials and endpoint are entirely server-side. No redirects or retries.
    try:
        with _client() as client:
            response = client.post(API + operation + '/', params={'open_id': grant.openId},
                                   headers={'access-token': grant.accessToken.get_secret_value()},
                                   **kwargs)
            response.raise_for_status()
            result = response.json()
    except (httpx.HTTPError, ValueError):
        raise ChannelError() from None
    data = result.get('data') if isinstance(result, dict) else None
    extra = result.get('extra') if isinstance(result, dict) else None
    if not isinstance(data, dict) or not isinstance(extra, dict):
        raise ChannelError()
    code = data.get('error_code')
    if (type(code) is not int or type(extra.get('error_code')) is not int
            or code != extra['error_code'] or extra.get('sub_error_code', 0) != 0):
        raise ChannelError()
    if code:
        raise ChannelError(code)
    return data


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'@[A-Za-z0-9_+/=-]{1,1023}', value):
        raise ChannelError()
    return value


def _result(actor, rid, status, message, **details):
    # Persist a response even if the user's session was revoked during the call.
    with Session.begin() as session:
        row = _record(session, actor, rid, lock=True)
        return _update(session, row, actor.id, status, message, **details)


def _before_create(actor, rid):
    with Session.begin() as session:
        _access(session, actor, lock=True)
        row = _record(session, actor, rid, lock=True)
        work = row.data['work']
        grant = _grant(session, actor, row.data['binding'])
        base = session.get(PublishReview, row.data['base'])
        current = publishing.work_owned(session, actor, work['id'], write=True)
        _, store_hash, _, fp = publishing.facts(session, actor, current)
        if (row.status != 'sending' or not base or not base.consumed or base.expires <= now()
                or base.store_hash != store_hash or base.fingerprint != fp):
            fail('STALE_VERSION', '上传期间核对单失效，已停止创建作品。')
        publishing.check_offer(session, actor, work['offer'])
        return grant


def submit(actor, rid, confirm):
    if confirm is not True:
        fail('CONFIRM_REQUIRED', '请勾选确认本次提交的作品与目标账号。', 422)
    with Session() as session:
        _access(session, actor)
        row = _record(session, actor, rid)
        if row.actor != actor.id:
            fail('FORBIDDEN', '只能提交本人核对的作品。', 403)
        if row.status != 'reviewed':
            return _view(row)
        _grant(session, actor, row.data['binding'])
        work = row.data['work']
        asset = publishing.asset_owned(session, actor, work['assets'][0]['id'])
    media = _media(asset)
    with Session.begin() as session:
        _access(session, actor, lock=True)
        row = _record(session, actor, rid, lock=True)
        if row.status != 'reviewed':
            return _view(row)
        grant = _grant(session, actor, row.data['binding'])
        base, content_hash, current = _facts(session, actor, work['id'], work['version'], row.data['base'])
        if current != work or content_hash != row.subject:
            fail('STALE_VERSION', '作品快照已变化，请重新核对。')
        reject_direct_duplicate(session, actor.store, content_hash)
        for job in session.scalars(select(PublishJob).where(
            PublishJob.store == actor.store, PublishJob.mode == 'manual',
            PublishJob.fingerprint == content_hash
        )):
            if 'dy' in job.rows:
                fail('DUPLICATE_CONTENT', '已有同内容的抖音人工交接，请核实交接记录。')
        base.consumed = True
        _update(session, row, actor.id, 'sending', '提交中。若连接中断请在官方后台核实，勿重发。')

    try:
        upload = _post(grant, 'upload_video', files={'video': ('work.mp4', media, 'video/mp4')})
        video = upload.get('video')
        upload_id = _identifier(video.get('video_id') if isinstance(video, dict) else None)
    except ChannelError:
        return _result(actor, rid, 'stopped', '视频上传未确认，未请求创建作品。请检查授权与素材后重新核对。')
    try:
        grant = _before_create(actor, rid)
    except HTTPException:
        _result(actor, rid, 'stopped', '上传后授权或项目核对失效，未请求创建作品。')
        raise
    try:
        text = work['title'].strip() + '\n' + work['caption'].strip()
        created = _post(grant, 'create_video', json={
            'video_id': upload_id, 'text': text, 'private_status': 0,
        })
        item = _identifier(created.get('item_id'))
    except ChannelError as error:
        code = error.args[0] if error.args else None
        if code in {2114007, 2190007, 2114006, 2100005, 28001003, 28001008,
                    28001016, 28001014, 28001018, 28001019, 28001007, 28003017}:
            return _result(actor, rid, 'rejected', f'平台拒绝创建（{code}），请核实原因后重新核对。')
        return _result(actor, rid, 'unknown', '未收到有效的作品编号，请先查官方后台并登记人工核对结果，勿重发。')
    vid = created.get('video_id')
    return _result(actor, rid, 'accepted', '平台已受理，公开状态仍需核实。', item=item,
                   acceptedAt=now().isoformat(),
                   videoId=vid if isinstance(vid, str) and re.fullmatch(r'[0-9]{1,32}', vid) else None)


def _version(row, version):
    if row.status == 'reviewed' or row.version != version:
        fail('STALE_VERSION', '分发记录已更新，请刷新后再操作。')


def query(actor, rid, version):
    with Session() as session:
        _access(session, actor)
        row = _record(session, actor, rid)
        _version(row, version)
        grant = _grant(session, actor, row.data['binding'])
        item = row.data.get('item')
        if not item or 'posting.behavior' not in grant.scopes:
            fail('QUERY_UNAVAILABLE', '缺少平台作品编号或回查授权，请在官方后台核对。', 403)
    try:
        result = _post(grant, 'video_basic_info', json={'item_ids': [item]})
        items = result.get('list')
        matched = (isinstance(items, list) and len(items) == 1 and isinstance(items[0], dict)
                   and items[0].get('item_id') == item and
                   (not row.data.get('videoId') or items[0].get('video_id') == row.data['videoId']))
        message = '平台返回同号作品，公开状态请在官方后台核对。' if matched else '未查到匹配作品，请在官方后台核对。'
    except ChannelError:
        matched, message = False, '平台回查未完成，保留上次记录，请稍后重新查询。'
    with Session.begin() as session:
        _access(session, actor, lock=True)
        row = _record(session, actor, rid, lock=True)
        _version(row, version)
        # Do not infer public visibility from the retired video_status field.
        if matched:
            return _update(session, row, actor.id, 'matched', message, matchedAt=now().isoformat())
        return _update(session, row, actor.id, row.status, message)


def observe(session, actor, rid, body):
    _access(session, actor, lock=True)
    row = _record(session, actor, rid, lock=True)
    _version(row, body.version)
    if body.confirm is not True:
        fail('CONFIRM_REQUIRED', '请确认这是本人核实的人工记录。', 422)
    entry = {'state': body.state, 'note': body.note, 'actor': actor.id,
             'at': now().isoformat(), 'source': 'user_reported', 'platformVerified': False}
    return _update(session, row, actor.id, row.status, row.data['message'],
                   observations=[*row.data.get('observations', []), entry])
