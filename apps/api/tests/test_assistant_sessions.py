"""End-to-end checks for assistant actions, generation gates, history and role isolation."""
from datetime import datetime,timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.agents import salon_planner
from app.db import Session
from app.db.brief_demo import seed_brief_demo
from app.db.demo import seed_demo
from app.db.models import Appointment, Person, RoleMapping
from app.db.operations import OperationRecord
from app.db.people_demo import seed_people_demo
from app.services import booking
from conftest import auth, q, body


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv('QIYU_COPILOT_MODE','local')


def turn(client,h,text,tid=None,key=None):
    r=client.post('/copilot/turn',headers=h,json={'text':text,'threadId':tid,'requestKey':key or uuid4().hex})
    assert r.status_code==200,r.text[:240]
    return r.json()


def confirm(client,h,card,key=None,fields=None):
    return client.post('/copilot/actions/'+card['id']+'/confirm',headers=h,
                       json={'confirmed':True,'fields':fields or {},'requestKey':key or uuid4().hex})


def test_manager_mixed_plan_confirm_retry_and_scope_change(client,monkeypatch):
    seed_demo()
    seed_brief_demo()
    seed_people_demo()
    h=auth(client,'DEMO_M1')
    assert client.get('/copilot/home',headers=h).json()['mode']=='local'
    monkeypatch.setattr(salon_planner,'infer',lambda *_: {
        'intent':'manager.review','additional':['manager.promo','manager.followup'],
        'headline':'给自己一刻闲暇','caption':'忙碌过后，给自己留一点时间。'})
    text='昨天业绩如何？请安排复核，明天做眼周推广，另外看看回访。'
    r=turn(client,h,text,key='example')
    assert turn(client,h,text,key='example')==r
    assert 'payload' not in str(r['actions'])
    by_kind={a['kind']:a for a in r['actions']}
    assert {'manager.assign','manager.promo','manager.followup'}<=by_kind.keys()
    a=by_kind['manager.assign']
    assert confirm(client,auth(client,'DEMO_F1'),a).status_code==404
    assert confirm(client,h,a,fields={'store':'OTHER'}).status_code==422
    result=confirm(client,h,a,'assign')
    assert result.status_code==200,result.text
    assert confirm(client,h,a,'assign').json()==result.json()
    assert confirm(client,h,a,'repeat').status_code==409
    assert confirm(client,h,by_kind['manager.followup']).status_code==200
    with Session.begin() as s:
        owner=s.get(Person,'DEMO_M1')
        owner.data={**owner.data,'briefReadStores':[]}
    assert confirm(client,h,by_kind['manager.promo']).status_code==404
    assert client.get('/copilot/threads/'+r['threadId'],headers=h).status_code==404
    assert client.get('/copilot/threads',headers=h).json()==[]


def test_dialog_confirm_price_and_replay(client):
    h=auth(client)
    r=turn(client,h,'周五18:30到19:30预约眼周，预算300元')
    assert 'visit.select' in [a['kind'] for a in r['actions']]
    a=r['actions'][0]
    denied=client.post('/copilot/actions/'+a['id']+'/confirm',headers=h,json={'confirmed':'yes','requestKey':'bad'})
    assert denied.status_code==422
    review=confirm(client,h,a)
    assert review.status_code==200, review.text
    book=review.json()['actions'][0]
    assert book['kind']=='visit.book'
    assert client.get('/appointments',headers=h).json()==[]
    if len(r['actions'])>1:
        assert confirm(client,h,r['actions'][1]).status_code==409
    done=confirm(client,h,book,'book')
    assert done.status_code==200, done.text
    assert confirm(client,h,book,'book').json()==done.json()
    assert len(client.get('/appointments',headers=h).json())==1
    restored=client.get('/copilot/threads/'+r['threadId'],headers=h).json()
    assert restored['turns'][0]['actions'][0]['receipt']['actions'][0]['receipt']['message']==done.json()['message']


def test_new_turn_dismisses_old_and_handoff_confirm_only(client):
    h=auth(client)
    r=turn(client,h,'转人工')
    first=r['actions'][0]
    assert client.get('/tasks',headers=h).json()==[]
    replaced=turn(client,h,'我要投诉，需要转人工',r['threadId'])
    assert confirm(client,h,first).status_code==409
    a=replaced['actions'][0]
    assert client.post('/copilot/actions/'+a['id']+'/dismiss',headers=h,json={'confirmed':True}).status_code==200
    assert confirm(client,h,a).status_code==409
    assert client.get('/tasks',headers=h).json()==[]


