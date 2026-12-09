/* Orbit · Markdown to PDF.
   Runs inside the dashboard (ui.html) and uses its globals: api(), toast(), esc().
   Markdown is parsed and rendered here (markdown-it, highlight.js, KaTeX, Mermaid), cleaned
   with DOMPurify, and shown on a paper-sized preview. "Download PDF" sends that exact HTML to
   the backend, which prints it with headless Chrome (real page numbers, headers, bookmarks).
   Documents autosave in this browser (localStorage); nothing leaves the machine. */
(function () {
'use strict'

// ─────────────────────────── constants ───────────────────────────
const STORE_KEY = 'orbit.md2pdf.v1'
const VENDOR = '/ui/static/vendor/'
const THEMES = [
  ['orbit', 'Orbit', 'Modern sans'],
  ['github', 'GitHub', 'README look'],
  ['academic', 'Academic', 'LaTeX serif'],
  ['editorial', 'Editorial', 'Magazine'],
  ['technical', 'Technical', 'Spec sheet'],
  ['nord', 'Nord', 'Cool tones'],
]
const PAGE_MM = { A4: [210, 297], Letter: [215.9, 279.4], Legal: [215.9, 355.6], A5: [148, 210] }
const MARGIN_MM = { narrow: [12, 12], normal: [20, 18], wide: [28, 25] } // [top/bottom, left/right]
const HF_PRESETS = [
  ['Page numbers', '', ' | {page} / {pages} | '],
  ['Title and pages', '', '{title} | | {page} / {pages}'],
  ['Full', '{title} | | {date}', '{author} | | Page {page} of {pages}'],
  ['None', '', ''],
]
const DEFAULTS = {
  theme: 'orbit', fontSize: 14.5, lineHeight: 1.65,
  pageSize: 'A4', landscape: false, margin: 'normal',
  header: '', footer: '{title} | | {page} / {pages}',
  cover: false, toc: false, numbered: false, h1NewPage: false, outline: true,
}
const CALLOUTS = {
  note: ['Note', '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>'],
  tip: ['Tip', '<path d="M9 18h6"/><path d="M10 22h4"/><path d="M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z"/>'],
  important: ['Important', '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><line x1="12" y1="7" x2="12" y2="11"/><line x1="12" y1="14" x2="12.01" y2="14"/>'],
  warning: ['Warning', '<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>'],
  caution: ['Caution', '<polygon points="7.86 2 16.14 2 22 7.86 22 16.14 16.14 22 7.86 22 2 16.14 2 7.86 7.86 2"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/>'],
}
const PURIFY = {
  SANITIZE_NAMED_PROPS: true, // ids become user-content-*, so a document can't shadow Orbit's own elements
  FORBID_TAGS: ['style', 'form', 'input', 'button', 'textarea', 'select', 'option', 'dialog'],
  FORBID_ATTR: ['autofocus'],
}
const ID_PREFIX = 'user-content-'

// ─────────────────────────── state ───────────────────────────
const S = {
  built: false, docs: [], cur: null, view: 'split', panel: 'page', panelOpen: true, zoom: 'fit',
  libs: null, mermaid: null, md: null, mmdSeq: 0, mmdCache: new Map(),
  renderSeq: 0, renderT: null, saveT: null, lastRender: null, rendering: null,
  syncLock: 0, quotaWarned: false, exporting: false,
}
const $ = (s, r) => (r || ROOT()).querySelector(s)
const $$ = (s, r) => Array.from((r || ROOT()).querySelectorAll(s))
const ROOT = () => document.getElementById('tab-md2pdf')
const E = (s) => esc(s == null ? '' : String(s))
const uid = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4)
const cur = () => S.docs.find(d => d.id === S.cur)
const settings = () => Object.assign({}, DEFAULTS, (cur() || {}).settings || {})
const icon = (paths, size) => `<svg viewBox="0 0 24 24" width="${size || 15}" height="${size || 15}" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${paths}</svg>`

// ─────────────────────────── library loading ───────────────────────────
function loadScript(src) {
  return new Promise((resolve, reject) => {
    const s = document.createElement('script')
    s.src = src; s.onload = resolve
    s.onerror = () => reject(new Error('Could not load ' + src))
    document.head.appendChild(s)
  })
}
function loadCss(href) {
  if (document.querySelector(`link[data-mdp="${href}"]`)) return
  const l = document.createElement('link')
  l.rel = 'stylesheet'; l.href = href; l.dataset.mdp = href
  document.head.appendChild(l)
}
function ensureLibs() {
  if (S.libs) return S.libs
  S.libs = (async () => {
    loadCss(VENDOR + 'katex/katex.min.css')
    loadCss(VENDOR + 'hljs-github.min.css')
    loadCss('/ui/static/md2pdf-doc.css')
    await Promise.all(['markdown-it.min.js', 'purify.min.js', 'highlight.min.js', 'katex/katex.min.js']
      .map(f => loadScript(VENDOR + f)))
    await Promise.all(['markdown-it-footnote.min.js', 'markdown-it-emoji.min.js'].map(f => loadScript(VENDOR + f)))
    S.md = buildMarkdown()
  })()
  S.libs.catch(() => { S.libs = null })
  return S.libs
}
function ensureMermaid() {
  if (S.mermaid) return S.mermaid
  S.mermaid = loadScript(VENDOR + 'mermaid.min.js').then(() => {
    window.mermaid.initialize({
      startOnLoad: false, securityLevel: 'strict', theme: 'neutral',
      fontFamily: "'Lato','Noto Sans','Segoe UI',Arial,sans-serif",
      flowchart: { curve: 'basis', htmlLabels: true }, sequence: { mirrorActors: false },
    })
    return window.mermaid
  })
  S.mermaid.catch(() => { S.mermaid = null })
  return S.mermaid
}

// ─────────────────────────── Markdown engine ───────────────────────────
function slugify(s) {
  return String(s).toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
    .replace(/<[^>]*>/g, '').replace(/[^\p{L}\p{N}\s-]/gu, '').trim().replace(/\s+/g, '-').replace(/-+/g, '-')
}
// Sources go URI-encoded into data attributes: DOMPurify drops attribute values containing "-->" (Mermaid arrows).
const enc = (s) => encodeURIComponent(s)
const dec = (s) => { try { return decodeURIComponent(s || '') } catch (_) { return s || '' } }
const attr = (s) => String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

function mathInline(state, silent) {
  const src = state.src, start = state.pos
  if (src.charCodeAt(start) !== 0x24 /* $ */) return false
  const display = src.charCodeAt(start + 1) === 0x24
  const open = display ? 2 : 1
  const first = src[start + open]
  if (!first || /\s/.test(first) && !display) return false
  let end = start + open
  for (;;) {
    end = src.indexOf(display ? '$$' : '$', end)
    if (end === -1) return false
    if (src[end - 1] === '\\') { end++; continue }
    break
  }
  if (end === start + open) return false
  if (!display) {
    if (/\s/.test(src[end - 1])) return false          // "$5 and $10" is money, not maths
    if (/\d/.test(src[end + 1] || '')) return false
  }
  if (!silent) {
    const t = state.push('math_inline', 'span', 0)
    t.content = src.slice(start + open, end)
    t.meta = { display }
  }
  state.pos = end + open
  return true
}

function mathBlock(state, startLine, endLine, silent) {
  const pos = state.bMarks[startLine] + state.tShift[startLine]
  const max = state.eMarks[startLine]
  if (state.sCount[startLine] - state.blkIndent >= 4) return false
  if (state.src.slice(pos, pos + 2) !== '$$') return false
  const firstLine = state.src.slice(pos + 2, max)
  let content, next = startLine, found = false
  const ft = firstLine.trim()
  if (ft.length >= 2 && ft.endsWith('$$')) { content = ft.slice(0, -2); found = true }
  else {
    content = firstLine
    for (next = startLine + 1; next < endLine; next++) {
      const p = state.bMarks[next] + state.tShift[next], m = state.eMarks[next]
      if (p < m && state.sCount[next] < state.blkIndent) break
      const line = state.src.slice(p, m)
      if (line.trim().endsWith('$$')) { content += '\n' + line.trim().slice(0, -2); found = true; break }
      content += '\n' + state.src.slice(state.bMarks[next], m)
    }
  }
  if (!found) return false
  if (silent) return true
  const t = state.push('math_block', 'div', 0)
  t.block = true; t.content = content.trim(); t.map = [startLine, next + 1]
  state.line = next + 1
  return true
}

const PAGEBREAK_RE = /^\s*(<!--\s*page-?break\s*-->|\\pagebreak|\\newpage)\s*$/i
function pageBreak(state, startLine, endLine, silent) {
  const line = state.src.slice(state.bMarks[startLine] + state.tShift[startLine], state.eMarks[startLine])
  if (!PAGEBREAK_RE.test(line)) return false
  if (silent) return true
  const t = state.push('page_break', 'div', 0)
  t.block = true; t.map = [startLine, startLine + 1]
  state.line = startLine + 1
  return true
}

function buildMarkdown() {
  const md = window.markdownit({ html: true, linkify: true, typographer: false, breaks: false })
  md.use(window.markdownitFootnote)
  const emo = window.markdownitEmoji
  md.use((emo && (emo.full || emo.default)) || emo)
  md.inline.ruler.after('escape', 'math_inline', mathInline)
  md.block.ruler.before('fence', 'math_block', mathBlock, { alt: ['paragraph', 'reference', 'blockquote', 'list'] })
  md.block.ruler.before('table', 'page_break', pageBreak, { alt: ['paragraph', 'reference', 'blockquote', 'list'] })
  const line = (t, env) => (t.map ? ` data-line="${t.map[0] + (env.lineOffset || 0)}"` : '')

  md.renderer.rules.math_inline = (tk, i) =>
    `<span class="mdp-math${tk[i].meta.display ? ' display' : ''}" data-tex="${enc(tk[i].content)}"></span>`
  md.renderer.rules.math_block = (tk, i, o, env) =>
    `<div class="mdp-math-block"${line(tk[i], env)} data-tex="${enc(tk[i].content)}"></div>\n`
  md.renderer.rules.page_break = (tk, i, o, env) => `<div class="mdp-pagebreak"${line(tk[i], env)}></div>\n`

  md.renderer.rules.fence = (tk, i, o, env) => {
    const t = tk[i]
    const lang = (t.info || '').trim().split(/\s+/)[0].toLowerCase()
    if (lang === 'mermaid') return `<div class="mdp-mermaid pending"${line(t, env)} data-src="${enc(t.content)}">Rendering diagram</div>\n`
    if (lang === 'math' || lang === 'latex' || lang === 'katex') return `<div class="mdp-math-block"${line(t, env)} data-tex="${enc(t.content)}"></div>\n`
    let body
    if (lang && window.hljs.getLanguage(lang)) {
      try { body = window.hljs.highlight(t.content, { language: lang, ignoreIllegals: true }).value } catch (_) { body = null }
    }
    if (body == null) body = md.utils.escapeHtml(t.content)
    return `<pre${line(t, env)}${lang ? ` data-lang="${attr(lang)}"` : ''}><code class="hljs${lang ? ' language-' + attr(lang) : ''}">${body}</code></pre>\n`
  }

  // Pasted/inserted images live in the document's asset store as asset:<id>.
  const defImage = md.renderer.rules.image
  md.renderer.rules.image = (tk, i, o, env, self) => {
    const src = tk[i].attrGet('src') || ''
    if (src.startsWith('asset:') && env.assets && env.assets[src.slice(6)]) tk[i].attrSet('src', env.assets[src.slice(6)])
    return defImage(tk, i, o, env, self)
  }

  // Heading ids (for the outline, TOC and PDF bookmarks) and source line numbers (scroll sync).
  md.core.ruler.push('mdp_meta', (state) => {
    const env = state.env, used = {}
    env.headings = []
    const tks = state.tokens
    for (let i = 0; i < tks.length; i++) {
      const t = tks[i]
      if (t.map && t.nesting === 1 && t.level === 0) t.attrSet('data-line', String(t.map[0] + (env.lineOffset || 0)))
      if (t.type !== 'heading_open') continue
      const inline = tks[i + 1]
      const text = (inline.children || []).filter(c => c.type === 'text' || c.type === 'code_inline' || c.type === 'emoji')
        .map(c => c.type === 'emoji' ? '' : c.content).join('').trim() || inline.content
      const base = slugify(text) || 'section'
      let slug = base, n = 1
      while (used[slug]) slug = base + '-' + (++n)
      used[slug] = 1
      if (!t.attrGet('id')) t.attrSet('id', slug)
      env.headings.push({ level: +t.tag.slice(1), text, id: ID_PREFIX + t.attrGet('id'), line: t.map ? t.map[0] + (env.lineOffset || 0) : 0 })
    }
  })
  return md
}

// ─────────────────────────── front matter ───────────────────────────
function splitFrontMatter(src) {
  const m = src.match(/^---[ \t]*\r?\n([\s\S]*?)\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|$)/)
  if (!m) return { meta: {}, body: src, offset: 0 }
  const meta = {}
  for (const raw of m[1].split(/\r?\n/)) {
    const kv = raw.match(/^([A-Za-z_][\w-]*)\s*:\s*(.*)$/)
    if (!kv) continue
    let v = kv[2].trim()
    if ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'"))) v = v.slice(1, -1)
    meta[kv[1].toLowerCase()] = v
  }
  if (/^(today|now)$/i.test(meta.date || '')) meta.date = new Date().toLocaleDateString([], { year: 'numeric', month: 'long', day: 'numeric' })
  return { meta, body: src.slice(m[0].length), offset: m[0].split('\n').length - 1 }
}

