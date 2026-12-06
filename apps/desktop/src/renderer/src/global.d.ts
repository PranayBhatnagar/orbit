export {}

declare global {
  interface Window {
    notifi: {
      onNotification: (callback: (payload: unknown) => void) => void
      setIgnoreMouseEvents: (ignore: boolean) => void
    }
  }
}
