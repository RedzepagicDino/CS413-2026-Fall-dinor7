"""Password-authenticated, durable LAMBDA-studio API.

The route layer owns HTTP concerns. SQLiteStore owns all transactions and never
executes LAMBDA source; /rpc is intentionally a separate language service.
"""
from __future__ import annotations
import base64, hashlib, hmac, os, re, secrets, sqlite3, time, unicodedata
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from flask import Flask, g, jsonify, make_response, request, send_from_directory

MAX_SOURCE=100_000; MAX_DESCRIPTION=2_000; MAX_PAGE=100; MAX_CASES=200; MAX_RECORDS=500
USERNAME=re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,31}$")
BLOCKLIST={"passwordpassword","correcthorsebatterystaple","letmeinletmein","123456789012345","qwertyuiopasdfg"}
SESSION_IDLE=30*60; SESSION_ABSOLUTE=12*60*60; CSRF_TTL=10*60
PASSWORD_HASHER=PasswordHasher(time_cost=2,memory_cost=19456,parallelism=1,hash_len=32,salt_len=16)

class ApiError(Exception):
 def __init__(self,status,code,message,**extra): self.status,self.code,self.message,self.extra=status,code,message,extra
def fail(status,code,message,**extra): raise ApiError(status,code,message,**extra)
def iso(): return datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
def epoch(): return int(time.time())
def digest(value): return hashlib.sha256(value.encode()).hexdigest()
def opaque(): return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b'=').decode()
def normalize_username(value):
 if not isinstance(value,str): fail(400,'invalid_request','Invalid registration details.')
 value=value.strip()
 if not USERNAME.fullmatch(value): fail(400,'invalid_request','Username must be 3–32 ASCII letters, digits, underscores, or hyphens and start with a letter or digit.')
 return value, value.casefold()
def normalize_password(value):
 if not isinstance(value,str): fail(400,'invalid_request','Password does not meet the password policy.')
 value=unicodedata.normalize('NFC',value)
 if not 15<=len(value)<=256: fail(400,'invalid_request','Password must contain 15–256 Unicode characters.')
 if value.casefold() in BLOCKLIST: fail(400,'invalid_request','Choose a less common password or passphrase.')
 return value
def parse_json():
 if not request.is_json: fail(415,'invalid_request','Content-Type must be application/json.')
 data=request.get_json(silent=True)
 if not isinstance(data,dict): fail(400,'invalid_request','Malformed JSON request.')
 return data
def only(data,allowed,required=()):
 if set(data)-set(allowed) or any(k not in data for k in required): fail(400,'invalid_request','Invalid request fields.')
def text(data,key,required=False,limit=None):
 value=data.get(key,'')
 if required and (not isinstance(value,str) or not value.strip()): fail(400,'invalid_request',f'{key} must be a nonempty string.')
 if not isinstance(value,str) or (limit is not None and len(value)>limit): fail(400,'invalid_request',f'Invalid {key}.')
 return value.strip() if key=='name' else value
def expected(value):
 if isinstance(value,dict) and value.get('kind')=='value' and set(value)=={'kind','value'} and isinstance(value.get('value'),str): return value
 if isinstance(value,dict) and value.get('kind')=='error' and set(value)=={'kind','category'} and value.get('category') in ('syntax','type'): return value
 fail(400,'invalid_request','Invalid expected outcome.')

SCHEMA="""
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS accounts (id TEXT PRIMARY KEY, username TEXT NOT NULL, username_key TEXT NOT NULL UNIQUE, password_verifier TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (token_hash TEXT PRIMARY KEY, account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, csrf_hash TEXT NOT NULL, created_at INTEGER NOT NULL, last_activity INTEGER NOT NULL, expires_at INTEGER NOT NULL, absolute_expires_at INTEGER NOT NULL, revoked_at INTEGER);
CREATE TABLE IF NOT EXISTS csrf_contexts (context_hash TEXT PRIMARY KEY, token_hash TEXT NOT NULL, expires_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS attempts (scope TEXT PRIMARY KEY, failures INTEGER NOT NULL, blocked_until INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS programs (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES accounts(id), name TEXT NOT NULL, description TEXT NOT NULL, source TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, revision INTEGER NOT NULL, UNIQUE(owner_id,name));
CREATE TABLE IF NOT EXISTS collections (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES accounts(id), name TEXT NOT NULL, description TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL, revision INTEGER NOT NULL, UNIQUE(owner_id,name));
CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE, position INTEGER NOT NULL, name TEXT NOT NULL, description TEXT NOT NULL, source TEXT NOT NULL, expected_kind TEXT NOT NULL, expected_value TEXT, UNIQUE(collection_id,name), UNIQUE(collection_id,position));
CREATE TABLE IF NOT EXISTS snapshots (token_hash TEXT PRIMARY KEY, owner_id TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL, offset INTEGER NOT NULL, expires_at INTEGER NOT NULL);
"""

