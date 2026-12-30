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
from app.db.models import Person, Login, Task, Message, Appointment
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
from app.services import accounts as account_service, role_mapping
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

@asynccontextmanager
async def lifespan(app):
    recover_interrupted()
    yield

app=FastAPI(title='栖屿美业智能经营系统',version='0.2.0',lifespan=lifespan)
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
    return ip.is_loopback or ip.is_private

class Input(BaseModel): model_config=ConfigDict(extra='forbid')
class Credentials(Input): account:str; password:str
class QuoteInput(Input):
    customer:str; service:str; staff:str; start:AwareDatetime
    latestEnd:AwareDatetime|None=None
    budgetFen:int|None=Field(default=None,ge=0)
    allowExistingCard:bool=True
class ReviewInput(Input): quoteId:str; version:int
class ConfirmInput(ReviewInput): reviewId:str; key:str=Field(min_length=1,max_length=100)
class MessageInput(Input): text:str=Field(min_length=1,max_length=2000); clientId:str; version:int
class VersionInput(Input): version:int

@app.get('/health')
def health(): return {'application':'qiyu','mode':os.getenv('MODEL_MODE','stub')}

@app.post('/dev/login')
def login(body:Credentials,request:Request):
    if os.getenv('DEV_LOGIN','false')!='true' or not _dev_host_allowed(request.client.host): fail('NOT_FOUND','入口未启用',404)
    if body.password!='qiyu-demo': fail('UNAUTHORIZED','测试密码错误',401)
    with Session.begin() as s:
        person=s.get(Person,body.account)
        if not person or not person.active: fail('UNAUTHORIZED','测试账号不存在或已停用',401)
        token=secrets.token_urlsafe(32); s.add(Login(token=sha256(token.encode()).hexdigest(),actor=body.account,expires=now()+timedelta(hours=8),kind='development',auth_epoch=person.auth_epoch))
    return {'token':token}

@app.get('/me')
def me(a=Depends(identity)):
    with Session() as s:
        code=role_mapping.role_code(a)
        spec=role_mapping.mapping(s,code) or {'permissions':[]}
        return {'id':a.id,'name':a.name,'role':a.role,'store':a.store,'canBook':a.can_book,'canManageAccess':a.can_manage_access,'canPublish':can_publish(s,a),'roleCode':code,'permissions':list(spec.get('permissions') or []),**account_service.profile(s,a)}

@app.get('/catalog')
def catalog(a=Depends(identity)):
    from app.db.models import Service
    with Session() as s: return [{'id':v.id,**v.data} for v in s.scalars(select(Service).where(Service.store==a.store)) if v.data['active']]

@app.get('/benefits/{pid}')
def get_benefits(pid:str,a=Depends(identity)):
    with Session() as s: return benefits(s,a,pid)

@app.post('/quotes')
def get_quote(b:QuoteInput,a=Depends(identity)):
    c=b.model_dump(mode='json')
    with Session.begin() as s: return quote(s,a,c)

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
        return [{'actor':m.actor,'text':m.body,'result':m.result} for m in s.scalars(select(Message).where(Message.task==tid))]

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
        if any(x in b.text for x in ('投诉','店长处理','真人','不舒服')):
            t.human=True; t.status='待人工'; t.result={'message':'已转店长，暂停自动推荐。'}
        s.add(Message(id=uid(),task=tid,client_id=b.clientId,actor=a.id,body=b.text,result={}))
    result=run(tid,a.id,b.text,v,auth_epoch=a.auth_epoch)
    with Session.begin() as s:
        lock_store(s,a); t=task_owned(s,a,tid)
        if not t.human and t.version==v: t.result=result
        return task_view(t)

@app.get('/handoffs')
def handoffs(a=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s,a,'reception.view')
        return [task_view(t) for t in s.scalars(select(Task).where(Task.store==a.store,Task.human==True))]

@app.post('/handoffs/{tid}/reply')
def reply(tid:str,b:MessageInput,a=Depends(identity)):
    with Session.begin() as s:
        lock_store(s,a); role_mapping.require_permission(s,a,'reception.reply'); t=s.get(Task,tid)
        if not t or t.store!=a.store or not t.human: fail('NOT_FOUND','待人工会话不存在',404)
        prior=s.scalar(select(Message).where(Message.task==tid,Message.client_id==b.clientId))
        if prior: return {'message':'回复已发送'}
        t.status='人工处理中'; s.add(Message(id=uid(),task=tid,client_id=b.clientId,actor=a.id,body=b.text,result={}))
        return {'message':'回复已发送'}
