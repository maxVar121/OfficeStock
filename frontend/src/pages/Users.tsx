import { Lock, LockOpen, Pencil, Plus } from 'lucide-react'
import { useState } from 'react'
import { api, withQuery } from '../api'
import { useApi } from '../hooks'
import { roles, text } from '../presentation'
import type { User } from '../types'
import { Badge, ButtonIcon, Confirm, Field, FormDialog, Heading, PagedTable, Result, usePage, type Confirmation } from '../ui'
import type { PageProps } from '../workspace'

export function Users({ token, notify }: PageProps) {
  const page = usePage()
  const list = useApi<User[]>(withQuery('/users', page.query), token)
  const [edit, setEdit] = useState<User | 'new' | null>(null)
  const [confirm, setConfirm] = useState<Confirmation>()
  const value = edit === 'new' ? null : edit
  return <>
    <Heading title="Пользователи" description="Учётные записи, роли и доступ к системе."><button className="button primary" onClick={() => setEdit('new')}><Plus size={18} />Добавить пользователя</button></Heading>
    <section className="panel data-panel"><Result resource={list}>{rows => <PagedTable rows={rows} rowKey={row => row.id} page={page.page} setPage={page.setPage} columns={[
      { key: 'name', title: 'Имя', render: row => <strong>{row.full_name}</strong> },
      { key: 'login', title: 'Логин', render: row => <span className="mono">{row.username}</span> },
      { key: 'role', title: 'Роль', render: row => roles[row.role] },
      { key: 'status', title: 'Статус', render: row => <Badge tone={row.is_active ? 'green' : 'red'}>{row.is_active ? 'Активен' : 'Заблокирован'}</Badge> },
      { key: 'actions', title: 'Действия', render: row => <div className="row-actions"><ButtonIcon icon={Pencil} label="Редактировать" onClick={() => setEdit(row)} />
        <ButtonIcon icon={row.is_active ? Lock : LockOpen} label={row.is_active ? 'Заблокировать' : 'Разблокировать'} onClick={() => setConfirm({
          title: row.is_active ? 'Заблокировать пользователя?' : 'Разблокировать пользователя?', message: row.full_name,
          save: async () => {
            await api(`/users/${row.id}/status`, { token, method: 'PATCH', data: { is_active: !row.is_active } })
            list.retry()
            notify('Статус учётной записи обновлён')
          },
        })} /></div> },
    ]} />}</Result></section>
    {edit && <FormDialog title={value ? 'Редактировать пользователя' : 'Добавить пользователя'} onClose={() => setEdit(null)} save={async data => {
      const fields = { username: text(data, 'username'), full_name: text(data, 'full_name'), role: text(data, 'role') }
      await api(value ? `/users/${value.id}` : '/users', { token, method: value ? 'PATCH' : 'POST',
        data: value ? fields : { ...fields, password: String(data.get('password') ?? '') },
      })
      list.retry()
      notify('Учётная запись сохранена')
    }}>
      <Field label="Логин"><input name="username" required maxLength={80} defaultValue={value?.username} /></Field>
      <Field label="Полное имя"><input name="full_name" required maxLength={200} defaultValue={value?.full_name} /></Field>
      <Field label="Роль"><select name="role" required defaultValue={value?.role ?? 'manager'}>{Object.entries(roles).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></Field>
      {!value && <Field label="Пароль"><input type="password" autoComplete="new-password" name="password" required minLength={12} maxLength={256} /></Field>}
    </FormDialog>}
    {confirm && <Confirm action={confirm} onClose={() => setConfirm(undefined)} />}
  </>
}
