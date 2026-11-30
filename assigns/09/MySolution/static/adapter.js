/* All REST details live here rather than throughout the studio UI. */
class StorageAdapter {
  async request(path, options={}) {
    const response=await fetch('/api/v1'+path,{...options,headers:{'Content-Type':'application/json',...(options.headers||{})}});
    const payload=response.status===204?null:await response.json();
    if(!response.ok){const error=new Error(payload.error.message);error.status=response.status;error.payload=payload;throw error}
    return {body:payload,etag:response.headers.get('ETag')};
  }
  listPrograms(){return this.request('/programs')} listCollections(){return this.request('/collections')}
  createProgram(data){return this.request('/programs',{method:'POST',body:JSON.stringify(data)})}
  getProgram(id){return this.request('/programs/'+id)}
  saveProgram(id,data,etag){return this.request('/programs/'+id,{method:'PUT',headers:{'If-Match':etag},body:JSON.stringify(data)})}
  deleteProgram(id,etag){return this.request('/programs/'+id,{method:'DELETE',headers:{'If-Match':etag}})}
  createCollection(data){return this.request('/collections',{method:'POST',body:JSON.stringify(data)})}
  getCollection(id){return this.request('/collections/'+id)}
  saveCollection(id,data,etag){return this.request('/collections/'+id,{method:'PUT',headers:{'If-Match':etag},body:JSON.stringify(data)})}
  deleteCollection(id,etag){return this.request('/collections/'+id,{method:'DELETE',headers:{'If-Match':etag}})}
  addCase(id,data,etag){return this.request(`/collections/${id}/cases`,{method:'POST',headers:{'If-Match':etag},body:JSON.stringify(data)})}
  saveCase(id,caseId,data,etag){return this.request(`/collections/${id}/cases/${caseId}`,{method:'PUT',headers:{'If-Match':etag},body:JSON.stringify(data)})}
  deleteCase(id,caseId,etag){return this.request(`/collections/${id}/cases/${caseId}`,{method:'DELETE',headers:{'If-Match':etag}})}
}
window.storageAdapter=new StorageAdapter();
