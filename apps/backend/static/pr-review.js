/* Orbit · PR Reviewer. Review a branch, uncommitted work or a commit in any Orbit project.
   Quick checks always run locally; the AI review adds findings, a verdict and a PR description. */
(function () {
'use strict'
const T = window.OrbitTools
const { E, icon, I } = T
const ROOT = () => document.getElementById('tab-prreview')
const $ = (s) => ROOT().querySelector(s)
const $$ = (s) => Array.from(ROOT().querySelectorAll(s))
const SEV = { blocker: 'Blocker', major: 'Major', minor: 'Minor', nit: 'Nit' }
const VERDICT = { approve: ['Approve', 'ok'], comment: ['Comment', 'info'], request_changes: ['Request changes', 'bad'] }
const S = { built: false, repos: [], ai: false, repo: '', mode: 'branch', br: null, review: null, tab: 'findings', sev: 'all', file: null, busy: false }
const LS = 'orbit.prreview.v1'

function shell() {
  return `
  <div class="tl-head">
    <div><div class="tl-eyebrow">Tools</div><div class="page-title">PR Reviewer</div></div>
    <div class="tl-actions">
      <div class="tl-menu-wrap"><button class="btn btn-ghost btn-sm" data-act="history">${icon(I.clock, 14)}Past reviews${icon(I.down, 13)}</button>
        <div class="tl-menu" id="pr-history"></div></div>
    </div>
  </div>
  <div class="card tl-setup">
    <div class="tl-field"><label>Project</label><select id="pr-repo"></select></div>
    <div class="tl-field"><label>What to review</label>
      <div class="tl-seg" id="pr-mode"><button data-mode="branch">Branch</button><button data-mode="working">Uncommitted</button><button data-mode="commit">Commit</button></div></div>
    <div class="tl-field pr-branch"><label>Base</label><select id="pr-base"></select></div>
    <div class="tl-field pr-branch pr-arrow">&larr;</div>
    <div class="tl-field pr-branch"><label>Head (your branch)</label><select id="pr-head"></select></div>
    <div class="tl-field pr-commit"><label>Commit</label><select id="pr-commit"></select></div>
    <div class="tl-field pr-working"><label>&nbsp;</label><div class="tl-hint" id="pr-dirty"></div></div>
    <div class="tl-field grow"><label>Focus (optional)</label><input id="pr-focus" placeholder="e.g. security of the new upload endpoint" maxlength="400"></div>
    <div class="tl-field"><label>&nbsp;</label><button class="btn btn-primary" id="pr-go" data-act="review">${icon(I.spark, 15)}Review</button></div>
  </div>
  <div id="pr-ai-note" class="tl-note" style="display:none"></div>
  <div id="pr-out"></div>`
}

const save = () => localStorage.setItem(LS, JSON.stringify({ repo: S.repo, mode: S.mode }))

async function loadRepos() {
  const d = await api('GET', '/pr-review/repos')
  S.repos = d.repos; S.ai = d.ai
  const saved = JSON.parse(localStorage.getItem(LS) || '{}')
  S.repo = S.repos.find(r => r.path === saved.repo) ? saved.repo : (S.repos[0] && S.repos[0].path) || ''
  S.mode = saved.mode || 'branch'
  $('#pr-repo').innerHTML = S.repos.length
    ? S.repos.map(r => `<option value="${E(r.path)}">${E(r.name)}</option>`).join('')
    : '<option value="">No projects with a git repo yet</option>'
  $('#pr-repo').value = S.repo
  const note = $('#pr-ai-note')
  note.style.display = S.ai ? 'none' : ''
  note.innerHTML = 'AI is not configured, so only the quick checks (secrets, conflict markers, debug code, TODOs) will run. Add the Vertex AI settings to <code>apps/backend/.env</code> for full reviews.'
  setMode(S.mode)
  if (S.repo) await loadBranches()
}

async function loadBranches() {
  if (!S.repo) return
  try { S.br = await api('GET', '/pr-review/branches?repo=' + encodeURIComponent(S.repo)) }
  catch (e) { S.br = null; toast(e.message); return }
  const b = S.br
  const opts = (list, sel) => list.map(x => `<option ${x === sel ? 'selected' : ''}>${E(x)}</option>`).join('')
  $('#pr-base').innerHTML = opts([...new Set([...b.remote, ...b.local])], b.default_base)
  $('#pr-head').innerHTML = opts(b.local.length ? b.local : [b.current], b.current)
  $('#pr-commit').innerHTML = b.commits.map(c => `<option value="${E(c.sha)}">${E(c.sha)} · ${E(c.subject.slice(0, 70))} (${E(c.date)})</option>`).join('')
  $('#pr-dirty').textContent = b.dirty ? `${b.dirty} changed file${b.dirty === 1 ? '' : 's'} on ${b.current}` : `No uncommitted changes on ${b.current}`
}

function setMode(m) {
  S.mode = m
  $$('#pr-mode button').forEach(b => b.classList.toggle('on', b.dataset.mode === m))
  $$('.pr-branch').forEach(el => el.style.display = m === 'branch' ? '' : 'none')
  $$('.pr-commit').forEach(el => el.style.display = m === 'commit' ? '' : 'none')
  $$('.pr-working').forEach(el => el.style.display = m === 'working' ? '' : 'none')
  save()
}

async function runReview() {
  if (S.busy || !S.repo) return
  S.busy = true
  const btn = $('#pr-go')
  T.busy(btn, true, 'Reviewing')
  $('#pr-out').innerHTML = `<div class="card tl-loading"><span class="spinner"></span>Reading the diff${S.ai ? ' and asking the reviewer. Big changes can take up to a minute.' : '.'}</div>`
  const body = { repo: S.repo, mode: S.mode, focus: $('#pr-focus').value, use_ai: S.ai }
  if (S.mode === 'branch') { body.base = $('#pr-base').value; body.head = $('#pr-head').value }
  if (S.mode === 'commit') body.head = $('#pr-commit').value
  try {
    S.review = await api('POST', '/pr-review/review', body)
    S.tab = 'findings'; S.sev = 'all'; S.file = null
    renderReview()
  } catch (e) {
    $('#pr-out').innerHTML = `<div class="card tl-empty-card">${E(e.message)}</div>`
  } finally { T.busy(btn, false); S.busy = false }
}

const RANK = { blocker: 0, major: 1, minor: 2, nit: 3 }
function allFindings() {
  const r = S.review
  if (r._all) return r._all
  // Most severe first; within a level, AI findings (with explanations) before quick checks.
  r._all = [...((r.ai && r.ai.findings) || []), ...(r.checks || [])]
    .map((x, i) => [x, i]).sort((a, b) => (RANK[a[0].severity] - RANK[b[0].severity]) || (a[1] - b[1])).map(p => p[0])
  return r._all
}

function renderReview() {
  const r = S.review
  if (!r) return
  const [vl, vc] = VERDICT[r.verdict] || VERDICT.comment
  const st = r.stats || {}
  const f = allFindings()
  const ai = r.ai
  $('#pr-out').innerHTML = `
  <div class="card pr-summary">
    <div class="pr-sum-top">
      <span class="tl-pill ${vc}">${vl}</span>
      ${r.risk ? `<span class="tl-pill risk-${E(r.risk)}">${E(r.risk[0].toUpperCase() + r.risk.slice(1))} risk</span>` : ''}
      <span class="pr-target">${E(r.project)} · ${r.mode === 'branch' ? `${E(r.head)} &rarr; ${E(r.base)}` : r.mode === 'commit' ? 'commit ' + E(r.head) : 'uncommitted changes'}</span>
      <span class="tl-faint">${T.ago(r.created_at)}</span>
    </div>
    <div class="pr-title">${E(r.title)}</div>
    ${ai ? `<div class="pr-text">${E(ai.summary)}</div>${ai.risk_reason ? `<div class="tl-faint pr-risk-why">${E(ai.risk_reason)}</div>` : ''}` : ''}
    ${r.ai_error ? `<div class="tl-note warn">${E(r.ai_error)} The quick checks below still ran.</div>` : ''}
    <div class="pr-stats">
      <span><b>${st.files || 0}</b> file${st.files === 1 ? '' : 's'}</span><span class="add">+${st.additions || 0}</span><span class="del">&minus;${st.deletions || 0}</span>
      ${st.commits ? `<span><b>${st.commits}</b> commit${st.commits === 1 ? '' : 's'}</span>` : ''}
      ${(st.skipped || []).length ? `<span class="tl-faint" title="${E(st.skipped.map(s => s.path + ' (' + s.reason + ')').join('\n'))}">${st.skipped.length} skipped (secrets, generated or binary)</span>` : ''}
      ${st.ai_truncated ? '<span class="tl-faint">Some large files were left out of the AI review</span>' : ''}
    </div>
  </div>
  <div class="tl-tabs" id="pr-tabs">
    <button data-tab="findings">Findings <span class="n">${f.length}</span></button>
    <button data-tab="description" ${ai ? '' : 'disabled title="Needs the AI review"'}>PR description</button>
    <button data-tab="diff">Diff <span class="n">${(r.files || []).length}</span></button>
    ${r.commits && r.commits.length ? `<button data-tab="commits">Commits <span class="n">${r.commits.length}</span></button>` : ''}
    <span class="grow"></span>
    <button class="tl-link" data-act="copy-review">${icon(I.copy, 13)}Copy review as Markdown</button>
  </div>
  <div id="pr-tab-body"></div>`
  setTab(S.tab)
}

function setTab(t) {
  S.tab = t
  $$('#pr-tabs [data-tab]').forEach(b => b.classList.toggle('on', b.dataset.tab === t))
  const box = $('#pr-tab-body')
  if (t === 'findings') box.innerHTML = findingsHtml()
  else if (t === 'description') box.innerHTML = descriptionHtml()
  else if (t === 'diff') { box.innerHTML = diffShell(); showFile(S.file || firstFile()) }
  else if (t === 'commits') box.innerHTML = `<div class="card tl-list">${S.review.commits.map(c =>
    `<div class="tl-li"><code>${E(c.sha)}</code><span class="grow">${E(c.subject)}</span><span class="tl-faint">${E(c.author)} · ${E(c.date)}</span></div>`).join('')}</div>`
}

function findingsHtml() {
  const r = S.review, f = allFindings()
  const counts = { all: f.length }
  for (const k in SEV) counts[k] = f.filter(x => x.severity === k).length
  const shown = S.sev === 'all' ? f : f.filter(x => x.severity === S.sev)
  const chips = ['all', ...Object.keys(SEV)].filter(k => k === 'all' || counts[k]).map(k =>
    `<button data-sev="${k}" class="${S.sev === k ? 'on' : ''}">${k === 'all' ? 'All' : SEV[k]} <span class="n">${counts[k]}</span></button>`).join('')
  const card = (x, i) => `
    <div class="pr-finding sev-${x.severity}">
      <div class="pr-f-head">
        <span class="tl-sev ${x.severity}">${SEV[x.severity]}</span>
        <span class="tl-tag">${E(x.category)}</span>
        <span class="pr-f-title">${E(x.title)}</span>
        <span class="grow"></span>
        <span class="tl-faint tl-tiny">${x.source === 'check' ? 'Quick check' : 'AI'}</span>
      </div>
      ${x.file ? `<button class="pr-loc" data-goto="${E(x.file)}" data-line="${x.line}">${E(x.file)}${x.line ? ':' + x.line : ''}</button>` : ''}
      <div class="pr-f-detail">${E(x.detail)}</div>
      ${x.suggestion ? `<div class="pr-f-sugg"><div class="tl-label">Suggestion</div><pre>${E(x.suggestion)}</pre></div>` : ''}
      <div class="pr-f-actions">
        <button class="tl-link" data-task="${i}">${icon(I.task, 13)}Add as task</button>
        <button class="tl-link" data-copyf="${i}">${icon(I.copy, 13)}Copy</button>
      </div>
    </div>`
  const ai = r.ai
  return `
  <div class="tl-chips" id="pr-sev">${chips}</div>
  ${shown.length ? shown.map(x => card(x, f.indexOf(x))).join('') : `<div class="card tl-empty-card">${f.length ? 'Nothing at this severity.' : 'No issues found. Nice and clean.'}</div>`}
  ${ai && (ai.tests_to_add.length || ai.strengths.length) ? `<div class="tl-grid2">
    ${ai.tests_to_add.length ? `<div class="card"><div class="card-title">Tests to add</div><ul class="tl-ul">${ai.tests_to_add.map(t => `<li>${E(t)}</li>`).join('')}</ul></div>` : ''}
    ${ai.strengths.length ? `<div class="card"><div class="card-title">What is good</div><ul class="tl-ul">${ai.strengths.map(t => `<li>${E(t)}</li>`).join('')}</ul></div>` : ''}
  </div>` : ''}`
}

function descriptionHtml() {
  const ai = S.review.ai
  if (!ai) return '<div class="card tl-empty-card">The PR description needs the AI review.</div>'
  return `<div class="card">
    <div class="tl-field"><label>Title</label><div class="tl-inline"><input id="pr-d-title" value="${E(ai.pr_title)}"><button class="btn btn-ghost btn-sm" data-act="copy-title">${icon(I.copy, 13)}Copy</button></div></div>
    <div class="tl-field"><label>Description (Markdown)</label><textarea id="pr-d-body" class="tl-mono" rows="16">${E(ai.pr_description)}</textarea></div>
    <div class="btn-row" style="margin-top:8px"><button class="btn btn-primary btn-sm" data-act="copy-desc">${icon(I.copy, 13)}Copy description</button>
      <button class="btn btn-ghost btn-sm" data-act="copy-both">Copy title and description</button></div>
  </div>`
}

// ── diff viewer ──
const firstFile = () => { const f = (S.review.files || []).find(x => !x.skip) || (S.review.files || [])[0]; return f && f.path }
function diffShell() {
  const counts = {}
  allFindings().forEach(x => { if (x.file) counts[x.file] = (counts[x.file] || 0) + 1 })
  const letter = { added: 'A', deleted: 'D', renamed: 'R', modified: 'M' }
  return `<div class="pr-diff-wrap card">
    <div class="pr-files">${(S.review.files || []).map(f => `
      <button class="pr-file" data-file="${E(f.path)}" title="${E(f.path)}">
        <span class="st st-${f.status}">${letter[f.status] || 'M'}</span>
        <span class="nm">${E(f.path.split('/').pop())}<small>${E(f.path.includes('/') ? f.path.slice(0, f.path.lastIndexOf('/')) : '')}</small></span>
        ${counts[f.path] ? `<span class="fc">${counts[f.path]}</span>` : ''}
        <span class="ad">+${f.additions}</span><span class="de">&minus;${f.deletions}</span>
      </button>`).join('')}</div>
    <div class="pr-diff" id="pr-diff"></div></div>`
}
function showFile(path, line) {
  S.file = path
  $$('.pr-file').forEach(b => b.classList.toggle('on', b.dataset.file === path))
  const f = (S.review.files || []).find(x => x.path === path)
  const box = $('#pr-diff')
  if (!f || !box) return
  const head = `<div class="pr-diff-head"><b>${E(f.path)}</b>${f.old_path ? ` <span class="tl-faint">from ${E(f.old_path)}</span>` : ''}</div>`
  if (f.skip === 'secret') { box.innerHTML = head + '<div class="tl-empty-card">This looks like a secrets file. Its contents are not shown or sent to the AI.</div>'; return }
  if (f.binary) { box.innerHTML = head + '<div class="tl-empty-card">Binary file.</div>'; return }
  if (!f.patch) { box.innerHTML = head + '<div class="tl-empty-card">No textual changes (rename or mode change only), or the diff was too large to keep.</div>'; return }
  const notes = {}
  allFindings().filter(x => x.file === f.path).forEach(x => { (notes[x.line] = notes[x.line] || []).push(x) })
  let o = 0, n = 0, rows = ''
  for (const l of f.patch.split('\n')) {
    const m = l.match(/^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@(.*)$/)
    if (m) { o = +m[1]; n = +m[2]; rows += `<tr class="hunk"><td></td><td></td><td>${E(l)}</td></tr>`; continue }
    let cls = '', ol = '', nl = ''
    if (l.startsWith('+')) { cls = 'add'; nl = n++ }
    else if (l.startsWith('-')) { cls = 'del'; ol = o++ }
    else if (l.startsWith('\\')) { cls = 'meta' }
    else { ol = o++; nl = n++ }
    rows += `<tr class="${cls}" ${nl !== '' ? `data-ln="${nl}"` : ''}><td class="ln">${ol}</td><td class="ln">${nl}</td><td class="code">${E(l.slice(1)) || ' '}</td></tr>`
    if (nl !== '' && notes[nl]) {
      rows += notes[nl].map(x => `<tr class="note"><td colspan="3"><div class="pr-inline sev-${x.severity}"><span class="tl-sev ${x.severity}">${SEV[x.severity]}</span> <b>${E(x.title)}</b><div>${E(x.detail)}</div>${x.suggestion ? `<pre>${E(x.suggestion)}</pre>` : ''}</div></td></tr>`).join('')
      delete notes[nl]
    }
  }
  const loose = Object.values(notes).flat()
  box.innerHTML = head + (loose.length ? loose.map(x => `<div class="pr-inline sev-${x.severity}" style="margin:10px"><span class="tl-sev ${x.severity}">${SEV[x.severity]}</span> <b>${E(x.title)}</b>${x.line ? ` <span class="tl-faint">line ${x.line}</span>` : ''}<div>${E(x.detail)}</div></div>`).join('') : '') +
    `<table class="pr-table">${rows}</table>` + (f.truncated ? '<div class="tl-empty-card">The rest of this diff was too long to show.</div>' : '')
  if (line) {
    const row = box.querySelector(`tr[data-ln="${line}"]`)
    if (row) { row.classList.add('flash'); row.scrollIntoView({ block: 'center' }) }
  } else box.scrollTop = 0
}

// ── markdown export and tasks ──
function reviewMarkdown() {
  const r = S.review, ai = r.ai, f = allFindings()
  let md = `# Review: ${r.title}\n\n**Verdict:** ${(VERDICT[r.verdict] || VERDICT.comment)[0]}` + (r.risk ? ` · **Risk:** ${r.risk}` : '') + '\n\n'
  if (ai) md += ai.summary + '\n\n'
  if (f.length) {
    md += '## Findings\n\n'
    for (const x of f) md += `- **[${SEV[x.severity]}] ${x.title}**${x.file ? ` (\`${x.file}${x.line ? ':' + x.line : ''}\`)` : ''}: ${x.detail}${x.suggestion ? `\n  - Suggestion: ${x.suggestion.replace(/\n/g, '\n    ')}` : ''}\n`
    md += '\n'
  }
  if (ai && ai.tests_to_add.length) md += '## Tests to add\n\n' + ai.tests_to_add.map(t => `- ${t}`).join('\n') + '\n'
  return md
}
async function addTask(i) {
  const x = allFindings()[i], r = S.review
  const pri = { blocker: 'high', major: 'high', minor: 'medium', nit: 'low' }[x.severity] || 'medium'
  try {
    await api('POST', '/tasks', {
      title: ('Fix: ' + x.title).slice(0, 200), priority: pri, project: r.project, repo_path: r.repo_path,
      branch: r.mode === 'branch' ? r.head : null,
      notes: `${x.file ? x.file + (x.line ? ':' + x.line : '') + '\n' : ''}${x.detail}${x.suggestion ? '\n\nSuggestion:\n' + x.suggestion : ''}\n\nFrom PR review #${r.id}`,
    })
    toast('Task added')
  } catch (e) { toast('Could not add the task: ' + e.message) }
}

