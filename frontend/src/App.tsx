import { Suspense, lazy, useCallback, useEffect, useRef, useState, useSyncExternalStore, type ComponentType } from 'react'
import { api, expiredSession, readSession, storeSession } from './api'
import { Layout, sections } from './components/Layout'
import { useApi, useMutation } from './hooks'
import { Login } from './pages/Login'
import type { User } from './types'
import { Busy, Field, FormDialog, Heading, Problem, Toast } from './ui'
import { navigate, type PageProps } from './workspace'

const pages: Record<string, ComponentType<PageProps>> = {
  '': lazy(() => import('./pages/Dashboard').then(module => ({ default: module.Dashboard }))),
  products: lazy(() => import('./pages/Products').then(module => ({ default: module.Products }))),
  categories: lazy(() => import('./pages/Directories').then(module => ({ default: module.Categories }))),
  customers: lazy(() => import('./pages/Directories').then(module => ({ default: module.Customers }))),
  suppliers: lazy(() => import('./pages/Directories').then(module => ({ default: module.Suppliers }))),
  warehouse: lazy(() => import('./pages/Warehouse').then(module => ({ default: module.Warehouse }))),
  movements: lazy(() => import('./pages/Warehouse').then(module => ({ default: module.Movements }))),
  receipts: lazy(() => import('./pages/Receipts').then(module => ({ default: module.Receipts }))),
  orders: lazy(() => import('./pages/Orders').then(module => ({ default: module.Orders }))),
  reports: lazy(() => import('./pages/Reports').then(module => ({ default: module.Reports }))),
  users: lazy(() => import('./pages/Users').then(module => ({ default: module.Users }))),
}

function subscribe(callback: () => void) {
  window.addEventListener('hashchange', callback)
  return () => window.removeEventListener('hashchange', callback)
}
function readHash() { return window.location.hash.replace(/^#/, '') || '/' }

export function App() {
  const route = useSyncExternalStore(subscribe, readHash)
  const [path, rawSearch] = route.split('?')
  const [section = '', segment] = path.split('/').slice(1)
  const search = new URLSearchParams(rawSearch)
  const returnTo = useRef('/')
  const [session, setSession] = useState(readSession)
  const [notice, setNotice] = useState('')
  const [password, setPassword] = useState(false)
  const logoutAction = useMutation()
  const profile = useApi<User>('/auth/me', session?.token ?? '', Boolean(session))
  const dismiss = useCallback(() => setNotice(''), [])
  const signOut = useCallback(() => {
    storeSession(null)
    setSession(null)
    setPassword(false)
    returnTo.current = '/'
    navigate('/login')
  }, [])
  useEffect(() => {
    if (!session && section !== 'login') {
      returnTo.current = route
      navigate('/login')
    }
    if (session && profile.data && section === 'login') navigate(returnTo.current)
  }, [session, profile.data, section, route])
  useEffect(() => {
    if (!session) return
    const handleExpired = (event: Event) => {
      if ((event as CustomEvent<string>).detail === session.token) signOut()
    }
    expiredSession.addEventListener('expired', handleExpired)
    const timer = window.setTimeout(signOut, Math.max(0, session.expiresAt - Date.now()))
    return () => {
      clearTimeout(timer)
      expiredSession.removeEventListener('expired', handleExpired)
    }
  }, [session, signOut])

  if (!session) return <Login onLogin={next => { storeSession(next); setSession(next) }} />
  if (profile.error) return <main className="standalone"><Problem error={profile.error} retry={profile.retry} /><button className="button secondary" onClick={signOut}>Вернуться ко входу</button></main>
  if (!profile.data || section === 'login') return <main className="standalone"><Busy /></main>

  const user = profile.data
  const allowed = sections.find(item => item.path === section)?.roles.includes(user.role)
  const Page = pages[section]
  return <Layout user={user} section={section} signingOut={logoutAction.pending} changePassword={() => setPassword(true)} logout={() => {
    void logoutAction.run(async () => {
      await api('/auth/logout', { token: session.token, method: 'POST' })
      signOut()
    })
  }}>
    {logoutAction.error && <Problem error={logoutAction.error} />}
    {!Page ? <Heading title="Страница не найдена"><a className="button secondary" href="#/">На главную</a></Heading>
      : !allowed ? <Heading title="Доступ ограничен" description="У вашей роли нет доступа к этому разделу."><a className="button secondary" href="#/">На главную</a></Heading>
        : <Suspense fallback={<Busy />}><Page key={route} user={user} token={session.token} notify={setNotice} segment={segment} search={search} /></Suspense>}
    {password && <FormDialog title="Сменить пароль" onClose={() => setPassword(false)} save={async data => {
      const next = data.get('new_password')
      if (next !== data.get('confirmation')) throw new Error('Введённые пароли не совпадают.')
      await api('/auth/change-password', { token: session.token, method: 'POST', data: {
        current_password: data.get('current_password'), new_password: next,
      } })
      signOut()
    }}>
      <Field label="Текущий пароль"><input required type="password" name="current_password" autoComplete="current-password" /></Field>
      <Field label="Новый пароль"><input required type="password" name="new_password" minLength={12} autoComplete="new-password" /></Field>
      <Field label="Повторите пароль"><input required type="password" name="confirmation" minLength={12} autoComplete="new-password" /></Field>
    </FormDialog>}
    {notice && <Toast message={notice} dismiss={dismiss} />}
  </Layout>
}
