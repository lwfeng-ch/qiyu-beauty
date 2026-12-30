"""Offline publication packages and operator reports; never contacts platforms."""
import hashlib
import json
import tempfile
import os
import time
import argparse
import shutil
import zipfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from sqlalchemy import select
from app.db import Session
from app.db.models import Event
from app.db.publishing import PublishJob
from app.db.manual_publishing import ManualPublishReceipt
from app.services import publish_storage as storage
from app.services.publishing import authorize, lock_scope, hashed
from app.services.booking import fail, now, uid

PLATFORMS = {
    'dy': {'name': '抖音', 'url': 'https://creator.douyin.com/',
           'hosts': {'www.douyin.com', 'douyin.com', 'v.douyin.com', 'www.iesdouyin.com'}},
    'wx': {'name': '视频号', 'url': 'https://channels.weixin.qq.com/platform',
           'hosts': {'channels.weixin.qq.com', 'weixin.qq.com', 'www.weixin.qq.com'}},
}


def owned_job(s, actor, jid, channel, write=True):
    authorize(s, actor, write)
    job = s.get(PublishJob, jid)
    if not job or job.store != actor.store:
        fail('NOT_FOUND', '发布交接任务不存在', 404)
    if channel not in PLATFORMS or channel not in job.rows or job.mode != 'manual':
        fail('NOT_MANUAL_HANDOFF', '仅支持本次任务中的抖音或视频号人工交接', 422)
    return job


def receipt_view(r):
    return {'id': r.id, 'jobId': r.job, 'channel': r.channel, 'revision': r.revision,
            'state': r.state, 'url': r.url, 'note': r.note, 'reportedBy': r.actor,
            'reportedAt': r.created.isoformat(), 'source': 'user_reported',
            'platformVerified': False}


def list_receipts(s, actor, jid, channel):
    owned_job(s, actor, jid, channel, False)
    return [receipt_view(r) for r in s.scalars(select(ManualPublishReceipt).where(
        ManualPublishReceipt.job == jid, ManualPublishReceipt.channel == channel
    ).order_by(ManualPublishReceipt.revision.desc()))]


def normalize_url(channel, value):
    value = value.strip()
    if not value:
        return ''
    try:
        u = urlsplit(value)
        valid = (u.scheme == 'https' and u.hostname in PLATFORMS[channel]['hosts']
                 and not u.username and not u.password and u.port in (None, 443))
    except ValueError:
        valid = False
    if not valid:
        fail('INVALID_PLATFORM_LINK', '请填写该平台的HTTPS作品链接，或暂时留空', 422)
    # Links are recorded only, never fetched. Strip fragments and incidental query data.
    return urlunsplit(('https', u.hostname, u.path, '', ''))


def report(s, actor, jid, channel, body):
    lock_scope(s, actor)
    owned_job(s, actor, jid, channel)
    if not body.confirmed:
        fail('CONFIRM_REQUIRED', '请明确确认这是人工填写的处理结果', 422)
    url = normalize_url(channel, body.url)
    fp = hashed({'job': jid, 'channel': channel, 'revision': body.revision,
                 'state': body.state, 'url': url, 'note': body.note})
    old = s.scalar(select(ManualPublishReceipt).where(
        ManualPublishReceipt.store == actor.store,
        ManualPublishReceipt.actor == actor.id,
        ManualPublishReceipt.request_key == body.requestKey))
    if old:
        if old.fingerprint != fp:
            fail('KEY_REUSED', '该请求标识已用于不同报告')
        return receipt_view(old)
    latest = s.scalar(select(ManualPublishReceipt).where(
        ManualPublishReceipt.job == jid, ManualPublishReceipt.channel == channel
    ).order_by(ManualPublishReceipt.revision.desc()).limit(1))
    revision = latest.revision if latest else 0
    if body.revision != revision:
        fail('STALE_VERSION', '人工报告已更新，请刷新后再填写')
    item = ManualPublishReceipt(id=uid(), job=jid, store=actor.store, actor=actor.id,
        channel=channel, revision=revision + 1, request_key=body.requestKey,
        fingerprint=fp, state=body.state, url=url, note=body.note, created=now())
    s.add(item)
    s.flush()
    s.add(Event(id=uid(), actor=actor.id, kind='publishing.manual_reported',
                data={'receipt': item.id, 'job': jid, 'channel': channel, 'revision': item.revision}))
    return receipt_view(item)


def _after_export_write():
    """Test seam for post-export permission changes; never exposed over HTTP."""


