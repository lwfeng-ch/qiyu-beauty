"""Immutable local files. Paths come exclusively from server generated identifiers."""
import hashlib
import os
import shutil
import subprocess
import warnings
from pathlib import Path
from PIL import Image, UnidentifiedImageError
from imageio_ffmpeg import get_ffmpeg_exe
from app.services.booking import fail

FORMATS={'png':('image','image/png'),'jpg':('image','image/jpeg'),'jpeg':('image','image/jpeg'),'webp':('image','image/webp'),'mp4':('video','video/mp4'),'mov':('video','video/quicktime'),'webm':('video','video/webm')}

def root():
    path=Path(os.getenv('PUBLISH_STORAGE_DIR',str(Path(__file__).resolve().parents[4]/'runtime'/'publishing'))).resolve()
    path.mkdir(parents=True,exist_ok=True)
    return path

def resolve(relative):
    p=(root()/relative).resolve()
    if not p.is_relative_to(root()) or p==root(): fail('INVALID_ASSET','素材路径无效',422)
    return p

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()

def validate_file(path,ext):
    kind,mime=FORMATS[ext]
    if kind=='image':
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error',Image.DecompressionBombWarning)
                with Image.open(path) as im:
                    if im.format not in {'PNG','JPEG','WEBP'} or im.width*im.height>40_000_000:
                        fail('INVALID_MEDIA','图片格式或像素数不支持',422)
                    actual={'PNG':'image/png','JPEG':'image/jpeg','WEBP':'image/webp'}[im.format]
                    if actual!=mime: fail('INVALID_MEDIA','文件内容与扩展名不一致',422)
                    im.verify()
        except (UnidentifiedImageError,OSError,ValueError,Image.DecompressionBombWarning,Image.DecompressionBombError):
            fail('INVALID_MEDIA','图片无法解码或尺寸超限',422)
    else:
        with path.open('rb') as f: head=f.read(16)
        if (ext=='webm' and not head.startswith(b'\x1aE\xdf\xa3')) or (ext!='webm' and head[4:8]!=b'ftyp'):
            fail('INVALID_MEDIA','视频容器与扩展名不一致',422)
        try:
            result=subprocess.run([get_ffmpeg_exe(),'-v','error','-nostdin','-protocol_whitelist','file,pipe','-i',str(path),'-map','0:v:0','-frames:v','1','-f','null','-'],capture_output=True,timeout=25)
            if result.returncode: fail('INVALID_MEDIA','视频无法解码',422)
        except subprocess.TimeoutExpired: fail('INVALID_MEDIA','视频检查超时，请使用较小素材',422)
    return kind,mime

def verify_asset(asset):
    p=resolve(asset.path)
    if not p.is_file() or p.stat().st_size!=asset.size or digest(p)!=asset.hash:
        fail('ASSET_CHANGED','素材缺失或内容已变化，请重新上传')
    return p

def cleanup_unreferenced(model,identifier,relative):
    # A failed COMMIT may already have succeeded. Do not delete until a fresh DB read proves absence.
    from app.db import Session
    try:
        with Session() as s:
            if s.get(model,identifier): return
        p=resolve(relative)
        if p.is_dir(): shutil.rmtree(p)
        else: p.unlink(missing_ok=True)
    except Exception:
        pass  # DB unreachable: retain files for a later orphan audit, never blind-delete.

def audit_orphans():
    from app.db import Session
    from app.db.publishing import PublishAsset,PublishJob
    from app.db.account_checks import AccountCheck
    from sqlalchemy import select
    with Session() as s:
        assets=set(s.scalars(select(PublishAsset.id)))
        jobs=set(s.scalars(select(PublishJob.id)))
        evidence=set(s.scalars(select(AccountCheck.evidence_path).where(AccountCheck.evidence_path.is_not(None))))
    return {'asset_files_without_record':[p.name for p in (root()/'assets').glob('*') if p.stem not in assets],
            'job_packages_without_record':[p.name for p in (root()/'jobs').glob('*') if p.name not in jobs],
            'account_evidence_without_record':[p.name for p in (root()/'account-checks').glob('*.png') if 'account-checks/'+p.name not in evidence]}

if __name__=='__main__':
    import json
    print(json.dumps(audit_orphans(),ensure_ascii=False))