async function showHistory() {
  const box = $('#pr-history')
  if (box.classList.contains('open')) { box.classList.remove('open'); return }
  box.innerHTML = '<div class="tl-menu-title">Loading</div>'; box.classList.add('open')
  try {
    const h = await api('GET', '/pr-review/history')
    box.innerHTML = '<div class="tl-menu-title">Past reviews</div>' + (h.length ? h.map(x => {
      const [vl, vc] = VERDICT[x.verdict] || VERDICT.comment
      return `<button data-load="${x.id}"><span class="tl-dot ${vc}" title="${vl}"></span><span class="nm"><b>${E(x.project)}</b> ${E(x.title)}</span><span class="tm">${T.ago(x.created_at)}</span></button>`
    }).join('') : '<div class="tl-empty">No reviews yet.</div>')
  } catch (e) { box.innerHTML = `<div class="tl-empty">${E(e.message)}</div>` }
}

function bind() {
  const root = ROOT()
  root.addEventListener('click', async (e) => {
    const t = e.target
    const mode = t.closest('#pr-mode [data-mode]'); if (mode) return setMode(mode.dataset.mode)
    const tab = t.closest('#pr-tabs [data-tab]'); if (tab && !tab.disabled) return setTab(tab.dataset.tab)
    const sev = t.closest('#pr-sev [data-sev]'); if (sev) { S.sev = sev.dataset.sev; return setTab('findings') }
    const go = t.closest('[data-goto]'); if (go) { S.file = go.dataset.goto; setTab('diff'); return showFile(go.dataset.goto, +go.dataset.line) }
    const file = t.closest('.pr-file'); if (file) return showFile(file.dataset.file)
    const task = t.closest('[data-task]'); if (task) return addTask(+task.dataset.task)
    const cf = t.closest('[data-copyf]'); if (cf) { const x = allFindings()[+cf.dataset.copyf]; return T.copy(`[${SEV[x.severity]}] ${x.title}${x.file ? ` (${x.file}${x.line ? ':' + x.line : ''})` : ''}\n${x.detail}${x.suggestion ? '\n\nSuggestion:\n' + x.suggestion : ''}`, 'Finding') }
    const ld = t.closest('[data-load]')
    if (ld) {
      $('#pr-history').classList.remove('open')
      try { S.review = await api('GET', '/pr-review/history/' + ld.dataset.load); S.tab = 'findings'; S.sev = 'all'; S.file = null; renderReview() } catch (err) { toast(err.message) }
      return
    }
    const a = t.closest('[data-act]')
    if (!a) { if (!t.closest('.tl-menu-wrap')) $('#pr-history').classList.remove('open'); return }
    const act = a.dataset.act
    if (act === 'review') runReview()
    else if (act === 'history') showHistory()
    else if (act === 'copy-review') T.copy(reviewMarkdown(), 'Review')
    else if (act === 'copy-title') T.copy($('#pr-d-title').value, 'Title')
    else if (act === 'copy-desc') T.copy($('#pr-d-body').value, 'Description')
    else if (act === 'copy-both') T.copy($('#pr-d-title').value + '\n\n' + $('#pr-d-body').value, 'PR text')
  })
  $('#pr-repo').addEventListener('change', (e) => { S.repo = e.target.value; save(); loadBranches() })
  $('#pr-focus').addEventListener('keydown', (e) => { if (e.key === 'Enter') runReview() })
}

window.loadPrReview = async function () {
  const root = ROOT()
  if (!root) return
  if (!S.built) {
    root.innerHTML = shell(); S.built = true; bind()
    try { await loadRepos() } catch (e) { $('#pr-out').innerHTML = `<div class="card tl-empty-card">${E(e.message)}</div>` }
  } else if (S.repo) loadBranches()
}
})()
