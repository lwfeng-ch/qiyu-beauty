from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from app.auth import identity
from app.db import Session
from app.services import retention as retention_service

router = APIRouter(tags=['客户经营与留存'])


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')


class PrefsInput(Input):
    allowMarketing: bool | None = None
    denied: bool | None = None
    manualTakeover: bool | None = None
    note: str | None = Field(default=None, max_length=300)


class FollowUpInput(Input):
    customer: str = Field(min_length=1, max_length=64)
    kind: Literal['care', 'recall', 'manual'] = 'manual'
    dueDate: str | None = Field(default=None, min_length=10, max_length=10)
    summary: str = Field(min_length=1, max_length=500)
    note: str | None = Field(default=None, max_length=300)
    requestKey: str | None = Field(default=None, max_length=128)


class ActionInput(Input):
    note: str | None = Field(default=None, max_length=300)
    requestKey: str | None = Field(default=None, max_length=128)


@router.post('/customers/{cid}/contact-prefs')
def update_prefs(cid: str, body: PrefsInput, actor=Depends(identity)):
    with Session.begin() as s:
        return retention_service.update_prefs(s, actor, cid, body.model_dump())


@router.get('/follow-ups')
def follow_ups(status: str | None = None, customer: str | None = None, actor=Depends(identity)):
    with Session() as s:
        return retention_service.list_followups(s, actor, status, customer)


@router.post('/follow-ups')
def create_follow_up(body: FollowUpInput, actor=Depends(identity)):
    with Session.begin() as s:
        return retention_service.create_followup(s, actor, body.model_dump())


@router.post('/follow-ups/{fid}/confirm')
def confirm_follow_up(fid: str, body: ActionInput | None = None, actor=Depends(identity)):
    with Session.begin() as s:
        return retention_service.confirm_followup(s, actor, fid, (body or ActionInput()).model_dump())


@router.post('/follow-ups/{fid}/cancel')
def cancel_follow_up(fid: str, body: ActionInput | None = None, actor=Depends(identity)):
    with Session.begin() as s:
        return retention_service.cancel_followup(s, actor, fid, (body or ActionInput()).model_dump())


@router.get('/retention/risks')
def retention_risks(actor=Depends(identity)):
    with Session() as s:
        return retention_service.risks(s, actor)


@router.get('/retention/suggestions')
def retention_suggestions(actor=Depends(identity)):
    with Session() as s:
        return retention_service.suggestions(s, actor)
