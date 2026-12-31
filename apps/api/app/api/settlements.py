"""Each settlement change requires an expiring, actor-bound review."""
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.auth import identity
from app.db import Session
from app.services import booking, ledger, settlements

router = APIRouter(prefix='/settlements', tags=['完工结算'])


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, strict=True)


class Review(Input):
    action: Literal['cash', 'pass', 'waiver', 'refund', 'return']
    version: int = Field(gt=0)
    priceFen: int = Field(ge=0, le=ledger.MAX_AMOUNT_FEN)
    amountFen: int = Field(default=0, ge=0, le=ledger.MAX_AMOUNT_FEN)
    voucher: str | None = Field(default=None, max_length=64)
    cardId: str | None = Field(default=None, min_length=1, max_length=128)
    reason: str | None = Field(default=None, max_length=300)


class Confirm(Input):
    reviewId: str = Field(min_length=1, max_length=128)
    requestKey: str = Field(min_length=1, max_length=128)
    confirmed: StrictBool


@router.get('')
def queue(actor=Depends(identity)):
    with Session() as s:
        return {'items': settlements.items(s, actor)}


@router.get('/{appointment_id}')
def receipt(appointment_id: str, actor=Depends(identity)):
    with Session() as s:
        rows = settlements.items(s, actor, appointment_id)
        if not rows:
            booking.fail('NOT_FOUND', '没有可查看的完工记录', 404)
        return rows[0]


@router.post('/{appointment_id}/review')
def review(appointment_id: str, body: Review, actor=Depends(identity)):
    with Session.begin() as s:
        return settlements.review(s, actor, appointment_id, body.model_dump())


@router.post('/{appointment_id}/confirm')
def confirm(appointment_id: str, body: Confirm, actor=Depends(identity)):
    if body.confirmed is not True:
        booking.fail('REVIEW_REQUIRED', '请先核对并明确确认本次操作', 422)
    with Session.begin() as s:
        return settlements.confirm(s, actor, appointment_id, body.reviewId, body.requestKey)
