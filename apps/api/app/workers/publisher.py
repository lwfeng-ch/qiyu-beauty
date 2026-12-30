"""Independent local rehearsal executor. No browser or public publishing code."""
import argparse
import hashlib
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
import httpx

def run_once(base_url,token):
    parsed=urlsplit(base_url)
    if parsed.scheme not in ('http','https') or parsed.hostname not in ('127.0.0.1','localhost','::1') or parsed.username or parsed.password:
        raise ValueError('执行端当前仅允许本机API地址')
    with httpx.Client(base_url=base_url.rstrip('/'),headers={'Authorization':'Bearer '+token},timeout=30,follow_redirects=False,trust_env=False) as client:
        r=client.post('/publishing/worker/claim');r.raise_for_status();d=r.json()['delivery']
        if not d:return {'status':'idle'}
        if d.get('mode')!='queued-local':raise ValueError('unsupported delivery mode')
        hashes=[];state='local'
        try:
            with tempfile.TemporaryDirectory(prefix='qiyu-publisher-') as directory:
                for asset in d['assets']:
                    h=hashlib.sha256();size=0
                    p=Path(directory)/asset['id']
                    with client.stream('GET',f'/publishing/worker/deliveries/{d["id"]}/assets/{asset["id"]}',params={'leaseId':d['leaseId'],'version':d['version']}) as response:
                        response.raise_for_status()
                        with p.open('wb') as out:
                            for chunk in response.iter_bytes():
                                size+=len(chunk)
                                if size>asset['bytes']:raise ValueError('unexpected asset size')
                                h.update(chunk);out.write(chunk)
                    if h.hexdigest()!=asset['hash'] or size!=asset['bytes']:raise ValueError('asset mismatch')
                    hashes.append(h.hexdigest())
        except (OSError,ValueError,httpx.HTTPError):state='failed';hashes=[]
        r=client.post(f'/publishing/worker/deliveries/{d["id"]}/report',json={'leaseId':d['leaseId'],'version':d['version'],'state':state,'hashes':hashes})
        r.raise_for_status()
        return {'status':state,'jobId':d['jobId'],'channel':d['channel'],'externalSubmission':False}

def main():
    parser=argparse.ArgumentParser(description='栖屿本地素材核验执行端（不公开发布）')
    parser.add_argument('--once',action='store_true',required=True)
    parser.add_argument('--api',default='http://127.0.0.1:8000')
    args=parser.parse_args()
    token=os.getenv('PUBLISHER_TOKEN')
    if not token:parser.error('请通过本机环境变量PUBLISHER_TOKEN配置执行端凭据')
    try:
        import json
        print(json.dumps(run_once(args.api,token),ensure_ascii=False))
    except (ValueError,httpx.HTTPError):
        parser.exit(1,'本地执行未完成，请检查凭据、服务和任务；未发起平台请求。\n')

if __name__=='__main__':main()
