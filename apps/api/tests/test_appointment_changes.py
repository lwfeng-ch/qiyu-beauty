from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from app.db import Session
from app.db.models import Appointment, AppointmentChange, Person, Service, Event
from app.services import appointment_changes as service
from conftest import auth, q, body, send


def create(client, who='C1'):
    h=auth(client,who)
    quote=q(client,h,start='2027-03-05T18:00:00+08:00')
    b=body(client,h,quote)
    r=client.post('/appointments',headers=h,json=b)
    assert r.status_code==200,r.text
    return h,r.json()['id'],b


def propose(client,h,aid,kind='reschedule',version=1,**extra):
    args={'start':'2027-03-05T19:00:00+08:00','staff':'E1'} if kind=='reschedule' else {}
    r=client.post(f'/appointments/{aid}/changes',headers=h,json={'kind':kind,'version':version,**args,**extra})
    assert r.status_code==200,r.text
    return r.json()


def commit(client,h,change,key=None):
    return client.post('/appointment-changes/'+change['id']+'/confirm',headers=h,json={'requestKey':key or uuid4().hex})


def row(aid):
    with Session() as s:return s.get(Appointment,aid)


def test_same_number_reschedule_release_old_slot_and_no_deduction(client):
    h,aid,_=create(client)
    with Session() as s: original_cards=s.get(Person,'C1').data['cards']
    draft=propose(client,h,aid)
    assert row(aid).start.hour==10  # PostgreSQL UTC; 18:00 local still unchanged.
    r=commit(client,h,draft,'move-1');assert r.status_code==200,r.text
    result=r.json()['appointment']
    assert result['id']==aid and result['appointmentVersion']==2 and result['start'][11:16]=='19:00'
    assert commit(client,h,draft,'another-key').json()==r.json()
    q(client,h,start='2027-03-05T18:00:00+08:00')
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Appointment))==1
        assert s.get(Person,'C1').data['cards']==original_cards
        assert s.scalar(select(func.count()).select_from(Event).where(Event.kind=='appointment.reschedule'))==1
    for actor in ('M1','C1','E1'):
        data=client.get('/schedule/appointments/'+aid,headers=auth(client,actor)).json()
        assert data['id']==aid and data['appointmentVersion']==2 and data['start'][11:16]=='19:00'


def test_cancel_releases_resources_and_old_confirmation_does_not_recreate(client):
    h,aid,original=create(client)
    draft=propose(client,h,aid,'cancel')
    r=commit(client,h,draft);assert r.status_code==200,r.text
    replay=client.post('/appointments',headers=h,json=original).json()
    assert replay['id']==aid and replay['status']=='已取消'
    assert client.get('/schedule?fromDate=2027-03-05',headers=h).json()['appointments']==[]
    data=client.get('/schedule?fromDate=2027-03-05&includeCancelled=true',headers=h).json()
    assert data['appointments'][0]['status']=='已取消' and data['summary']['appointments']==0
    assert data['summary']['serviceMinutes']==0 and data['nextAppointmentDate'] is None
    second=q(client,h,start='2027-03-05T18:00:00+08:00')
    new=client.post('/appointments',headers=h,json=body(client,h,second,'new-reservation'))
    assert new.status_code==200 and new.json()['id']!=aid


@pytest.mark.parametrize('who', ['M2','E1','C2','MH2'])
def test_unauthorized_change_proposals(client,who):
    _,aid,_=create(client)
    r=client.post(f'/appointments/{aid}/changes',headers=auth(client,who),json={'kind':'cancel','version':1})
    assert r.status_code in (403,404)


def test_change_is_owned_and_rechecks_revoked_permission(client):
    _,aid,_=create(client)
    h=auth(client,'M1');draft=propose(client,h,aid,'cancel')
    assert commit(client,auth(client,'C1'),draft).status_code==404
    with Session.begin() as s:s.get(Person,'M1').can_book=False
    assert commit(client,h,draft).status_code==403
    assert row(aid).status=='scheduled'


@pytest.mark.parametrize('mutate', ['price','card','staff','conflict'])
def test_confirm_changed_facts_keeps_original_reservation(client, mutate):
    h,aid,_=create(client);draft=propose(client,h,aid)
    with Session.begin() as s:
        if mutate=='price':
            p=s.get(Service,'1');p.data={**p.data,'priceFen':99900}
        if mutate=='card':
            p=s.get(Person,'C1');p.data={**p.data,'cards':[]}
        if mutate=='staff':
            p=s.get(Person,'E1');p.data={**p.data,'shifts':[]}
    if mutate=='conflict':
        m=auth(client,'M1');other=q(client,m,customer='C2',start='2027-03-05T19:00:00+08:00')
        assert client.post('/appointments',headers=m,json=body(client,m,other)).status_code==200
    r=commit(client,h,draft)
    assert r.status_code==409,r.text
    assert row(aid).revision==1 and row(aid).start.hour==10


