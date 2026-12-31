from datetime import datetime,timedelta
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy import select,func
from app.db import Session
from app.db.models import Account,Person,Login,Event,PersonnelReview
from app.services import accounts,personnel,booking,publishing
from conftest import auth

INITIAL='Initial-pass-2026!'
CHANGED='Changed-pass-2026!'


def create(client,owner=None,username='staff.account'):
    owner=owner or auth(client,'M1')
    r=client.post('/personnel/reviews',headers=owner,json={'kind':'create','name':'模拟新同事','username':username,
          'role':'staff','password':INITIAL,'reason':'模拟开通'})
    assert r.status_code==200,r.text
    assert INITIAL not in r.text and 'passwordHash' not in r.text
    proposal=r.json()
    r=client.post('/personnel/reviews/'+proposal['id']+'/confirm',headers=owner,json={'requestKey':'create-'+username})
    assert r.status_code==200,r.text
    return owner,r.json()['person'],proposal


def login(client,username='staff.account',password=INITIAL):
    return client.post('/auth/login',json={'username':username,'password':password})


def headers(result):return {'Authorization':'Bearer '+result.json()['token']}


def change(client,h):
    r=client.post('/auth/password',headers=h,json={'currentPassword':INITIAL,'newPassword':CHANGED})
    assert r.status_code==200,r.text
    return headers(r)


def modify(client,owner,pid,kind,**extra):
    record=next(p for p in client.get('/personnel',headers=owner).json()['people'] if p['id']==pid)
    r=client.post('/personnel/'+pid+'/reviews',headers=owner,json={'kind':kind,'version':record['version'],'reason':'模拟调整',**extra})
    assert r.status_code==200,r.text
    r=client.post('/personnel/reviews/'+r.json()['id']+'/confirm',headers=owner,json={'requestKey':uuid4().hex})
    assert r.status_code==200,r.text
    return r.json()


def test_real_password_login_forces_change_and_revokes_all_prior_sessions(client):
    owner,p,_=create(client)
    before=login(client);assert before.status_code==200 and before.json()['mustChangePassword']
    old=headers(before)
    assert client.get('/me',headers=old).status_code==200
    assert client.get('/schedule',headers=old).json()['detail']['code']=='PASSWORD_CHANGE_REQUIRED'
    new=change(client,old)
    assert client.get('/schedule',headers=new).status_code==200
    assert client.get('/me',headers=old).status_code==401
    assert login(client,password=INITIAL).status_code==401
    assert login(client,password=CHANGED).status_code==200
    with Session() as s:
        a=s.scalar(select(Account).where(Account.actor==p['id']))
        assert INITIAL not in a.password_hash and CHANGED not in a.password_hash
        assert accounts.verify_password(CHANGED,a.password_hash)
    assert INITIAL not in client.get('/personnel',headers=owner).text


def test_password_hashes_are_salted_and_check_correctness():
    a=accounts.hash_password(INITIAL);b=accounts.hash_password(INITIAL)
    assert a!=b and accounts.verify_password(INITIAL,a) and not accounts.verify_password(CHANGED,a)
    assert not accounts.verify_password(INITIAL,'invalid')


def test_failed_attempt_lock_survives_requests_and_returns_generic_errors(client,monkeypatch):
    create(client)
    nonexistent=login(client,username='not.present',password='wrong').json()
    for _ in range(5):assert login(client,password='wrong').json()==nonexistent
    assert login(client).json()==nonexistent
    with Session() as s:
        account=s.scalar(select(Account).where(Account.username=='staff.account'))
        assert account.failed_attempts==5 and account.locked_until is not None
    monkeypatch.setattr('app.services.booking.now',lambda:datetime.fromisoformat('2027-03-01T10:16:00+08:00'))
    assert login(client).status_code==200


