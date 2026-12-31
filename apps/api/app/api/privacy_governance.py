from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.auth import identity
from app.db import Session
from app.services import privacy_governance

router = APIRouter(prefix='/privacy', tags=['隐私与数据治理'])


class ConsentInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    customerId: str = Field(min_length=1, max_length=64)
    allowMarketing: StrictBool
    confirmed: StrictBool
    note: str | None = Field(default=None, max_length=300)
    requestKey: str | None = Field(default=None, max_length=128)


class DeletionPreviewInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    customerId: str = Field(min_length=1, max_length=64)
    confirmed: StrictBool


@router.get('/summary')
def summary(customerId: str | None = Query(default=None, max_length=64), actor=Depends(identity)):
    with Session() as s:
        return privacy_governance.summary(s, actor, customerId)


@router.get('/export-preview/{customer_id}')
def export_preview(customer_id: str, actor=Depends(identity)):
    with Session() as s:
        return privacy_governance.export_preview(s, actor, customer_id)


@router.post('/deletion-preview')
def deletion_preview(body: DeletionPreviewInput, actor=Depends(identity)):
    with Session() as s:
        return privacy_governance.deletion_preview(s, actor, body.customerId, confirmed=body.confirmed)


@router.post('/consent')
def consent(body: ConsentInput, actor=Depends(identity)):
    with Session.begin() as s:
        return privacy_governance.consent(
            s, actor, body.customerId, allow_marketing=body.allowMarketing,
            confirmed=body.confirmed, note=body.note, request_key=body.requestKey,
        )
