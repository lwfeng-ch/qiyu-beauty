"""Local-only executor orchestration; no platform login or publishing adapter."""
import hashlib
import secrets
from datetime import timedelta
from sqlalchemy import select
from fastapi import HTTPException
from app.db import Session
from app.db.models import Event,Person,Store
from app.db.publishing import PublishJob,PublishScope
from app.db.publisher_queue import PublisherAccount,PublisherExecutor,PublisherDelivery
from app.services.booking import uid,now,fail
from app.services.publishing import authorize,lock_scope,job_view

def executor_view(e):
    return {'id':e.id,'name':e.name,'enabled':e.enabled,'version':e.version,'expiresAt':e.expires_at.isoformat(),
            'online':bool(e.last_seen and e.last_seen>now()-timedelta(seconds=90)),
            'lastSeen':e.last_seen.isoformat() if e.last_seen else None}

def account_view(a,s=None):
    from .account_checks import effective_status
    return {'id':a.id,'channel':a.channel,'label':a.label,'executorId':a.executor,'version':a.version,'enabled':a.enabled,'status':effective_status(s,a) if s else a.status}

def credential(e):
    token=e.id+'.'+secrets.token_urlsafe(32)
    e.token_hash=hashlib.sha256(token.encode()).hexdigest();e.expires_at=now()+timedelta(days=14)
    return token

def register_executor(s,actor,name):
    lock_scope(s,actor)
    if not name.strip():fail('INVALID_NAME','执行端名称不能为空',422)
    e=PublisherExecutor(id=uid(),store=actor.store,name=name.strip(),version=1,enabled=True,last_seen=None)
    token=credential(e);s.add(e);s.flush()
    s.add(Event(id=uid(),actor=actor.id,kind='executor.registered',data={'executor':e.id}))
    return {**executor_view(e),'token':token}

def change_executor(s,actor,eid,body,rotate=False):
    lock_scope(s,actor);e=s.get(PublisherExecutor,eid)
    if not e or e.store!=actor.store:fail('NOT_FOUND','执行端不存在',404)
    if e.version!=body.version:fail('STALE_VERSION','执行端已更新')
    e.version+=1
    token=None
    if rotate:token=credential(e)
    else:e.enabled=body.enabled
    s.add(Event(id=uid(),actor=actor.id,kind='executor.updated',data={'executor':e.id,'version':e.version,'enabled':e.enabled}))
    return {**executor_view(e),**({'token':token} if token else {})}

def save_account(s,actor,body):
    lock_scope(s,actor)
    e=s.get(PublisherExecutor,body.executorId)
    if not e or e.store!=actor.store or not e.enabled or e.expires_at<=now():fail('EXECUTOR_UNAVAILABLE','本店执行端不可用')
    if not body.label.strip():fail('INVALID_NAME','账号标识不能为空',422)
    if body.id:
        a=s.get(PublisherAccount,body.id)
        if not a or a.store!=actor.store:fail('NOT_FOUND','登记账号不存在',404)
        if a.version!=body.version:fail('STALE_VERSION','账号登记已更新')
        if a.channel!=body.channel:fail('INVALID_CHANNEL','已登记账号不能切换平台',422)
        a.version+=1
    else:
        if body.version!=0:fail('STALE_VERSION','新登记版本应为0')
        a=PublisherAccount(id=uid(),store=actor.store,version=1,channel=body.channel,status='unverified');s.add(a)
    a.label=body.label.strip();a.executor=body.executorId;a.enabled=body.enabled;a.status='unverified'
    with s.no_autoflush:
        collision=s.scalar(select(PublisherAccount).where(PublisherAccount.store==actor.store,PublisherAccount.channel==body.channel,PublisherAccount.label==body.label.strip()))
    if collision and collision.id!=a.id:fail('DUPLICATE_ACCOUNT','同平台已有该登记名称')
    s.flush();s.add(Event(id=uid(),actor=actor.id,kind='account.registered',data={'account':a.id,'version':a.version}))
    return account_view(a,s)

