export type Priority = 'high' | 'medium' | 'low'

export interface NotificationAction {
  label: string
  url?: string   // POST endpoint called when clicked; absent = just dismiss
}

export interface Notification {
  id: string
  title: string
  body: string
  priority: Priority
  source: string | null
  actions: NotificationAction[] | null
  receivedAt: number
}

export interface NotificationPayload {
  title: string
  body: string
  priority?: Priority
  source?: string | null
  actions?: NotificationAction[] | null
}
