from datetime import datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4
import pytest
from fastapi import HTTPException
from sqlalchemy import select, func
from app.db import Session
from app.db.models import Appointment, Quote, Person, Event
from app.services import schedule
from conftest import auth, q, body


def create(client, headers):
    result=client.post('/appointments',headers=headers,json=body(client,headers,q(client,headers)))
    assert result.status_code==200,result.text
    return result.json()


def fixture_appointment(start, end, *, store='H1', customer='C1', staff='E1', bed='B1'):
    """Read-model boundary fixture; booking itself disallows overnight services."""
    with Session.begin() as s:
        key=uuid4().hex
        quote=Quote(id=key,actor=customer,store=store,customer=customer,task=None,
                    version=1,data={},expires=datetime.fromisoformat(end))
        s.add(quote);s.flush()
        a=Appointment(id='HX'+key[:16],quote=key,store=store,actor=customer,
            customer=customer,staff=staff,bed=bed,start=datetime.fromisoformat(start),end=datetime.fromisoformat(end),
            data={'customerName':'范围测试顾客','staffName':'范围测试美容师','serviceName':'测试护理',
                  'minutes':int((datetime.fromisoformat(end)-datetime.fromisoformat(start)).total_seconds()/60),
                  'extraFen':29800,'source':'customer','version':1,
                  'conditions':{'budgetFen':30000},'plannedCard':{'remaining':8}})
        s.add(a);s.flush()
        return a.id


def test_calendar_three_roles_same_booking_and_staff_redaction(client):
    c=auth(client);a=create(client,c)
    for who in ('M1','E1','C1'):
        h=auth(client,who)
        result=client.get('/schedule?fromDate=2027-03-05&days=1',headers=h)
        assert result.status_code==200,result.text
        data=result.json();row=data['appointments'][0]
        assert row['id']==a['id'] and row['start'][11:16]=='18:30'
        assert data['summary']=={'appointments':1,'customers':1,'serviceMinutes':60}
        detail=client.get('/schedule/appointments/'+a['id'],headers=h).json()
        assert detail['id']==a['id'] and detail['staffName']=='苏棠'
        if who=='E1':
            assert not {'extraFen','actor','source','conditions','plannedCard','version','balance'} & detail.keys()
        if who!='M1':assert data['staff']==data['beds']==[]
        if who=='C1':assert 'bed' not in detail


def test_calendar_defaults_server_clock_and_next_scoped_booking(client):
    a=create(client,auth(client))
    for who in ('M1','C1','E1'):
        data=client.get('/schedule',headers=auth(client,who)).json()
        assert data['today']==data['fromDate']=='2027-03-01'
        assert data['nextAppointmentDate']=='2027-03-05'
        assert data['appointments']==[] and data['summary']['appointments']==0
    for who in ('C2','E2','MH2'):
        data=client.get('/schedule',headers=auth(client,who)).json()
        assert data['nextAppointmentDate'] is None
        assert client.get('/schedule/appointments/'+a['id'],headers=auth(client,who)).status_code==404


def test_calendar_resources_and_totals_do_not_leak_other_store(client):
    with Session.begin() as s:s.add(Person(id='EH2',store='H2',name='苏棠',role='staff',can_book=False,data={}))
    fixture_appointment('2027-03-02T10:00:00+08:00','2027-03-02T11:00:00+08:00',store='H2',customer='CH2',staff='EH2')
    data=client.get('/schedule?fromDate=2027-03-02&days=7',headers=auth(client,'M1')).json()
    assert not data['appointments'] and data['nextAppointmentDate'] is None
    assert data['summary']['serviceMinutes']==0 and all(d['appointments']==0 for d in data['daily'])
    assert 'EH2' not in [p['id'] for p in data['staff']]
    assert client.get('/schedule?staffId=EH2',headers=auth(client,'M1')).status_code==404


def test_manager_resource_filters_apply_to_every_result(client):
    create(client,auth(client))
    h=auth(client,'M1')
    data=client.get('/schedule?fromDate=2027-03-05&days=7&staffId=E2',headers=h).json()
    assert data['appointments']==[] and data['summary']['appointments']==0
    assert data['nextAppointmentDate'] is None and all(d['serviceMinutes']==0 for d in data['daily'])
    data=client.get('/schedule?fromDate=2027-03-05&staffId=E1&bedId=B1',headers=h).json()
    assert len(data['appointments'])==1
    assert client.get('/schedule?bedId=B999',headers=h).status_code==404
    # Read-only same-store manager may view, but cannot get a booking action.
    assert client.get('/schedule',headers=auth(client,'M2')).json()['canBook'] is False


@pytest.mark.parametrize('who,query',[('E1','staffId=E1'),('E1','bedId=B1'),('C1','staffId=E2'),('C1','bedId=B1')])
def test_nonmanagers_cannot_filter_resources(client,who,query):
    assert client.get('/schedule?'+query,headers=auth(client,who)).status_code==403


@pytest.mark.parametrize('query',['days=0','days=32','fromDate=bad','fromDate=9999-12-31&days=7'])
def test_calendar_rejects_invalid_or_overflowing_range(client,query):
    assert client.get('/schedule?'+query,headers=auth(client,'M1')).status_code==422


@pytest.mark.parametrize('start,end,expected,minutes',[
    ('2027-03-04T23:00:00+08:00','2027-03-05T00:00:00+08:00',0,0),
    ('2027-03-05T00:00:00+08:00','2027-03-05T00:30:00+08:00',1,30),
    ('2027-03-06T00:00:00+08:00','2027-03-06T00:30:00+08:00',0,0),
    ('2027-03-04T23:30:00+08:00','2027-03-05T00:30:00+08:00',1,30),
])
def test_calendar_shanghai_midnight_boundaries(client,start,end,expected,minutes):
    fixture_appointment(start,end)
    data=client.get('/schedule?fromDate=2027-03-05',headers=auth(client,'M1')).json()
    assert len(data['appointments'])==expected and data['summary']['serviceMinutes']==minutes


def test_calendar_clips_daily_minutes_without_duplicate_total(client):
    fixture_appointment('2027-03-05T23:30:00+08:00','2027-03-06T00:30:00+08:00')
    data=client.get('/schedule?fromDate=2027-03-05&days=2',headers=auth(client,'E1')).json()
    assert data['summary']=={'appointments':1,'customers':1,'serviceMinutes':60}
    assert [d['serviceMinutes'] for d in data['daily']]==[30,30]
    assert [d['appointments'] for d in data['daily']]==[1,1]


@pytest.mark.parametrize('field,value',[('role','customer'),('store','H2')])
def test_calendar_rechecks_actor_after_role_or_store_change(client,field,value):
    old=SimpleNamespace(id='M1',role='manager',store='H1')
    with Session.begin() as s:setattr(s.get(Person,'M1'),field,value)
    with Session() as s,pytest.raises(HTTPException) as result:
        schedule.calendar(s,old,None,1)
    assert result.value.status_code==403


def test_calendar_reads_do_not_write_events_or_change_reservation(client):
    a=create(client,auth(client))
    with Session() as s:before=s.scalar(select(func.count()).select_from(Event))
    h=auth(client,'M1')
    for _ in range(3):
        assert client.get('/schedule?fromDate=2027-03-05',headers=h).status_code==200
        assert client.get('/schedule/appointments/'+a['id'],headers=h).status_code==200
    with Session() as s:
        assert s.scalar(select(func.count()).select_from(Event))==before
        assert s.scalar(select(func.count()).select_from(Appointment))==1