def test_expired_card_cannot_submit(client,monkeypatch):
    h=auth(client)
    r=turn(client,h,'转人工')
    later=booking.now()+timedelta(minutes=16)
    monkeypatch.setattr(booking,'now',lambda:later)
    assert confirm(client,h,r['actions'][0]).status_code==409


def test_no_live_for_sensitive_input_or_new_customer(client,monkeypatch):
    seed_demo()
    monkeypatch.setenv('QIYU_COPILOT_MODE','live')
    monkeypatch.setenv('MODEL_NAME','test')
    monkeypatch.setenv('MODEL_API_KEY','unused')
    monkeypatch.setenv('MODEL_BASE_URL','https://integrate.api.nvidia.com/v1')
    with Session() as s:
        guest=s.get(Person,'DEMO_C1')
        for text in ('孕期能做吗','我有点刺痛','给 138 0000 0000 发消息','找店长'):
            assert salon_planner.prepare(s,guest,text,{}, {}) is None
        staff=s.get(Person,'DEMO_E1')
        draft=salon_planner.prepare(s,staff,'做了清洁。内部备注希望下次下午来',{}, {})
        assert '希望下次' not in str(draft)
        assert salon_planner.prepare(s,s.get(Person,'C1'),'查询项目',{}, {}) is None


def test_staff_history_revoked_after_reassignment(client):
    guest=auth(client)
    aid=client.post('/appointments',headers=guest,json=body(client,guest,q(client,guest))).json()['id']
    staff=auth(client,'E1')
    turn_data=turn(client,staff,'下一位是谁')
    tid=turn_data['threadId']
    assert client.get('/copilot/threads/'+tid,headers=staff).status_code==200
    with Session.begin() as s:
        s.get(Appointment,aid).staff='E2'
    assert client.get('/copilot/threads/'+tid,headers=staff).status_code==403
    with Session.begin() as s:
        s.get(RoleMapping,'beautician').active=False
    assert client.get('/copilot/home',headers=staff).status_code==403



def test_handoff_blocks_online_and_retains_ticket(client,monkeypatch):
    h=auth(client)
    first=turn(client,h,'我要投诉')
    ticket=confirm(client,h,first['actions'][0]).json()['taskId']
    def no_model(*args):
        raise AssertionError('human takeover must skip planner preparation')
    monkeypatch.setattr(salon_planner,'prepare',no_model)
    extra=turn(client,h,'说明一下刚才的具体情况。',first['threadId'])
    assert extra['mode']=='local'
    assert extra['actions'][0]['kind']=='visit.handoff'
    result=confirm(client,h,extra['actions'][0])
    assert result.json()['taskId']==ticket
    messages=client.get('/conversations/'+ticket+'/messages',headers=h).json()
    assert len(messages)==2


def test_period_followup_and_other_scoped_insights(client):
    seed_demo()
    seed_brief_demo()
    seed_people_demo()
    h=auth(client,'DEMO_M1')
    popular=turn(client,h,'近7天哪个项目最受欢迎')
    assert not popular['actions']
    follow=turn(client,h,'那本月呢？',popular['threadId'])
    assert '项目' in follow['answer']
    for query in ('各店最近一周的到店趋势','哪个渠道带来的到店最多？'):
        data=turn(client,h,query)
        assert data['tools'] and not data['actions']
    assert salon_planner.local_intents('manager','那本月呢？','manager.channel')==['manager.channel']


def test_id_private_spans_and_ad_prices(client,monkeypatch):
    from app.services.copilot_manager import _copy
    seed_demo()
    monkeypatch.setattr(salon_planner,'enabled',lambda *args: True)
    with Session() as s:
        staff=s.get(Person,'DEMO_E1')
        assert salon_planner.prepare(s,staff,'预约号HXAB12CD34EF56AB78',{}, {}) is None
        data=salon_planner.prepare(s,staff,'做了基础清洁，顾客希望下次约下午。',{}, {})
        assert data and '下次' not in data[-1]['content']
        assert _copy('今天全场半价九十九元','安全文案',60)=='安全文案'

