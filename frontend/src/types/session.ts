export type RoleId = 1 | 2 | 3 | 4

export interface SafeUser {
  userId: number
  roleId: RoleId
  username: string
  realName: string | null
  phone: string | null
  status: 1
}

export interface Me {
  user: SafeUser
  permissions: string[]
}

export interface AuthSession extends Me {
  token: string
  tokenType: 'Bearer'
  expiresAt: string
}

export interface SessionSnapshot {
  readonly generation: number
  readonly token: string | null
}

export interface SessionBoundary {
  capture(): SessionSnapshot
  isCurrent(snapshot: SessionSnapshot): boolean
}

export interface SessionPort extends SessionBoundary {
  clearIfCurrent(snapshot: SessionSnapshot): boolean
}
