from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from app.auth import identity
from app.db import Session
from app.services import analytics, dashboards

router = APIRouter(tags=['经营分析与看板'])


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid', populate_by_name=True)


class ExportInput(Input):
    from_: str | None = Field(default=None, alias='from', max_length=10)
    to: str | None = Field(default=None, max_length=10)


class CardInput(Input):
    metric: str = Field(min_length=1, max_length=40)
    title: str | None = Field(default=None, max_length=80)
    order: int | None = Field(default=None, ge=0, le=100)


class DashboardInput(Input):
    name: str = Field(min_length=1, max_length=80)
    cards: list[CardInput] = Field(min_length=1, max_length=12)
    note: str | None = Field(default=None, max_length=300)
    requestKey: str | None = Field(default=None, max_length=128)


class DashboardUpdate(Input):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    cards: list[CardInput] | None = Field(default=None, min_length=1, max_length=12)
    note: str | None = Field(default=None, max_length=300)


class PublishInput(Input):
    note: str | None = Field(default=None, max_length=300)


@router.get('/analytics/overview')
def overview(from_: str | None = Query(default=None, alias='from'),
             to: str | None = Query(default=None), actor=Depends(identity)):
    with Session() as s:
        return analytics.overview(s, actor, from_, to)


@router.get('/analytics/trends')
def trends(from_: str | None = Query(default=None, alias='from'),
           to: str | None = Query(default=None), actor=Depends(identity)):
    with Session() as s:
        return analytics.trends(s, actor, from_, to)


@router.post('/analytics/export')
def export(body: ExportInput | None = None, actor=Depends(identity)):
    body = body or ExportInput()
    with Session.begin() as s:
        content = analytics.export_csv(s, actor, body.from_, body.to)
    return Response(content=content, media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="qiyu-analytics.csv"'})


@router.get('/dashboards')
def list_dashboards(status: str | None = None, actor=Depends(identity)):
    with Session() as s:
        return dashboards.list_dashboards(s, actor, status)


@router.post('/dashboards')
def create_dashboard(body: DashboardInput, actor=Depends(identity)):
    with Session.begin() as s:
        return dashboards.create(s, actor, body.model_dump())


@router.get('/dashboards/{did}')
def get_dashboard(did: str, actor=Depends(identity)):
    with Session() as s:
        return dashboards.view(dashboards.get_dashboard(s, actor, did))


@router.post('/dashboards/{did}/update')
def update_dashboard(did: str, body: DashboardUpdate, actor=Depends(identity)):
    with Session.begin() as s:
        return dashboards.update(s, actor, did, body.model_dump())


@router.post('/dashboards/{did}/publish')
def publish_dashboard(did: str, body: PublishInput | None = None, actor=Depends(identity)):
    with Session.begin() as s:
        return dashboards.publish(s, actor, did, (body or PublishInput()).model_dump())
