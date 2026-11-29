export function forumTime(value: string) {
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value))
}

export function forumTextError(value: string, label: string, limit: number): string | null {
  const trimmed = value.trim()
  if (!trimmed) return `请填写${label}。`
  if (trimmed.includes('\0')) return `${label}不能包含空字符。`
  if ([...trimmed].length > limit || new TextEncoder().encode(trimmed).length > 65535)
    return `${label}超出长度限制。`
  return null
}
