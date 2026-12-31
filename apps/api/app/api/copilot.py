"""The browser posts natural language or explicit, bounded action confirmations only."""
from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from sqlalchemy.exc import IntegrityError

from app.auth import identity
from app.db import Session
from app.services import booking, copilot, copilot_tasks


def no_cache(response: Response):
    response.headers['Cache-Control'] = 'private, no-store'


router=APIRouter(prefix='/copilot',tags=['栖屿助手'],dependencies=[Depends(no_cache)])


class Turn(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    threadId: str | None = Field(None,min_length=1,max_length=100)
    text: str = Field(min_length=1,max_length=1500)
    requestKey: str = Field(min_length=1,max_length=100)


class Decision(BaseModel):
    model_config=ConfigDict(extra='forbid')
    confirmed: StrictBool

    @field_validator('confirmed')
    @classmethod
    def explicit(cls, value):
        if not value:
            raise ValueError('请检查后明确确认')
        return value


class Confirm(Decision):
    requestKey: str = Field(min_length=1,max_length=100)
    fields: dict[str,str] = Field(default_factory=dict,max_length=10)

    @field_validator('fields')
    @classmethod
    def bounded(cls, data):
        if any(len(k)>64 or len(v)>2000 for k,v in data.items()):
            raise ValueError('待核对字段过长')
        return data


@router.get('/home')
def home(a=Depends(identity)):
    with Session() as s:
        return copilot.home(s,a)


@router.get('/tasks')
def tasks(a=Depends(identity)):
    with Session() as s:
        p = booking.current_actor(s, a)
        return {'tasks': copilot_tasks.list_tasks(s, p)}


@router.post('/tasks/{task_id}/dismiss')
def dismiss_task(task_id: str, a=Depends(identity)):
    with Session.begin() as s:
        p = booking.current_actor(s, a)
        return copilot_tasks.dismiss(s, p, task_id)


@router.get('/threads')
def threads(a=Depends(identity)):
    with Session() as s:
        return copilot.threads(s,a)


@router.get('/threads/{tid}')
def history(tid: str,a=Depends(identity)):
    with Session() as s:
        return copilot.history(s,a,tid)


@router.post('/turn')
def turn(body: Turn,a=Depends(identity)):
    return copilot.turn(a,body)


@router.post('/actions/{rid}/confirm')
def confirm(rid: str,body: Confirm,a=Depends(identity)):
    try:
        return copilot.resolve(a,rid,body)
    except IntegrityError:
        booking.fail('ACTION_CONFLICT','数据已更新，请重新查询后核对。')


@router.post('/actions/{rid}/dismiss')
def dismiss(rid: str,body: Decision,a=Depends(identity)):
    return copilot.resolve(a,rid,body,dismiss=True)

