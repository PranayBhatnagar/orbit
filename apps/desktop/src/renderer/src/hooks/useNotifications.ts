import { useCallback, useEffect, useRef, useState } from 'react'
import type { Notification, NotificationPayload, Priority } from '../types/notification'

const PRIORITY_RANK: Record<Priority, number> = { high: 0, medium: 1, low: 2 }
// Exported so App.tsx can feed the same values to the CSS animation durations
// (single source of truth for both phase length AND visual flight speed).
export const ENTER_MS   = 1000
export const VISIBLE_MS = 3000
export const EXIT_MS    = 1000

export type AnimationPhase = 'idle' | 'entering' | 'visible' | 'exiting'

function insertByPriority(queue: Notification[], item: Notification): Notification[] {
  const at = queue.findIndex((n) => PRIORITY_RANK[n.priority] > PRIORITY_RANK[item.priority])
  if (at === -1) return [...queue, item]
  return [...queue.slice(0, at), item, ...queue.slice(at)]
}

export function useNotifications() {
  const [queue, setQueue] = useState<Notification[]>([])
  const [phase, setPhase] = useState<AnimationPhase>('idle')
  const idCounter = useRef(0)

  // idle → entering
  useEffect(() => {
    if (phase !== 'idle' || queue.length === 0) return
    setPhase('entering')
  }, [phase, queue.length])

  // entering → visible
  useEffect(() => {
    if (phase !== 'entering') return
    const t = setTimeout(() => setPhase('visible'), ENTER_MS)
    return () => clearTimeout(t)
  }, [phase])

  // visible → exiting
  useEffect(() => {
    if (phase !== 'visible') return
    const t = setTimeout(() => setPhase('exiting'), VISIBLE_MS)
    return () => clearTimeout(t)
  }, [phase])

  // exiting → idle + pop
  useEffect(() => {
    if (phase !== 'exiting') return
    const t = setTimeout(() => {
      setQueue((prev) => prev.slice(1))
      setPhase('idle')
    }, EXIT_MS)
    return () => clearTimeout(t)
  }, [phase])

  // Register IPC listener once
  useEffect(() => {
    window.notifi.onNotification((raw) => {
      const p = raw as NotificationPayload
      const notification: Notification = {
        id:         String(++idCounter.current),
        title:      p.title,
        body:       p.body,
        priority:   p.priority ?? 'medium',
        source:     p.source ?? null,
        actions:    p.actions ?? null,
        receivedAt: Date.now(),
      }
      setQueue((prev) => insertByPriority(prev, notification))
    })
  }, [])

  // Early dismiss — called when an action button is clicked
  const earlyDismiss = useCallback(() => {
    if (phase === 'visible' || phase === 'entering') {
      setPhase('exiting')
    }
  }, [phase])

  return {
    active:      queue[0] ?? null,
    phase,
    queueLength: queue.length,
    earlyDismiss,
  }
}
