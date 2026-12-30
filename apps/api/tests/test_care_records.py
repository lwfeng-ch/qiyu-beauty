from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from app.db import Session
from app.db.models import Appointment, AppointmentChange, CareRecord, Person, Event
from app.api.care_records import CareInput
from app.services import appointment_changes, care_records
from conftest import auth, q, body


def detail(client,h,aid):
    return client.get('/schedule/appointments/'+aid,headers=h).json()


def propose(client,h,aid,kind,**extra):
    return client.post('/appointments/'+aid+'/changes',headers=h,
        json={'kind':kind,'version':detail(client,h,aid)['appointmentVersion'],**extra})


def confirm(client,h,change,key=None):
    return client.post('/appointment-changes/'+change['id']+'/confirm',headers=h,
        json={'requestKey':key or uuid4().hex})


def transition(client,h,aid,kind,**extra):
    proposal=propose(client,h,aid,kind,**extra)
    assert proposal.status_code==200,proposal.text
    r=confirm(client,h,proposal.json());assert r.status_code==200,r.text
    return r.json()


def setup(client,monkeypatch,started=True):
    c=auth(client);quote=q(client,c)
    original=body(client,c,quote)
    aid=client.post('/appointments',headers=c,json=original).json()['id']
    time={'now':datetime.fromisoformat('2027-03-05T18:15:00+08:00')}
    monkeypatch.setattr('app.services.booking.now',lambda:time['now'])
    staff=auth(client,'E1');customer=auth(client);manager=auth(client,'M1')
    transition(client,staff,aid,'arrive')
    if started:transition(client,staff,aid,'start')
    return aid,staff,customer,manager,time,original


def payload(client,h,aid,**extra):
    records=client.get('/appointments/'+aid+'/care-records',headers=h).json()
    return {'appointmentVersion':detail(client,h,aid)['appointmentVersion'],
        'baseVersion':records['latestVersion'],'requestKey':uuid4().hex,
        'summary':'模拟：完成本次预约护理并记录沟通。','aftercare':'模拟：按已沟通安排护理，有问题联系门店。',
        'internalNotes':'内部模拟交接标记-不向顾客展示',**extra}


def save(client,h,aid,**extra):
    data=payload(client,h,aid,**extra)
    r=client.post('/appointments/'+aid+'/care-records',headers=h,json=data)
    assert r.status_code==200,r.text
    return r.json(),data


def test_care_flow_publishes_only_after_explicit_finish_and_keeps_same_number(client,monkeypatch):
    aid,staff,customer,manager,time,original=setup(client,monkeypatch,False)
    before=client.get('/appointments/'+aid+'/care-records',headers=customer).json()
    draft,request=save(client,staff,aid)
    assert client.get('/appointments/'+aid+'/care-records',headers=customer).json()==before
    transition(client,staff,aid,'start')
    time['now']+=timedelta(minutes=40)
    proposal=propose(client,staff,aid,'finish',careVersion=draft['revision']).json()
    assert 'internal' not in str(proposal).lower()
    assert detail(client,customer,aid)['status']=='服务中'
    result=confirm(client,staff,proposal,'finish-one')
    assert result.status_code==200,result.text
    assert result.json()['appointment']['id']==aid and result.json()['appointment']['status']=='已完成'
    assert detail(client,customer,aid)['serviceStartedAt']=='2027-03-05T18:15:00+08:00'
    assert detail(client,customer,aid)['serviceCompletedAt']=='2027-03-05T18:55:00+08:00'
    # Successful retries remain readable after the review has expired.
    time['now']+=timedelta(minutes=11)
    assert confirm(client,staff,proposal,'finish-two').json()==result.json()
    public=client.get('/appointments/'+aid+'/care-records',headers=customer).json()
    assert len(public['records'])==1 and public['records'][0]['state']=='published'
    assert public['records'][0]['revision']==public['latestVersion']==1
    assert 'internalNotes' not in str(public) and 'author' not in str(public)
    assert public['records'][0]['summary']==request['summary']
    private=client.get('/appointments/'+aid+'/care-records',headers=manager).json()
    assert [r['state'] for r in private['records']]==['published','draft']
    assert private['records'][0]['internalNotes']==request['internalNotes']
    replay=client.post('/appointments',headers=customer,json=original).json()
    assert replay['id']==aid and replay['status']=='已完成'
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Appointment))==1
        assert s.scalar(select(func.count()).select_from(CareRecord).where(CareRecord.state=='published'))==1
        assert s.get(Person,'C1').data['cards'][0]['remaining']==2


