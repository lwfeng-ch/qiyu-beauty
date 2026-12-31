from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from app.db import Session
from app.db.brief_demo import seed_brief_demo
from app.db.demo import seed_demo
from app.db.models import Appointment, Person
from app.services import booking
from conftest import auth, body, q, send


def post(client, headers, url, expected=200, **data):
    result = client.post(url, headers=headers, json={'confirmed': True, **data})
    assert result.status_code == expected, result.text
    return result.json()


def reserve(client, headers, **kw):
    quote = q(client, headers, **kw)
    payload = body(client, headers, quote, uuid4().hex)
    result = client.post('/appointments', headers=headers, json=payload)
    assert result.status_code == 200, result.text
    return result.json()['id']


def test_manager_account_least_privilege_and_preview(client):
    h = auth(client,'M1')
    payload = dict(kind='create',name='接待一',role='manager',reason='试点',username='new.manager',
                   password='Synthetic-guest-000')
    url='/personnel/reviews'
    for invalid in ('beautician','customer'):
        assert client.post(url,headers=h,json={**payload,'roleCode':invalid}).status_code==422
    review = client.post(url,headers=h,json=payload).json()
    assert review['person']['roleCode']=='readonly'
    assert 'ledger.write' not in review['person']['permissions']
    result = client.post(url+'/'+review['id']+'/confirm',headers=h,json={'requestKey':'new-manager'})
    assert result.json()['person']['roleCode']=='readonly'
    with Session() as s:
        assert s.get(Person,result.json()['person']['id']).role_code=='readonly'


def test_triage_delegation_assignment_timeout_and_close(client, monkeypatch):
    with Session.begin() as s:
        s.add(Person(id='FRONT',store='H1',role='manager',role_code='front_desk',name='值班前台'))
    guest,manager,front = auth(client),auth(client,'M1'),auth(client,'FRONT')
    thread = send(client,guest,'联系店员')
    assign = '/handoffs/'+thread['id']+'/assign'
    post(client,front,assign,403,action='claim',expectedOwner=None)
    post(client,front,'/reception/staff/FRONT',403,enabled=True)
    post(client,manager,'/reception/staff/FRONT',enabled=True)
    assert 'ledger.write' not in client.get('/me',headers=front).json()['permissions']
    assert post(client,front,assign,action='claim',expectedOwner=None)['ownerId']=='FRONT'
    post(client,manager,assign,409,action='claim',expectedOwner=None)
    post(client,front,assign,action='transfer',target='M1',expectedOwner='FRONT')
    now = booking.now()+timedelta(minutes=4)
    monkeypatch.setattr(booking,'now',lambda:now)
    assert client.get('/handoffs',headers=manager).json()[0]['overdue']
    post(client,manager,assign,409,action='close',expectedOwner='M1',note='过期',version=0)
    post(client,manager,assign,action='close',expectedOwner='M1',note='已经了解需求',version=thread['version'])
    assert not client.get('/handoffs',headers=front).json()
    task = client.get('/tasks/'+thread['id'],headers=guest).json()
    assert not task['human'] and task['status']=='已完成'
    post(client,manager,'/reception/staff/FRONT',enabled=False)
    assert 'reception.reply' not in client.get('/me',headers=front).json()['permissions']


def test_campaign_report_reconciles_refund_and_limits_cross_store(client):
    seed_demo(booking.now().date())
    seed_brief_demo()
    m = auth(client,'DEMO_M1')
    c = auth(client,'DEMO_C1')
    endpoint = '/journey/campaigns'
    values = dict(name='眼周护理',channel='store',versionLabel='V1',service='DEMO_S2',costFen=8800,key='test001')
    post(client,c,endpoint,403,**values)
    row = post(client,m,endpoint,**values)
    assert post(client,m,endpoint,**values) == row
    post(client,auth(client,'DEMO_M3'),endpoint+'/'+row['id']+'/stop',403)
    reserve(client,c,customer='DEMO_C1',service='DEMO_S2',staff='DEMO_E1',
            start='2027-03-03T09:00:00+08:00',source=row['id'])
    with Session.begin() as s:
        a=s.scalar(select(Appointment).where(Appointment.data['campaignId'].as_string()==row['id']))
        a.status,a.service_started_at,a.service_completed_at='completed',a.start,a.end
        aid = a.id
    url='/settlements/'+aid
    for action,amount in [('cash',29800),('refund',2500)]:
        draft = client.post(url+'/review',headers=m,json={'action':action,'amountFen':amount,
            'priceFen':29800,'version':1,'reason':'测试核对'}).json()
        post(client,m,url+'/confirm',reviewId=draft['reviewId'],requestKey='entry-'+action)
    report = client.get(endpoint,headers=m).json()['items'][0]
    assert report['netFen']==27300 and report['new']==1 and report['arrived']==1 and report['costPerNewFen']==8800
    post(client,m,endpoint+'/'+row['id']+'/stop')
    assert client.post('/quotes',headers=c,json={'staff':'DEMO_E1','service':'DEMO_S2',
        'start':'2027-03-03T09:30:00+08:00','customer':'DEMO_C1','source':row['id']}).status_code==409


