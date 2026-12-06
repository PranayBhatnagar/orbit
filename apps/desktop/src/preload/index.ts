import { contextBridge, ipcRenderer } from 'electron'

contextBridge.exposeInMainWorld('notifi', {
  onNotification: (callback: (payload: unknown) => void): void => {
    ipcRenderer.on('notification:push', (_event, payload) => callback(payload))
  },
  // Called by the renderer when the cursor enters/leaves the banner.
  // true  → window is click-through (default state)
  // false → window captures mouse events (hover state)
  setIgnoreMouseEvents: (ignore: boolean): void => {
    ipcRenderer.send('set-ignore-mouse-events', ignore)
  }
})
