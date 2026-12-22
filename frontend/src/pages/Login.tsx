import { ArrowRight, Eye, EyeOff, KeyRound, UserRound } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { api } from '../api'
import { text } from '../presentation'
import type { Session } from '../types'
import { Field, Problem } from '../ui'
import { useMutation } from '../hooks'
import { Brand } from '../components/Layout'

type Token = { access_token: string; token_type: 'bearer'; expires_in: number }

export function Login({ onLogin }: { onLogin: (session: Session) => void }) {
  const [visible, setVisible] = useState(false)
  const action = useMutation()

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    void action.run(async () => {
      const session = await api<Token>('/auth/login', {
        method: 'POST', data: { username: text(data, 'username'), password: String(data.get('password') ?? '') },
      })
      onLogin({ token: session.access_token, expiresAt: Date.now() + session.expires_in * 1000 })
    })
  }

  return <main className="login-page">
    <section className="login-visual">
      <div className="login-visual-copy"><h2>Офисная мебель.<br />Единый учёт.</h2><p>Каталог, оптовые заказы и склад в одном рабочем пространстве.</p></div>
    </section>
    <section className="login-entry" aria-labelledby="login-title">
      <div className="login-form-wrap"><Brand />
        <div className="login-intro"><h1 id="login-title">Вход в OfficeStock</h1><p>Введите данные своей рабочей учётной записи.</p></div>
        <form className="login-form" onSubmit={submit}>
          <Field label="Логин"><span className="input-icon"><UserRound size={18} /><input name="username" required autoComplete="username" autoCapitalize="off" placeholder="Ваш логин" /></span></Field>
          <Field label="Пароль"><span className="input-icon"><KeyRound size={18} /><input name="password" required type={visible ? 'text' : 'password'} autoComplete="current-password" placeholder="Ваш пароль" />
            <button type="button" className="icon-button" aria-label={visible ? 'Скрыть пароль' : 'Показать пароль'} onClick={() => setVisible(value => !value)}>
              {visible ? <EyeOff size={18} /> : <Eye size={18} />}
            </button></span></Field>
          {action.error && <Problem error={action.error} />}
          <button type="submit" className="button primary login-button" disabled={action.pending}>{action.pending ? 'Вход…' : 'Войти'}<ArrowRight size={18} /></button>
        </form>
      </div>
    </section>
  </main>
}
