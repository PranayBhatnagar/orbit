import { BrowserWindow } from 'electron'

// Hosts the Desktop Player's video. mpv (spawned and fully owned by the
// Python backend — see services/player_service.py) renders directly into
// this window via --wid instead of creating its own top-level X11 window.
// Because this is a plain Electron BrowserWindow, it shares this app's
// WM_CLASS with the dashboard/notification/radar windows: one taskbar/dock
// icon, several windows — instead of a second, unbranded "mpv" entry.
const API_BASE = 'http://localhost:8765'
const POLL_MS = 2000

interface PlayerStatus {
  running: boolean
  settings: {
    width: number
    height: number
    pos_x: number
    pos_y: number
    on_top: boolean
    enabled: boolean
  }
}

let win: BrowserWindow | null = null
let attachedWid: number | null = null
let lastBounds: { width: number; height: number; x: number; y: number } | null = null
let lastOnTop: boolean | null = null

async function postHostWindow(wid: number | null): Promise<void> {
  try {
    await fetch(`${API_BASE}/player/host-window`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ wid })
    })
  } catch {
    // Backend not up yet — the next poll tick (or its own auto-start) will
    // pick up mpv without embedding until we successfully attach.
  }
}

function attach(target: BrowserWindow): void {
  // getNativeWindowHandle() returns the platform window handle; on Linux
  // it's the X11 Window (XID) as a little-endian uint32.
  const wid = target.getNativeWindowHandle().readUInt32LE(0)
  attachedWid = wid
  postHostWindow(wid)
}

async function poll(): Promise<void> {
  if (!win || win.isDestroyed()) return
  let status: PlayerStatus
  try {
    const res = await fetch(`${API_BASE}/player/status`)
    if (!res.ok) return
    status = await res.json()
  } catch {
    return
  }

  const { settings, running } = status

  if (running && !win.isVisible()) win.showInactive()
  if (!running && win.isVisible()) win.hide()

  const bounds = { width: settings.width, height: settings.height, x: settings.pos_x, y: settings.pos_y }
  const changed =
    !lastBounds ||
    lastBounds.width !== bounds.width ||
    lastBounds.height !== bounds.height ||
    lastBounds.x !== bounds.x ||
    lastBounds.y !== bounds.y
  if (changed) {
    win.setBounds(bounds)
    lastBounds = bounds
  }

  // Only touch always-on-top when the setting actually changes. Re-applying
  // the same value every poll tick — even `false` — was the bug: on
  // Linux/Mutter, calling setAlwaysOnTop() re-inserts the window into its
  // stacking layer as a side effect, which put it back on top every ~2s
  // (this poll interval) regardless of whether it was pinned. That's why it
  // kept "coming back" a few seconds after being clicked away, even unpinned.
  if (lastOnTop === null || lastOnTop !== settings.on_top) {
    win.setAlwaysOnTop(settings.on_top, 'pop-up-menu')
    lastOnTop = settings.on_top
  }
}

export function createPlayerHostWindow(): BrowserWindow {
  win = new BrowserWindow({
    width: 360,
    height: 203,
    frame: false,
    resizable: false,
    hasShadow: false,
    backgroundColor: '#000000',
    show: false,
    skipTaskbar: false,
    webPreferences: { sandbox: false }
  })

  win.loadURL(
    'data:text/html,' +
      encodeURIComponent('<title>Orbit Desktop Player</title><body style="margin:0;background:#000"></body>')
  )

  win.once('ready-to-show', () => {
    if (!win) return
    win.showInactive()
    // A brief delay ensures the window is actually mapped on screen before
    // mpv tries to reparent into it — attaching to an unmapped X11 window
    // is unreliable.
    setTimeout(() => win && attach(win), 150)
    poll()
  })

  const pollTimer = setInterval(poll, POLL_MS)
  win.on('closed', () => clearInterval(pollTimer))

  return win
}

/** Best-effort: tell the backend to fall back to a standalone mpv window
 * before Orbit exits, so a systemd-managed backend that outlives this
 * Electron process doesn't keep pointing mpv at a window that's about to
 * be destroyed. */
export function detachPlayerHostWindow(): void {
  if (attachedWid === null) return
  postHostWindow(null)
}
