from typing import Literal
from fastapi import APIRouter,Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel,ConfigDict,Field,StrictBool
from sqlalchemy import select
from app.db import Session
from app.db.account_checks import AccountCheck
from app.db.publisher_queue import PublisherAccount
from app.auth import identity
from app.api.publisher_queue import token
from app.services import account_checks as c,publish_storage as storage
from app.services.publishing import authorize
from app.services.booking import fail
from app.services.publisher_queue import authenticate

router=APIRouter(prefix='/publishing',tags=['账号人工核实'])
class Input(BaseModel):model_config=ConfigDict(extra='forbid')
class Start(Input):
    version:int=Field(ge=1)
    expectedIdentity:str=Field(min_length=1,max_length=100)
    identityKind:Literal['stable_id','display_name']='stable_id'
    evidenceConsent:StrictBool
class Observation(Input):
    leaseId:str
    pageUrl:str=Field(max_length=600)
    pageTitle:str=Field(max_length=120)
    observedIdentity:str=Field(min_length=1,max_length=100)
    identityKind:Literal['stable_id','display_name']
    loggedIn:StrictBool
    evidenceConsent:StrictBool
    screenshot:str=Field(max_length=1400000)
class Confirmation(Input):
    confirmed:StrictBool
    observedIdentity:str=Field(min_length=1,max_length=100)
class Preflight(Input):version:int=Field(ge=1)

@router.get('/worker/accounts/{aid}/login-context')
def login_context(aid:str,worker=Depends(token)):
    with Session() as s:
        e=authenticate(s,worker);a=s.get(PublisherAccount,aid)
        if not a or a.store!=e.store or a.executor!=e.id or not a.enabled:fail('NOT_FOUND','该执行端不能打开此账号',404)
        return {'accountId':a.id,'channel':a.channel,'startUrl':c.PLATFORMS[a.channel]['url'],'profileKey':a.store+'-'+a.id,'verified':False}

@router.post('/accounts/{aid}/checks')
def create(aid:str,body:Start,a=Depends(identity)):
    with Session.begin() as s:return c.create(s,a,aid,body)

@router.get('/account-checks')
def checks(a=Depends(identity)):
    with Session() as s:
        authorize(s,a)
        return [c.view(item) for item in s.scalars(select(AccountCheck).where(AccountCheck.store==a.store).order_by(AccountCheck.expires.desc()))]

@router.get('/account-checks/{cid}/evidence')
def evidence(cid:str,a=Depends(identity)):
    with Session() as s:
        authorize(s,a,True);item=s.get(AccountCheck,cid)
        if not item or item.store!=a.store:fail('NOT_FOUND','核实请求不存在',404)
        if not item.evidence_path:fail('EVIDENCE_MISSING','尚无证据',404)
        path=storage.resolve(item.evidence_path)
        if not path.is_file() or storage.digest(path)!=item.observations['hash']:fail('EVIDENCE_CHANGED','核实证据缺失或改变')
    return FileResponse(path,media_type='image/png',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@router.post('/account-checks/{cid}/confirm')
def confirm(cid:str,body:Confirmation,a=Depends(identity)):
    with Session.begin() as s:return c.confirm(s,a,cid,body)

@router.post('/worker/account-checks/{cid}/claim')
def claim(cid:str,worker=Depends(token)):
    with Session.begin() as s:return c.claim(s,worker,cid)

@router.post('/worker/account-checks/{cid}/observe')
def observe(cid:str,body:Observation,worker=Depends(token)):
    return c.observe(worker,cid,body)

@router.post('/works/{wid}/preflight')
def preflight(wid:str,body:Preflight,a=Depends(identity)):
    with Session() as s:return c.preflight(s,a,wid,body.version)
