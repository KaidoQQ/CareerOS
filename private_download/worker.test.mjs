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
    DB:{prepare:sql=>({first:()=>db.prepare(sql).get(),bind:(...args)=>({first:()=>db.prepare(sql).get(...args),run:()=>db.prepare(sql).run(...args)})})}}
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
  assert.equal((await feed()).headers.get('X-CareerOS-Applications'),'1')
  db.exec('DROP TABLE applications')
  assert.equal((await feed()).headers.get('X-CareerOS-Applications'),null)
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

test('applications are private, expire and never grant access', async () => {
  const db = new DatabaseSync(':memory:')
  db.exec(readFileSync(new URL('./schema.sql',import.meta.url),'utf8'))
  const env = {
    SITE_ORIGIN:'https://test.example', LIMIT:{limit:async()=>({success:true})},
    DB:{prepare:sql=>({bind:(...args)=>({run:()=>db.prepare(sql).run(...args)}),run:()=>db.prepare(sql).run()}), batch:items=>items.forEach(stmt=>stmt.run())}
  }
  const value = {email:'Tester@example.org', name:'Taylor', intro:'Testing job filters',
    github:'https://github.com/test-user',consent:true}
  const submit = (changes={},origin=env.SITE_ORIGIN) => {
    const body = JSON.stringify({...value,...changes})
    return worker.fetch(new Request('https://worker.example/applications',{method:'POST',body,
      headers:{Origin:origin,'Content-Length':String(Buffer.byteLength(body)),
        'Content-Type':'application/json','CF-Connecting-IP':'192.0.2.1'}}),env)
  }
  assert.equal((await submit({},'https://wrong.example')).status,403)
  for (const bad of [{intro:' '},{name:[]},{github:'https://github.com.evil.example/user'},
                     {email:'bad'},{email:'é@example.org'},{consent:false},{intro:'a'.repeat(301)}])
    assert.equal((await submit(bad)).status,400)
  assert.equal((await submit({intro:'a'.repeat(3000)})).status,413)
  assert.equal((await submit()).status,202)
  assert.equal((await submit({email:'tester@example.org',name:'Overwrite'})).status,202)
  const rows = db.prepare('SELECT * FROM applications').all()
  assert.equal(rows.length,1)
  assert.equal(rows[0].name,'Taylor')
  assert.equal(rows[0].github,'test-user')
  assert.equal(rows[0].expires-rows[0].consented,30*86400)
  assert.equal(db.prepare('SELECT * FROM invites').all().length,0)
  db.exec('UPDATE applications SET expires=0')
  await worker.scheduled({},env)
  assert.equal(db.prepare('SELECT * FROM applications').all().length,0)
  env.LIMIT.limit=async()=>({success:false})
  assert.equal((await submit()).status,429)
  db.close()
})

test('daily counts accept only fixed buckets, never block beta requests and expire', async () => {
  const db = new DatabaseSync(':memory:')
  db.exec(readFileSync(new URL('./schema.sql',import.meta.url),'utf8'))
  const env = {
    SITE_ORIGIN:'https://test.example', LIMIT:{limit:async()=>({success:true})},
    DB:{prepare:sql=>({
      bind:(...values)=>({run:()=>({meta:db.prepare(sql).run(...values)})}),
      run:()=>db.prepare(sql).run()
    }),batch:items=>items.forEach(stmt=>stmt.run())}
  }
  const tasks = []
  const ctx = {waitUntil:task=>tasks.push(task)}
  const send = (body,headers={},path='/counts') => worker.fetch(
    new Request('https://worker.example'+path, {method:'POST',body,headers:{
      Origin:env.SITE_ORIGIN,'Content-Length':String(Buffer.byteLength(body)),
      'Content-Type':path==='/applications'?'application/json':'text/plain',
      'CF-Connecting-IP':'192.0.2.1',...headers}}),env,ctx)
  for (const invalid of ['application:linkedin','home:someone@example.org','demo_click:github:x'])
    assert.equal((await send(invalid)).status,400)
  assert.equal((await send('home:linkedin',{Origin:'https://bad.example'})).status,403)
  for (const headers of [{},{},{DNT:'1'},{'Sec-GPC':'1'}])
    assert.equal((await send('home:linkedin',headers)).status,204)
  const apply = email => send(JSON.stringify({name:'Test',email,consent:true,
      intro:'Testing job filters',source:'linkedin'}),{},'/applications')
  for (let i=0;i<2;i++) assert.equal((await apply('qa@example.org')).status,202)
  await Promise.all(tasks)
  assert.deepEqual(db.prepare('SELECT event,source,total FROM daily_counts ORDER BY event')
    .all().map(row=>Object.values(row)),[['application','linkedin',1],['home','linkedin',2]])
  db.exec("UPDATE daily_counts SET day=date('now','-90 days')")
  await worker.scheduled({},env)
  assert.equal(db.prepare('SELECT * FROM daily_counts').all().length,0)
  db.exec('DROP TABLE daily_counts')
  assert.equal((await apply('second@example.org')).status,202)
  await Promise.all(tasks)
  assert.equal(db.prepare('SELECT * FROM applications').all().length,2)
  db.close()
})
