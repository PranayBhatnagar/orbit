import { BrowserWindow, screen } from 'electron'
import { join } from 'path'
import { is } from '@electron-toolkit/utils'

export function createNotificationWindow(): BrowserWindow {
  // Full-screen width so the banner can animate in from left and out to right
  // entirely within the window bounds without clipping.
  const { width: screenWidth } = screen.getPrimaryDisplay().workAreaSize

  const win = new BrowserWindow({
    width: screenWidth,
    height: 420,   // room for the plane (~172px) + the unfurled banner below it
    x: 0,
    y: 14,         // 14px from top of work area
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    skipTaskbar: true,
    resizable: false,
    movable: false,
    focusable: false,
    hasShadow: false,  // we render our own shadow inside the window
    show: false,
    webPreferences: {
      preload: join(__dirname, '../preload/index.js'),
      sandbox: false
    }
  })

  // Entire window is click-through by default.
  // The renderer disables this only while the cursor is over the banner.
  win.setIgnoreMouseEvents(true, { forward: true })

  // Keep on top above full-screen apps where possible (macOS/Windows).
  // 'screen-saver' level on macOS places it above everything including Spotlight.
  if (process.platform === 'darwin') {
    win.setAlwaysOnTop(true, 'screen-saver')
  } else {
    win.setAlwaysOnTop(true, 'pop-up-menu')
  }

  if (is.dev && process.env['ELECTRON_RENDERER_URL']) {
    win.loadURL(process.env['ELECTRON_RENDERER_URL'])
  } else {
    win.loadFile(join(__dirname, '../renderer/index.html'))
  }

  win.webContents.on('did-finish-load', () => win.show())

  return win
}
