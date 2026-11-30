import { getCurrentScope, onScopeDispose, ref } from 'vue'

const shanghaiClock = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
})

export function shanghaiDateKey(instant = new Date()): string {
  const parts = Object.fromEntries(
    shanghaiClock.formatToParts(instant).map((part) => [part.type, part.value]),
  )
  return `${parts.year}-${parts.month}-${parts.day}`
}

export function addCalendarDays(date: string, days: number): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !Number.isInteger(days))
    throw new RangeError('日期或偏移无效')
  const [year, month, day] = date.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day + days)).toISOString().slice(0, 10)
}

function nextShanghaiMidnight(now: Date): number {
  const nextDate = addCalendarDays(shanghaiDateKey(now), 1)
  const [year, month, day] = nextDate.split('-').map(Number)
  // Shanghai uses UTC+08:00; construct the next wall-clock midnight independent of host TZ.
  return Date.UTC(year, month - 1, day) - 8 * 60 * 60 * 1000
}

export function useShanghaiDate() {
  const today = ref(shanghaiDateKey())
  let timer: ReturnType<typeof setTimeout> | undefined
  let disposed = false

  function checkAndSchedule() {
    if (disposed) return
    const now = new Date()
    const next = shanghaiDateKey(now)
    if (today.value !== next) today.value = next
    if (timer) clearTimeout(timer)
    timer = setTimeout(
      checkAndSchedule,
      Math.max(1, nextShanghaiMidnight(now) - now.getTime() + 25),
    )
  }

  function onVisibilityChange() {
    if (document.visibilityState === 'visible') checkAndSchedule()
  }

  if (typeof window !== 'undefined') {
    window.addEventListener('focus', checkAndSchedule)
    document.addEventListener('visibilitychange', onVisibilityChange)
    checkAndSchedule()
  }
  const dispose = () => {
    disposed = true
    if (timer) clearTimeout(timer)
    if (typeof window !== 'undefined') {
      window.removeEventListener('focus', checkAndSchedule)
      document.removeEventListener('visibilitychange', onVisibilityChange)
    }
  }
  if (getCurrentScope()) onScopeDispose(dispose)
  return { today, dispose }
}

export function formatShanghaiWeekday(date: string): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) return date
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    month: 'numeric',
    day: 'numeric',
    weekday: 'short',
  }).format(new Date(`${date}T12:00:00+08:00`))
}

export function formatShanghaiTime(instant: string): string {
  const parsed = new Date(instant)
  if (!Number.isFinite(parsed.getTime())) return '时间未设置'
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(parsed)
}