class SQLiteStore:
 def __init__(self,path):
  self.path=str(path); Path(self.path).parent.mkdir(parents=True,exist_ok=True)
  with self.connect() as db:
   db.executescript(SCHEMA); db.execute('PRAGMA journal_mode=WAL'); db.execute('PRAGMA synchronous=FULL'); db.execute('INSERT OR IGNORE INTO schema_migrations VALUES(1,?)',(iso(),))
 def connect(self):
  db=sqlite3.connect(self.path,timeout=10,isolation_level=None); db.row_factory=sqlite3.Row; db.execute('PRAGMA foreign_keys=ON'); return db
 @contextmanager
 def transaction(self):
  db=self.connect()
  try:
   db.execute('BEGIN IMMEDIATE'); yield db; db.commit()
  except Exception: db.rollback(); raise
  finally: db.close()
 def _one(self,db,sql,args=()): return db.execute(sql,args).fetchone()
 def create_account(self,username,password):
  display,key=normalize_username(username); secret=normalize_password(password); ident=str(uuid4()); stamp=iso()
  try:
   with self.transaction() as db: db.execute('INSERT INTO accounts VALUES (?,?,?,?,?,?)',(ident,display,key,PASSWORD_HASHER.hash(secret),stamp,stamp))
  except sqlite3.IntegrityError: pass
  return {'message':'If eligible, the account is ready to sign in.'}
 def rate_ok(self,keys):
  with self.connect() as db:
   for key in keys:
    row=self._one(db,'SELECT blocked_until FROM attempts WHERE scope=?',(key,))
    if row and row['blocked_until']>epoch(): fail(429,'rate_limited','Too many attempts. Try again shortly.')
 def record_attempt(self,keys,success):
  with self.transaction() as db:
   for key in keys:
    old=self._one(db,'SELECT failures FROM attempts WHERE scope=?',(key,)); failures=0 if success else min((old['failures'] if old else 0)+1,8); until=0 if success else (epoch()+min(60,2**failures) if failures>=3 else 0)
    db.execute('INSERT INTO attempts(scope,failures,blocked_until) VALUES(?,?,?) ON CONFLICT(scope) DO UPDATE SET failures=excluded.failures,blocked_until=excluded.blocked_until',(key,failures,until))
 def account_for_login(self,username,password):
  try: _,key=normalize_username(username); secret=normalize_password(password)
  except ApiError: fail(401,'invalid_credentials','Invalid username or password.')
  with self.connect() as db: row=self._one(db,'SELECT * FROM accounts WHERE username_key=?',(key,))
  try: ok=bool(row) and PASSWORD_HASHER.verify(row['password_verifier'],secret)
  except (VerificationError,InvalidHashError): ok=False
  if not ok: fail(401,'invalid_credentials','Invalid username or password.')
  return dict(row)
 def make_session(self,account_id,db=None):
  raw,csrf=opaque(),opaque(); now=epoch(); own=db is None
  if own: db=self.connect()
  db.execute('INSERT INTO sessions VALUES (?,?,?,?,?,?,?,NULL)',(digest(raw),account_id,digest(csrf),now,now,now+SESSION_IDLE,now+SESSION_ABSOLUTE))
  if own: db.commit(); db.close()
  return raw,csrf
 def session(self,raw):
  if not raw: return None
  now=epoch()
  with self.transaction() as db:
   row=self._one(db,'SELECT s.*,a.username FROM sessions s JOIN accounts a ON a.id=s.account_id WHERE token_hash=?',(digest(raw),))
   if not row or row['revoked_at'] or row['expires_at']<now or row['absolute_expires_at']<now: return None
   db.execute('UPDATE sessions SET last_activity=?,expires_at=? WHERE token_hash=?',(now,min(now+SESSION_IDLE,row['absolute_expires_at']),row['token_hash']))
   return dict(row)
 def revoke(self,raw):
  with self.transaction() as db: db.execute('UPDATE sessions SET revoked_at=? WHERE token_hash=?',(epoch(),digest(raw)))
 def change_password(self,account_id,current,new,current_raw):
  current=normalize_password(current); new=normalize_password(new)
  with self.transaction() as db:
   row=self._one(db,'SELECT password_verifier FROM accounts WHERE id=?',(account_id,))
   try: valid=PASSWORD_HASHER.verify(row['password_verifier'],current)
   except (VerificationError,InvalidHashError): valid=False
   if not valid: fail(401,'invalid_credentials','Current password is incorrect.')
   db.execute('UPDATE accounts SET password_verifier=?,updated_at=? WHERE id=?',(PASSWORD_HASHER.hash(new),iso(),account_id)); db.execute('UPDATE sessions SET revoked_at=? WHERE account_id=?',(epoch(),account_id)); return self.make_session(account_id,db)
 def csrf_bootstrap(self):
  context,token=opaque(),opaque()
  with self.transaction() as db: db.execute('DELETE FROM csrf_contexts WHERE expires_at<?',(epoch(),)); db.execute('INSERT INTO csrf_contexts VALUES (?,?,?)',(digest(context),digest(token),epoch()+CSRF_TTL))
  return context,token
 def refresh_session_csrf(self,raw):
  record=self.session(raw)
  if not record: return None
  token=opaque()
  with self.transaction() as db: db.execute('UPDATE sessions SET csrf_hash=? WHERE token_hash=? AND revoked_at IS NULL',(digest(token),digest(raw)))
  return token
 def csrf_ok(self,session_raw,header,context_raw):
  origin=request.headers.get('Origin')
  # Cloudflare terminates public HTTPS before forwarding to this local Flask
  # process over HTTP.  Use its forwarded scheme when comparing Origins so a
  # genuine HTTPS browser request is not mistaken for a cross-site request.
  scheme=request.headers.get('X-Forwarded-Proto',request.scheme).split(',',1)[0].strip()
  configured=f'{scheme}://{request.host}'
  if origin and origin!=configured: return False
  if not isinstance(header,str) or not header: return False
  with self.connect() as db:
   if session_raw:
    row=self._one(db,'SELECT csrf_hash FROM sessions WHERE token_hash=?',(digest(session_raw),)); return bool(row and hmac.compare_digest(row['csrf_hash'],digest(header)))
   row=self._one(db,'SELECT token_hash FROM csrf_contexts WHERE context_hash=? AND expires_at>=?',(digest(context_raw or ''),epoch())); return bool(row and hmac.compare_digest(row['token_hash'],digest(header)))
 def _etag(self,row): return f'"{row["revision"]}"'
 def public(self,row):
  row=dict(row); row.pop('owner_id',None); return row
 def _owned(self,db,table,ident,owner):
  row=self._one(db,f'SELECT * FROM {table} WHERE id=? AND owner_id=?',(ident,owner))
  if not row: fail(404,'record_not_found','Record not found.')
  return row
 def _match(self,row):
  if request.headers.get('If-Match') is None: fail(428,'precondition_required','If-Match is required.')
  if request.headers['If-Match']!=self._etag(row): fail(409,'revision_conflict','Revision conflict.',current_revision=row['revision'])
 def program(self,owner,ident=None,data=None,delete=False):
  with self.transaction() as db:
   if ident is None:
    name=text(data,'name',True); source=text(data,'source',True,MAX_SOURCE); description=text(data,'description',limit=MAX_DESCRIPTION); count=self._one(db,'SELECT count(*) c FROM programs WHERE owner_id=?',(owner,))['c']
    if count>=MAX_RECORDS: fail(409,'capacity_limit','Program capacity reached.')
    stamp=iso(); r={'id':str(uuid4()),'owner_id':owner,'name':name,'source':source,'description':description,'created_at':stamp,'updated_at':stamp,'revision':1}; db.execute('INSERT INTO programs VALUES (:id,:owner_id,:name,:description,:source,:created_at,:updated_at,:revision)',r); return self.public(r)
   row=self._owned(db,'programs',ident,owner)
   if data is None: return self.public(row)
   self._match(row)
   if delete: db.execute('DELETE FROM programs WHERE id=?',(ident,)); return None
   name=text(data,'name',True); source=text(data,'source',True,MAX_SOURCE); description=text(data,'description',limit=MAX_DESCRIPTION)
   try: db.execute('UPDATE programs SET name=?,source=?,description=?,updated_at=?,revision=revision+1 WHERE id=?',(name,source,description,iso(),ident))
   except sqlite3.IntegrityError: fail(409,'duplicate_name','Name already exists.')
   return self.public(self._owned(db,'programs',ident,owner))
 def collection(self,owner,ident=None,data=None,delete=False):
  with self.transaction() as db:
   if ident is None:
    name=text(data,'name',True); description=text(data,'description',limit=MAX_DESCRIPTION); count=self._one(db,'SELECT count(*) c FROM collections WHERE owner_id=?',(owner,))['c']
    if count>=MAX_RECORDS: fail(409,'capacity_limit','Collection capacity reached.')
    stamp=iso(); r={'id':str(uuid4()),'owner_id':owner,'name':name,'description':description,'created_at':stamp,'updated_at':stamp,'revision':1};
    try: db.execute('INSERT INTO collections VALUES (:id,:owner_id,:name,:description,:created_at,:updated_at,:revision)',r)
    except sqlite3.IntegrityError: fail(409,'duplicate_name','Name already exists.')
    return self.collection_view(db,r)
   row=self._owned(db,'collections',ident,owner)
   if data is None: return self.collection_view(db,dict(row))
   self._match(row)
   if delete: db.execute('DELETE FROM collections WHERE id=?',(ident,)); return None
   name=text(data,'name',True); description=text(data,'description',limit=MAX_DESCRIPTION)
   try: db.execute('UPDATE collections SET name=?,description=?,updated_at=?,revision=revision+1 WHERE id=?',(name,description,iso(),ident))
   except sqlite3.IntegrityError: fail(409,'duplicate_name','Name already exists.')
   return self.collection_view(db,dict(self._owned(db,'collections',ident,owner)))
 def collection_view(self,db,row):
  cases=[]
  for x in db.execute('SELECT * FROM cases WHERE collection_id=? ORDER BY position',(row['id'],)):
   d=dict(x); kind=d.pop('expected_kind'); d['expected']={'kind':kind, ('value' if kind=='value' else 'category'):d.pop('expected_value')}; cases.append(d)
  row.pop('owner_id',None); row['cases']=cases; return row
 def mutate_case(self,owner,collection_id,case_id,data=None,delete=False):
  with self.transaction() as db:
   collection=self._owned(db,'collections',collection_id,owner); self._match(collection)
   existing=self._one(db,'SELECT * FROM cases WHERE id=? AND collection_id=?',(case_id,collection_id)) if case_id else None
   if case_id and not existing: fail(404,'record_not_found','Record not found.')
   if delete: db.execute('DELETE FROM cases WHERE id=?',(case_id,))
   else:
    name=text(data,'name',True); source=text(data,'source',True,MAX_SOURCE); description=text(data,'description',limit=MAX_DESCRIPTION); exp=expected(data['expected'])
    if case_id: db.execute('UPDATE cases SET name=?,source=?,description=?,expected_kind=?,expected_value=? WHERE id=?',(name,source,description,exp['kind'],exp.get('value',exp.get('category')),case_id))
    else:
     count=self._one(db,'SELECT count(*) c FROM cases WHERE collection_id=?',(collection_id,))['c'];
     if count>=MAX_CASES: fail(409,'capacity_limit','Case capacity reached.')
     db.execute('INSERT INTO cases VALUES (?,?,?,?,?,?,?,?)',(str(uuid4()),collection_id,count,name,description,source,exp['kind'],exp.get('value',exp.get('category'))))
   db.execute('UPDATE collections SET updated_at=?,revision=revision+1 WHERE id=?',(iso(),collection_id)); return self.collection_view(db,dict(self._owned(db,'collections',collection_id,owner)))
 def list(self,owner,kind):
  table='programs' if kind=='programs' else 'collections'; cursor=request.args.get('cursor'); limit=request.args.get('limit','50')
  try: limit=int(limit)
  except ValueError: fail(400,'invalid_request','limit must be an integer.')
  if not 1<=limit<=MAX_PAGE: fail(400,'invalid_request','limit must be 1 through 100.')
  with self.transaction() as db:
   if cursor:
    row=self._one(db,'SELECT * FROM snapshots WHERE token_hash=? AND owner_id=? AND kind=? AND expires_at>=?',(digest(cursor),owner,kind,epoch()))
    if not row: fail(400,'invalid_request','Invalid cursor.')
    import json; items=json.loads(row['payload']); offset=row['offset']; token=cursor
   else:
    import json; rows=[dict(x) for x in db.execute(f'SELECT * FROM {table} WHERE owner_id=? ORDER BY created_at,id',(owner,))]; items=[self.collection_view(db,x) for x in rows] if kind=='collections' else [{k:v for k,v in x.items() if k!='owner_id'} for x in rows]; offset=0; token=opaque(); db.execute('INSERT INTO snapshots VALUES (?,?,?,?,?,?)',(digest(token),owner,kind,json.dumps(items),0,epoch()+300))
   page=items[offset:offset+limit]; offset+=len(page)
   if offset>=len(items): db.execute('DELETE FROM snapshots WHERE token_hash=?',(digest(token),)); next_token=None
   else: db.execute('UPDATE snapshots SET offset=? WHERE token_hash=?',(offset,digest(token))); next_token=token
   return {'items':page,'next_cursor':next_token}

