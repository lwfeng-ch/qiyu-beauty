"""Publishing business service. This iteration provides durable local rehearsal only."""
import hashlib
import json
import shutil
from dataclasses import asdict
from datetime import timedelta
from sqlalchemy import select
from app.db import Session
from app.db.models import Person,Store,Event,Service
from app.db.publishing import PublishGrant,PublishScope,PublishAsset,PublishWork,PublishReview,PublishJob,PublishRequest
from app.services.booking import now,uid,fail,current_actor,lock_store
from . import publish_storage as storage, role_mapping

CHANNELS=('xhs','wx','dy')

def hashed(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def authorize(s,actor,write=False):
    current=current_actor(s,actor)
    if not current or current.role!='manager' or current.store!=actor.store:
        fail('FORBIDDEN','仅本店经营人员可访问营销作品',403)
    if write:
        role_mapping.require_permission(s,current,'publish.manage')
        grant=s.scalar(select(PublishGrant).where(PublishGrant.store==current.store,PublishGrant.actor==current.id).with_for_update().execution_options(populate_existing=True))
        if not grant or not grant.allowed: fail('FORBIDDEN','没有本店内容制作与发布核对权限',403)
    return current

def can_publish(s,actor):
    grant=s.get(PublishGrant,(actor.store,actor.id))
    return actor.role=='manager' and bool(grant and grant.allowed) and role_mapping.has_permission(actor,'publish.manage',s)

def lock_scope(s,actor):
    lock_store(s,actor)
    scope=s.scalar(select(PublishScope).where(PublishScope.store==actor.store).with_for_update())
    if not scope: fail('PUBLISHING_NOT_READY','本店营销空间尚未初始化',503)
    authorize(s,actor,True)

def asset_view(a):
    return {'id':a.id,'name':a.name,'mime':a.mime,'kind':a.kind,'bytes':a.size,'hash':a.hash}

def asset_owned(s,actor,aid):
    authorize(s,actor)
    a=s.get(PublishAsset,aid)
    if not a or a.store!=actor.store: fail('NOT_FOUND','素材不存在',404)
    return a

def work_owned(s,actor,wid,write=False):
    authorize(s,actor,write)
    w=s.get(PublishWork,wid,populate_existing=True)
    if not w or w.store!=actor.store or (write and w.actor!=actor.id): fail('NOT_FOUND','作品不存在或不可修改',404)
    return w

def work_view(s,actor,w):
    return {'id':w.id,'version':w.version,'createdBy':w.actor,**w.data,'assets':[asset_view(asset_owned(s,actor,i)) for i in w.data['assetIds']]}

def check_offer(s, actor, expected):
    """Compare studio facts in the caller's transaction. Manual works have no offer."""
    if expected is None:
        return
    from .promo_studio import _offer
    store = s.get(Store, actor.store)
    row = s.scalar(select(Service).where(
        Service.store == actor.store, Service.id == expected['id']
    ).with_for_update(read=True))
    name = store.data.get('name') if store else None
    current = _offer(name.strip(), row) if row and isinstance(name, str) else None
    if not current or asdict(current) != expected:
        fail('PROMO_CHANGED', '项目已下架或门店资料、价格、时长有变化，请返回推广制作重新生成。')

def save_work(s,actor,body):
    lock_scope(s,actor)
    if body.id:
        w=work_owned(s,actor,body.id,True)
        if w.version!=body.expectedVersion: fail('STALE_VERSION','作品已被修改，请刷新后再保存')
    else:
        if body.expectedVersion!=0: fail('STALE_VERSION','新作品版本必须为0')
        w=PublishWork(id=uid(),store=actor.store,actor=actor.id,version=0,data={});s.add(w)
    # Preserve provenance on old-client saves and prevent silently rebinding stale media.
    offer = w.data.get('offer')
    if body.offer is not None:
        incoming = body.offer.model_dump()
        if offer is not None and offer != incoming:
            fail('PROMO_CHANGED', '项目快照无法替换，请返回推广制作重新生成。')
        offer = incoming
    check_offer(s, actor, offer)
    if len(set(body.assetIds))!=len(body.assetIds): fail('INVALID_ASSETS','同一素材不能重复添加',422)
    for aid in body.assetIds: asset_owned(s,actor,aid)
    from .publisher_queue import bindings
    bindings(s,actor.store,body.channels,body.destinations)
    w.version+=1
    w.data={'title':body.title,'caption':body.caption,'assetIds':body.assetIds,'channels':body.channels,'source':'direct','destinations':body.destinations}
    if offer is not None:
        w.data['offer'] = offer
    s.flush()
    return work_view(s,actor,w)

def problems(w,assets):
    errors=[]
    if not w.data['title'].strip() or len(w.data['title'])>20: errors.append('标题须为1至20字')
    if not w.data['caption'].strip() or len(w.data['caption'])>1000: errors.append('正文须为1至1000字')
    if not w.data['channels']: errors.append('至少选择一个平台')
    if not assets: errors.append('请上传图片或视频')
    videos=[a for a in assets if a.kind=='video']
    if videos and (len(videos)!=1 or len(assets)!=1): errors.append('一组图片或一个视频，不可混发')
    if not videos and len(assets)>9: errors.append('图片最多9张')
    return errors

def facts(s,actor,w):
    assets=[asset_owned(s,actor,i) for i in w.data['assetIds']]
    store=s.get(Store,actor.store)
    content={'store':actor.store,'title':w.data['title'].strip(),'caption':w.data['caption'].strip(),
             'assets':[{'hash':a.hash,'bytes':a.size,'mime':a.mime} for a in assets]}
    content_hash=hashed(content)
    from .publisher_queue import bindings
    routes=bindings(s,actor.store,w.data['channels'],w.data.get('destinations',{}))
    fp=hashed({'content':content,'work':w.id,'version':w.version,'channels':w.data['channels'],'routes':routes})
    return assets,hashed(store.data),content_hash,fp

def review_work(actor,wid,version):
    # File IO is outside the short serialized publishing transaction.
    with Session() as s:
        w=work_owned(s,actor,wid,True)
        if w.version!=version: fail('STALE_VERSION','作品版本已改变')
        check_offer(s, actor, w.data.get('offer'))
        assets,store_hash,content_hash,fp=facts(s,actor,w)
        errors=problems(w,assets)
        snapshot=work_view(s,actor,w)
        from .publisher_queue import bindings
        snapshot['routes']=bindings(s,actor.store,w.data['channels'],w.data.get('destinations',{}))
    if not errors:
        for a in assets: storage.verify_asset(a)
    with Session.begin() as s:
        lock_scope(s,actor);w=work_owned(s,actor,wid,True)
        check_offer(s, actor, w.data.get('offer'))
        _,current_store,_,current_fp=facts(s,actor,w)
        if w.version!=version or current_fp!=fp or current_store!=store_hash: fail('STALE_VERSION','作品或门店资料已改变')
        r=None
        if not errors:
            r=PublishReview(id=uid(),work=wid,actor=actor.id,version=version,fingerprint=fp,store_hash=store_hash,expires=now()+timedelta(minutes=10));s.add(r)
        return {'reviewId':r.id if r else None,'expires':r.expires.isoformat() if r else None,'work':snapshot,'problems':errors,
                'warnings':['当前仅支持本地演练，不会登录或提交到真实平台。'],'actor':actor.id,'store':actor.store,'mode':'local'}

def job_view(j):
    snapshot={**j.snapshot,'assets':[{k:v for k,v in a.items() if k!='path'} for a in j.snapshot['assets']]}
    return {'id':j.id,'workId':j.work,'version':j.version,'mode':j.mode,'createdBy':j.actor,'createdAt':j.created.isoformat(),
            'snapshot':snapshot,'rows':j.rows,'externalSubmission':False}

def request_hash(body): return hashed(body.model_dump(exclude={'key'}))

def existing_request(s,actor,body):
    authorize(s,actor,True)
    r=s.scalar(select(PublishRequest).where(PublishRequest.store==actor.store,PublishRequest.actor==actor.id,PublishRequest.key==body.key))
    if r:
        if r.fingerprint!=request_hash(body): fail('KEY_REUSED','请求标识已用于不同内容')
        return job_view(s.get(PublishJob,r.job))

def build_package(actor,body,jid):
    with Session() as s:
        w=work_owned(s,actor,body.workId,True)
        if w.version!=body.version: fail('STALE_VERSION','作品已修改，请重新预览')
        assets,store_hash,content_hash,fp=facts(s,actor,w)
        errors=problems(w,assets)
        if errors: fail('INVALID_WORK','；'.join(errors),422)
        from .publisher_queue import bindings
        routes=bindings(s,actor.store,w.data['channels'],w.data.get('destinations',{}))
        snapshot={'title':w.data['title'],'caption':w.data['caption'],'channels':w.data['channels'],'assets':[],'routes':routes,
                  'store':actor.store,'storeName':s.get(Store,actor.store).data['name'],'confirmedBy':actor.id}
        if 'offer' in w.data:
            snapshot['offer'] = w.data['offer']
    package=storage.resolve('jobs/'+jid);package.mkdir(parents=True)
    for a in assets:
        source=storage.verify_asset(a)
        relative=f'jobs/{jid}/{a.id}{source.suffix}'
        target=storage.resolve(relative);shutil.copyfile(source,target)
        if storage.digest(target)!=a.hash: fail('ASSET_CHANGED','复制的素材与已核对内容不一致')
        snapshot['assets'].append({**asset_view(a),'path':relative})
    return {'fingerprint':fp,'content_hash':content_hash,'store_hash':store_hash,'snapshot':snapshot}

def _after_job_flush():
    """Fault-injection seam for transaction rollback tests, never an HTTP option."""

def confirm_job(s,actor,body,jid,package):
    lock_scope(s,actor)
    old=existing_request(s,actor,body)
    if old:return old
    if body.mode not in ('local','queued-local','manual'): fail('EXECUTOR_UNAVAILABLE','真实平台执行端尚未接通',503)
    if body.confirm is not True: fail('REVIEW_REQUIRED','请在核对单明确确认',422)
    w=work_owned(s,actor,body.workId,True)
    assets,store_hash,content_hash,fp=facts(s,actor,w)
    r=s.get(PublishReview,body.reviewId)
    if not r or r.work!=w.id or r.actor!=actor.id: fail('REVIEW_REQUIRED','核对单不存在或不属于当前操作者',403)
    # Same review with another key returns the original committed task.
    prior=list(s.scalars(select(PublishJob).where(PublishJob.store==actor.store,PublishJob.work==w.id,PublishJob.version==body.version)))
    if r.consumed:
        matched=next((j for j in prior if j.snapshot.get('reviewId')==r.id),None)
        if matched:
            if matched.mode != body.mode: fail('MODE_CHANGED','本核对单已用于另一处理方式，请重新核对')
            s.add(PublishRequest(id=uid(),store=actor.store,actor=actor.id,key=body.key,fingerprint=request_hash(body),job=matched.id))
            return job_view(matched)
        fail('REVIEW_USED','核对单已使用')
    if r.expires<=now(): fail('REVIEW_EXPIRED','核对单已过期，请重新预览')
    if w.version!=body.version or r.version!=body.version or r.fingerprint!=fp or r.store_hash!=store_hash:
        fail('STALE_VERSION','作品或门店资料已变化，请重新预览')
    if package['fingerprint']!=fp or package['store_hash']!=store_hash: fail('STALE_VERSION','准备素材期间作品已改变')
    # Committed retries above must remain readable even after a later price change.
    check_offer(s, actor, w.data.get('offer'))
    routes=package['snapshot'].get('routes',{})
    if body.mode=='manual' and (not set(w.data['channels']) <= {'dy','wx'} or w.data.get('destinations')):
        fail('INVALID_MANUAL_CHANNELS','人工交接仅支持抖音/视频号，请清除执行端绑定后重新核对',422)
    if body.mode=='queued-local' and set(routes)!=set(w.data['channels']):fail('ROUTING_REQUIRED','队列演练需要为每个平台选择登记账号',422)
    if body.mode == 'manual' and 'dy' in w.data['channels']:
        from .distribution import reject_direct_duplicate
        reject_direct_duplicate(s, actor.store, content_hash)
    active={'queued','loading','ready','submitting','ack','check','local','manual'}
    for j in s.scalars(select(PublishJob).where(PublishJob.store==actor.store,PublishJob.fingerprint==content_hash)):
        if any(ch in j.rows and j.rows[ch]['state'] in active and
               (body.mode in ('local','manual') and j.mode==body.mode or body.mode=='queued-local' and j.rows[ch].get('accountId')==routes[ch]['accountId'])
               for ch in w.data['channels']):
            fail('DUPLICATE_CONTENT','所选平台已有同内容任务，请查看原任务')
    j=PublishJob(id=jid,store=actor.store,actor=actor.id,work=w.id,version=w.version,fingerprint=content_hash,mode=body.mode,
                 snapshot={**package['snapshot'],'reviewId':r.id},rows={ch:{'state':'local','detail':'文件快照与核对已持久保存；本地演练完成，未访问或提交到平台'} for ch in w.data['channels']},created=now())
    s.add(j);s.flush()
    if body.mode=='manual':
        j.rows={ch:{'state':'manual','detail':'已确认资料快照，等待下载资料并人工发布；平台未核验'} for ch in w.data['channels']}
    if body.mode=='queued-local':
        from .publisher_queue import enqueue
        enqueue(s,j,routes)
    _after_job_flush();r.consumed=True
    s.add(PublishRequest(id=uid(),store=actor.store,actor=actor.id,key=body.key,fingerprint=request_hash(body),job=j.id))
    s.add(Event(id=uid(),actor=actor.id,kind='publishing.confirmed',data={'job':j.id,'work':w.id,'version':w.version,'mode':body.mode}))
    return job_view(j)

def recover_interrupted():
    # Startup recovery records uncertainty; never submits or retries platform operations.
    with Session.begin() as s:
        for scope in s.scalars(select(PublishScope).order_by(PublishScope.store).with_for_update()):
            for j in s.scalars(select(PublishJob).where(PublishJob.store==scope.store)):
                if j.mode=='queued-local':continue
                rows={ch:dict(row) for ch,row in j.rows.items()};changed=False
                for row in rows.values():
                    if row['state'] in ('queued','loading','ready','submitting'):
                        row.update(state='check',detail='进程曾中断，需核实原任务；系统没有重新提交');changed=True
                if changed:j.rows=rows
    from .publisher_queue import recover_expired
    recover_expired()
