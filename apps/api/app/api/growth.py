"""Local growth attribution and manual publishing receipts."""
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.auth import identity
from app.db import Session
from app.services import growth_attribution

router = APIRouter(prefix='/growth', tags=['增长归因'])


class EventInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    eventType: str = Field(min_length=1, max_length=40)
    campaignId: str | None = Field(default=None, max_length=180)
    sessionKey: str | None = Field(default=None, max_length=180)
    channel: str | None = Field(default=None, max_length=40)
    appointmentId: str | None = Field(default=None, max_length=180)
    orderId: str | None = Field(default=None, max_length=180)
    dedupeKey: str | None = Field(default=None, max_length=180)


class ReceiptInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    state: Literal['submitted', 'accepted', 'unknown', 'rejected', 'observed']
    platform: str = Field(min_length=1, max_length=40)
    note: str = Field(default='', max_length=400)
    evidence: str | None = Field(default=None, max_length=240)
    version: int | None = Field(default=None, ge=1, strict=True)
    platformVerified: StrictBool = False
    confirmed: StrictBool


@router.post('/events')
def event(body: EventInput, a=Depends(identity)):
    with Session.begin() as s:
        return growth_attribution.record_event(
            s, a, event_type=body.eventType, campaign_id=body.campaignId,
            session_key=body.sessionKey, channel=body.channel,
            appointment_id=body.appointmentId, order_id=body.orderId,
            dedupe_key=body.dedupeKey,
        )


@router.get('/attribution')
def attribution(campaignId: str | None = None, channel: str | None = Query(default=None, max_length=40),
                a=Depends(identity)):
    with Session() as s:
        return growth_attribution.attribution(s, a, campaign_id=campaignId, channel=channel)


@router.post('/campaigns/{campaign_id}/receipt')
def receipt(campaign_id: str, body: ReceiptInput, a=Depends(identity)):
    if not body.confirmed:
        from app.services.booking import fail
        fail('CONFIRM_REQUIRED', '请明确确认本次人工回执', 422)
    if body.state == 'accepted':
        from app.services.booking import fail
        fail('PLATFORM_UNVERIFIED', '本机人工回填不能标记平台已接受', 422)
    with Session.begin() as s:
        return growth_attribution.receipt(
            s, a, campaign_id, state=body.state, platform=body.platform,
            note=body.note, evidence=body.evidence, version=body.version,
            platform_verified=body.platformVerified,
        )
