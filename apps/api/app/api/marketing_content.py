from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from app.auth import identity
from app.db import Session
from app.services import marketing_assets, marketing_content, marketing_publish, role_mapping

router = APIRouter(prefix='/marketing', tags=['获客内容与发布'])


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')


class PrecheckInput(Input):
    title: str = Field(default='', max_length=5000)
    body: str = Field(default='', max_length=5000)
    channel: str | None = Field(default=None, max_length=20)


class ContentInput(Input):
    template: Literal['service_intro', 'care_reminder', 'winback', 'festival'] = 'service_intro'
    channel: Literal['douyin', 'xiaohongshu', 'wechat', 'moment'] = 'xiaohongshu'
    serviceId: str | None = Field(default=None, max_length=64)
    customerId: str | None = Field(default=None, max_length=64)
    title: str | None = Field(default=None, max_length=5000)
    body: str | None = Field(default=None, max_length=5000)
    requestKey: str | None = Field(default=None, max_length=128)


class ActionInput(Input):
    note: str | None = Field(default=None, max_length=300)
    requestKey: str | None = Field(default=None, max_length=128)


class AssetInput(Input):
    kind: Literal['image', 'copy', 'script', 'template'] = 'image'
    title: str = Field(min_length=1, max_length=80)
    path: str | None = Field(default=None, max_length=200)
    tags: list[str] = Field(default_factory=list, max_length=20)
    serviceId: str | None = Field(default=None, max_length=64)
    text: str | None = Field(default=None, max_length=3000)
    note: str | None = Field(default=None, max_length=300)
    requestKey: str | None = Field(default=None, max_length=128)


class AssetUpdate(Input):
    title: str | None = Field(default=None, min_length=1, max_length=80)
    path: str | None = Field(default=None, max_length=200)
    tags: list[str] | None = Field(default=None, max_length=20)
    serviceId: str | None = Field(default=None, max_length=64)
    text: str | None = Field(default=None, max_length=3000)
    note: str | None = Field(default=None, max_length=300)


class PublishInput(Input):
    contentId: str | None = Field(default=None, max_length=64)
    platform: str = Field(min_length=1, max_length=40)
    publishedAt: str | None = Field(default=None, max_length=40)
    link: str | None = Field(default=None, max_length=300)
    screenshot: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=500)
    requestKey: str | None = Field(default=None, max_length=128)


class VoidInput(ActionInput):
    correction: str | None = Field(default=None, max_length=500)


@router.get('/contents')
def list_contents(status: str | None = None, channel: str | None = None, actor=Depends(identity)):
    with Session() as s:
        return marketing_content.list_contents(s, actor, status, channel)


@router.post('/contents')
def create_content(body: ContentInput, actor=Depends(identity)):
    with Session.begin() as s:
        return marketing_content.create_content(s, actor, body.model_dump())


@router.get('/contents/{cid}')
def get_content(cid: str, actor=Depends(identity)):
    with Session() as s:
        return marketing_content.content_view(marketing_content.get_content(s, actor, cid))


@router.post('/contents/{cid}/approve')
def approve_content(cid: str, body: ActionInput | None = None, actor=Depends(identity)):
    with Session.begin() as s:
        return marketing_content.approve_content(s, actor, cid, (body or ActionInput()).model_dump())


@router.post('/contents/{cid}/archive')
def archive_content(cid: str, body: ActionInput | None = None, actor=Depends(identity)):
    with Session.begin() as s:
        return marketing_content.archive_content(s, actor, cid, (body or ActionInput()).model_dump())


@router.post('/precheck')
def precheck(body: PrecheckInput, actor=Depends(identity)):
    with Session() as s:
        role_mapping.require_permission(s, actor, 'content.view')
        return marketing_content.precheck(body.title, body.body, body.channel)


@router.get('/assets')
def list_assets(kind: str | None = None, tag: str | None = None, serviceId: str | None = None,
                includeArchived: bool = False, actor=Depends(identity)):
    with Session() as s:
        return marketing_assets.list_assets(s, actor, kind, tag, serviceId, includeArchived)


@router.post('/assets')
def create_asset(body: AssetInput, actor=Depends(identity)):
    with Session.begin() as s:
        return marketing_assets.create_asset(s, actor, body.model_dump())


@router.post('/assets/{aid}/update')
def update_asset(aid: str, body: AssetUpdate, actor=Depends(identity)):
    with Session.begin() as s:
        return marketing_assets.update_asset(s, actor, aid, body.model_dump())


@router.post('/assets/{aid}/archive')
def archive_asset(aid: str, body: ActionInput | None = None, actor=Depends(identity)):
    with Session.begin() as s:
        return marketing_assets.archive_asset(s, actor, aid, (body or ActionInput()).model_dump())


@router.get('/publish-records')
def list_publish_records(status: str | None = None, platform: str | None = None,
                         contentId: str | None = None, actor=Depends(identity)):
    with Session() as s:
        return marketing_publish.list_records(s, actor, status, platform, contentId)


@router.post('/publish-records')
def create_publish_record(body: PublishInput, actor=Depends(identity)):
    with Session.begin() as s:
        return marketing_publish.create_record(s, actor, body.model_dump())


@router.post('/publish-records/{rid}/void')
def void_publish_record(rid: str, body: VoidInput | None = None, actor=Depends(identity)):
    with Session.begin() as s:
        return marketing_publish.void_record(s, actor, rid, (body or VoidInput()).model_dump())
