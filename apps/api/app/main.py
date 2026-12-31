import os,secrets,ipaddress
from contextlib import asynccontextmanager
from hashlib import sha256
from datetime import timedelta
from typing import Literal
from fastapi import FastAPI, Depends, Header, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.db import Session
from app.db.models import Account, Person, Login, Task, Message, Appointment
from app.services.booking import uid,now,fail,lock_store,quote,review,confirm,view,benefits,task_owned
from app.agents.workflow import run,resume
from app.auth import identity
from app.services.publishing import recover_interrupted,can_publish
from app.api.publishing import router as publishing_router
from app.api.publisher_queue import router as queue_router
from app.api.account_checks import router as account_check_router
from app.api.manual_publishing import router as manual_publishing_router
from app.api.schedule import router as schedule_router
from app.api.workspace import router as workspace_router
from app.api.appointment_changes import router as appointment_change_router
from app.api.care_records import router as care_record_router
from app.api.records_access import router as records_access_router
from app.api.accounts import router as accounts_router
from app.api.master_data import router as master_data_router
from app.api.ledger import router as ledger_router
from app.api.waitlist import router as waitlist_router
from app.api.customer_profile import router as customer_profile_router
from app.api.retention import router as retention_router
from app.api.marketing_content import router as marketing_router
from app.api.agent_workflow import router as agent_workflow_router
from app.api.analytics import router as analytics_router
from app.api.ai_observability import router as ai_observability_router
from app.api.growth import router as growth_router
from app.api.business_brief import router as business_brief_router
from app.api.concierge import router as concierge_router
from app.api.promo_studio import router as promo_studio_router
from app.api.draft_assist import router as draft_assist_router
from app.services import accounts as account_service, role_mapping, concierge, reception, journey
from app.api.entry import router as entry_router
from app.api.copilot import router as copilot_router
from app.api.walkins import router as walkins_router
from app.api.distribution import router as distribution_router
from app.api.channel_policy import router as channel_policy_router
from app.api.privacy_governance import router as privacy_governance_router
from app.api.settlements import router as settlements_router
from app.api.team_ops import router as team_ops_router
from app.api.frontdesk import router as frontdesk_router
from app.api.journey import router as journey_router
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

@asynccontextmanager
async def lifespan(app):
    recover_interrupted()
    yield

app=FastAPI(title='栖屿美业智能经营系统',version='0.2.0',lifespan=lifespan)
app.include_router(copilot_router)
app.include_router(entry_router)
app.include_router(walkins_router)
app.include_router(distribution_router)
app.include_router(channel_policy_router)
app.include_router(privacy_governance_router)
app.include_router(settlements_router)
app.include_router(team_ops_router)
app.include_router(frontdesk_router)
app.include_router(journey_router)
app.include_router(promo_studio_router)
app.include_router(draft_assist_router)
app.include_router(business_brief_router)
app.include_router(concierge_router)
app.include_router(publishing_router)
app.include_router(queue_router)
app.include_router(account_check_router)
app.include_router(manual_publishing_router)
app.include_router(schedule_router)
app.include_router(workspace_router)
app.include_router(appointment_change_router)
app.include_router(care_record_router)
app.include_router(records_access_router)
app.include_router(accounts_router)
app.include_router(master_data_router)
app.include_router(ledger_router)
app.include_router(waitlist_router)
app.include_router(customer_profile_router)
app.include_router(retention_router)
app.include_router(marketing_router)
app.include_router(agent_workflow_router)
app.include_router(analytics_router)
app.include_router(ai_observability_router)
app.include_router(growth_router)

@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(status_code=422,content={'detail':[{k:e[k] for k in ('type','loc','msg') if k in e} for e in exc.errors()]})

app.add_middleware(CORSMiddleware,allow_origins=['http://127.0.0.1:5173','http://localhost:5173'],allow_methods=['*'],allow_headers=['*'])


def _dev_host_allowed(host):
    if host in ('testclient',):
        return True
    try:
        ip=ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback

class Input(BaseModel): model_config=ConfigDict(extra='forbid')
class Credentials(Input): account:str; password:str
class QuoteInput(Input):
    customer:str; service:str; staff:str; start:AwareDatetime
    latestEnd:AwareDatetime|None=None
    budgetFen:int|None=Field(default=None,ge=0)
    allowExistingCard:bool=True
    source:str|None=Field(default=None,min_length=1,max_length=64,pattern=r'^[a-zA-Z0-9_-]+$')
    originAppointment:str|None=Field(default=None,min_length=1,max_length=120)
    queueId:str|None=Field(default=None,min_length=1,max_length=120)
