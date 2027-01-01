import {drive} from './drive.mjs'
const bytes = s => Uint8Array.from(atob(s), c => c.charCodeAt(0))
const hex = data => Array.from(data, b => b.toString(16).padStart(2, '0')).join('')
export async function hash(s) {
  return hex(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s))))
}

async function release(env) {
  const {manifest, signature, open} = await drive(env)
  const raw = bytes(manifest)
  const key = await crypto.subtle.importKey('raw', bytes(env.PUBLIC_KEY), 'Ed25519', false, ['verify'])
  if (!await crypto.subtle.verify('Ed25519', key, bytes(signature), raw)) throw Error()
  const info = JSON.parse(new TextDecoder().decode(raw))
  if (!/^\d+\.\d+\.\d+-beta\.\d+$/.test(info.version) ||
      info.file !== 'CareerOS-' + info.version + '-windows-x64.exe' ||
      !/^[a-f0-9]{64}$/.test(info.sha256) || !Number.isSafeInteger(info.size) || info.size <= 0) throw Error()
  return {feed: {manifest, signature}, info, open}
}

const sources = new Set(['linkedin','reddit','devto','github','hn','producthunt','other'])

async function count(env,event,source) {
  await env.DB.prepare(
    "INSERT INTO daily_counts(day,event,source,total) VALUES(date('now'),?,?,1) " +
    "ON CONFLICT(day,event,source) DO UPDATE SET total=total+1"
  ).bind(event,source).run()
}

