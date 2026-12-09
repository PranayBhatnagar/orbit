/* Orbit · API Runner. A small, local Postman: collections, environments with {{variables}},
   params/headers/body/auth, history, cURL import/export and Postman collection import.
   Requests are sent by the Orbit backend, so CORS never applies and localhost APIs work. */
(function () {
'use strict'
const T = window.OrbitTools
const { E, icon, I } = T
const ROOT = () => document.getElementById('tab-apirunner')
const $ = (s) => ROOT().querySelector(s)
const $$ = (s) => Array.from(ROOT().querySelectorAll(s))
const LS = 'orbit.apirunner.v1'
const METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS']
const blank = () => ({ method: 'GET', url: '', params: [], headers: [], body: { type: 'none', text: '', form: [] },
  auth: { type: 'none', token: '', username: '', password: '', key: '', value: '', in: 'header' },
  settings: { timeout: 30, follow_redirects: true, verify_ssl: true } })
const S = {
  built: false, state: { collections: [], envs: [] }, side: 'collections', envId: null, activeCol: null,
  req: { id: null, collection_id: null, name: 'New request', spec: blank() }, dirty: false,
  tab: 'params', resTab: 'body', bodyView: 'pretty', res: null, sending: false, history: [], open: {},
}

const prefs = () => { try { return JSON.parse(localStorage.getItem(LS) || '{}') } catch (_) { return {} } }
const savePrefs = () => localStorage.setItem(LS, JSON.stringify({ envId: S.envId, draft: S.dirty || !S.req.id ? S.req : null, lastId: S.req.id, open: S.open }))

function shell() {
  return `
  <div class="tl-head">
    <div><div class="tl-eyebrow">Tools</div><div class="page-title">API Runner</div></div>
    <div class="tl-actions">
      <select id="ar-env" title="Environment for {{variables}}"></select>
      <button class="btn btn-ghost btn-sm" data-act="envs">Environments</button>
      <div class="tl-menu-wrap"><button class="btn btn-ghost btn-sm" data-act="import-menu">${icon(I.upload, 14)}Import${icon(I.down, 13)}</button>
        <div class="tl-menu" id="ar-import"><button data-act="import-curl">Paste a cURL command</button><button data-act="import-postman">Postman collection (.json)</button></div></div>
    </div>
  </div>
  <div class="ar-layout">
    <aside class="card ar-side">
      <div class="tl-seg full" id="ar-side-tabs"><button data-side="collections">Collections</button><button data-side="history">History</button></div>
      <div id="ar-side-body" class="ar-side-body"></div>
    </aside>
    <section class="ar-main">
      <div class="ar-namebar">
        <input id="ar-name" spellcheck="false" maxlength="200">
        <span class="ar-dirty" id="ar-dirty"></span>
        <span class="grow"></span>
        <button class="btn btn-ghost btn-sm" data-act="new-req">${icon(I.plus, 13)}New</button>
        <button class="btn btn-ghost btn-sm" data-act="curl-out">${icon(I.copy, 13)}cURL</button>
        <button class="btn btn-ghost btn-sm" data-act="save" title="Save (Ctrl+S)">${icon(I.save, 13)}Save</button>
      </div>
      <div class="ar-urlbar">
        <select id="ar-method">${METHODS.map(m => `<option>${m}</option>`).join('')}</select>
        <input id="ar-url" spellcheck="false" placeholder="https://api.example.com/users/{{userId}}  (or paste a cURL command)">
        <button class="btn btn-primary" id="ar-send" data-act="send" title="Send (Ctrl+Enter)">${icon(I.send, 14)}Send</button>
      </div>
      <div class="tl-tabs small" id="ar-tabs">
        <button data-tab="params">Params</button><button data-tab="headers">Headers</button><button data-tab="body">Body</button>
        <button data-tab="auth">Auth</button><button data-tab="settings">Settings</button>
      </div>
      <div class="ar-req card" id="ar-req"></div>
      <div class="ar-res card" id="ar-res"></div>
    </section>
  </div>`
}

// ── sidebar ──
const mcls = (m) => 'm-' + String(m || 'GET').toLowerCase()
function renderSide() {
  $$('#ar-side-tabs button').forEach(b => b.classList.toggle('on', b.dataset.side === S.side))
  const box = $('#ar-side-body')
  if (S.side === 'history') {
    box.innerHTML = `<div class="ar-side-actions"><span class="tl-faint tl-tiny">Last ${S.history.length} requests</span><span class="grow"></span>${S.history.length ? '<button class="tl-link" data-act="clear-history">Clear</button>' : ''}</div>` +
      (S.history.length ? S.history.map(h => `<button class="ar-hist" data-hist="${h.id}">
        <span class="ar-m ${mcls(h.method)}">${E(h.method)}</span><span class="u" title="${E(h.url)}">${E(h.url.replace(/^https?:\/\//, ''))}</span>
        <span class="st ${stClass(h.status)}">${h.status || 'ERR'}</span><span class="tm">${T.ago(h.created_at)}</span></button>`).join('')
        : '<div class="tl-empty">Requests you send show up here.</div>')
    return
  }
  const cols = S.state.collections
  box.innerHTML = `<div class="ar-side-actions"><button class="tl-link" data-act="new-col">${icon(I.plus, 13)}Collection</button></div>` +
    (cols.length ? cols.map(c => {
      const open = S.open[c.id] !== false
      return `<div class="ar-col ${S.activeCol === c.id ? 'active' : ''}">
        <div class="ar-col-head" data-col="${c.id}"><span class="caret ${open ? 'open' : ''}">${icon(I.down, 12)}</span><span class="nm">${E(c.name)}</span><span class="n">${c.requests.length}</span>
          <span class="ar-col-act"><button title="New request here" data-newin="${c.id}">${icon(I.plus, 12)}</button><button title="Rename" data-rencol="${c.id}">${icon(I.edit, 12)}</button><button title="Delete" data-delcol="${c.id}">${icon(I.trash, 12)}</button></span></div>
        ${open ? c.requests.map(r => `<div class="ar-reqitem ${S.req.id === r.id ? 'on' : ''}" data-open="${r.id}">
          <span class="ar-m ${mcls(r.method)}">${E(r.method === 'DELETE' ? 'DEL' : r.method === 'OPTIONS' ? 'OPT' : r.method)}</span><span class="nm" title="${E(r.url)}">${E(r.name)}</span>
          <button class="del" title="Delete request" data-delreq="${r.id}">${icon(I.x, 12)}</button></div>`).join('') || '<div class="tl-empty small">Empty. Save a request here.</div>' : ''}
      </div>`
    }).join('') : '<div class="tl-empty">Create a collection, or just send a request and save it later.</div>')
}
const stClass = (s) => !s ? 'bad' : s < 300 ? 'ok' : s < 400 ? 'info' : s < 500 ? 'warn' : 'bad'

async function refreshState() {
  S.state = await api('GET', '/api-runner/state')
  const sel = $('#ar-env')
  sel.innerHTML = '<option value="">No environment</option>' + S.state.envs.map(e => `<option value="${e.id}">${E(e.name)}</option>`).join('')
  if (!S.state.envs.find(e => e.id === S.envId)) S.envId = null
  sel.value = S.envId || ''
  renderSide()
}
async function refreshHistory() { try { S.history = await api('GET', '/api-runner/history?limit=100') } catch (_) { S.history = [] } if (S.side === 'history') renderSide() }

// ── request editor ──
function loadRequest(req, keepDirty) {
  S.req = { id: req.id || null, collection_id: req.collection_id || null, name: req.name || 'New request', spec: Object.assign(blank(), req.spec || {}) }
  S.req.spec.body = Object.assign(blank().body, S.req.spec.body || {})
  S.req.spec.auth = Object.assign(blank().auth, S.req.spec.auth || {})
  S.req.spec.settings = Object.assign(blank().settings, S.req.spec.settings || {})
  S.dirty = !!keepDirty
  if (S.req.collection_id) S.activeCol = S.req.collection_id
  $('#ar-name').value = S.req.name
  $('#ar-method').value = S.req.spec.method
  $('#ar-url').value = S.req.spec.url
  paintMethod(); renderReqTab(); markDirty(S.dirty); renderSide()
}
function paintMethod() { const m = $('#ar-method'); m.className = 'ar-method ' + mcls(m.value) }
function markDirty(on) {
  S.dirty = on
  $('#ar-dirty').textContent = on ? (S.req.id ? 'Unsaved changes' : 'Not saved') : ''
  savePrefs()
}
const count = (rows) => rows.filter(r => r.enabled !== false && (r.key || r.value)).length
function setTabCounts() {
  const sp = S.req.spec
  const lbl = { params: `Params${count(sp.params) ? ` <span class="n">${count(sp.params)}</span>` : ''}`,
    headers: `Headers${count(sp.headers) ? ` <span class="n">${count(sp.headers)}</span>` : ''}`,
    body: `Body${sp.body.type !== 'none' ? ` <span class="n">${sp.body.type}</span>` : ''}`,
    auth: `Auth${sp.auth.type !== 'none' ? ` <span class="n">${sp.auth.type}</span>` : ''}`, settings: 'Settings' }
  $$('#ar-tabs button').forEach(b => { b.innerHTML = lbl[b.dataset.tab]; b.classList.toggle('on', b.dataset.tab === S.tab) })
}
function kvEditor(rows, name, ph) {
  const list = [...rows, { key: '', value: '', enabled: true, _new: true }]
  return `<div class="ar-kv" data-kv="${name}">${list.map((r, i) => `
    <div class="ar-kv-row ${r._new ? 'new' : ''}" data-i="${i}">
      <input type="checkbox" data-k="enabled" ${r.enabled !== false ? 'checked' : ''} ${r._new ? 'style="visibility:hidden"' : ''}>
      <input data-k="key" placeholder="${ph[0]}" value="${E(r.key)}" spellcheck="false">
      <input data-k="value" placeholder="${ph[1]}" value="${E(r.value)}" spellcheck="false">
      <button class="del" data-kvdel="${i}" title="Remove" ${r._new ? 'style="visibility:hidden"' : ''}>${icon(I.x, 12)}</button>
    </div>`).join('')}</div>`
}
function renderReqTab() {
  setTabCounts()
  const sp = S.req.spec, box = $('#ar-req')
  if (S.tab === 'params') box.innerHTML = kvEditor(sp.params, 'params', ['Query parameter', 'Value']) + '<div class="tl-hint">Query parameters already in the URL move here when you leave the URL box. Use {{name}} for environment variables.</div>'
  else if (S.tab === 'headers') box.innerHTML = kvEditor(sp.headers, 'headers', ['Header', 'Value']) + '<div class="tl-hint">Content-Type is set from the body type unless you add your own.</div>'
  else if (S.tab === 'body') {
    const types = [['none', 'None'], ['json', 'JSON'], ['text', 'Text'], ['xml', 'XML'], ['form', 'Form (urlencoded)']]
    box.innerHTML = `<div class="ar-body-top"><div class="tl-seg" id="ar-btype">${types.map(([k, l]) => `<button data-btype="${k}" class="${sp.body.type === k ? 'on' : ''}">${l}</button>`).join('')}</div>
      <span class="grow"></span>${sp.body.type === 'json' ? '<button class="tl-link" data-act="beautify">Beautify</button>' : ''}</div>` +
      (sp.body.type === 'none' ? '<div class="tl-empty">This request has no body.</div>'
        : sp.body.type === 'form' ? kvEditor(sp.body.form, 'form', ['Field', 'Value'])
        : `<textarea id="ar-btext" class="tl-mono ar-btext" spellcheck="false" placeholder="${sp.body.type === 'json' ? '{\n  "name": "{{name}}"\n}' : ''}">${E(sp.body.text)}</textarea><div class="tl-hint" id="ar-json-err"></div>`)
    jsonCheck()
  } else if (S.tab === 'auth') {
    const a = sp.auth
    box.innerHTML = `<div class="ar-auth"><div class="tl-field"><label>Type</label><select id="ar-atype">
      ${[['none', 'No auth'], ['bearer', 'Bearer token'], ['basic', 'Basic auth'], ['apikey', 'API key']].map(([k, l]) => `<option value="${k}" ${a.type === k ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
      ${a.type === 'bearer' ? `<div class="tl-field grow"><label>Token</label><input data-a="token" value="${E(a.token)}" placeholder="{{token}}" spellcheck="false"></div>` : ''}
      ${a.type === 'basic' ? `<div class="tl-field"><label>Username</label><input data-a="username" value="${E(a.username)}"></div><div class="tl-field"><label>Password</label><input data-a="password" type="password" value="${E(a.password)}"></div>` : ''}
      ${a.type === 'apikey' ? `<div class="tl-field"><label>Key</label><input data-a="key" value="${E(a.key)}" placeholder="X-API-Key"></div><div class="tl-field grow"><label>Value</label><input data-a="value" value="${E(a.value)}" placeholder="{{apiKey}}"></div>
        <div class="tl-field"><label>Send in</label><select data-a="in"><option value="header" ${a.in !== 'query' ? 'selected' : ''}>Header</option><option value="query" ${a.in === 'query' ? 'selected' : ''}>Query</option></select></div>` : ''}
      </div><div class="tl-hint">Tip: keep secrets in an environment variable (mark it secret) and reference it here as {{name}}.</div>`
  } else {
    const st = sp.settings
    box.innerHTML = `<div class="ar-auth"><div class="tl-field"><label>Timeout (seconds)</label><input type="number" min="1" max="300" data-s="timeout" value="${st.timeout}"></div>
      <label class="tl-check"><input type="checkbox" data-s="follow_redirects" ${st.follow_redirects ? 'checked' : ''}>Follow redirects</label>
      <label class="tl-check"><input type="checkbox" data-s="verify_ssl" ${st.verify_ssl ? 'checked' : ''}>Verify TLS certificates</label></div>`
  }
}
function jsonCheck() {
  const ta = $('#ar-btext'), err = $('#ar-json-err')
  if (!ta || !err) return
  if (S.req.spec.body.type !== 'json' || !ta.value.trim()) { err.textContent = ''; return }
  try { JSON.parse(ta.value.replace(/\{\{\s*[$\w.-]+\s*\}\}/g, '0')); err.textContent = ''; err.classList.remove('bad') }
  catch (e) { err.textContent = 'JSON: ' + e.message; err.classList.add('bad') }
}
function readKv(name) {
  const rows = []
  $$(`[data-kv="${name}"] .ar-kv-row`).forEach(r => {
    const key = r.querySelector('[data-k=key]').value, value = r.querySelector('[data-k=value]').value
    if (!key && !value) return
    rows.push({ key, value, enabled: r.classList.contains('new') ? true : r.querySelector('[data-k=enabled]').checked })
  })
  return rows
}
function kvTarget(name) { const sp = S.req.spec; return name === 'form' ? sp.body : sp }
function pullUrlQuery() {
  const inp = $('#ar-url'), v = inp.value
  const qi = v.indexOf('?')
  if (qi < 0) return
  const hash = v.indexOf('#', qi)
  const q = v.slice(qi + 1, hash < 0 ? undefined : hash)
  const pairs = q.split('&').filter(Boolean).map(p => { const [k, ...rest] = p.split('='); const dec = (s) => { try { return decodeURIComponent(s.replace(/\+/g, ' ')) } catch (_) { return s } }; return { key: dec(k), value: dec(rest.join('=')), enabled: true } })
  S.req.spec.url = inp.value = v.slice(0, qi) + (hash < 0 ? '' : v.slice(hash))
  S.req.spec.params = [...S.req.spec.params, ...pairs]
  if (S.tab === 'params') renderReqTab(); else setTabCounts()
  markDirty(true)
}

// ── variables (for cURL export and the preview) ──
function envVars() {
  const env = S.state.envs.find(e => e.id === S.envId)
  const m = {}
  ;(env ? env.vars : []).forEach(v => { if (v.enabled !== false && v.key) m[v.key] = v.value })
  return m
}
const subst = (s, vars) => String(s || '').replace(/\{\{\s*([$\w.-]+)\s*\}\}/g, (all, k) => (k in vars ? vars[k] : all))
function toCurl() {
  const sp = S.req.spec, v = envVars(), q = (s) => "'" + String(s).replace(/'/g, "'\\''") + "'"
  let url = subst(sp.url, v)
  const params = sp.params.filter(p => p.enabled !== false && p.key).map(p => encodeURIComponent(subst(p.key, v)) + '=' + encodeURIComponent(subst(p.value, v)))
  const a = sp.auth
  if (a.type === 'apikey' && a.in === 'query' && a.key) params.push(encodeURIComponent(subst(a.key, v)) + '=' + encodeURIComponent(subst(a.value, v)))
  if (params.length) url += (url.includes('?') ? '&' : '?') + params.join('&')
  const parts = ['curl', sp.method !== 'GET' ? `-X ${sp.method}` : '', q(url)]
  sp.headers.filter(h => h.enabled !== false && h.key).forEach(h => parts.push('-H ' + q(subst(h.key, v) + ': ' + subst(h.value, v))))
  if (a.type === 'bearer' && a.token) parts.push('-H ' + q('Authorization: Bearer ' + subst(a.token, v)))
  if (a.type === 'basic') parts.push('-u ' + q(subst(a.username, v) + ':' + subst(a.password, v)))
  if (a.type === 'apikey' && a.in !== 'query' && a.key) parts.push('-H ' + q(subst(a.key, v) + ': ' + subst(a.value, v)))
  const b = sp.body, has = (n) => sp.headers.some(h => h.enabled !== false && h.key.toLowerCase() === n)
  if (b.type === 'json' || b.type === 'text' || b.type === 'xml') {
    if (!has('content-type')) parts.push('-H ' + q('Content-Type: ' + { json: 'application/json', text: 'text/plain', xml: 'application/xml' }[b.type]))
    parts.push('--data-raw ' + q(subst(b.text, v)))
  } else if (b.type === 'form') b.form.filter(f => f.enabled !== false && f.key).forEach(f => parts.push('--data-urlencode ' + q(subst(f.key, v) + '=' + subst(f.value, v))))
  if (!sp.settings.verify_ssl) parts.push('-k')
  if (sp.settings.follow_redirects) parts.push('-L')
  return parts.filter(Boolean).join(' \\\n  ')
}

// ── sending and the response ──
async function send() {
  if (S.sending) return
  if (!S.req.spec.url.trim()) { toast('Enter a URL'); $('#ar-url').focus(); return }
  S.sending = true
  const btn = $('#ar-send'); T.busy(btn, true, 'Sending')
  $('#ar-res').innerHTML = '<div class="tl-loading"><span class="spinner"></span>Waiting for the response</div>'
  try {
    S.res = await api('POST', '/api-runner/send', { spec: S.req.spec, env_id: S.envId })
    renderRes()
    refreshHistory()
  } catch (e) { $('#ar-res').innerHTML = `<div class="tl-empty-card">${E(e.message)}</div>` }
  finally { T.busy(btn, false); S.sending = false }
}
const fmtSize = (n) => n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(1) + ' KB' : (n / 1048576).toFixed(2) + ' MB'
function renderRes() {
  const r = S.res, box = $('#ar-res')
  if (!r) { box.innerHTML = '<div class="tl-empty ar-res-empty">Send a request to see the response here.<br><span class="tl-faint">Ctrl+Enter sends, Ctrl+S saves.</span></div>'; return }
  const warn = r.unresolved && r.unresolved.length ? `<div class="tl-note warn">Unresolved variable${r.unresolved.length === 1 ? '' : 's'}: ${r.unresolved.map(v => '<code>{{' + E(v) + '}}</code>').join(' ')}. ${S.envId ? 'Add them to the environment.' : 'Pick an environment that defines them.'}</div>` : ''
  if (!r.ok) {
    box.innerHTML = `<div class="ar-status"><span class="tl-pill bad">Error</span><span>${E(r.error)}</span><span class="grow"></span><span class="tl-faint">${r.ms} ms</span></div>${warn}
      <div class="ar-sent"><div class="tl-label">Request that was attempted</div><pre class="tl-mono">${E(r.resolved.method)} ${E(r.resolved.url)}</pre></div>`
    return
  }
  const isJson = /json/i.test(r.content_type) || (r.body_encoding === 'text' && /^\s*[[{]/.test(r.body))
  const isHtml = /html/i.test(r.content_type)
  const isImg = r.body_encoding === 'base64' && /^image\//i.test(r.content_type)
  box.innerHTML = `
    <div class="ar-status">
      <span class="tl-pill ${stClass(r.status)}">${r.status} ${E(r.reason)}</span>
      <span><b>${r.ms}</b> ms</span><span><b>${fmtSize(r.size)}</b></span>
      ${r.redirects.length ? `<span class="tl-faint" title="${E(r.redirects.map(x => x.status + ' ' + x.url).join('\n'))}">${r.redirects.length} redirect${r.redirects.length === 1 ? '' : 's'}</span>` : ''}
      ${r.truncated ? '<span class="tl-faint">Body cut at 10 MB</span>' : ''}
      <span class="grow"></span>
      <div class="tl-tabs small inline" id="ar-res-tabs"><button data-rtab="body">Body</button><button data-rtab="headers">Headers <span class="n">${r.headers.length}</span></button><button data-rtab="sent">Request</button></div>
    </div>${warn}
    <div id="ar-res-body" class="ar-res-body"></div>`
  $$('#ar-res-tabs button').forEach(b => b.classList.toggle('on', b.dataset.rtab === S.resTab))
  const rb = $('#ar-res-body')
  if (S.resTab === 'headers') {
    rb.innerHTML = `<table class="ar-htable">${r.headers.map(([k, v]) => `<tr><td>${E(k)}</td><td>${E(v)}</td></tr>`).join('')}</table>`
  } else if (S.resTab === 'sent') {
    const rs = r.resolved
    rb.innerHTML = `<pre class="tl-mono ar-pre">${E(rs.method)} ${E(rs.url)}\n${rs.headers.map(([k, v]) => `${E(k)}: ${/^(authorization|x-api-key|cookie)$/i.test(k) ? E(String(v).slice(0, 12)) + '...' : E(v)}`).join('\n')}${rs.body_size ? `\n\n(${fmtSize(rs.body_size)} body)` : ''}</pre>`
  } else {
    const views = isImg ? [] : isHtml ? ['pretty', 'raw', 'preview'] : ['pretty', 'raw']
    if (!views.includes(S.bodyView)) S.bodyView = views[0] || 'pretty'
    rb.innerHTML = `<div class="ar-body-top">${views.length ? `<div class="tl-seg small" id="ar-bview">${views.map(v => `<button data-bview="${v}" class="${S.bodyView === v ? 'on' : ''}">${v[0].toUpperCase() + v.slice(1)}</button>`).join('')}</div>` : ''}
      <span class="grow"></span><button class="tl-link" data-act="copy-body">${icon(I.copy, 13)}Copy</button><button class="tl-link" data-act="save-body">${icon(I.save, 13)}Save</button></div>
      <div id="ar-bodyview" class="ar-bodyview"></div>`
    const bv = $('#ar-bodyview')
    if (isImg) bv.innerHTML = `<img class="ar-img" src="data:${E(r.content_type.split(';')[0])};base64,${r.body}" alt="Response image">`
    else if (r.body_encoding === 'base64') bv.innerHTML = `<div class="tl-empty">Binary response (${E(r.content_type || 'unknown type')}). Use Save to download it.</div>`
    else if (r.body_encoding === 'none') bv.innerHTML = '<div class="tl-empty">The body is too large to show.</div>'
    else if (S.bodyView === 'preview') {
      // No scripts, no same-origin access: the page is shown, nothing in it runs.
      bv.innerHTML = '<iframe class="ar-preview" sandbox=""></iframe>'
      bv.querySelector('iframe').srcdoc = r.body
    } else if (S.bodyView === 'raw' || !r.body) bv.innerHTML = `<pre class="tl-mono ar-pre">${E(r.body) || '<span class="tl-faint">(empty body)</span>'}</pre>`
    else {
      let text = r.body, lang = isJson ? 'json' : isHtml ? 'xml' : /xml/i.test(r.content_type) ? 'xml' : /javascript/i.test(r.content_type) ? 'javascript' : ''
      if (isJson) { try { text = JSON.stringify(JSON.parse(r.body), null, 2) } catch (_) { } }
      bv.innerHTML = `<pre class="tl-mono ar-pre hljs-dark"><code>${E(text)}</code></pre>`
      if (lang && text.length < 600_000) T.loadHljs().then(h => { const c = bv.querySelector('code'); if (c) c.innerHTML = h.highlight(text, { language: lang, ignoreIllegals: true }).value }).catch(() => {})
    }
  }
}

// ── saving ──
async function saveRequest() {
  S.req.name = $('#ar-name').value.trim() || 'New request'
  let colId = S.req.collection_id || S.activeCol || (S.state.collections[0] && S.state.collections[0].id)
  try {
    if (!colId) colId = (await api('POST', '/api-runner/collections', { name: 'My requests' })).id
    const body = { collection_id: colId, name: S.req.name, spec: S.req.spec }
    const saved = S.req.id ? await api('PUT', '/api-runner/requests/' + S.req.id, body) : await api('POST', '/api-runner/requests', body)
    S.req.id = saved.id; S.req.collection_id = colId; S.activeCol = colId; S.open[colId] = true
    markDirty(false); await refreshState(); toast('Saved')
  } catch (e) { toast('Could not save: ' + e.message) }
}
async function confirmLeave() { return !S.dirty || !S.req.id || confirm('Discard unsaved changes to this request?') }

// ── environments ──
function envModal() {
  let curEnv = S.state.envs.find(e => e.id === S.envId) || S.state.envs[0] || null
  const md = T.modal('Environments', 'Variables are used as {{name}} anywhere in a request', '<div class="ar-envs" id="ar-envs"></div>', { width: 820 })
  const box = md.el.querySelector('#ar-envs')
  const draw = () => {
    box.innerHTML = `<div class="ar-env-list">${S.state.envs.map(e => `<button data-env="${e.id}" class="${curEnv && curEnv.id === e.id ? 'on' : ''}">${E(e.name)}</button>`).join('')}
        <button class="tl-link" data-envnew>${icon(I.plus, 13)}New environment</button></div>
      <div class="ar-env-edit">${curEnv ? `
        <div class="tl-field"><label>Name</label><input id="ar-env-name" value="${E(curEnv.name)}"></div>
        <div class="ar-kv ar-env-vars">${[...curEnv.vars, { key: '', value: '', enabled: true, secret: false, _new: true }].map((v, i) => `
          <div class="ar-kv-row env ${v._new ? 'new' : ''}" data-i="${i}">
            <input type="checkbox" data-k="enabled" ${v.enabled !== false ? 'checked' : ''} ${v._new ? 'style="visibility:hidden"' : ''}>
            <input data-k="key" placeholder="variable" value="${E(v.key)}" spellcheck="false">
            <input data-k="value" placeholder="value" value="${E(v.value)}" type="${v.secret ? 'password' : 'text'}" spellcheck="false">
            <label class="tl-check tiny" title="Hide the value"><input type="checkbox" data-k="secret" ${v.secret ? 'checked' : ''}>Secret</label>
          </div>`).join('')}</div>
        <div class="btn-row"><button class="btn btn-primary btn-sm" data-envsave>Save</button><button class="btn btn-ghost btn-sm" data-envuse>Use this environment</button><span class="grow"></span><button class="btn btn-danger btn-sm" data-envdel>Delete</button></div>
        <div class="tl-hint">Values are stored in Orbit's local database on this machine. Built-ins: {{$uuid}}, {{$timestamp}}, {{$isoTimestamp}}, {{$randomInt}}.</div>`
        : '<div class="tl-empty">No environments yet. Create one for each setup you test against, such as Local, Staging and Production.</div>'}</div>`
  }
  const readVars = () => Array.from(box.querySelectorAll('.ar-env-vars .ar-kv-row')).map(r => ({
    key: r.querySelector('[data-k=key]').value.trim(), value: r.querySelector('[data-k=value]').value,
    enabled: r.classList.contains('new') || r.querySelector('[data-k=enabled]').checked, secret: r.querySelector('[data-k=secret]').checked,
  })).filter(v => v.key)
  box.addEventListener('input', (e) => {
    const row = e.target.closest('.ar-kv-row.new')
    if (row && e.target.value && curEnv) { curEnv = { ...curEnv, name: box.querySelector('#ar-env-name').value, vars: readVars() }; draw(); const rows = box.querySelectorAll('.ar-env-vars .ar-kv-row'); const r = rows[rows.length - 2]; const f = r && r.querySelector(`[data-k=${e.target.dataset.k}]`); if (f) { f.focus(); f.setSelectionRange(f.value.length, f.value.length) } }
  })
  box.addEventListener('change', (e) => { if (e.target.dataset.k === 'secret') { const v = e.target.closest('.ar-kv-row').querySelector('[data-k=value]'); v.type = e.target.checked ? 'password' : 'text' } })
  box.addEventListener('click', async (e) => {
    const pick = e.target.closest('[data-env]')
    if (pick) { curEnv = S.state.envs.find(x => x.id === +pick.dataset.env); return draw() }
    if (e.target.closest('[data-envnew]')) {
      const env = await api('POST', '/api-runner/envs', { name: 'New environment', vars: [] })
      await refreshState(); curEnv = S.state.envs.find(x => x.id === env.id); return draw()
    }
    if (!curEnv) return
    if (e.target.closest('[data-envsave]') || e.target.closest('[data-envuse]')) {
      await api('PUT', '/api-runner/envs/' + curEnv.id, { name: box.querySelector('#ar-env-name').value || 'Environment', vars: readVars() })
      if (e.target.closest('[data-envuse]')) { S.envId = curEnv.id; savePrefs() }
      const id = curEnv.id; await refreshState(); curEnv = S.state.envs.find(x => x.id === id); draw(); toast('Environment saved')
    }
    if (e.target.closest('[data-envdel]')) {
      if (!confirm(`Delete the environment "${curEnv.name}"?`)) return
      await api('DELETE', '/api-runner/envs/' + curEnv.id); await refreshState(); curEnv = S.state.envs[0] || null; draw()
    }
  })
  draw()
}

// ── imports ──
function curlModal(prefill) {
  const md = T.modal('Import a cURL command', 'Paste a command copied from your browser dev tools, docs or a terminal',
    `<textarea id="ar-curl" class="tl-mono" rows="10" spellcheck="false" placeholder="curl -X POST 'https://api.example.com/items' -H 'Content-Type: application/json' -d '{&quot;name&quot;:&quot;demo&quot;}'">${E(prefill || '')}</textarea>
     <div class="btn-row"><button class="btn btn-primary btn-sm" id="ar-curl-go">Import</button></div>`)
  const go = async () => {
    try {
      const spec = await api('POST', '/api-runner/import/curl', { command: md.el.querySelector('#ar-curl').value })
      md.close()
      let name = 'Imported request'
      try { const u = new URL(spec.url); name = `${spec.method} ${u.pathname}` } catch (_) { }
      loadRequest({ id: null, name, spec }, true)
      toast('cURL imported')
    } catch (e) { toast(e.message) }
  }
  md.el.querySelector('#ar-curl-go').onclick = go
  if (prefill) go(); else md.el.querySelector('#ar-curl').focus()
}
function importPostman() {
  T.pickFile('.json,application/json', async (f) => {
    try {
      const coll = JSON.parse(await T.readText(f))
      const r = await api('POST', '/api-runner/import/postman', { collection: coll })
      S.open[r.collection_id] = true; S.activeCol = r.collection_id
      if (r.env_id) S.envId = r.env_id
      await refreshState()
      toast(`Imported ${r.requests} request${r.requests === 1 ? '' : 's'} into "${r.name}"${r.env_id ? ', plus its variables as an environment' : ''}`)
    } catch (e) { toast('Import failed: ' + e.message) }
  })
}

// ── events ──
function bind() {
  const root = ROOT()
  root.addEventListener('click', async (e) => {
    const t = e.target
    const side = t.closest('[data-side]'); if (side) { S.side = side.dataset.side; if (S.side === 'history') await refreshHistory(); return renderSide() }
    const tab = t.closest('#ar-tabs [data-tab]'); if (tab) { S.tab = tab.dataset.tab; return renderReqTab() }
    const rtab = t.closest('[data-rtab]'); if (rtab) { S.resTab = rtab.dataset.rtab; return renderRes() }
    const bview = t.closest('[data-bview]'); if (bview) { S.bodyView = bview.dataset.bview; return renderRes() }
    const bt = t.closest('[data-btype]'); if (bt) { S.req.spec.body.type = bt.dataset.btype; renderReqTab(); return markDirty(true) }
    const del = t.closest('[data-kvdel]')
    if (del) { const name = del.closest('[data-kv]').dataset.kv; const tgt = kvTarget(name); tgt[name] = readKv(name).filter((_, i) => i !== +del.dataset.kvdel); renderReqTab(); return markDirty(true) }
    const dr = t.closest('[data-delreq]')
    if (dr) { e.stopPropagation(); if (!confirm('Delete this saved request?')) return; await api('DELETE', '/api-runner/requests/' + dr.dataset.delreq); if (S.req.id === +dr.dataset.delreq) { S.req.id = null; markDirty(true) } return refreshState() }
    const op = t.closest('[data-open]')
    if (op) { if (!(await confirmLeave())) return; try { loadRequest(await api('GET', '/api-runner/requests/' + op.dataset.open)); S.res = null; renderRes() } catch (err) { toast(err.message) } return }
    const hist = t.closest('[data-hist]')
    if (hist) { if (!(await confirmLeave())) return; const h = await api('GET', '/api-runner/history/' + hist.dataset.hist); loadRequest({ id: null, name: `${h.method} ${h.url.replace(/^https?:\/\/[^/]+/, '') || '/'}`.slice(0, 80), spec: h.spec }, true); return }
    const nin = t.closest('[data-newin]')
    if (nin) { e.stopPropagation(); if (!(await confirmLeave())) return; S.activeCol = +nin.dataset.newin; S.open[S.activeCol] = true; loadRequest({ collection_id: S.activeCol }, true); S.res = null; renderRes(); $('#ar-url').focus(); return }
    const ren = t.closest('[data-rencol]')
    if (ren) { e.stopPropagation(); const c = S.state.collections.find(x => x.id === +ren.dataset.rencol); const n = prompt('Rename collection', c.name); if (n && n.trim()) { await api('PATCH', '/api-runner/collections/' + c.id, { name: n.trim() }); refreshState() } return }
    const dc = t.closest('[data-delcol]')
    if (dc) { e.stopPropagation(); const c = S.state.collections.find(x => x.id === +dc.dataset.delcol); if (!confirm(`Delete "${c.name}" and its ${c.requests.length} request(s)?`)) return; await api('DELETE', '/api-runner/collections/' + c.id); if (S.req.collection_id === c.id) { S.req.id = null; S.req.collection_id = null; markDirty(true) } return refreshState() }
    const col = t.closest('[data-col]')
    if (col) { const id = +col.dataset.col; S.open[id] = S.open[id] === false; S.activeCol = id; savePrefs(); return renderSide() }
    const a = t.closest('[data-act]')
    if (!a) { if (!t.closest('.tl-menu-wrap')) $('#ar-import').classList.remove('open'); return }
    const act = a.dataset.act
    if (act !== 'import-menu') $('#ar-import').classList.remove('open')
    if (act === 'send') send()
    else if (act === 'save') saveRequest()
    else if (act === 'new-req') { if (!(await confirmLeave())) return; loadRequest({ collection_id: S.activeCol }, false); S.res = null; renderRes(); $('#ar-url').focus() }
    else if (act === 'new-col') { const n = prompt('Collection name', 'New collection'); if (n && n.trim()) { const c = await api('POST', '/api-runner/collections', { name: n.trim() }); S.activeCol = c.id; refreshState() } }
    else if (act === 'clear-history') { if (confirm('Clear the request history?')) { await api('DELETE', '/api-runner/history'); refreshHistory() } }
    else if (act === 'envs') envModal()
    else if (act === 'import-menu') $('#ar-import').classList.toggle('open')
    else if (act === 'import-curl') curlModal()
    else if (act === 'import-postman') importPostman()
    else if (act === 'curl-out') T.copy(toCurl(), 'cURL command')
    else if (act === 'beautify') { try { S.req.spec.body.text = JSON.stringify(JSON.parse($('#ar-btext').value), null, 2); renderReqTab(); markDirty(true) } catch (err) { toast('Not valid JSON: ' + err.message) } }
    else if (act === 'copy-body') T.copy(S.res.body_encoding === 'text' ? S.res.body : '', 'Body')
    else if (act === 'save-body') {
      const r = S.res, ext = /json/i.test(r.content_type) ? 'json' : /html/i.test(r.content_type) ? 'html' : /xml/i.test(r.content_type) ? 'xml' : 'txt'
      if (r.body_encoding === 'base64') { const bin = atob(r.body), arr = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i); const a2 = document.createElement('a'); a2.href = URL.createObjectURL(new Blob([arr], { type: r.content_type })); a2.download = 'response'; a2.click() }
      else T.download('response.' + ext, r.body, r.content_type || 'text/plain')
    }
  })
  root.addEventListener('input', (e) => {
    const t = e.target, sp = S.req.spec
    if (t.id === 'ar-url') { sp.url = t.value; return markDirty(true) }
    if (t.id === 'ar-name') { S.req.name = t.value; return markDirty(true) }
    if (t.id === 'ar-btext') { sp.body.text = t.value; jsonCheck(); return markDirty(true) }
    const kv = t.closest('[data-kv]')
    if (kv) {
      const name = kv.dataset.kv, row = t.closest('.ar-kv-row')
      kvTarget(name)[name] = readKv(name)
      if (row.classList.contains('new') && t.value) { // grow a fresh empty row, keep focus where the user is typing
        const k = t.dataset.k, pos = t.selectionStart; renderReqTab()
        const rows = $$(`[data-kv="${name}"] .ar-kv-row`); const f = rows[rows.length - 2].querySelector(`[data-k=${k}]`); f.focus(); f.setSelectionRange(pos, pos)
      } else setTabCounts()
      return markDirty(true)
    }
    if (t.dataset.a) { sp.auth[t.dataset.a] = t.value; return markDirty(true) }
    if (t.dataset.s === 'timeout') { sp.settings.timeout = Math.min(300, Math.max(1, +t.value || 30)); return markDirty(true) }
  })
  root.addEventListener('change', (e) => {
    const t = e.target, sp = S.req.spec
    if (t.id === 'ar-method') { sp.method = t.value; paintMethod(); return markDirty(true) }
    if (t.id === 'ar-env') { S.envId = t.value ? +t.value : null; return savePrefs() }
    if (t.id === 'ar-atype') { sp.auth.type = t.value; renderReqTab(); return markDirty(true) }
    if (t.dataset.a === 'in') { sp.auth.in = t.value; return markDirty(true) }
    if (t.dataset.s === 'follow_redirects' || t.dataset.s === 'verify_ssl') { sp.settings[t.dataset.s] = t.checked; return markDirty(true) }
    if (t.dataset.k === 'enabled' && t.closest('[data-kv]')) { const name = t.closest('[data-kv]').dataset.kv; kvTarget(name)[name] = readKv(name); setTabCounts(); return markDirty(true) }
  })
  $('#ar-url').addEventListener('blur', pullUrlQuery)
  $('#ar-url').addEventListener('paste', (e) => {
    const text = (e.clipboardData && e.clipboardData.getData('text')) || ''
    if (/^\s*curl(\.exe)?\s/i.test(text)) { e.preventDefault(); curlModal(text) }
  })
  $('#ar-url').addEventListener('keydown', (e) => { if (e.key === 'Enter') { pullUrlQuery(); send() } })
  window.addEventListener('keydown', (e) => {
    const r = ROOT(); if (!r || !r.classList.contains('active') || document.querySelector('.tl-modal')) return
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') { e.preventDefault(); pullUrlQuery(); send() }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); saveRequest() }
  })
  window.addEventListener('resize', () => T.fit(ROOT(), 560))
}

window.loadApiRunner = async function () {
  const root = ROOT()
  if (!root) return
  if (!S.built) {
    root.innerHTML = shell(); S.built = true; bind()
    const p = prefs()
    S.envId = p.envId || null; S.open = p.open || {}
    try { await refreshState() } catch (e) { toast(e.message) }
    if (p.draft) loadRequest(p.draft, true)
    else if (p.lastId) { try { loadRequest(await api('GET', '/api-runner/requests/' + p.lastId)) } catch (_) { loadRequest({}) } }
    else loadRequest({ name: 'New request', spec: Object.assign(blank(), { url: 'https://httpbin.org/get' }) })
    renderRes()
    refreshHistory()
  }
  requestAnimationFrame(() => T.fit(ROOT(), 560))
}
})()
