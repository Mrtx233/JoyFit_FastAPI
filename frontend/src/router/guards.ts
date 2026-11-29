import type { RouteMeta, RouteLocationNormalized, RouteLocationRaw } from 'vue-router'
import { canAccess } from './access'
import type { AccessIdentity } from './access'

interface Snapshot {
  generation: number
  token: string | null
}

export interface GuardSession extends AccessIdentity {
  capture(): Snapshot
  isCurrent(snapshot: Snapshot): boolean
  ensureReady(): Promise<void>
}

declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    requiresAuth?: boolean
    roles?: readonly number[]
    permissions?: readonly string[]
    permissionMode?: 'all' | 'any'
  }
}

const returnPaths = new Set(['/', '/health', '/admin', '/manager', '/user', '/coach'])

/** Only registered internal destinations can survive a session recovery. */
export function safeRedirect(value: unknown): string | null {
  if (
    typeof value !== 'string' ||
    value.length > 2048 ||
    !value.startsWith('/') ||
    value.startsWith('//') ||
    value.includes('\\') ||
    Array.from(value).some((character) => {
      const code = character.charCodeAt(0)
      return code <= 32 || code === 127
    })
  )
    return null
  const path = value.split(/[?#]/, 1)[0]
  if (!path || !returnPaths.has(path)) return null
  try {
    const parsed = new URL(value, 'https://joyfit.invalid')
    if (parsed.origin !== 'https://joyfit.invalid' || parsed.pathname !== path) return null
    return parsed.pathname + parsed.search + parsed.hash
  } catch {
    return null
  }
}

export function isProtected(meta: RouteMeta): boolean {
  return Boolean(meta.requiresAuth || meta.roles?.length || meta.permissions?.length)
}

function recovery(to: RouteLocationNormalized, reason?: string) {
  const redirect = safeRedirect(to.fullPath)
  return {
    path: '/session',
    replace: true,
    query: { ...(redirect ? { redirect } : {}), ...(reason ? { reason } : {}) },
  }
}

export function createAccessGuard(
  resolveSession: () => GuardSession,
): (to: RouteLocationNormalized) => Promise<true | RouteLocationRaw> {
  return async (to) => {
    if (!isProtected(to.meta)) return true
    const session = resolveSession()
    // A bootstrap for account A cannot authorize the next account B's navigation.
    for (let attempt = 0; attempt < 3; attempt += 1) {
      const snapshot = session.capture()
      try {
        await session.ensureReady()
      } catch {
        if (!session.isCurrent(snapshot)) continue
        return recovery(to, 'unavailable')
      }
      if (!session.isCurrent(snapshot)) continue
      if (session.phase === 'unavailable' || session.phase === 'restoring') {
        return recovery(to, 'unavailable')
      }
      if (!session.user || session.phase !== 'authenticated') return recovery(to)
      if (!canAccess(session, to.meta)) return { path: '/forbidden', replace: true }
      return true
    }
    return recovery(to, 'changed')
  }
}
