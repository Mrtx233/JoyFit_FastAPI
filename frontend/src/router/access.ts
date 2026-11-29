export type RoleId = 1 | 2 | 3 | 4

export interface AccessIdentity {
  user: { roleId: number; status: number } | null
  permissions: readonly string[]
  phase: string
}

export interface AccessRule {
  roles?: readonly number[]
  permissions?: readonly string[]
  permissionMode?: 'all' | 'any'
}

export const roleLabels: Record<RoleId, string> = {
  1: '管理员',
  2: '店长',
  3: '会员',
  4: '教练',
}

export const roleHomes: Record<RoleId, string> = {
  1: '/admin',
  2: '/manager',
  3: '/user',
  4: '/coach',
}

export function isRoleId(value: unknown): value is RoleId {
  return value === 1 || value === 2 || value === 3 || value === 4
}

export function canAccess(identity: AccessIdentity, rule: AccessRule = {}): boolean {
  const user = identity.user
  if (identity.phase !== 'authenticated' || !user || user.status !== 1 || !isRoleId(user.roleId)) {
    return false
  }
  if (rule.roles?.length && !rule.roles.includes(user.roleId)) return false
  const permissions = rule.permissions ?? []
  if (!permissions.length) return true
  return rule.permissionMode === 'any'
    ? permissions.some((code) => identity.permissions.includes(code))
    : permissions.every((code) => identity.permissions.includes(code))
}
