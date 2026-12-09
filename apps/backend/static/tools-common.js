/* Orbit · shared helpers for the Tools section (PR Reviewer, Meeting Notes, API Runner).
   Uses the dashboard globals api(), toast() and esc(). */
(function () {
'use strict'
const T = {}
T.E = (s) => esc(s == null ? '' : String(s))
T.icon = (paths, size) => `<svg viewBox="0 0 24 24" width="${size || 15}" height="${size || 15}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${paths}</svg>`
T.I = {
  plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  copy: '<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  trash: '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/>',
  check: '<polyline points="20 6 9 17 4 12"/>',
  clock: '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
  down: '<polyline points="6 9 12 15 18 9"/>',
  file: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>',
  send: '<line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/>',
  save: '<path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/>',
  task: '<polyline points="9 11 12 14 20 6"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>',
  spark: '<path d="M12 3l1.9 5.8L20 10l-6.1 1.2L12 17l-1.9-5.8L4 10l6.1-1.2z"/>',
  mail: '<rect x="2" y="4" width="20" height="16" rx="2"/><polyline points="22 6 12 13 2 6"/>',
  pdf: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="8" y1="13" x2="16" y2="13"/><line x1="8" y1="17" x2="13" y2="17"/>',
  x: '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/>',
  edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
  refresh: '<polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>',
}
T.ago = (t) => {
  const s = Math.max(0, Date.now() / 1000 - t)
  if (s < 60) return 'just now'
  if (s < 3600) return Math.floor(s / 60) + ' min ago'
  if (s < 86400) return Math.floor(s / 3600) + ' h ago'
  if (s < 86400 * 7) return Math.floor(s / 86400) + ' d ago'
  return new Date(t * 1000).toLocaleDateString([], { month: 'short', day: 'numeric' })
}
T.copy = async (text, what) => {
  try { await navigator.clipboard.writeText(text); toast((what || 'Text') + ' copied') }
  catch (_) {
    const ta = document.createElement('textarea'); ta.value = text; document.body.appendChild(ta); ta.select()
    try { document.execCommand('copy'); toast((what || 'Text') + ' copied') } catch (_) { toast('Clipboard is not available here') }
    ta.remove()
  }
}
T.download = (name, text, type) => {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([text], { type: type || 'text/plain' })); a.download = name
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 30000)
}
T.pickFile = (accept, cb) => {
  const inp = document.createElement('input'); inp.type = 'file'; inp.accept = accept
  inp.onchange = () => inp.files && inp.files[0] && cb(inp.files[0]); inp.click()
}
T.readText = (f) => new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsText(f) })
// Minimal, safe Markdown for AI text: escapes first, then bullets, bold, inline code, headings.
T.md = (src) => {
  const lines = T.E(src || '').split('\n'); let html = '', inList = false
  const inline = (s) => s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/`([^`]+)`/g, '<code>$1</code>')
  for (const raw of lines) {
    const l = raw.trimEnd()
    const li = l.match(/^\s*[-*]\s+(.*)$/)
    if (li) { if (!inList) { html += '<ul>'; inList = true } html += `<li>${inline(li[1])}</li>`; continue }
    if (inList) { html += '</ul>'; inList = false }
    const h = l.match(/^#{1,4}\s+(.*)$/)
    if (h) html += `<div class="tl-md-h">${inline(h[1])}</div>`
    else if (l.trim()) html += `<p>${inline(l)}</p>`
  }
  return html + (inList ? '</ul>' : '')
}
// Modal built on Orbit's .modal-overlay styles. Returns {el, close}.
T.modal = (title, sub, bodyHtml, opts) => {
  const ov = document.createElement('div')
  ov.className = 'modal-overlay show tl-modal'
  ov.innerHTML = `<div class="modal" role="dialog" style="max-width:${(opts && opts.width) || 640}px">
    <div class="modal-header"><div><div class="modal-title">${T.E(title)}</div>${sub ? `<div class="modal-sub">${T.E(sub)}</div>` : ''}</div>
    <button class="modal-close" aria-label="Close">&times;</button></div>
    <div class="modal-body">${bodyHtml}</div></div>`
  const close = () => { ov.remove(); document.removeEventListener('keydown', onKey) }
  const onKey = (e) => { if (e.key === 'Escape') close() }
  ov.addEventListener('click', (e) => { if (e.target === ov || e.target.closest('.modal-close')) close() })
  document.addEventListener('keydown', onKey)
  document.body.appendChild(ov)
  return { el: ov, close }
}
// Size a tool tab so it fills the window below its top edge.
T.fit = (root, min) => {
  if (!root || !root.classList.contains('active')) return
  root.style.height = Math.max(min || 520, window.innerHeight - root.getBoundingClientRect().top - 22) + 'px'
}
T.busy = (btn, on, label) => {
  if (!btn) return
  if (on) { btn.dataset.label = btn.innerHTML; btn.disabled = true; btn.innerHTML = `<span class="spinner"></span>${T.E(label || 'Working')}` }
  else { btn.disabled = false; if (btn.dataset.label) btn.innerHTML = btn.dataset.label }
}
T.loadHljs = () => {
  if (window.hljs) return Promise.resolve(window.hljs)
  if (T._hl) return T._hl
  T._hl = new Promise((res, rej) => {
    const s = document.createElement('script'); s.src = '/ui/static/vendor/highlight.min.js'
    s.onload = () => res(window.hljs); s.onerror = () => { T._hl = null; rej(new Error('highlight.js')) }
    document.head.appendChild(s)
  })
  return T._hl
}
window.OrbitTools = T
})()
