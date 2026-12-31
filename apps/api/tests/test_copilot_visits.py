"""Exercise visit tools against the same appointment, waitlist and care services as the UI."""
from datetime import datetime
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.db import Session
from app.db.models import Appointment, AppointmentWaitlist, CareRecord, Message, Person, Quote, Service, Task
from app.services import care_records, copilot_visits as visits


def ask(text, actor='C1', *, previous=None, **slots):
    with Session.begin() as s:
        return visits.plan(s, s.get(Person, actor), text, slots, previous or {})


def accept(action, actor='C1', *, key=None, **edits):
    fields = {f['key']: f['value'] for f in action.get('fields', [])}
    with Session.begin() as s:
        return visits.confirm(s, s.get(Person, actor), action['kind'], action['payload'],
                              {**fields, **edits}, key or uuid4().hex)


def make_visit():
    selected = ask('周五下午两点补水')['actions'][0]
    check = accept(selected)['actions'][0]
    accept(check)
    with Session() as s:
        return s.scalar(select(Appointment.id))


def test_choose_quote_review_confirm_is_scoped_and_does_not_redeem():
    result = ask('周五下午做补水，预算100元，不办卡')
    assert len(result['actions']) == 3 and all(a['kind'] == 'visit.select' for a in result['actions'])
    assert '预计另付 0 元' in result['actions'][0]['detail']
    with Session() as s:
        assert not s.scalar(select(Quote.id))
        context = visits.context(s, s.get(Person, 'C1'))
        assert set(context) == {'today', 'services'} and '水光沁润补水护理' in context['services']
        assert not any(value in str(context) for value in ['苏棠', '林知夏', 'K1', 'remaining'])
    review = accept(result['actions'][0])['actions'][0]
    assert review['kind'] == 'visit.book' and '5 分钟' in review['detail']
    with Session() as s:
        assert s.scalar(select(Quote.id)) and not s.scalar(select(Appointment.id))
    with pytest.raises(HTTPException):
        accept(review, 'C2')
    key = uuid4().hex
    first = accept(review, key=key)
    assert accept(review, key=key) == first
    with Session() as s:
        assert len(list(s.scalars(select(Appointment)))) == 1
        assert s.get(Person, 'C1').data['cards'][0]['remaining'] == 2


def test_spoken_times_followup_and_stale_review():
    result = ask('周五六点半能到，七点二十得走，补水，预算150元，不办卡。')
    assert result['memory']['earliest'] == '18:30' and result['memory']['latest'] == '19:20'
    assert not result['actions']
    later = ask('那就七点半再走，其他不变。', previous=result['memory'])
    assert later['memory']['day'] == '2027-03-05' and later['memory']['times'] == ['18:30']
    check = ask('第一个', previous=later['memory'])['actions'][0]
    assert check['kind'] == 'visit.book'
    with Session.begin() as s:
        item = s.get(Service, '1')
        item.data = {**item.data, 'priceFen': 49800}
    with pytest.raises(HTTPException) as error:
        accept(check)
    assert error.value.detail['code'] == 'FACT_CHANGED'
    with Session() as s:
        assert not s.scalar(select(Appointment.id))


def test_slot_hints_cannot_expand_scope_or_override_explicit_price_and_date():
    answer = ask('周五补水，不用已有次卡，预算100元', day='2027-03-04', budgetFen=80000, allowExistingCard=True,
                 intent='book', customer='C2', serviceName='眼周奢润护理')
    assert answer['memory']['day'] == '2027-03-05'
    assert not answer['actions'] and '398 元' in str(answer['evidence'])
    possible = ask('预算不限', previous=answer['memory'])
    assert '不用次卡' in possible['actions'][0]['detail']
    assert possible['actions'][0]['payload']['customer'] == 'C1'
    model = ask('想给眼睛放松一下', serviceName='眼周奢润护理', day='2027-03-05',
                earliest='14:00', latest='15:00', minutes=45)
    assert model['memory']['times'] == ['14:00', '14:30']
    assert not ask('周五补水', 'CH2')['actions']
    assert not ask('周五补水', latest='25:30')['actions']


def test_fully_booked_window_allows_waitlist_only_and_rechecks():
    aid = make_visit()
    answer = ask('周五14:00-15:00补水', 'C2')
    action = answer['actions'][0]
    assert action['kind'] == 'visit.waitlist'
    with Session() as s:
        assert not s.scalar(select(AppointmentWaitlist.id))
    accept(action, 'C2')
    with Session.begin() as s:
        assert s.scalar(select(AppointmentWaitlist.customer)) == 'C2'
        s.get(Appointment, aid).status = 'cancelled'
    with pytest.raises(HTTPException) as error:
        accept(action, 'C3')
    assert error.value.detail['code'] == 'SLOT_AVAILABLE'


