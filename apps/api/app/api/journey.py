"""Internal customer journeys and store follow-through."""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy import select

from app.auth import identity
from app.db import Session
from app.db.models import Appointment, Person
from app.db.operations import OperationRecord
from app.services import booking, followup_ai, journey, publishing, reception, role_mapping, visit_desk

router = APIRouter(tags=['门店服务与跟进'])


class Decision(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    confirmed: StrictBool

    @field_validator('confirmed')
    @classmethod
    def approved(cls, value):
        if not value:
            raise ValueError('请明确核对本次操作')
        return value


class Campaign(Decision):
    service: str = Field(min_length=1, max_length=160)
    name: str = Field(min_length=1, max_length=60)
    channel: Literal['dy','wx','xhs','moment','store']
    costFen: int = Field(strict=True, ge=0, le=100_000_000)
    days: int = Field(default=30, ge=1, le=365)
    versionLabel: str = Field(min_length=1, max_length=60)
    key: str = Field(min_length=1, max_length=90)


class Contact(Decision):
    choice: Literal['allow','deny','service']


class Feedback(Decision):
    rating: int = Field(strict=True, ge=1, le=5)
    comment: str = Field(default='', max_length=260)


class Outcome(Decision):
    outcome: Literal['unreached','contacted','interested','declined']
    note: str = Field(default='', max_length=240)


class Delegation(Decision):
    enabled: StrictBool


class Assignment(Decision):
    action: Literal['claim','transfer','close']
    expectedOwner: str | None
    version: int | None = Field(default=None,ge=0,strict=True)
    target: str | None = Field(default=None,max_length=120)
    note: str = Field(default='',max_length=280)


class ExceptionRecord(Decision):
    action: Literal['absent','late','backfill']
    version: int = Field(strict=True,ge=1)
    reason: str = Field(min_length=1,max_length=220)
    actualStart: AwareDatetime | None = None
    actualEnd: AwareDatetime | None = None
    summary: str = Field(default='',max_length=500)
    aftercare: str = Field(default='',max_length=500)


class RecallDraft(Decision):
    note: str = Field(default='', max_length=240)


@router.get('/journey/mine')
def mine(a=Depends(identity)):
    with Session() as s:
        return journey.own_activity(s,a)


@router.post('/journey/contact')
def preferences(body: Contact, a=Depends(identity)):
    with Session.begin() as s:
        return journey.set_contact(s,a,body.choice)


@router.post('/journey/feedback/{aid}')
def feedback(aid: str, body: Feedback, a=Depends(identity)):
    with Session.begin() as s:
        return journey.feedback(s,a,aid,body)


@router.get('/journey/feedback')
def responses(a=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, a, 'retention.view')
        rows = s.execute(select(OperationRecord, Appointment, Person.name)
            .join(Appointment, Appointment.id == OperationRecord.subject)
            .join(Person, Person.id == Appointment.customer)
            .where(OperationRecord.kind == 'visit.feedback', OperationRecord.store == a.store,
                   Appointment.store == a.store, Person.store == a.store)
            .order_by(OperationRecord.created_at.desc()).limit(50))
        return [{**r.data, 'name': name, 'service': ap.data['serviceName'],
                 'appointment': ap.id, 'at': r.created_at.isoformat()} for r, ap, name in rows]


@router.post('/follow-ups/{fid}/outcome')
def outcome(fid: str, body: Outcome, a=Depends(identity)):
    with Session.begin() as s:
        return journey.followup_result(s,a,fid,body)


@router.get('/journey/campaigns')
def campaigns(a=Depends(identity)):
    with Session() as s:
        return journey.campaigns(s,a)


@router.post('/journey/campaigns')
def campaign(body: Campaign, a=Depends(identity)):
    with Session.begin() as s:
        return journey.create_campaign(s,a,body)


@router.post('/journey/campaigns/{cid}/stop')
def stop(cid: str, body: Decision, a=Depends(identity)):
    with Session.begin() as s:
        booking.lock_store(s,a)
        publishing.authorize(s,a,write=True)
        row = journey.same_store(s,a,OperationRecord,cid)
        if row.kind != 'growth.campaign':
            booking.fail('NOT_FOUND','活动不存在',404)
        if row.status != 'stopped':
            row.status='stopped'
            row.version+=1
            journey.audit(s,a,'growth.stopped',campaign=cid)
        return {'status':row.status}


@router.get('/reception/staff')
def responders(a=Depends(identity)):
    with Session() as s:
        return reception.available_responders(s,a)


@router.post('/reception/staff/{pid}')
def delegate(pid: str, body: Delegation, a=Depends(identity)):
    with Session.begin() as s:
        return reception.set_reply(s,a,pid,body)


@router.post('/handoffs/{tid}/assign')
def assign(tid: str, body: Assignment, a=Depends(identity)):
    with Session.begin() as s:
        return reception.assign(s,a,tid,body)


@router.get('/reception/sla')
def reception_sla(a=Depends(identity)):
    with Session() as s:
        return followup_ai.sla_queue(s, a)


@router.get('/retention/recall-candidates')
def recall_candidates(a=Depends(identity)):
    with Session() as s:
        return followup_ai.recall_candidates(s, a)


@router.post('/retention/recall-draft/{cid}')
def recall_draft(cid: str, body: RecallDraft, a=Depends(identity)):
    with Session.begin() as s:
        return followup_ai.draft_recall(s, a, cid, body.note)


@router.get('/visit-desk')
def overdue(a=Depends(identity)):
    with Session() as s:
        return visit_desk.queue(s,a)


@router.post('/visit-desk/{aid}')
def resolve(aid: str, body: ExceptionRecord, a=Depends(identity)):
    with Session.begin() as s:
        return visit_desk.resolve(s,a,aid,body)

