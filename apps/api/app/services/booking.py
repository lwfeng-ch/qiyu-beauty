from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
from hashlib import sha256
import json
from fastapi import HTTPException
from sqlalchemy import select, or_
from app.db.models import Store, Person, Service, Task, Quote, Review, Appointment, Receipt, Event
from app.services import scheduling_rules

def uid(): return uuid4().hex
def now(): return datetime.now(timezone.utc)
def fail(code, message, status=409): raise HTTPException(status, {'code':code,'message':message})
def current_actor(s, actor):
    expected_store,expected_role,expected_epoch=actor.store,actor.role,getattr(actor,'auth_epoch',1)
    current=s.get(Person,actor.id,populate_existing=True)
    if not current or current.store!=expected_store or current.role!=expected_role:
        fail('FORBIDDEN','当前身份范围已变化',403)
    if not current.active or current.auth_epoch!=expected_epoch:
        fail('UNAUTHORIZED','身份已失效，请重新登录',401)
    return current

def lock_store(s, actor):
    store=s.scalar(select(Store).where(Store.id==actor.store).with_for_update())
    current_actor(s,actor)
    return store

def person(s, actor, pid, booking=False):
    actor=current_actor(s,actor)
    p=s.get(Person,pid)
    if not p or p.store!=actor.store or p.role!='customer': fail('FORBIDDEN','无权访问该顾客',403)
    if actor.role=='customer' and actor.id!=pid: fail('FORBIDDEN','仅可访问本人',403)
    if actor.role=='staff': fail('FORBIDDEN','美容师仅可查看自己的日程',403)
    if booking and actor.role=='manager' and not actor.can_book: fail('FORBIDDEN','没有本店代约权限',403)
    return p

def task_owned(s, actor, tid):
    t=s.get(Task,tid)
    if not t or t.actor!=actor.id or t.store!=actor.store: fail('NOT_FOUND','任务不存在',404)
    return t

def benefits(s,actor,pid):
    p=person(s,actor,pid)
    return {'customer':p.id,'name':p.name,**p.data}

def eligible_cards(customer: Person, service_id: str, day: date):
    """Only unambiguous, usable cards may reduce a quote or be redeemed."""
    cards = [c for c in customer.data.get('cards', []) if isinstance(c,dict) and c.get('id')]
    ids = [str(c['id']) for c in cards]
    for card in cards:
        if (not customer.active or card.get('active', True) is not True
                or type(card.get('remaining')) is not int or card['remaining'] <= 0
                or str(card.get('serviceId')) != str(service_id) or ids.count(str(card['id'])) != 1):
            continue
        try:
            if date.fromisoformat(card.get('validThrough', '')) >= day:
                yield card
        except (TypeError,ValueError):
            continue


def eligible_card(customer: Person, service_id: str, day: date):
    return next(eligible_cards(customer, service_id, day), None)


def snapshot(s,actor,c,exclude_appointment=None):
    customer=person(s,actor,c['customer'],booking=True)
    svc=s.scalar(select(Service).where(Service.id==c['service']).with_for_update())
    staff=s.scalar(select(Person).where(Person.id==c['staff']).with_for_update())
    # Lock customer facts against concurrent card edits as well as all service facts.
    s.refresh(customer,with_for_update=True)
    store=s.get(Store,actor.store)
    if not svc or svc.store!=actor.store or not svc.data['active']: fail('UNAVAILABLE','项目不在售')
    if not customer.active: fail('UNAVAILABLE','顾客账号已停用')
    if not staff or not staff.active or staff.store!=actor.store or staff.role!='staff' or c['service'] not in staff.data.get('services',[]): fail('UNAVAILABLE','人员不可服务此项目')
    start=datetime.fromisoformat(c['start'])
    if start.tzinfo is None: fail('INVALID_TIME','时间必须包含时区',422)
    if start<=now(): fail('INVALID_TIME','请选择未来时间')
    local=start.astimezone(timezone(timedelta(hours=8)))
    end=local+timedelta(minutes=svc.data['minutes'])
    if local.strftime('%H:%M')<store.data['opens'] or end.strftime('%H:%M')>store.data['closes'] or end.date()!=local.date(): fail('UNAVAILABLE','不在营业时间')
    if local.minute % store.data['step']: fail('INVALID_TIME','不符合起约步长')
    errors=scheduling_rules.assignment_errors(staff,svc,local,end)
    if errors: fail('UNAVAILABLE',errors[0])
    if c.get('latestEnd') and end>datetime.fromisoformat(c['latestEnd']):
        late=int((end-datetime.fromisoformat(c['latestEnd'])).total_seconds()/60)
        fail('TOO_LATE',f'护理结束超过最晚离店时间 {late} 分钟')
    card=eligible_card(customer, svc.id, local.date()) if c.get('allowExistingCard', True) else None
    extra=0 if card else svc.data['priceFen']
    if c.get('budgetFen') is not None and extra>c['budgetFen']: fail('OVER_BUDGET',f'预计另付 {extra/100:g} 元，超预算 {(extra-c["budgetFen"])/100:g} 元')
    overlap_query=select(Appointment).where(Appointment.store==actor.store,Appointment.status!='cancelled',Appointment.start<end,Appointment.end>local)
    if exclude_appointment is not None: overlap_query=overlap_query.where(Appointment.id!=exclude_appointment)
    overlaps=list(s.scalars(overlap_query))
    if any(x.staff==staff.id or x.customer==customer.id for x in overlaps): fail('CONFLICT','指定人员或顾客已有预约，请重新查档')
    bed=next((b for b in store.data['beds'] if all(x.bed!=b for x in overlaps)),None)
    if not bed: fail('CONFLICT','床位已占用，请重新查档')
    return {'customer':customer.id,'customerName':customer.name,'service':svc.id,'serviceName':svc.data['name'],'staff':staff.id,'staffName':staff.name,'bed':bed,'start':local.isoformat(),'end':end.isoformat(),'priceFen':svc.data['priceFen'],'minutes':svc.data['minutes'],'plannedCard':card,'extraFen':extra,'conditions':c}

