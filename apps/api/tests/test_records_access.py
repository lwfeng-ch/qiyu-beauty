from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from app.db import Session
from app.db.models import Person, CareRecord, CareCorrectionReview, AccessReview, Event, Store
from app.db.demo import seed_demo
from app.db.access_demo import bootstrap
from app.services import care_corrections, store_access
from conftest import auth, q, body
from test_care_records import setup, save, transition, detail


def completed(client,monkeypatch):
    args=setup(client,monkeypatch)
    aid,staff,_,_,_,_=args
    save(client,staff,aid)
    transition(client,staff,aid,'finish',careVersion=1)
    return args


def correction(client,h,aid,**overrides):
    data={'appointmentVersion':4,'baseVersion':2,'summary':'模拟更正后的服务摘要',
          'aftercare':'更正后的模拟提醒','internalNotes':'更正的内部备注','reason':'内部更正原因',**overrides}
    return client.post('/appointments/'+aid+'/care-corrections',headers=h,json=data)


def commit_correction(client,h,review,key='correct-once'):
    return client.post('/care-corrections/'+review['id']+'/confirm',headers=h,json={'requestKey':key})


def test_correction_preserves_original_and_public_versions(client,monkeypatch):
    aid,staff,customer,_,_,_=completed(client,monkeypatch)
    proposal=correction(client,staff,aid);assert proposal.status_code==200,proposal.text
    with Session() as s:assert s.scalar(select(func.count()).select_from(CareRecord))==2
    result=commit_correction(client,staff,proposal.json());assert result.status_code==200,result.text
    assert commit_correction(client,staff,proposal.json(),'different-key').json()==result.json()
    private=client.get('/appointments/'+aid+'/care-records',headers=staff).json()
    assert private['latestVersion']==3 and private['records'][0]['correctionReason']=='内部更正原因'
    assert private['records'][0]['supersedes']==private['records'][1]['id']
    public=client.get('/appointments/'+aid+'/care-records',headers=customer).json()
    assert [r['revision'] for r in public['records']]==[2,1]
    assert len(public['records'])==2 and 'correctionReason' not in str(public) and 'internalNotes' not in str(public)
    assert public['records'][0]['summary']=='模拟更正后的服务摘要'
    assert public['records'][1]['summary'].startswith('模拟：完成')
    assert detail(client,staff,aid)['appointmentVersion']==4


@pytest.mark.parametrize('who',['C1','C2','E2','M2','MH2'])
def test_correction_unauthorized(client,monkeypatch,who):
    aid,_,_,_,_,_=completed(client,monkeypatch)
    assert correction(client,auth(client,who),aid).status_code in (403,404)


def test_correction_requires_reason_and_published_completed_record(client,monkeypatch):
    aid,staff,_,_,_,_=setup(client,monkeypatch)
    assert correction(client,staff,aid).status_code==409
    save(client,staff,aid);transition(client,staff,aid,'finish',careVersion=1)
    assert correction(client,staff,aid,reason='  ').status_code==422
    assert correction(client,staff,aid,baseVersion=1).status_code==409


def test_correction_concurrency_and_failure_rollback(client,monkeypatch):
    aid,staff,_,_,_,_=completed(client,monkeypatch)
    a=correction(client,staff,aid).json();b=correction(client,staff,aid,summary='另一份更正').json()
    with Session() as s:actor=s.get(Person,'E1')
    with pytest.raises(RuntimeError):
        with Session.begin() as s:care_corrections.confirm(s,actor,a['id'],'fault',inject_failure=True)
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(CareRecord))==2
        assert s.get(CareCorrectionReview,a['id']).result is None
    def run(draft):
        try:
            with Session.begin() as s:return care_corrections.confirm(s,actor,draft['id'],draft['id'])
        except HTTPException as e:return e.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(run,[a,b]))
    assert sum(isinstance(r,dict) for r in results)==1 and 409 in results


def test_correction_expiry_content_change_and_revocation(client,monkeypatch):
    aid,staff,_,manager,time,_=completed(client,monkeypatch)
    proposal=correction(client,manager,aid).json()
    with Session.begin() as s:s.get(Person,'M1').can_book=False
    assert commit_correction(client,manager,proposal).status_code==403
    proposal=correction(client,staff,aid).json()
    time['now']+=timedelta(minutes=11)
    assert commit_correction(client,staff,proposal).json()['detail']['code']=='EXPIRED'
    proposal=correction(client,staff,aid).json()
    with Session.begin() as s:
        latest=s.scalar(select(CareRecord).where(CareRecord.state=='published'));latest.summary='并发外部修改'
    assert commit_correction(client,staff,proposal).json()['detail']['code']=='STALE_CARE_RECORD'


def access_review(client,h,who='M2',version=1,allowed=True,**extra):
    return client.post('/store-access/'+who+'/reviews',headers=h,json={'version':version,'canBook':allowed,'reason':'模拟授权调整',**extra})


def access_commit(client,h,proposal,key='access-once'):
    return client.post('/store-access/reviews/'+proposal['id']+'/confirm',headers=h,json={'requestKey':key})


