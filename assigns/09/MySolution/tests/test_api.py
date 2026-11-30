import threading
import unittest
from app import create_app
class ApiTests(unittest.TestCase):
 def setUp(self): self.c=create_app().test_client()
 def call(self,method,path,data=None,etag=None):
  h={'Content-Type':'application/json'} if data is not None else {}
  if etag:h['If-Match']=etag
  return self.c.open(path,method=method,json=data,headers=h)
 def program(self,name='p',source='1+2'):
  r=self.call('POST','/api/v1/programs',{'name':name,'source':source});return r.json['program'],r.headers['ETag']
 def collection(self,name='c'):
  r=self.call('POST','/api/v1/collections',{'name':name});return r.json['collection'],r.headers['ETag']
 def test_health_content_and_invalid(self):
  self.assertEqual(self.c.get('/api/v1/health').status_code,200);self.assertEqual(self.call('POST','/api/v1/programs',{'name':'','source':''}).status_code,400);self.assertEqual(self.c.post('/api/v1/programs',data='x',content_type='text/plain').status_code,415)
 def test_program_crud_revisions_and_conflict(self):
  p,tag=self.program(); self.assertEqual(p['revision'],1)
  self.assertEqual(self.c.get('/api/v1/programs/'+p['id']).headers['ETag'],tag)
  self.assertEqual(self.call('PUT','/api/v1/programs/'+p['id'],{'name':'p2','source':'42'},tag).json['program']['revision'],2)
  self.assertEqual(self.call('PUT','/api/v1/programs/'+p['id'],{'name':'bad','source':'0'},tag).status_code,409)
  self.assertEqual(self.call('DELETE','/api/v1/programs/'+p['id'],etag='"2"').status_code,204)
 def test_duplicates_and_pagination_snapshot(self):
  self.program('a');self.assertEqual(self.call('POST','/api/v1/programs',{'name':' a ','source':'x'}).status_code,409)
  self.program('b'); first=self.c.get('/api/v1/programs?limit=1').json;self.program('c'); second=self.c.get('/api/v1/programs?limit=1&cursor='+first['next_cursor']).json
  self.assertEqual([x['name'] for x in first['items']+second['items']],['a','b'])
 def test_collections_cases_order_and_preconditions(self):
  c,tag=self.collection();self.assertEqual(self.call('POST',f'/api/v1/collections/{c["id"]}/cases',{'name':'one','source':'1','expected':{'kind':'value','value':'1'}},tag).status_code,201)
  got=self.c.get('/api/v1/collections/'+c['id']);case=got.json['collection']['cases'][0]; tag=got.headers['ETag']
  self.assertEqual(self.call('PUT',f'/api/v1/collections/{c["id"]}/cases/{case["id"]}',{'name':'one','source':'2','expected':{'kind':'error','category':'type'}},tag).status_code,200)
  self.assertEqual(self.call('DELETE',f'/api/v1/collections/{c["id"]}/cases/{case["id"]}').status_code,428)
 def test_not_found_unknown_fields_and_no_partial_mutation(self):
  self.assertEqual(self.c.get('/api/v1/programs/nope').status_code,404);p,tag=self.program();r=self.call('PUT','/api/v1/programs/'+p['id'],{'name':'new','source':'2','junk':1},tag);self.assertEqual(r.status_code,400);self.assertEqual(self.c.get('/api/v1/programs/'+p['id']).json['program']['name'],'p')
 def test_case_update_and_delete_collection(self):
  c,tag=self.collection(); r=self.call('POST',f'/api/v1/collections/{c["id"]}/cases',{'name':'x','source':'1','expected':{'kind':'value','value':'1'}},tag); case=r.json['collection']['cases'][0]
  r=self.call('PUT',f'/api/v1/collections/{c["id"]}/cases/{case["id"]}',{'name':'x2','source':'2','expected':{'kind':'value','value':'2'}},r.headers['ETag']);self.assertEqual(r.json['collection']['cases'][0]['name'],'x2')
  self.assertEqual(self.call('DELETE','/api/v1/collections/'+c['id'],etag=r.headers['ETag']).status_code,204);self.assertEqual(self.c.get('/api/v1/collections/'+c['id']).status_code,404)
 def test_malformed_json_and_oversized_source(self):
  self.assertEqual(self.c.post('/api/v1/programs',data='{',content_type='application/json').status_code,400)
  self.assertEqual(self.call('POST','/api/v1/programs',{'name':'big','source':'x'*100001}).status_code,400)
 def test_concurrent_same_revision_has_one_winner(self):
  p,tag=self.program(); outcomes=[]
  def update(n):
   client=self.c.application.test_client(); outcomes.append(client.put('/api/v1/programs/'+p['id'],json={'name':'p'+str(n),'source':'1'},headers={'If-Match':tag}).status_code)
  threads=[threading.Thread(target=update,args=(n,)) for n in (1,2)]
  [x.start() for x in threads];[x.join() for x in threads]
  self.assertEqual(sorted(outcomes),[200,409])
