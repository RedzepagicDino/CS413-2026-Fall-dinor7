"""In-memory REST storage service for LAMBDA-studio."""
from __future__ import annotations
from datetime import datetime, timezone
from threading import RLock
from uuid import uuid4
from flask import Flask, jsonify, make_response, request, send_from_directory

MAX_SOURCE=100_000; MAX_DESCRIPTION=2_000; MAX_PAGE=100; MAX_CASES=200; MAX_RECORDS=500
class ApiError(Exception):
 def __init__(self,status,code,message,**extra): self.status,self.code,self.message,self.extra=status,code,message,extra
def now(): return datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
def fail(status,code,message,**extra): raise ApiError(status,code,message,**extra)
def check_fields(data, allowed, required=()):
 if not isinstance(data,dict) or set(data)-set(allowed) or any(x not in data for x in required): fail(400,'invalid_request','Invalid request fields')
def text(data,key,required=False,limit=None):
 value=data.get(key,'')
 if required and (not isinstance(value,str) or not value.strip()): fail(400,'invalid_request',f'{key} must be a nonempty string')
 if not isinstance(value,str) or (limit is not None and len(value)>limit): fail(400,'invalid_request',f'Invalid {key}')
 return value.strip() if key=='name' else value
def expected(value):
 if not isinstance(value,dict) or 'kind' not in value: fail(400,'invalid_request','Invalid expected outcome')
 if value.get('kind')=='value' and set(value)=={'kind','value'} and isinstance(value['value'],str): return value
 if value.get('kind')=='error' and set(value)=={'kind','category'} and value.get('category') in ('syntax','type'): return value
 fail(400,'invalid_request','Invalid expected outcome')
class Store:
 def __init__(self): self.programs={}; self.collections={}; self.snapshots={}; self.lock=RLock()
 def _id(self): return str(uuid4())
 def _record(self,name,description,source=None):
  t=now(); r={'id':self._id(),'name':name,'description':description,'created_at':t,'updated_at':t,'revision':1}
  if source is not None:r['source']=source
  return r
 def _etag(self,r): return f'"{r["revision"]}"'
 def _match(self,r):
  tag=request.headers.get('If-Match')
  if tag is None: fail(428,'invalid_request','If-Match is required')
  if tag!=self._etag(r): fail(409,'revision_conflict','Revision conflict',current_revision=r['revision'])
 def _unique(self,records,name,ignore=None):
  if any(x['name']==name and x['id']!=ignore for x in records.values()): fail(409,'duplicate_name','Name already exists')
 def create_program(self,d):
  check_fields(d,('name','source','description'),('name','source')); name=text(d,'name',True); src=text(d,'source',True,MAX_SOURCE); desc=text(d,'description',limit=MAX_DESCRIPTION)
  with self.lock:
   if len(self.programs)>=MAX_RECORDS: fail(409,'capacity_limit','Program capacity reached')
   self._unique(self.programs,name); r=self._record(name,desc,src); self.programs[r['id']]=r; return r.copy()
 def get_program(self,i):
  with self.lock:
   if i not in self.programs: fail(404,'record_not_found','Program not found')
   return self.programs[i].copy()
 def update_program(self,i,d):
  check_fields(d,('name','source','description'),('name','source')); name=text(d,'name',True); src=text(d,'source',True,MAX_SOURCE); desc=text(d,'description',limit=MAX_DESCRIPTION)
  with self.lock:
   r=self.programs.get(i)
   if not r: fail(404,'record_not_found','Program not found')
   self._match(r); self._unique(self.programs,name,i); r.update(name=name,source=src,description=desc,updated_at=now(),revision=r['revision']+1); return r.copy()
 def delete_program(self,i):
  with self.lock:
   r=self.programs.get(i)
   if not r: fail(404,'record_not_found','Program not found')
   self._match(r); del self.programs[i]
 def _collection_copy(self,r): return {**r,'cases':[x.copy() for x in r['cases']]}
 def create_collection(self,d):
  check_fields(d,('name','description'),('name',)); name=text(d,'name',True); desc=text(d,'description',limit=MAX_DESCRIPTION)
  with self.lock:
   if len(self.collections)>=MAX_RECORDS: fail(409,'capacity_limit','Collection capacity reached')
   self._unique(self.collections,name); r=self._record(name,desc); r['cases']=[]; self.collections[r['id']]=r; return self._collection_copy(r)
 def get_collection(self,i):
  with self.lock:
   r=self.collections.get(i)
   if not r: fail(404,'record_not_found','Collection not found')
   return self._collection_copy(r)
 def update_collection(self,i,d):
  check_fields(d,('name','description'),('name',)); name=text(d,'name',True); desc=text(d,'description',limit=MAX_DESCRIPTION)
  with self.lock:
   r=self.collections.get(i)
   if not r: fail(404,'record_not_found','Collection not found')
   self._match(r); self._unique(self.collections,name,i); r.update(name=name,description=desc,updated_at=now(),revision=r['revision']+1); return self._collection_copy(r)
 def delete_collection(self,i):
  with self.lock:
   r=self.collections.get(i)
   if not r: fail(404,'record_not_found','Collection not found')
   self._match(r); del self.collections[i]
 def mutate_case(self,ci,case_id,d=None):
  with self.lock:
   r=self.collections.get(ci)
   if not r: fail(404,'record_not_found','Collection not found')
   self._match(r)
   if d is None:
    cases=[x for x in r['cases'] if x['id']!=case_id]
    if len(cases)==len(r['cases']): fail(404,'record_not_found','Case not found')
    r['cases']=cases
   else:
    check_fields(d,('name','source','expected','description'),('name','source','expected')); name=text(d,'name',True); src=text(d,'source',True,MAX_SOURCE); desc=text(d,'description',limit=MAX_DESCRIPTION); exp=expected(d['expected'])
    if any(x['name']==name and x['id']!=case_id for x in r['cases']): fail(409,'duplicate_name','Case name already exists')
    if case_id is None:
     if len(r['cases'])>=MAX_CASES: fail(409,'capacity_limit','Case capacity reached')
     r['cases'].append({'id':self._id(),'name':name,'source':src,'expected':exp,'description':desc})
    else:
     found=next((x for x in r['cases'] if x['id']==case_id),None)
     if not found: fail(404,'record_not_found','Case not found')
     found.update(name=name,source=src,expected=exp,description=desc)
   r.update(updated_at=now(),revision=r['revision']+1); return self._collection_copy(r)
 def listing(self,kind):
  records=self.programs if kind=='programs' else self.collections; cursor=request.args.get('cursor'); limit=request.args.get('limit','50')
  try: limit=int(limit)
  except ValueError: fail(400,'invalid_request','limit must be an integer')
  if not 1<=limit<=MAX_PAGE: fail(400,'invalid_request',f'limit must be 1 through {MAX_PAGE}')
  with self.lock:
   if cursor:
    snap=self.snapshots.get(cursor)
    if not snap or snap['kind']!=kind: fail(400,'invalid_request','Invalid cursor')
   else:
    token=self._id(); vals=sorted(records.values(),key=lambda x:(x['created_at'],x['id'])); snap={'kind':kind,'items':[self._collection_copy(x) if kind=='collections' else x.copy() for x in vals],'offset':0}; self.snapshots[token]=snap
   items=snap['items'][snap['offset']:snap['offset']+limit]; snap['offset']+=len(items)
   next_cursor=cursor or token
   if snap['offset']>=len(snap['items']): self.snapshots.pop(next_cursor,None); next_cursor=None
   return {'items':items,'next_cursor':next_cursor}
