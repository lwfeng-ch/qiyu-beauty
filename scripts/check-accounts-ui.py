"""Run from the repository root using the qiyu Conda environment; local fictional data only."""
import json
from pathlib import Path
import httpx
from playwright.sync_api import sync_playwright,expect
Path('runtime').mkdir(exist_ok=True)
BASE='http://127.0.0.1:8000'
api=httpx.Client(base_url=BASE,trust_env=False)
assert api.get('/health').json()['application']=='qiyu'
DEMO='Qiyu-demo-2026!'
TEMP='Demo-temp-pass-2026!'
NEW='Demo-changed-pass-2026!'
USERNAME='demo.frontdesk.test'
owner=api.post('/auth/login',json={'username':'demo.manager','password':DEMO})
assert owner.status_code==200,owner.text
headers={'Authorization':'Bearer '+owner.json()['token']}
assert api.get('/me',headers=headers).json()['id']=='DEMO_M1'
assert api.get('/workspace',headers=headers).json()['store']['sampleData']
checks=[]
def nav(page,name):
 if page.viewport_size['width']<750:page.get_by_role('button',name='展开菜单',exact=True).click()
 group=page.locator('.app-sidebar details').filter(has=page.get_by_text('设置',exact=True))
 if group.get_attribute('open') is None:group.locator('summary').click()
 page.locator('.app-sidebar .nav-button').filter(has_text=name).click()
def login(browser,username,password,width=1440):
 context=browser.new_context(viewport={'width':width,'height':1000});context.set_default_timeout(15000)
 page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:5174/',wait_until='networkidle')
 page.locator('.credential-box summary').click()
 page.get_by_label('登录账号',exact=True).fill(username);page.get_by_label('登录密码',exact=True).fill(password)
 page.get_by_role('button',name='登录工作台',exact=True).click()
 return context,page,errors

def target():return next((p for p in api.get('/personnel',headers=headers).json()['people'] if p['username']==USERNAME),None)
def reset_for_retry(person):
 r=api.post('/personnel/'+person['id']+'/reviews',headers=headers,json={'kind':'reset','version':person['version'],'password':TEMP,'reason':'本机页面联验重试'})
 assert r.status_code==200,r.text
 r=api.post('/personnel/reviews/'+r.json()['id']+'/confirm',headers=headers,json={'requestKey':'ui-retry-'+r.json()['id']});assert r.status_code==200,r.text