def test_access_grant_revoke_and_pending_booking_uses_latest_permission(client):
    owner=auth(client,'M1');manager=auth(client,'M2')
    proposed=access_review(client,owner);assert proposed.status_code==200,proposed.text
    with Session() as s:assert not s.get(Person,'M2').can_book
    result=access_commit(client,owner,proposed.json());assert result.status_code==200,result.text
    assert access_commit(client,owner,proposed.json(),'another-key').json()==result.json()
    quote=q(client,manager);request=body(client,manager,quote)
    revoke=access_review(client,owner,version=2,allowed=False).json()
    assert access_commit(client,owner,revoke,'revoke').status_code==200
    assert client.post('/appointments',headers=manager,json=request).status_code==403
    with Session() as s:
        assert not s.get(Person,'M2').can_manage_access
        assert s.get(Person,'M2').access_revision==3


@pytest.mark.parametrize('who',['M2','C1','E1','MH2'])
def test_non_admin_cannot_grant_permissions(client,who):
    assert access_review(client,auth(client,who)).status_code in (403,404)


@pytest.mark.parametrize('target',['M1','MH2','C1','E1'])
def test_admin_cannot_modify_self_cross_store_or_non_manager(client,target):
    assert access_review(client,auth(client,'M1'),who=target).status_code in (403,404)


def test_admin_targets_and_injected_permission_fields_rejected(client):
    owner=auth(client,'M1')
    with Session.begin() as s:s.get(Person,'M2').can_manage_access=True
    assert access_review(client,owner).status_code==403
    assert access_review(client,owner,can_manage_access=True).status_code==422


def test_access_rechecks_owner_expiry_and_rolls_back_failures(client,monkeypatch):
    owner=auth(client,'M1');proposal=access_review(client,owner).json()
    with Session() as s:actor=s.get(Person,'M1')
    with pytest.raises(RuntimeError):
        with Session.begin() as s:store_access.confirm(s,actor,proposal['id'],'fault',inject_failure=True)
    with Session() as s:assert not s.get(Person,'M2').can_book and s.get(AccessReview,proposal['id']).result is None
    with Session.begin() as s:s.get(Person,'M1').can_manage_access=False
    assert access_commit(client,owner,proposal).status_code==403
    with Session.begin() as s:s.get(Person,'M1').can_manage_access=True
    monkeypatch.setattr('app.services.booking.now',lambda:__import__('datetime').datetime.fromisoformat('2027-03-01T10:11:00+08:00'))
    assert access_commit(client,owner,proposal).json()['detail']['code']=='EXPIRED'


def test_access_conflicting_reviews_and_non_admin_listing(client):
    owner=auth(client,'M1')
    proposals=[access_review(client,owner).json(),access_review(client,owner).json()]
    with Session() as s:actor=s.get(Person,'M1')
    def run(draft):
        try:
            with Session.begin() as s:return store_access.confirm(s,actor,draft['id'],draft['id'])
        except HTTPException as e:return e.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(run,proposals))
    assert sum(isinstance(r,dict) for r in results)==1 and 409 in results
    listing=client.get('/store-access',headers=auth(client,'M2')).json()
    assert not listing['canManage'] and [p['id'] for p in listing['people']]==['M2']


def test_demo_admin_bootstrap_is_explicit_and_does_not_restore_revocation():
    seed_demo();assert bootstrap() and not bootstrap()
    with Session.begin() as s:s.get(Person,'DEMO_M1').can_manage_access=False
    assert not bootstrap()
    with Session() as s:assert not s.get(Person,'DEMO_M1').can_manage_access


def test_service_history_roles_ranges_query_and_pagination(client):
    seed_demo()
    for who,count in [('DEMO_M1',42),('DEMO_C1',14),('DEMO_E1',14)]:
        h=auth(client,who)
        response=client.get('/service-history?fromDate=2027-03-01&toDate=2027-03-07&pageSize=2',headers=h)
        assert response.status_code==200,response.text
        data=response.json();assert data['total']==count and len(data['items'])==2
        assert 'internalNotes' not in response.text
        if who=='DEMO_E1':assert 'extraFen' not in response.text and 'actor' not in response.text
    h=auth(client,'DEMO_M1')
    response=client.get('/service-history?query=林知夏&fromDate=2027-03-01&toDate=2027-03-07',headers=h)
    assert response.status_code==200,response.text
    assert response.json()['total']==14
    assert client.get('/service-history?query=%25',headers=h).json()['total']==0
    assert client.get('/service-history?fromDate=2020-01-01&toDate=2027-03-07',headers=h).status_code==422
    assert client.get('/service-history?pageSize=51',headers=h).status_code==422
    assert client.get('/service-history?toDate=0001-01-01',headers=h).status_code==422
    assert client.get('/service-history?toDate=9999-12-31',headers=h).status_code==422
    assert client.get('/service-history',headers=auth(client,'M1')).json()['total']==0


def test_history_summary_never_falls_back_to_private_draft(client,monkeypatch):
    aid,staff,customer,_,_,_=completed(client,monkeypatch)
    with Session.begin() as s:
        s.query(CareRecord).filter(CareRecord.state=='published').delete()
    for h in (staff,customer):
        data=client.get('/service-history',headers=h).json()
        assert data['items'][0]['id']==aid and data['items'][0]['careSummary'] is None
