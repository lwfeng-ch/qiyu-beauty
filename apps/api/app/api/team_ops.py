"""Internal team operations. Every mutation requires an explicit confirmation."""
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from app.auth import identity
from app.db import Session
from app.services import team_ops

router = APIRouter(prefix='/team-ops', tags=['团队与连锁协作'])
Identifier = Annotated[str, Field(min_length=1, max_length=96)]
Hour = Annotated[str, Field(pattern=r'^([01]\d|2[0-3]):[0-5]\d$')]
Remark = Annotated[str, Field(min_length=1, max_length=160)]


class Confirmed(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    confirmed: StrictBool

    @field_validator('confirmed')
    @classmethod
    def confirm(cls, value):
        if not value:
            raise ValueError('请先核对并明确确认')
        return value


class Scope(Confirmed):
    managerId: Identifier
    allow: StrictBool
    version: int = Field(strict=True, ge=1)
    reason: Remark


class Hours(BaseModel):
    model_config = ConfigDict(extra='forbid')
    opens: Hour
    closes: Hour
    step: int = Field(strict=True, ge=1, le=1440)


class Dispatch(Confirmed):
    store: Identifier
    note: Remark
    requestKey: Identifier
    template: Hours | None = None


class Shift(Confirmed):
    day: date
    staff: Identifier
    before: Identifier
    start: Hour | None = None
    end: Hour | None = None
    rest: StrictBool


class Request(Confirmed):
    day: date
    kind: Literal['leave', 'swap']
    colleague: Identifier | None = None
    reason: Remark


class Handover(Confirmed):
    appointment: Identifier
    revision: int = Field(strict=True, ge=1)
    item: Identifier


class Workflow(Confirmed):
    runId: Identifier
    nodeId: Identifier
    staff: Identifier
    note: Remark


class Stock(Confirmed):
    item: str = Field(min_length=1, max_length=40)
    direction: Literal['in', 'out']
    quantity: int = Field(strict=True, ge=1, le=1_000_000)
    requestKey: Identifier


class Commission(Confirmed):
    staff: Identifier
    before: Identifier
    day: date
    count: int = Field(strict=True, ge=1)
    unitFen: int = Field(strict=True, ge=1, le=10_000_000)


class Resolve(Confirmed):
    version: int = Field(strict=True, ge=1)
    action: Literal['accept', 'approve', 'reject', 'complete', 'cancel']
    receipt: str = Field(default='', max_length=160)


@router.get('')
def board(day: date | None = None, actor=Depends(identity)):
    with Session() as s:
        return team_ops.board(s, actor, day)


@router.post('/scope')
def scope(body: Scope, actor=Depends(identity)):
    with Session.begin() as s:
        return team_ops.scope(s, actor, body)


@router.post('/dispatch')
def dispatch(body: Dispatch, actor=Depends(identity)):
    with Session.begin() as s:
        return team_ops.dispatch(s, actor, body)


@router.post('/shift')
def shift(body: Shift, actor=Depends(identity)):
    with Session.begin() as s:
        return team_ops.shift(s, actor, body)


@router.post('/requests')
def request_change(body: Request, actor=Depends(identity)):
    with Session.begin() as s:
        return team_ops.request_change(s, actor, body)


@router.post('/handover')
def handover(body: Handover, actor=Depends(identity)):
    with Session.begin() as s:
        return team_ops.handover(s, actor, body)


@router.post('/workflow')
def workflow(body: Workflow, actor=Depends(identity)):
    with Session.begin() as s:
        return team_ops.workflow(s, actor, body)


@router.post('/stock')
def stock(body: Stock, actor=Depends(identity)):
    with Session.begin() as s:
        return team_ops.stock(s, actor, body)


@router.post('/commission')
def commission(body: Commission, actor=Depends(identity)):
    with Session.begin() as s:
        return team_ops.commission(s, actor, body)


@router.post('/{record_id}/resolve')
def resolve(record_id: str, body: Resolve, actor=Depends(identity)):
    with Session.begin() as s:
        return team_ops.resolve(s, actor, record_id, body)