class ReviewInput(Input): quoteId:str; version:int
class ConfirmInput(ReviewInput): reviewId:str; key:str=Field(min_length=1,max_length=100)
class MessageInput(Input): text:str=Field(min_length=1,max_length=2000); clientId:str; version:int
class VersionInput(Input): version:int

@app.get('/health')
def health(): return {'application':'qiyu','mode':os.getenv('MODEL_MODE','stub'), 'assistant':os.getenv('QIYU_COPILOT_MODE','local')}

@app.post('/dev/login')
def login(body:Credentials,request:Request):
    if os.getenv('DEV_LOGIN','false')!='true' or not _dev_host_allowed(request.client.host): fail('NOT_FOUND','入口未启用',404)
    if body.password!='qiyu-demo': fail('UNAUTHORIZED','测试密码错误',401)
    with Session.begin() as s:
        person=s.get(Person,body.account)
        if (not person or not person.active or (person.data or {}).get('selfRegistered')
                or person.id.startswith('GC-') or (person.data or {}).get('passwordOnly')):
            fail('UNAUTHORIZED','测试账号不存在或已停用',401)
        if (person.data.get('passwordOnly') is not False
                and not (person.id in ('DEMO_M1','DEMO_F1','DEMO_E1','DEMO_C1')
                         and person.data.get('sampleDataset') == 'workbench-v1')
                and s.scalar(select(Account.id).where(Account.actor==person.id))):
            fail('UNAUTHORIZED','请使用本人的账号密码登录',401)
        token=secrets.token_urlsafe(32); s.add(Login(token=sha256(token.encode()).hexdigest(),actor=body.account,expires=now()+timedelta(hours=8),kind='development',auth_epoch=person.auth_epoch))
    return {'token':token}

@app.get('/me')
def me(a=Depends(identity)):
    with Session() as s:
        code=role_mapping.role_code(a)
        spec=role_mapping.mapping(s,code) or {'permissions':[]}
        return {'id':a.id,'name':a.name,'role':a.role,'store':a.store,'canBook':a.can_book,'canManageAccess':a.can_manage_access,'canPublish':can_publish(s,a),'roleCode':code,'mappedRole':bool(a.role_code),'permissions':role_mapping.permissions_for(a,s),**account_service.profile(s,a)}

@app.get('/catalog')
def catalog(a=Depends(identity)):
    from app.db.models import Service
    with Session() as s: return [{'id':v.id,**v.data} for v in s.scalars(select(Service).where(Service.store==a.store)) if v.data['active']]

@app.get('/benefits/{pid}')
def get_benefits(pid:str,a=Depends(identity)):
    with Session() as s: return benefits(s,a,pid)

@app.post('/quotes')
def get_quote(b:QuoteInput,a=Depends(identity)):
    c=b.model_dump(mode='json',exclude_none=True)
    with Session.begin() as s:
        journey.validate_links(s,a,c)
        return quote(s,a,c)

@app.post('/reviews')
def get_review(b:ReviewInput,a=Depends(identity)):
    with Session.begin() as s:
        lock_store(s,a); return review(s,a,b.quoteId,b.version)

@app.post('/appointments')
def create_appointment(b:ConfirmInput,a=Depends(identity)):
    try:
        with Session.begin() as s: return confirm(s,a,b)
    except IntegrityError: fail('CONFLICT','档期已变化，请重新查档')

@app.get('/appointments')
def appointments(a=Depends(identity)):
    with Session() as s:
        query=select(Appointment).where(Appointment.store==a.store)
        if a.role=='customer': query=query.where(Appointment.customer==a.id)
        if a.role=='staff': query=query.where(Appointment.staff==a.id)
        return [view(x,a.role) for x in s.scalars(query.order_by(Appointment.start))]

@app.post('/conversations')
def create_task(a=Depends(identity)):
    if a.role=='staff': fail('FORBIDDEN','请使用日程入口',403)
    with Session.begin() as s:
        lock_store(s,a)
        t=Task(id=uid(),actor=a.id,store=a.store); s.add(t); s.flush(); return {'id':t.id,'version':t.version}

