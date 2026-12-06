/* Orbit voice typing: a mic button for the AI text boxes. Whatever you say is typed into the box.
 *
 *   Voice.attach(inputElement)                    // button next to the box (flex rows)
 *   Voice.attach(inputElement, { overlay: true }) // button inside the box, at its right edge
 *
 * Engines, chosen automatically:
 *   1. The browser's own speech recognition (webkitSpeechRecognition), used in Chrome. Words appear as you speak.
 *   2. Everywhere else, including the Orbit desktop app: Electron ships the API but no speech service behind it
 *      (recognition always fails with a "network" error), so the mic records and Orbit's own backend transcribes it
 *      with the Vertex AI model (POST /voice/transcribe). The recording stops by itself after you pause.
 */
(function () {
  if (window.Voice) return
  const BASE = (document.currentScript && document.currentScript.src) ? new URL(document.currentScript.src).origin : 'http://localhost:8765'
  const isElectron = /Electron\//.test(navigator.userAgent)
  const Rec = window.SpeechRecognition || window.webkitSpeechRecognition
  const canRecord = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder)
  let webkitBroken = false                       // set after a "network" error: this browser's speech service is unreachable
  const useWebkit = () => !!Rec && !isElectron && !webkitBroken
  const supported = () => useWebkit() || canRecord

  const MIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="3" width="6" height="12" rx="3"/><path d="M5 11a7 7 0 0 0 14 0"/><line x1="12" y1="18" x2="12" y2="21"/></svg>'
  const STOP = '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="7" y="7" width="10" height="10" rx="2"/></svg>'

  const css = document.createElement('style')
  css.textContent = `
  .vi-mic{flex:none;position:relative;width:34px;height:34px;padding:0;border-radius:50%;display:inline-grid;place-items:center;cursor:pointer;
    color:rgba(237,237,242,.72);background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.14);transition:background .15s,color .15s,border-color .15s}
  .vi-mic:hover{color:#fff;border-color:rgba(255,255,255,.3)}
  .vi-mic svg{width:16px;height:16px;pointer-events:none}
  .vi-mic.vi-overlay{position:absolute;right:40px;top:50%;margin-top:-14px;width:28px;height:28px;z-index:3}
  .vi-mic.vi-overlay svg{width:14px;height:14px}
  .vi-mic.listening{color:#fff;background:#ef4444;border-color:#ef4444;animation:vi-pulse 1.3s ease-in-out infinite}
  .vi-mic.busy{cursor:progress;color:transparent}
  .vi-mic.busy::after{content:"";position:absolute;width:14px;height:14px;border-radius:50%;border:2px solid rgba(255,255,255,.3);border-top-color:#fff;animation:vi-spin .7s linear infinite}
  @keyframes vi-pulse{0%,100%{box-shadow:0 0 0 0 rgba(239,68,68,.5)}50%{box-shadow:0 0 0 7px rgba(239,68,68,0)}}
  @keyframes vi-spin{to{transform:rotate(360deg)}}
  .vi-tip{position:absolute;z-index:50;bottom:calc(100% + 9px);right:0;width:max-content;max-width:260px;padding:7px 11px;border-radius:9px;font:500 12px/1.4 system-ui,sans-serif;
    color:#ededf2;background:rgba(18,18,24,.96);border:1px solid rgba(255,255,255,.14);box-shadow:0 8px 24px rgba(0,0,0,.45);pointer-events:none;text-align:left;text-shadow:none}
  @media (prefers-reduced-motion:reduce){.vi-mic.listening,.vi-mic.busy::after{animation:none}}`
  document.head.appendChild(css)

  let active = null                               // only one box listens at a time

  function tip(ctx, text) {
    ctx.btn.querySelector('.vi-tip')?.remove()      // (the bubble sits beside the icon span, so state changes never wipe it)
    const t = document.createElement('div'); t.className = 'vi-tip'; t.setAttribute('role', 'status'); t.textContent = text
    ctx.btn.appendChild(t); clearTimeout(ctx.tipTimer); ctx.tipTimer = setTimeout(() => t.remove(), 4500)
  }
  function setState(ctx, state) {
    ctx.state = state
    ctx.btn.classList.toggle('listening', state === 'listening')
    ctx.btn.classList.toggle('busy', state === 'busy')
    ctx.ico.innerHTML = state === 'listening' ? STOP : MIC
    ctx.btn.setAttribute('aria-pressed', String(state === 'listening'))
    ctx.btn.title = state === 'listening' ? 'Stop' : state === 'busy' ? 'Transcribing...' : 'Speak to type'
    ctx.btn.setAttribute('aria-label', ctx.btn.title)
    if (state === 'listening') { if (ctx.placeholder == null) ctx.placeholder = ctx.input.placeholder; ctx.input.placeholder = 'Listening... speak now' }
    else if (ctx.placeholder != null) { ctx.input.placeholder = ctx.placeholder; ctx.placeholder = null }
  }
  // what the person said goes after whatever was already in the box
  function write(ctx, text) {
    const base = ctx.base.replace(/\s+$/, '')
    ctx.input.value = text ? (base ? base + ' ' : '') + text.trim() : ctx.base
    ctx.input.dispatchEvent(new Event('input', { bubbles: true }))
  }
  function finish(ctx) {
    setState(ctx, 'idle'); if (active === ctx) active = null
    ctx.input.focus(); const n = ctx.input.value.length; try { ctx.input.setSelectionRange(n, n) } catch (e) { /* not a text input */ }
  }
  function explain(ctx, err) {
    const name = (err && (err.error || err.name)) || ''
    const msg = {
      'not-allowed': 'Microphone access is blocked. Allow it in your system or browser settings.',
      'service-not-allowed': 'Microphone access is blocked. Allow it in your system or browser settings.',
      NotAllowedError: 'Microphone access is blocked. Allow it in your system or browser settings.',
      'audio-capture': 'No microphone was found.', NotFoundError: 'No microphone was found.',
      'no-speech': "I didn't hear anything. Try again.",
      aborted: '',
    }[name]
    tip(ctx, msg === undefined ? 'Voice typing hit a problem. Please try again.' : msg)
  }

  // ── engine 1: the browser's speech recognition ──
  function startWebkit(ctx) {
    const r = new Rec(); ctx.engine = r
    r.lang = navigator.language || 'en-US'; r.continuous = true; r.interimResults = true
    let failed = false
    r.onresult = (e) => { let t = ''; for (let i = 0; i < e.results.length; i++) t += e.results[i][0].transcript; write(ctx, t) }
    r.onerror = (e) => {
      failed = true
      if (e.error === 'network' && canRecord) {   // this browser has no usable speech service: use Orbit's AI voice instead
        webkitBroken = true
        tip(ctx, "The browser's speech service is unreachable. Switching to Orbit's AI voice: speak now.")
        ctx.switchTo = true
      } else explain(ctx, e)
    }
    r.onend = () => {
      ctx.engine = null
      if (ctx.switchTo) { ctx.switchTo = false; ctx.base = ctx.input.value; startRecord(ctx); return }
      finish(ctx)
    }
    setState(ctx, 'listening')
    try { r.start() } catch (e) { explain(ctx, e); finish(ctx) }
  }

  // ── engine 2: record, then Orbit's backend transcribes ──
  async function startRecord(ctx) {
    let stream
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, channelCount: 1 } }) }
    catch (e) { explain(ctx, e); finish(ctx); return }
    if (active !== ctx) { stream.getTracks().forEach(t => t.stop()); return }       // cancelled while the permission prompt was open
    const mimeType = ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/mp4'].find(t => MediaRecorder.isTypeSupported(t))
    const rec = new MediaRecorder(stream, mimeType ? { mimeType } : undefined)
    const chunks = []; let heard = false, reason = 'manual'
    rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data) }

    // stop by itself after a pause (like the browser engine does), or give up if nothing is said
    const AC = window.AudioContext || window.webkitAudioContext
    const ac = AC ? new AC() : null
    let timer = null
    const stop = (why) => { if (rec.state !== 'inactive') { reason = why; rec.stop() } }
    if (ac) {
      const an = ac.createAnalyser(); an.fftSize = 1024; ac.createMediaStreamSource(stream).connect(an)
      const buf = new Uint8Array(an.fftSize); const t0 = performance.now(); let lastVoice = t0
      timer = setInterval(() => {
        an.getByteTimeDomainData(buf); let sum = 0
        for (let i = 0; i < buf.length; i++) { const d = (buf[i] - 128) / 128; sum += d * d }
        const now = performance.now()
        if (Math.sqrt(sum / buf.length) > 0.025) { heard = true; lastVoice = now }
        if (heard && now - lastVoice > 1800) stop('pause')
        else if (!heard && now - t0 > 9000) stop('silence')
        else if (now - t0 > 60000) stop('limit')
      }, 120)
    }
    ctx.engine = { stop: () => stop('manual') }

    rec.onstop = async () => {
      clearInterval(timer); stream.getTracks().forEach(t => t.stop()); if (ac) ac.close().catch(() => {})
      ctx.engine = null
      if (reason === 'silence') { tip(ctx, "I didn't hear anything. Try again."); finish(ctx); return }
      if (reason === 'cancel') { finish(ctx); return }
      const blob = new Blob(chunks, { type: rec.mimeType || 'audio/webm' })
      if (blob.size < 700) { tip(ctx, "I didn't hear anything. Try again."); finish(ctx); return }
      setState(ctx, 'busy')
      try {
        const res = await fetch(`${BASE}/voice/transcribe?lang=${encodeURIComponent(navigator.language || '')}`, { method: 'POST', headers: { 'Content-Type': blob.type }, body: blob })
        const data = await res.json().catch(() => ({}))
        if (!res.ok) throw new Error(data.detail || 'Could not transcribe that.')
        if (data.text) write(ctx, data.text); else tip(ctx, "I couldn't make out any words. Try again.")
      } catch (e) { tip(ctx, e.message || 'Voice typing is unavailable right now.') }
      finish(ctx)
    }
    rec.start(250)
    setState(ctx, 'listening')
    ctx.cancel = () => stop('cancel')
  }

  function toggle(ctx) {
    if (ctx.state === 'busy') return
    if (ctx.state === 'listening') {                          // second press: stop and use what was heard
      if (ctx.engine && ctx.engine.stop) ctx.engine.stop()
      return
    }
    if (active && active !== ctx) { if (active.engine && active.engine.stop) active.engine.stop(); else if (active.cancel) active.cancel() }
    active = ctx; ctx.base = ctx.input.value
    if (useWebkit()) startWebkit(ctx); else if (canRecord) { setState(ctx, 'listening'); startRecord(ctx) }
    else { tip(ctx, 'Voice typing is not supported here.'); active = null }
  }

  function attach(input, opts) {
    if (!input || input.dataset.voice || !supported()) return null
    input.dataset.voice = '1'
    const btn = document.createElement('button')
    btn.type = 'button'; btn.className = 'vi-mic' + (opts && opts.overlay ? ' vi-overlay' : '')
    const ico = document.createElement('span'); ico.style.display = 'grid'; btn.appendChild(ico)
    const ctx = { input, btn, ico, state: 'idle', base: '' }
    setState(ctx, 'idle')
    btn.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); toggle(ctx) })
    input.insertAdjacentElement('afterend', btn)
    if (opts && opts.overlay) input.style.paddingRight = '72px'
    return ctx
  }

  // never leave the microphone open when the window goes away
  const stopAll = () => { if (active && active.state === 'listening') { if (active.cancel) active.cancel(); else if (active.engine && active.engine.stop) active.engine.stop() } }
  window.addEventListener('pagehide', stopAll)
  document.addEventListener('visibilitychange', () => { if (document.hidden) stopAll() })

  window.Voice = { attach, supported }
})()
