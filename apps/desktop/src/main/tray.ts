import { BrowserWindow, Menu, MenuItem, Tray, app } from 'electron'
import { join } from 'path'
import { showDashboardWindow } from './dashboard-window'

const API_BASE = 'http://localhost:8765'

function apiPost(path: string): void {
  // Fire-and-forget — tray actions don't need a response
  import('http').then(({ request }) => {
    const url = new URL(API_BASE + path)
    const req = request({ hostname: url.hostname, port: Number(url.port), path: url.pathname, method: 'POST' })
    req.on('error', () => {})
    req.end()
  })
}

export function createTray(win: BrowserWindow): Tray {
  const iconPath = join(__dirname, '../../resources/tray-icon.png')
  const tray = new Tray(iconPath)

  const buildMenu = () =>
    Menu.buildFromTemplate([
      { label: 'Orbit', enabled: false },
      { type: 'separator' },
      {
        label: 'Open Dashboard',
        click: () => showDashboardWindow(),
      },
      { type: 'separator' },
      {
        label: 'Focus Mode',
        submenu: [
          { label: 'Start 25m Pomodoro',  click: () => apiPost('/focus/start') },
          { label: 'Start 50m Deep Work', click: () => {
            import('http').then(({ request }) => {
              const req = request({ hostname: '127.0.0.1', port: 8765, path: '/focus/start', method: 'POST',
                headers: { 'Content-Type': 'application/json', 'Content-Length': 30 } })
              req.on('error', () => {})
              req.write(JSON.stringify({ duration_min: 50, break_min: 10 }))
              req.end()
            })
          }},
          { type: 'separator' },
          { label: 'Stop Focus', click: () => apiPost('/focus/stop') },
        ],
      },
      {
        label: 'Git Status',
        click: () => showDashboardWindow('git'),
      },
      { type: 'separator' },
      { label: 'Quit', click: () => app.exit(0) },
    ])

  tray.setContextMenu(buildMenu())
  tray.setToolTip('Orbit')

  // Rebuild menu on double-click (refreshes focus state label if we add dynamic items later)
  tray.on('double-click', () => showDashboardWindow())

  return tray
}
