from typing import Literal
from fastapi import APIRouter,Depends,Header
from fastapi.responses import FileResponse
from pydantic import BaseModel,ConfigDict,Field,StrictBool
from sqlalchemy import select
from app.auth import identity
from app.db import Session
from app.db.publisher_queue import PublisherExecutor,PublisherAccount
from app.services import publisher_queue as q,publish_storage as storage
from app.services.booking import fail

router=APIRouter(prefix='/publishing',tags=['发布执行队列'])

class Input(BaseModel):model_config=ConfigDict(extra='forbid')
class Register(Input):name:str=Field(min_length=1,max_length=60)
class ExecutorUpdate(Input):version:int=Field(ge=1);enabled:StrictBool=True
class AccountInput(Input):
    id:str|None=None
    version:int=Field(default=0,ge=0)
    channel:Literal['xhs','wx','dy']
    label:str=Field(min_length=1,max_length=80)
    executorId:str
    enabled:StrictBool=True
class Report(Input):
    leaseId:str
    version:int=Field(ge=1)
    state:Literal['local','failed']
    hashes:list[str]=Field(max_length=9)
class Resolve(Input):version:int=Field(ge=1);action:Literal['cancel','retry']

def token(authorization:str=Header(default='')):
    if not authorization.startswith('Bearer '):fail('WORKER_UNAUTHORIZED','需要执行端凭据',401)
    return authorization[7:]

@router.get('/executors')
def executors(a=Depends(identity)):
    with Session() as s:
        q.authorize(s,a)
        return [q.executor_view(e) for e in s.scalars(select(PublisherExecutor).where(PublisherExecutor.store==a.store))]

@router.post('/executors')
def register(body:Register,a=Depends(identity)):
    with Session.begin() as s:return q.register_executor(s,a,body.name)

@router.post('/executors/{eid}')
def update_executor(eid:str,body:ExecutorUpdate,a=Depends(identity)):
    with Session.begin() as s:return q.change_executor(s,a,eid,body)

@router.post('/executors/{eid}/rotate')
def rotate(eid:str,body:ExecutorUpdate,a=Depends(identity)):
    with Session.begin() as s:return q.change_executor(s,a,eid,body,True)

@router.get('/accounts')
def accounts(a=Depends(identity)):
    with Session() as s:
        q.authorize(s,a)
        return [q.account_view(account,s) for account in s.scalars(select(PublisherAccount).where(PublisherAccount.store==a.store))]

@router.post('/accounts')
def account(body:AccountInput,a=Depends(identity)):
    with Session.begin() as s:return q.save_account(s,a,body)

@router.post('/deliveries/{did}/resolve')
def resolve(did:str,body:Resolve,a=Depends(identity)):
    with Session.begin() as s:return q.resolve_delivery(s,a,did,body)

@router.post('/worker/claim')
def claim(worker_token=Depends(token)):
    with Session.begin() as s:return {'delivery':q.claim(s,worker_token)}

@router.post('/queue/reconcile')
def reconcile(a=Depends(identity)):
    with Session.begin() as s:
        q.lock_scope(s,a);q.expire_store(s,a.store)
    return {'ok':True}

@router.post('/worker/deliveries/{did}/report')
def report(did:str,body:Report,worker_token=Depends(token)):
    with Session.begin() as s:return q.report(s,worker_token,did,body)

@router.get('/worker/deliveries/{did}/assets/{aid}')
def asset(did:str,aid:str,leaseId:str,version:int,worker_token=Depends(token)):
    with Session() as s:
        d,j=q.owned_lease(s,worker_token,did,leaseId,version)
        info=next((a for a in j.snapshot['assets'] if a['id']==aid),None)
        if not info:fail('NOT_FOUND','该素材不属于当前执行项',404)
    path=storage.resolve(info['path'])
    if not path.is_file() or path.stat().st_size!=info['bytes'] or storage.digest(path)!=info['hash']:fail('ASSET_CHANGED','任务快照素材不可用')
    return FileResponse(path,media_type=info['mime'],headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
