"""Explicit, one-work-at-a-time channel delivery and reconciliation."""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import DBAPIError

from app.auth import identity
from app.db import Session
from app.services import distribution as service
from app.services.booking import fail

router = APIRouter(prefix='/publishing/distribution', tags=['平台分发'])


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)


class Review(Input):
    workId: str = Field(min_length=1, max_length=100)
    version: int = Field(ge=1)


class Confirm(Input):
    confirm: bool


class Version(Input):
    version: int = Field(ge=1)


class Observation(Version):
    state: Literal['visible', 'reviewing', 'rejected', 'unknown']
    note: str = Field(min_length=1, max_length=300)
    confirm: bool


@router.get('')
def dashboard(actor=Depends(identity)):
    with Session() as session:
        return service.dashboard(session, actor)


@router.post('/reviews')
def review(body: Review, actor=Depends(identity)):
    return service.review(actor, body.workId, body.version)


@router.post('/{rid}/confirm')
def confirm(rid: str, body: Confirm, actor=Depends(identity)):
    try:
        return service.submit(actor, rid, body.confirm)
    except DBAPIError:
        fail('DISTRIBUTION_UNKNOWN', '保存结果待核实，请刷新分发记录并核对平台，勿重复提交。', 503)


@router.post('/{rid}/query')
def query(rid: str, body: Version, actor=Depends(identity)):
    return service.query(actor, rid, body.version)


@router.post('/{rid}/observations')
def observe(rid: str, body: Observation, actor=Depends(identity)):
    with Session.begin() as session:
        return service.observe(session, actor, rid, body)
