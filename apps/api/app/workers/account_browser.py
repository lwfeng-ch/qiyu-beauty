"""Operator-driven account observation. It never types credentials or submits content."""
import argparse
import base64
import os
import subprocess
from pathlib import Path
from urllib.parse import urlsplit
import httpx
from app.services.account_checks import PLATFORMS

def local_api(url):
    u=urlsplit(url)
    if u.scheme not in ('http','https') or u.hostname not in ('127.0.0.1','localhost','::1') or u.username or u.password:
        raise ValueError('仅允许本机业务API')
    return url.rstrip('/')

def capture(page,request,ask=input):
    """Ask before recording, and capture only the visible account header."""
    ask('请在专用浏览器自行登录，并进入能看到账号标识的页面。完成后按回车（不会代填密码）：')
    u=urlsplit(page.url)
    if u.scheme!='https' or u.hostname!=PLATFORMS[request['channel']]['host'] or 'login' in u.path.lower():raise ValueError('页面尚未位于预期创作者后台')
    identity=ask('请输入页面实际显示的稳定账号号或显示名（须与申请的类型一致）：').strip()
    if not identity:raise ValueError('未提供观察到的账号标识')
    if ask('仅保存当前页上方区域截图到本机栖屿供人工核对。请确认其中没有密码、验证码或二维码。输入 YES 同意：')!='YES':
        raise ValueError('未同意保存截图，已停止')
    data=page.screenshot(type='png',clip={'x':0,'y':0,'width':1200,'height':300})
    return {'leaseId':request['leaseId'],'pageUrl':page.url,'pageTitle':page.title()[:120],
            'observedIdentity':identity,'identityKind':request['identityKind'],'loggedIn':True,
            'evidenceConsent':True,'screenshot':base64.b64encode(data).decode()}

def open_manual_login(request,profile,ask=input):
    """Open installed Edge normally for user-operated login, without browser automation."""
    if request['startUrl']!=PLATFORMS[request['channel']]['url']:raise ValueError('起始平台地址不匹配')
    candidates=[Path(os.environ.get(name,''))/'Microsoft'/'Edge'/'Application'/'msedge.exe'
                for name in ('PROGRAMFILES(X86)','PROGRAMFILES','LOCALAPPDATA') if os.environ.get(name)]
    executable=next((p for p in candidates if p.is_file()),None)
    if not executable:raise ValueError('未找到本机Edge')
    subprocess.Popen([str(executable),'--user-data-dir='+str(profile),'--no-first-run','--new-window',request['startUrl']],close_fds=True)
    ask('已用普通Edge打开栖屿专用登录页。请自行登录，完成后先正常关闭该浏览器窗口，再回此终端按回车。不截图、不核实、不发布：')
    return {'accountId':request['accountId'],'state':'manual_login_returned','verified':False,'externalSubmission':False}

def run(check_id,api,token,ask=input,account_id=None,browser_channel='msedge',manual_browser=False):
    if manual_browser and (not account_id or browser_channel!='msedge'):raise ValueError('普通浏览器模式仅支持Edge的登录步骤')
    with httpx.Client(base_url=local_api(api),headers={'Authorization':'Bearer '+token},timeout=30,trust_env=False,follow_redirects=False) as client:
        response=client.get('/publishing/worker/accounts/'+account_id+'/login-context') if account_id else client.post('/publishing/worker/account-checks/'+check_id+'/claim')
        response.raise_for_status();request=response.json()
        if request['startUrl']!=PLATFORMS[request['channel']]['url']:raise ValueError('起始平台地址不匹配')
        # This is a new application-owned profile; personal browser profiles are never read.
        key=request['profileKey']
        if any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-' for c in key):raise ValueError('profile标识无效')
        root=Path(os.getenv('PUBLISHER_PROFILE_DIR',str(Path(__file__).resolve().parents[4]/'runtime'/'browser-profiles'))).resolve()
        profile=root/key;profile.mkdir(parents=True,exist_ok=True)
        if manual_browser:return open_manual_login(request,profile,ask)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            options={} if browser_channel=='chromium' else {'channel':browser_channel}
            browser=p.chromium.launch_persistent_context(str(profile),headless=False,viewport={'width':1200,'height':850},accept_downloads=False,**options)
            try:
                page=browser.pages[0] if browser.pages else browser.new_page()
                family=PLATFORMS[request['channel']]['family']
                def limit_navigation(route):
                    target=urlsplit(route.request.url)
                    if route.request.is_navigation_request() and (target.scheme!='https' or not(target.hostname==family or (target.hostname or '').endswith('.'+family))):route.abort()
                    else:route.continue_()
                browser.route('**/*',limit_navigation)
                page.goto(request['startUrl'],wait_until='domcontentloaded')
                if account_id:
                    ask('请自行在此专用浏览器完成登录。完成后回到本窗口按回车；本步骤不截屏、不核实、不发布：')
                    return {'accountId':account_id,'state':'login_window_closed','verified':False,'externalSubmission':False}
                observation=capture(page,request,ask)
                result=client.post('/publishing/worker/account-checks/'+check_id+'/observe',json=observation)
                result.raise_for_status()
                return {'id':check_id,'state':result.json()['state'],'externalSubmission':False}
            finally:browser.close()

def main():
    parser=argparse.ArgumentParser(description='打开专用Edge进行人工账号核实；不上传素材或发布')
    target=parser.add_mutually_exclusive_group(required=True)
    target.add_argument('--check')
    target.add_argument('--account',help='只打开登录窗口，不截屏或记录已核实')
    parser.add_argument('--api',default='http://127.0.0.1:8000')
    parser.add_argument('--open-login',action='store_true',required=True)
    parser.add_argument('--browser',choices=['chromium','msedge','chrome'],default='msedge')
    parser.add_argument('--manual-browser',action='store_true',help='仅登录：普通Edge启动，不接管浏览器网络或页面')
    args=parser.parse_args();token=os.getenv('PUBLISHER_TOKEN')
    if not token:parser.error('请通过PUBLISHER_TOKEN配置本机执行端凭据')
    try:
        import json
        print(json.dumps(run(args.check,args.api,token,account_id=args.account,browser_channel=args.browser,manual_browser=args.manual_browser),ensure_ascii=False))
    except Exception:parser.exit(1,'核实未完成，请检查本机服务、请求时效或重新申请。未发布内容。\n')

if __name__=='__main__':main()