def test_disable_enable_and_reset_invalidate_real_and_development_sessions(client):
    owner,p,_=create(client)
    real=change(client,headers(login(client)))
    # Normal personnel accounts cannot use the demo password. Explicitly provision
    # a development fixture to verify both session types are revoked on disable.
    assert client.post('/dev/login',json={'account':p['id'],'password':'qiyu-demo'}).status_code==401
    with Session.begin() as s:
        staff=s.get(Person,p['id'])
        staff.data={**staff.data,'passwordOnly':False}
    dev=auth(client,p['id'])
    modify(client,owner,p['id'],'disable')
    assert client.get('/me',headers=real).status_code==401
    assert client.get('/me',headers=dev).status_code==401
    assert login(client,password=CHANGED).status_code==401
    assert client.post('/dev/login',json={'account':p['id'],'password':'qiyu-demo'}).status_code==401
    modify(client,owner,p['id'],'enable')
    real=headers(login(client,password=CHANGED));assert client.get('/me',headers=real).status_code==200
    modify(client,owner,p['id'],'reset',password=INITIAL)
    assert client.get('/me',headers=real).status_code==401
    assert login(client,password=CHANGED).status_code==401
    reset=login(client);assert reset.json()['mustChangePassword']
    assert client.get('/appointments',headers=headers(reset)).status_code==403


def test_logout_and_disabling_development_entry_revoke_correct_session_kind(client,monkeypatch):
    create(client);real=change(client,headers(login(client)))
    dev=auth(client,'M1')
    monkeypatch.setenv('DEV_LOGIN','false')
    assert client.get('/me',headers=dev).status_code==401
    assert client.get('/me',headers=real).status_code==200
    assert client.post('/auth/logout',headers=real,json={}).status_code==200
    assert client.get('/me',headers=real).status_code==401


@pytest.mark.parametrize('who',['M2','E1','C1','MH2'])
def test_personnel_admin_scope(client,who):
    h=auth(client,who)
    assert client.get('/personnel',headers=h).status_code==403
    assert client.post('/personnel/reviews',headers=h,json={'kind':'create','name':'测试','username':'new.person',
        'role':'staff','password':INITIAL,'reason':'测试'}).status_code==403


@pytest.mark.parametrize('target',['M1','MH2','C1'])
def test_personnel_cannot_change_self_admin_cross_store_or_customer(client,target):
    r=client.post('/personnel/'+target+'/reviews',headers=auth(client,'M1'),json={'kind':'disable','version':1,'reason':'测试'})
    assert r.status_code in (403,404)


def test_validation_does_not_echo_password_and_cannot_grant_role_capabilities(client):
    owner=auth(client,'M1')
    body={'kind':'create','name':'测试','username':'new.person','role':'staff','password':'secret-too-short','reason':'测试','can_manage_access':True}
    r=client.post('/personnel/reviews',headers=owner,json=body)
    assert r.status_code==422 and 'secret-too-short' not in r.text
    body.pop('can_manage_access');body['password']='Ab?9x'
    r=client.post('/personnel/reviews',headers=owner,json=body)
    assert r.status_code==422 and 'Ab?9x' not in r.text


def test_personnel_review_idempotency_and_failure_rollback(client):
    owner=auth(client,'M1')
    r=client.post('/personnel/reviews',headers=owner,json={'kind':'create','name':'测试','username':'parallel.staff',
        'role':'manager','password':INITIAL,'reason':'测试'}).json()
    with Session() as s:actor=s.get(Person,'M1')
    with pytest.raises(RuntimeError):
        with Session.begin() as s:personnel.confirm(s,actor,r['id'],'failed',inject_failure=True)
    with Session() as s:assert s.scalar(select(func.count()).select_from(Account))==0
    def commit(_):
        with Session.begin() as s:return personnel.confirm(s,actor,r['id'],'parallel')
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(commit,range(2)))
    assert results[0]==results[1] and not results[0]['person']['isAccessAdmin']
    with Session() as s:assert s.scalar(select(func.count()).select_from(Account))==1


def test_disabled_stale_actor_cannot_pass_booking_or_publishing_transaction_gate(client):
    owner,p,_=create(client)
    with Session() as s:stale=s.get(Person,p['id'])
    modify(client,owner,p['id'],'disable')
    with pytest.raises(HTTPException) as exc:
        with Session.begin() as s:booking.lock_store(s,stale)
    assert exc.value.status_code==401
    manager=auth(client,'M2')
    with Session() as s:stale_manager=s.get(Person,'M2')
    modify(client,owner,'M2','disable')
    with pytest.raises(HTTPException) as exc:
        with Session.begin() as s:publishing.lock_scope(s,stale_manager)
    assert exc.value.status_code==401 and client.get('/me',headers=manager).status_code==401