async function handle(req, env, ctx) {
  const path = new URL(req.url).pathname
  const headers = {'Cache-Control':'private, no-store', 'X-Content-Type-Options':'nosniff'}
  const fail = status => new Response('Download unavailable', {status, headers})
  if (new URL(req.url).protocol !== 'https:') return fail(403)
  const ip = req.headers.get('CF-Connecting-IP')
  const allowed = async () => ip && (await env.LIMIT.limit({key:path + ':' + ip})).success
  if (path === '/release' && req.method === 'GET') {
    if (!await allowed()) return fail(429)
    const {feed, info, open} = await release(env)
    await open(info,true)
    // Older deployments and missing migrations must still serve signed downloads.
    try {
      await env.DB.prepare('SELECT 1 FROM applications LIMIT 1').first()
      headers['X-CareerOS-Applications'] = '1'
    } catch { /* Leave applications disabled until D1 is ready. */ }
    return Response.json(feed, {headers})
  }
  if (!['/exchange','/download','/applications','/counts'].includes(path) || req.headers.get('Origin') !== env.SITE_ORIGIN)
    return fail(403)
  headers['Access-Control-Allow-Origin'] = env.SITE_ORIGIN
  if (req.method === 'OPTIONS') return new Response(null, {status:204, headers:{
    ...headers, 'Access-Control-Allow-Methods':'POST', 'Access-Control-Allow-Headers':'Content-Type'
  }})
  if (req.method !== 'POST') return fail(405)
  if (!await allowed()) return fail(429)
  const length = Number(req.headers.get('Content-Length'))
  if (!(length > 0 && length <= 2048)) return fail(413)
  const now = Math.floor(Date.now()/1000)
  const type = req.headers.get('Content-Type')?.split(';')[0]
  const optOut = req.headers.get('Sec-GPC') === '1' || req.headers.get('DNT') === '1'
  if (path === '/counts') {
    if (type !== 'text/plain' || length > 32 || new URL(req.url).search) return fail(400)
    const [event,source,...extra] = (await req.text()).split(':')
    if (extra.length || !['home','beta','demo_click'].includes(event) || !sources.has(source))
      return fail(400)
    if (!optOut) await count(env,event,source)
    return new Response(null,{status:204,headers})
  }
  if (path === '/applications') {
    if (type !== 'application/json') return fail(415)
    const data = await req.json().catch(() => null)
    if (data?.consent !== true || typeof data.name !== 'string' ||
        typeof data.email !== 'string' || typeof data.intro !== 'string' ||
        typeof (data.github ?? '') !== 'string') return fail(400)
    const name = data.name.trim()
    const email = data.email.trim().toLowerCase()
    const intro = data.intro.trim()
    const github = (data.github ?? '').trim().replace(/^https:\/\/github\.com\//i, '').replace(/\/$/, '')
    if (!name || name.length > 80 || /[\x00-\x1f]/.test(name) ||
        !/^[!-~]{3,254}$/.test(email) || !/^[^\s@\x00-\x1f]+@[^\s@\x00-\x1f]+\.[^\s@\x00-\x1f]+$/.test(email) ||
        intro.length < 10 || intro.length > 300 || intro.includes('\0') ||
        (data.github?.trim() && !/^[a-z0-9](?:-?[a-z0-9]){0,38}$/i.test(github)) ||
        github.length > 39) return fail(400)
    const saved = await env.DB.prepare(
      'INSERT INTO applications(email,name,github,intro,consented,expires) VALUES(?,?,?,?,?,?) ' +
      'ON CONFLICT(email) DO NOTHING'
    ).bind(email,name,github,intro,now,now + 30*86400).run()
    if (!optOut && saved.meta?.changes === 1 && sources.has(data.source)) {
      // Never change the response or retry the application on a counter failure.
      ctx.waitUntil(count(env,'application',data.source).catch(() => {}))
    }
    return new Response(null, {status:202, headers})
  }
  if (path === '/exchange') {
    if (type !== 'application/json') return fail(415)
    const data = await req.json().catch(() => null)
    if (typeof data?.email !== 'string' || typeof data.code !== 'string') return fail(403)
    const email = data.email.trim().toLowerCase()
    const code = data.code.replaceAll('-', '').trim().toLowerCase()
    if (!/^[!-~]{1,254}$/.test(email) || !/^[a-f0-9]{32}$/.test(code)) return fail(403)
    const invite = await env.DB.prepare('SELECT id FROM invites WHERE digest=? AND expires>?')
      .bind(await hash(email + '\0' + code),now).first()
    if (!invite) return fail(403)
    const {info} = await release(env)
    if (data.artifact !== info.sha256) return fail(409)
    const ticket = hex(crypto.getRandomValues(new Uint8Array(32)))
    await env.DB.prepare('INSERT INTO tickets VALUES(?,?,?,?)')
      .bind(await hash(ticket),invite.id,info.sha256,now+90).run()
    return Response.json({ticket},{headers})
  }
  if (type !== 'application/x-www-form-urlencoded') return fail(415)
  const ticket = new URLSearchParams(await req.text()).get('ticket')
  if (!/^[a-f0-9]{64}$/.test(ticket)) return fail(403)
  const row = await env.DB.prepare(
    'DELETE FROM tickets WHERE digest=? AND expires>? AND invite IN (SELECT id FROM invites WHERE expires>?) RETURNING artifact'
  ).bind(await hash(ticket),now,now).first()
  if (!row) return fail(403)
  const {info,open} = await release(env)
  if (row.artifact !== info.sha256) return fail(409)
  return new Response(await open(info),{headers:{...headers,'Content-Type':'application/octet-stream',
    'Content-Length':String(info.size),'Content-Disposition':'attachment; filename="'+info.file+'"'}})
}

export default {
  async fetch(req,env,ctx) {
    try { return await handle(req,env,ctx) }
    catch { return new Response('Unavailable',{status:503,headers:{'Cache-Control':'no-store'}}) }
  },
  async scheduled(event,env) {
    await env.DB.batch(['tickets','invites','applications'].map(table =>
      env.DB.prepare('DELETE FROM '+table+' WHERE expires<=unixepoch()')))
    await env.DB.prepare("DELETE FROM daily_counts WHERE day < date('now','-89 days')").run()
  }
}
