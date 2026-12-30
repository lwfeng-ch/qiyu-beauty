from typing import Literal
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from app.auth import identity
from app.db import Session
from app.services import manual_publishing as svc

router = APIRouter(prefix='/publishing', tags=['人工发布交接'])


class ReportInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: int = Field(ge=0)
    requestKey: str = Field(min_length=1, max_length=100)
    state: Literal['submitted', 'failed']
    url: str = Field(default='', max_length=1000)
    note: str = Field(default='', max_length=1000)
    confirmed: StrictBool


class TemporaryPackageResponse(FileResponse):
    def __init__(self, temp, path, filename):
        self.temp = temp
        super().__init__(path, filename=filename, media_type='application/zip',
                         headers={'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.temp.cleanup()


@router.get('/tasks/{jid}/manual/{channel}/package')
def package(jid: str, channel: str, actor=Depends(identity)):
    temp, path = svc.export_package(actor, jid, channel)
    try:
        return TemporaryPackageResponse(temp, path, f'栖屿-{svc.PLATFORMS[channel]["name"]}-{jid[:8]}.zip')
    except BaseException:
        temp.cleanup()
        raise


@router.get('/tasks/{jid}/manual/{channel}/receipts')
def receipts(jid: str, channel: str, actor=Depends(identity)):
    with Session() as s:
        return svc.list_receipts(s, actor, jid, channel)


@router.post('/tasks/{jid}/manual/{channel}/receipts')
def report(jid: str, channel: str, body: ReportInput, actor=Depends(identity)):
    with Session.begin() as s:
        return svc.report(s, actor, jid, channel, body)
