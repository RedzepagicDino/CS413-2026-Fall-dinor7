class AuthAdapter{
 constructor(){this.csrf=null;this.user=null}
 async bootstrap(){let r=await fetch('/api/v1/auth/csrf',{credentials:'same-origin'});let b=await r.json();this.csrf=b.csrf_token}
 async request(path,options={}){let unsafe=!['GET','HEAD'].includes(options.method||'GET');if(unsafe&&!this.csrf)await this.bootstrap();let r=await fetch('/api/v1'+path,{credentials:'same-origin',...options,headers:{'Content-Type':'application/json',...(unsafe?{'X-CSRF-Token':this.csrf}:{}),...(options.headers||{})}});let b=r.status===204?null:await r.json();if(!r.ok){let e=new Error(b?.error?.message||'Request failed');e.status=r.status;e.body=b;throw e}if(b?.csrf_token)this.csrf=b.csrf_token;return b}
 async me(){try{this.user=(await this.request('/auth/me')).user;if(this.user)await this.bootstrap()}catch(e){if(e.status!==401)throw e;this.user=null}return this.user}
 login(username,password){return this.request('/auth/login',{method:'POST',body:JSON.stringify({username,password})})}
 register(username,password){return this.request('/auth/register',{method:'POST',body:JSON.stringify({username,password})})}
 logout(){return this.request('/auth/logout',{method:'POST'})}
}
class StorageAdapter{
 constructor(auth){this.auth=auth}
 async request(path,options={}){let body=await this.auth.request(path,options);return {body,etag:body?null:null}}
 async entity(path,options={}){let unsafe=!['GET','HEAD'].includes(options.method||'GET');if(unsafe&&!this.auth.csrf)await this.auth.bootstrap();let r=await fetch('/api/v1'+path,{credentials:'same-origin',...options,headers:{'Content-Type':'application/json',...(unsafe?{'X-CSRF-Token':this.auth.csrf}:{}),...(options.headers||{})}});let b=r.status===204?null:await r.json();if(!r.ok){let e=new Error(b?.error?.message||'Request failed');e.status=r.status;throw e}return {body:b,etag:r.headers.get('ETag')}}
 listPrograms(){return this.entity('/programs')} listCollections(){return this.entity('/collections')}
 createProgram(d){return this.entity('/programs',{method:'POST',body:JSON.stringify(d)})}getProgram(i){return this.entity('/programs/'+i)}saveProgram(i,d,t){return this.entity('/programs/'+i,{method:'PUT',headers:{'If-Match':t},body:JSON.stringify(d)})}deleteProgram(i,t){return this.entity('/programs/'+i,{method:'DELETE',headers:{'If-Match':t}})}
 createCollection(d){return this.entity('/collections',{method:'POST',body:JSON.stringify(d)})}getCollection(i){return this.entity('/collections/'+i)}saveCollection(i,d,t){return this.entity('/collections/'+i,{method:'PUT',headers:{'If-Match':t},body:JSON.stringify(d)})}deleteCollection(i,t){return this.entity('/collections/'+i,{method:'DELETE',headers:{'If-Match':t}})}
 addCase(i,d,t){return this.entity(`/collections/${i}/cases`,{method:'POST',headers:{'If-Match':t},body:JSON.stringify(d)})}saveCase(i,c,d,t){return this.entity(`/collections/${i}/cases/${c}`,{method:'PUT',headers:{'If-Match':t},body:JSON.stringify(d)})}deleteCase(i,c,t){return this.entity(`/collections/${i}/cases/${c}`,{method:'DELETE',headers:{'If-Match':t}})}
} window.authAdapter=new AuthAdapter();window.storageAdapter=new StorageAdapter(authAdapter);
