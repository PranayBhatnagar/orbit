import { useCallback } from 'react'
import { useNotifications, ENTER_MS, EXIT_MS } from './hooks/useNotifications'
import { NotificationBanner } from './components/NotificationBanner'
import './App.css'

export default function App() {
  const { active, phase, queueLength, earlyDismiss } = useNotifications()

  const handleMouseEnter = useCallback(() => {
    window.notifi.setIgnoreMouseEvents(false)
  }, [])

  const handleMouseLeave = useCallback(() => {
    window.notifi.setIgnoreMouseEvents(true)
  }, [])

  // Feed the hook's timings to the CSS so the flight animation duration always
  // matches how long each phase actually lasts.
  const rigStyle = {
    '--enter-ms': `${ENTER_MS}ms`,
    '--exit-ms': `${EXIT_MS}ms`,
  } as React.CSSProperties

  return (
    <div className="overlay">
      {/* sky-rig carries the whole plane+banner across the screen (left→right) */}
      <div className="sky-rig" data-phase={phase} style={rigStyle}>
        {active && (
          <NotificationBanner
            notification={active}
            phase={phase}
            queueLength={queueLength}
            onMouseEnter={handleMouseEnter}
            onMouseLeave={handleMouseLeave}
            onEarlyDismiss={earlyDismiss}
          />
        )}
      </div>
    </div>
  )
}