def bindings(s,store,channels,destinations):
    result={}
    for ch,aid in destinations.items():
        if ch not in channels:fail('INVALID_ROUTING','账号选择与目标平台不一致',422)
        a=s.get(PublisherAccount,aid);e=s.get(PublisherExecutor,a.executor) if a else None
        if not a or a.store!=store or a.channel!=ch or not a.enabled or not e or e.store!=store or not e.enabled or e.expires_at<=now():
            fail('INVALID_ROUTING','登记账号或执行端不可用，请重新选择')
        from .account_checks import effective_status
        result[ch]={'accountId':a.id,'accountVersion':a.version,'label':a.label,'status':effective_status(s,a),'executorId':e.id,'executorName':e.name,'executorVersion':e.version}
    return result

def enqueue(s,job,routes):
    for ch,b in routes.items():
        d=PublisherDelivery(id=uid(),job=job.id,channel=ch,account=b['accountId'],executor=b['executorId'],account_version=b['accountVersion'],executor_version=b['executorVersion'],state='queued',version=1,attempt=0,result={})
        s.add(d);s.flush()
        job.rows={**job.rows,ch:{'state':'queued','detail':'等待本店执行端领取，仅本地演练','deliveryId':d.id,'accountId':d.account,'accountLabel':b['label'],'version':d.version}}

def authenticate(s,token,lock=False):
    eid=token.split('.',1)[0]
    query=select(PublisherExecutor).where(PublisherExecutor.id==eid)
    if lock:query=query.with_for_update()
    e=s.scalar(query.execution_options(populate_existing=True))
    if not e or not secrets.compare_digest(e.token_hash,hashlib.sha256(token.encode()).hexdigest()) or not e.enabled or e.expires_at<=now():
        fail('WORKER_UNAUTHORIZED','执行端凭据无效或已到期',401)
    return e

def lock_worker(s,token):
    e=authenticate(s,token)
    s.scalar(select(Store).where(Store.id==e.store).with_for_update())
    s.scalar(select(PublishScope).where(PublishScope.store==e.store).with_for_update())
    return authenticate(s,token,True)

def update_state(s,d,state,detail):
    d.state=state;d.version+=1
    j=s.get(PublishJob,d.job)
    j.rows={**j.rows,d.channel:{**j.rows[d.channel],'state':state,'detail':detail,'version':d.version}}
    s.add(Event(id=uid(),actor=d.executor,store=j.store,kind='delivery.'+state,data={'job':d.job,'delivery':d.id,'version':d.version}))

def expire_store(s,store):
    for d in s.scalars(select(PublisherDelivery).join(PublishJob,PublishJob.id==PublisherDelivery.job).where(PublishJob.store==store,PublisherDelivery.state=='running')):
        if d.lease_until and d.lease_until<=now():update_state(s,d,'check','执行租约已过期，需人工核实；没有自动重试')
    s.flush()

def binding_valid(s,d):
    j=s.get(PublishJob,d.job);a=s.get(PublisherAccount,d.account);e=s.get(PublisherExecutor,d.executor)
    actor=s.get(Person,j.actor)
    try:
        if not actor or actor.store!=j.store:return False
        authorize(s,actor,True)
    except HTTPException:return False
    return bool(j.mode=='queued-local' and a and e and a.store==j.store==e.store and a.enabled and e.enabled and a.version==d.account_version and e.version==d.executor_version and a.executor==e.id and e.expires_at>now())

