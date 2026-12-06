import { BrowserWindow, ipcMain, screen } from 'electron'
import { join } from 'path'
import { is } from '@electron-toolkit/utils'

const WIDTH = 380
const HEIGHT = 460

let win: BrowserWindow | null = null
let listenersBound = false

function bindListenersOnce(onTaskCreated: () => void): void {
  if (listenersBound) return
  listenersBound = true
  ipcMain.on('capture:close', () => win?.close())
  ipcMain.on('capture:taskCreated', () => onTaskCreated())
}

/** Toggles the capture popup: creates it centered on the primary display the
 * first time, closes it if it's already open (so the shortcut acts as a
 * show/hide toggle rather than stacking windows). */
export function toggleCaptureWindow(onTaskCreated: () => void): void {
  bindListenersOnce(onTaskCreated)

  if (win && !win.isDestroyed()) {
    win.close()
    return
  }

  const { width: screenWidth, height: screenHeight } = screen.getPrimaryDisplay().workAreaSize

  win = new BrowserWindow({
    width: WIDTH,
    height: HEIGHT,
    x: Math.round((screenWidth - WIDTH) / 2),
    y: Math.round(screenHeight / 3),
    frame: false,
    transparent: true,
    alwaysOnTop: true,
    skipTaskbar: true,
    resizable: false,
    hasShadow: false,
    show: false,
    webPreferences: {
      preload: join(__dirname, '../preload/capture.js'),
      sandbox: false
    }
  })

  if (is.dev && process.env['ELECTRON_RENDERER_URL']) {
    win.loadURL(`${process.env['ELECTRON_RENDERER_URL']}/capture.html`)
  } else {
    win.loadFile(join(__dirname, '../renderer/capture.html'))
  }

  win.once('ready-to-show', () => {
    win?.show()
    win?.focus()
  })

  // Closing focus (Alt-Tab away, click outside) should dismiss the popup
  // like a spotlight-style launcher, not leave it stranded off-screen.
  win.on('blur', () => win?.close())

  win.on('closed', () => {
    win = null
  })
}