def test_exception_backfill_rebook_and_contact(client,monkeypatch):
    guest, manager = auth(client),auth(client,'M1')
    aid=reserve(client,guest,service='6')
    later=datetime.fromisoformat('2027-03-05T20:00:00+08:00')
    monkeypatch.setattr(booking,'now',lambda:later)
    guest,manager=auth(client),auth(client,'M1')
    url='/visit-desk/'+aid
    details=dict(action='backfill',version=1,reason='系统维护后补录',summary='已完成眼周护理',
                 actualStart='2027-03-05T18:30:00+08:00',actualEnd='2027-03-05T19:00:00+08:00')
    post(client,guest,url,403,**details)
    post(client,manager,url,422,**{**details,'summary':''})
    post(client,manager,url,**details)
    post(client,manager,url,409,**details)
    post(client,guest,'/journey/feedback/'+aid,rating=5,comment='满意')
    post(client,auth(client,'C2'),'/journey/feedback/'+aid,403,rating=5)
    assert client.get('/journey/mine',headers=guest).json()['items'][0]['feedback']['rating']==5
    assert client.get('/journey/feedback',headers=manager).json()[0]['appointment']==aid
    post(client,guest,'/journey/contact',choice='deny')
    assert client.get('/journey/mine',headers=guest).json()['denied']
    assert client.post('/follow-ups',headers=manager,json={'customer':'C1','kind':'care','summary':'护理回访'}).status_code==409
    post(client,guest,'/journey/contact',choice='allow')
    follow=client.post('/follow-ups',headers=manager,json={'customer':'C1','kind':'recall','summary':'复约'}).json()
    path='/follow-ups/'+follow['id']
    assert client.post(path+'/confirm',headers=manager,json={}).status_code==200
    post(client,manager,path+'/outcome',outcome='interested')
    with Session.begin() as s:
        employee=s.get(Person,'E1')
        employee.data={**employee.data,'shifts':[{'date':'2027-03-06','start':'09:00','end':'21:00'}]}
    second=reserve(client,guest,originAppointment=aid,service='6',start='2027-03-06T18:30:00+08:00')
    assert client.get('/follow-ups',headers=manager).json()[0]['nextAppointment']==second
    with Session() as s:
        assert s.get(Appointment,second).data['originAppointment']==aid


def test_expired_appointments_are_not_sales(client, monkeypatch):
    aid=reserve(client,auth(client))
    at=datetime.fromisoformat('2027-03-06T09:00:00+08:00')
    monkeypatch.setattr(booking,'now',lambda:at)
    m=auth(client,'M1')
    post(client,m,'/visit-desk/'+aid,version=1,reason='顾客未到',action='absent')
    assert client.get('/appointments',headers=m).json()[0]['status']=='未到店'
    assert not client.get('/settlements',headers=m).json()['items']



def test_card_eligibility_declines_invalid_or_ambiguous_cards(client):
    c=auth(client)
    with Session.begin() as s:
        person=s.get(Person,'C1')
        baseline=person.data['cards'][0]
    for invalid in ([{**baseline,'active':False}], [baseline,baseline], [{**baseline,'id':''}]):
        with Session.begin() as s:
            person=s.get(Person,'C1')
            person.data={**person.data,'cards':invalid}
        quote=q(client,c)
        assert quote['plannedCard'] is None and quote['extraFen']==39800


def test_inactive_role_is_not_reenabled_by_reseeding(client):
    from app.db.models import RoleMapping
    from app.services import role_mapping
    with Session.begin() as s:
        s.get(RoleMapping,'store_manager').active=False
        role_mapping.seed_defaults(s)
    assert client.get('/me',headers=auth(client,'M1')).json()['permissions']==[]
    assert client.get('/ledger/summary',headers=auth(client,'M1')).status_code==403


def test_delegate_does_not_grant_ledger_or_edit_readonly(client):
    from app.services import role_mapping
    with Session.begin() as s:
        person=s.get(Person,'M2')
        person.can_book=True
        assert 'ledger.write' not in role_mapping.permissions_for(person,s)
        person.role_code='readonly'
        person.can_book=False
    r=client.post('/store-access/M2/reviews',headers=auth(client,'M1'),
                  json={'canBook':True,'version':1,'reason':'调整'})
    assert r.status_code==403


def test_unrelated_waitlist_survives_confirmation(client):
    from app.db.models import AppointmentWaitlist
    with Session.begin() as s:
        for index, fields in enumerate([{'start_time':'09:00'}, {'staff_id':'E2'},
                {'data':{'earliest':'19:00','latest':'21:00'}},{}]):
            s.add(AppointmentWaitlist(id='wait'+str(index),store='H1',customer='C1',
                                      service_id='1',want_date='2027-03-05',**fields))
    reserve(client,auth(client))
    with Session() as s:
        results=list(s.scalars(select(AppointmentWaitlist).order_by(AppointmentWaitlist.id)))
        assert [x.status for x in results]==['waiting','waiting','waiting','matched']

