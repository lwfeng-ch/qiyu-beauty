"""Password-backed sessions using the standard-library PBKDF2 implementation."""
import hashlib
import hmac
import secrets
from datetime import timedelta
from sqlalchemy import select, delete
from app.db.models import Account, Login, Event
from app.services import booking

ITERATIONS=600_000
INVALID_LOGIN='账号或密码不正确，或暂不可登录'


def hash_password(password):
    salt=secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),salt,ITERATIONS)
    return f'pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}'


def verify_password(password,encoded):
    try:
        algorithm,iterations,salt,digest=encoded.split('$')
        if algorithm!='pbkdf2_sha256' or int(iterations)!=ITERATIONS:return False
        salt=bytes.fromhex(salt);expected=bytes.fromhex(digest)
        if len(salt)!=16 or len(expected)!=32:return False
        actual=hashlib.pbkdf2_hmac('sha256',password.encode('utf-8'),salt,ITERATIONS)
        return hmac.compare_digest(actual,expected)
    except (ValueError,TypeError):return False


DUMMY_HASH=hash_password('local-dummy-unmatched-value')


def session(s,person,kind='password',must_change=False):
    token=secrets.token_urlsafe(32);expires=booking.now()+timedelta(hours=8)
    s.add(Login(token=hashlib.sha256(token.encode()).hexdigest(),actor=person.id,
                expires=expires,kind=kind,auth_epoch=person.auth_epoch))
    return {'token':token,'expires':expires.isoformat(),'mustChangePassword':must_change}


def revoke(s,person):
    person.auth_epoch+=1
    s.execute(delete(Login).where(Login.actor==person.id))


def rejected(account):
    account.failed_attempts+=1
    if account.failed_attempts>=5:account.locked_until=booking.now()+timedelta(minutes=15)


def locked(account):
    if account.locked_until and account.locked_until>booking.now():return True
    if account.locked_until:
        account.failed_attempts=0;account.locked_until=None
    return False


def login(s,username,password):
    from app.db.models import Person
    account=s.scalar(select(Account).where(Account.username==username.strip().lower()).with_for_update())
    valid=verify_password(password,account.password_hash if account else DUMMY_HASH)
    if not account:return None
    person=s.get(Person,account.actor)
    is_locked=locked(account)
    if not valid or is_locked or not person or not person.active:
        if not is_locked:rejected(account)
        s.add(Event(id=booking.uid(),actor=account.actor,kind='auth.login_failed',data={}))
        return None
    account.failed_attempts=0;account.locked_until=None
    result=session(s,person,must_change=account.must_change_password)
    s.add(Event(id=booking.uid(),actor=person.id,kind='auth.login',data={}))
    return result


def change_password(s,actor,current_password,new_password):
    booking.lock_store(s,actor)
    person=booking.current_actor(s,actor)
    if getattr(actor,'_session_kind',None)!='password':
        booking.fail('PASSWORD_SESSION_REQUIRED','请使用独立密码登录后修改',403)
    account=s.scalar(select(Account).where(Account.actor==person.id).with_for_update())
    if not account:booking.fail('ACCOUNT_REQUIRED','尚未开通独立账号',403)
    is_locked=locked(account)
    valid=verify_password(current_password,account.password_hash)
    if not valid or is_locked:
        if not is_locked:rejected(account)
        return None
    if new_password==current_password:
        booking.fail('SAME_PASSWORD','新密码应与原密码不同',422)
    account.password_hash=hash_password(new_password);account.version+=1
    account.must_change_password=False;account.failed_attempts=0;account.locked_until=None
    account.password_changed_at=booking.now()
    revoke(s,person)
    result=session(s,person)
    s.add(Event(id=booking.uid(),actor=person.id,kind='auth.password_changed',data={}))
    return result


def logout(s,actor):
    digest=getattr(actor,'_session_digest',None)
    if digest:s.execute(delete(Login).where(Login.token==digest))
    s.add(Event(id=booking.uid(),actor=actor.id,kind='auth.logout',data={}))


def profile(s,actor):
    account=s.scalar(select(Account).where(Account.actor==actor.id))
    return {'username':account.username if account else None,
            'mustChangePassword':bool(account and account.must_change_password),
            'sessionKind':getattr(actor,'_session_kind','development')}
