import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { MapSdk } from './mapLoader'
beforeEach(() => {
  vi.resetModules()
  delete window.AMapLoader
  document.head
    .querySelectorAll('script[src="https://webapi.amap.com/loader.js"]')
    .forEach((script) => script.remove())
})
afterEach(() => {
  vi.useRealTimers()
  delete window.AMapLoader
})
describe('地图脚本及SDK全流程有界等待', () => {
  it('缺key不插入外部脚本', async () => {
    const { loadMapSdk } = await import('./mapLoader')
    await expect(loadMapSdk('')).rejects.toThrow('地图未配置')
    expect(document.head.querySelector('script')).toBeNull()
  })
  it('脚本失败清理节点并允许重试', async () => {
    const { loadMapSdk } = await import('./mapLoader')
    const result = loadMapSdk('synthetic-key').catch((error: unknown) => error)
    document.head.querySelector('script')!.dispatchEvent(new Event('error'))
    expect(await result).toBeInstanceOf(Error)
    expect(document.head.querySelector('script')).toBeNull()
    const again = loadMapSdk('synthetic-key').catch((error: unknown) => error)
    expect(document.head.querySelector('script')).not.toBeNull()
    document.head.querySelector('script')!.dispatchEvent(new Event('error'))
    await again
  })
  it('loader.js成功但SDK永久pending也超时，不让页面永远loading', async () => {
    vi.useFakeTimers()
    const load = vi
      .fn<() => Promise<MapSdk>>()
      .mockImplementationOnce(() => new Promise(() => undefined))
      .mockRejectedValueOnce(new Error('retry failed'))
    window.AMapLoader = { load }
    const { loadMapSdk } = await import('./mapLoader')
    const result = loadMapSdk('synthetic-key').catch((error: unknown) => error)
    await vi.advanceTimersByTimeAsync(10_001)
    expect(await result).toBeInstanceOf(Error)
    await expect(loadMapSdk('synthetic-key')).rejects.toThrow('retry failed')
    expect(load).toHaveBeenCalledTimes(2)
  })
})