def export_package(actor, jid, channel):
    with Session() as s:
        job = owned_job(s, actor, jid, channel)
        snapshot = json.loads(json.dumps(job.snapshot))
        version = job.version
    temp = tempfile.TemporaryDirectory(prefix='qiyu-manual-')
    try:
        (Path(temp.name) / '.qiyu-export').write_text(
            json.dumps({'format': 'qiyu-manual-v1', 'created': time.time(), 'pid': os.getpid()}),
            encoding='utf-8')
        path = Path(temp.name) / 'publication.zip'
        manifest = {'source': 'qiyu_manual_delivery', 'jobId': jid, 'version': version,
                    'channel': channel, 'title': snapshot['title'], 'caption': snapshot['caption'],
                    'externalSubmission': False, 'platformVerified': False, 'assets': []}
        with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
            for index, asset in enumerate(snapshot['assets'], 1):
                source = storage.resolve(asset['path'])
                suffix = source.suffix.lower()
                if suffix.lstrip('.') not in storage.FORMATS:
                    fail('ASSET_CHANGED', '快照素材格式不符')
                name = f'素材/{index:02d}{suffix}'
                digest = hashlib.sha256()
                size = 0
                try:
                    with source.open('rb') as incoming, archive.open(name, 'w', force_zip64=True) as outgoing:
                        while block := incoming.read(1024 * 1024):
                            size += len(block)
                            if size > asset['bytes']:
                                fail('ASSET_CHANGED', '快照素材大小已变化')
                            digest.update(block)
                            outgoing.write(block)
                except OSError:
                    fail('ASSET_CHANGED', '快照素材无法读取')
                if size != asset['bytes'] or digest.hexdigest() != asset['hash']:
                    fail('ASSET_CHANGED', '快照素材与确认版本不一致')
                manifest['assets'].append({'file': name, 'originalName': asset['name'],
                    'bytes': size, 'sha256': digest.hexdigest(), 'mime': asset['mime']})
            platform = PLATFORMS[channel]
            archive.writestr('发布文案.txt', snapshot['title'] + '\n\n' + snapshot['caption'])
            archive.writestr('清单.json', json.dumps(manifest, ensure_ascii=False, indent=2))
            archive.writestr('人工发布说明.txt', f"目标平台：{platform['name']}\n官方入口：{platform['url']}\n"
                '1. 自行登录并核对目标账号。\n2. 按素材顺序上传，核对文案、封面与可见范围。\n'
                '3. 如含生成或合成内容，按平台要求声明。\n4. 自行确认并提交，保留页面处理结果。\n'
                '5. 回到栖屿填写人工报告；此报告不能证明平台审核通过。\n'
                '本资料包未上传或发布任何内容。没有回执时勿填已提交。\n')
        _after_export_write()
        with Session() as s:
            owned_job(s, actor, jid, channel)
        return temp, path
    except BaseException:
        temp.cleanup()
        raise


def _process_running(pid):
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return ctypes.get_last_error() != 87  # Unknown/access denied stays protected.
        try:
            code = wintypes.DWORD()
            return not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return True


def audit_exports(cleanup=False, older_than=86400):
    """Only explicit cleanup of marked, >24h-old exports from a stopped process."""
    root = Path(tempfile.gettempdir()).resolve()
    results = []
    for candidate in [*root.glob('qiyu-manual-*')]:
        # Never follow a replacement symlink/junction out of the intended temp root.
        if not candidate.is_dir() or candidate.is_symlink():
            continue
        resolved = candidate.resolve()
        if resolved.parent != root or resolved != candidate:
            continue
        try:
            marker_name = '.qiyu-export'
            expected = 'qiyu-manual-v1'
            marker = json.loads((resolved / marker_name).read_text(encoding='utf-8'))
            if marker['format'] != expected:
                continue
            pid = int(marker['pid'])
            age = time.time() - float(marker['created'])
            if pid <= 0 or age < max(86400, older_than):
                continue
            if _process_running(pid):
                continue
        except (ValueError, KeyError, OSError, TypeError):
            continue
        item = {'directory': candidate.name, 'ageHours': round(age / 3600, 1), 'removed': False}
        if cleanup:
            shutil.rmtree(resolved)
            item['removed'] = True
        results.append(item)
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='审计本机残留发布资料包；默认只读')
    parser.add_argument('--cleanup-stale', action='store_true', help='只清理超过24小时且创建进程已停止的标记目录')
    args = parser.parse_args()
    print(json.dumps(audit_exports(args.cleanup_stale), ensure_ascii=False))
