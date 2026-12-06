import type { Notification, Priority } from '../types/notification'
import type { AnimationPhase } from '../hooks/useNotifications'
import airplane from '../assets/airplane.gif'

// ── Icons ─────────────────────────────────────────────────────────────────────

const HighIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
  </svg>
)

const MediumIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
  </svg>
)

const LowIcon = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
    <circle cx="12" cy="12" r="10" />
    <line x1="12" y1="8" x2="12" y2="12" />
    <line x1="12" y1="16" x2="12.01" y2="16" strokeWidth="2.5" />
  </svg>
)

const ICONS: Record<Priority, () => JSX.Element> = {
  high:   HighIcon,
  medium: MediumIcon,
  low:    LowIcon,
}

function formatTime(ts: number): string {
  return new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

// ── Component ─────────────────────────────────────────────────────────────────

interface Props {
  notification: Notification
  phase:        AnimationPhase
  queueLength:  number
  onMouseEnter: () => void
  onMouseLeave: () => void
  onEarlyDismiss: () => void
}

export function NotificationBanner({
  notification,
  phase,
  queueLength,
  onMouseEnter,
  onMouseLeave,
  onEarlyDismiss,
}: Props) {
  const Icon    = ICONS[notification.priority]
  const pending = queueLength - 1

  function handleAction(url?: string) {
    if (url) fetch(url, { method: 'POST' }).catch(() => {})
    onEarlyDismiss()
  }

  return (
    <div className="sky-notif" data-priority={notification.priority}>
      {/* The plane — flies in, bobs while hovering, flies out */}
      <img className="sky-plane" src={airplane} alt="" draggable={false} />

      {/* The banner unfurls downward from beneath the plane's belly.
          Its height grows with the message, so it "rolls down" further
          for longer notifications. */}
      <div
        className="sky-banner"
        data-phase={phase}
        onMouseEnter={onMouseEnter}
        onMouseLeave={onMouseLeave}
      >
        <div className="sky-pin" />
        <div className="sky-banner-row">
          <div className="sky-icon"><Icon /></div>
          <div className="sky-content">
            <div className="sky-title">{notification.title}</div>
            {notification.body && (
              <div className="sky-body">{notification.body}</div>
            )}
            {notification.actions && notification.actions.length > 0 && (
              <div className="sky-actions">
                {notification.actions.map((action) => (
                  <button
                    key={action.label}
                    className="sky-action-btn"
                    onClick={() => handleAction(action.url)}
                  >
                    {action.label}
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="sky-meta">
            {notification.source && <span className="sky-source">{notification.source}</span>}
            <span className="sky-time">{formatTime(notification.receivedAt)}</span>
            {pending > 0 && <span className="sky-queue-badge">+{pending} more</span>}
          </div>
        </div>
      </div>
    </div>
  )
}
