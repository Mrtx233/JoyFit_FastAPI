import axios from 'axios'

const basePath = (import.meta.env.VITE_API_BASE_PATH || '/api').replace(/\/$/, '')
if (!/^\/(?!\/)[a-zA-Z0-9/_-]+$/.test(basePath)) {
  throw new Error('VITE_API_BASE_PATH 必须是同源绝对路径，例如 /api')
}

export const http = axios.create({
  baseURL: basePath,
  timeout: 10_000,
  headers: { Accept: 'application/json' },
})