def claim(s,token):
    e=lock_worker(s,token);e.last_seen=now();expire_store(s,e.store)
    query=select(PublisherDelivery).join(PublishJob,PublishJob.id==PublisherDelivery.job).where(PublishJob.store==e.store,PublisherDelivery.executor==e.id,PublisherDelivery.state=='queued').order_by(PublishJob.created,PublisherDelivery.id)
    for d in s.scalars(query):
        if not binding_valid(s,d):update_state(s,d,'blocked','权限、登记账号或执行端版本已变化，请重新核对');continue
        other=s.scalar(select(PublisherDelivery).where(PublisherDelivery.account==d.account,PublisherDelivery.id!=d.id,PublisherDelivery.state.in_(('running','check'))))
        if other:continue
        d.lease_id=uid();d.lease_until=now()+timedelta(seconds=60);d.attempt+=1
        update_state(s,d,'running','执行端已领取，正在校验本地素材；不会访问平台')
        s.flush();j=s.get(PublishJob,d.job)
        return {'id':d.id,'jobId':d.job,'channel':d.channel,'version':d.version,'leaseId':d.lease_id,'leaseUntil':d.lease_until.isoformat(),'mode':'queued-local','assets':[{k:v for k,v in a.items() if k!='path'} for a in j.snapshot['assets']]}
    return None

def owned_lease(s,token,did,lease,version):
    e=authenticate(s,token);d=s.get(PublisherDelivery,did)
    j=s.get(PublishJob,d.job) if d else None
    if not d or d.executor!=e.id or not j or j.store!=e.store:fail('NOT_FOUND','执行项不存在',404)
    if not binding_valid(s,d):fail('BINDING_CHANGED','授权或账号绑定已改变')
    if d.state!='running' or d.lease_id!=lease or d.version!=version or not d.lease_until or d.lease_until<=now():fail('STALE_LEASE','租约失效，请先核对任务')
    return d,j

def report(s,token,did,body):
    e=lock_worker(s,token);d=s.get(PublisherDelivery,did)
    j=s.get(PublishJob,d.job) if d else None
    if not d or d.executor!=e.id or not j or j.store!=e.store:fail('NOT_FOUND','执行项不存在',404)
    result={'state':body.state,'hashes':body.hashes}
    if not binding_valid(s,d):fail('BINDING_CHANGED','授权或账号绑定已改变')
    if d.state in ('local','failed') and d.lease_id==body.leaseId and d.version==body.version+1:
        if d.result!=result:fail('CONFLICTING_REPORT','同一租约不能报告不同结果')
        return job_view(j)
    d,j=owned_lease(s,token,did,body.leaseId,body.version)
    if body.state=='local' and body.hashes!=[a['hash'] for a in j.snapshot['assets']]:fail('HASH_MISMATCH','素材校验结果不匹配')
    d.result=result;e.last_seen=now()
    update_state(s,d,body.state,'独立执行端已核对素材，本地演练完成；未访问平台' if body.state=='local' else '执行端素材校验未完成，请检查后重试')
    return job_view(j)

def resolve_delivery(s,actor,did,body):
    lock_scope(s,actor);d=s.get(PublisherDelivery,did);j=s.get(PublishJob,d.job) if d else None
    if not j or j.store!=actor.store:fail('NOT_FOUND','执行项不存在',404)
    expire_store(s,actor.store)
    if d.version!=body.version:fail('STALE_VERSION','执行项已更新，请刷新')
    if body.action=='cancel' and d.state in ('queued','blocked','failed','check'):
        update_state(s,d,'cancelled','已停止本地执行项；没有撤回任何平台作品')
    elif body.action=='retry' and d.state in ('failed','cancelled'):
        if not binding_valid(s,d):fail('BINDING_CHANGED','绑定或权限已变化，请重新预览作品')
        d.lease_id=None;d.lease_until=None;d.result={}
        update_state(s,d,'queued','已重新排队，等待新的租约')
    else:fail('INVALID_TRANSITION','当前状态不可直接重试；待核实项需先确认取消')
    return job_view(j)

def recover_expired():
    with Session.begin() as s:
        for scope in s.scalars(select(PublishScope).order_by(PublishScope.store).with_for_update()):expire_store(s,scope.store)
