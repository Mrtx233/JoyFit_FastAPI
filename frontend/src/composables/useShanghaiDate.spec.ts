import { effectScope, nextTick } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  addCalendarDays,
  formatShanghaiTime,
  formatShanghaiWeekday,
  shanghaiDateKey,
  useShanghaiDate,
} from './useShanghaiDate'

afterEach(() => {
  vi.useRealTimers()
})

describe('上海业务日期', () => {
  it('按Asia/Shanghai而非浏览器本地日期计算并处理跨月跨年', () => {
    expect(shanghaiDateKey(new Date('2026-12-31T15:59:59.000Z'))).toBe('2026-12-31')
    expect(shanghaiDateKey(new Date('2026-12-31T16:00:00.000Z'))).toBe('2027-01-01')
    expect(addCalendarDays('2026-12-31', 6)).toBe('2027-01-06')
    expect(formatShanghaiWeekday('2027-01-01')).toContain('1/1')
    expect(formatShanghaiTime('2026-12-31T16:30:00Z')).toBe('00:30')
  })

  it('跨上海午夜刷新日期并安排下一个边界；失活后清理计时器', async () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-31T15:59:59.900Z'))
    const scope = effectScope()
    const clock = scope.run(() => useShanghaiDate())!
    expect(clock.today.value).toBe('2026-12-31')
    vi.setSystemTime(new Date('2026-12-31T16:00:00.100Z'))
    await vi.advanceTimersByTimeAsync(200)
    await nextTick()
    expect(clock.today.value).toBe('2027-01-01')
    expect(vi.getTimerCount()).toBe(1)
    scope.stop()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('后台休眠跨日后在窗口恢复和重新可见时补齐日期，不叠加计时器', () => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date('2026-12-30T02:00:00Z'))
    const scope = effectScope()
    const clock = scope.run(() => useShanghaiDate())!
    vi.setSystemTime(new Date('2027-01-01T02:00:00Z'))
    window.dispatchEvent(new Event('focus'))
    expect(clock.today.value).toBe('2027-01-01')
    expect(vi.getTimerCount()).toBe(1)
    vi.setSystemTime(new Date('2027-01-02T02:00:00Z'))
    vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
    document.dispatchEvent(new Event('visibilitychange'))
    expect(clock.today.value).toBe('2027-01-02')
    expect(vi.getTimerCount()).toBe(1)
    scope.stop()
    vi.restoreAllMocks()
    vi.setSystemTime(new Date('2027-01-03T02:00:00Z'))
    window.dispatchEvent(new Event('focus'))
    expect(clock.today.value).toBe('2027-01-02')
    expect(vi.getTimerCount()).toBe(0)
  })
})
