import {test} from 'node:test'
import assert from 'node:assert/strict'
import {DatabaseSync} from 'node:sqlite'
import {readFileSync} from 'node:fs'
import worker,{hash} from './worker.mjs'

test('private beta delivery',async t=>{
  const db=new DatabaseSync(':memory:')
  db.exec(readFileSync(new URL('./schema.sql',import.meta.url),'utf8'))
  const keys=await crypto.subtle.generateKey('Ed25519',true,['sign','verify'])
  const env={SITE_ORIGIN:'https://test.example',FOLDER:'private',LIMIT:{limit:async()=>({success:true})},
    PUBLIC_KEY:Buffer.from(await crypto.subtle.exportKey('raw',keys.publicKey)).toString('base64'),
    DB:{prepare:sql=>({bind:(...args)=>({first:()=>db.prepare(sql).get(...args),run:()=>db.prepare(sql).run(...args)})})}}
  const file='CareerOS-1.0.0-beta.3-windows-x64.exe', sha256=await hash('demo')
  const raw=Buffer.from(JSON.stringify({version:'1.0.0-beta.3',file,size:4,sha256}))
  const pointer={manifest:raw.toString('base64'),signature:Buffer.from(await crypto.subtle.sign('Ed25519',keys.privateKey,raw)).toString('base64'),id:'asset'}
  const meta={size:'4',sha256Checksum:sha256,parents:['private'],headRevisionId:'rev'}
  t.mock.method(globalThis,'fetch',async (url,options)=>{
    assert.equal(options.redirect,'manual')
    if(url.includes('oauth2.googleapis.com'))return Response.json({access_token:'dummy'})
    if(url.includes('files/?'))return Response.json({files:[{id:'p',size:500}]})
    if(url.includes('/p?'))return Response.json(pointer)
    if(url.includes('/asset?'))return Response.json(meta)
    assert.ok(url.endsWith('/asset/revisions/rev?alt=media'))
    return new Response('demo')
  })
  const data={email:'Test@example.org',code:'a'.repeat(32),artifact:sha256}
  const digest=await hash(data.email.toLowerCase()+'\0'+data.code)
  db.prepare("INSERT INTO invites VALUES('id',?,unixepoch()+600)").run(digest)
  function post(path,body,origin=env.SITE_ORIGIN){
    return worker.fetch(new Request('https://worker.example/'+path,{method:'POST',body,headers:{
      Origin:origin,'CF-Connecting-IP':'192.0.2.1','Content-Length':String(body.length),
      'Content-Type':path==='exchange'?'application/json':'application/x-www-form-urlencoded'}}),env)
  }
  const exchange=(args={},origin)=>post('exchange',JSON.stringify({...data,...args}),origin)
  const ticket=async()=> (await (await exchange()).json()).ticket
  const get=token=>post('download','ticket='+token)
  const feed=()=>worker.fetch(new Request('https://worker.example/release',{headers:{'CF-Connecting-IP':'192.0.2.1'}}),env)
  assert.equal((await worker.fetch(new Request('http://worker.example/release'),env)).status,403)
  assert.deepEqual(Object.keys(await (await feed()).json()),['manifest','signature'])
  assert.equal((await exchange({},'https://unknown.example')).status,403)
  assert.equal((await exchange({email:'other@example.org'})).status,403)
  assert.equal((await exchange({code:'b'.repeat(32)})).status,403)
  assert.equal((await exchange({artifact:'old'})).status,409)
  const token=await ticket()
  const responses=await Promise.all([get(token),get(token)])
  assert.deepEqual(responses.map(r=>r.status).sort(),[200,403])
  const ok=responses.find(r=>r.ok)
  assert.ok(ok.headers.get('Content-Disposition').includes(file))
  assert.equal(await ok.text(),'demo')
  const expired=await ticket()
  db.exec('UPDATE tickets SET expires=0')
  assert.equal((await get(expired)).status,403)
  const revoked=await ticket()
  db.exec('UPDATE invites SET expires=0')
  assert.equal((await exchange()).status,403)
  db.exec('DELETE FROM invites')
  assert.equal((await get(revoked)).status,403)
  meta.sha256Checksum='bad'
  assert.equal((await feed()).status,503)
  meta.sha256Checksum=sha256
  pointer.signature='AA=='
  assert.equal((await feed()).status,503)
  env.LIMIT.limit=async()=>({success:false})
  assert.equal((await exchange()).status,429)
  db.close()
})
