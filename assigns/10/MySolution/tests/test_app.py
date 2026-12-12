import os, tempfile, unittest
from app.main import create_app
class AppTests(unittest.TestCase):
 def setUp(self):
  self.path=tempfile.NamedTemporaryFile(suffix='.sqlite3',delete=False).name; self.app=create_app(self.path); self.app.testing=True; self.a=self.app.test_client(); self.b=self.app.test_client()
 def tearDown(self): os.unlink(self.path)
 def csrf(self,c): return c.get('/api/v1/auth/csrf').json['csrf_token']
 def login(self,c,name):
  pw='a password with enough length!'; c.post('/api/v1/auth/register',json={'username':name,'password':pw},headers={'X-CSRF-Token':self.csrf(c)}); return c.post('/api/v1/auth/login',json={'username':name,'password':pw},headers={'X-CSRF-Token':self.csrf(c)}).json['csrf_token']
 def test_protected_crud_and_isolation(self):
  ta=self.login(self.a,'alice'); self.login(self.b,'bobby'); r=self.a.post('/api/v1/programs',json={'name':'secret','source':'1'},headers={'X-CSRF-Token':ta}); self.assertEqual(r.status_code,201); ident=r.json['program']['id']; self.assertNotIn('owner_id',r.json['program']); self.assertEqual(self.b.get('/api/v1/programs/'+ident).status_code,404)
 def test_csrf_and_missing_session_are_rejected(self):
  self.assertEqual(self.a.post('/api/v1/programs',json={'name':'x','source':'1'}).status_code,401); token=self.login(self.a,'alice'); self.assertEqual(self.a.post('/api/v1/programs',json={'name':'x','source':'1'}).status_code,403); self.assertEqual(self.a.post('/api/v1/programs',json={'name':'x','source':'1'},headers={'X-CSRF-Token':token}).status_code,201)
 def test_password_and_generic_login_errors(self):
  token=self.csrf(self.a); self.assertEqual(self.a.post('/api/v1/auth/register',json={'username':'alice','password':'short'},headers={'X-CSRF-Token':token}).status_code,400); token=self.csrf(self.a); self.a.post('/api/v1/auth/register',json={'username':'alice','password':'a password with enough length!'},headers={'X-CSRF-Token':token}); token=self.csrf(self.a); wrong=self.a.post('/api/v1/auth/login',json={'username':'alice','password':'wrong password long enough!'},headers={'X-CSRF-Token':token}); token=self.csrf(self.a); unknown=self.a.post('/api/v1/auth/login',json={'username':'bobby','password':'wrong password long enough!'},headers={'X-CSRF-Token':token}); self.assertEqual((wrong.status_code,wrong.json),(unknown.status_code,unknown.json))
 def test_data_survives_new_application_instance(self):
  token=self.login(self.a,'alice'); self.a.post('/api/v1/programs',json={'name':'persist','source':'42'},headers={'X-CSRF-Token':token}); second=create_app(self.path).test_client(); token=self.csrf(second); login=second.post('/api/v1/auth/login',json={'username':'alice','password':'a password with enough length!'},headers={'X-CSRF-Token':token}); self.assertEqual(login.status_code,200); self.assertEqual(second.get('/api/v1/programs').json['items'][0]['name'],'persist')
