import { BrowserWindow, shell } from 'electron'
import { join } from 'path'

// The dashboard is the FastAPI-served control panel (apps/backend/ui.html).
// This window owns it inside Orbit's own Chromium instance instead of
// handing off to the user's system browser (shell.openExternal) — Orbit
// should feel like one application, not a tray icon plus a browser tab.
const DASHBOARD_URL = 'http://localhost:8765/ui'
const LOAD_RETRY_MS = 600
const MAX_LOAD_RETRIES = 30 // ~18s — covers the backend's systemd startup window

let win: BrowserWindow | null = null

function loadDashboard(target: BrowserWindow, retriesLeft = MAX_LOAD_RETRIES): void {
  target.loadURL(DASHBOARD_URL).catch(() => {
    // Backend may still be starting (systemd unit on boot, first run). Retry
    // quietly instead of leaving Chromium's default "can't reach this page".
    if (!target.isDestroyed() && retriesLeft > 0) {
      setTimeout(() => loadDashboard(target, retriesLeft - 1), LOAD_RETRY_MS)
    }
  })
}

/** Creates the dashboard window on first call; on every later call just
 * shows/focuses the existing one (and optionally jumps to a tab) so the
 * pinned launcher, the tray, and the dock icon all converge on one window
 * instead of stacking duplicates. */
export function showDashboardWindow(tab?: string): BrowserWindow {
  if (win && !win.isDestroyed()) {
    if (win.isMinimized()) win.restore()
    win.show()
    win.focus()
    if (tab) win.webContents.executeJavaScript(`window.showTab && showTab('${tab}')`).catch(() => {})
    return win
  }

  win = new BrowserWindow({
    width: 1360,
    height: 860,
    minWidth: 980,
    minHeight: 620,
    title: 'Orbit',
    backgroundColor: '#070709',
    show: false,
    icon: join(__dirname, '../../resources/icon-512.png'),
    webPreferences: {
      sandbox: false
    }
  })

  win.once('ready-to-show', () => {
    win?.show()
    if (tab) win?.webContents.executeJavaScript(`window.showTab && showTab('${tab}')`).catch(() => {})
  })

  // Any link the dashboard opens in a "new tab" (target=_blank, window.open)
  // goes to the user's real browser — Orbit never spawns a second in-app
  // browser window of its own.
  win.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url)
    return { action: 'deny' }
  })

  // Closing the window minimizes Orbit back to the tray (it keeps running —
  // reminders, focus timers, the notification overlay — exactly like
  // clicking the notification banner away doesn't stop the app). Only
  // Tray → Quit actually exits.
  win.on('close', (e) => {
    e.preventDefault()
    win?.hide()
  })

  loadDashboard(win)

  return win
}

export function getDashboardWindow(): BrowserWindow | null {
  return win
}
