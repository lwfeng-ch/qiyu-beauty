"""Front desk arrival previews and staff preparation facts."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from app.auth import identity
from app.db import Session
from app.services import frontdesk

router = APIRouter(prefix='/frontdesk', tags=['前台到店与员工准备'])


class Preview(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    text: str = Field(default='', max_length=300)
    customer: str | None = Field(default=None, max_length=160)
    service: str | None = Field(default=None, max_length=160)


class Arrival(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    appointmentId: str = Field(min_length=1, max_length=180)
    revision: int = Field(ge=1, strict=True)
    requestKey: str = Field(min_length=1, max_length=160)
    confirmed: StrictBool


@router.post('/preview')
def preview(body: Preview, actor=Depends(identity)):
    with Session() as s:
        return frontdesk.preview(s, actor, text=body.text, customer=body.customer, service=body.service)


@router.post('/arrive')
def arrive(body: Arrival, actor=Depends(identity)):
    with Session.begin() as s:
        return frontdesk.arrive(s, actor, appointment_id=body.appointmentId, revision=body.revision,
                                request_key=body.requestKey, confirmed=body.confirmed)


@router.get('/prepare')
def prepare(actor=Depends(identity)):
    with Session() as s:
        return frontdesk.prepare(s, actor)