def create_app(database_path=None):
 root=Path(__file__).resolve().parents[1]; db_path=database_path or os.environ.get('LAMBDA_DB',root/'data'/'lambda_studio.sqlite3')
 cookie_name='__Host-lambda_session' if os.environ.get('LAMBDA_HTTPS')=='1' else 'lambda_session'
 app=Flask(__name__,static_folder=str(root/'static')); app.config.update(MAX_CONTENT_LENGTH=MAX_SOURCE+10000,SESSION_COOKIE_NAME=cookie_name); app.store=SQLiteStore(db_path)
 def session_raw(): return request.cookies.get(app.config['SESSION_COOKIE_NAME'])
 def throttle_keys(prefix,username=''):
  return [prefix+':account:'+str(username).strip().casefold(),prefix+':network:'+str(request.remote_addr or 'unknown')]
 def require_auth():
  record=app.store.session(session_raw())
  if not record: fail(401,'authentication_required','Sign in to continue.')
  g.account={'id':record['account_id'],'username':record['username']}; return record
 def require_csrf(preauth=False):
  raw=None if preauth else session_raw(); context=request.cookies.get('lambda_csrf_context') if preauth else None
  if not app.store.csrf_ok(raw,request.headers.get('X-CSRF-Token'),context): fail(403,'csrf_failed','Request security check failed.')
 def local_loopback(): return request.host.split(':',1)[0] in ('127.0.0.1','localhost','::1')
 def cookie(response,raw): response.set_cookie(app.config['SESSION_COOKIE_NAME'],raw,httponly=True,samesite='Lax',secure=not local_loopback(),path='/'); return response
 @app.errorhandler(ApiError)
 def api_error(e): return jsonify(error={'code':e.code,'message':e.message,**e.extra}),e.status
 @app.errorhandler(413)
 def big(e): return jsonify(error={'code':'invalid_request','message':'Request body too large.'}),413
 @app.errorhandler(Exception)
 def internal(e): app.logger.exception('Unhandled request'); return jsonify(error={'code':'internal_error','message':'Internal server error.'}),500
 @app.get('/api/v1/health')
 def health(): return jsonify(status='ok',version='1.0')
 @app.post('/rpc')
 def rpc():
  if request.mimetype!='application/json': return jsonify(error='Content-Type must be application/json'),415
  try:
   from rpc_service import handle_payload
   status,payload=handle_payload(request.get_json(force=False,silent=False))
   return ('',status) if payload is None else jsonify(payload),status
  except Exception: return jsonify(jsonrpc='2.0',id=None,error={'code':-32700,'message':'Parse error'}),200
 @app.get('/api/v1/auth/csrf')
 def csrf():
  token=app.store.refresh_session_csrf(session_raw())
  if token: return jsonify(csrf_token=token,expires_in=CSRF_TTL)
  context,token=app.store.csrf_bootstrap(); response=jsonify(csrf_token=token,expires_in=CSRF_TTL); response.set_cookie('lambda_csrf_context',context,httponly=True,samesite='Lax',secure=not local_loopback(),path='/'); return response
 @app.post('/api/v1/auth/register')
 def register():
  require_csrf(True); data=parse_json(); only(data,('username','password'),('username','password')); keys=throttle_keys('register',data['username']); app.store.rate_ok(keys)
  try: result=app.store.create_account(data['username'],data['password']); app.store.record_attempt(keys,True); return jsonify(result),201
  except ApiError: app.store.record_attempt(keys,False); raise
 @app.post('/api/v1/auth/login')
 def login():
  require_csrf(True); data=parse_json(); only(data,('username','password'),('username','password')); keys=throttle_keys('login',data['username']); app.store.rate_ok(keys)
  try: account=app.store.account_for_login(data['username'],data['password']); app.store.record_attempt(keys,True)
  except ApiError: app.store.record_attempt(keys,False); raise
  raw,token=app.store.make_session(account['id']); return cookie(jsonify(user={'id':account['id'],'username':account['username']},csrf_token=token),raw)
 @app.post('/api/v1/auth/logout')
 def logout():
  require_auth(); require_csrf(); app.store.revoke(session_raw()); response=make_response('',204); response.delete_cookie(app.config['SESSION_COOKIE_NAME'],path='/'); return response
 @app.get('/api/v1/auth/me')
 def me(): require_auth(); return jsonify(user=g.account)
 @app.put('/api/v1/auth/password')
 def password():
  require_auth(); require_csrf(); data=parse_json(); only(data,('current_password','new_password'),('current_password','new_password')); raw,token=app.store.change_password(g.account['id'],data['current_password'],data['new_password'],session_raw()); return cookie(jsonify(message='Password changed.',csrf_token=token),raw)
 def entity(key,value,status=200):
  response=make_response(jsonify({key:value}),status); response.headers['ETag']=app.store._etag(value); return response
 @app.route('/api/v1/programs',methods=['GET','POST'])
 def programs():
  require_auth();
  if request.method=='GET': return jsonify(app.store.list(g.account['id'],'programs'))
  require_csrf(); data=parse_json(); only(data,('name','source','description'),('name','source')); return entity('program',app.store.program(g.account['id'],data=data),201)
 @app.route('/api/v1/programs/<ident>',methods=['GET','PUT','DELETE'])
 def program(ident):
  require_auth()
  if request.method=='GET': return entity('program',app.store.program(g.account['id'],ident))
  require_csrf()
  if request.method=='DELETE': app.store.program(g.account['id'],ident,{},True); return '',204
  data=parse_json(); only(data,('name','source','description'),('name','source')); return entity('program',app.store.program(g.account['id'],ident,data))
 @app.route('/api/v1/collections',methods=['GET','POST'])
 def collections():
  require_auth()
  if request.method=='GET': return jsonify(app.store.list(g.account['id'],'collections'))
  require_csrf(); data=parse_json(); only(data,('name','description'),('name',)); return entity('collection',app.store.collection(g.account['id'],data=data),201)
 @app.route('/api/v1/collections/<ident>',methods=['GET','PUT','DELETE'])
 def collection(ident):
  require_auth()
  if request.method=='GET': return entity('collection',app.store.collection(g.account['id'],ident))
  require_csrf()
  if request.method=='DELETE': app.store.collection(g.account['id'],ident,{},True); return '',204
  data=parse_json(); only(data,('name','description'),('name',)); return entity('collection',app.store.collection(g.account['id'],ident,data))
 @app.post('/api/v1/collections/<ident>/cases')
 def cases(ident):
  require_auth(); require_csrf(); data=parse_json(); only(data,('name','source','expected','description'),('name','source','expected')); return entity('collection',app.store.mutate_case(g.account['id'],ident,None,data),201)
 @app.route('/api/v1/collections/<ident>/cases/<case_id>',methods=['PUT','DELETE'])
 def case(ident,case_id):
  require_auth(); require_csrf()
  if request.method=='DELETE': return entity('collection',app.store.mutate_case(g.account['id'],ident,case_id,delete=True))
  data=parse_json(); only(data,('name','source','expected','description'),('name','source','expected')); return entity('collection',app.store.mutate_case(g.account['id'],ident,case_id,data))
 @app.get('/')
 @app.get('/signin')
 @app.get('/register')
 def studio(): return send_from_directory(app.static_folder,'index.html')
 @app.get('/favicon.ico')
 def favicon(): return ('',204)
 @app.get('/studio/<path:asset>')
 def assets(asset): return send_from_directory(app.static_folder,asset)
 return app