def test_finish_requires_saved_record_and_cannot_skip_service_start(client,monkeypatch):
    aid,staff,_,_,_,_=setup(client,monkeypatch,False)
    assert propose(client,staff,aid,'finish',careVersion=1).status_code==409
    transition(client,staff,aid,'start')
    response=propose(client,staff,aid,'finish')
    assert response.status_code==422 and response.json()['detail']['code']=='RECORD_REQUIRED'
    assert detail(client,staff,aid)['status']=='服务中'


@pytest.mark.parametrize('who',['C1','E2','M2','MH2'])
def test_records_write_and_service_progress_are_scoped(client,monkeypatch,who):
    aid,staff,_,_,_,_=setup(client,monkeypatch,False)
    h=auth(client,who)
    r=client.post('/appointments/'+aid+'/care-records',headers=h,json=payload(client,staff,aid))
    assert r.status_code in (403,404)
    assert client.post('/appointments/'+aid+'/changes',headers=h,json={'kind':'start','version':2}).status_code in (403,404)
    if who in ('E2','MH2'):
        assert client.get('/appointments/'+aid+'/care-records',headers=h).status_code==404


def test_draft_replay_and_revision_protect_edits(client,monkeypatch):
    aid,staff,_,_,_,_=setup(client,monkeypatch)
    draft,data=save(client,staff,aid)
    again=client.post('/appointments/'+aid+'/care-records',headers=staff,json=data)
    assert again.json()==draft
    r=client.post('/appointments/'+aid+'/care-records',headers=staff,json={**data,'summary':'different'})
    assert r.json()['detail']['code']=='KEY_REUSED'
    stale=client.post('/appointments/'+aid+'/care-records',headers=staff,json={**data,'requestKey':'new'})
    assert stale.json()['detail']['code']=='STALE_CARE_RECORD'


def test_updated_record_invalidates_finish_and_customer_still_sees_no_drafts(client,monkeypatch):
    aid,staff,customer,manager,_,_=setup(client,monkeypatch)
    first,_=save(client,staff,aid)
    proposal=propose(client,staff,aid,'finish',careVersion=first['revision']).json()
    second,_=save(client,manager,aid,summary='模拟：店长补充后的摘要')
    r=confirm(client,staff,proposal)
    assert r.json()['detail']['code']=='STALE_CARE_RECORD'
    assert detail(client,staff,aid)['status']=='服务中'
    assert client.get('/appointments/'+aid+'/care-records',headers=customer).json()['records']==[]
    assert second['revision']==2
    transition(client,staff,aid,'finish',careVersion=2)
    public=client.get('/appointments/'+aid+'/care-records',headers=customer).json()
    assert public['latestVersion']==1 and public['records'][0]['revision']==1
    assert client.get('/appointments/'+aid+'/care-records',headers=manager).json()['latestVersion']==3


def test_finish_compares_record_content_not_only_version(client,monkeypatch):
    aid,staff,_,_,_,_=setup(client,monkeypatch)
    draft,_=save(client,staff,aid)
    proposal=propose(client,staff,aid,'finish',careVersion=1).json()
    with Session.begin() as s:s.get(CareRecord,draft['id']).internal_notes='changed out of band'
    assert confirm(client,staff,proposal).json()['detail']['code']=='STALE_CARE_RECORD'


def test_complete_record_status_event_and_result_roll_back_together(client,monkeypatch):
    aid,staff,_,_,_,_=setup(client,monkeypatch)
    save(client,staff,aid)
    proposal=propose(client,staff,aid,'finish',careVersion=1).json()
    with Session() as s:actor=s.get(Person,'E1')
    with pytest.raises(RuntimeError):
        with Session.begin() as s:appointment_changes.confirm(s,actor,proposal['id'],'failure',inject_failure=True)
    with Session() as s:
        assert s.get(Appointment,aid).status=='in_service'
        assert s.get(Appointment,aid).service_completed_at is None
        assert s.scalar(select(func.count()).select_from(CareRecord))==1
        assert s.get(AppointmentChange,proposal['id']).result is None
        assert s.scalar(select(func.count()).select_from(Event).where(Event.kind=='care.published'))==0


