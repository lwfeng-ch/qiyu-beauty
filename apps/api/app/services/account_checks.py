import base64
import hashlib
import io
from datetime import timedelta
from urllib.parse import urlsplit,urlunsplit
from PIL import Image
from sqlalchemy import select
from fastapi import HTTPException
from app.db import Session
from app.db.models import Person,Event
from app.db.account_checks import AccountCheck
from app.db.publisher_queue import PublisherAccount,PublisherExecutor
from app.services.booking import uid,now,fail
from app.services.publishing import authorize,lock_scope,work_owned,facts,problems
from app.services.publisher_queue import authenticate,lock_worker
from app.services import publish_storage as storage

PLATFORMS={
    'xhs':{'url':'https://creator.xiaohongshu.com/','host':'creator.xiaohongshu.com','family':'xiaohongshu.com'},
    'dy':{'url':'https://creator.douyin.com/','host':'creator.douyin.com','family':'douyin.com'},
    'wx':{'url':'https://channels.weixin.qq.com/platform','host':'channels.weixin.qq.com','family':'qq.com'},
}

def normalized(value):return ' '.join(value.split()).casefold()

def _after_observation_flush():
    """Test seam for file/database commit uncertainty; never an HTTP argument."""

def current(s,c):
    a=s.get(PublisherAccount,c.account);e=s.get(PublisherExecutor,c.executor);p=s.get(Person,c.requester)
    if not a or not e or not p or a.store!=c.store or e.store!=c.store or p.store!=c.store:return False
    try:authorize(s,p,True)
    except HTTPException:return False
    return bool(a.enabled and e.enabled and e.expires_at>now() and a.executor==c.executor and e.version==c.executor_version)

def effective_status(s,a):
    if a.status not in ('manually_checked','name_reviewed'):return 'unverified'
    c=s.scalar(select(AccountCheck).where(AccountCheck.account==a.id,AccountCheck.state=='confirmed').order_by(AccountCheck.valid_until.desc()))
    if c and c.valid_until and c.valid_until>now() and c.observations.get('confirmedAccountVersion')==a.version and current(s,c):return a.status
    return 'unverified'

def view(c):
    return {'id':c.id,'accountId':c.account,'executorId':c.executor,'accountVersion':c.account_version,'expectedIdentity':c.expected_identity,'identityKind':c.identity_kind,'state':c.state,'expires':c.expires.isoformat(),'validUntil':c.valid_until.isoformat() if c.valid_until else None,'observations':c.observations,'hasEvidence':bool(c.evidence_path)}

def create(s,actor,aid,body):
    lock_scope(s,actor);a=s.get(PublisherAccount,aid)
    if not a or a.store!=actor.store:fail('NOT_FOUND','登记账号不存在',404)
    e=s.get(PublisherExecutor,a.executor)
    if not a.enabled or not e or not e.enabled or e.expires_at<=now():fail('EXECUTOR_UNAVAILABLE','执行端或登记账号不可用')
    if a.version!=body.version:fail('STALE_VERSION','登记账号已更新')
    if not body.evidenceConsent or not body.expectedIdentity.strip():fail('CONSENT_REQUIRED','请填写账号标识并同意仅保存顶部截图供本机核对',422)
    for old in s.scalars(select(AccountCheck).where(AccountCheck.account==aid,AccountCheck.state.in_(('requested','claimed','awaiting_review')))):
        old.state='cancelled'
    a.version+=1;a.status='unverified'
    c=AccountCheck(id=uid(),account=aid,store=actor.store,requester=actor.id,executor=e.id,account_version=a.version,executor_version=e.version,expected_identity=body.expectedIdentity.strip(),identity_kind=body.identityKind,state='requested',expires=now()+timedelta(minutes=10),observations={})
    s.add(c);s.flush();s.add(Event(id=uid(),actor=actor.id,kind='account.check_requested',data={'check':c.id,'account':aid,'evidenceConsent':True}))
    return view(c)

def worker_check(s,token,cid,lease=None):
    e=authenticate(s,token);c=s.get(AccountCheck,cid)
    if not c or c.executor!=e.id or c.store!=e.store:fail('NOT_FOUND','核实请求不存在',404)
    a=s.get(PublisherAccount,c.account)
    if c.expires<=now() or c.state in ('cancelled','confirmed') or not current(s,c) or a.version!=c.account_version:fail('CHECK_EXPIRED','请求已过期或绑定已改变')
    if lease and c.lease_id!=lease:fail('STALE_LEASE','核实租约无效')
    return c,a

def claim(s,token,cid):
    lock_worker(s,token);c,a=worker_check(s,token,cid)
    if c.state!='requested':fail('CHECK_CLAIMED','请求已被领取，请新建核实请求')
    c.state='claimed';c.lease_id=uid()
    return {**view(c),'leaseId':c.lease_id,'channel':a.channel,'startUrl':PLATFORMS[a.channel]['url'],'profileKey':c.store+'-'+a.id}