def test_repeat_visit_uses_only_personal_completed_service(monkeypatch):
    aid = make_visit()
    assert not ask('照旧，4月3日')['actions']
    with Session.begin() as s:
        appointment = s.get(Appointment, aid)
        appointment.status = 'completed'
        appointment.service_started_at = appointment.start
        appointment.service_completed_at = appointment.end
    monkeypatch.setattr('app.services.booking.now', lambda: datetime.fromisoformat('2027-03-06T09:00:00+08:00'))
    assert not ask('跟上次一样，4月3日', 'C2')['actions']
    action = ask('4月3日和上次一样')['actions'][0]
    assert action['payload']['originAppointment'] == aid and '14:00' in action['title']
    accept(accept(action)['actions'][0])
    with Session() as s:
        assert s.scalar(select(Appointment).where(Appointment.id != aid)).data['originAppointment'] == aid


def test_complaint_opens_only_confirmed_reception_message():
    result = ask('我要投诉，联系店员', intent='book', serviceName='眼周奢润护理')
    with Session() as s:
        assert not s.scalar(select(Task.id))
    first = accept(result['actions'][0], message='我想跟店长沟通')
    second = accept(ask('转人工')['actions'][0])
    assert first['taskId'] == second['taskId']
    with Session() as s:
        assert s.get(Task, first['taskId']).human
        assert set(s.scalars(select(Message.body))) == {'我想跟店长沟通', '转人工'}


def test_oral_care_keeps_private_notes_separate_checks_versions_and_never_publishes():
    aid = make_visit()
    assert '林知夏' in ask('我的下一单', 'E1')['answer']
    assert '林知夏' not in ask('我的下一单', 'E2')['answer']
    note = '口述：做了补水护理，建议居家清洁，内部备注下次提前备品'
    assert not ask(note, 'E1')['actions']
    with Session.begin() as s:
        s.get(Appointment, aid).status = 'arrived'
    result = ask(note, 'E1', intent='care', summary='提前备品', aftercare='用药')
    action = result['actions'][0]
    fields = {f['key']: f['value'] for f in action['fields']}
    assert fields == {'summary': '做了补水护理', 'aftercare': '居家清洁', 'internalNotes': '下次提前备品'}
    assert not result['memory']
    with Session() as s:
        assert not s.scalar(select(CareRecord.id))
    for actor in ['E2', 'C1', 'M1']:
        with pytest.raises(HTTPException):
            accept(action, actor)
    accept(action, 'E1', summary='已按沟通完成补水护理')
    with pytest.raises(HTTPException) as error:
        accept(action, 'E1')
    assert error.value.detail['code'] == 'STALE_CARE_RECORD'
    with Session() as s:
        saved = s.scalar(select(CareRecord))
        assert saved.state == 'draft' and saved.summary == '已按沟通完成补水护理'
        assert saved.internal_notes == '下次提前备品'
        assert not care_records.read(s, s.get(Person, 'C1'), aid)['records']
        assert '提前备品' not in str(visits.context(s, s.get(Person, 'E1')))
    assert not ask('口述：诊断是皮炎，请开药', 'E1')['actions']



def test_local_examples_cover_colloquial_limits_public_steps_and_private_preferences():
    result = ask('只有半小时，预算三百，帮我看看周五傍晚能约什么')
    assert result['memory']['minutes'] == 30 and result['memory']['budgetFen'] == 30000
    assert result['memory']['times'] == ['17:00', '17:30', '18:00']
    info = ask('我想先了解眼周护理的步骤和价格')
    assert not info['actions'] and '298 元' in str(info['evidence']) and '暂未公开' in str(info['evidence'])
    assert not ask('为本次服务整理护理记录，我会补充实际过程', 'E1')['actions']
    note = ask('整理服务记录：完成基础清洁和补水，顾客希望下次安排在下午。', 'E1')
    assert '完成基础清洁和补水' in note['evidence'][0]
    assert '希望' not in note['evidence'][0] and '希望' in note['evidence'][-1]



def test_remembers_only_catalog_and_prompt_state_across_turns():
    menu = ask('周五下午有哪些项目')
    assert len(menu['suggestions']) == 2 and not menu['actions']
    picked = ask('第二个', previous=menu['memory'])
    assert picked['memory']['serviceName'] == menu['suggestions'][1]
    assert picked['actions'][0]['kind'] == 'visit.select'
    prompt = ask('整理护理记录', 'E1')
    preview = ask('基础清洁和补水，建议居家清洁', 'E1', previous=prompt['memory'])
    assert '基础清洁和补水' in preview['evidence'][0]
    assert not preview['memory'] and not preview['actions']

