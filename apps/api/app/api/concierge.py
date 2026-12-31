"""Project discovery and customer waitlist. Quotes still go through the booking API."""
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.api.entry import Shop
from app.auth import identity
from app.db import Session
from app.services import concierge

router = APIRouter(prefix='/concierge', tags=['栖屿项目顾问'])
CLOCK = r'^(?:[01][0-9]|2[0-3]):[0-5][0-9]$'


class Question(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(default='', max_length=300)


class Preview(Question):
    shop: Shop = 'hx'


class SlotRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    service: str = Field(min_length=1, max_length=128)
    day: date
    earliest: str = Field(pattern=CLOCK)
    latest: str = Field(pattern=CLOCK)
    allowExistingCard: StrictBool = True
    budgetFen: int | None = Field(default=None, ge=0, strict=True)


class WaitRequest(SlotRequest):
    requestKey: str = Field(min_length=1, max_length=100, pattern=r'^[a-zA-Z0-9_-]+$')


class Cancellation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    version: int = Field(ge=1, strict=True)


@router.post('/preview')
def public_catalog(body: Preview):
    with Session() as s:
        return concierge.guide(s, body.text, shop=body.shop)


@router.post('/guide')
def customer_guide(body: Question, actor=Depends(identity)):
    with Session() as s:
        return concierge.guide(s, body.text, actor)


@router.post('/slots')
def customer_slots(body: SlotRequest, actor=Depends(identity)):
    with Session() as s:
        return concierge.slots(s, actor, body)


@router.get('/waitlist')
def waitlist(actor=Depends(identity)):
    with Session() as s:
        return concierge.waiting(s, actor)


@router.post('/waitlist')
def join(body: WaitRequest, actor=Depends(identity)):
    with Session.begin() as s:
        return concierge.join(s, actor, body)


@router.post('/waitlist/{wid}/cancel')
def leave(wid: str, body: Cancellation, actor=Depends(identity)):
    with Session.begin() as s:
        return concierge.leave(s, actor, wid, body.version)
