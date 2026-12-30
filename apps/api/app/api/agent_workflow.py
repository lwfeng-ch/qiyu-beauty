from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from app.auth import identity
from app.db import Session
from app.services import agent_profiles, workflow_runs, workflows

router = APIRouter(tags=['智能体与工作流'])


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')


class ActionInput(Input):
    note: str | None = Field(default=None, max_length=300)
    requestKey: str | None = Field(default=None, max_length=128)


class AgentInput(Input):
    name: str = Field(min_length=1, max_length=80)
    kind: Literal['reception', 'followup', 'reminder', 'custom'] = 'reception'
    systemPrompt: str | None = Field(default=None, max_length=500)
    actions: list[str] = Field(default_factory=list, max_length=10)
    note: str | None = Field(default=None, max_length=300)
    requestKey: str | None = Field(default=None, max_length=128)


class AgentUpdate(Input):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    kind: Literal['reception', 'followup', 'reminder', 'custom'] | None = None
    systemPrompt: str | None = Field(default=None, max_length=500)
    actions: list[str] | None = Field(default=None, max_length=10)
    active: bool | None = None
    note: str | None = Field(default=None, max_length=300)


class NodeInput(Input):
    id: str = Field(min_length=1, max_length=32)
    type: Literal['trigger', 'condition', 'action', 'reply']
    label: str | None = Field(default=None, max_length=80)
    agentId: str | None = Field(default=None, max_length=64)
    action: str | None = Field(default=None, max_length=64)
    text: str | None = Field(default=None, max_length=500)
    config: dict | None = None


class EdgeInput(Input):
    model_config = ConfigDict(extra='forbid', populate_by_name=True)
    from_: str = Field(alias='from', min_length=1, max_length=32)
    to: str = Field(min_length=1, max_length=32)
    label: str | None = Field(default=None, max_length=10)


class WorkflowInput(Input):
    name: str = Field(min_length=1, max_length=80)
    nodes: list[NodeInput] = Field(default_factory=list, max_length=50)
    edges: list[EdgeInput] = Field(default_factory=list, max_length=100)
    note: str | None = Field(default=None, max_length=300)
    requestKey: str | None = Field(default=None, max_length=128)


class WorkflowUpdate(Input):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    nodes: list[NodeInput] | None = Field(default=None, max_length=50)
    edges: list[EdgeInput] | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=300)


class RunInput(Input):
    input: dict = Field(default_factory=dict)
    requestKey: str | None = Field(default=None, max_length=128)


@router.get('/agents')
def list_agents(status: str | None = None, kind: str | None = None, actor=Depends(identity)):
    with Session() as s:
        return agent_profiles.list_agents(s, actor, status, kind)


@router.post('/agents')
def create_agent(body: AgentInput, actor=Depends(identity)):
    with Session.begin() as s:
        return agent_profiles.create(s, actor, body.model_dump())


@router.get('/agents/{aid}')
def get_agent(aid: str, actor=Depends(identity)):
    with Session() as s:
        return agent_profiles.view(agent_profiles.get_agent(s, actor, aid))


@router.post('/agents/{aid}/update')
def update_agent(aid: str, body: AgentUpdate, actor=Depends(identity)):
    with Session.begin() as s:
        return agent_profiles.update(s, actor, aid, body.model_dump())


@router.post('/agents/{aid}/archive')
def archive_agent(aid: str, body: ActionInput | None = None, actor=Depends(identity)):
    with Session.begin() as s:
        return agent_profiles.archive(s, actor, aid, (body or ActionInput()).model_dump())


@router.get('/workflows')
def list_workflows(status: str | None = None, actor=Depends(identity)):
    with Session() as s:
        return workflows.list_workflows(s, actor, status)


@router.post('/workflows')
def create_workflow(body: WorkflowInput, actor=Depends(identity)):
    with Session.begin() as s:
        return workflows.create(s, actor, body.model_dump(by_alias=True))


@router.get('/workflows/{wid}')
def get_workflow(wid: str, actor=Depends(identity)):
    with Session() as s:
        return workflows.view(workflows.get_workflow(s, actor, wid))


@router.post('/workflows/{wid}/update')
def update_workflow(wid: str, body: WorkflowUpdate, actor=Depends(identity)):
    with Session.begin() as s:
        return workflows.update(s, actor, wid, body.model_dump(by_alias=True))


@router.post('/workflows/{wid}/validate')
def validate_workflow(wid: str, actor=Depends(identity)):
    with Session() as s:
        return workflows.validate(s, actor, wid)


@router.post('/workflows/{wid}/publish')
def publish_workflow(wid: str, body: ActionInput | None = None, actor=Depends(identity)):
    with Session.begin() as s:
        return workflows.publish(s, actor, wid, (body or ActionInput()).model_dump())


@router.post('/workflows/{wid}/archive')
def archive_workflow(wid: str, body: ActionInput | None = None, actor=Depends(identity)):
    with Session.begin() as s:
        return workflows.archive(s, actor, wid, (body or ActionInput()).model_dump())


@router.post('/workflows/{wid}/runs')
def run_workflow(wid: str, body: RunInput, actor=Depends(identity)):
    with Session.begin() as s:
        return workflow_runs.run(s, actor, wid, body.model_dump())


@router.get('/workflows/{wid}/runs')
def list_runs(wid: str, actor=Depends(identity)):
    with Session() as s:
        return workflow_runs.list_runs(s, actor, wid)


@router.get('/workflow-runs/{rid}')
def get_run(rid: str, actor=Depends(identity)):
    with Session() as s:
        return workflow_runs.get_run(s, actor, rid)
