from pathlib import Path
from typing import Literal
from urllib.parse import unquote
import hashlib
from fastapi import APIRouter,Depends,Request,Header,HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel,ConfigDict,Field,StrictBool
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from app.auth import identity
from app.db import Session
from app.db.publishing import PublishAsset,PublishWork,PublishJob
from app.services.booking import uid,fail
from app.services import publishing as svc
from app.services import publish_storage as files

router=APIRouter(prefix='/publishing',tags=['营销发布'])

class Input(BaseModel):model_config=ConfigDict(extra='forbid')
class OfferSnapshot(Input):
    id: str = Field(min_length=1, max_length=180)
    storeName: str = Field(min_length=1, max_length=240)
    name: str = Field(min_length=1, max_length=240)
    priceFen: int = Field(strict=True, ge=0)
    minutes: int = Field(strict=True, gt=0)

class WorkInput(Input):
    offer: OfferSnapshot | None = None
    id:str|None=None
    expectedVersion:int=Field(ge=0)
    title:str=Field(max_length=200)
    caption:str=Field(max_length=4000)
    assetIds:list[str]=Field(max_length=9)
    channels:list[Literal['xhs','wx','dy']]=Field(max_length=3)
    destinations:dict[str,str]=Field(default_factory=dict,max_length=3)
class ReviewInput(Input):version:int=Field(ge=1)
class ConfirmInput(Input):
    workId:str
    version:int=Field(ge=1)
    reviewId:str
    key:str=Field(min_length=1,max_length=100)
    mode:Literal['local','queued-local','manual','live']='local'
    confirm:StrictBool

@router.get('/capabilities')
def capabilities(a=Depends(identity)):
    with Session() as s:
        svc.authorize(s,a)
        return {'canPublish':svc.can_publish(s,a),'mode':'local','modes':['local','queued-local','manual'],'manualChannels':['dy','wx'],'liveAvailable':False,'generationAvailable':False,'channels':svc.CHANNELS}

@router.post('/assets')
async def upload(request:Request,x_filename:str=Header(),a=Depends(identity)):
    with Session() as s:svc.authorize(s,a,True)
    name=unquote(x_filename)
    if len(name)>180 or not name or any(c in name for c in ('/','\\','\x00','\r','\n')):fail('INVALID_FILENAME','请选择普通文件名',422)
    ext=Path(name).suffix.lower().lstrip('.')
    if ext not in files.FORMATS:fail('INVALID_MEDIA','仅支持JPG/PNG/WebP图片或MP4/MOV/WebM视频',422)
    limit=(20 if files.FORMATS[ext][0]=='image' else 1024)*1024*1024
    aid=uid();relative=f'assets/{aid}.{ext}';target=files.resolve(relative);target.parent.mkdir(parents=True,exist_ok=True)
    temp=target.with_suffix('.part');size=0;digest=hashlib.sha256()
    try:
        with temp.open('xb') as out:
            async for block in request.stream():
                size+=len(block)
                if size>limit:fail('ASSET_TOO_LARGE','素材超过大小限制',413)
                out.write(block);digest.update(block)
        if not size:fail('INVALID_MEDIA','素材不能为空',422)
        # Decoder and file IO finish before taking the publishing lock.
        from anyio import to_thread
        kind,mime=await to_thread.run_sync(files.validate_file,temp,ext)
        temp.replace(target)
        with Session.begin() as s:
            svc.lock_scope(s,a)
            old=s.scalar(select(PublishAsset).where(PublishAsset.store==a.store,PublishAsset.actor==a.id,PublishAsset.hash==digest.hexdigest()))
            if old:
                # Restore the immutable bytes from a fully validated re-upload.
                # Atomic replace avoids readers observing a partially repaired file.
                repaired=files.resolve(old.path)
                repaired.parent.mkdir(parents=True,exist_ok=True)
                target.replace(repaired)
                result=svc.asset_view(old)
            else:
                asset=PublishAsset(id=aid,store=a.store,actor=a.id,name=name,hash=digest.hexdigest(),mime=mime,kind=kind,size=size,path=relative)
                s.add(asset);s.flush();result=svc.asset_view(asset)
        if result['id']!=aid:files.cleanup_unreferenced(PublishAsset,aid,relative)
        return result
    except DBAPIError:
        # COMMIT acknowledgement may be lost: leave immutable file for reconciliation.
        fail('PUBLISHING_WRITE_UNKNOWN','保存结果待核实，请重新读取作品或素材',503)
    except Exception:
        files.cleanup_unreferenced(PublishAsset,aid,relative)
        raise
    finally:temp.unlink(missing_ok=True)

@router.get('/assets/{aid}/content')
def content(aid:str,a=Depends(identity)):
    with Session() as s:asset=svc.asset_owned(s,a,aid)
    return FileResponse(files.verify_asset(asset),media_type=asset.mime,headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

@router.get('/works')
def works(a=Depends(identity)):
    with Session() as s:
        svc.authorize(s,a)
        return [svc.work_view(s,a,w) for w in s.scalars(select(PublishWork).where(PublishWork.store==a.store).order_by(PublishWork.id))]

@router.get('/works/{wid}')
def work(wid:str,a=Depends(identity)):
    with Session() as s:return svc.work_view(s,a,svc.work_owned(s,a,wid))

@router.post('/works')
def save(body:WorkInput,a=Depends(identity)):
    if len(set(body.channels))!=len(body.channels):fail('INVALID_CHANNELS','平台不能重复',422)
    with Session.begin() as s:return svc.save_work(s,a,body)

@router.post('/works/{wid}/reviews')
def review(wid:str,body:ReviewInput,a=Depends(identity)):
    return svc.review_work(a,wid,body.version)

@router.post('/tasks')
def approve(body:ConfirmInput,a=Depends(identity)):
    if body.mode not in ('local','queued-local','manual'):fail('EXECUTOR_UNAVAILABLE','真实平台执行端尚未接通',503)
    if not body.confirm:fail('REVIEW_REQUIRED','请在核对单明确确认',422)
    with Session() as s:
        old=svc.existing_request(s,a,body)
        if old:return old
    jid=uid();relative='jobs/'+jid
    try:
        package=svc.build_package(a,body,jid)
        with Session.begin() as s:result=svc.confirm_job(s,a,body,jid,package)
        if result['id']!=jid:files.cleanup_unreferenced(PublishJob,jid,relative)
        return result
    except DBAPIError:
        # Keep the snapshot until database outcome is known; do not compensate an unknown commit.
        fail('PUBLISHING_WRITE_UNKNOWN','提交结果待核实，请使用原请求标识重试',503)
    except HTTPException:
        files.cleanup_unreferenced(PublishJob,jid,relative);raise
    except Exception:
        files.cleanup_unreferenced(PublishJob,jid,relative)
        fail('PUBLISHING_WRITE_FAILED','任务尚未确认成功，请用原请求标识查询或重试',503)

@router.get('/tasks')
def tasks(a=Depends(identity)):
    with Session() as s:
        svc.authorize(s,a)
        return [svc.job_view(j) for j in s.scalars(select(PublishJob).where(PublishJob.store==a.store).order_by(PublishJob.created.desc()))]

@router.get('/tasks/{jid}')
def task(jid:str,a=Depends(identity)):
    with Session() as s:
        svc.authorize(s,a);j=s.get(PublishJob,jid)
        if not j or j.store!=a.store:fail('NOT_FOUND','发布任务不存在',404)
        return svc.job_view(j)
