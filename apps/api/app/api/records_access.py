from datetime import date
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from app.auth import identity
from app.db import Session
from app.services import care_corrections, store_access, service_history

router=APIRouter(tags=['服务历史与门店授权'])


class CorrectionInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    appointmentVersion:int=Field(ge=1)
    baseVersion:int=Field(ge=1)
    summary:str=Field(min_length=1,max_length=2000)
    aftercare:str=Field(default='',max_length=2000)
    internalNotes:str=Field(default='',max_length=2000)
    reason:str=Field(min_length=1,max_length=500)


class AccessInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    version:int=Field(ge=1)
    canBook:StrictBool
    reason:str=Field(min_length=1,max_length=500)


class ConfirmInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    requestKey:str=Field(min_length=1,max_length=100)


@router.post('/appointments/{aid}/care-corrections')
def propose_correction(aid:str,body:CorrectionInput,actor=Depends(identity)):
    with Session.begin() as s:return care_corrections.propose(s,actor,aid,body)


@router.post('/care-corrections/{rid}/confirm')
def confirm_correction(rid:str,body:ConfirmInput,actor=Depends(identity)):
    with Session.begin() as s:return care_corrections.confirm(s,actor,rid,body.requestKey)


@router.get('/service-history')
def history(fromDate:date|None=None,toDate:date|None=None,query:str=Query(default='',max_length=80),
            page:int=Query(default=1,ge=1,le=10000),pageSize:int=Query(default=20,ge=1,le=50),actor=Depends(identity)):
    with Session() as s:return service_history.read(s,actor,fromDate,toDate,query,page,pageSize)


@router.get('/store-access')
def access(actor=Depends(identity)):
    with Session() as s:return store_access.read(s,actor)


@router.post('/store-access/{pid}/reviews')
def propose_access(pid:str,body:AccessInput,actor=Depends(identity)):
    with Session.begin() as s:return store_access.propose(s,actor,pid,body)


@router.post('/store-access/reviews/{rid}/confirm')
def confirm_access(rid:str,body:ConfirmInput,actor=Depends(identity)):
    with Session.begin() as s:return store_access.confirm(s,actor,rid,body.requestKey)
