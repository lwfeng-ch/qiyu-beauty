from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from app.auth import identity
from app.db import Session
from app.services import care_records

router = APIRouter(tags=['护理记录'])


class CareInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    appointmentVersion: int = Field(ge=1)
    baseVersion: int = Field(ge=0)
    requestKey: str = Field(min_length=1, max_length=100)
    summary: str = Field(min_length=1, max_length=2000)
    aftercare: str = Field(default='', max_length=2000)
    internalNotes: str = Field(default='', max_length=2000)


@router.get('/appointments/{aid}/care-records')
def read(aid: str, actor=Depends(identity)):
    with Session() as s:
        return care_records.read(s, actor, aid)


@router.post('/appointments/{aid}/care-records')
def save(aid: str, body: CareInput, actor=Depends(identity)):
    with Session.begin() as s:
        return care_records.save(s, actor, aid, body)