def test_model_return_after_session_epoch_change_cannot_write_draft(client,monkeypatch):
    h=auth(client,'M1')
    task=client.post('/conversations',headers=h,json={}).json()
    def mutate(*args):
        with Session.begin() as s:s.get(Person,'M1').auth_epoch+=1
        return {'intent':'benefits','changes':{'customerText':'林知夏'},'flags':[]}
    monkeypatch.setattr('app.agents.workflow.extract',mutate)
    r=client.post('/conversations/'+task['id']+'/messages',headers=h,json={'text':'查林知夏的权益','clientId':'epoch-test','version':0})
    assert r.status_code==401


def test_audit_is_scoped_and_does_not_return_private_payload(client):
    owner,p,_=create(client);login(client,password='wrong')
    with Session.begin() as s:
        s.add(Event(id='other-store',actor='MH2',kind='auth.login',data={'password':'private-hidden'}))
        s.add(Event(id='private-payload',actor='M1',kind='care.corrected',data={'internalNotes':'private-hidden','passwordHash':'private-hash'}))
    response=client.get('/audit-events',headers=owner)
    assert response.status_code==200,response.text
    assert 'private-hidden' not in response.text and 'private-hash' not in response.text
    assert 'other-store' not in response.text
    assert any(row['kind']=='auth.login_failed' for row in response.json()['items'])
    assert client.get('/audit-events',headers=auth(client,'M2')).status_code==403
    assert client.get('/audit-events?fromDate=2020-01-01&toDate=2027-03-01',headers=owner).status_code==422


def test_password_change_failure_is_throttled_and_committed(client,monkeypatch):
    create(client);h=headers(login(client))
    for _ in range(5):
        assert client.post('/auth/password',headers=h,json={'currentPassword':'wrong','newPassword':CHANGED}).status_code==400
    assert client.post('/auth/password',headers=h,json={'currentPassword':INITIAL,'newPassword':CHANGED}).status_code==400
    with Session() as s:
        account=s.scalar(select(Account).where(Account.username=='staff.account'))
        assert account.failed_attempts==5 and account.locked_until is not None
    monkeypatch.setattr('app.services.booking.now',lambda:datetime.fromisoformat('2027-03-01T10:16:00+08:00'))
    assert client.post('/auth/password',headers=h,json={'currentPassword':INITIAL,'newPassword':CHANGED}).status_code==200


def test_personnel_review_rechecks_version_expiry_and_owner(client,monkeypatch):
    owner,p,_=create(client)
    def proposal():
        record=next(row for row in client.get('/personnel',headers=owner).json()['people'] if row['id']==p['id'])
        return client.post('/personnel/'+p['id']+'/reviews',headers=owner,json={
            'kind':'reset','version':record['version'],'password':CHANGED,'reason':'复核'}).json()['id']
    first=proposal()
    assert client.post('/personnel/reviews/'+first+'/confirm',headers=auth(client,'M2'),json={'requestKey':'other'}).status_code==403
    modify(client,owner,p['id'],'disable')
    assert client.post('/personnel/reviews/'+first+'/confirm',headers=owner,json={'requestKey':'stale'}).status_code==409
    second=proposal()
    monkeypatch.setattr('app.services.booking.now',lambda:datetime.fromisoformat('2027-03-01T10:11:00+08:00'))
    assert client.post('/personnel/reviews/'+second+'/confirm',headers=owner,json={'requestKey':'expired'}).status_code==409


def test_inactive_service_provider_is_removed_and_quote_rejected(client):
    owner=auth(client,'M1');customer=auth(client,'C1')
    modify(client,owner,'E1','disable')
    ws=client.get('/workspace',headers=owner).json()
    assert all(row['id']!='E1' for row in ws['options']['staff'])
    result=client.post('/quotes',headers=customer,json={'customer':'C1','service':'1','staff':'E1',
        'start':'2027-03-05T18:30:00+08:00','allowExistingCard':True})
    assert result.status_code==409


def test_conversation_rechecks_session_after_identity_dependency(client):
    from app.auth import identity
    from app.main import app
    from app.db.models import Task
    with Session() as s:stale=s.get(Person,'M2')
    modify(client,auth(client,'M1'),'M2','disable')
    app.dependency_overrides[identity]=lambda:stale
    try:
        result=client.post('/conversations',json={})
        assert result.status_code==401
    finally:app.dependency_overrides.pop(identity,None)
    with Session() as s:assert s.scalar(select(func.count()).select_from(Task))==0


