from datetime import date
from typing import Literal
from fastapi import APIRouter,Depends,Query
from pydantic import BaseModel,ConfigDict,Field,SecretStr
from sqlalchemy.exc import IntegrityError
from app.auth import identity
from app.db import Session
from app.services import accounts,personnel,audit,booking

router=APIRouter(tags=['账号与人员'])


class Input(BaseModel):model_config=ConfigDict(extra='forbid')
class LoginInput(Input):
    username:str=Field(min_length=3,max_length=64,pattern=r'^[a-zA-Z][a-zA-Z0-9._-]{2,63}$')
    password:SecretStr=Field(min_length=1,max_length=128)
class PasswordInput(Input):
    currentPassword:SecretStr=Field(min_length=1,max_length=128)
    newPassword:SecretStr=Field(min_length=12,max_length=128)
class PersonnelInput(Input):
    kind:Literal['create','open','enable','disable','reset']
    version:int|None=Field(default=None,ge=1)
    username:str|None=Field(default=None,min_length=3,max_length=64,pattern=r'^[a-zA-Z][a-zA-Z0-9._-]{2,63}$')
    name:str|None=Field(default=None,min_length=1,max_length=60)
    role:Literal['manager','staff']|None=None
    roleCode:Literal['store_manager','front_desk','readonly','beautician']|None=None
    password:SecretStr|None=Field(default=None,min_length=12,max_length=128)
    reason:str=Field(min_length=1,max_length=300)
class ConfirmInput(Input):requestKey:str=Field(min_length=1,max_length=100)


@router.post('/auth/login')
def login(body:LoginInput):
    with Session.begin() as s:result=accounts.login(s,body.username,body.password.get_secret_value())
    # Failed-attempt updates must commit before the generic authentication error.
    if result is None:booking.fail('UNAUTHORIZED',accounts.INVALID_LOGIN,401)
    return result


@router.get('/auth/me')
def me(actor=Depends(identity)):
    with Session() as s:return accounts.profile(s,actor)


@router.post('/auth/password')
def password(body:PasswordInput,actor=Depends(identity)):
    with Session.begin() as s:result=accounts.change_password(s,actor,body.currentPassword.get_secret_value(),body.newPassword.get_secret_value())
    if result is None:booking.fail('PASSWORD_REJECTED','原密码不正确或暂不可修改',400)
    return result


@router.post('/auth/logout')
def logout(actor=Depends(identity)):
    with Session.begin() as s:accounts.logout(s,actor)
    return {'message':'已退出'}


@router.get('/personnel')
def listing(actor=Depends(identity)):
    with Session() as s:return personnel.read(s,actor)


@router.post('/personnel/reviews')
def create_review(body:PersonnelInput,actor=Depends(identity)):
    with Session.begin() as s:return personnel.propose(s,actor,None,body)


@router.post('/personnel/{pid}/reviews')
def update_review(pid:str,body:PersonnelInput,actor=Depends(identity)):
    with Session.begin() as s:return personnel.propose(s,actor,pid,body)


@router.post('/personnel/reviews/{rid}/confirm')
def confirm(rid:str,body:ConfirmInput,actor=Depends(identity)):
    try:
        with Session.begin() as s:return personnel.confirm(s,actor,rid,body.requestKey)
    except IntegrityError:booking.fail('ACCOUNT_EXISTS','账号或状态已变化，请重新核对')


@router.get('/audit-events')
def events(fromDate:date|None=None,toDate:date|None=None,category:str='',
           page:int=Query(default=1,ge=1,le=10000),pageSize:int=Query(default=25,ge=1,le=100),
           includeUndated:bool=False,actor=Depends(identity)):
    with Session() as s:return audit.read(s,actor,fromDate,toDate,category,page,pageSize,includeUndated)
