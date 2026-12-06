/* Orbit · Upskill Challenge. Progression console.
   Runs inside the existing dashboard (ui.html) and uses its globals: api(), toast(), esc().
   All data lives in the backend (/upskill/*); the browser holds only view state. */
(function () {
'use strict'

// ─────────────────────────── state & helpers ───────────────────────────
const S = { view: 'console', day: null, meta: null, flat: null, flatMap: null, dueCount: 0,
            fq: '', ftrack: '', fstatus: '', openLevel: null, cTab: 'design', lTab: 'xp', logTab: 'block',
            topicTab: 'overview', modalStack: [], lesson: null, libq: '', libIndex: null }
const up = (m, p, b) => api(m, '/upskill' + p, b)
const $ = (s, r) => (r || document).querySelector(s)
const $$ = (s, r) => Array.from((r || document).querySelectorAll(s))
const E = (s) => esc(s == null ? '' : s)
const ROOT = () => document.getElementById('tab-upskill')
const ST = { not_started: 'Not started', in_progress: 'In progress', practicing: 'Practicing', review_due: 'Review due', mastered: 'Mastered' }
const TCOL = { 1: 'var(--up-t1)', 2: 'var(--up-t2)', 3: 'var(--up-t3)', 4: 'var(--up-t4)', 5: 'var(--up-t5)', 6: 'var(--up-t6)' }
const STCOL = { not_started: 'rgba(255,255,255,.12)', in_progress: '#38bdf8', practicing: '#818cf8', review_due: '#f59e0b', mastered: '#34d399' }
const LV_STATE = { current: 'Current', achieved: 'Achieved', gate_pending: 'Gate pending', xp_pending: 'XP pending', locked: 'Locked' }
const SECS = [['dsa', 'DSA / problem solving'], ['recall', 'Concept recall / explanation'], ['practical', 'Practical implementation'],
              ['design', 'System design / architecture'], ['reflection', 'Reflection / revision discipline']]

const D = (s) => { if (!s) return '-'; const d = new Date(s + 'T00:00:00'); return d.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' }) }
const pct = (a, b) => (b ? Math.min(100, Math.round((a / b) * 100)) : 0)
const chip = (cls, label, extra) => `<span class="up-chip st-${cls} ${extra || ''}">${E(label)}</span>`
const stChip = (s) => chip(s, ST[s] || s)
const bar = (p, cls) => `<div class="up-bar ${cls || ''}"><i style="width:${p}%"></i></div>`
const today0 = () => { const d = new Date(); return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0') }
const tip = (t) => `<div class="up-note info up-small">${t}</div>`

function fd(form) {
  const o = {}
  $$('[name]', form).forEach((el) => {
    if (el.disabled) return
    if (el.type === 'checkbox') { if (el.dataset.multi) { (o[el.name] = o[el.name] || []); if (el.checked) o[el.name].push(Number(el.value)) } else o[el.name] = el.checked }
    else if (el.type === 'radio') { if (el.checked) o[el.name] = el.value }
    else if (el.type === 'number') o[el.name] = el.value === '' ? null : Number(el.value)
    else o[el.name] = el.value
  })
  return o
}

function xpToast(res, okMsg) {
  const x = res && (res.xp && res.xp.awarded !== undefined ? res.xp : (res.result && res.result.xp))
  if (x && x.awarded) toast(`+${x.xp} XP${okMsg ? ' · ' + okMsg : ''}`)
  else if (x && x.reason) toast(x.reason)
  else if (okMsg) toast(okMsg)
}

async function flatTopics() {
  if (S.flat) return S.flat
  const t = await up('GET', '/curriculum')
  S.flat = []; S.flatMap = {}
  t.tracks.forEach((tr) => tr.modules.forEach((m) => m.topics.forEach((i) => {
    const label = `T${tr.id}.${m.ord} · ${i.title}`
    S.flat.push({ id: i.id, label }); S.flatMap[label] = i.id
  })))
  return S.flat
}
const topicPicker = (name, ph, required) => `<input name="${name}" list="up-dl" placeholder="${ph || 'Search curriculum topic…'}" autocomplete="off" ${required ? 'required' : ''}>`
function datalist() { return `<datalist id="up-dl">${(S.flat || []).map((t) => `<option value="${E(t.label)}"></option>`).join('')}</datalist>` }
function resolveTopic(label, optional) {
  if (!label) { if (optional) return null; throw new Error('Pick a curriculum topic') }
  const id = S.flatMap && S.flatMap[label]
  if (!id) throw new Error('Choose a topic from the suggestion list')
  return id
}

// ─────────────────────────── modal ───────────────────────────
function openModal(html, cls) {
  closeModal()
  const m = document.createElement('div')
  m.className = 'up-modal'; m.id = 'up-modal'
  m.innerHTML = `<div class="box ${cls || ''}"><button class="up-x" data-act="closeModal" aria-label="Close">×</button>${html}</div>`
  m.addEventListener('mousedown', (e) => { if (e.target === m) closeModal() })
  ROOT().appendChild(m)
  return m
}
function closeModal() { const m = $('#up-modal'); if (m) m.remove() }
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeModal() })

// ─────────────────────────── shell & routing ───────────────────────────
const VIEWS = [['console', 'Console'], ['day', 'Today'], ['roadmap', 'Roadmap'], ['curriculum', 'Curriculum'], ['library', 'Library'], ['reviews', 'Reviews'],
               ['levels', 'Levels & Gates'], ['assess', 'Assessments'], ['career', 'Projects & Interview'], ['ledger', 'Ledger & Badges'], ['settings', 'Settings']]

function shell() {
  const r = ROOT()
  if ($('#up-body', r)) return
  r.innerHTML = `<div class="up-head"><div><div class="up-eyebrow">Upskill Challenge · 30 weeks · 210 days</div>
      <div class="page-title">Engineering Progression Console</div></div></div>
    <div class="page-sub">Evidence-based progress through six tracks. XP only comes from verifiable work; ranks need both XP and a passed competency gate.</div>
    <div class="up-nav" id="up-nav"></div><div id="up-body"></div>`
}
function paintNav() {
  $('#up-nav').innerHTML = VIEWS.map(([k, l]) => `<button class="${S.view === k ? 'on' : ''}" data-act="go" data-view="${k}">${l}${k === 'reviews' && S.dueCount ? `<span class="dot">${S.dueCount}</span>` : ''}</button>`).join('')
}
async function go(view, extra) { S.view = view; if (extra) Object.assign(S, extra); await render() }

async function render() {
  shell(); paintNav()
  const body = $('#up-body')
  const y = ROOT().parentElement.scrollTop
  try {
    if (!S.meta) S.meta = await up('GET', '/meta')
    const v = { console: vConsole, day: vDay, roadmap: vRoadmap, curriculum: vCurriculum, library: vLibrary, reviews: vReviews, levels: vLevels,
                assess: vAssess, career: vCareer, ledger: vLedger, settings: vSettings }[S.view]
    body.innerHTML = await v()
    await postRender()
  } catch (e) { body.innerHTML = `<div class="card"><div class="up-note">Couldn't load this view: ${E(e.message)}</div></div>` }
  paintNav()
}
async function postRender() {
  if (['day', 'ledger', 'career'].includes(S.view)) { await flatTopics(); const old = $('#up-dl'); if (old) old.remove(); ROOT().insertAdjacentHTML('beforeend', datalist()) }
}
async function refreshDue() { try { const q = await up('GET', '/reviews'); S.dueCount = q.due.length; paintNav() } catch (e) { /* non-fatal */ } }
window.loadUpskill = async function () { await render(); refreshDue() }

// ─────────────────────────── 1 · Console ───────────────────────────
function startCard(goal) {   // `goal`: the one saved earlier, so restarting does not mean retyping it
  return `<div class="card" style="max-width:760px"><div class="card-title">Begin the challenge</div>
    <p class="up-muted" style="line-height:1.6;margin-bottom:14px">The complete 30-week / 210-day plan and the full six-track curriculum are already loaded from your source documents.
    Starting the clock assigns Day 1 to the date you choose and schedules every later day one-per-day. You can reschedule or recover any time. The original plan is never overwritten.</p>
    <form data-form="start" class="up-form">
      <div class="form-row"><label>Start date</label><input type="date" name="start_date" value="${today0()}"></div>
      <div class="form-row"><label>Your goal (needed for the Level 1 gate)</label><input name="goal" value="${E(goal || '')}" placeholder="e.g. Land a Senior AI/Backend Engineer role" required></div>
      <div class="full"><button class="btn btn-primary">Start Day 1</button></div></form></div>`
}

function ring(level, p) {
  const c = 2 * Math.PI * 42
  return `<div class="up-ring"><svg width="96" height="96" viewBox="0 0 96 96"><circle cx="48" cy="48" r="42" fill="none" stroke="rgba(255,255,255,.07)" stroke-width="7"/>
    <circle cx="48" cy="48" r="42" fill="none" stroke="url(#upg)" stroke-width="7" stroke-linecap="round" stroke-dasharray="${c}" stroke-dashoffset="${c * (1 - p / 100)}"/>
    <defs><linearGradient id="upg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6366f1"/><stop offset="1" stop-color="#38bdf8"/></linearGradient></defs></svg>
    <div class="n"><b>${level}</b><span>/ 20</span></div></div>`
}

function timeBars(planned, actual, labels) {
  const cats = Object.keys(planned)
  const extra = Object.keys(actual).filter((c) => !(c in planned))
  return [...cats, ...extra].map((c) => {
    const p = planned[c] || 0, a = actual[c] || 0
    return `<div class="up-time"><span>${E(labels[c] || c)}</span>${bar(pct(a, p || a), a >= p && p ? 'ok' : '')}<span class="n">${a}/${p} min</span></div>`
  }).join('')
}

async function vConsole() {
  const d = await up('GET', '/dashboard')
  S.dueCount = d.reviews.due_count
  if (!d.challenge.started) return startCard(d.challenge.goal)
  const r = d.rank, ch = d.challenge, nx = r.next, w = d.week, t = d.today
  const ringPct = nx ? pct(r.xp - r.level_floor_xp, Math.max(1, nx.xp_threshold - r.level_floor_xp)) : 100
  const day = t.days[0]
  const wkStrip = Array.from({ length: 30 }, (_, i) => {
    const n = i + 1, closed = ch.week_closed[i]
    return `<i class="${closed === 7 ? 'done' : closed ? 'part' : ''} ${n === ch.current_week ? 'cur' : ''}" style="--p:${pct(closed, 7)}%" title="Week ${n}: ${closed}/7 days closed"></i>`
  }).join('')
  const gateTxt = nx ? `${nx.requirements_met}/${nx.requirements_total} requirements${nx.assessment_needed ? ` · gate assessment ${nx.assessment_passed ? 'passed' : 'pending'}` : ''}` : ''
  return `<div class="up-grid">
  <div class="card c6"><div class="card-title">Rank</div>
    <div class="up-rank">${ring(r.level, ringPct)}
      <div style="flex:1;min-width:0"><div class="up-rankname">${E(r.rank)}</div>
        <div class="up-small up-muted">Level ${r.level} of 20 · <span class="up-mono">${r.xp.toLocaleString()}</span> XP</div>
        ${nx ? `<div class="up-xpbar"><i style="width:${ringPct}%"></i></div>
        <div class="up-between up-tiny up-muted"><span>Next: <b style="color:var(--text)">L${nx.level} ${E(nx.rank)}</b></span><span class="up-mono">${r.xp.toLocaleString()} / ${nx.xp_threshold.toLocaleString()} XP</span></div>` : '<div class="up-note ok" style="margin-top:10px">Master Engineer reached.</div>'}
      </div></div>
    ${r.pending_note ? `<div class="up-note" style="margin-top:12px">${E(r.pending_note)}</div>` : ''}</div>

  <div class="card c6"><div class="card-title">Signals</div>
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:14px">
      <div class="up-stat"><div class="v">+${r.xp_today}</div><div class="l">XP today</div></div>
      <div class="up-stat"><div class="v">${d.streak.current}</div><div class="l">Day streak</div><div class="s up-tiny up-muted">best ${d.streak.best}</div></div>
      <div class="up-stat"><div class="v">${ch.days_closed}<span class="up-faint" style="font-size:15px">/210</span></div><div class="l">Days closed</div><div class="s up-tiny up-muted">${ch.percent}%</div></div>
      <div class="up-stat"><div class="v">${ch.weeks_done}<span class="up-faint" style="font-size:15px">/30</span></div><div class="l">Weeks done</div></div></div>
    <div class="up-weeks" title="30-week progress">${wkStrip}</div>
    <div class="up-between up-tiny up-muted" style="margin-top:8px"><span>Week ${ch.current_week} of 30</span><span>${ch.ahead_behind_days == null ? '' : ch.ahead_behind_days === 0 ? 'on schedule' : ch.ahead_behind_days > 0 ? `${ch.ahead_behind_days} d ahead` : `${-ch.ahead_behind_days} d behind plan`}</span></div></div>

  <div class="card c6"><div class="card-title">Next competency gate</div>
    ${nx ? `<div class="up-between"><div><div class="up-h">Level ${nx.level} · ${E(nx.rank)}</div><div class="up-small up-muted" style="max-width:420px">${E(nx.text)}</div></div>${chip(nx.state, LV_STATE[nx.state] || nx.state)}</div>
      <div style="margin:14px 0 6px">${bar(pct(nx.requirements_met, nx.requirements_total))}</div>
      <div class="up-small up-muted">${E(gateTxt)} · ${nx.xp_needed > 0 ? `<span class="up-mono">${nx.xp_needed}</span> XP to go` : 'XP threshold met'}</div>
      <div class="btn-row" style="margin-top:12px"><button class="btn btn-ghost btn-sm" data-act="openLevel" data-level="${nx.level}">View requirements</button></div>` : '<div class="up-empty">All gates passed.</div>'}</div>

  <div class="card c6"><div class="card-title">Week ${w.week} · ${E(w.title)}</div>
    <div class="up-small up-muted" style="line-height:1.55;margin-bottom:10px">${E(w.focus)}</div>
    <div class="up-days">${w.days.map((x, i) => `<div class="up-day ${x.status} ${x.scheduled_date === today0() ? 'today' : ''} ${x.is_review ? 'review' : ''}" data-act="openDay" data-day="${x.day_no}"><b>${i + 1}</b>${x.is_review ? 'review' : D(x.scheduled_date).split(',')[0]}</div>`).join('')}</div>
    <div class="up-row" style="margin-top:12px">${chip('plain', 'Target: ' + w.target_rank, 'solid plain')}${chip(w.milestone.status === 'accepted' ? 'accepted' : 'pending', 'Milestone ' + (w.milestone.status === 'accepted' ? 'accepted' : 'pending'))}${chip(w.assessment.status, 'Assessment: ' + w.assessment.status.replace('_', ' '))}</div>
    <div class="up-small up-muted" style="margin-top:8px"><b style="color:var(--text-2)">Deliverable:</b> ${E(w.deliverable)}</div></div>

  <div class="card c8"><div class="card-title"><span>Today's study plan</span></div>
    ${day ? `<div class="up-between" style="margin-bottom:8px"><div><div class="up-h">Day ${day.day_no} <span class="up-muted" style="font-weight:500">· Week ${day.week}, day ${day.day_in_week}</span> ${day.moved ? chip('warn', 'moved', 'warn') : ''}</div>
      <div class="up-small up-muted">${t.scheduled_today ? D(day.scheduled_date) : `No day is scheduled today. Next up is Day ${day.day_no} (${D(day.scheduled_date)})`} ${t.days.length > 1 ? `· +${t.days.length - 1} more scheduled today` : ''}</div></div>
      <button class="btn btn-primary btn-sm" data-act="openDay" data-day="${day.day_no}">Open day →</button></div>
      <div class="up-plan">${E(day.plan_text)}</div>
      <div class="up-sec">Planned vs actual · ${t.actual_total}/${t.planned_total} min today</div>${timeBars(t.planned, t.actual, t.category_labels)}` : '<div class="up-empty">Every day is closed. 🎉</div>'}</div>

  <div class="card c4"><div class="card-title"><span>Spaced reviews</span><span class="up-link" style="margin-left:auto" data-act="go" data-view="reviews">All →</span></div>
    <div class="up-between" style="margin-bottom:6px"><span class="up-mono" style="font-size:24px;font-weight:650">${d.reviews.due_count}</span><span class="up-small up-muted">due · ${d.reviews.overdue_count} overdue</span></div>
    ${d.reviews.due.length ? `<div class="up-list">${d.reviews.due.slice(0, 5).map((x) => `<div class="up-item click" data-act="topic" data-id="${x.id}"><div class="grow"><div class="up-small">${E(x.title)}</div><div class="up-tiny up-faint">${x.overdue_days > 0 ? x.overdue_days + ' d overdue' : 'due today'} · ${x.interval_days}-day review</div></div></div>`).join('')}</div>` : '<div class="up-empty">Nothing due. Reviews appear 1, 3, 7, 14 and 30 days after you learn something.</div>'}
    ${d.reviews.upcoming.length ? `<div class="up-tiny up-faint" style="margin-top:8px">Next up: ${E(d.reviews.upcoming[0].title)} · ${D(d.reviews.upcoming[0].next_review_date)}</div>` : ''}</div>

  <div class="card c8"><div class="card-title">Track mastery</div>
    ${d.tracks.map((tr) => `<div style="margin-bottom:14px"><div class="up-between up-small" style="margin-bottom:6px"><span><span style="color:${TCOL[tr.id]}">●</span> ${E(tr.name)}</span><span class="up-mono up-muted">${tr.counts.mastered || 0} mastered · ${tr.started_pct}% started · ${tr.total}</span></div>
      <div class="up-stack" title="${E(Object.entries(tr.counts).map(([k, v]) => ST[k] + ' ' + v).join(' · '))}">${['mastered', 'review_due', 'practicing', 'in_progress'].map((k) => `<i style="width:${pct(tr.counts[k] || 0, tr.total)}%;background:${STCOL[k]}"></i>`).join('')}</div></div>`).join('')}
    <div class="up-row up-tiny up-muted">${['mastered', 'practicing', 'review_due', 'in_progress'].map((k) => `<span><span style="color:${STCOL[k]}">●</span> ${ST[k]}</span>`).join('')}</div></div>

  <div class="card c4"><div class="card-title">Outstanding</div>
    ${outstanding(d.outstanding)}</div>

  <div class="card c4"><div class="card-title">Achievements</div>
    <div class="up-between"><span class="up-mono" style="font-size:24px;font-weight:650">${d.achievements.unlocked}<span class="up-faint" style="font-size:14px">/${d.achievements.total}</span></span><span class="up-link up-small" data-act="openLedger" data-tab="badges">Gallery →</span></div>
    ${d.achievements.latest.map((a) => `<div class="up-small" style="margin-top:8px">🏅 ${E(a.title)} <span class="up-faint">· ${D(a.date)}</span></div>`).join('') || '<div class="up-empty">Badges are milestones, not shortcuts. They never replace a gate.</div>'}</div>

  <div class="card c4"><div class="card-title">Milestone project</div>
    <div class="up-small" style="line-height:1.55">${E(d.milestone.deliverable)}</div>
    <div class="up-row" style="margin:10px 0">${chip(d.milestone.status === 'accepted' ? 'accepted' : 'pending', d.milestone.status === 'accepted' ? 'Accepted · +50 XP' : 'Awaiting evidence')}</div>
    <div class="up-between up-small up-muted"><span>Capstone acceptance</span><span class="up-mono">${d.capstone.done}/${d.capstone.total}</span></div>${bar(pct(d.capstone.done, d.capstone.total))}
    <div class="btn-row" style="margin-top:12px"><button class="btn btn-ghost btn-sm" data-act="openCareer" data-tab="milestones">Milestones</button></div></div>

  <div class="card c4"><div class="card-title">Streak</div>
    <div class="up-between"><span class="up-mono" style="font-size:24px;font-weight:650">${d.streak.current}<span class="up-faint" style="font-size:14px"> days</span></span><span class="up-small up-muted">best ${d.streak.best}</span></div>
    <div class="up-small up-muted" style="margin:8px 0">${d.streak.today_counted ? 'Today counts ✓' : `A day counts at ≥ ${d.streak.min_minutes} focused min. Missing a day never costs XP or rank.`}</div>
    <button class="btn btn-ghost btn-sm" data-act="restDay">Declare a rest day</button></div>
  </div>`
}

function outstanding(o) {
  const rows = []
  if (o.backlog.length) rows.push(`<div class="up-note"><b>${o.backlog.length} day${o.backlog.length > 1 ? 's' : ''} behind.</b> No catch-up pile-up: shift the remaining plan forward, one day per date.
    <div class="btn-row" style="margin-top:8px"><button class="btn btn-ghost btn-sm" data-act="recoverPreview">Recovery plan</button></div></div>`)
  o.retakes.forEach((r) => rows.push(`<div class="up-item"><div class="grow up-small">Week ${r.week} assessment needs a retake${r.retake_date ? ' · on/after ' + D(r.retake_date) : ''}</div><span class="up-link up-small" data-act="go" data-view="assess">Open</span></div>`))
  o.remediation.slice(0, 5).forEach((x) => rows.push(`<div class="up-item"><div class="grow up-small">${E(x.title)}<div class="up-tiny up-faint">${x.due_date ? 'by ' + D(x.due_date) : ''}</div></div></div>`))
  if (o.overdue_reviews) rows.push(`<div class="up-small up-muted" style="padding:6px 0">${o.overdue_reviews} overdue review${o.overdue_reviews > 1 ? 's' : ''}</div>`)
  return rows.join('') || '<div class="up-empty">Nothing outstanding. You\'re clear.</div>'
}

// ─────────────────────────── 2 · Day view ───────────────────────────
async function vDay() {
  if (!S.day) { const d = await up('GET', '/dashboard'); if (!d.challenge.started) return startCard(d.challenge.goal); S.day = d.challenge.focus_day || 1 }
  const d = await up('GET', '/days/' + S.day)
  const labels = d.category_labels
  const cats = Object.keys(d.planned_minutes)
  const catOpts = Object.keys(labels).map((c) => `<option value="${c}">${E(labels[c])}</option>`).join('')
  const tabs = [['block', 'Study block'], ['dsa', 'DSA solve'], ['artifact', 'Practical'], ['explain', 'Explain-back']]
  const logForm = {
    block: `<form data-form="block" class="up-form"><input type="hidden" name="day_no" value="${d.day_no}">
      <div class="form-row"><label>Block</label><select name="category">${catOpts}</select></div>
      <div class="form-row"><label>Focused minutes</label><input type="number" name="minutes" min="1" max="480" value="${Math.max(10, d.planned_minutes[cats[0]] || 30)}" required></div>
      <div class="form-row full"><label>What did you learn / do? (required for XP)</label><textarea name="learned" placeholder="One or two concrete sentences. What can you now do or explain?"></textarea></div>
      <div class="form-row full"><label>Linked topic (optional)</label>${topicPicker('topic', 'Search curriculum…')}</div>
      <div class="full up-row"><button class="btn btn-primary btn-sm">Log block</button><span class="up-tiny up-faint">+10 XP per category per day · min ${15} min + a note</span></div></form>`,
    dsa: `<form data-form="dsa" class="up-form"><input type="hidden" name="day_no" value="${d.day_no}">
      <div class="form-row"><label>Problem title</label><input name="title" required></div><div class="form-row"><label>Link</label><input name="url" placeholder="https://leetcode.com/…"></div>
      <div class="form-row"><label>Difficulty</label><select name="difficulty"><option value="">-</option><option>easy</option><option>medium</option><option>hard</option></select></div>
      <div class="form-row"><label>Pattern</label><input name="pattern" placeholder="two pointers, DP…"></div>
      <div class="form-row full"><label>Approach (in your own words)</label><textarea name="approach" required></textarea></div>
      <div class="form-row"><label>Time complexity</label><input name="time_complexity" placeholder="O(n)" required></div><div class="form-row"><label>Space complexity</label><input name="space_complexity" placeholder="O(1)"></div>
      <div class="form-row"><label>Minutes taken</label><input type="number" name="minutes" min="1"></div><div class="form-row"><label>Hints used</label><input type="number" name="hints_used" min="0" value="0"></div>
      <div class="form-row full"><label>Linked topic (optional)</label>${topicPicker('topic')}</div>
      <div class="full up-checks"><label><input type="checkbox" name="independent"> I solved it independently. No copied solution</label></div>
      <div class="full up-row"><button class="btn btn-primary btn-sm">Log solve</button><span class="up-tiny up-faint">+10 XP once per problem · assisted solves are logged without XP</span></div></form>`,
    artifact: `<form data-form="artifact" class="up-form"><input type="hidden" name="day_no" value="${d.day_no}">
      <div class="form-row"><label>What did you build?</label><input name="title" required></div><div class="form-row"><label>Evidence link (commit / PR / repo / demo)</label><input name="url"></div>
      <div class="form-row full"><label>Notes (≥ 20 chars if there is no link)</label><textarea name="notes"></textarea></div>
      <div class="form-row"><label>Badge tag (optional)</label><select name="tag"><option value="">-</option>${Object.entries(S.meta.artifact_tags).map(([k, v]) => `<option value="${k}">${E(v)}</option>`).join('')}</select></div>
      <div class="form-row"><label>Linked topic (optional)</label>${topicPicker('topic')}</div>
      <div class="full up-row"><button class="btn btn-primary btn-sm">Log implementation</button><span class="up-tiny up-faint">+15 XP · same evidence can't pay twice</span></div></form>`,
    explain: `<form data-form="explainDay" class="up-form"><input type="hidden" name="day_no" value="${d.day_no}">
      <div class="form-row full"><label>Topic</label>${topicPicker('topic', 'Which concept did you explain?', true)}</div>
      <div class="form-row full"><label>Your explanation (≥ 40 chars): written after closing your notes</label><textarea name="text" required></textarea></div>
      <div class="full up-checks"><label><input type="checkbox" name="without_notes"> I explained this without looking at notes</label></div>
      <div class="full up-row"><button class="btn btn-primary btn-sm">Record explanation</button><span class="up-tiny up-faint">+10 XP once per topic</span></div></form>`,
  }[S.logTab]
  const done = d.status === 'completed' || d.status === 'partial'
  return `<div class="up-between" style="margin-bottom:14px;flex-wrap:wrap"><div class="up-row">
      <button class="btn btn-ghost btn-sm" data-act="dayNav" data-n="${d.day_no - 1}" ${d.day_no <= 1 ? 'disabled' : ''}>←</button>
      <span class="up-mono" style="font-weight:650">Day ${d.day_no}<span class="up-faint"> / 210</span></span>
      <button class="btn btn-ghost btn-sm" data-act="dayNav" data-n="${d.day_no + 1}" ${d.day_no >= 210 ? 'disabled' : ''}>→</button>
      <button class="btn btn-ghost btn-sm" data-act="dayFocus">Current day</button></div>
    <div class="up-row">${chip(d.status, d.status.replace('_', ' '))}${d.moved ? chip('warn', 'moved from ' + D(d.original_date), 'warn') : ''}</div></div>
  <div class="up-grid">
  <div class="c8 up-col">
    <div class="card"><div class="up-eyebrow">Week ${d.week} · ${E(d.week_title)} · ${E(d.label)}${d.is_review ? ' · revision & assessment day' : ''}</div>
      <div class="up-h" style="font-size:17px">${D(d.scheduled_date)}</div>
      <div class="up-plan" style="margin:12px 0">${E(d.plan_text)}</div>
      <div class="up-sec" style="margin-top:6px">Tasks <span class="up-faint" style="text-transform:none;letter-spacing:0">- ticking tracks your progress; XP only comes from logged evidence</span></div>
      ${d.tasks.map((t) => `<label class="up-task ${t.done ? 'done' : ''}"><input type="checkbox" data-change="task" data-day="${d.day_no}" data-idx="${t.idx}" ${t.done ? 'checked' : ''}><span>${E(t.text)}</span></label>`).join('')}
      ${d.deliverable && d.is_review ? `<div class="up-note info" style="margin-top:10px"><b>Weekly deliverable:</b> ${E(d.deliverable)}</div>` : ''}</div>

    ${d.lessons.length ? `<div class="card"><div class="card-title"><span>Study material · ${d.lessons.reduce((a, l) => a + l.minutes, 0)} min</span><span class="up-link" style="margin-left:auto" data-act="go" data-view="library">Library →</span></div>
      <div class="up-list">${d.lessons.map((l) => `<div class="up-item click" data-act="lesson" data-id="${E(l.id)}"><div class="grow"><div class="up-small"><b>${E(l.title)}</b></div><div class="up-tiny up-faint">${E(l.summary)}</div></div><span class="up-tiny up-faint">${l.minutes} min</span>${l.studied_at ? chip('done', 'Studied') : ''}</div>`).join('')}</div></div>` : ''}

    <div class="card"><div class="card-title"><span>Time · ${d.actual_total}/${d.planned_total} min</span><span style="margin-left:auto" class="up-row"><button class="btn btn-ghost btn-sm" data-act="focus" data-min="25">▶ 25m focus</button><button class="btn btn-ghost btn-sm" data-act="focus" data-min="50">▶ 50m</button></span></div>
      ${timeBars(d.planned_minutes, d.actual_minutes, labels)}
      ${d.blocks.length ? `<div class="up-sec">Logged blocks</div><div class="up-list">${d.blocks.map((b) => `<div class="up-item"><div class="grow"><div class="up-small"><b>${E(labels[b.category] || b.category)}</b> · <span class="up-mono">${b.minutes} min</span></div><div class="up-small up-muted">${E(b.learned)}</div></div><div class="up-tiny up-faint">${D(b.date)}</div></div>`).join('')}</div>` : ''}
      <div class="up-sec">Log activity</div><div class="up-tabs">${tabs.map(([k, l]) => `<button class="${S.logTab === k ? 'on' : ''}" data-act="logTab" data-tab="${k}">${l}</button>`).join('')}</div>${logForm}</div>

    ${d.is_review ? weeklyPanel(d) : ''}

    <div class="card"><div class="card-title">Daily reflection & notes</div>
      <div class="form-row"><label>Reflection: what clicked, what's fuzzy, what will you revisit?</label><textarea data-change="dayText" data-day="${d.day_no}" data-field="reflection" rows="3">${E(d.reflection)}</textarea></div>
      <div class="form-row"><label>Notes</label><textarea data-change="dayText" data-day="${d.day_no}" data-field="notes" rows="2">${E(d.notes)}</textarea></div></div>
  </div>

  <div class="c4 up-col">
    <div class="card"><div class="card-title">Close this day</div>
      ${done ? `<div class="up-note ok">${d.status === 'completed' ? 'Completed' : 'Closed as partial'}. <span class="up-link" data-act="reopen" data-day="${d.day_no}">Reopen</span></div>`
        : `<div class="up-small up-muted" style="margin-bottom:10px">Completing needs ≥ ${d.complete_min_pct}% of planned time (${Math.ceil(d.planned_total * d.complete_min_pct / 100)} min) and one block with a note.${d.is_review ? ' Day 7 also needs the weekly assessment attempted.' : ''}</div>
        <div class="btn-row" style="margin-top:0"><button class="btn btn-primary btn-sm" data-act="complete" data-day="${d.day_no}">Complete day</button><button class="btn btn-ghost btn-sm" data-act="partial" data-day="${d.day_no}">Close as partial</button></div>`}
      <div class="btn-row" style="margin-top:10px"><button class="btn btn-ghost btn-sm" data-act="resched" data-day="${d.day_no}" ${done ? 'disabled' : ''}>Reschedule / defer</button></div>
      ${d.reschedules.length ? `<div class="up-sec">Move history</div>${d.reschedules.map((r) => `<div class="up-tiny up-muted" style="margin-bottom:4px">${E(r.kind)}: ${D(r.from_date)} → ${D(r.to_date)}: ${E(r.reason)}</div>`).join('')}` : ''}
      <div class="up-tiny up-faint" style="margin-top:8px">Original plan text is never edited. Only the date moves.</div></div>

    <div class="card"><div class="card-title">Revision due · 10 min</div>
      ${d.reviews_due.length ? `<div class="up-list">${d.reviews_due.map((x) => `<div class="up-item click" data-act="topic" data-id="${x.id}" data-tab="review"><div class="grow"><div class="up-small">${E(x.title)}</div><div class="up-tiny up-faint">${x.overdue_days > 0 ? x.overdue_days + ' d overdue' : 'due today'}</div></div>${chip('review_due', 'Review')}</div>`).join('')}</div>${d.reviews_due_total > d.reviews_due.length ? `<div class="up-tiny up-faint">+${d.reviews_due_total - d.reviews_due.length} more in Reviews. Only the oldest show here so the 10 minutes stay doable.</div>` : ''}` : '<div class="up-empty">No reviews due for this day.</div>'}</div>

    <div class="card"><div class="card-title">Linked curriculum</div>
      ${d.linked_topics.map((t) => `<div class="up-item click" data-act="topic" data-id="${t.id}"><div class="grow up-small">${E(t.title)}</div>${stChip(t.status)}<span class="up-link up-small" data-act="unlink" data-day="${d.day_no}" data-id="${t.id}" title="Unlink">×</span></div>`).join('') || '<div class="up-empty">No topics linked yet.</div>'}
      ${d.suggested_topics.length ? `<div class="up-sec">Suggested (by keyword match: you decide)</div><div class="up-row">${d.suggested_topics.map((s) => `<span class="up-chip plain" style="cursor:pointer" data-act="link" data-day="${d.day_no}" data-id="${s.id}" title="${E(s.matched.join(', '))}">+ ${E(s.title.length > 46 ? s.title.slice(0, 44) + '…' : s.title)}</span>`).join('')}</div>` : ''}
      <form data-form="linkDay" class="up-row" style="margin-top:12px"><input type="hidden" name="day" value="${d.day_no}"><div style="flex:1">${topicPicker('topic', 'Link another topic…')}</div><button class="btn btn-ghost btn-sm">Link</button></form></div>

    <div class="card"><div class="card-title"><span>XP from this day</span><span class="up-mono" style="margin-left:auto;color:var(--text)">+${d.xp_total}</span></div>
      ${d.xp_events.map((x) => `<div class="up-between up-small" style="padding:4px 0"><span>${E((S.meta.xp[x.activity] || {}).label || x.activity)}<div class="up-tiny up-faint">${E((x.evidence || '').slice(0, 70))}</div></span><span class="up-mono">+${x.xp}</span></div>`).join('') || '<div class="up-empty">No XP yet: it comes from evidence-backed activity.</div>'}</div>

    ${d.evidence.length || d.artifacts.length || d.dsa_solves.length ? `<div class="card"><div class="card-title">Evidence & artifacts</div>
      ${d.dsa_solves.map((s) => `<div class="up-small" style="padding:3px 0">🧩 ${E(s.title)} ${s.independent ? '' : '<span class="up-faint">(assisted)</span>'}</div>`).join('')}
      ${d.artifacts.map((a) => `<div class="up-small" style="padding:3px 0">🛠 ${E(a.title)}${a.url ? `: <a class="up-link" href="${E(a.url)}" target="_blank" rel="noopener">link</a>` : ''}</div>`).join('')}
      ${d.evidence.map((e) => `<div class="up-small" style="padding:3px 0">📎 ${E(e.topic_title || e.title)}</div>`).join('')}</div>` : ''}
  </div></div>`
}

function weeklyPanel(d) {
  const a = d.weekly_assessment
  const msg = { scheduled: 'Not started', in_progress: 'In progress', passed: 'Passed', needs_remediation: 'Needs remediation' }[a.status]
  return `<div class="card"><div class="card-title">Weekly assessment · Week ${d.week}</div>
    <div class="up-row" style="margin-bottom:10px">${chip(a.status, msg)}<span class="up-small up-muted">${a.attempts} attempt${a.attempts === 1 ? '' : 's'}${a.best != null ? ' · best ' + a.best + '/100' : ''}${a.retake_date ? ' · retake on/after ' + D(a.retake_date) : ''}</span></div>
    <div class="up-small up-muted" style="margin-bottom:12px">100-point rubric · pass 75 overall and ≥ 40% in every applicable section. A passing score is worth +25 XP once.</div>
    <div class="btn-row" style="margin-top:0"><button class="btn btn-primary btn-sm" data-act="assessOpen" data-kind="weekly" data-week="${d.week}" ${a.status === 'passed' ? 'disabled' : ''}>${a.status === 'in_progress' ? 'Continue attempt' : a.status === 'needs_remediation' ? 'Start retake' : 'Start assessment'}</button>
      <button class="btn btn-ghost btn-sm" data-act="reflect" data-week="${d.week}">Weekly reflection</button></div></div>`
}

// ─────────────────────────── 3 · Roadmap ───────────────────────────
async function vRoadmap() {
  const [rm, dash] = await Promise.all([up('GET', '/roadmap'), up('GET', '/dashboard')])
  if (!dash.challenge.started) return startCard(dash.challenge.goal)
  const cur = dash.challenge.current_week
  return `${rm.backlog.length ? `<div class="up-note" style="margin-bottom:14px"><b>${rm.backlog.length} scheduled day${rm.backlog.length > 1 ? 's are' : ' is'} behind.</b> Recovery shifts every remaining day forward so you never face a pile-up. <button class="btn btn-ghost btn-sm" style="margin-left:10px" data-act="recoverPreview">See recovery plan</button></div>` : ''}
    <div class="up-weeks" style="margin:0 0 18px">${rm.weeks.map((w) => `<i class="${w.closed === 7 ? 'done' : w.closed ? 'part' : ''} ${w.week === cur ? 'cur' : ''}" style="--p:${pct(w.closed, 7)}%;cursor:pointer;height:14px" title="Week ${w.week}: ${w.closed}/7" data-act="scrollWeek" data-week="${w.week}"></i>`).join('')}</div>
    ${rm.weeks.map((w) => `<details class="up-wk ${w.week === cur ? 'cur' : ''}" id="up-w${w.week}" ${w.week === cur ? 'open' : ''}><summary><span class="num">W${w.week}</span>
      <div style="flex:1;min-width:0"><div style="font-weight:650">${E(w.title)}</div><div class="up-small up-muted" style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${E(w.focus)}</div></div>
      <span class="up-tiny up-muted up-mono">${D(w.start)} – ${D(w.end)}</span>${chip('plain', w.closed + '/7', 'solid plain')}<span class="chev">▶</span></summary>
      <div class="body"><div class="up-row" style="margin-bottom:10px">${chip('plain', 'Target: ' + w.target_rank, 'solid plain')}${chip(w.milestone.status === 'accepted' ? 'accepted' : 'pending', 'Milestone: ' + w.deliverable)}${chip(w.assessment.status, 'Assessment ' + w.assessment.status.replace('_', ' '))}</div>
      ${w.days.map((d) => `<div class="up-dayrow" data-act="openDay" data-day="${d.day_no}"><span class="d">Day ${d.day_no}<br><span class="up-faint">${D(d.scheduled_date)}</span></span>
        <div><div class="up-small" style="line-height:1.5">${E(d.plan_text)}</div>${d.move_count ? `<div class="up-tiny" style="color:var(--up-warn)">moved ${d.move_count}× · originally ${D(d.original_date)}</div>` : ''}</div>
        <div class="up-col" style="align-items:flex-end;gap:4px">${chip(d.status, d.status.replace('_', ' '))}<span class="up-tiny up-faint up-mono">${d.actual_minutes} min</span></div></div>`).join('')}</div></details>`).join('')}`
}

// ─────────────────────────── 4 · Curriculum ───────────────────────────
async function vCurriculum() {
  const qs = new URLSearchParams()
  if (S.fq) qs.set('q', S.fq); if (S.ftrack) qs.set('track', S.ftrack); if (S.fstatus) qs.set('status', S.fstatus)
  const c = await up('GET', '/curriculum' + (qs.toString() ? '?' + qs : ''))
  const filtered = !!(S.fq || S.ftrack || S.fstatus)
  const total = c.tracks.reduce((a, t) => a + t.total, 0)
  return `<div class="up-tools"><input id="up-fq" placeholder="Search topics, subtopics, modules…" value="${E(S.fq)}" data-change="fq">
    <select data-change="ftrack"><option value="">All tracks</option>${[1, 2, 3, 4, 5, 6].map((n) => `<option value="${n}" ${S.ftrack == n ? 'selected' : ''}>Track ${n} · ${E(S.meta.track_labels[n])}</option>`).join('')}</select>
    <select data-change="fstatus"><option value="">Any status</option>${Object.entries(ST).map(([k, v]) => `<option value="${k}" ${S.fstatus === k ? 'selected' : ''}>${v}</option>`).join('')}</select>
    ${filtered ? '<button class="btn btn-ghost btn-sm" data-act="clearFilters">Clear</button>' : ''}<span class="up-small up-muted" style="align-self:center">${total} topic${total === 1 ? '' : 's'}</span></div>
    <div class="up-note info up-small" style="margin-bottom:14px">Checking something off never means mastery. A topic is <b>Mastered</b> only with evidence for all five criteria. Own-words explanation, an uncopied solution, edge cases/trade-offs, a practical/interview application, and a <b>later</b> spaced review.</div>
    ${c.tracks.map((t) => `<details class="up-track" ${filtered ? 'open' : ''}><summary><span class="chev">▶</span><div style="flex:1"><div style="font-weight:650;font-size:15px"><span style="color:${TCOL[t.id]}">●</span> Track ${t.id} · ${E(t.name)}</div>
        <div class="up-stack" style="margin-top:8px;max-width:420px">${['mastered', 'review_due', 'practicing', 'in_progress'].map((k) => `<i style="width:${pct(t.counts[k] || 0, t.total)}%;background:${STCOL[k]}"></i>`).join('')}</div></div>
        <span class="up-mono up-small up-muted">${t.counts.mastered || 0}/${t.total} mastered</span></summary>
      <div class="tb">${t.modules.map((m) => `<details class="up-mod" ${filtered ? 'open' : ''}><summary><span class="chev">▶</span><span style="flex:1">${t.id === 1 && m.ord === 11 ? '' : 'Module ' + m.ord + ' · '}${E(m.title)}</span><span class="up-tiny up-muted up-mono">${m.topics.filter((x) => x.status === 'mastered').length}/${m.topics.length}</span></summary>
        ${m.note ? `<div class="up-tiny up-faint" style="padding:0 10px 6px 28px">${E(m.note)}</div>` : ''}
        ${m.topics.map((i) => `<div class="up-topic" data-act="topic" data-id="${i.id}"><div><div>${E(i.title)}</div>${i.subtopics.length ? `<div class="up-subs">${E(i.subtopics.slice(0, 8).join(' · '))}</div>` : ''}</div>
          <div class="meta">${i.evidence_count ? `<span class="up-tiny up-faint" title="evidence items">📎 ${i.evidence_count}</span>` : ''}${i.next_review_date ? `<span class="up-tiny up-faint">↻ ${D(i.next_review_date)}</span>` : ''}${stChip(i.status)}</div></div>`).join('')}</details>`).join('')}</div></details>`).join('') || '<div class="card"><div class="up-empty">No topics match.</div></div>'}`
}

// topic detail modal
async function openTopic(id, tab) {
  const t = await up('GET', '/topics/' + id)
  const ev = t.evidence, m = t.mastery
  const types = Object.keys(S.meta.evidence_types)
  const due = t.next_review_date && t.next_review_date <= today0() && ['practicing', 'mastered', 'in_progress'].includes(t.base_status)
  tab = tab || S.topicTab
  const tabs = [['overview', 'Overview'], ['evidence', `Evidence (${ev.length})`], ['review', 'Review' + (due ? ' ●' : '')], ['mastery', 'Mastery']]
  const body = {
    overview: `<form data-form="topicMeta" data-id="${t.id}" class="up-form">
      <div class="form-row"><label>Status (Mastered is earned, not selected)</label><select name="status">${['not_started', 'in_progress', 'practicing'].map((s) => `<option value="${s}" ${t.base_status === s ? 'selected' : ''}>${ST[s]}</option>`).join('')}${t.base_status === 'mastered' ? '<option value="mastered" selected disabled>Mastered</option><option value="practicing">Back to Practicing</option>' : ''}</select></div>
      <div class="form-row"><label>Confidence (1–5)</label><select name="confidence"><option value="">-</option>${[1, 2, 3, 4, 5].map((n) => `<option ${t.confidence === n ? 'selected' : ''}>${n}</option>`).join('')}</select></div>
      <div class="form-row"><label>Difficulty (1–5)</label><select name="difficulty"><option value="">-</option>${[1, 2, 3, 4, 5].map((n) => `<option ${t.difficulty === n ? 'selected' : ''}>${n}</option>`).join('')}</select></div>
      <div class="form-row"><label>Last practiced · next review</label><input disabled value="${t.last_practiced_at ? D(t.last_practiced_at) : '-'}  ·  ${t.next_review_date ? D(t.next_review_date) : 'not scheduled'}"></div>
      <div class="form-row full"><label>Notes</label><textarea name="notes" rows="3">${E(t.notes)}</textarea></div>
      <div class="form-row full"><label>Learning reflection</label><textarea name="reflection" rows="2">${E(t.reflection)}</textarea></div>
      <div class="full"><button class="btn btn-primary btn-sm">Save</button></div></form>
      ${t.lessons && t.lessons.length ? `<div class="up-sec">Library lessons</div>${t.lessons.map((l) => `<div class="up-item click" data-act="lesson" data-id="${E(l.id)}"><div class="grow up-small"><b>${E(l.title)}</b><div class="up-tiny up-faint">${l.minutes} min · ${l.quiz_count} recall questions</div></div>${l.studied_at ? chip('done', 'Studied') : ''}</div>`).join('')}` : ''}
      ${t.linked_days.length ? `<div class="up-sec">Planned in</div><div class="up-row">${t.linked_days.map((l) => `<span class="up-chip plain" style="cursor:pointer" data-act="openDay" data-day="${l.day_no}">Day ${l.day_no} · W${l.week}</span>`).join('')}</div>` : ''}`,
    evidence: `${ev.map((e) => `<div class="up-item"><div class="grow"><div class="up-small"><b>${E(e.type.replace('_', ' '))}</b> · ${E(e.title)} ${e.criteria.map((c) => `<span class="up-chip plain solid" title="${E(S.meta.mastery_criteria[c])}">#${c}</span>`).join(' ')}</div>
        ${e.url ? `<a class="up-link up-small" href="${E(e.url)}" target="_blank" rel="noopener">${E(e.url)}</a>` : ''}<div class="up-small up-muted">${E(e.notes)}</div></div><div class="up-tiny up-faint">${D(e.date)}</div></div>`).join('') || '<div class="up-empty">No evidence yet.</div>'}
      <div class="up-sec">Add evidence</div><form data-form="evidence" data-id="${t.id}" class="up-form">
      <div class="form-row"><label>Type</label><select name="type">${types.map((x) => `<option value="${x}">${E(x.replace('_', ' '))}</option>`).join('')}</select></div>
      <div class="form-row"><label>Title</label><input name="title"></div><div class="form-row full"><label>Link (commit, PR, problem, diagram…)</label><input name="url"></div>
      <div class="form-row full"><label>Notes</label><textarea name="notes" rows="2"></textarea></div>
      <div class="full up-checks"><span class="up-faint">Supports criteria (defaults by type):</span>${[1, 2, 3, 4].map((n) => `<label title="${E(S.meta.mastery_criteria[n])}"><input type="checkbox" data-multi="1" name="criteria" value="${n}"> #${n}</label>`).join('')}</div>
      <div class="full"><button class="btn btn-primary btn-sm">Add evidence</button></div></form>
      <div class="up-sec">Explain without notes <span class="up-faint" style="text-transform:none;letter-spacing:0">+10 XP, once per topic</span></div>
      <form data-form="explain" data-id="${t.id}" class="up-form"><div class="form-row full"><textarea name="text" rows="3" placeholder="Explain it in your own words (≥ 40 chars)…"></textarea></div>
      <div class="full up-checks"><label><input type="checkbox" name="without_notes"> I explained this without notes</label></div><div class="full"><button class="btn btn-ghost btn-sm">Record explanation</button></div></form>`,
    review: `<div class="up-note info up-small" style="margin-bottom:12px">Intervals: ${S.meta.intervals.join(' · ')} days from learning or the last successful review. Reviews are <b>active recall</b>: not rereading.
        ${t.next_review_date ? `<br>Next review: <b>${D(t.next_review_date)}</b> (stage ${t.review_stage + 1}/5)` : '<br>No review scheduled yet. Log practice or evidence first.'}</div>
      ${due ? `<form data-form="review" data-id="${t.id}" class="up-form"><div class="form-row"><label>Method</label><select name="method">${S.meta.review_methods.map((x) => `<option value="${x}">${x}</option>`).join('')}</select></div>
        <div class="form-row"><label>Outcome</label><select name="outcome"><option value="success">Recalled it ✓</option><option value="fail">Couldn't ✗</option></select></div>
        <div class="form-row full"><label>What did you recall / re-solve / explain? (required)</label><textarea name="notes" rows="2"></textarea></div>
        <div class="full up-row"><button class="btn btn-primary btn-sm">Record review</button></div></form>
        <div class="up-sec">Can't do it today?</div>
        <form data-form="snooze" data-id="${t.id}" class="up-row"><select name="days" style="width:auto">${[1, 2, 3, 5, 7].map((n) => `<option value="${n}">${n} day${n > 1 ? 's' : ''}</option>`).join('')}</select><input name="reason" placeholder="Reason (required)" style="flex:1"><button class="btn btn-ghost btn-sm">Snooze</button></form>`
        : t.next_review_date ? '<div class="up-empty">Not due yet.</div>' : ''}
      <div class="up-sec">History</div>${t.reviews.map((r) => `<div class="up-between up-small" style="padding:4px 0"><span>${D(r.date)} · ${chip(r.outcome === 'success' ? 'done' : r.outcome === 'fail' ? 'fail' : 'planned', r.outcome)} ${E(r.method || '')}<div class="up-tiny up-faint">${E(r.notes || r.reason)}</div></span><span class="up-tiny up-faint up-mono">${r.stage_before + 1}→${r.stage_after + 1} · next ${D(r.due_after)}</span></div>`).join('') || '<div class="up-empty">No reviews yet.</div>'}`,
    mastery: `<div class="up-small up-muted" style="margin-bottom:10px">Definition of mastery: all five, with evidence:</div>
      <div class="up-crit">${m.criteria.map((c) => `<div class="${c.met ? 'ok' : ''}"><span class="m">${c.met ? '✓' : ''}</span><span>#${c.n} ${E(c.label)}</span></div>`).join('')}</div>
      <div class="btn-row"><button class="btn btn-primary btn-sm" data-act="master" data-id="${t.id}" ${m.can_master && t.base_status !== 'mastered' ? '' : 'disabled'}>${t.base_status === 'mastered' ? 'Mastered ✓' : 'Confirm mastery'}</button></div>
      ${!m.can_master ? `<div class="up-tiny up-faint" style="margin-top:8px">Missing: ${m.missing.map((n) => '#' + n).join(', ')}. Criterion 5 comes from passing a spaced review at stage 2 or later.</div>` : ''}`,
  }[tab]
  openModal(`<div class="up-eyebrow">Track ${t.track_id} · ${E(t.track)} · ${E(t.module)}</div><h3>${E(t.title)}</h3>
    <div class="up-row" style="margin:8px 0 12px">${stChip(t.status)}${t.subtopics.length ? `<span class="up-small up-muted">${E(t.subtopics.join(' · '))}</span>` : ''}</div>
    <div class="up-tabs">${tabs.map(([k, l]) => `<button class="${tab === k ? 'on' : ''}" data-act="topicTab" data-tab="${k}" data-id="${t.id}">${l}</button>`).join('')}</div>${body}`)
}

// ─────────────────────────── Library (in-depth lessons) ───────────────────────────
function mdInline(src) {
  const codes = []
  let s = E(src).replace(/`([^`]+)`/g, (m, c) => { codes.push(c); return '\u0000' + (codes.length - 1) + '\u0000' })
  s = s.replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>').replace(/(^|[^*\w])\*([^*\s][^*]*?)\*(?![\w*])/g, '$1<i>$2</i>')
  return s.replace(/\u0000(\d+)\u0000/g, (m, i) => '<code>' + codes[i] + '</code>')
}
function md(src) {
  const lines = String(src || '').split('\n'), out = []
  let i = 0
  const isTableSep = (l) => /^\s*\|[\s:|-]+\|\s*$/.test(l || '')
  while (i < lines.length) {
    const l = lines[i]
    if (!l.trim()) { i++; continue }
    const f = l.match(/^```(\S*)\s*(.*)$/)
    if (f) {
      const lang = f[1] || 'text', ref = /norun/.test(f[2] || '') || /norun/.test(lang), code = []
      i++
      while (i < lines.length && !/^```/.test(lines[i])) code.push(lines[i++])
      i++
      out.push(`<div class="up-codewrap"><div class="up-codehead"><span>${E(lang)}</span>${lang === 'python' && !ref ? '<span class="up-ran">✓ runs · self-checking</span>' : ref ? '<span class="up-ref">reference only · not executed</span>' : ''}</div><pre class="up-code"><code>${E(code.join('\n'))}</code></pre></div>`)
      continue
    }
    if (l.startsWith('|') && isTableSep(lines[i + 1])) {
      const cells = (r) => r.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim())
      const head = cells(l); i += 2
      const rows = []
      while (i < lines.length && lines[i].startsWith('|')) rows.push(cells(lines[i++]))
      out.push(`<div class="up-tablewrap"><table class="up-table"><thead><tr>${head.map((c) => `<th>${mdInline(c)}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${mdInline(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`)
      continue
    }
    const h = l.match(/^(#{3,4})\s+(.*)$/)
    if (h) { out.push(`<h4>${mdInline(h[2])}</h4>`); i++; continue }
    const li = l.match(/^\s*([-*]|\d+\.)\s+(.*)$/)
    if (li) {
      const ordered = /\d/.test(li[1]), items = []
      while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
        let t = lines[i].replace(/^\s*([-*]|\d+\.)\s+/, ''); i++
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i])) t += ' ' + lines[i++].trim()
        items.push(t)
      }
      out.push(`<${ordered ? 'ol' : 'ul'}>${items.map((t) => `<li>${mdInline(t)}</li>`).join('')}</${ordered ? 'ol' : 'ul'}>`)
      continue
    }
    const para = []
    while (i < lines.length && lines[i].trim() && !/^```/.test(lines[i]) && !/^\s*([-*]|\d+\.)\s+/.test(lines[i]) && !/^#{3,4}\s/.test(lines[i]) && !(lines[i].startsWith('|') && isTableSep(lines[i + 1]))) para.push(lines[i++])
    out.push(`<p>${mdInline(para.join(' '))}</p>`)
  }
  return out.join('')
}

async function vLibrary() {
  const idx = await up('GET', '/library')
  S.libIndex = idx.lessons
  if (S.lesson) return lessonReader(S.lesson, idx)
  const q = S.libq.trim().toLowerCase()
  const match = (l) => !q || [l.title, l.summary, ...l.topics].join(' ').toLowerCase().includes(q) || ('day ' + l.days.join(' day ')).includes(q)
  const byDay = {}
  idx.lessons.filter(match).forEach((l) => { const d = Number(l.covers[0].split('.')[0]); (byDay[d] = byDay[d] || []).push(l) })
  const mins = idx.lessons.reduce((a, l) => a + l.minutes, 0)
  return `<div class="up-between" style="margin-bottom:14px"><div class="up-small up-muted"><b style="color:var(--text)">Week ${idx.weeks_available.join(', ')}</b> library · ${idx.total} lessons · about ${(mins / 60).toFixed(1)} h of reading and practice · <span class="up-mono">${idx.studied}/${idx.total}</span> marked studied.
      More weeks are added over time. Reading never earns XP. It's the explaining and building that does.</div></div>
    <div class="up-tools"><input id="up-libq" placeholder="Search lessons, topics, days…" value="${E(S.libq)}" data-change="libq"></div>
    ${Object.keys(byDay).sort((a, b) => a - b).map((d) => `<div class="up-sec">Day ${d}${d == 7 ? ' · review & assessment' : ''}</div>
      <div class="up-lessons">${byDay[d].map((l) => `<div class="up-lesson ${l.studied_at ? 'done' : ''}" data-act="lesson" data-id="${E(l.id)}">
        <div class="up-between"><div class="t">${E(l.title)}</div>${l.studied_at ? chip('done', 'Studied') : ''}</div>
        <div class="up-small up-muted" style="margin:6px 0 10px;line-height:1.5">${E(l.summary)}</div>
        <div class="up-row up-tiny up-faint"><span>⏱ ${l.minutes} min</span><span>❓ ${l.quiz_count} recall</span><span>🛠 ${l.practice_count} practice</span>${l.days.length > 1 ? `<span>Days ${l.days.join(', ')}</span>` : ''}</div></div>`).join('')}</div>`).join('') || '<div class="card"><div class="up-empty">No lessons match.</div></div>'}`
}

async function lessonReader(id, idx) {
  const l = await up('GET', '/library/' + id)
  const order = idx.lessons.map((x) => x.id), pos = order.indexOf(id)
  const prev = order[pos - 1], next = order[pos + 1]
  const quiz = l.quiz.map((x, i) => `<div class="up-q"><div class="q"><b>Q${i + 1}.</b> ${mdInline(x.q)}</div>
      <button class="btn btn-ghost btn-sm" data-act="reveal">Show answer</button><div class="a" hidden>${mdInline(x.a)}</div></div>`).join('')
  return `<div class="up-between" style="margin-bottom:14px;flex-wrap:wrap"><button class="btn btn-ghost btn-sm" data-act="libBack">← All lessons</button>
      <div class="up-row"><button class="btn btn-ghost btn-sm" data-act="lesson" data-id="${E(prev || '')}" ${prev ? '' : 'disabled'}>← Previous</button>
      <button class="btn btn-ghost btn-sm" data-act="lesson" data-id="${E(next || '')}" ${next ? '' : 'disabled'}>Next →</button></div></div>
    <div class="up-grid"><div class="c8 up-col">
      <div class="card"><div class="up-eyebrow">Week ${l.week} · ${l.days.map((d) => 'Day ' + d).join(', ')} · ${l.minutes} min</div>
        <div class="page-title" style="font-size:22px;margin-bottom:6px">${E(l.title)}</div><div class="up-muted" style="line-height:1.55">${E(l.summary)}</div></div>
      ${l.sections.map((s) => `<div class="card up-md ${/^practice/i.test(s.title) ? 'practice' : ''}"><div class="card-title">${E(s.title)}</div>${md(s.md)}</div>`).join('')}
      <div class="card"><div class="card-title">Recall check · try to answer aloud first</div>${quiz}</div>
    </div>
    <div class="c4 up-col" style="position:sticky;top:0;align-self:start">
      <div class="card"><div class="card-title">This lesson</div>
        ${l.studied_at ? `<div class="up-note ok">Marked studied ${D(l.studied_at)}.</div><div class="btn-row"><button class="btn btn-ghost btn-sm" data-act="libStudied" data-id="${E(l.id)}" data-on="0">Unmark</button></div>`
          : `<div class="up-small up-muted" style="margin-bottom:10px">Marking a lesson studied is just your own bookmark. It earns no XP.</div><button class="btn btn-primary btn-sm" data-act="libStudied" data-id="${E(l.id)}" data-on="1">Mark as studied</button>`}</div>
      <div class="card"><div class="card-title">Plan tasks it covers</div>
        ${l.covered_tasks.map((c) => `<div class="up-item click" data-act="openDay" data-day="${c.day_no}"><div class="grow up-small">${E(c.task || '')}<div class="up-tiny up-faint">Day ${c.day_no}</div></div></div>`).join('')}</div>
      <div class="card"><div class="card-title">Curriculum topics</div>
        ${l.topic_links.map((t) => `<div class="up-item click" data-act="topic" data-id="${t.id}"><div class="grow up-small">${E(t.title)}</div><span class="up-tiny up-faint">open</span></div>`).join('')}
        <div class="up-tiny up-faint" style="margin-top:8px">Earn XP by explaining a topic without notes, logging evidence, or solving problems independently. Then the spaced reviews keep it.</div></div>
    </div></div>`
}

// ─────────────────────────── 5 · Reviews ───────────────────────────
async function vReviews() {
  const q = await up('GET', '/reviews')
  S.dueCount = q.due.length
  const byDate = {}
  q.upcoming.forEach((u) => (byDate[u.next_review_date] = byDate[u.next_review_date] || []).push(u))
  return `<div class="up-grid"><div class="card c7"><div class="card-title">Due now · ${q.due.length}</div>
    ${q.due.map((x) => `<div class="up-item click" data-act="topic" data-id="${x.id}" data-tab="review"><div class="grow"><div>${E(x.title)}</div>
      <div class="up-tiny up-faint">${x.overdue_days > 0 ? x.overdue_days + ' days overdue' : 'due today'} · ${x.interval_days}-day review · ${[0, 1, 2, 3, 4].map((i) => `<span style="color:${i <= x.review_stage ? 'var(--accent)' : 'var(--faint)'}">●</span>`).join('')}</div></div>${stChip(x.status === 'mastered' ? 'mastered' : 'review_due')}<span class="btn btn-primary btn-sm">Review</span></div>`).join('') || '<div class="up-empty">Nothing due: learn something and the 1-day review appears tomorrow.</div>'}</div>
    <div class="card c5"><div class="card-title">Upcoming · next 30 days</div>
      ${Object.keys(byDate).map((dt) => `<div class="up-sec" style="margin-top:8px">${D(dt)}</div>${byDate[dt].map((u) => `<div class="up-item click" data-act="topic" data-id="${u.id}"><div class="grow up-small">${E(u.title)}</div><span class="up-tiny up-faint">stage ${u.review_stage + 1}/5</span></div>`).join('')}`).join('') || '<div class="up-empty">No scheduled reviews yet.</div>'}
      <div class="up-note info up-small" style="margin-top:14px">Success advances 1 → 3 → 7 → 14 → 30 days. A failed recall steps back one stage, schedules an earlier review for tomorrow and creates a remediation item. Nothing is ever deducted.</div></div></div>`
}

// ─────────────────────────── 6 · Levels & gates ───────────────────────────
async function vLevels() {
  const g = await up('GET', '/gates')
  const cur = g.active_level
  return `<div class="up-note info up-small" style="margin-bottom:14px"><b>Both</b> conditions unlock a rank: the XP threshold <b>and</b> its competency gate (requirements met + gate assessment passed). A gate you pass is kept even if XP is short; early XP just waits for the gate. Finishing a week never unlocks a level.</div>
  ${g.gates.map((l) => {
    const open = S.openLevel === l.level
    return `<div class="up-level ${l.state}" data-act="toggleLevel" data-level="${l.level}"><span class="lv">L${l.level}</span><div><div style="font-weight:650">${E(l.rank)}</div><div class="up-tiny up-faint">${l.xp_ok ? 'XP ✓' : ''} ${l.gate_passed ? 'Gate ✓' : ''}</div></div>
      <span class="x up-mono up-small up-muted">${l.xp_threshold.toLocaleString()} XP</span><span class="g up-small up-muted">${E(l.gate_text)}</span>${chip(l.state, LV_STATE[l.state] || l.state)}</div>
    ${open ? gateDetail(l) : ''}`
  }).join('')}`
}

function gateDetail(l) {
  return `<div class="up-gate"><div class="up-small up-muted" style="margin-bottom:8px">Gate text from your protocol: <b style="color:var(--text-2)">${E(l.doc_gate)}</b></div>
    ${l.requirements.map((r) => `<div class="up-req ${r.satisfied ? 'ok' : ''}"><span class="tick">${r.satisfied ? '✓' : ''}</span><div style="flex:1"><div>${E(r.label)}</div>
      ${r.detail ? `<div class="up-tiny up-faint">${E(r.detail)}</div>` : ''}${r.missing && r.missing.length ? `<div class="up-tiny up-faint">Still needs practice + evidence: ${E(r.missing.slice(0, 4).join(' · '))}${r.missing.length > 4 ? '…' : ''}</div>` : ''}
      ${r.type === 'evidence' && !r.satisfied ? `<form data-form="gateEv" data-level="${l.level}" data-key="${E(r.key)}" class="up-row" style="margin-top:8px"><input name="url" placeholder="Link" style="max-width:200px"><input name="notes" placeholder="What you did (≥ 20 chars)" style="flex:1"><button class="btn btn-ghost btn-sm">Submit</button></form>` : ''}
      ${r.type === 'milestone' && !r.satisfied ? `<span class="up-link up-tiny" data-act="openCareer" data-tab="milestones">Accept week ${r.week} milestone →</span>` : ''}
      ${r.type === 'weekly_pass' && !r.satisfied ? `<span class="up-link up-tiny" data-act="go" data-view="assess">Take the Week ${r.week} assessment →</span>` : ''}</div></div>`).join('')}
    ${l.assessment_needed ? `<div class="up-sec">Gate assessment</div><div class="up-row"><span class="up-small up-muted">Pass: ${l.pass_rule.pass_total}/100 overall, ≥ ${l.pass_rule.pass_section_pct}% per section${l.pass_rule.track_min ? ', ≥ ' + l.pass_rule.track_min + ' on each of the six tracks' : ''}.</span>
      ${l.assessment_passed ? chip('passed', 'Passed') : `<button class="btn btn-primary btn-sm" data-act="assessOpen" data-kind="gate" data-level="${l.level}">${l.attempts.length ? 'Retake gate assessment' : 'Start gate assessment'}</button>`}</div>
      ${l.attempts.length ? `<div class="up-tiny up-faint" style="margin-top:6px">Attempts: ${l.attempts.map((a) => `#${a.attempt_no} ${a.status.replace('_', ' ')}${a.total != null ? ' ' + a.total : ''}`).join(' · ')}</div>` : ''}` : ''}
    ${l.level === 1 ? `<div class="btn-row"><button class="btn btn-ghost btn-sm" data-act="assessOpen" data-kind="diagnostic">${l.requirements[2].satisfied ? 'Diagnostic recorded ✓' : 'Record baseline diagnostic'}</button></div>` : ''}</div>`
}

// ─────────────────────────── 7 · Assessments ───────────────────────────
async function vAssess() {
  const [wk, rem, diag] = await Promise.all([up('GET', '/assessments/weekly'), up('GET', '/remediation'), up('GET', '/assessments?kind=diagnostic')])
  const hist = await up('GET', '/assessments')
  return `<div class="up-grid"><div class="card c8"><div class="card-title">Weekly assessments</div>
    <table class="up-table"><thead><tr><th>Week</th><th>Scheduled</th><th>Status</th><th class="num">Attempts</th><th class="num">Best</th><th></th></tr></thead><tbody>
    ${wk.map((w) => `<tr><td class="up-mono">W${w.week}</td><td>${D(w.scheduled_date)}</td><td>${chip(w.status, w.status.replace('_', ' '))}${w.retake_date ? `<div class="up-tiny up-faint">retake on/after ${D(w.retake_date)}</div>` : ''}</td><td class="num">${w.attempts}</td><td class="num">${w.best != null ? w.best : '-'}</td>
      <td style="text-align:right">${w.status === 'passed' ? `<span class="up-link up-small" data-act="assessView" data-id="${w.history.filter((h) => h.status === 'passed')[0].id}">View</span>` : `<button class="btn btn-ghost btn-sm" data-act="assessOpen" data-kind="weekly" data-week="${w.week}">${w.status === 'in_progress' ? 'Continue' : w.status === 'needs_remediation' ? 'Retake' : 'Start'}</button>`}</td></tr>`).join('')}</tbody></table></div>
  <div class="c4 up-col"><div class="card"><div class="card-title">Remediation · ${rem.length} open</div>
    ${rem.map((x) => `<div class="up-item"><div class="grow"><div class="up-small"><b>${E(x.title)}</b></div><div class="up-tiny up-muted" style="line-height:1.5">${E(x.detail)}</div>
      <form data-form="remDone" data-id="${x.id}" class="up-row" style="margin-top:6px"><input name="resolution" placeholder="What did you do to close this? (evidence)" style="flex:1"><button class="btn btn-ghost btn-sm">Done</button></form></div></div>`).join('') || '<div class="up-empty">No open remediation. Failed attempts create items here. Never penalties.</div>'}</div>
    <div class="card"><div class="card-title">Baseline diagnostic</div>${diag.length ? `<div class="up-small">${chip('done', 'Recorded')} ${D(diag[0].date)}</div>` : `<div class="up-small up-muted" style="margin-bottom:10px">Needed for the Level 1 gate.</div><button class="btn btn-primary btn-sm" data-act="assessOpen" data-kind="diagnostic">Start diagnostic</button>`}</div>
    <div class="card"><div class="card-title">Attempt history</div>${hist.slice(0, 12).map((a) => `<div class="up-item click" data-act="assessView" data-id="${a.id}"><div class="grow up-small">${a.kind === 'weekly' ? 'Week ' + a.week : a.kind === 'gate' ? 'Level ' + a.level + ' gate' : 'Diagnostic'} · attempt ${a.attempt_no}<div class="up-tiny up-faint">${D(a.date)}</div></div>${a.total != null ? `<span class="up-mono up-small">${a.total}</span>` : ''}${chip(a.status, a.status.replace('_', ' '))}</div>`).join('') || '<div class="up-empty">No attempts yet.</div>'}</div></div></div>`
}

function assessForm(a) {
  const title = a.kind === 'weekly' ? `Week ${a.week} assessment` : a.kind === 'gate' ? `Level ${a.level} gate assessment` : 'Baseline diagnostic'
  const isL20 = a.kind === 'gate' && a.level === 20
  return `<div class="up-eyebrow">Attempt ${a.attempt_no}</div><h3>${title}</h3>
    <div class="up-small up-muted" style="margin-bottom:12px">${a.kind === 'diagnostic' ? 'Record an honest baseline. There is no pass/fail.' : 'Do the tasks without help, then score yourself honestly against the rubric. Pass: 75/100 and ≥ 40% in every applicable section.'}</div>
    <form data-form="assessSubmit" data-id="${a.id}" data-diag="${a.kind === 'diagnostic'}">
    ${a.tasks.map((s) => `<div class="up-sec-card ${s.applicable ? '' : 'na'}"><div class="up-between"><b>${E(s.label)}</b><span class="up-tiny up-faint">${s.applicable ? s.max + ' pts' : 'not applicable yet'}</span></div>
      <ul class="up-prompts">${s.prompts.map((p) => `<li>${E(p)}</li>`).join('')}</ul>
      ${s.applicable && a.kind !== 'diagnostic' ? `<div class="up-score" style="margin-top:10px"><label>Your score</label><input type="number" name="s_${s.key}" min="0" max="${s.max}" step="0.5" required><span class="up-tiny up-faint">/ ${s.max}</span></div>` : ''}</div>`).join('')}
    ${isL20 ? `<div class="up-sec-card"><b>Score per track (0–100): each must be ≥ 70</b><div class="up-form" style="margin-top:8px">${[1, 2, 3, 4, 5, 6].map((n) => `<div class="form-row"><label>Track ${n} · ${E(S.meta.track_labels[n])}</label><input type="number" name="t_${n}" min="0" max="100" required></div>`).join('')}</div></div>` : ''}
    <div class="form-row"><label>Feedback: honest review of this attempt</label><textarea name="feedback" rows="2" required></textarea></div>
    <div class="form-row"><label>Evidence: links to solutions / commits / recordings / notes</label><textarea name="evidence" rows="2" required></textarea></div>
    <button class="btn btn-primary">${a.kind === 'diagnostic' ? 'Record baseline' : 'Submit & score'}</button></form>`
}
function assessResult(a) {
  const r = a.result
  const sec = SECS.filter(([k]) => a.sections && k in a.sections)
  return `<h3>${a.status === 'passed' ? '✅ Passed' : a.status === 'recorded' ? '✅ Recorded' : 'Needs remediation'} · ${a.total != null ? a.total + '/100' : ''}</h3>
    ${sec.length ? `<table class="up-table" style="margin:10px 0"><tbody>${sec.map(([k, l]) => `<tr><td>${l}</td><td class="num">${a.sections[k]}</td></tr>`).join('')}</tbody></table>` : ''}
    ${a.status === 'needs_remediation' ? `<div class="up-note">No XP lost and no rank lost. ${r && r.reasons ? E(r.reasons.join('; ')) + '.' : ''} Retake on/after <b>${D(a.retake_date)}</b> with fresh problems. ${a.remediation.length} remediation item${a.remediation.length === 1 ? '' : 's'} created.</div>` : ''}
    ${a.status === 'passed' && r && r.xp && r.xp.awarded ? `<div class="up-note ok">+${r.xp.xp} XP awarded.</div>` : ''}
    ${r && r.gates_passed && r.gates_passed.length ? `<div class="up-note ok" style="margin-top:8px">Gate${r.gates_passed.length > 1 ? 's' : ''} passed: Level ${r.gates_passed.join(', ')}.</div>` : ''}
    <div class="up-small up-muted" style="margin-top:10px"><b>Feedback:</b> ${E(a.feedback)}<br><b>Evidence:</b> ${E(a.evidence)}</div>`
}

// ─────────────────────────── 8 · Projects & interview ───────────────────────────
const CT = [['design', 'System design'], ['machine', 'Machine coding'], ['projects', 'Project deep dives'], ['stories', 'STAR stories'], ['mocks', 'Mock interviews'], ['milestones', 'Milestones'], ['capstone', 'Capstone']]
async function vCareer() {
  const tabs = `<div class="up-tabs">${CT.map(([k, l]) => `<button class="${S.cTab === k ? 'on' : ''}" data-act="cTab" data-tab="${k}">${l}</button>`).join('')}</div>`
  return tabs + await ({ design: cDesign, machine: cMachine, projects: cProjects, stories: cStories, mocks: cMocks, milestones: cMilestones, capstone: cCapstone }[S.cTab])()
}
async function cDesign() {
  const cs = await up('GET', '/design-cases')
  const done = cs.filter((c) => c.status === 'completed' || c.status === 'defended').length
  return `<div class="up-between" style="margin-bottom:10px"><div class="up-small up-muted">${done}/${cs.length} completed · each needs requirements, architecture and trade-offs (or a diagram link) · +15 XP once per case</div>
    <form data-form="addCase" class="up-row"><input name="title" placeholder="Add your own case…" style="width:220px"><button class="btn btn-ghost btn-sm">Add</button></form></div>
    <div class="card"><div class="up-list">${cs.map((c) => `<div class="up-item click" data-act="design" data-id="${c.id}"><div class="grow"><div>${E(c.title)}${c.custom ? ' <span class="up-tiny up-faint">custom</span>' : ''}</div><div class="up-tiny up-faint">${c.filled}/${c.total_sections} sections written</div></div>${chip(c.status, c.status.replace('_', ' '))}</div>`).join('')}</div></div>`
}
async function cMachine() {
  const ms = await up('GET', '/machine-coding')
  return `<div class="up-small up-muted" style="margin-bottom:10px">${ms.filter((m) => m.status === 'completed').length}/${ms.length} completed · timed and tested · ${S.meta.machine_set_size} passing exercises earn the "first machine-coding set" badge</div>
    <div class="card"><div class="up-list">${ms.map((m) => `<div class="up-item click" data-act="machine" data-id="${m.id}"><div class="grow"><div>${E(m.title)}</div><div class="up-tiny up-faint">limit ${m.time_limit_min} min${m.minutes_taken ? ' · took ' + m.minutes_taken + (m.within_limit ? ' ✓' : ' (over)') : ''}${m.status === 'completed' ? (m.tests_passed ? ' · tests passing' : ' · tests not marked passing') : ''}</div></div>${chip(m.status, m.status.replace('_', ' '))}</div>`).join('')}</div></div>`
}
async function cProjects() {
  const ps = await up('GET', '/projects')
  return `<div class="up-between" style="margin-bottom:10px"><div class="up-small up-muted">Two polished primary deep dives + one backup. Every checklist item needs a real answer and the 10-minute walkthrough rehearsed.</div>
    <button class="btn btn-primary btn-sm" data-act="newProject">+ Project</button></div>
    ${ps.map((p) => `<div class="card"><div class="up-between"><div><div class="up-h">${E(p.name)} ${chip('plain', p.kind, 'solid plain')} ${p.is_ai ? chip('plain', 'AI project', 'solid plain') : ''}</div><div class="up-small up-muted">${E(p.description)}</div></div>${p.polished ? chip('passed', 'Polished') : chip('in_progress', p.filled + '/' + p.total)}</div>
      <div style="margin:10px 0">${bar(pct(p.filled, p.total))}</div><div class="btn-row" style="margin-top:0"><button class="btn btn-ghost btn-sm" data-act="project" data-id="${p.id}">Edit deep dive</button></div></div>`).join('') || '<div class="card"><div class="up-empty">No projects yet. Add your two flagship projects and one backup.</div></div>'}`
}
async function cStories() {
  const ss = await up('GET', '/stories')
  const ready = ss.filter((s) => s.ready).length
  return `<div class="up-between" style="margin-bottom:10px"><div class="up-small up-muted">${ready}/10 ready stories needed · a story is ready when Situation, Task, Action and Result are all written</div>
    <form data-form="addStory" class="up-row"><input name="prompt" placeholder="Add a custom prompt…" style="width:240px"><button class="btn btn-ghost btn-sm">Add</button></form></div>
    <div class="card"><div class="up-list">${ss.map((s) => `<div class="up-item click" data-act="story" data-id="${s.id}"><div class="grow"><div>${E(s.prompt)}</div><div class="up-tiny up-faint">${E(s.title || '')}</div></div>${chip(s.ready ? 'done' : 'planned', s.ready ? 'Ready' : 'Draft')}</div>`).join('')}</div></div>`
}
async function cMocks() {
  const m = await up('GET', '/mocks')
  return `<div class="up-grid"><div class="card c5"><div class="card-title">Log a completed mock · +30 XP</div><form data-form="mock" class="up-form">
    <div class="form-row"><label>Type</label><select name="kind">${m.kinds.map((k) => `<option value="${k}">${k.replace('_', ' ')}</option>`).join('')}</select></div><div class="form-row"><label>Date</label><input type="date" name="date" value="${today0()}"></div>
    <div class="form-row"><label>Score (0–100)</label><input type="number" name="score" min="0" max="100"></div><div class="form-row"><label>Minutes</label><input type="number" name="duration_min" min="1"></div>
    <div class="form-row full"><label>Feedback received</label><textarea name="feedback" rows="3" required></textarea></div><div class="form-row full"><label>Improvement areas</label><textarea name="improvements" rows="2" required></textarea></div>
    <div class="full up-tiny up-faint">Full-loop mocks need a score. Gates L18 (≥ 75) and L19 (≥ 80) use it.</div><div class="full"><button class="btn btn-primary btn-sm">Log mock</button></div></form></div>
    <div class="card c7"><div class="card-title">History · ${m.count} mock${m.count === 1 ? '' : 's'}${m.avg_score != null ? ' · avg ' + m.avg_score : ''}</div>
    ${m.items.map((x) => `<div class="up-item"><div class="grow"><div class="up-small"><b>${E(x.kind.replace('_', ' '))}</b> · ${D(x.date)} ${x.score != null ? `<span class="up-mono">· ${x.score}</span>` : ''}</div><div class="up-small up-muted">${E(x.feedback)}</div><div class="up-tiny" style="color:var(--up-warn)">Improve: ${E(x.improvements)}</div></div></div>`).join('') || '<div class="up-empty">No mocks yet.</div>'}</div></div>`
}
async function cMilestones() {
  const ms = await up('GET', '/milestones')
  return `<div class="up-small up-muted" style="margin-bottom:10px">One deliverable per week. Accepting needs evidence (a link, or a real description) · +50 XP once per week. Milestones feed the gates but never unlock a level by themselves.</div>
    <div class="card"><div class="up-list">${ms.map((m) => `<div class="up-item click" data-act="milestone" data-week="${m.week}"><span class="up-mono up-small" style="width:36px;color:var(--accent)">W${m.week}</span><div class="grow"><div class="up-small">${E(m.deliverable)}</div><div class="up-tiny up-faint">${E(m.title)}${m.accepted_at ? ' · accepted ' + D(m.accepted_at) : ''}</div></div>${chip(m.status === 'accepted' ? 'accepted' : 'pending', m.status)}</div>`).join('')}</div></div>`
}
async function cCapstone() {
  const c = await up('GET', '/capstone')
  const row = (kind, i, key, label) => `<div class="up-item click" data-act="capItem" data-kind="${kind}" data-key="${key}"><span class="tick up-req ${i.done ? 'ok' : ''}" style="padding:0"><span class="tick">${i.done ? '✓' : ''}</span></span><div class="grow"><div class="up-small">${E(label)}</div>${i.url || i.notes ? `<div class="up-tiny up-faint">${E((i.url || i.notes).slice(0, 90))}</div>` : ''}</div></div>`
  return `<div class="up-grid"><div class="card c7"><div class="card-title"><span>AI document-intelligence capstone · acceptance</span><span class="up-mono" style="margin-left:auto">${c.done}/${c.total}</span></div>
      ${bar(pct(c.done, c.total), c.accepted ? 'ok' : '')}<div class="up-small up-muted" style="margin:8px 0 6px">${c.accepted ? '✅ Capstone accepted: all acceptance items evidenced.' : 'Each item needs evidence (a link or notes) before it can be checked.'}</div>
      <div class="up-list">${c.items.map((i) => row('item', i, i.ord, i.label)).join('')}</div></div>
    <div class="card c5"><div class="card-title"><span>Build milestones (Week 28)</span><span class="up-mono" style="margin-left:auto">${c.milestones_done}/${c.milestones.length}</span></div>
      <div class="up-list">${c.milestones.map((i) => row('milestone', i, i.day_no, 'Day ' + i.day_no + ': ' + i.label)).join('')}</div></div></div>`
}

// ─────────────────────────── 9 · Ledger & badges ───────────────────────────
async function vLedger() {
  const tabs = [['xp', 'XP ledger'], ['sessions', 'Study sessions'], ['dsa', 'DSA solves'], ['badges', 'Achievements']]
  const head = `<div class="up-tabs">${tabs.map(([k, l]) => `<button class="${S.lTab === k ? 'on' : ''}" data-act="lTab" data-tab="${k}">${l}</button>`).join('')}</div>`
  if (S.lTab === 'xp') {
    const x = await up('GET', '/xp?limit=150')
    return head + `<div class="up-grid"><div class="card c4"><div class="card-title">Total</div><div class="up-stat"><div class="v">${x.total_xp.toLocaleString()}</div><div class="l">XP · ${x.count} events</div></div>
      <div class="up-sec">By activity</div>${x.by_activity.map((a) => `<div class="up-between up-small" style="padding:4px 0"><span>${E((S.meta.xp[a.activity] || {}).label || a.activity)} <span class="up-faint">×${a.n}</span></span><span class="up-mono">${a.xp}</span></div>`).join('') || '<div class="up-empty">No XP yet.</div>'}
      <div class="up-sec">Reference values</div>${Object.entries(S.meta.xp).map(([k, v]) => `<div class="up-between up-tiny up-muted" style="padding:2px 0"><span>${E(v.label)}</span><span class="up-mono">+${v.xp}</span></div>`).join('')}</div>
      <div class="card c8"><div class="card-title">Events</div><table class="up-table"><thead><tr><th>Date</th><th>Activity</th><th>Evidence</th><th class="num">XP</th></tr></thead><tbody>
      ${x.items.map((e) => `<tr><td class="up-mono up-small">${e.date}</td><td>${E((S.meta.xp[e.activity] || {}).label || e.activity)}${e.track ? `<div class="up-tiny up-faint">${E(e.track)}</div>` : ''}</td><td class="up-small up-muted">${E((e.evidence || e.notes || '').slice(0, 110))}</td><td class="num">+${e.xp}</td></tr>`).join('')}</tbody></table></div></div>`
  }
  if (S.lTab === 'sessions') {
    const b = await up('GET', '/blocks?limit=150')
    return head + `<div class="card"><div class="card-title"><span>Study sessions</span><span class="up-mono" style="margin-left:auto">${b.total} blocks · ${(b.total_minutes / 60).toFixed(1)} h focused</span></div><table class="up-table"><thead><tr><th>Date</th><th>Block</th><th>What was learned</th><th class="num">Min</th></tr></thead><tbody>
      ${b.items.map((x) => `<tr><td class="up-mono up-small">${x.date}${x.day_no ? `<div class="up-tiny up-faint">Day ${x.day_no}</div>` : ''}</td><td>${E(S.meta.category_labels[x.category] || x.category)}</td><td class="up-small up-muted">${E(x.learned)}${x.topic_title ? `<div class="up-tiny up-faint">↳ ${E(x.topic_title)}</div>` : ''}</td><td class="num">${x.minutes}</td></tr>`).join('') || '<tr><td colspan="4" class="up-empty">No sessions logged yet.</td></tr>'}</tbody></table></div>`
  }
  if (S.lTab === 'dsa') {
    const d = await up('GET', '/dsa')
    return head + `<div class="card"><div class="card-title"><span>DSA solves</span><span class="up-mono" style="margin-left:auto">${d.independent_count} independent</span></div><table class="up-table"><thead><tr><th>Date</th><th>Problem</th><th>Approach</th><th>Time / space</th><th></th></tr></thead><tbody>
      ${d.items.map((s) => `<tr><td class="up-mono up-small">${s.date}</td><td>${s.url ? `<a class="up-link" href="${E(s.url)}" target="_blank" rel="noopener">${E(s.title)}</a>` : E(s.title)}<div class="up-tiny up-faint">${E(s.difficulty || '')} ${E(s.pattern)}</div></td><td class="up-small up-muted">${E(s.approach.slice(0, 120))}</td><td class="up-mono up-small">${E(s.time_complexity)} / ${E(s.space_complexity || '-')}</td><td>${s.independent ? chip('done', 'independent') : chip('partial', 'assisted')}</td></tr>`).join('') || '<tr><td colspan="5" class="up-empty">No solves logged yet.</td></tr>'}</tbody></table></div>`
  }
  const a = await up('GET', '/achievements')
  const groups = {}
  a.items.forEach((x) => (groups[x.group] = groups[x.group] || []).push(x))
  const icon = { DSA: '🧩', Consistency: '🔥', Design: '📐', Build: '🛠', AI: '🧠', Career: '🎯', Rank: '🏆' }
  return head + `<div class="up-small up-muted" style="margin-bottom:12px">${a.unlocked}/${a.total} unlocked · badges are milestones, never substitutes for competency gates.</div>` +
    Object.entries(groups).map(([g, items]) => `<div class="up-sec">${E(g)}</div><div class="up-badges">${items.map((x) => `<div class="up-badge ${x.unlocked ? 'on' : ''}"><div class="ic">${icon[g]}</div><div style="flex:1"><div style="font-weight:650;font-size:13.5px">${E(x.title)}</div><div class="up-tiny up-muted" style="line-height:1.5">${E(x.desc)}</div>
      ${x.unlocked ? `<div class="up-tiny" style="color:var(--up-warn);margin-top:4px">Unlocked ${D(x.unlocked_date)}</div>` : x.progress ? `<div style="margin-top:6px">${bar(pct(x.progress.have, x.progress.need))}</div><div class="up-tiny up-faint up-mono" style="margin-top:3px">${x.progress.have}/${x.progress.need}</div>` : ''}</div></div>`).join('')}</div>`).join('')
}

// ─────────────────────────── 10 · Settings ───────────────────────────
async function vSettings() {
  const { config: c, defaults: df } = await up('GET', '/settings')
  const lab = S.meta.category_labels
  const mins = (key, obj) => Object.keys(df[key]).map((k) => `<div class="form-row"><label>${E(lab[k] || k)} <span class="up-faint">(default ${df[key][k]})</span></label><input type="number" name="${key}.${k}" min="0" max="480" value="${obj[k]}"></div>`).join('')
  return `<div class="up-grid"><div class="card c7"><div class="card-title">Study time & rules</div>
    <form data-form="settings"><div class="up-sec" style="margin-top:0">Daily study minutes: default 180</div><div class="up-form">${mins('study_minutes', c.study_minutes)}</div>
    <div class="up-sec">Day 7 (assessment day) minutes</div><div class="up-form">${mins('day7_minutes', c.day7_minutes)}</div>
    <div class="up-sec">Rules</div><div class="up-form">
      <div class="form-row"><label>Min minutes for a focused-session XP</label><input type="number" name="min_focus_minutes" value="${c.min_focus_minutes}"></div>
      <div class="form-row"><label>Focused minutes that count a streak day</label><input type="number" name="streak_min_minutes" value="${c.streak_min_minutes}"></div>
      <div class="form-row"><label>% of planned time to complete a day</label><input type="number" name="complete_min_pct" value="${c.complete_min_pct}"></div>
      <div class="form-row"><label>Days between assessment retakes</label><input type="number" name="retake_gap_days" value="${c.retake_gap_days}"></div>
      <div class="form-row full"><label>Goal</label><input name="goal" value="${E(c.goal)}"></div></div>
    <div class="btn-row"><button class="btn btn-primary btn-sm">Save settings</button><button type="button" class="btn btn-ghost btn-sm" data-act="resetSettings">Restore document defaults</button></div></form></div>
  <div class="card c5"><div class="card-title">Rank XP thresholds</div><div class="up-small up-muted" style="margin-bottom:8px">Cumulative XP per level. Stored, not hard-coded; defaults come from your protocol.</div>
    <form data-form="thresholds"><table class="up-table"><tbody>${S.meta.ranks.map((r, i) => `<tr><td class="up-mono">L${r.level}</td><td>${E(r.rank)}</td><td style="width:110px"><input type="number" name="th${i}" min="0" value="${c.rank_thresholds[i]}" ${i === 0 ? 'disabled' : ''}></td><td class="up-tiny up-faint up-mono">${r.xp}</td></tr>`).join('')}</tbody></table>
    <div class="btn-row"><button class="btn btn-primary btn-sm">Save thresholds</button></div></form>
    <div class="up-sec">Plan</div><div class="up-small up-muted">Started ${c.start_date ? D(c.start_date) : 'not yet'} · sources: <span class="up-mono">${E(S.meta.docs.curriculum)}</span>, <span class="up-mono">${E(S.meta.docs.protocol)}</span></div></div></div>`
}

// ─────────────────────────── actions (click) ───────────────────────────
const ACT = {
  closeModal,
  lesson: async (t) => { if (!t.dataset.id) return; closeModal(); S.lesson = t.dataset.id; await go('library'); const c = ROOT().parentElement; if (c) c.scrollTop = 0 },
  libBack: async () => { S.lesson = null; await render() },
  libStudied: async (t) => { await up('POST', `/library/${t.dataset.id}/studied`, { studied: t.dataset.on === '1' }); toast(t.dataset.on === '1' ? 'Marked as studied (no XP: reading is passive)' : 'Unmarked'); await render() },
  reveal: (t) => { const a = t.nextElementSibling; a.hidden = !a.hidden; t.textContent = a.hidden ? 'Show answer' : 'Hide answer' },
  go: (t) => { if (t.dataset.view === 'library') S.lesson = null; return go(t.dataset.view) },
  openDay: async (t) => { closeModal(); S.day = Number(t.dataset.day); await go('day') },
  dayNav: async (t) => { S.day = Number(t.dataset.n); await render() },
  dayFocus: async () => { const d = await up('GET', '/dashboard'); S.day = d.challenge.focus_day || 1; await render() },
  logTab: async (t) => { S.logTab = t.dataset.tab; await render() },
  cTab: async (t) => { S.cTab = t.dataset.tab; await render() },
  lTab: async (t) => { S.lTab = t.dataset.tab; await render() },
  openCareer: async (t) => { closeModal(); S.cTab = t.dataset.tab; await go('career') },
  openLedger: async (t) => { S.lTab = t.dataset.tab; await go('ledger') },
  openLevel: async (t) => { S.openLevel = Number(t.dataset.level); await go('levels') },
  toggleLevel: async (t) => { const n = Number(t.dataset.level); S.openLevel = S.openLevel === n ? null : n; await render() },
  scrollWeek: (t) => { const el = document.getElementById('up-w' + t.dataset.week); if (el) { el.open = true; el.scrollIntoView({ behavior: 'smooth', block: 'center' }) } },
  clearFilters: async () => { S.fq = S.ftrack = S.fstatus = ''; await render() },
  focus: async (t) => { await api('POST', '/focus/start', { duration_min: Number(t.dataset.min), break_min: 5 }); toast(`Focus session started · ${t.dataset.min} min · low/medium alerts are held`) },
  complete: async (t) => { await up('POST', `/days/${t.dataset.day}/complete`, {}); toast('Day completed'); await render() },
  partial: async (t) => { await up('POST', `/days/${t.dataset.day}/complete`, { partial: true }); toast('Closed as partial: no pile-up, the plan is intact'); await render() },
  reopen: async (t) => { await up('POST', `/days/${t.dataset.day}/reopen`); await render() },
  link: async (t) => { await up('POST', `/days/${t.dataset.day}/topics`, { topic_id: Number(t.dataset.id) }); await render() },
  unlink: async (t, e) => { e.stopPropagation(); await up('POST', `/days/${t.dataset.day}/topics`, { topic_id: Number(t.dataset.id), linked: false }); await render() },
  restDay: async () => { await up('POST', '/rest-days', { reason: 'rest/recovery' }); toast('Rest day declared: your streak is protected'); await render() },
  topic: async (t) => { S.topicTab = t.dataset.tab || 'overview'; await openTopic(Number(t.dataset.id), S.topicTab) },
  topicTab: async (t) => { S.topicTab = t.dataset.tab; await openTopic(Number(t.dataset.id), S.topicTab) },
  master: async (t) => { await up('POST', `/topics/${t.dataset.id}/master`); toast('Mastery confirmed'); await openTopic(Number(t.dataset.id), 'mastery'); render() },
  resched: (t) => openModal(`<h3>Reschedule Day ${t.dataset.day}</h3><div class="up-small up-muted" style="margin-bottom:12px">Only the date moves. The assignment itself is preserved and the move is logged.</div>
    <form data-form="resched" data-day="${t.dataset.day}" class="up-form"><div class="form-row"><label>New date</label><input type="date" name="to_date" required></div>
    <div class="form-row"><label>Type</label><select name="kind"><option value="reschedule">Reschedule</option><option value="defer">Defer (future only)</option></select></div>
    <div class="form-row full"><label>Reason</label><input name="reason" required placeholder="Travel, illness, deadline…"></div><div class="full"><button class="btn btn-primary btn-sm">Move day</button></div></form>`, 'sm'),
  recoverPreview: async () => {
    const p = await up('GET', '/recovery')
    if (!p.missed) return toast("You're caught up: nothing to recover")
    openModal(`<h3>Recovery plan</h3><div class="up-small up-muted" style="line-height:1.6;margin:8px 0 12px">You have <b>${p.missed}</b> missed day${p.missed > 1 ? 's' : ''}. Instead of piling them onto today, every remaining day shifts forward so you do <b>one day per date</b> in the original order, starting today. The plan finishes on <b>${D(p.new_end)}</b>. Original dates stay on record; no XP or rank is affected.</div>
      <div class="up-note info up-small">First moves: ${p.moves.slice(0, 4).map((m) => `Day ${m.day_no} → ${D(m.to)}`).join(' · ')} …</div>
      <form data-form="recover" class="up-form" style="margin-top:12px"><div class="form-row full"><label>Reason</label><input name="reason" required placeholder="Why the plan slipped (for your own record)"></div><div class="full"><button class="btn btn-primary btn-sm">Shift the plan forward</button></div></form>`, 'sm')
  },
  reflect: async (t) => {
    const r = await up('GET', '/reflections/' + t.dataset.week)
    openModal(`<h3>Week ${t.dataset.week} reflection</h3><form data-form="reflection" data-week="${t.dataset.week}" style="margin-top:12px">${r.questions.map((q, i) => `<div class="form-row"><label>${E(q)}</label><textarea name="${i}" rows="2">${E(r.answers[i] || '')}</textarea></div>`).join('')}<button class="btn btn-primary btn-sm">Save reflection</button></form>`)
  },
  assessOpen: async (t) => {
    const a = await up('POST', '/assessments/start', { kind: t.dataset.kind, week: t.dataset.week ? Number(t.dataset.week) : null, level: t.dataset.level ? Number(t.dataset.level) : null })
    openModal(assessForm(a))
  },
  assessView: async (t) => { const a = await up('GET', '/assessments/' + t.dataset.id); openModal(assessResult({ ...a, result: null })) },
  design: async (t) => {
    const c = (await up('GET', '/design-cases')).find((x) => x.id == t.dataset.id)
    openModal(`<h3>${E(c.title)}</h3><div class="up-small up-muted" style="margin-bottom:10px">Complete = trade-offs + (a diagram link, or requirements and architecture). Each ≥ 20 chars. "Defended" also needs your defence notes.</div>
      <form data-form="designSave" data-id="${c.id}" class="up-form"><div class="form-row"><label>Status</label><select name="status">${['not_started', 'in_progress', 'completed', 'defended'].map((s) => `<option value="${s}" ${c.status === s ? 'selected' : ''}>${s.replace('_', ' ')}</option>`).join('')}</select></div>
      <div class="form-row"><label>Diagram link</label><input name="diagram_url" value="${E(c.diagram_url)}"></div>
      ${S.meta.design_sections.map((k) => `<div class="form-row full"><label>${k.replace('_', ' ')}</label><textarea name="sec_${k}" rows="2">${E(c.sections[k] || '')}</textarea></div>`).join('')}
      <div class="form-row full"><label>Defence / review notes (feedback)</label><textarea name="feedback" rows="2">${E(c.feedback)}</textarea></div><div class="full"><button class="btn btn-primary btn-sm">Save</button></div></form>`)
  },
  machine: async (t) => {
    const m = (await up('GET', '/machine-coding')).find((x) => x.id == t.dataset.id)
    openModal(`<h3>${E(m.title)}</h3><form data-form="machineSave" data-id="${m.id}" class="up-form" style="margin-top:12px"><div class="form-row"><label>Status</label><select name="status">${['not_started', 'in_progress', 'completed'].map((s) => `<option value="${s}" ${m.status === s ? 'selected' : ''}>${s.replace('_', ' ')}</option>`).join('')}</select></div>
      <div class="form-row"><label>Time limit (min)</label><input type="number" name="time_limit_min" value="${m.time_limit_min}"></div><div class="form-row"><label>Minutes taken</label><input type="number" name="minutes_taken" value="${m.minutes_taken ?? ''}"></div>
      <div class="form-row"><label>Repo / commit link</label><input name="repo_url" value="${E(m.repo_url)}"></div><div class="form-row"><label>Complexity</label><input name="complexity" value="${E(m.complexity)}"></div>
      <div class="form-row full"><label>Notes (what works, what you'd improve)</label><textarea name="notes" rows="2">${E(m.notes)}</textarea></div>
      <div class="full up-checks"><label><input type="checkbox" name="tests_passed" ${m.tests_passed ? 'checked' : ''}> My tests pass</label></div><div class="full"><button class="btn btn-primary btn-sm">Save</button></div></form>`)
  },
  newProject: () => openModal(`<h3>New project</h3><form data-form="projectNew" class="up-form" style="margin-top:12px"><div class="form-row"><label>Name</label><input name="name" required></div><div class="form-row"><label>Kind</label><select name="kind"><option>primary</option><option>backup</option></select></div>
    <div class="form-row full"><label>One-line description</label><input name="description"></div><div class="full up-checks"><label><input type="checkbox" name="is_ai"> AI / LLM project (adds the AI deep-dive items)</label></div><div class="full"><button class="btn btn-primary btn-sm">Create</button></div></form>`, 'sm'),
  project: async (t) => {
    const p = (await up('GET', '/projects')).find((x) => x.id == t.dataset.id)
    let mod = ''
    openModal(`<h3>${E(p.name)}</h3><form data-form="projectSave" data-id="${p.id}" style="margin-top:10px"><div class="up-checks" style="margin-bottom:10px"><label><input type="checkbox" name="is_ai" ${p.is_ai ? 'checked' : ''}> AI project</label><label><input type="checkbox" name="rehearsed" ${p.rehearsed ? 'checked' : ''}> I've rehearsed the 10-minute walkthrough</label></div>
      ${p.items.map((i) => { const h = i.module !== mod ? `<div class="up-sec">${E(i.module)}</div>` : ''; mod = i.module; return `${h}<div class="form-row"><label>${E(i.title)} ${i.done ? '✓' : ''}</label><textarea name="it_${i.key}" rows="2">${E(i.text)}</textarea></div>` }).join('')}
      <div class="btn-row"><button class="btn btn-primary btn-sm">Save</button><button type="button" class="btn btn-danger btn-sm" data-act="delProject" data-id="${p.id}">Delete project</button></div></form>`)
  },
  delProject: async (t) => { if (confirm('Delete this project and its deep-dive notes?')) { await up('DELETE', '/projects/' + t.dataset.id); closeModal(); render() } },
  story: async (t) => {
    const s = (await up('GET', '/stories')).find((x) => x.id == t.dataset.id)
    openModal(`<div class="up-eyebrow">STAR story</div><h3>${E(s.prompt)}</h3><form data-form="storySave" data-id="${s.id}" style="margin-top:12px"><div class="form-row"><label>Short title</label><input name="title" value="${E(s.title)}"></div>
      ${[['situation', 'Situation'], ['task', 'Task'], ['action', 'Action: what YOU did'], ['result', 'Result: measurable, defensible'], ['reflection', 'Reflection / what you learned']].map(([k, l]) => `<div class="form-row"><label>${l}</label><textarea name="${k}" rows="2">${E(s[k])}</textarea></div>`).join('')}
      <button class="btn btn-primary btn-sm">Save</button></form>`)
  },
  milestone: async (t) => {
    const m = (await up('GET', '/milestones')).find((x) => x.week == t.dataset.week)
    openModal(`<div class="up-eyebrow">Week ${m.week} · ${E(m.title)}</div><h3>${E(m.deliverable)}</h3>
      <form data-form="milestone" data-week="${m.week}" class="up-form" style="margin-top:12px"><div class="form-row full"><label>Evidence link (repo, demo, document)</label><input name="url" value="${E(m.url)}"></div>
      <div class="form-row full"><label>Or describe what was delivered (≥ 20 chars)</label><textarea name="notes" rows="3">${E(m.notes)}</textarea></div>
      <div class="full"><button class="btn btn-primary btn-sm">${m.status === 'accepted' ? 'Update evidence' : 'Accept milestone · +50 XP'}</button></div></form>`, 'sm')
  },
  capItem: async (t) => {
    const c = await up('GET', '/capstone'), ms = t.dataset.kind === 'milestone'
    const i = (ms ? c.milestones : c.items).find((x) => String(ms ? x.day_no : x.ord) === t.dataset.key)
    openModal(`<h3>${E(ms ? 'Day ' + i.day_no : 'Acceptance item')}</h3><div class="up-small up-muted" style="margin-bottom:10px">${E(i.label)}</div>
      <form data-form="capItem" data-kind="${t.dataset.kind}" data-key="${t.dataset.key}" class="up-form"><div class="form-row full"><label>Evidence link</label><input name="url" value="${E(i.url)}"></div><div class="form-row full"><label>Notes (≥ 10 chars if no link)</label><textarea name="notes" rows="2">${E(i.notes)}</textarea></div>
      <div class="full up-checks"><label><input type="checkbox" name="done" ${i.done ? 'checked' : ''}> Done: evidence supplied</label></div><div class="full"><button class="btn btn-primary btn-sm">Save</button></div></form>`, 'sm')
  },
  resetSettings: async () => { await up('POST', '/settings/reset'); toast('Restored the document defaults'); await render() },
}

// ─────────────────────────── forms (submit) ───────────────────────────
const FORM = {
  start: async (f) => { const v = fd(f); await up('POST', '/start', { start_date: v.start_date, goal: v.goal }); S.day = null; toast('Challenge started: Day 1 is today'); await go('console') },
  block: async (f) => { const v = fd(f); const r = await up('POST', '/blocks', { day_no: Number(v.day_no), category: v.category, minutes: v.minutes, learned: v.learned, topic_id: resolveTopic(v.topic, true) }); xpToast(r, 'block logged'); await render() },
  dsa: async (f) => { const v = fd(f); const r = await up('POST', '/dsa', { ...v, day_no: Number(v.day_no), topic_id: resolveTopic(v.topic, true), hints_used: v.hints_used || 0, difficulty: v.difficulty || null }); xpToast(r, 'solve logged'); await render() },
  artifact: async (f) => { const v = fd(f); const r = await up('POST', '/artifacts', { title: v.title, url: v.url, notes: v.notes, tag: v.tag || null, day_no: Number(v.day_no), topic_id: resolveTopic(v.topic, true) }); xpToast(r, 'implementation logged'); await render() },
  explainDay: async (f) => { const v = fd(f); const r = await up('POST', `/topics/${resolveTopic(v.topic)}/explain`, { text: v.text, without_notes: v.without_notes, day_no: Number(v.day_no) }); xpToast(r, 'explanation recorded'); await render() },
  linkDay: async (f) => { const v = fd(f); await up('POST', `/days/${v.day}/topics`, { topic_id: resolveTopic(v.topic) }); await render() },
  resched: async (f) => { const v = fd(f); await up('POST', `/days/${f.dataset.day}/reschedule`, v); closeModal(); toast('Day moved: original plan preserved'); await render() },
  recover: async (f) => { const v = fd(f); const r = await up('POST', '/recover', v); closeModal(); toast(`Plan shifted · finishes ${D(r.new_end)}`); await render() },
  topicMeta: async (f) => { const v = fd(f); const b = { notes: v.notes, reflection: v.reflection, confidence: v.confidence ? Number(v.confidence) : null, difficulty: v.difficulty ? Number(v.difficulty) : null }; if (v.status !== 'mastered') b.status = v.status; await up('PATCH', '/topics/' + f.dataset.id, b); toast('Saved'); await openTopic(Number(f.dataset.id)); render() },
  evidence: async (f) => { const v = fd(f); const body = { type: v.type, title: v.title, url: v.url, notes: v.notes }; if (v.criteria && v.criteria.length) body.criteria = v.criteria; await up('POST', `/topics/${f.dataset.id}/evidence`, body); toast('Evidence added'); S.topicTab = 'evidence'; await openTopic(Number(f.dataset.id), 'evidence'); render() },
  explain: async (f) => { const v = fd(f); const r = await up('POST', `/topics/${f.dataset.id}/explain`, v); xpToast(r, 'explanation recorded'); await openTopic(Number(f.dataset.id), 'evidence'); render() },
  review: async (f) => { const v = fd(f); const r = await up('POST', `/topics/${f.dataset.id}/review`, v); toast(r.outcome === 'success' ? `Recalled ✓: next review ${D(r.next_review_date)}${r.became_mastered ? ' · MASTERED' : ''}` : `Logged: earlier review ${D(r.next_review_date)} + a remediation item`); await openTopic(Number(f.dataset.id), 'review'); render(); refreshDue() },
  snooze: async (f) => { const v = fd(f); await up('POST', `/topics/${f.dataset.id}/snooze`, { days: Number(v.days), reason: v.reason }); toast('Snoozed'); closeModal(); render(); refreshDue() },
  reflection: async (f) => { const v = fd(f); await up('PUT', '/reflections/' + f.dataset.week, { answers: v }); closeModal(); toast('Reflection saved') },
  gateEv: async (f) => { const v = fd(f); await up('POST', `/gates/${f.dataset.level}/evidence/${f.dataset.key}`, v); toast('Evidence recorded'); await render() },
  assessSubmit: async (f) => {
    const v = fd(f), sections = {}, track_scores = {}
    Object.keys(v).forEach((k) => { if (k.startsWith('s_')) sections[k.slice(2)] = v[k]; if (k.startsWith('t_')) track_scores[k.slice(2)] = v[k] })
    const a = await up('POST', `/assessments/${f.dataset.id}/submit`, { sections, feedback: v.feedback, evidence: v.evidence, track_scores })
    xpToast(a, null); openModal(assessResult(a)); await render(); refreshDue()
  },
  remDone: async (f) => { await up('POST', `/remediation/${f.dataset.id}/complete`, fd(f)); toast('Remediation closed'); await render() },
  addCase: async (f) => { await up('POST', '/design-cases', fd(f)); await render() },
  designSave: async (f) => { const v = fd(f), sections = {}; Object.keys(v).forEach((k) => { if (k.startsWith('sec_')) sections[k.slice(4)] = v[k] }); const r = await up('PATCH', '/design-cases/' + f.dataset.id, { status: v.status, diagram_url: v.diagram_url, feedback: v.feedback, sections }); closeModal(); xpToast(r, 'design saved'); await render() },
  machineSave: async (f) => { const v = fd(f); const r = await up('PATCH', '/machine-coding/' + f.dataset.id, v); closeModal(); xpToast(r, 'saved'); await render() },
  projectNew: async (f) => { await up('POST', '/projects', fd(f)); closeModal(); await render() },
  projectSave: async (f) => { const v = fd(f), sections = {}; Object.keys(v).forEach((k) => { if (k.startsWith('it_')) sections[k.slice(3)] = v[k] }); await up('PATCH', '/projects/' + f.dataset.id, { sections, is_ai: v.is_ai, rehearsed: v.rehearsed }); closeModal(); toast('Saved'); await render() },
  addStory: async (f) => { await up('POST', '/stories', fd(f)); await render() },
  storySave: async (f) => { const r = await up('PATCH', '/stories/' + f.dataset.id, fd(f)); closeModal(); toast(r.ready ? 'Story is ready ✓' : 'Draft saved'); await render() },
  mock: async (f) => { const v = fd(f); const r = await up('POST', '/mocks', { ...v, score: v.score === null ? null : v.score }); xpToast(r, 'mock logged'); await render() },
  milestone: async (f) => { const r = await up('POST', `/milestones/${f.dataset.week}/accept`, fd(f)); closeModal(); xpToast(r, 'milestone accepted'); await render() },
  capItem: async (f) => { const v = fd(f); const path = f.dataset.kind === 'milestone' ? '/capstone/milestones/' : '/capstone/items/'; await up('PATCH', path + f.dataset.key, v); closeModal(); await render() },
  settings: async (f) => {
    const v = fd(f), body = { study_minutes: {}, day7_minutes: {} }
    Object.keys(v).forEach((k) => { if (k.startsWith('study_minutes.')) body.study_minutes[k.split('.')[1]] = v[k]; else if (k.startsWith('day7_minutes.')) body.day7_minutes[k.split('.')[1]] = v[k]; else body[k] = v[k] })
    await up('PATCH', '/settings', body); toast('Settings saved'); await render()
  },
  thresholds: async (f) => { const v = fd(f); const t = [0]; for (let i = 1; i < 20; i++) t.push(v['th' + i]); await up('PATCH', '/settings', { rank_thresholds: t }); toast('Thresholds saved'); await render() },
}

// ─────────────────────────── change handlers ───────────────────────────
let fqTimer = null
const CHG = {
  task: async (el) => { await up('POST', `/days/${el.dataset.day}/tasks/${el.dataset.idx}`, { done: el.checked }); el.closest('.up-task').classList.toggle('done', el.checked) },
  dayText: async (el) => { await up('PATCH', '/days/' + el.dataset.day, { [el.dataset.field]: el.value }); toast('Saved') },
  libq: (el) => { clearTimeout(fqTimer); fqTimer = setTimeout(async () => { S.libq = el.value; await render(); const i = $('#up-libq'); if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length) } }, 250) },
  fq: (el) => { clearTimeout(fqTimer); fqTimer = setTimeout(async () => { S.fq = el.value; await render(); const i = $('#up-fq'); if (i) { i.focus(); i.setSelectionRange(i.value.length, i.value.length) } }, 280) },
  ftrack: async (el) => { S.ftrack = el.value; await render() },
  fstatus: async (el) => { S.fstatus = el.value; await render() },
}

function guard(fn) { return async function () { try { return await fn.apply(this, arguments) } catch (e) { toast(e.message || 'Something went wrong') } } }

document.addEventListener('click', guard(async (e) => {
  const r = ROOT(); if (!r || !r.contains(e.target)) return
  const t = e.target.closest('[data-act]'); if (!t || t.disabled) return
  const fn = ACT[t.dataset.act]; if (fn) await fn(t, e)
}))
document.addEventListener('submit', guard(async (e) => {
  const f = e.target.closest && e.target.closest('[data-form]'); const r = ROOT(); if (!f || !r || !r.contains(f)) return
  e.preventDefault(); const fn = FORM[f.dataset.form]; if (fn) await fn(f)
}))
document.addEventListener('input', guard(async (e) => { const el = e.target; if (el.dataset && el.dataset.change === 'fq') CHG.fq(el); if (el.dataset && el.dataset.change === 'libq') CHG.libq(el) }))
document.addEventListener('change', guard(async (e) => {
  const el = e.target; const k = el.dataset && el.dataset.change; if (!k || k === 'fq' || k === 'libq') return
  const r = ROOT(); if (r && r.contains(el) && CHG[k]) await CHG[k](el)
}))
})()