// ─────────────────────────── rendering ───────────────────────────
function docInfo(doc, meta, headings) {
  const h1 = headings.find(h => h.level === 1)
  return {
    title: meta.title || (h1 && h1.text) || doc.name || 'Document',
    subtitle: meta.subtitle || '',
    author: meta.author || '',
    date: meta.date || new Date().toLocaleDateString([], { year: 'numeric', month: 'long', day: 'numeric' }),
    titleFromH1: !meta.title && !!h1,
  }
}

function buildToc(headings, breakAfter) {
  const hs = headings.filter(h => h.level <= 3)
  if (!hs.length) return null
  const nav = document.createElement('nav')
  nav.className = 'mdp-toc' + (breakAfter ? ' break-after' : '')
  const min = Math.min(...hs.map(h => h.level))
  let html = '<h2 class="mdp-toc-title">Contents</h2>', depth = 0
  for (const h of hs) {
    const lvl = h.level - min + 1
    while (depth < lvl) { html += '<ol>'; depth++ }
    while (depth > lvl) { html += '</ol>'; depth-- }
    html += `<li class="lvl-${lvl}"><a href="#${attr(h.id)}">${E(h.text)}</a></li>`
  }
  while (depth-- > 0) html += '</ol>'
  nav.innerHTML = html
  return nav
}

function postProcess(root, ctx) {
  // In-document links point at the prefixed ids DOMPurify produced.
  root.querySelectorAll('a[href^="#"]').forEach(a => {
    const id = decodeURIComponent(a.getAttribute('href').slice(1))
    if (id && !id.startsWith(ID_PREFIX) && root.querySelector('#' + CSS.escape(ID_PREFIX + id))) a.setAttribute('href', '#' + ID_PREFIX + id)
  })
  root.querySelectorAll('a[href^="http"]').forEach(a => { a.target = '_blank'; a.rel = 'noopener noreferrer' })

  // Task lists: "- [ ] item" / "- [x] item".
  root.querySelectorAll('li').forEach(li => {
    const host = li.firstElementChild && li.firstElementChild.tagName === 'P' && li.firstChild === li.firstElementChild ? li.firstElementChild : li
    const tn = host.firstChild
    if (!tn || tn.nodeType !== 3) return
    const m = tn.nodeValue.match(/^\s*\[([ xX])\]\s+/)
    if (!m) return
    tn.nodeValue = tn.nodeValue.slice(m[0].length)
    li.classList.add('task-item')
    if (m[1] !== ' ') li.classList.add('done')
    const box = document.createElement('span'); box.className = 'task-box'
    li.insertBefore(box, li.firstChild)
    li.parentElement && li.parentElement.classList.add('contains-task-list')
  })

  // GitHub-style callouts: "> [!NOTE]", "> [!TIP]", "> [!WARNING]"...
  root.querySelectorAll('blockquote').forEach(bq => {
    const p = bq.firstElementChild
    if (!p || p.tagName !== 'P' || !p.firstChild || p.firstChild.nodeType !== 3) return
    const m = p.firstChild.nodeValue.match(/^\s*\[!(note|tip|important|warning|caution)\]\s*/i)
    if (!m) return
    const kind = m[1].toLowerCase()
    p.firstChild.nodeValue = p.firstChild.nodeValue.slice(m[0].length)
    if (!p.textContent.trim() && !p.querySelector('img,code,a')) p.remove()
    const box = document.createElement('div')
    box.className = 'mdp-callout ' + kind
    if (bq.dataset.line) box.dataset.line = bq.dataset.line
    box.innerHTML = `<div class="mdp-callout-title">${icon(CALLOUTS[kind][1], 14)}<span>${CALLOUTS[kind][0]}</span></div>`
    while (bq.firstChild) box.appendChild(bq.firstChild)
    bq.replaceWith(box)
  })

  // "[TOC]" on its own line.
  root.querySelectorAll('p').forEach(p => {
    if (p.textContent.trim().toUpperCase() === '[TOC]') {
      const toc = buildToc(ctx.headings, false)
      toc ? p.replaceWith(toc) : p.remove()
    }
  })

  // Maths.
  root.querySelectorAll('.mdp-math, .mdp-math-block').forEach(el => {
    const tex = dec(el.dataset.tex)
    try {
      window.katex.render(tex, el, {
        displayMode: el.classList.contains('mdp-math-block') || el.classList.contains('display'),
        throwOnError: true, trust: false, strict: 'ignore', output: 'htmlAndMathml',
      })
    } catch (e) {
      el.innerHTML = `<span class="mdp-math-error">${E(tex)}\n${E(e.message || e)}</span>`
    }
  })

  // Cover page and table of contents.
  const s = ctx.settings
  if (s.toc) {
    const toc = buildToc(ctx.headings, true)
    if (toc) root.insertBefore(toc, root.firstChild)
  }
  if (s.cover) {
    if (ctx.info.titleFromH1) {
      const h1 = root.querySelector('h1')
      if (h1 && h1 === root.querySelector(':scope > h1')) h1.remove()
    }
    const cov = document.createElement('section')
    cov.className = 'mdp-cover'
    const meta = [ctx.info.author, ctx.info.date].filter(Boolean).map(E).join(' &middot; ')
    cov.innerHTML = `<h1 class="mdp-cover-title">${E(ctx.info.title)}</h1>` +
      (ctx.info.subtitle ? `<p class="mdp-cover-sub">${E(ctx.info.subtitle)}</p>` : '') +
      (meta ? `<div class="mdp-cover-meta">${meta}</div>` : '')
    root.insertBefore(cov, root.firstChild)
  }
}

