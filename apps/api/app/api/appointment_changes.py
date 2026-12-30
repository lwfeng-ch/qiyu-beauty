from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime
from sqlalchemy.exc import IntegrityError
from app.auth import identity
from app.db import Session
from app.services import appointment_changes as service, booking

router = APIRouter(tags=['预约变更'])


class ChangeInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['reschedule','cancel','arrive','start','finish']
    version: int = Field(ge=1)
    start: AwareDatetime | None = None
    staff: str | None = Field(default=None, min_length=1, max_length=80)
    reason: str = Field(default='', max_length=500)
    careVersion: int | None = Field(default=None, ge=1)


class ConfirmInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    requestKey: str = Field(min_length=1, max_length=100)


@router.post('/appointments/{aid}/changes')
def propose(aid: str, body: ChangeInput, actor=Depends(identity)):
    with Session.begin() as s:
        return service.propose(s, actor, aid, body)


@router.post('/appointment-changes/{cid}/confirm')
def confirm(cid: str, body: ConfirmInput, actor=Depends(identity)):
    try:
        with Session.begin() as s:
            return service.confirm(s, actor, cid, body.requestKey)
    except IntegrityError:
        booking.fail('CONFLICT', '预约资源已变化，请重新核对')
