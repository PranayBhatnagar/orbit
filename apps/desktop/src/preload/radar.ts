import { contextBridge, ipcRenderer } from 'electron'

contextBridge.exposeInMainWorld('radarBridge', {
  // Requests the main process resize the (fixed-bounds) radar window —
  // CSS alone can't grow/shrink an Electron BrowserWindow's actual frame.
  resize: (width: number, height: number): void => {
    ipcRenderer.send('radar:resize', { width, height })
  },
  // Immediate (un-animated) size, used while the user drags the resize grip.
  setSize: (width: number, height: number): void => {
    ipcRenderer.send('radar:set-size', { width, height })
  },
  // Fired by the capture window (via main) right after a task is created,
  // so the radar updates immediately instead of waiting out its poll.
  onRefresh: (callback: () => void): void => {
    ipcRenderer.on('tasks:refresh', () => callback())
  },
  // Fired when the radar window loses OS focus (the user clicked elsewhere).
  // More reliable than DOM mouseleave alone for collapsing the hover-expanded
  // list state, since a window-manager-level focus change always fires this
  // regardless of exact cursor path.
  onBlur: (callback: () => void): void => {
    ipcRenderer.on('radar:blur', () => callback())
  }
})