def decode_evidence(payload):
    try:
        data=base64.b64decode(payload,validate=True)
        if len(data)>1024*1024:raise ValueError()
        with Image.open(io.BytesIO(data)) as im:
            if im.format!='PNG' or im.width>1600 or im.height>400:raise ValueError()
            im.verify()
    except Exception:fail('INVALID_EVIDENCE','证据须为不超过1600×400的顶部PNG截图，且不超过1MB',422)
    return data

def observe(token,cid,body):
    if not body.evidenceConsent:fail('CONSENT_REQUIRED','未同意保存本机核实证据',422)
    data=decode_evidence(body.screenshot);digest=hashlib.sha256(data).hexdigest()
    with Session.begin() as s:
        lock_worker(s,token);c,a=worker_check(s,token,cid,body.leaseId)
        try:
            parsed=urlsplit(body.pageUrl);port=parsed.port
        except ValueError:fail('WRONG_PLATFORM','平台地址无效',422)
        platform=PLATFORMS[a.channel]
        if parsed.scheme!='https' or parsed.hostname!=platform['host'] or parsed.username or parsed.password or port not in (None,443):fail('WRONG_PLATFORM','当前页面不在登记平台的创作者后台',422)
        clean=urlunsplit(('https',platform['host'],parsed.path,'',''))
        if not body.loggedIn or 'login' in parsed.path.lower():fail('LOGIN_REQUIRED','请先完成登录，不保存登录二维码或验证码页面',422)
        if body.identityKind!=c.identity_kind:fail('IDENTITY_KIND_MISMATCH','显示名称与稳定账号标识不能混用',422)
        obs={'pageUrl':clean,'title':body.pageTitle,'observedIdentity':body.observedIdentity.strip(),'identityKind':body.identityKind,'hash':digest,'source':'operator_browser_observation'}
        if c.state=='awaiting_review':
            if c.observations!=obs:fail('EVIDENCE_LOCKED','已有观测证据不可覆盖')
            return view(c)
        if c.state!='claimed':fail('INVALID_CHECK_STATE','请求尚未领取')
        relative=f'account-checks/{c.id}.png';path=storage.resolve(relative);path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
        c.evidence_path=relative;c.observations=obs;c.state='awaiting_review'
        s.flush();_after_observation_flush()
        s.add(Event(id=uid(),actor=c.executor,store=c.store,kind='account.observed',data={'check':c.id}))
        return view(c)

def confirm(s,actor,cid,body):
    lock_scope(s,actor);c=s.get(AccountCheck,cid)
    if not c or c.store!=actor.store or c.requester!=actor.id:fail('NOT_FOUND','核实请求不存在',404)
    a=s.get(PublisherAccount,c.account)
    if c.state!='awaiting_review' or c.expires<=now() or not current(s,c) or a.version!=c.account_version:fail('CHECK_EXPIRED','核实请求或绑定已失效')
    if not body.confirmed or normalized(body.observedIdentity)!=normalized(c.expected_identity) or normalized(c.observations['observedIdentity'])!=normalized(c.expected_identity):fail('IDENTITY_MISMATCH','账号标识不一致或未明确核对',422)
    if not c.evidence_path or not storage.resolve(c.evidence_path).is_file() or storage.digest(storage.resolve(c.evidence_path))!=c.observations['hash']:fail('EVIDENCE_CHANGED','核实证据缺失或已改变')
    a.version+=1;a.status='manually_checked' if c.identity_kind=='stable_id' else 'name_reviewed';c.state='confirmed';c.valid_until=now()+timedelta(hours=24)
    c.observations={**c.observations,'confirmedAccountVersion':a.version}
    s.add(Event(id=uid(),actor=actor.id,kind='account.manually_checked',data={'check':c.id,'account':a.id,'version':a.version}))
    return view(c)

def preflight(s,actor,wid,version):
    w=work_owned(s,actor,wid,True)
    if w.version!=version:fail('STALE_VERSION','作品版本已变化')
    assets,_,_,_=facts(s,actor,w)
    findings=[{'name':'作品与素材','ok':not problems(w,assets),'detail':'；'.join(problems(w,assets)) or '基本格式通过'}]
    for asset in assets:storage.verify_asset(asset)
    for channel in w.data['channels']:
        aid=w.data.get('destinations',{}).get(channel);a=s.get(PublisherAccount,aid) if aid else None
        checked=bool(a and effective_status(s,a)=='manually_checked')
        findings.append({'name':channel+'账号核实','ok':checked,'detail':'有效人工核实，非平台自动认证' if checked else '需要先核对该平台账号'})
    return {'workId':w.id,'version':w.version,'checks':findings,'readyForAdapter':all(x['ok'] for x in findings),'readyToPublish':False,'reason':'真实平台上传和提交适配器尚未启用'}
