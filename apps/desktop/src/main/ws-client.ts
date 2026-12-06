import { BrowserWindow } from 'electron'
import WebSocket from 'ws'

const BACKEND_WS_URL = 'ws://localhost:8765/ws'
const RECONNECT_DELAY_MS = 3000

// Maintains a persistent WebSocket connection to the FastAPI backend.
// Incoming notification payloads are forwarded to the renderer via IPC.
export function startWsClient(win: BrowserWindow): void {
  function connect(): void {
    const ws = new WebSocket(BACKEND_WS_URL)

    ws.on('message', (data) => {
      try {
        const notification = JSON.parse(data.toString())
        win.webContents.send('notification:push', notification)
      } catch {
        // malformed payload — ignore
      }
    })

    ws.on('close', () => {
      setTimeout(connect, RECONNECT_DELAY_MS)
    })

    ws.on('error', () => {
      // error fires before close; close handler handles reconnect
    })
  }

  connect()
}