async function renderMermaid(root, seq) {
  const blocks = Array.from(root.querySelectorAll('.mdp-mermaid'))
  if (!blocks.length) return
  let mm
  try { mm = await ensureMermaid() } catch (e) {
    blocks.forEach(b => { b.classList.remove('pending'); b.innerHTML = `<span class="mdp-math-error">Could not load the diagram library.</span>` })
    return
  }
  for (const b of blocks) {
    if (seq !== S.renderSeq) return
    const src = dec(b.dataset.src)
    let svg = S.mmdCache.get(src)
    if (svg == null) {
      try {
        const out = await mm.render('mdp-mmd-' + (++S.mmdSeq), src)
        svg = out.svg
      } catch (e) {
        svg = `<span class="mdp-math-error">Diagram error: ${E((e && (e.str || e.message)) || e)}</span>`
        document.querySelectorAll('body > [id^="dmdp-mmd-"]').forEach(n => n.remove())
      }
      S.mmdCache.set(src, svg)
      if (S.mmdCache.size > 60) S.mmdCache.delete(S.mmdCache.keys().next().value)
    }
    if (seq !== S.renderSeq) return
    b.classList.remove('pending')
    b.innerHTML = svg
  }
}

function render() {
  const doc = cur()
  if (!doc || !S.md) return Promise.resolve()
  const seq = ++S.renderSeq
  const st = settings()
  const { meta, body, offset } = splitFrontMatter(doc.text)
  const env = { lineOffset: offset, assets: doc.assets || {} }
  let html
  try { html = S.md.render(body, env) } catch (e) { html = `<pre>${E(e.message)}</pre>` }
  const clean = window.DOMPurify.sanitize(html, PURIFY)
  const art = $('#mdp-article')
  const scrollKeep = $('#mdp-preview').scrollTop
  art.className = `mdp-doc theme-${st.theme}` + (st.numbered ? ' numbered-headings' : '') + (st.h1NewPage ? ' h1-new-page' : '')
  art.style.setProperty('--mdp-fs', st.fontSize + 'px')
  art.style.setProperty('--mdp-lh', String(st.lineHeight))
  art.innerHTML = clean
  const info = docInfo(doc, meta, env.headings)
  postProcess(art, { headings: env.headings, settings: st, info })
  $('#mdp-preview').scrollTop = scrollKeep
  S.lastRender = { info, headings: env.headings, meta }
  renderChrome()
  renderOutline()
  renderStats()
  S.rendering = renderMermaid(art, seq)
  return S.rendering
}

function scheduleRender(delay) {
  clearTimeout(S.renderT)
  S.renderT = setTimeout(() => { render() }, delay == null ? 180 : delay)
}

// Paper size, margins, zoom and the faux header/footer strip on the preview.
function hfText(spec, info, page) {
  const parts = (spec || '').split('|').map(s => s.trim())
  const zones = parts.length === 1 ? ['', parts[0], ''] : parts.length === 2 ? [parts[0], '', parts[1]] : [parts[0], parts[1], parts.slice(2).join(' | ')]
  const fill = (z) => E(z).replace(/\{(title|author|date|page|pages)\}/g, (_, k) =>
    k === 'page' ? page : k === 'pages' ? 'n' : E(info[k] || ''))
  return zones.map(fill)
}
function renderChrome() {
  const st = settings(), info = (S.lastRender && S.lastRender.info) || { title: '', author: '', date: '' }
  let [w, h] = PAGE_MM[st.pageSize] || PAGE_MM.A4
  if (st.landscape) [w, h] = [h, w]
  const [tb, lr] = MARGIN_MM[st.margin] || MARGIN_MM.normal
  const paper = $('#mdp-paper')
  paper.style.width = w + 'mm'
  paper.style.minHeight = h + 'mm'
  paper.style.padding = `${tb}mm ${lr}mm`
  const hTop = $('#mdp-hf-top'), hBot = $('#mdp-hf-bottom')
  const setHf = (el, spec) => {
    if (!spec || !spec.trim()) { el.style.display = 'none'; return }
    el.style.display = ''
    el.style.padding = `0 ${lr}mm`
    el.innerHTML = hfText(spec, info, 1).map(z => `<span>${z}</span>`).join('')
  }
  setHf(hTop, st.header); setHf(hBot, st.footer)
  applyZoom()
}
function applyZoom() {
  const pane = $('#mdp-preview'), paper = $('#mdp-paper'), wrap = $('#mdp-paper-wrap')
  if (!pane || !paper) return
  let z = S.zoom
  if (z === 'fit') {
    const avail = pane.clientWidth - 48
    z = Math.max(0.3, Math.min(1.25, avail / paper.offsetWidth))
  }
  wrap.style.zoom = String(z)
  const lbl = $('#mdp-zoom-lbl')
  if (lbl) lbl.textContent = (S.zoom === 'fit' ? 'Fit ' : '') + Math.round(z * 100) + '%'
}

function renderOutline() {
  const box = $('#mdp-outline')
  if (!box) return
  const hs = (S.lastRender && S.lastRender.headings) || []
  box.innerHTML = hs.length
    ? hs.map(h => `<button class="mdp-ol-item l${h.level}" data-id="${attr(h.id)}" data-line="${h.line}" title="${attr(h.text)}">${E(h.text)}</button>`).join('')
    : '<div class="mdp-empty">Headings (#, ##, ###) show up here. Click one to jump to it.</div>'
}