def create_app(store=None):
 app=Flask(__name__,static_folder='static'); app.config['MAX_CONTENT_LENGTH']=MAX_SOURCE+10_000; app.store=store or Store()
 @app.errorhandler(ApiError)
 def api_error(e): return jsonify(error={'code':e.code,'message':e.message,**e.extra}),e.status
 @app.errorhandler(413)
 def too_large(e): return jsonify(error={'code':'invalid_request','message':'Request body too large'}),413
 @app.errorhandler(404)
 def missing(e): return jsonify(error={'code':'record_not_found','message':'Record or route not found'}),404
 @app.errorhandler(405)
 def method(e): return jsonify(error={'code':'invalid_request','message':'Method not allowed'}),405
 @app.errorhandler(Exception)
 def internal(e): return jsonify(error={'code':'internal_error','message':'Internal server error'}),500
 def body():
  if not request.is_json: fail(415,'invalid_request','Content-Type must be application/json')
  try: return request.get_json()
  except Exception: fail(400,'invalid_request','Malformed JSON')
 def entity(key,r,status=200):
  response=make_response(jsonify({key:r}),status); response.headers['ETag']=app.store._etag(r); return response
 @app.get('/api/v1/health')
 def health(): return jsonify(status='ok',version='1.0')
 @app.route('/api/v1/programs',methods=['POST','GET'])
 def programs(): return entity('program',app.store.create_program(body()),201) if request.method=='POST' else jsonify(app.store.listing('programs'))
 @app.route('/api/v1/programs/<ident>',methods=['GET','PUT','DELETE'])
 def program(ident):
  if request.method=='GET': return entity('program',app.store.get_program(ident))
  if request.method=='PUT': return entity('program',app.store.update_program(ident,body()))
  app.store.delete_program(ident); return ('',204)
 @app.route('/api/v1/collections',methods=['POST','GET'])
 def collections(): return entity('collection',app.store.create_collection(body()),201) if request.method=='POST' else jsonify(app.store.listing('collections'))
 @app.route('/api/v1/collections/<ident>',methods=['GET','PUT','DELETE'])
 def collection(ident):
  if request.method=='GET': return entity('collection',app.store.get_collection(ident))
  if request.method=='PUT': return entity('collection',app.store.update_collection(ident,body()))
  app.store.delete_collection(ident); return ('',204)
 @app.route('/api/v1/collections/<ident>/cases',methods=['POST'])
 def cases(ident): return entity('collection',app.store.mutate_case(ident,None,body()),201)
 @app.route('/api/v1/collections/<ident>/cases/<case>',methods=['PUT','DELETE'])
 def case(ident,case): return entity('collection',app.store.mutate_case(ident,case,body())) if request.method=='PUT' else entity('collection',app.store.mutate_case(ident,case))
 @app.get('/')
 def ui(): return send_from_directory(app.static_folder,'index.html')
 @app.get('/<path:asset>')
 def static_asset(asset):
  if asset in ('app.js','adapter.js'): return send_from_directory(app.static_folder,asset)
  fail(404,'record_not_found','Record or route not found')
 return app
if __name__=='__main__': create_app().run(port=8000)
