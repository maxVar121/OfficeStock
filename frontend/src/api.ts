import type { Session } from './types'

const base = (import.meta.env.VITE_API_BASE_URL ?? '/api').replace(/\/+$/, '')
const SESSION_KEY = 'officestock.session.v1'

export function readSession(): Session | null {
  try {
    const saved: unknown = JSON.parse(sessionStorage.getItem(SESSION_KEY) ?? 'null')
    if (typeof saved === 'object' && saved !== null && 'token' in saved && 'expiresAt' in saved
      && typeof saved.token === 'string' && typeof saved.expiresAt === 'number' && saved.expiresAt > Date.now()) {
      return { token: saved.token, expiresAt: saved.expiresAt }
    }
  } catch { /* Хранилище может быть отключено браузером. */ }
  return null
}

export function storeSession(session: Session | null) {
  try {
    if (session) sessionStorage.setItem(SESSION_KEY, JSON.stringify(session))
    else sessionStorage.removeItem(SESSION_KEY)
  } catch { /* Текущая сессия продолжает работать в памяти. */ }
}

export const expiredSession = new EventTarget()

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) { super(message) }
}

export type Query = Record<string, string | number | boolean | null | undefined>
export function withQuery(path: string, query: Query = {}) {
  const values = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value !== '' && value !== null && value !== undefined) values.set(key, String(value))
  }
  const suffix = values.toString()
  return suffix ? `${path}?${suffix}` : path
}

function errorMessage(payload: unknown, status: number) {
  if (typeof payload === 'object' && payload !== null && 'detail' in payload) {
    if (typeof payload.detail === 'string') return payload.detail
    if (Array.isArray(payload.detail)) {
      const first: unknown = payload.detail[0]
      if (typeof first === 'object' && first !== null && 'msg' in first && typeof first.msg === 'string') {
        return `Проверьте поля формы. ${first.msg}`
      }
    }
  }
  return status === 403 ? 'Недостаточно прав для этой операции.' : `Сервер вернул ошибку ${status}.`
}

async function request(path: string, options: { token?: string; method?: string; data?: unknown; signal?: AbortSignal }, accept: string) {
  const { token, method = 'GET', data, signal } = options
  const headers = new Headers({ Accept: accept })
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (data !== undefined) headers.set('Content-Type', 'application/json')
  let response: Response
  try {
    response = await fetch(`${base}${path}`, { method, headers, signal, body: data === undefined ? undefined : JSON.stringify(data) })
  } catch (error) {
    if (signal?.aborted) throw error
    throw new ApiError(0, 'Нет связи с сервером. Проверьте подключение и повторите запрос.')
  }
  if (response.status === 401 && token) expiredSession.dispatchEvent(new CustomEvent('expired', { detail: token }))
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null)
    throw new ApiError(response.status, errorMessage(payload, response.status))
  }
  return response
}

export async function api<T>(path: string, options: { token?: string; method?: string; data?: unknown; signal?: AbortSignal } = {}): Promise<T> {
  const response = await request(path, options, 'application/json')
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export async function downloadCsv(path: string, token: string, fallback: string) {
  const response = await request(path, { token }, 'text/csv')
  const filename = /filename="([\w.-]+\.csv)"/i.exec(response.headers.get('Content-Disposition') ?? '')?.[1]
  const url = URL.createObjectURL(await response.blob())
  const link = document.createElement('a')
  link.href = url
  link.download = filename ?? fallback
  document.body.append(link)
  link.click()
  link.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export async function listAll<T>(path: string, token: string, signal: AbortSignal): Promise<T[]> {
  const result: T[] = []
  const limit = 200
  const [route, search = ''] = path.split('?')
  const query = Object.fromEntries(new URLSearchParams(search))
  for (let offset = 0; ; offset += limit) {
    const batch = await api<T[]>(withQuery(route, { ...query, limit, offset }), { token, signal })
    result.push(...batch)
    if (batch.length < limit) return result
  }
}