def test_parallel_reviews_and_idempotent_requests(client):
    h,aid,_=create(client)
    a=propose(client,h,aid,'cancel');b=propose(client,h,aid)
    with Session() as s:actor=s.get(Person,'C1')
    def action(review):
        try:
            with Session.begin() as s:return service.confirm(s,actor,review['id'],'shared-key')
        except HTTPException as exc:return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(action,[a,b]))
    assert sum(isinstance(x,dict) for x in results)==1 and 409 in results
    assert row(aid).revision==2


def test_same_review_parallel_commit_applies_once(client):
    h,aid,_=create(client);draft=propose(client,h,aid,'cancel')
    with Session() as s:actor=s.get(Person,'C1')
    def action(_):
        with Session.begin() as s:return service.confirm(s,actor,draft['id'],'once')
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(action,range(2)))
    assert results[0]==results[1] and row(aid).revision==2


def test_different_actors_with_same_revision_only_one_applies(client):
    customer,aid,_=create(client)
    manager=auth(client,'M1')
    drafts=[propose(client,customer,aid,'cancel'),propose(client,manager,aid)]
    with Session() as s:actors=[s.get(Person,'C1'),s.get(Person,'M1')]
    def action(i):
        try:
            with Session.begin() as s:return service.confirm(s,actors[i],drafts[i]['id'],str(i))
        except HTTPException as exc:return exc.detail['code']
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(action,range(2)))
    assert sum(isinstance(x,dict) for x in results)==1 and 'STALE' in results


def test_reschedule_carries_budget_and_card_choice_but_reconfirms_departure(client):
    h=auth(client)
    quote=q(client,h,start='2027-03-05T18:00:00+08:00',latestEnd='2027-03-05T19:00:00+08:00',budgetFen=15000)
    aid=client.post('/appointments',headers=h,json=body(client,h,quote)).json()['id']
    draft=propose(client,h,aid)
    assert draft['after']['end'][11:16]=='20:00' and '原绝对离店时间不沿用' in draft['notice']
    with Session() as s:
        conditions=s.get(AppointmentChange,draft['id']).data['facts']['conditions']
        assert conditions['budgetFen']==15000 and conditions['allowExistingCard']
        assert 'latestEnd' not in conditions


def test_past_appointment_cannot_be_cancelled_or_rescheduled(client,monkeypatch):
    _,aid,_=create(client)
    monkeypatch.setattr('app.services.booking.now',lambda:datetime.fromisoformat('2027-03-06T10:00:00+08:00'))
    h=auth(client,'M1')
    for kind in ('cancel','reschedule','arrive'):
        r=client.post(f'/appointments/{aid}/changes',headers=h,json={'kind':kind,'version':1})
        assert r.status_code==409


def test_expired_review_and_injected_failure_do_not_change_state(client,monkeypatch):
    h,aid,_=create(client);draft=propose(client,h,aid,'cancel')
    with Session() as s:actor=s.get(Person,'C1')
    with pytest.raises(RuntimeError):
        with Session.begin() as s:service.confirm(s,actor,draft['id'],'fail',inject_failure=True)
    assert row(aid).revision==1 and row(aid).status=='scheduled'
    with Session() as s:assert s.get(AppointmentChange,draft['id']).result is None
    monkeypatch.setattr('app.services.booking.now',lambda:datetime.fromisoformat('2027-03-01T10:11:00+08:00'))
    assert commit(client,h,draft).json()['detail']['code']=='EXPIRED'


def test_arrival_only_on_day_for_assigned_staff_or_authorized_manager(client,monkeypatch):
    h,aid,_=create(client)
    early=client.post(f'/appointments/{aid}/changes',headers=auth(client,'E1'),json={'kind':'arrive','version':1})
    assert early.status_code==409
    monkeypatch.setattr('app.services.booking.now',lambda:datetime.fromisoformat('2027-03-05T18:05:00+08:00'))
    for who in ('C1','E2','M2'):
        r=client.post(f'/appointments/{aid}/changes',headers=auth(client,who),json={'kind':'arrive','version':1})
        assert r.status_code in (403,404)
    staff=auth(client,'E1');draft=propose(client,staff,aid,'arrive')
    assert 'extraFen' not in str(draft) and 'priceFen' not in str(draft)
    result=commit(client,staff,draft);assert result.status_code==200,result.text
    assert result.json()['appointment']['status']=='已到店'
    assert 'extraFen' not in str(result.json())
    manager=auth(client,'M1')
    r=client.post(f'/appointments/{aid}/changes',headers=manager,json={'kind':'cancel','version':2})
    assert r.status_code==409


def test_graph_resume_returns_current_same_number_after_cancellation(client):
    h=auth(client)
    task=send(client,h,'周五六点半能到，七点二十得走，预算 150 元，不办卡。')
    task=send(client,h,'那就七点半再走，其他不变。',task)
    quote=task['result']['quote']
    appointment=client.post('/appointments',headers=h,json=body(client,h,quote)).json()
    draft=propose(client,h,appointment['id'],'cancel');assert commit(client,h,draft).status_code==200
    for _ in range(2):
        result=client.post('/tasks/'+task['id']+'/resume',headers=h).json()
        assert result['appointment']['id']==appointment['id'] and result['appointment']['status']=='已取消'
    with Session() as s:assert s.scalar(select(func.count()).select_from(Appointment))==1
