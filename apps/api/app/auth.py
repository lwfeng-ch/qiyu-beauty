from hashlib import sha256
import os
from fastapi import Header,Request
from app.db import Session
from sqlalchemy import select
from app.db.models import Login,Person,Account
from app.services.booking import now,fail

def identity(request:Request,authorization:str=Header(default='')):
    token=authorization.removeprefix('Bearer ')
    with Session() as s:
        login=s.get(Login,sha256(token.encode()).hexdigest())
        if not login or login.expires<now(): fail('UNAUTHORIZED','请登录',401)
        p=s.get(Person,login.actor)
        if (not p or not p.active or login.auth_epoch!=p.auth_epoch
            or login.kind=='development' and os.getenv('DEV_LOGIN','false')!='true'):
            fail('UNAUTHORIZED','身份已失效，请登录',401)
        account=s.scalar(select(Account).where(Account.actor==p.id))
        if login.kind=='password' and not account:fail('UNAUTHORIZED','账号不存在',401)
        if account and account.must_change_password and request.url.path not in ('/me','/auth/me','/auth/password','/auth/logout'):
            fail('PASSWORD_CHANGE_REQUIRED','请先修改临时密码',403)
        p._session_kind=login.kind;p._session_digest=login.token
        s.expunge(p);return p