with sync_playwright() as p:
 browser=p.chromium.launch(channel='msedge',headless=True)
 context,page,errors=login(browser,'demo.manager',DEMO)
 expect(page.locator('.topbar')).to_be_visible();nav(page,'人员管理')
 expect(page.get_by_role('heading',name='人员管理',exact=True)).to_be_visible()
 prior=target()
 if prior:reset_for_retry(prior)
 else:
  page.get_by_role('button',name='新增人员账号',exact=True).click()
  dialog=page.get_by_role('dialog',name='新增人员账号核对',exact=True)
  dialog.get_by_label('姓名',exact=True).fill('模拟前台同事')
  dialog.get_by_label('登录账号',exact=True).fill(USERNAME)
  dialog.get_by_label('岗位').select_option('manager')
  dialog.get_by_label('临时密码',exact=True).fill(TEMP)
  dialog.get_by_label('操作原因',exact=True).fill('本机页面联验：模拟前台开通')
  dialog.get_by_role('button',name='生成核对单',exact=True).click()
  expect(dialog.get_by_role('heading',name='请核对本次操作')).to_be_visible()
  assert target() is None and TEMP not in dialog.inner_text()
  page.screenshot(path='runtime/accounts-create-review.png',full_page=True)
  dialog.get_by_role('button',name='明确确认新增人员账号',exact=True).click();expect(dialog).to_have_count(0)
  checks.append({'createReviewBeforeWrite':True})
 person=target();assert person['mustChangePassword'] and person['active']
 colleague=next(p for p in api.get('/personnel',headers=headers).json()['people'] if p['id']=='DEMO_M2')
 opened_this_run=not colleague['username']
 if not colleague['username']:
  row=page.locator('.personnel-row').filter(has_text='只读同事')
  row.get_by_role('button',name='开通账号',exact=True).click()
  dialog=page.get_by_role('dialog',name='开通已有人员账号核对',exact=True)
  dialog.get_by_label('登录账号',exact=True).fill('demo.colleague')
  dialog.get_by_label('临时密码',exact=True).fill(TEMP)
  dialog.get_by_label('操作原因',exact=True).fill('本机模拟：已有人员补开账号')
  dialog.get_by_role('button',name='生成核对单',exact=True).click()
  expect(dialog.get_by_role('heading',name='请核对本次操作')).to_be_visible()
  assert TEMP not in dialog.inner_text()
  dialog.get_by_role('button',name='明确确认开通已有人员账号',exact=True).click();expect(dialog).to_have_count(0)
  colleague=next(p for p in api.get('/personnel',headers=headers).json()['people'] if p['id']=='DEMO_M2')
  assert colleague['username']=='demo.colleague' and not colleague['isAccessAdmin']
 assert colleague['id']=='DEMO_M2' and colleague['username']=='demo.colleague' and not colleague['isAccessAdmin']
 checks.append({'openExistingPersonKeepsIdentity':True,'openedThisRun':opened_this_run})
 page.screenshot(path='runtime/accounts-personnel.png',full_page=True)
 nav(page,'操作审计');expect(page.get_by_role('heading',name='操作审计',exact=True)).to_be_visible()
 page.get_by_label('操作类别').select_option('personnel');page.get_by_role('button',name='查询记录',exact=True).click()
 expect(page.locator('.audit-row').first).to_be_visible();page.screenshot(path='runtime/accounts-audit.png',full_page=True)
 checks.append({'managerPersonnelAndAudit':True});assert not errors,errors
 context.close()

 context,page,errors=login(browser,USERNAME,TEMP,390)
 expect(page.get_by_role('heading',name='设置你的新密码')).to_be_visible()
 assert page.locator('.topbar').count()==0
 old=page.evaluate("sessionStorage.getItem('qiyu.token')")
 restricted=api.get('/workspace',headers={'Authorization':'Bearer '+old})
 assert restricted.status_code==403
 page.screenshot(path='runtime/accounts-force-password-mobile.png',full_page=True)
 page.get_by_label('当前密码',exact=True).fill(TEMP);page.get_by_label('新密码',exact=True).fill(NEW)
 page.get_by_label('再次输入新密码',exact=True).fill(NEW)
 page.get_by_role('button',name='保存新密码',exact=True).click()
 expect(page.locator('.topbar')).to_be_visible()
 changed_token=page.evaluate("sessionStorage.getItem('qiyu.token')")
 assert api.get('/me',headers={'Authorization':'Bearer '+old}).status_code==401
 nav(page,'账号安全');expect(page.get_by_role('heading',name='账号安全',exact=True)).to_be_visible()
 assert page.get_by_role('button',name='人员管理',exact=True).count()==0
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 page.screenshot(path='runtime/accounts-security-mobile.png',full_page=True)
 assert not errors,errors;checks.append({'forcedPasswordFlowMobile':True,'oldSessionRevoked':True,'noAdminMenu':True})
 context.close()

 context,page,errors=login(browser,'demo.manager',DEMO)
 expect(page.locator('.topbar')).to_be_visible();nav(page,'人员管理')
 for action,button,expected_active in [('停用人员','停用',False),('启用人员','启用',True),('重置密码','重置密码',True)]:
  row=page.locator('.personnel-row').filter(has_text=USERNAME)
  row.get_by_role('button',name=button,exact=True).click()
  dialog=page.get_by_role('dialog',name=action+'核对',exact=True)
  if action=='重置密码':dialog.get_by_label('临时密码',exact=True).fill(TEMP)
  dialog.get_by_label('操作原因',exact=True).fill('本机模拟：'+action)
  before=target()['version']
  dialog.get_by_role('button',name='生成核对单',exact=True).click()
  expect(dialog.get_by_role('heading',name='请核对本次操作')).to_be_visible()
  assert target()['version']==before and TEMP not in dialog.inner_text()
  expect(dialog).to_contain_text('模拟前台同事')
  dialog.get_by_role('button',name='明确确认'+action,exact=True).click();expect(dialog).to_have_count(0)
  assert target()['active']==expected_active
  assert api.get('/me',headers={'Authorization':'Bearer '+changed_token}).status_code==401
 assert target()['mustChangePassword'] and not errors
 checks.append({'personnelDisableEnableResetWithReview':True,'oldSessionsRemainRevoked':True})
 context.close()

 # The three password identities read the same committed appointment number.
 records={}
 for username in ['demo.manager','demo.staff','demo.customer']:
  context,page,errors=login(browser,username,DEMO,390 if username!='demo.manager' else 1440)
  expect(page.locator('.topbar')).to_be_visible()
  bearer=page.evaluate("sessionStorage.getItem('qiyu.token')")
  records[username]=api.get('/appointments',headers={'Authorization':'Bearer '+bearer}).json()
  page.screenshot(path='runtime/accounts-'+username+'.png',full_page=True)
  if page.viewport_size['width']<750:page.get_by_role('button',name='展开菜单',exact=True).click()
  page.get_by_role('button',name='退出登录',exact=True).click()
  expect(page.locator('.credential-box summary')).to_be_visible()
  assert api.get('/me',headers={'Authorization':'Bearer '+bearer}).status_code==401
  assert not errors,errors;context.close()
 common=set(r['id'] for r in records['demo.manager']) & set(r['id'] for r in records['demo.staff']) & set(r['id'] for r in records['demo.customer'])
 assert common
 checks.append({'threePasswordIdentitiesReadSameAppointment':sorted(common)[0],'logoutRevokesCurrentSession':True})
 browser.close()
Path('runtime/accounts-ui-evidence.json').write_text(json.dumps({'checks':checks,'externalSubmission':False},ensure_ascii=False,indent=2),encoding='utf-8')
print('accounts UI checks passed:',len(checks))
