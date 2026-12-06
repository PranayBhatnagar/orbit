import { app, BrowserWindow, globalShortcut, ipcMain } from 'electron'
import { createNotificationWindow } from './window'
import { createTray } from './tray'
import { startWsClient } from './ws-client'
import { createTaskRadar } from './radar-window'
import { toggleCaptureWindow } from './capture-window'
import { showDashboardWindow } from './dashboard-window'
import { createPlayerHostWindow, detachPlayerHostWindow } from './player-window'

// Picks an ARGB-capable X11 visual for transparent windows up front, instead
// of Chromium falling back to one it has to reconfigure at resize time —
// that fallback-then-reconfigure is what shows as a brief opaque black frame
// when a transparent, frameless window (e.g. the task radar) is resized.
app.commandLine.appendSwitch('enable-transparent-visuals')

// Orbit runs one instance. Without this, launching the pinned/dock icon
// while Orbit is already running (tray-only, no visible window) silently
// spawns a second background process instead of surfacing the app — this
// is what made the pinned icon look like it "did nothing". The second
// launch now just focuses the dashboard on the instance already running.
const gotSingleInstanceLock = app.requestSingleInstanceLock()
if (!gotSingleInstanceLock) {
  app.quit()
} else {
  app.on('second-instance', () => {
    showDashboardWindow()
  })

  let mainWindow: BrowserWindow | null = null

  app.whenReady().then(async () => {
    mainWindow = createNotificationWindow()
    createTray(mainWindow)
    startWsClient(mainWindow)
    const radarWindow = await createTaskRadar()
    createPlayerHostWindow()

    // Ctrl/Cmd+Space is commonly bound to IBus input-method switching on
    // Linux/GNOME — Shift avoids that collision.
    globalShortcut.register('CommandOrControl+Shift+Space', () => {
      toggleCaptureWindow(() => {
        if (!radarWindow.isDestroyed()) radarWindow.webContents.send('tasks:refresh')
      })
    })

    // First launch (or the pinned icon on a platform with no tray, e.g. a
    // fresh dock click) — show the dashboard right away instead of leaving
    // the user with nothing but a tray icon.
    showDashboardWindow()
  })

  // macOS: clicking the dock icon after all windows are hidden/closed.
  app.on('activate', () => {
    showDashboardWindow()
  })

  // The renderer sends this when the mouse enters or leaves the banner.
  // Toggling setIgnoreMouseEvents lets clicks pass through the transparent
  // overlay everywhere except directly over the notification banner.
  ipcMain.on('set-ignore-mouse-events', (_event, ignore: boolean) => {
    mainWindow?.setIgnoreMouseEvents(ignore, { forward: true })
  })

  app.on('window-all-closed', (e) => e.preventDefault())
  app.on('will-quit', () => globalShortcut.unregisterAll())
  // Best-effort: if the backend outlives this process (it's normally a
  // systemd --user service, independent of Orbit's Electron shell), tell it
  // to fall back to a standalone mpv window instead of pointing at one
  // that's about to be destroyed. Not reached by Tray → Quit's immediate
  // app.exit(0) — that case just self-heals on Orbit's next launch.
  app.on('before-quit', () => detachPlayerHostWindow())
}