def test_force_password_change_covers_business_post_routes(client):
    create(client);h=headers(login(client))
    for path in ('/conversations','/quotes','/personnel/reviews','/publishing/works'):
        r=client.post(path,headers=h,json={})
        assert r.status_code==403 and r.json()['detail']['code']=='PASSWORD_CHANGE_REQUIRED'


def test_audit_publishing_categories_and_legacy_time_selection(client):
    from sqlalchemy import text
    owner=auth(client,'M1')
    with Session.begin() as s:
        for kind in ('publishing.test','account.test','executor.test','delivery.test'):
            s.add(Event(id=kind,actor='M1',kind=kind,data={}))
        s.flush()
        s.execute(text("INSERT INTO events(id,actor,kind,data,store) SELECT 'legacy','M1','confirmed','{}',store FROM people WHERE id='M1'"))
    result=client.get('/audit-events?category=publishing',headers=owner).json()
    assert {row['kind'] for row in result['items']}=={'publishing.test','account.test','executor.test','delivery.test'}
    assert all(row['id']!='legacy' for row in client.get('/audit-events',headers=owner).json()['items'])
    assert any(row['id']=='legacy' and row['time'] is None for row in client.get('/audit-events?includeUndated=true',headers=owner).json()['items'])


def test_open_account_for_existing_person_preserves_identity_and_permissions(client):
    owner=auth(client,'M1');old=auth(client,'M2')
    with Session() as s:
        p=s.get(Person,'M2');before=(p.name,p.role,p.can_book,p.can_manage_access,p.access_revision,p.data)
    r=client.post('/personnel/M2/reviews',headers=owner,json={'kind':'open','version':1,
        'username':'existing.manager','password':INITIAL,'reason':'补开已有人员账号'})
    assert r.status_code==200 and INITIAL not in r.text,r.text
    review=r.json()['id']
    result=client.post('/personnel/reviews/'+review+'/confirm',headers=owner,json={'requestKey':'open-existing'})
    assert result.status_code==200 and result.json()['person']['id']=='M2'
    assert client.get('/me',headers=old).status_code==401
    session=login(client,'existing.manager')
    assert session.status_code==200 and session.json()['mustChangePassword']
    new=change(client,headers(session))
    assert client.get('/personnel',headers=new).status_code==403
    with Session() as s:
        p=s.get(Person,'M2');assert (p.name,p.role,p.can_book,p.can_manage_access,p.access_revision,p.data)==before
    assert client.post('/personnel/reviews/'+review+'/confirm',headers=owner,json={'requestKey':'open-existing'}).json()==result.json()
    assert client.post('/personnel/M2/reviews',headers=owner,json={'kind':'open','version':3,
        'username':'another.manager','password':INITIAL,'reason':'重复'}).status_code==422


def test_competing_open_account_reviews_only_bind_one_account(client):
    owner=auth(client,'M1');reviews=[]
    for username in ('existing.first','existing.second'):
        r=client.post('/personnel/E1/reviews',headers=owner,json={'kind':'open','version':1,
            'username':username,'password':INITIAL,'reason':'模拟并发补开'})
        assert r.status_code==200,r.text
        reviews.append(r.json()['id'])
    assert client.post('/personnel/reviews/'+reviews[0]+'/confirm',headers=owner,json={'requestKey':'first'}).status_code==200
    assert client.post('/personnel/reviews/'+reviews[1]+'/confirm',headers=owner,json={'requestKey':'second'}).status_code==409
    with Session() as s:assert s.scalar(select(func.count()).select_from(Account).where(Account.actor=='E1'))==1


def test_open_existing_account_cannot_change_identity_or_escalate_scope(client):
    owner=auth(client,'M1')
    for pid in ('M1','MH2','C1'):
        r=client.post('/personnel/'+pid+'/reviews',headers=owner,json={'kind':'open','version':1,
            'username':'existing.person','password':INITIAL,'reason':'模拟边界'})
        assert r.status_code in (403,404)
    r=client.post('/personnel/M2/reviews',headers=owner,json={'kind':'open','version':1,
        'username':'existing.person','password':INITIAL,'reason':'模拟边界','role':'manager'})
    assert r.status_code==422
