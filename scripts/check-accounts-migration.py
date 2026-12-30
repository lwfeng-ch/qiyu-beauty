"""Run from the repository root using the qiyu Conda environment; local fictional data only."""
import json,os,subprocess,sys
from pathlib import Path
import psycopg
Path('runtime').mkdir(exist_ok=True)
name='qiyu_accounts_migration_check'
env={**os.environ,'DATABASE_URL':'postgresql+psycopg://qiyu:qiyu_local_only@127.0.0.1:55432/'+name}
# 本地 conda PostgreSQL 轨：幂等创建临时检查库（已存在则跳过）
with psycopg.connect('host=127.0.0.1 port=55432 user=qiyu password=qiyu_local_only dbname=postgres', autocommit=True) as admin:
    if admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone() is None:
        admin.execute('CREATE DATABASE ' + name)
def run(*args,ok=True):
 r=subprocess.run([sys.executable,'-m','alembic',*args],cwd='apps/api',env=env,capture_output=True)
 assert (r.returncode==0)==ok,r.stderr.decode(errors='replace')
 if not ok:assert (b'Account or audit history exists' in r.stderr or b'Role mapping assignments or custom mappings exist' in r.stderr)

def connect():return psycopg.connect('host=127.0.0.1 port=55432 user=qiyu password=qiyu_local_only dbname='+name)
checks={}
try:
 run('upgrade','head');checks['freshUpgrade']=True
 run('downgrade','008');checks['emptyDowngrade']=True
 with connect() as c:
  c.execute("INSERT INTO stores(id,tenant,data) VALUES('LEGACY_STORE','LEGACY','{}')")
  c.execute("INSERT INTO people(id,store,name,role,can_book,data,can_manage_access,access_revision) VALUES('LEGACY_ACTOR','LEGACY_STORE','模拟旧人员','manager',false,'{}',false,1)")
  c.execute("INSERT INTO events(id,actor,kind,data) VALUES('LEGACY','LEGACY_ACTOR','confirmed','{}')")
 run('upgrade','head')
 with connect() as c:
  assert c.execute("SELECT store FROM events WHERE id='LEGACY'").fetchone()[0]=='LEGACY_STORE'
  assert c.execute("SELECT created_at FROM events WHERE id='LEGACY'").fetchone()[0] is None
 checks['legacyStoreBackfillWithoutFakeTime']=True
 subprocess.run([sys.executable,'-m','app.db.demo'],cwd='apps/api',env=env,check=True,capture_output=True)
 for stmt,undo,label in [
  ("UPDATE people SET active=false WHERE id='DEMO_E1'","UPDATE people SET active=true WHERE id='DEMO_E1'",'inactiveGuard'),
  ("UPDATE people SET auth_epoch=2 WHERE id='DEMO_E1'","UPDATE people SET auth_epoch=1 WHERE id='DEMO_E1'",'epochGuard'),
  ("INSERT INTO personnel_reviews(id,store,actor,kind,data,expires) VALUES('CHECK','DEMO_HX','DEMO_M1','create','{}',now())","DELETE FROM personnel_reviews WHERE id='CHECK'",'personnelReviewGuard'),
  ("INSERT INTO logins(token,actor,expires,kind,auth_epoch) VALUES('CHECK','DEMO_M1',now(),'password',1)","DELETE FROM logins WHERE token='CHECK'",'passwordSessionGuard'),
  ("UPDATE events SET created_at=now() WHERE id='LEGACY'","UPDATE events SET created_at=NULL WHERE id='LEGACY'",'timedAuditGuard')]:
  with connect() as c:c.execute(stmt)
  run('downgrade','008',ok=False)
  with connect() as c:c.execute(undo)
  checks[label]=True
 subprocess.run([sys.executable,'-m','app.db.accounts_demo'],cwd='apps/api',env=env,check=True,capture_output=True)
 with connect() as c:
  hashes=c.execute('SELECT username,password_hash FROM accounts ORDER BY username').fetchall()
  assert len(hashes)==4
 subprocess.run([sys.executable,'-m','app.db.accounts_demo'],cwd='apps/api',env=env,check=True,capture_output=True)
 with connect() as c:assert c.execute('SELECT username,password_hash FROM accounts ORDER BY username').fetchall()==hashes
 checks['seedPreservesExistingPasswords']=True
 run('downgrade','008',ok=False);checks['credentialGuard']=True
 with connect() as c:assert c.execute('SELECT version_num FROM alembic_version').fetchone()[0]=='016'
 Path('runtime/accounts-migration-evidence.json').write_text(json.dumps(checks,indent=2),encoding='utf-8')
 print('009 migration and seed checks passed:',len(checks))
finally:
 assert name=='qiyu_accounts_migration_check'
 with psycopg.connect('host=127.0.0.1 port=55432 user=qiyu password=qiyu_local_only dbname=postgres', autocommit=True) as admin:
    admin.execute('DROP DATABASE IF EXISTS ' + name + ' WITH (FORCE)')