def quote(s,actor,c,task=None):
    lock_store(s,actor)
    data=snapshot(s,actor,c)
    q=Quote(id=uid(),actor=actor.id,store=actor.store,customer=c['customer'],task=task.id if task else None,version=task.version if task else 1,data=data,expires=now()+timedelta(minutes=15))
    s.add(q); s.flush()
    return {'id':q.id,'version':q.version,'expires':q.expires.isoformat(),**data}

def review(s,actor,qid,version):
    q=s.get(Quote,qid)
    validate(s,actor,q,version)
    r=Review(id=uid(),quote=q.id,actor=actor.id,version=version,expires=now()+timedelta(minutes=5))
    s.add(r); s.flush()
    return {'reviewId':r.id,'quote':{'id':q.id,'version':q.version,**q.data},'actor':actor.id,'store':actor.store}

def validate(s,actor,q,version):
    if not q or q.actor!=actor.id or q.store!=actor.store: fail('NOT_FOUND','方案不存在',404)
    person(s,actor,q.customer,booking=True)
    if q.expires<now(): fail('EXPIRED','方案已过期，请重新查档')
    if q.version!=version: fail('STALE','方案版本已变更')
    if q.task:
        t=task_owned(s,actor,q.task)
        if t.version!=version or t.status in ('已取消','已完成') or t.human: fail('STALE','任务已更新、取消或转人工')

def view(a,role):
    zone=timezone(timedelta(hours=8))
    d={'id':a.id,'customer':a.customer,'staff':a.staff,'start':a.start.astimezone(zone).isoformat(),'end':a.end.astimezone(zone).isoformat(),'status':{'scheduled':'待到店','arrived':'已到店','cancelled':'已取消','in_service':'服务中','completed':'已完成'}[a.status],'appointmentVersion':a.revision,'serviceName':a.data['serviceName'],'customerName':a.data['customerName']}
    if a.data.get('exceptionKind') == 'absent':
        d['status'] = '未到店'
    d['serviceStartedAt'] = a.service_started_at.astimezone(zone).isoformat() if a.service_started_at else None
    d['serviceCompletedAt'] = a.service_completed_at.astimezone(zone).isoformat() if a.service_completed_at else None
    if role!='staff': d.update(extraFen=a.data['extraFen'],actor=a.actor)
    return d

def confirm(s,actor,body,inject_failure=False):
    lock_store(s,actor)
    actor=s.scalar(select(Person).where(Person.id==actor.id).with_for_update().execution_options(populate_existing=True))
    q=s.get(Quote,body.quoteId)
    if not q or q.actor!=actor.id or q.store!=actor.store: fail('NOT_FOUND','方案不存在',404)
    person(s,actor,q.customer,booking=True)
    fingerprint=sha256(json.dumps(body.model_dump(exclude={'key'}),sort_keys=True).encode()).hexdigest()
    old=s.scalar(select(Receipt).where(Receipt.store==actor.store,Receipt.actor==actor.id,Receipt.key==body.key))
    if old:
        if old.fingerprint!=fingerprint: fail('KEY_REUSED','同一请求标识不能用于不同内容')
        return view(s.get(Appointment,old.appointment),actor.role)
    existing=s.scalar(select(Appointment).where(Appointment.quote==q.id))
    if existing: return view(existing,actor.role)
    validate(s,actor,q,body.version)
    r=s.get(Review,body.reviewId)
    if not r or r.actor!=actor.id or r.quote!=q.id or r.version!=body.version or r.expires<now(): fail('REVIEW_REQUIRED','请重新打开核对单')
    fresh=snapshot(s,actor,q.data['conditions'])
    if fresh!=q.data: fail('FACT_CHANGED','价格、权益或资源已变化，请重新查档并核对')
    a=Appointment(id='HX'+uid()[:16].upper(),quote=q.id,store=actor.store,actor=actor.id,customer=q.customer,staff=fresh['staff'],bed=fresh['bed'],start=datetime.fromisoformat(fresh['start']),end=datetime.fromisoformat(fresh['end']),data={**fresh,'source':'manager' if actor.role=='manager' else 'customer','version':q.version,'confirmedBy':actor.id,'reviewId':r.id})
    s.add(a); s.flush()
    from app.services import entry, journey
    if fresh['conditions'].get('queueId'):
        from app.services import walkins
        walkins.booked(s, actor, a, fresh['conditions']['queueId'])
    entry.resolve_waitlist(s, a)
    journey.link_visit(s, actor, a, fresh['conditions'])
    if inject_failure: raise RuntimeError('injected failure after reservation insert')
    s.add(Receipt(id=uid(),store=actor.store,actor=actor.id,key=body.key,fingerprint=fingerprint,appointment=a.id))
    s.add(Event(id=uid(),actor=actor.id,kind='confirmed',data={'appointment':a.id,'customer':q.customer,'quote':q.id,'version':q.version}))
    if q.task:
        t=s.get(Task,q.task); t.status='已完成'; t.result={'appointment':view(a,actor.role)}
    return view(a,actor.role)
