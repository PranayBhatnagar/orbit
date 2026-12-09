/* Orbit · Meeting Notes. Paste notes or drop a transcript; get a summary, decisions, action items
   (one click into Tasks), open questions and a follow-up email. */
(function () {
'use strict'
const T = window.OrbitTools
const { E, icon, I } = T
const ROOT = () => document.getElementById('tab-meetings')
const $ = (s) => ROOT().querySelector(s)
const $$ = (s) => Array.from(ROOT().querySelectorAll(s))
const LS = 'orbit.meetings.v1'
const S = { built: false, list: [], ai: false, me: '', cur: null, view: 'new', projects: [], sel: new Set(), saveT: null, filename: '' }
const today = () => { const d = new Date(); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') }
const prefs = () => { try { return JSON.parse(localStorage.getItem(LS) || '{}') } catch (_) { return {} } }

function shell() {
  return `
  <div class="tl-head">
    <div><div class="tl-eyebrow">Tools</div><div class="page-title">Meeting Notes</div></div>
    <div class="tl-actions"><button class="btn btn-primary btn-sm" data-act="new">${icon(I.plus, 14)}New meeting</button></div>
  </div>
  <div class="mt-layout">
    <aside class="card mt-side"><div class="tl-label">Meetings</div><div id="mt-list" class="mt-list"></div></aside>
    <section class="mt-main" id="mt-main"></section>
  </div>`
}

async function refreshList() {
  const d = await api('GET', '/meetings')
  S.list = d.meetings; S.ai = d.ai; S.me = prefs().me || d.me || ''
  $('#mt-list').innerHTML = S.list.length ? S.list.map(m => `
    <button class="mt-item ${S.cur && S.cur.id === m.id ? 'on' : ''}" data-open="${m.id}">
      <span class="t">${E(m.title || 'Untitled meeting')}</span>
      <span class="s">${E(m.meeting_date)}${m.project ? ' · ' + E(m.project) : ''}</span>
      <span class="s">${m.actions} action${m.actions === 1 ? '' : 's'}${m.added ? `, ${m.added} in Tasks` : ''}${m.mine_open ? ` <b class="mine">${m.mine_open} yours to add</b>` : ''}</span>
    </button>`).join('') : '<div class="tl-empty">Your analysed meetings will be listed here.</div>'
}

async function loadProjects() {
  try { S.projects = (await api('GET', '/projects')).filter(p => p.status !== 'removed').map(p => p.name).sort((a, b) => a.localeCompare(b)) } catch (_) { S.projects = [] }
}

function inputView(m) {
  S.view = 'new'
  const p = prefs()
  const projOpts = ['<option value="">No project</option>', ...S.projects.map(n => `<option ${m && m.project === n ? 'selected' : ''}>${E(n)}</option>`)].join('')
  $('#mt-main').innerHTML = `
  <div class="card">
    <div class="mt-fields">
      <div class="tl-field grow"><label>Title</label><input id="mt-title" placeholder="Leave empty to let AI name it" value="${E(m ? m.title : '')}"></div>
      <div class="tl-field"><label>Date</label><input id="mt-date" type="date" value="${E(m ? m.meeting_date : today())}"></div>
      <div class="tl-field"><label>Project</label><select id="mt-project">${projOpts}</select></div>
    </div>
    <div class="mt-fields">
      <div class="tl-field grow"><label>Attendees (optional)</label><input id="mt-att" placeholder="Alex, Jordan, sam@example.com" value="${E(m ? m.attendees : '')}"></div>
      <div class="tl-field"><label>Your name</label><input id="mt-me" placeholder="So your items are marked as yours" value="${E(p.me || S.me)}"></div>
    </div>
    <div class="tl-field mt-notes-wrap">
      <label>Notes or transcript <span class="tl-faint">(paste, or drop a .txt, .md, .vtt or .srt file. Teams and Zoom transcripts are cleaned up automatically.)</span></label>
      <textarea id="mt-notes" rows="16" placeholder="Paste your meeting notes or the transcript here...">${E(m ? m.notes : '')}</textarea>
      <div class="tl-drop" id="mt-drop">Drop the file to load it</div>
    </div>
    <div class="btn-row" style="margin-top:6px">
      <button class="btn btn-primary" id="mt-go" data-act="analyze">${icon(I.spark, 15)}${m ? 'Analyse again' : 'Analyse'}</button>
      <button class="btn btn-ghost" data-act="open-file">${icon(I.folder, 14)}Open a file</button>
      ${m ? '<button class="btn btn-ghost" data-act="cancel-edit">Cancel</button>' : ''}
      <span class="tl-faint mt-ai">${S.ai ? 'AI summarises and extracts items.' : 'AI is not configured, so simple rules will pick up "Action:", "TODO:", checkbox lines, decisions and questions.'}</span>
    </div>
  </div>`
  S.filename = ''
  const ta = $('#mt-notes'), drop = $('#mt-drop'), wrap = $('.mt-notes-wrap')
  let depth = 0
  wrap.addEventListener('dragenter', (e) => { if ([...e.dataTransfer.types].includes('Files')) { depth++; drop.classList.add('show') } })
  wrap.addEventListener('dragleave', () => { if (--depth <= 0) { depth = 0; drop.classList.remove('show') } })
  wrap.addEventListener('dragover', (e) => e.preventDefault())
  wrap.addEventListener('drop', async (e) => {
    e.preventDefault(); depth = 0; drop.classList.remove('show')
    const f = e.dataTransfer.files && e.dataTransfer.files[0]; if (f) loadFile(f)
  })
  if (!m) ta.focus()
}

async function loadFile(f) {
  if (!/\.(txt|md|markdown|vtt|srt)$/i.test(f.name)) return toast('Use a .txt, .md, .vtt or .srt file')
  if (f.size > 2_000_000) return toast('That file is too large (2 MB max)')
  $('#mt-notes').value = await T.readText(f)
  S.filename = f.name
  if (!$('#mt-title').value) $('#mt-title').value = f.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ')
  toast('Loaded ' + f.name)
}

async function analyze() {
  const notes = $('#mt-notes').value.trim()
  if (!notes) return toast('Paste some notes first')
  const me = $('#mt-me').value.trim()
  localStorage.setItem(LS, JSON.stringify({ ...prefs(), me }))
  const btn = $('#mt-go'); T.busy(btn, true, 'Analysing')
  try {
    const m = await api('POST', '/meetings/analyze', {
      id: S.cur && S.view === 'new' && S.editing ? S.cur.id : null, notes, title: $('#mt-title').value.trim(),
      meeting_date: $('#mt-date').value, attendees: $('#mt-att').value.trim(), me, project: $('#mt-project').value, filename: S.filename,
    })
    S.editing = false
    openMeeting(m)
    refreshList()
  } catch (e) { toast(e.message) } finally { T.busy(btn, false) }
}

function openMeeting(m) {
  S.cur = m; S.view = 'result'
  const r = m.result || {}
  S.sel = new Set((r.action_items || []).map((a, i) => (a.mine && !a.task_id ? i : -1)).filter(i => i >= 0))
  const prio = (p) => ['high', 'medium', 'low'].map(x => `<option value="${x}" ${p === x ? 'selected' : ''}>${x[0].toUpperCase() + x.slice(1)}</option>`).join('')
  const items = r.action_items || []
  $('#mt-main').innerHTML = `
  <div class="card mt-head-card">
    <div class="mt-h-row">
      <input class="mt-h-title" id="mt-h-title" value="${E(m.title)}" spellcheck="false">
      <div class="tl-actions">
        <button class="btn btn-ghost btn-sm" data-act="edit">${icon(I.edit, 13)}Edit notes</button>
        <button class="btn btn-ghost btn-sm" data-act="copy-md">${icon(I.copy, 13)}Copy Markdown</button>
        <button class="btn btn-ghost btn-sm" data-act="to-pdf">${icon(I.pdf, 13)}Open in Markdown to PDF</button>
        <button class="btn btn-danger btn-sm" data-act="delete" title="Delete meeting">${icon(I.trash, 13)}</button>
      </div>
    </div>
    <div class="tl-faint">${E(m.meeting_date)}${m.project ? ' · ' + E(m.project) : ''}${m.attendees ? ' · ' + E(m.attendees) : ''}${m.source === 'transcript' ? ' · from a transcript' : ''}</div>
    ${r.mode === 'rules' ? `<div class="tl-note warn">${E(r.ai_error || 'AI was not used.')} Items below were found with simple rules.</div>` : ''}
    ${(r.topics || []).length ? `<div class="tl-chips static">${r.topics.map(t => `<span class="tl-tag">${E(t)}</span>`).join('')}</div>` : ''}
  </div>
  <div class="tl-grid2 mt-grid">
    <div class="card"><div class="card-title">Summary</div><div class="tl-md">${r.summary ? T.md(r.summary) : '<span class="tl-faint">No summary.</span>'}</div></div>
    <div class="card"><div class="card-title">Decisions</div>${(r.decisions || []).length ? `<ul class="tl-ul">${r.decisions.map(d => `<li>${E(d)}</li>`).join('')}</ul>` : '<span class="tl-faint">No decisions recorded.</span>'}</div>
  </div>
  <div class="card">
    <div class="card-title">Action items <span class="grow"></span>
      ${items.length ? `<button class="tl-link" data-act="sel-mine">Select mine</button><button class="tl-link" data-act="sel-all">Select all open</button><button class="tl-link" data-act="sel-none">Clear</button>` : ''}
    </div>
    ${items.length ? `<div class="mt-actions">
      <div class="mt-row head"><span></span><span>Task</span><span>Owner</span><span>Due</span><span>Priority</span><span></span></div>
      ${items.map((a, i) => `
      <div class="mt-row ${a.task_id ? 'added' : ''}" data-i="${i}">
        <span>${a.task_id ? `<span class="mt-done" title="Added to Tasks">${icon(I.check, 14)}</span>` : `<input type="checkbox" data-pick="${i}" ${S.sel.has(i) ? 'checked' : ''}>`}</span>
        <span><input data-f="task" value="${E(a.task)}" ${a.task_id ? 'disabled' : ''}>${a.notes ? `<small>${E(a.notes)}</small>` : ''}</span>
        <span><input data-f="owner" value="${E(a.owner)}" placeholder="Unassigned" ${a.task_id ? 'disabled' : ''}>${a.mine ? '<b class="mine">You</b>' : ''}</span>
        <span><input data-f="due_date" type="date" value="${E(a.due_date)}" ${a.task_id ? 'disabled' : ''}></span>
        <span><select data-f="priority" ${a.task_id ? 'disabled' : ''}>${prio(a.priority)}</select></span>
        <span>${a.task_id ? `<button class="tl-link" data-act="goto-tasks">In Tasks</button>` : `<button class="tl-link" data-mine="${i}" title="${a.mine ? 'This item is marked as yours' : 'Mark this item as yours'}">${a.mine ? 'Unmark' : 'Mark mine'}</button>`}</span>
      </div>`).join('')}
    </div>
    <div class="btn-row"><button class="btn btn-primary btn-sm" id="mt-add" data-act="add-tasks">${icon(I.task, 14)}Add ${S.sel.size} to Tasks</button>
      <span class="tl-faint mt-ai">Tasks get the meeting's project, the due date at 5 pm, and a link back to this meeting in their notes.</span></div>`
    : '<span class="tl-faint">No action items found.</span>'}
  </div>
  <div class="tl-grid2 mt-grid">
    <div class="card"><div class="card-title">Open questions</div>${(r.open_questions || []).length ? `<ul class="tl-ul">${r.open_questions.map(q => `<li>${E(q)}</li>`).join('')}</ul>` : '<span class="tl-faint">None.</span>'}</div>
    <div class="card"><div class="card-title">Follow-up email <span class="grow"></span>
      ${r.follow_up && r.follow_up.body ? `<button class="tl-link" data-act="copy-email">${icon(I.copy, 13)}Copy</button><button class="tl-link" data-act="mail">${icon(I.mail, 13)}Open in mail</button>` : ''}</div>
      ${r.follow_up && r.follow_up.body ? `<input id="mt-subj" value="${E(r.follow_up.subject)}"><textarea id="mt-body" rows="10">${E(r.follow_up.body)}</textarea>` : '<span class="tl-faint">Available with AI.</span>'}
    </div>
  </div>`
  updateAddBtn()
  $$('.mt-item').forEach(b => b.classList.toggle('on', +b.dataset.open === m.id))
}

function updateAddBtn() { const b = $('#mt-add'); if (b) { b.innerHTML = `${icon(I.task, 14)}Add ${S.sel.size} to Tasks`; b.disabled = !S.sel.size } }

function collectItems() {
  const items = (S.cur.result.action_items || []).map(a => ({ ...a }))
  $$('.mt-row[data-i]').forEach(row => {
    const a = items[+row.dataset.i]
    row.querySelectorAll('[data-f]').forEach(inp => { a[inp.dataset.f] = inp.value })
  })
  return items
}

function scheduleSave() {
  clearTimeout(S.saveT)
  S.saveT = setTimeout(async () => {
    if (!S.cur) return
    const result = { ...S.cur.result, action_items: collectItems() }
    if ($('#mt-subj')) result.follow_up = { subject: $('#mt-subj').value, body: $('#mt-body').value }
    try { S.cur = await api('PATCH', '/meetings/' + S.cur.id, { title: $('#mt-h-title').value, result }); refreshList() } catch (e) { toast('Could not save: ' + e.message) }
  }, 600)
}

async function addTasks() {
  const items = collectItems()
  const picked = [...S.sel].map(i => ({ index: i, ...items[i] }))
  if (!picked.length) return
  const btn = $('#mt-add'); T.busy(btn, true, 'Adding')
  try {
    clearTimeout(S.saveT)
    await api('PATCH', '/meetings/' + S.cur.id, { result: { ...S.cur.result, action_items: items } })
    const r = await api('POST', `/meetings/${S.cur.id}/tasks`, { items: picked })
    toast(`Added ${r.created.length} task${r.created.length === 1 ? '' : 's'}`)
    openMeeting(r.meeting); refreshList()
  } catch (e) { toast(e.message); T.busy(btn, false) }
}

function bind() {
  const root = ROOT()
  root.addEventListener('click', async (e) => {
    const t = e.target
    const op = t.closest('[data-open]')
    if (op) { try { openMeeting(await api('GET', '/meetings/' + op.dataset.open)) } catch (err) { toast(err.message) } return }
    const pick = t.closest('[data-pick]')
    if (pick) { const i = +pick.dataset.pick; pick.checked ? S.sel.add(i) : S.sel.delete(i); return updateAddBtn() }
    const mine = t.closest('[data-mine]')
    if (mine) { const items = collectItems(); const i = +mine.dataset.mine; items[i].mine = !items[i].mine; S.cur.result.action_items = items; openMeeting(S.cur); return scheduleSave() }
    const a = t.closest('[data-act]'); if (!a) return
    const act = a.dataset.act, r = S.cur && S.cur.result
    if (act === 'new') { S.cur = null; S.editing = false; $$('.mt-item').forEach(b => b.classList.remove('on')); inputView(null) }
    else if (act === 'analyze') analyze()
    else if (act === 'open-file') T.pickFile('.txt,.md,.markdown,.vtt,.srt', loadFile)
    else if (act === 'edit') { S.editing = true; inputView(S.cur) }
    else if (act === 'cancel-edit') { S.editing = false; openMeeting(S.cur) }
    else if (act === 'copy-md') T.copy(await (await fetch(API + `/meetings/${S.cur.id}/markdown`)).text(), 'Markdown')
    else if (act === 'to-pdf') {
      const md = await (await fetch(API + `/meetings/${S.cur.id}/markdown`)).text()
      if (window.md2pdfOpen) window.md2pdfOpen(S.cur.title || 'Meeting notes', md)
    }
    else if (act === 'delete') {
      if (!confirm(`Delete "${S.cur.title}"? Tasks already added stay in Tasks.`)) return
      await api('DELETE', '/meetings/' + S.cur.id); S.cur = null; await refreshList(); inputView(null); toast('Deleted')
    }
    else if (act === 'sel-mine') { S.sel = new Set(r.action_items.map((x, i) => x.mine && !x.task_id ? i : -1).filter(i => i >= 0)); openMeeting(S.cur) }
    else if (act === 'sel-all') { S.sel = new Set(r.action_items.map((x, i) => !x.task_id ? i : -1).filter(i => i >= 0)); openMeeting(S.cur) }
    else if (act === 'sel-none') { S.sel = new Set(); openMeeting(S.cur) }
    else if (act === 'add-tasks') addTasks()
    else if (act === 'goto-tasks') showTab('tasks')
    else if (act === 'copy-email') T.copy($('#mt-subj').value + '\n\n' + $('#mt-body').value, 'Email')
    else if (act === 'mail') {
      const to = (S.cur.attendees || '').split(/[,;\s]+/).filter(x => /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(x)).join(',')
      location.href = `mailto:${encodeURIComponent(to)}?subject=${encodeURIComponent($('#mt-subj').value)}&body=${encodeURIComponent($('#mt-body').value)}`
    }
  })
  root.addEventListener('input', (e) => {
    if (S.view === 'result' && (e.target.closest('.mt-row') || e.target.id === 'mt-h-title' || e.target.id === 'mt-subj' || e.target.id === 'mt-body')) scheduleSave()
  })
  root.addEventListener('change', (e) => { if (S.view === 'result' && e.target.matches('select[data-f], input[type=date]')) scheduleSave() })
}

window.loadMeetings = async function () {
  const root = ROOT()
  if (!root) return
  if (!S.built) {
    root.innerHTML = shell(); S.built = true; bind()
    await Promise.all([refreshList().catch(e => toast(e.message)), loadProjects()])
    inputView(null)
  } else refreshList().catch(() => {})
}
})()
