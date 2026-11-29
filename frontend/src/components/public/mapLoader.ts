export interface MapHandle {
  destroy(): void
  add(marker: unknown): void
  setFitView?(): void
}
export interface MapSdk {
  Map: new (element: HTMLElement, options: { center: number[]; zoom: number }) => MapHandle
  Marker: new (options: { position: number[]; title: string }) => unknown
}
interface MapLoader {
  load(options: { key: string; version: string }): Promise<MapSdk>
}
declare global {
  interface Window {
    AMapLoader?: MapLoader
  }
}
let flight: Promise<MapLoader> | undefined
/** Loads only the documented provider script; missing configuration never calls the network. */
export function loadMapSdk(key: string): Promise<MapSdk> {
  if (!key.trim()) return Promise.reject(new Error('地图未配置'))
  if (!flight) {
    flight = window.AMapLoader
      ? Promise.resolve(window.AMapLoader)
      : new Promise<MapLoader>((resolve, reject) => {
          const script = document.createElement('script')
          let settled = false
          const finish = (loader?: MapLoader) => {
            if (settled) return
            settled = true
            clearTimeout(timer)
            script.onload = null
            script.onerror = null
            if (loader) resolve(loader)
            else {
              script.remove()
              reject(new Error('地图加载失败'))
            }
          }
          const timer = setTimeout(() => finish(), 10_000)
          script.src = 'https://webapi.amap.com/loader.js'
          script.referrerPolicy = 'no-referrer'
          script.onload = () => finish(window.AMapLoader)
          script.onerror = () => finish()
          document.head.appendChild(script)
        }).catch((failure: unknown) => {
          flight = undefined
          throw failure
        })
  }
  return flight.then(
    (loader) =>
      new Promise<MapSdk>((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error('地图初始化超时')), 10_000)
        Promise.resolve()
          .then(() => loader.load({ key, version: '2.0' }))
          .then(resolve, reject)
          .finally(() => clearTimeout(timer))
          .catch(() => undefined)
      }),
  )
}
