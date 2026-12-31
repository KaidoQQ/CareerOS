// Dedicated OAuth client with drive.file scope, isolated from CareerOS Gmail.
const api = 'https://www.googleapis.com/drive/v3/files/'
export async function drive(env, request = fetch) {
  const auth = await request('https://oauth2.googleapis.com/token', {
    method:'POST', redirect:'manual', body:new URLSearchParams({
      client_id:env.CLIENT_ID, client_secret:env.CLIENT_SECRET,
      refresh_token:env.REFRESH_TOKEN, grant_type:'refresh_token'
    })
  })
  if (auth.status !== 200) throw Error()
  const {access_token} = await auth.json()
  async function get(path) {
    const res = await request(api + path, {redirect:'manual', headers:{Authorization:'Bearer '+access_token}})
    if (res.status !== 200) throw Error()
    return res
  }
  if (!/^[\w-]+$/.test(env.FOLDER)) throw Error()
  const params = new URLSearchParams({q:"'"+env.FOLDER+"' in parents and trashed=false and name='release.json'",
    fields:'files(id,size)',pageSize:'2'})
  const {files} = await (await get('?'+params)).json()
  if (files.length !== 1 || !(Number(files[0].size)<=8192)) throw Error()
  const {manifest,signature,id} = await (await get(files[0].id+'?alt=media')).json()
  if (!/^[\w-]+$/.test(id)) throw Error()
  return {manifest,signature, async open(info,head=false) {
    const meta = await (await get(id+'?fields=parents,trashed,size,sha256Checksum,headRevisionId')).json()
    if (!meta.parents?.includes(env.FOLDER) || meta.trashed || meta.sha256Checksum!==info.sha256 ||
        Number(meta.size)!==info.size || !meta.headRevisionId) throw Error()
    if (head) return
    // Pin the verified revision even if the owner replaces the file during download.
    return (await get(id+'/revisions/'+encodeURIComponent(meta.headRevisionId)+'?alt=media')).body
  }}
}
