from datetime import date
from fastapi import APIRouter, Depends, Query
from app.auth import identity
from app.db import Session
from app.services import schedule

router = APIRouter(prefix='/schedule', tags=['预约日历与日程'])


@router.get('')
def calendar(fromDate: date | None = None, days: int = Query(default=1, ge=1, le=31),
             staffId: str | None = Query(default=None, max_length=80),
             bedId: str | None = Query(default=None, max_length=80), includeCancelled: bool = False, actor=Depends(identity)):
    with Session() as s:
        return schedule.calendar(s, actor, fromDate, days, staffId, bedId, includeCancelled)


@router.get('/appointments/{aid}')
def detail(aid: str, actor=Depends(identity)):
    with Session() as s:
        return schedule.detail(s, actor, aid)