def test_completed_record_is_read_only_but_old_save_can_replay(client,monkeypatch):
    aid,staff,_,_,_,_=setup(client,monkeypatch)
    draft,data=save(client,staff,aid)
    transition(client,staff,aid,'finish',careVersion=1)
    assert client.post('/appointments/'+aid+'/care-records',headers=staff,json=data).json()==draft
    changed={**data,'requestKey':'other','baseVersion':2}
    assert client.post('/appointments/'+aid+'/care-records',headers=staff,json=changed).status_code==409
    assert detail(client,staff,aid)['actions']==[]


def test_concurrent_record_saves_only_one_version_wins(client,monkeypatch):
    aid,staff,_,manager,_,_=setup(client,monkeypatch)
    inputs=[CareInput(**payload(client,staff,aid)),CareInput(**payload(client,manager,aid))]
    with Session() as s:actors=[s.get(Person,'E1'),s.get(Person,'M1')]
    def run(index):
        try:
            with Session.begin() as s:return care_records.save(s,actors[index],aid,inputs[index])
        except HTTPException as e:return e.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(run,range(2)))
    assert sum(isinstance(r,dict) for r in results)==1 and 409 in results


def test_concurrent_draft_edit_and_finish_do_not_publish_stale_content(client,monkeypatch):
    aid,staff,_,manager,_,_=setup(client,monkeypatch)
    save(client,staff,aid)
    proposal=propose(client,staff,aid,'finish',careVersion=1).json()
    update=CareInput(**payload(client,manager,aid,summary='模拟：并发补充'))
    with Session() as s:employee=s.get(Person,'E1');boss=s.get(Person,'M1')
    def run(index):
        try:
            with Session.begin() as s:
                return (appointment_changes.confirm(s,employee,proposal['id'],'finish') if index==0
                        else care_records.save(s,boss,aid,update))
        except HTTPException as e:return e.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(run,range(2)))
    assert sum(isinstance(r,dict) for r in results)==1 and 409 in results
    with Session() as s:
        row=s.get(Appointment,aid)
        count=s.scalar(select(func.count()).select_from(CareRecord).where(CareRecord.state=='published'))
        assert (row.status=='completed' and count==1) or (row.status=='in_service' and count==0)


def test_revocation_and_server_time_rechecked_on_finish(client,monkeypatch):
    aid,staff,_,manager,time,_=setup(client,monkeypatch)
    save(client,staff,aid)
    proposal=propose(client,manager,aid,'finish',careVersion=1).json()
    with Session.begin() as s:s.get(Person,'M1').can_book=False
    assert confirm(client,manager,proposal).status_code==403
    proposal=propose(client,staff,aid,'finish',careVersion=1).json()
    time['now']-=timedelta(minutes=1)
    assert confirm(client,staff,proposal).json()['detail']['code']=='INVALID_STATE'


def test_unknown_client_timestamps_and_blank_summary_rejected(client,monkeypatch):
    aid,staff,_,_,_,_=setup(client,monkeypatch)
    data=payload(client,staff,aid,summary='  ')
    assert client.post('/appointments/'+aid+'/care-records',headers=staff,json=data).status_code==422
    data=payload(client,staff,aid,serviceCompletedAt='2020-01-01T00:00:00+08:00')
    assert client.post('/appointments/'+aid+'/care-records',headers=staff,json=data).status_code==422


def test_start_uses_store_date_and_finish_can_close_overnight_service(client,monkeypatch):
    aid,staff,_,_,time,_=setup(client,monkeypatch,False)
    save(client,staff,aid)
    time['now']=datetime.fromisoformat('2027-03-06T00:05:00+08:00')
    assert propose(client,staff,aid,'start').status_code==409
    time['now']=datetime.fromisoformat('2027-03-05T18:20:00+08:00')
    transition(client,staff,aid,'start')
    time['now']=datetime.fromisoformat('2027-03-06T00:05:00+08:00')
    result=transition(client,staff,aid,'finish',careVersion=1)
    assert result['appointment']['serviceCompletedAt'].startswith('2027-03-06T00:05')


def test_expired_finish_review_keeps_service_open(client,monkeypatch):
    aid,staff,_,_,time,_=setup(client,monkeypatch)
    save(client,staff,aid)
    proposal=propose(client,staff,aid,'finish',careVersion=1).json()
    time['now']+=timedelta(minutes=11)
    assert confirm(client,staff,proposal).json()['detail']['code']=='EXPIRED'
    assert detail(client,staff,aid)['status']=='服务中'
