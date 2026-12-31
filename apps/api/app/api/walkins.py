"""Manager-only walk-in registration and manual reminder receipts."""
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import Field

from app.api.journey import Decision
from app.auth import identity
from app.db import Session
from app.services import walkins

router = APIRouter(prefix='/walkins', tags=['临时到店与人工提醒'])


class Registration(Decision):
    day: date
    customer: str = Field(min_length=1, max_length=160)
    service: str = Field(min_length=1, max_length=160)
    note: str = Field(default='', max_length=160)
    key: str = Field(min_length=1, max_length=90)


class VersionedDecision(Decision):
    version: int = Field(strict=True, ge=1)


@router.get('')
def overview(a=Depends(identity)):
    with Session() as s:
        return walkins.overview(s, a)


@router.post('')
def register(body: Registration, a=Depends(identity)):
    with Session.begin() as s:
        return walkins.register(s, a, body)


@router.post('/{queue_id}/cancel')
def cancel(queue_id: str, body: VersionedDecision, a=Depends(identity)):
    with Session.begin() as s:
        return walkins.cancel(s, a, queue_id, body.version)


@router.post('/reminders/{aid}')
def reminded(aid: str, body: VersionedDecision, a=Depends(identity)):
    with Session.begin() as s:
        return walkins.reminded(s, a, aid, body.version)