def task_view(t): return {'id':t.id,'version':t.version,'status':t.status,'conditions':t.conditions,'result':t.result,'human':t.human}

@app.get('/tasks')
def tasks(a=Depends(identity)):
    with Session() as s: return [task_view(t) for t in s.scalars(select(Task).where(Task.actor==a.id,Task.store==a.store))]

@app.get('/tasks/{tid}')
def task(tid:str,a=Depends(identity)):
    with Session() as s: return task_view(task_owned(s,a,tid))

@app.post('/tasks/{tid}/cancel')
def cancel(tid:str,b:VersionInput,a=Depends(identity)):
    with Session.begin() as s:
        lock_store(s,a); t=task_owned(s,a,tid)
        if t.version!=b.version or t.status=='已完成': fail('STALE','任务已更新或完成')
        t.human=False
        t.version+=1; t.status='已取消'; t.result={'message':'任务已取消'}; return task_view(t)

@app.post('/tasks/{tid}/resume')
def restore(tid:str,a=Depends(identity)):
    with Session() as s: t=task_owned(s,a,tid); v=t.version
    return resume(tid,a.id,v,auth_epoch=a.auth_epoch)

@app.get('/conversations/{tid}/messages')
def messages(tid:str,a=Depends(identity)):
    with Session() as s:
        t=s.get(Task,tid)
        if not t or t.store!=a.store or (t.actor!=a.id and not(a.role=='manager' and t.human)): fail('NOT_FOUND','会话不存在',404)
        if t.actor != a.id:
            role_mapping.require_permission(s, a, 'reception.view')
        return [{'actor':m.actor,'text':m.body,'result':m.result,'fromGuest':m.actor==t.actor} for m in s.scalars(select(Message).where(Message.task==tid))]

@app.post('/conversations/{tid}/messages')
def message(tid:str,b:MessageInput,a=Depends(identity)):
    with Session.begin() as s:
        lock_store(s,a); t=task_owned(s,a,tid)
        prior=s.scalar(select(Message).where(Message.task==tid,Message.client_id==b.clientId))
        if prior:
            if prior.body!=b.text: fail('KEY_REUSED','消息标识已被使用')
            return task_view(t)
        if t.version!=b.version or t.status in ('已取消','已完成'): fail('STALE','会话已更新，请刷新')
        t.version+=1; v=t.version
        if not t.human and concierge.HUMAN.search(b.text):
            reception.request(t)
        elif t.human and not t.result.get('waitingSince'):
            t.result = {**t.result, 'waitingSince':now().isoformat()}
        s.add(Message(id=uid(),task=tid,client_id=b.clientId,actor=a.id,body=b.text,result={}))
        if t.human:
            return task_view(t)
    result=run(tid,a.id,b.text,v,auth_epoch=a.auth_epoch)
    with Session.begin() as s:
        lock_store(s,a); t=task_owned(s,a,tid)
        if not t.human and t.version==v: t.result=result
        return task_view(t)

@app.get('/handoffs')
def handoffs(a=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s,a,'reception.view')
        rows = s.execute(select(Task, Person.name).join(Person, Person.id == Task.actor).where(
            Task.store == a.store, Person.store == a.store, Task.human.is_(True)
        ).order_by(Task.status == '人工处理中', Person.name, Task.id))
        return [{**task_view(task), 'customerName': name, **reception.status(task)} for task, name in rows]

@app.post('/handoffs/{tid}/reply')
def reply(tid:str,b:MessageInput,a=Depends(identity)):
    with Session.begin() as s:
        lock_store(s,a); role_mapping.require_permission(s,a,'reception.reply'); t=s.get(Task,tid)
        if not t or t.store!=a.store or not t.human: fail('NOT_FOUND','待人工会话不存在',404)
        prior=s.scalar(select(Message).where(Message.task==tid,Message.client_id==b.clientId))
        if prior:
            if prior.actor != a.id or prior.body != b.text:
                fail('KEY_REUSED','消息标识已使用')
            return {'message':'回复已发送'}
        if not b.text.strip():
            fail('EMPTY','请输入回复内容',422)
        reception.before_reply(s,a,t)
        s.add(Message(id=uid(),task=tid,client_id=b.clientId,actor=a.id,body=b.text,result={}))
        return {'message':'回复已发送'}
