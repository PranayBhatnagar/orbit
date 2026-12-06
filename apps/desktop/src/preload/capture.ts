import { contextBridge, ipcRenderer } from 'electron'

contextBridge.exposeInMainWorld('captureBridge', {
  close: (): void => {
    ipcRenderer.send('capture:close')
  },
  // Tells main a task was just created so it can nudge the radar to refresh
  // immediately instead of waiting out its poll interval.
  taskCreated: (): void => {
    ipcRenderer.send('capture:taskCreated')
  }
})