function renderStats() {
  const doc = cur(); if (!doc) return
  const text = splitFrontMatter(doc.text).body
  const plain = text.replace(/```[\s\S]*?```/g, ' ').replace(/[#>*_`~\-\[\]()!|]/g, ' ')
  const words = (plain.match(/[\p{L}\p{N}][\p{L}\p{N}'’]*/gu) || []).length
  const mins = Math.max(1, Math.round(words / 230))
  const hs = (S.lastRender && S.lastRender.headings) || []
  const diagrams = (text.match(/```mermaid/g) || []).length
  const imgs = (text.match(/!\[[^\]]*\]\(/g) || []).length
  $('#mdp-stats').innerHTML = [
    `${words.toLocaleString()} words`, `${doc.text.length.toLocaleString()} characters`, `${mins} min read`,
    `${hs.length} heading${hs.length === 1 ? '' : 's'}`,
    imgs ? `${imgs} image${imgs === 1 ? '' : 's'}` : '', diagrams ? `${diagrams} diagram${diagrams === 1 ? '' : 's'}` : '',
  ].filter(Boolean).map(s => `<span>${s}</span>`).join('')
}

// ─────────────────────────── storage ───────────────────────────
function loadStore() {
  try {
    const raw = JSON.parse(localStorage.getItem(STORE_KEY) || 'null')
    if (raw && Array.isArray(raw.docs)) {
      S.docs = raw.docs.filter(d => d && d.id && typeof d.text === 'string')
      S.cur = raw.cur
      S.view = raw.view || S.view
      S.panelOpen = raw.panelOpen !== false
    }
  } catch (_) { S.docs = [] }
  if (!S.docs.length) {
    const d = newDoc('Welcome to Markdown to PDF', SAMPLE)
    S.docs.push(d); S.cur = d.id
  }
  if (!cur()) S.cur = S.docs[0].id
}
function persist() {
  clearTimeout(S.saveT)
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify({ docs: S.docs, cur: S.cur, view: S.view, panelOpen: S.panelOpen }))
    setSaved('Saved')
    S.quotaWarned = false
  } catch (e) {
    setSaved('Not saved')
    if (!S.quotaWarned) { toast('This document is too large to autosave (big images?). Use More, Save .md to keep a copy.'); S.quotaWarned = true }
  }
}
function schedulePersist() { setSaved('Saving'); clearTimeout(S.saveT); S.saveT = setTimeout(persist, 500) }
function setSaved(t) { const el = $('#mdp-saved'); if (el) el.textContent = t }
function newDoc(name, text) {
  return { id: uid(), name: name || 'Untitled', text: text || '', settings: {}, assets: {}, updated: Date.now() }
}
function pruneAssets(doc) {
  if (!doc || !doc.assets) return
  for (const k of Object.keys(doc.assets)) if (!doc.text.includes('asset:' + k)) delete doc.assets[k]
}

// ─────────────────────────── editor helpers ───────────────────────────
const TA = () => $('#mdp-input')
function insertText(text, selFrom, selTo) {
  const ta = TA(); ta.focus()
  const start = ta.selectionStart
  // execCommand keeps the browser's undo stack intact; setRangeText is the fallback.
  // (An empty insertText is unreliable in Chrome, so deleting a selection uses 'delete'.)
  const ok = text === ''
    ? (ta.selectionStart === ta.selectionEnd || document.execCommand('delete'))
    : document.execCommand('insertText', false, text)
  if (!ok) ta.setRangeText(text, ta.selectionStart, ta.selectionEnd, 'end')
  if (selFrom != null) ta.setSelectionRange(start + selFrom, start + (selTo == null ? selFrom : selTo))
  onInput()
}
function wrapSel(before, after, placeholder) {
  const ta = TA(), s = ta.selectionStart, e = ta.selectionEnd, v = ta.value
  const sel = v.slice(s, e)
  if (sel && v.slice(s - before.length, s) === before && v.slice(e, e + after.length) === after) {
    ta.setSelectionRange(s - before.length, e + after.length)
    insertText(sel, 0, sel.length)
    return
  }
  const inner = sel || placeholder || ''
  insertText(before + inner + after, before.length, before.length + inner.length)
}
function lineRange() {
  const ta = TA(), v = ta.value
  const s = v.lastIndexOf('\n', ta.selectionStart - 1) + 1
  let e = v.indexOf('\n', Math.max(ta.selectionEnd - (ta.selectionEnd > ta.selectionStart && v[ta.selectionEnd - 1] === '\n' ? 1 : 0), ta.selectionStart))
  if (e === -1) e = v.length
  return [s, e]
}
function prefixLines(prefix, numbered) {
  const ta = TA(), [s, e] = lineRange()
  const lines = ta.value.slice(s, e).split('\n')
  const strip = /^(\s*)(#{1,6}\s+|>\s?|[-*+]\s+\[[ xX]\]\s+|[-*+]\s+|\d+[.)]\s+)/
  const all = lines.every(l => !l.trim() || (numbered ? /^\s*\d+[.)]\s/.test(l) : l.startsWith(prefix)))
  const out = lines.map((l, i) => {
    if (!l.trim() && lines.length > 1) return l
    if (all) return numbered ? l.replace(/^(\s*)\d+[.)]\s+/, '$1') : l.slice(prefix.length)
    const bare = l.replace(strip, '$1')
    return (numbered ? (i + 1) + '. ' : prefix) + bare
  }).join('\n')
  ta.setSelectionRange(s, e)
  insertText(out, 0, out.length)
}
function insertBlock(text, cursorAt) {
  const ta = TA(), v = ta.value, s = ta.selectionStart
  const needsLead = s > 0 && v[s - 1] !== '\n' ? '\n\n' : (s > 1 && v[s - 2] !== '\n' ? '\n' : '')
  const block = needsLead + text + (v[ta.selectionEnd] && v[ta.selectionEnd] !== '\n' ? '\n\n' : '\n')
  const at = cursorAt == null ? block.length : needsLead.length + cursorAt
  insertText(block, at)
}

const ACTIONS = {
  bold: () => wrapSel('**', '**', 'bold text'),
  italic: () => wrapSel('_', '_', 'italic text'),
  strike: () => wrapSel('~~', '~~', 'struck text'),
  code: () => wrapSel('`', '`', 'code'),
  h1: () => prefixLines('# '), h2: () => prefixLines('## '), h3: () => prefixLines('### '),
  ul: () => prefixLines('- '), ol: () => prefixLines('', true), task: () => prefixLines('- [ ] '), quote: () => prefixLines('> '),
  link: () => {
    const ta = TA(), sel = ta.value.slice(ta.selectionStart, ta.selectionEnd)
    const t = sel || 'link text'
    insertText(`[${t}](https://)`, t.length + 3, t.length + 11)
  },
  image: () => pickFiles('image/*', true, files => files.forEach(addImageFile)),
  table: () => insertBlock('| Column | Column | Column |\n| :--- | :---: | ---: |\n| Cell | Cell | Cell |\n| Cell | Cell | Cell |', 2),
  codeblock: () => insertBlock('```js\n\n```', 6),
  math: () => insertBlock('$$\n\\int_0^1 x^2\\,dx = \\tfrac{1}{3}\n$$', 3),
  diagram: () => insertBlock('```mermaid\nflowchart LR\n  A[Start] --> B{Decision}\n  B -- Yes --> C[Do it]\n  B -- No --> D[Skip]\n```', 11),
  callout: () => insertBlock('> [!NOTE]\n> ', 12),
  pagebreak: () => insertBlock('<!-- pagebreak -->'),
  toc: () => insertBlock('[TOC]'),
  hr: () => insertBlock('---'),
}

function handleKeys(e) {
  const ta = TA()
  const mod = e.ctrlKey || e.metaKey
  if (mod && !e.shiftKey && !e.altKey) {
    const k = e.key.toLowerCase()
    if (k === 'b') { e.preventDefault(); return ACTIONS.bold() }
    if (k === 'i') { e.preventDefault(); return ACTIONS.italic() }
    if (k === 'k') { e.preventDefault(); return ACTIONS.link() }
    if (k === 's') { e.preventDefault(); persist(); toast('Saved in this browser'); return }
  }
  if (mod && e.shiftKey && e.key.toLowerCase() === 'x') { e.preventDefault(); return ACTIONS.strike() }
  if (e.key === 'Tab') {
    e.preventDefault()
    const [s, end] = lineRange()
    if (ta.selectionStart === ta.selectionEnd && !e.shiftKey) return insertText('  ')
    const lines = ta.value.slice(s, end).split('\n')
    const out = lines.map(l => e.shiftKey ? l.replace(/^ {1,2}|^\t/, '') : '  ' + l).join('\n')
    ta.setSelectionRange(s, end); insertText(out, 0, out.length)
    return
  }
  if (e.key === 'Enter' && !mod && !e.shiftKey && ta.selectionStart === ta.selectionEnd) {
    // Continue lists and quotes; an empty item ends the list.
    const v = ta.value, pos = ta.selectionStart
    const ls = v.lastIndexOf('\n', pos - 1) + 1
    const lineText = v.slice(ls, pos)
    const m = lineText.match(/^(\s*)([-*+]\s+\[[ xX]\]\s+|[-*+]\s+|(\d+)([.)])\s+|>\s?)/)
    if (!m) return
    e.preventDefault()
    if (lineText.trim() === m[0].trim()) {
      ta.setSelectionRange(ls, pos); insertText('')
      return
    }
    let marker = m[2]
    if (m[3]) marker = (+m[3] + 1) + m[4] + ' '
    else if (/\[[xX]\]/.test(marker)) marker = marker.replace(/\[[xX]\]/, '[ ]')
    insertText('\n' + m[1] + marker)
  }
}

// ─────────────────────────── files and images ───────────────────────────
function pickFiles(accept, multiple, cb) {
  const inp = document.createElement('input')
  inp.type = 'file'; inp.accept = accept; inp.multiple = !!multiple
  inp.onchange = () => cb(Array.from(inp.files || []))
  inp.click()
}
function readAsText(f) { return new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsText(f) }) }
function readAsDataURL(f) { return new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(f) }) }
async function shrinkImage(file) {
  const data = await readAsDataURL(file)
  if (!/^image\/(png|jpe?g|webp)$/i.test(file.type)) return data // keep SVG/GIF as they are
  const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = data })
  const max = 1800, scale = Math.min(1, max / Math.max(img.naturalWidth, img.naturalHeight))
  if (scale === 1 && data.length < 700_000) return data
  const c = document.createElement('canvas')
  c.width = Math.round(img.naturalWidth * scale); c.height = Math.round(img.naturalHeight * scale)
  c.getContext('2d').drawImage(img, 0, 0, c.width, c.height)
  const png = c.toDataURL('image/png')
  const jpg = c.toDataURL('image/jpeg', 0.88)
  return /png/i.test(file.type) && png.length < jpg.length * 1.6 ? png : jpg
}
async function addImageFile(file) {
  const doc = cur(); if (!doc) return
  try {
    const data = await shrinkImage(file)
    const id = uid().slice(0, 8)
    doc.assets = doc.assets || {}
    doc.assets[id] = data
    const alt = (file.name || 'image').replace(/\.[^.]+$/, '').replace(/[\[\]]/g, '')
    insertText(`![${alt}](asset:${id})`)
    if (data.length > 2_500_000) toast('Large image added. It may not fit in browser autosave.')
  } catch (_) { toast('Could not read that image') }
}
async function importFiles(files) {
  let opened = 0
  for (const f of files) {
    if (/\.(md|markdown|mdown|txt)$/i.test(f.name) || f.type === 'text/markdown' || f.type === 'text/plain') {
      const text = await readAsText(f)
      const d = newDoc(f.name.replace(/\.(md|markdown|mdown|txt)$/i, ''), text)
      S.docs.unshift(d); S.cur = d.id; opened++
    } else if (/^image\//.test(f.type)) {
      await addImageFile(f)
    }
  }
  if (opened) { loadDocIntoEditor(); persist(); toast(opened === 1 ? 'Opened ' + cur().name : `Opened ${opened} files`) }
}
function withAssetsInlined(doc) {
  let t = doc.text
  for (const [k, v] of Object.entries(doc.assets || {})) t = t.split('asset:' + k).join(v)
  return t
}
function download(name, blob) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob); a.download = name
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(a.href), 30_000)
}
const fileBase = () => ((cur() && cur().name) || 'document').replace(/[\\/:*?"<>|]+/g, '').trim() || 'document'

// ─────────────────────────── export ───────────────────────────
async function pdfPayload() {
  clearTimeout(S.renderT)
  await render()
  await S.rendering
  const st = settings(), info = S.lastRender.info
  return {
    html: $('#mdp-article').innerHTML,
    title: info.title, author: info.author, date: info.date, filename: fileBase(),
    theme: st.theme,
    classes: (st.numbered ? 'numbered-headings ' : '') + (st.h1NewPage ? 'h1-new-page' : ''),
    font_size: st.fontSize, line_height: st.lineHeight,
    page_size: st.pageSize, landscape: !!st.landscape, margin: st.margin,
    header: st.header || '', footer: st.footer || '', outline: !!st.outline,
  }
}
async function fetchPdf() {
  const body = await pdfPayload()
  const r = await fetch(API + '/md2pdf/pdf', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!r.ok) {
    const e = await r.json().catch(() => ({}))
    const err = new Error(e.detail || ('HTTP ' + r.status)); err.status = r.status
    throw err
  }
  return r.blob()
}
async function exportPdf(mode) {
  if (S.exporting) return
  S.exporting = true
  const btn = $('#mdp-export'), label = btn.innerHTML
  btn.disabled = true
  btn.innerHTML = '<span class="spinner"></span>' + (mode === 'preview' ? 'Preparing' : 'Making PDF')
  try {
    const blob = await fetchPdf()
    if (mode === 'preview') {
      const url = URL.createObjectURL(blob)
      window.open(url, '_blank', 'noopener')
      setTimeout(() => URL.revokeObjectURL(url), 120_000)
    } else {
      download(fileBase() + '.pdf', blob)
      toast(`PDF ready: ${fileBase()}.pdf (${(blob.size / 1024).toFixed(0)} KB)`)
    }
  } catch (e) {
    if (e.status === 503) { toast('Chrome is not available for PDF export. Opening the print dialog instead.'); printWithBrowser() }
    else toast('PDF export failed: ' + e.message)
  } finally {
    btn.disabled = false; btn.innerHTML = label; S.exporting = false
  }
}
async function standaloneHtml(forPrint) {
  await render(); await S.rendering
  const st = settings(), info = S.lastRender.info
  const css = await Promise.all(['/ui/static/md2pdf-doc.css', VENDOR + 'hljs-github.min.css']
    .map(u => fetch(u).then(r => r.text()).catch(() => '')))
  const hasMath = !!$('#mdp-article .katex')
  let [w, h] = PAGE_MM[st.pageSize] || PAGE_MM.A4
  if (st.landscape) [w, h] = [h, w]
  const [tb, lr] = MARGIN_MM[st.margin] || MARGIN_MM.normal
  const katexCss = !hasMath ? '' : forPrint
    ? `<link rel="stylesheet" href="${location.origin}${VENDOR}katex/katex.min.css">`
    : '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.19.1/dist/katex.min.css">'
  const art = $('#mdp-article')
  return '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1">' +
    `<title>${E(info.title)}</title>` + (info.author ? `<meta name="author" content="${attr(info.author)}">` : '') +
    katexCss + `<style>${css.join('\n')}\n` +
    (forPrint
      ? `@page{size:${w}mm ${h}mm;margin:${tb}mm ${lr}mm}html,body{margin:0;background:#fff}`
      : `html{background:#f3f4f6}body{margin:0;padding:40px 16px}.mdp-doc{max-width:${w - 2 * lr}mm;margin:0 auto;padding:${tb}mm ${lr}mm;box-shadow:0 10px 40px -20px rgba(0,0,0,.35);border-radius:6px}@media print{html,body{background:#fff;padding:0}.mdp-doc{box-shadow:none;padding:0;max-width:none}@page{size:${w}mm ${h}mm;margin:${tb}mm ${lr}mm}}`) +
    `</style></head><body class="mdp-print"><article class="${attr(art.className)}" style="${attr(art.getAttribute('style') || '')}">` +
    art.innerHTML + '</article></body></html>'
}
async function printWithBrowser() {
  const html = await standaloneHtml(true)
  const frame = document.createElement('iframe')
  frame.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0'
  frame.setAttribute('sandbox', 'allow-same-origin allow-modals')
  document.body.appendChild(frame)
  frame.srcdoc = html
  frame.onload = () => {
    setTimeout(() => {
      try { frame.contentWindow.focus(); frame.contentWindow.print() } catch (_) { toast('Could not open the print dialog') }
      setTimeout(() => frame.remove(), 60_000)
    }, 400)
  }
}
async function exportHtml() { download(fileBase() + '.html', new Blob([await standaloneHtml(false)], { type: 'text/html' })); toast('Saved ' + fileBase() + '.html') }
function exportMd() { download(fileBase() + '.md', new Blob([withAssetsInlined(cur())], { type: 'text/markdown' })); toast('Saved ' + fileBase() + '.md') }
async function copyHtml() {
  await render(); await S.rendering
  try { await navigator.clipboard.writeText($('#mdp-article').innerHTML); toast('HTML copied') } catch (_) { toast('Clipboard is not available here') }
}

// ─────────────────────────── UI ───────────────────────────
const TB = [
  ['bold', 'Bold (Ctrl+B)', '<path d="M6 4h8a4 4 0 0 1 0 8H6z"/><path d="M6 12h9a4 4 0 0 1 0 8H6z"/>'],
  ['italic', 'Italic (Ctrl+I)', '<line x1="19" y1="4" x2="10" y2="4"/><line x1="14" y1="20" x2="5" y2="20"/><line x1="15" y1="4" x2="9" y2="20"/>'],
  ['strike', 'Strikethrough (Ctrl+Shift+X)', '<path d="M16 4H9a3 3 0 0 0-2.83 4"/><path d="M14 12a4 4 0 0 1 0 8H6"/><line x1="4" y1="12" x2="20" y2="12"/>'],
  ['code', 'Inline code', '<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>'],
  '|',
  ['h1', 'Heading 1', 'H1'], ['h2', 'Heading 2', 'H2'], ['h3', 'Heading 3', 'H3'],
  '|',
  ['ul', 'Bulleted list', '<line x1="9" y1="6" x2="20" y2="6"/><line x1="9" y1="12" x2="20" y2="12"/><line x1="9" y1="18" x2="20" y2="18"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>'],
  ['ol', 'Numbered list', '<line x1="10" y1="6" x2="21" y2="6"/><line x1="10" y1="12" x2="21" y2="12"/><line x1="10" y1="18" x2="21" y2="18"/><path d="M4 6h1v4"/><path d="M4 10h2"/><path d="M6 18H4c0-1 2-2 2-3s-1-1.5-2-1"/>'],
  ['task', 'Task list', '<rect x="3" y="5" width="6" height="6" rx="1"/><path d="m3 17 2 2 4-4"/><line x1="13" y1="6" x2="21" y2="6"/><line x1="13" y1="12" x2="21" y2="12"/><line x1="13" y1="18" x2="21" y2="18"/>'],
  ['quote', 'Quote', '<path d="M3 21c3 0 7-1 7-8V5c0-1.25-.76-2.02-2-2H4c-1.25 0-2 .75-2 1.97V11c0 1.25.75 2 2 2 1 0 1 0 1 1v1c0 1-1 2-2 2s-1 .01-1 1.03V20c0 1 0 1 1 1z"/><path d="M15 21c3 0 7-1 7-8V5c0-1.25-.76-2.02-2-2h-4c-1.25 0-2 .75-2 1.97V11c0 1.25.75 2 2 2h.75c0 2.25.25 4-2.75 4v3c0 1 0 1 1 1z"/>'],
  ['callout', 'Callout (note, tip, warning)', '<circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/>'],
  '|',
  ['link', 'Link (Ctrl+K)', '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>'],
  ['image', 'Image (or paste / drop one)', '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/>'],
  ['table', 'Table', '<rect x="3" y="3" width="18" height="18" rx="2"/><line x1="3" y1="9" x2="21" y2="9"/><line x1="3" y1="15" x2="21" y2="15"/><line x1="12" y1="3" x2="12" y2="21"/>'],
  ['codeblock', 'Code block', '<rect x="3" y="4" width="18" height="16" rx="2"/><polyline points="10 10 8 12 10 14"/><polyline points="14 10 16 12 14 14"/>'],
  ['math', 'Maths (KaTeX)', '<path d="M18 4H6l6 8-6 8h12"/>'],
  ['diagram', 'Diagram (Mermaid)', '<rect x="3" y="3" width="7" height="5" rx="1"/><rect x="14" y="16" width="7" height="5" rx="1"/><path d="M6.5 8v4a2 2 0 0 0 2 2h9v2"/>'],
  '|',
  ['hr', 'Divider', '<line x1="3" y1="12" x2="21" y2="12"/>'],
  ['pagebreak', 'Page break', '<path d="M4 8V4h16v4"/><path d="M4 16v4h16v-4"/><line x1="2" y1="12" x2="5" y2="12"/><line x1="8" y1="12" x2="10" y2="12"/><line x1="14" y1="12" x2="16" y2="12"/><line x1="19" y1="12" x2="22" y2="12"/>'],
  ['toc', 'Table of contents here', '<line x1="8" y1="6" x2="21" y2="6"/><line x1="11" y1="12" x2="21" y2="12"/><line x1="11" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="4" y2="6"/><line x1="6" y1="12" x2="7" y2="12"/><line x1="6" y1="18" x2="7" y2="18"/>'],
]

function shell() {
  return `
  <div class="mdp-head">
    <div class="mdp-title-wrap">
      <div class="mdp-eyebrow">Tools</div>
      <div class="page-title">Markdown to PDF</div>
    </div>
    <div class="mdp-actions">
      <div class="mdp-docbar">
        <div class="mdp-menu-wrap">
          <button class="btn btn-ghost btn-sm" data-act="docs" aria-haspopup="menu" title="Your documents">${icon('<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/>', 14)}<span id="mdp-docs-count"></span>${icon('<polyline points="6 9 12 15 18 9"/>', 13)}</button>
          <div class="mdp-menu mdp-docs-menu" id="mdp-docs" role="menu"></div>
        </div>
        <input id="mdp-name" spellcheck="false" maxlength="120" title="Document name (used for the file name)">
        <button class="btn btn-ghost btn-sm" data-act="new" title="New document">${icon('<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>', 14)}New</button>
        <button class="btn btn-ghost btn-sm" data-act="open" title="Open .md files (or drop them on the editor)">${icon('<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7z"/>', 14)}Open</button>
      </div>
      <div class="mdp-menu-wrap">
        <button class="btn btn-ghost btn-sm" data-act="menu" aria-haspopup="menu">More ${icon('<polyline points="6 9 12 15 18 9"/>', 13)}</button>
        <div class="mdp-menu" id="mdp-menu" role="menu">
          <button data-act="preview-pdf">Open PDF in a new tab</button>
          <button data-act="print">Print with the browser</button>
          <div class="sep"></div>
          <button data-act="save-md">Save as .md</button>
          <button data-act="save-html">Save as .html</button>
          <button data-act="copy-html">Copy HTML</button>
          <div class="sep"></div>
          <button data-act="duplicate">Duplicate document</button>
          <button data-act="sample">Open the feature tour</button>
          <button data-act="delete" class="danger">Delete document</button>
        </div>
      </div>
      <button class="btn btn-primary" id="mdp-export" data-act="pdf" title="Download PDF (Ctrl+P)">${icon('<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>', 15)}Download PDF</button>
    </div>
  </div>

  <div class="mdp-toolbar">
    <div class="mdp-tools">${TB.map(t => t === '|' ? '<span class="mdp-sep"></span>'
      : `<button class="mdp-tb" data-tb="${t[0]}" title="${attr(t[1])}">${t[2].startsWith('<') ? icon(t[2]) : `<b>${t[2]}</b>`}</button>`).join('')}</div>
    <div class="mdp-right">
      <div class="mdp-seg" id="mdp-view">
        <button data-view="write">Write</button><button data-view="split">Split</button><button data-view="preview">Preview</button>
      </div>
      <button class="mdp-tb mdp-panel-btn" data-act="panel" title="Page setup and outline">${icon('<rect x="3" y="3" width="18" height="18" rx="2"/><line x1="15" y1="3" x2="15" y2="21"/>')}</button>
    </div>
  </div>

  <div class="mdp-work" id="mdp-work">
    <section class="mdp-pane mdp-edit">
      <textarea id="mdp-input" spellcheck="true" placeholder="# Start writing&#10;&#10;Markdown goes here. Drop a .md file or paste an image."></textarea>
      <div class="mdp-drop" id="mdp-drop"><div>Drop .md files to open them, or images to insert them</div></div>
    </section>
    <div class="mdp-resizer" id="mdp-resizer" title="Drag to resize"></div>
    <section class="mdp-pane mdp-preview" id="mdp-preview">
      <div class="mdp-zoom">
        <button data-zoom="-" title="Zoom out">&minus;</button>
        <button id="mdp-zoom-lbl" data-zoom="fit" title="Fit to width">Fit</button>
        <button data-zoom="+" title="Zoom in">+</button>
      </div>
      <div class="mdp-paper-wrap" id="mdp-paper-wrap">
        <div class="mdp-paper" id="mdp-paper">
          <div class="mdp-hf top" id="mdp-hf-top"></div>
          <article id="mdp-article" class="mdp-doc"></article>
          <div class="mdp-hf bottom" id="mdp-hf-bottom"></div>
        </div>
      </div>
    </section>
    <aside class="mdp-side" id="mdp-side">
      <div class="mdp-seg mdp-side-tabs" id="mdp-side-tabs">
        <button data-panel="page">Page setup</button><button data-panel="outline">Outline</button>
      </div>
      <div class="mdp-side-body" data-panel-body="page">
        <div class="mdp-label">Theme</div>
        <div class="mdp-themes" id="mdp-themes">${THEMES.map(([k, n, d]) =>
          `<button class="mdp-theme t-${k}" data-theme="${k}"><span class="sw">Aa</span><span class="nm">${n}</span><span class="ds">${d}</span></button>`).join('')}</div>

        <div class="mdp-label">Text</div>
        <div class="mdp-range"><span>Size</span><input type="range" id="mdp-fs" min="11" max="20" step="0.5"><output id="mdp-fs-v"></output></div>
        <div class="mdp-range"><span>Spacing</span><input type="range" id="mdp-lh" min="1.3" max="2.1" step="0.05"><output id="mdp-lh-v"></output></div>

        <div class="mdp-label">Page</div>
        <div class="mdp-grid2">
          <select id="mdp-size">${Object.keys(PAGE_MM).map(k => `<option value="${k}">${k}</option>`).join('')}</select>
          <div class="mdp-seg small" id="mdp-orient"><button data-o="0">Portrait</button><button data-o="1">Landscape</button></div>
        </div>
        <div class="mdp-seg small full" id="mdp-margin"><button data-m="narrow">Narrow</button><button data-m="normal">Normal</button><button data-m="wide">Wide</button></div>

        <div class="mdp-label">Header and footer</div>
        <div class="mdp-presets" id="mdp-hf-presets">${HF_PRESETS.map((p, i) => `<button data-hf="${i}">${p[0]}</button>`).join('')}</div>
        <input id="mdp-header" placeholder="Header, e.g. {title} | | {date}" spellcheck="false">
        <input id="mdp-footer" placeholder="Footer, e.g. {author} | | {page} / {pages}" spellcheck="false">
        <div class="mdp-hint">Split into left | centre | right. Use {title}, {author}, {date}, {page}, {pages}. Title, author and date come from the front matter.</div>

        <div class="mdp-label">Extras</div>
        <label class="mdp-check"><input type="checkbox" data-opt="cover"><span>Cover page</span></label>
        <label class="mdp-check"><input type="checkbox" data-opt="toc"><span>Table of contents</span></label>
        <label class="mdp-check"><input type="checkbox" data-opt="numbered"><span>Number the sections (1., 1.1)</span></label>
        <label class="mdp-check"><input type="checkbox" data-opt="h1NewPage"><span>Start each H1 on a new page</span></label>
        <label class="mdp-check"><input type="checkbox" data-opt="outline"><span>PDF bookmarks from headings</span></label>
        <button class="mdp-link" data-act="reset-settings">Reset page setup</button>
      </div>
      <div class="mdp-side-body" data-panel-body="outline">
        <div id="mdp-outline" class="mdp-outline"></div>
      </div>
    </aside>
  </div>
  <div class="mdp-status"><div id="mdp-stats" class="mdp-stats"></div><div class="mdp-saved"><span class="dot"></span><span id="mdp-saved">Saved</span></div></div>`
}

function ago(t) {
  const s = Math.max(0, (Date.now() - t) / 1000)
  if (s < 60) return 'just now'
  if (s < 3600) return Math.floor(s / 60) + ' min ago'
  if (s < 86400) return Math.floor(s / 3600) + ' h ago'
  return new Date(t).toLocaleDateString([], { month: 'short', day: 'numeric' })
}
function refreshDocList() {
  const docs = [...S.docs].sort((a, b) => b.updated - a.updated)
  $('#mdp-docs').innerHTML = '<div class="mdp-menu-title">Documents in this browser</div>' + docs.map(d =>
    `<button data-doc="${attr(d.id)}" class="${d.id === S.cur ? 'on' : ''}"><span class="nm">${E(d.name || 'Untitled')}</span><span class="tm">${ago(d.updated)}</span></button>`).join('')
  $('#mdp-docs-count').textContent = docs.length + (docs.length === 1 ? ' doc' : ' docs')
  if (document.activeElement !== $('#mdp-name')) $('#mdp-name').value = (cur() && cur().name) || ''
}
const closeMenus = (except) => $$('.mdp-menu').forEach(m => { if (m !== except) m.classList.remove('open') })

function syncSettingsUI() {
  const st = settings()
  $$('#mdp-themes .mdp-theme').forEach(b => b.classList.toggle('on', b.dataset.theme === st.theme))
  $('#mdp-fs').value = st.fontSize; $('#mdp-fs-v').textContent = st.fontSize + 'px'
  $('#mdp-lh').value = st.lineHeight; $('#mdp-lh-v').textContent = Number(st.lineHeight).toFixed(2)
  $('#mdp-size').value = st.pageSize
  $$('#mdp-orient button').forEach(b => b.classList.toggle('on', (b.dataset.o === '1') === !!st.landscape))
  $$('#mdp-margin button').forEach(b => b.classList.toggle('on', b.dataset.m === st.margin))
  if (document.activeElement !== $('#mdp-header')) $('#mdp-header').value = st.header
  if (document.activeElement !== $('#mdp-footer')) $('#mdp-footer').value = st.footer
  $$('[data-opt]').forEach(c => { c.checked = !!st[c.dataset.opt] })
}

function setSetting(patch, delay) {
  const doc = cur(); if (!doc) return
  doc.settings = Object.assign({}, doc.settings || {}, patch)
  doc.updated = Date.now()
  syncSettingsUI(); schedulePersist()
  if (delay === 'chrome') renderChrome()
  else scheduleRender(delay == null ? 0 : delay)
}

function setView(v) {
  S.view = v
  const work = $('#mdp-work')
  work.dataset.view = v
  $$('#mdp-view button').forEach(b => b.classList.toggle('on', b.dataset.view === v))
  requestAnimationFrame(applyZoom)
}
function setPanel(open, which) {
  if (open != null) S.panelOpen = open
  if (which) S.panel = which
  $('#mdp-work').classList.toggle('panel-open', S.panelOpen)
  $('.mdp-panel-btn').classList.toggle('on', S.panelOpen)
  $$('#mdp-side-tabs button').forEach(b => b.classList.toggle('on', b.dataset.panel === S.panel))
  $$('[data-panel-body]').forEach(b => b.classList.toggle('show', b.dataset.panelBody === S.panel))
  requestAnimationFrame(applyZoom)
}

function fitHeight() {
  const root = ROOT()
  if (!root || !root.classList.contains('active')) return
  const top = root.getBoundingClientRect().top
  root.style.height = Math.max(520, window.innerHeight - top - 22) + 'px'
  applyZoom()
}

function loadDocIntoEditor() {
  const doc = cur(); if (!doc) return
  pruneAssets(doc)
  const ta = TA()
  ta.value = doc.text
  ta.scrollTop = 0
  $('#mdp-preview').scrollTop = 0
  refreshDocList(); syncSettingsUI()
  render()
}

function onInput() {
  const doc = cur(); if (!doc) return
  doc.text = TA().value
  doc.updated = Date.now()
  schedulePersist()
  const len = doc.text.length
  scheduleRender(len > 60_000 ? 450 : len > 15_000 ? 260 : 140)
}

// Proportional scroll sync, anchored to source lines where possible.
function syncFromEditor() {
  if (S.syncLock > Date.now() || S.view !== 'split') return
  const ta = TA(), pane = $('#mdp-preview')
  const ratio = ta.scrollTop / Math.max(1, ta.scrollHeight - ta.clientHeight)
  S.syncLock = Date.now() + 60
  pane.scrollTop = ratio * (pane.scrollHeight - pane.clientHeight)
}
function syncFromPreview() {
  if (S.syncLock > Date.now() || S.view !== 'split') return
  const ta = TA(), pane = $('#mdp-preview')
  const ratio = pane.scrollTop / Math.max(1, pane.scrollHeight - pane.clientHeight)
  S.syncLock = Date.now() + 60
  ta.scrollTop = ratio * (ta.scrollHeight - ta.clientHeight)
}
function jumpTo(id, line) {
  const el = $('#mdp-article').querySelector('#' + CSS.escape(id))
  const pane = $('#mdp-preview')
  if (el) {
    S.syncLock = Date.now() + 400
    const z = parseFloat($('#mdp-paper-wrap').style.zoom || '1') || 1
    pane.scrollTo({ top: pane.scrollTop + (el.getBoundingClientRect().top - pane.getBoundingClientRect().top) * z - 24, behavior: 'smooth' })
  }
  if (line != null && S.view !== 'preview') {
    const ta = TA(), lines = ta.value.split('\n')
    const idx = lines.slice(0, +line).reduce((n, l) => n + l.length + 1, 0)
    const lh = parseFloat(getComputedStyle(ta).lineHeight) || 20
    ta.setSelectionRange(idx, idx)
    ta.scrollTop = Math.max(0, +line * lh - 40)
  }
}

function bind() {
  const root = ROOT()
  root.addEventListener('click', (e) => {
    const tb = e.target.closest('[data-tb]')
    if (tb) { ACTIONS[tb.dataset.tb](); return }
    const v = e.target.closest('#mdp-view [data-view]')
    if (v) { setView(v.dataset.view); persist(); return }
    const pt = e.target.closest('#mdp-side-tabs [data-panel]')
    if (pt) { setPanel(true, pt.dataset.panel); return }
    const th = e.target.closest('[data-theme]')
    if (th) { setSetting({ theme: th.dataset.theme }); return }
    const o = e.target.closest('#mdp-orient [data-o]')
    if (o) { setSetting({ landscape: o.dataset.o === '1' }); return }
    const m = e.target.closest('#mdp-margin [data-m]')
    if (m) { setSetting({ margin: m.dataset.m }); return }
    const hf = e.target.closest('[data-hf]')
    if (hf) { const p = HF_PRESETS[+hf.dataset.hf]; setSetting({ header: p[1], footer: p[2] }, 'chrome'); return }
    const z = e.target.closest('[data-zoom]')
    if (z) {
      const curZ = parseFloat($('#mdp-paper-wrap').style.zoom || '1') || 1
      S.zoom = z.dataset.zoom === 'fit' ? 'fit' : Math.max(0.4, Math.min(2, Math.round((curZ + (z.dataset.zoom === '+' ? 0.1 : -0.1)) * 10) / 10))
      applyZoom(); return
    }
    const dm = e.target.closest('[data-doc]')
    if (dm) { closeMenus(); if (dm.dataset.doc !== S.cur) { S.cur = dm.dataset.doc; loadDocIntoEditor(); persist() } return }
    const ol = e.target.closest('.mdp-ol-item')
    if (ol) { jumpTo(ol.dataset.id, ol.dataset.line); return }
    const link = e.target.closest('#mdp-article a[href^="#"]')
    if (link) { e.preventDefault(); jumpTo(decodeURIComponent(link.getAttribute('href').slice(1))); return }
    const a = e.target.closest('[data-act]')
    if (!a) {
      if (!e.target.closest('.mdp-menu-wrap')) closeMenus()
      return
    }
    const act = a.dataset.act
    if (act === 'menu' || act === 'docs') {
      const m = act === 'menu' ? $('#mdp-menu') : $('#mdp-docs')
      if (act === 'docs') refreshDocList()
      closeMenus(m); m.classList.toggle('open'); return
    }
    closeMenus()
    if (act === 'pdf') exportPdf('download')
    else if (act === 'preview-pdf') exportPdf('preview')
    else if (act === 'print') printWithBrowser()
    else if (act === 'save-md') exportMd()
    else if (act === 'save-html') exportHtml()
    else if (act === 'copy-html') copyHtml()
    else if (act === 'panel') setPanel(!S.panelOpen)
    else if (act === 'open') pickFiles('.md,.markdown,.mdown,.txt,text/markdown,text/plain', true, importFiles)
    else if (act === 'new') {
      const d = newDoc('Untitled', '')
      S.docs.unshift(d); S.cur = d.id; loadDocIntoEditor(); persist(); TA().focus()
    } else if (act === 'duplicate') {
      const src = cur(); if (!src) return
      const d = Object.assign(newDoc(src.name + ' copy', src.text), { settings: Object.assign({}, src.settings), assets: Object.assign({}, src.assets) })
      S.docs.unshift(d); S.cur = d.id; loadDocIntoEditor(); persist(); toast('Duplicated')
    } else if (act === 'sample') {
      const d = newDoc('Feature tour', SAMPLE)
      S.docs.unshift(d); S.cur = d.id; loadDocIntoEditor(); persist()
    } else if (act === 'delete') {
      const d = cur(); if (!d) return
      if (!confirm(`Delete "${d.name}"? This can't be undone.`)) return
      S.docs = S.docs.filter(x => x.id !== d.id)
      if (!S.docs.length) S.docs.push(newDoc('Untitled', ''))
      S.cur = [...S.docs].sort((a, b) => b.updated - a.updated)[0].id
      loadDocIntoEditor(); persist(); toast('Deleted')
    } else if (act === 'reset-settings') {
      const doc = cur(); if (doc) { doc.settings = {}; syncSettingsUI(); schedulePersist(); render() }
    }
  })

  document.addEventListener('click', (e) => { if (!e.target.closest('#tab-md2pdf .mdp-menu-wrap')) closeMenus() })
  $('#mdp-name').addEventListener('input', (e) => {
    const d = cur(); if (!d) return
    d.name = e.target.value.trim() || 'Untitled'; d.updated = Date.now()
    schedulePersist(); renderChrome()
  })
  $('#mdp-fs').addEventListener('input', (e) => setSetting({ fontSize: +e.target.value }, 60))
  $('#mdp-lh').addEventListener('input', (e) => setSetting({ lineHeight: +e.target.value }, 60))
  $('#mdp-size').addEventListener('change', (e) => setSetting({ pageSize: e.target.value }, 'chrome'))
  $('#mdp-header').addEventListener('input', (e) => setSetting({ header: e.target.value }, 'chrome'))
  $('#mdp-footer').addEventListener('input', (e) => setSetting({ footer: e.target.value }, 'chrome'))
  $$('[data-opt]').forEach(c => c.addEventListener('change', () => setSetting({ [c.dataset.opt]: c.checked })))

  const ta = TA()
  ta.addEventListener('input', onInput)
  ta.addEventListener('keydown', handleKeys)
  ta.addEventListener('scroll', syncFromEditor, { passive: true })
  $('#mdp-preview').addEventListener('scroll', syncFromPreview, { passive: true })
  ta.addEventListener('paste', (e) => {
    const files = Array.from((e.clipboardData && e.clipboardData.files) || []).filter(f => /^image\//.test(f.type))
    if (files.length) { e.preventDefault(); files.forEach(addImageFile) }
  })
  const edit = $('.mdp-edit'), drop = $('#mdp-drop')
  let dragDepth = 0
  edit.addEventListener('dragenter', (e) => { if (e.dataTransfer && Array.from(e.dataTransfer.types).includes('Files')) { dragDepth++; drop.classList.add('show') } })
  edit.addEventListener('dragleave', () => { if (--dragDepth <= 0) { dragDepth = 0; drop.classList.remove('show') } })
  edit.addEventListener('dragover', (e) => { if (e.dataTransfer && Array.from(e.dataTransfer.types).includes('Files')) e.preventDefault() })
  edit.addEventListener('drop', (e) => {
    dragDepth = 0; drop.classList.remove('show')
    const files = Array.from((e.dataTransfer && e.dataTransfer.files) || [])
    if (!files.length) return
    e.preventDefault()
    importFiles(files)
  })

  // Drag the divider between editor and preview.
  const rz = $('#mdp-resizer'), work = $('#mdp-work')
  rz.addEventListener('pointerdown', (e) => {
    e.preventDefault(); rz.setPointerCapture(e.pointerId)
    const rect = work.getBoundingClientRect()
    const move = (ev) => {
      const side = S.panelOpen ? $('#mdp-side').getBoundingClientRect().width + 12 : 0
      const pct = Math.max(22, Math.min(78, ((ev.clientX - rect.left) / (rect.width - side)) * 100))
      work.style.setProperty('--mdp-split', pct + '%')
      applyZoom()
    }
    const up = () => { rz.removeEventListener('pointermove', move); rz.removeEventListener('pointerup', up) }
    rz.addEventListener('pointermove', move); rz.addEventListener('pointerup', up)
  })

  window.addEventListener('resize', fitHeight)
  // Ctrl+P exports a real PDF while this tool is open (instead of printing the Orbit dashboard).
  window.addEventListener('keydown', (e) => {
    const r = ROOT()
    if (!r || !r.classList.contains('active')) return
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === 'p') { e.preventDefault(); exportPdf('download') }
  }, true)
}

// Lets other tools (e.g. Meeting Notes) open a Markdown document here.
window.md2pdfOpen = function (name, text) {
  const d = newDoc(name, text)
  if (S.built) { S.docs.unshift(d); S.cur = d.id; persist(); loadDocIntoEditor() }
  else {
    let raw = null
    try { raw = JSON.parse(localStorage.getItem(STORE_KEY) || 'null') } catch (_) { }
    if (!raw || !Array.isArray(raw.docs)) raw = { docs: [] }
    raw.docs.unshift(d); raw.cur = d.id
    try { localStorage.setItem(STORE_KEY, JSON.stringify(raw)) } catch (_) { toast('Could not hand the document over (browser storage is full)') }
  }
  showTab('md2pdf')
}

window.loadMd2pdf = async function () {
  const root = ROOT()
  if (!root) return
  if (!S.built) {
    root.innerHTML = shell()
    S.built = true
    loadStore()
    bind()
    setView(S.view)
    setPanel(S.panelOpen, S.panel)
    refreshDocList(); syncSettingsUI()
    TA().value = cur().text
    $('#mdp-article').innerHTML = '<p style="color:#9ca3af">Loading the renderer</p>'
  }
  requestAnimationFrame(fitHeight)
  try {
    await ensureLibs()
  } catch (e) {
    $('#mdp-article').innerHTML = `<p style="color:#dc2626">Could not load the Markdown renderer: ${E(e.message)}</p>`
    return
  }
  render()
}

// ─────────────────────────── feature tour ───────────────────────────
const SAMPLE = `---
title: Markdown to PDF
subtitle: Write in Markdown, get a polished PDF
author: Orbit
date: today
---

# Markdown to PDF

Write on the left and the right side shows the page exactly as it will print. Press **Download PDF** (or Ctrl+P) and Orbit renders it with Chrome: real page numbers, a running header and footer, clickable links and a bookmark outline.

## Writing

You can use **bold**, _italic_, ~~strikethrough~~, \`inline code\`, [links](https://commonmark.org), emoji shortcodes :rocket: :sparkles: and footnotes.[^why]

- Lists continue when you press Enter
- Tab and Shift+Tab indent and outdent
- Paste or drop an image straight into the editor

### Task lists

- [x] Draft the outline
- [x] Add a diagram
- [ ] Export the PDF

### Tables

| Feature | Plain print dialog | Orbit |
| :--- | :---: | :---: |
| Page numbers | Manual | Automatic |
| Bookmarks from headings | No | Yes |
| Maths and diagrams | Partial | Yes |

## Code

\`\`\`python
def greet(name: str) -> str:
    """Say hello."""
    return f"Hello, {name}!"
\`\`\`

## Maths

Inline maths like $E = mc^2$ sits in the sentence. Display maths gets its own line:

$$
\\int_0^\\infty e^{-x^2}\\,dx = \\frac{\\sqrt{\\pi}}{2}
$$

## Diagrams

\`\`\`mermaid
flowchart LR
  A[Write Markdown] --> B[Live preview]
  B --> C{Looks right?}
  C -- Yes --> D[Download PDF]
  C -- No --> A
\`\`\`

## Callouts

> [!TIP]
> Put \`<!-- pagebreak -->\` on its own line to start a new page.

> [!WARNING]
> Images you paste are stored with the document in this browser. Save as .md to keep a portable copy.

<!-- pagebreak -->

## Page setup

Open the panel on the right to choose a theme, page size, orientation and margins. The header and footer accept \`{title}\`, \`{author}\`, \`{date}\`, \`{page}\` and \`{pages}\`, split into left | centre | right.

The block at the top of this file (between the \`---\` lines) is front matter. It sets the title, subtitle, author and date used on the cover page and in the header and footer.

[^why]: Footnotes are collected at the end of the document and link both ways.
`
})()
