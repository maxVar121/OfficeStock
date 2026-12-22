import type { Notify } from './ui'
import type { User } from './types'

export type PageProps = {
  token: string
  user: User
  notify: Notify
  segment?: string
  search: URLSearchParams
}

export function navigate(path: string) { window.location.hash = path }
