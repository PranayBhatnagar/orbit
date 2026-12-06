import { BrowserWindow, ipcMain } from 'electron'
import { join } from 'path'
import { is } from '@electron-toolkit/utils'

const API_BASE = 'http://localhost:8765'
// Matches radar.html's SIZES.ambient — the state the window always boots
// into before its first poll resolves the real state.
const AMBIENT_WIDTH = 92
const AMBIENT_HEIGHT = 32
const SAVE_DEBOUNCE_MS = 500

interface RadarSettings {
  pos_x: number
  pos_y: number
}

async function loadSettings(): Promise<RadarSettings> {
  try {
    const res = await fetch(`${API_BASE}/tasks/radar/settings`)
    if (res.ok) return await res.json()
  } catch {
    // Backend not up yet (e.g. still starting) — fall back to defaults.
  }
  return { pos_x: 40, pos_y: 40 }
}

function saveSettings(fields: Partial<RadarSettings>): void {
  fetch(`${API_BASE}/tasks/radar/settings`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(fields)
  }).catch(() => {})
}

export async function createTaskRadar(): Promise<BrowserWindow> {
  const settings = await loadSettings()

  const win = new BrowserWindow({
    x: settings.pos_x,
    y: settings.pos_y,
    width: AMBIENT_WIDTH,
    height: AMBIENT_HEIGHT,
    frame: false,
    transparent: true,
    backgroundColor: '#00000000',
    alwaysOnTop: true,
    // Visible in the taskbar/dock as its own window — it's meant to be
    // reachable like any other Orbit surface, not hidden background chrome.
    skipTaskbar: false,
    resizable: false,
    hasShadow: false,
    show: false,
    webPreferences: {
      preload: join(__dirname, '../preload/radar.js'),
      sandbox: false
    }
  })

  win.setAlwaysOnTop(true, 'pop-up-menu')

  if (is.dev && process.env['ELECTRON_RENDERER_URL']) {
    win.loadURL(`${process.env['ELECTRON_RENDERER_URL']}/radar.html`)
  } else {
    win.loadFile(join(__dirname, '../renderer/radar.html'))
  }

  win.webContents.on('did-finish-load', () => win.show())

  // Debounce position saves — 'moved' fires continuously while dragging.
  let saveTimer: ReturnType<typeof setTimeout> | null = null
  const schedulePositionSave = (): void => {
    if (saveTimer) clearTimeout(saveTimer)
    saveTimer = setTimeout(() => {
      const [pos_x, pos_y] = win.getPosition()
      saveSettings({ pos_x, pos_y })
    }, SAVE_DEBOUNCE_MS)
  }
  win.on('moved', schedulePositionSave)

  // Linux/X11 drags via `-webkit-app-region: drag` are often handled by the
  // window manager directly and don't reliably emit Electron's 'moved'
  // event, so the position can silently drift without ever being persisted.
  // A cheap periodic reconciliation catches that regardless of platform.
  let lastKnownPos = win.getPosition()
  const posPoll = setInterval(() => {
    if (win.isDestroyed()) { clearInterval(posPoll); return }
    const pos = win.getPosition()
    if (pos[0] !== lastKnownPos[0] || pos[1] !== lastKnownPos[1]) {
      lastKnownPos = pos
      schedulePositionSave()
    }
  }, 2000)
  win.on('closed', () => clearInterval(posPoll))

  // The window has fixed bounds; CSS alone can't grow/shrink it, so the
  // ambient/list/alert/focus states (radar.html) ask main to resize the
  // real frame via the radar preload bridge. Animated (see animateResize)
  // rather than a single setSize() so growing and shrinking both read as a
  // smooth glide instead of an abrupt jump.
  let resizeAnimation: ReturnType<typeof setInterval> | null = null
  const RESIZE_DURATION_MS = 220
  const easeOutCubic = (t: number): number => 1 - Math.pow(1 - t, 3)

  function animateResize(targetWidth: number, targetHeight: number): void {
    if (resizeAnimation) {
      clearInterval(resizeAnimation)
      resizeAnimation = null
    }
    const [startWidth, startHeight] = win.getSize()
    if (startWidth === targetWidth && startHeight === targetHeight) return

    // On Linux, a `resizable: false` window's fixed-size hint can cause the
    // window manager to silently ignore setSize() — especially shrinking —
    // once the window isn't focused. Toggling resizable for the duration of
    // the animation forces the size hint to be recomputed each frame instead
    // of enforcing the old one.
    win.setResizable(true)
    const startTime = Date.now()

    const tick = (): void => {
      const t = Math.min(1, (Date.now() - startTime) / RESIZE_DURATION_MS)
      const e = easeOutCubic(t)
      win.setSize(
        Math.round(startWidth + (targetWidth - startWidth) * e),
        Math.round(startHeight + (targetHeight - startHeight) * e)
      )
      if (t >= 1) {
        if (resizeAnimation) clearInterval(resizeAnimation)
        resizeAnimation = null
        win.setResizable(false)
      }
    }
    resizeAnimation = setInterval(tick, 1000 / 60)
    tick()
  }
  win.on('closed', () => { if (resizeAnimation) clearInterval(resizeAnimation) })

  ipcMain.on('radar:resize', (event, { width, height }: { width: number; height: number }) => {
    if (BrowserWindow.fromWebContents(event.sender) === win) {
      animateResize(width, height)
    }
  })

  // Live user resize (drag grip in radar.html): set the size directly, no
  // easing, so the window tracks the pointer. resizable is toggled because the
  // window is otherwise fixed-size (see animateResize).
  ipcMain.on('radar:set-size', (event, { width, height }: { width: number; height: number }) => {
    if (BrowserWindow.fromWebContents(event.sender) !== win) return
    if (resizeAnimation) { clearInterval(resizeAnimation); resizeAnimation = null }
    win.setResizable(true)
    win.setSize(Math.round(width), Math.round(height))
    win.setResizable(false)
  })

  // DOM mouseleave alone isn't a reliable "user moved on" signal on every
  // Linux window manager (the app-region:drag handle in particular can
  // interfere with normal mouse-event delivery). A window-manager-level
  // blur — the user clicked another window — always fires regardless, so
  // radar.html uses it as the robust trigger to collapse back to ambient.
  win.on('blur', () => {
    win.webContents.send('radar:blur')
  })

  return win
}
