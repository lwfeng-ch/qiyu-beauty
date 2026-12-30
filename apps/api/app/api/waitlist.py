from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from app.auth import identity
from app.db import Session
from app.services import waitlist as waitlist_service

router = APIRouter(prefix='/waitlist', tags=['候补'])


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')


class WaitlistInput(Input):
    customer: str = Field(min_length=1, max_length=64)
    serviceId: str = Field(min_length=1, max_length=64)
    staffId: str | None = Field(default=None, max_length=64)
    wantDate: str = Field(min_length=10, max_length=10)
    startTime: str | None = Field(default=None, max_length=5)
    note: str | None = Field(default=None, max_length=300)
    requestKey: str | None = Field(default=None, max_length=128)


class CancelInput(Input):
    requestKey: str | None = Field(default=None, max_length=128)
    note: str | None = Field(default=None, max_length=200)


@router.get('')
def list_waitlist(status: str | None = None, actor=Depends(identity)):
    with Session() as s:
        return waitlist_service.list_waitlist(s, actor, status)


@router.post('')
def create_waitlist(body: WaitlistInput, actor=Depends(identity)):
    with Session.begin() as s:
        return waitlist_service.create(s, actor, body.model_dump())


@router.get('/matches')
def waitlist_matches(date: str, serviceId: str | None = None, actor=Depends(identity)):
    with Session() as s:
        return waitlist_service.matches(s, actor, date, serviceId)


@router.post('/{wid}/cancel')
def cancel_waitlist(wid: str, body: CancelInput | None = None, actor=Depends(identity)):
    with Session.begin() as s:
        return waitlist_service.cancel(s, actor, wid, (body or CancelInput()).model_dump())
