import { ArrowLeft, ArrowRight, Eye, Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { api, withQuery } from '../api'
import { useApi } from '../hooks'
import { day, money, optional, orderStatuses, period, text, tones } from '../presentation'
import type { Category, Contact, Customer, Order, Supplier } from '../types'
import { Badge, ButtonIcon, Confirm, Dialog, Facts, Field, Filters, FormDialog, Heading, PagedTable, Result, SearchInput, usePage, type Column, type Confirmation } from '../ui'
import type { PageProps } from '../workspace'

type CategoryListRow = Category & { product_count: number }

export function Categories({ token, user, notify }: PageProps) {
  const page = usePage()
  const list = useApi<CategoryListRow[]>(withQuery('/categories', page.query), token)
  const [edit, setEdit] = useState<Category | 'new' | null>(null)
  const [confirm, setConfirm] = useState<Confirmation>()
  const value = edit === 'new' ? null : edit
  const admin = user.role === 'admin'
  const columns: Column<CategoryListRow>[] = [
    { key: 'name', title: 'Категория', render: row => <strong>{row.name}</strong> },
    { key: 'description', title: 'Описание', render: row => row.description ?? '—' },
    { key: 'products', title: 'Товаров', align: 'right', render: row => row.product_count },
  ]
  if (admin) columns.push({ key: 'actions', title: 'Действия', render: row => <div className="row-actions">
    <ButtonIcon icon={Pencil} label="Редактировать" onClick={() => setEdit(row)} />
    <ButtonIcon icon={Trash2} label="Удалить" danger onClick={() => setConfirm({
      title: 'Удалить категорию?', message: row.name, danger: true, save: async () => {
        await api(`/categories/${row.id}`, { token, method: 'DELETE' })
        list.retry()
        notify('Категория удалена')
      },
    })} />
  </div> })
  return <>
    <Heading title="Категории" description="Группы товаров в каталоге.">{admin && <button className="button primary" onClick={() => setEdit('new')}><Plus size={18} />Добавить категорию</button>}</Heading>
    <section className="panel data-panel">
      <Result resource={list}>{rows => <PagedTable rows={rows} columns={columns} rowKey={row => row.id} page={page.page} setPage={page.setPage} />}</Result>
    </section>
    {edit && <FormDialog title={value ? 'Редактировать категорию' : 'Добавить категорию'} onClose={() => setEdit(null)} save={async data => {
      await api(value ? `/categories/${value.id}` : '/categories', { token, method: value ? 'PATCH' : 'POST', data: { name: text(data, 'name'), description: optional(data, 'description') } })
      list.retry()
      notify('Категория сохранена')
    }}>
      <Field label="Название"><input name="name" maxLength={120} required defaultValue={value?.name} /></Field>
      <Field label="Описание"><textarea name="description" rows={3} maxLength={4000} defaultValue={value?.description ?? ''} /></Field>
    </FormDialog>}
    {confirm && <Confirm action={confirm} onClose={() => setConfirm(undefined)} />}
  </>
}

type Partner = Customer | Supplier
function partnerName(row: Partner) { return 'company_name' in row ? row.company_name : row.name }
function ContactFields({ row }: { row: Contact | null }) {
  return <div className="form-grid">
    <Field label="Контактное лицо"><input name="contact_person" maxLength={200} defaultValue={row?.contact_person ?? ''} /></Field>
    <Field label="Телефон"><input name="phone" type="tel" maxLength={40} defaultValue={row?.phone ?? ''} /></Field>
    <Field label="Электронная почта"><input name="email" type="email" maxLength={254} defaultValue={row?.email ?? ''} /></Field>
    <Field label="Адрес"><input name="address" maxLength={4000} defaultValue={row?.address ?? ''} /></Field>
    <Field label="Комментарий"><textarea name="comment" rows={2} maxLength={4000} defaultValue={row?.comment ?? ''} /></Field>
  </div>
}
function contactValues(data: FormData) {
  return {
    contact_person: optional(data, 'contact_person'), phone: optional(data, 'phone'),
    email: optional(data, 'email'), address: optional(data, 'address'), comment: optional(data, 'comment'),
  }
}
function ContactFacts({ row }: { row: Partner }) {
  return <Facts values={[
    ['Организация', partnerName(row)], ...('inn' in row ? [['ИНН', row.inn] as const] : []).map(([k, v]): [string, string | null] => [k, v]),
    ['Контактное лицо', row.contact_person], ['Телефон', row.phone], ['Электронная почта', row.email], ['Адрес', row.address], ['Комментарий', row.comment],
  ]} />
}
function CustomerOrders({ token, id }: { token: string; id: number }) {
  const page = usePage()
  const customer = useApi<Customer>(`/customers/${id}`, token)
  const list = useApi<Order[]>(withQuery(`/customers/${id}/orders`, { ...page.query, ...period(page.filters) }), token)
  return <>
    <Heading title={customer.data?.company_name ?? 'Заказы клиента'}><a href="#/customers" className="button secondary"><ArrowLeft size={17} />Клиенты</a></Heading>
    <section className="panel pad-panel"><Result resource={customer}>{row => <ContactFacts row={row} />}</Result></section>
    <section className="panel data-panel section-space"><div className="section-heading"><h2>История заказов</h2></div>
      <Filters onApply={page.apply}><Field label="Статус"><select name="status"><option value="">Все статусы</option>{Object.entries(orderStatuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></Field>
        <Field label="Дата с"><input type="date" name="date_from" /></Field><Field label="Дата по"><input type="date" name="date_to" /></Field></Filters>
      <Result resource={list}>{rows => <PagedTable rows={rows} rowKey={row => row.id} page={page.page} setPage={page.setPage} columns={[
        { key: 'number', title: 'Номер заказа', render: row => <a className="name-link" href={`#/orders/${row.id}`}>{row.order_number}</a> },
        { key: 'date', title: 'Дата создания', render: row => day(row.created_at) },
        { key: 'sum', title: 'Сумма', render: row => money(row.total_amount) },
        { key: 'status', title: 'Статус', render: row => <Badge tone={tones[row.status]}>{orderStatuses[row.status]}</Badge> },
      ]} />}</Result>
    </section>
  </>
}

function Partners({ token, user, notify, customers }: PageProps & { customers: boolean }) {
  const page = usePage()
  const path = customers ? '/customers' : '/suppliers'
  const title = customers ? 'Клиенты' : 'Поставщики'
  const list = useApi<Partner[]>(withQuery(path, page.query), token)
  const [open, setOpen] = useState<number | null>(null)
  const details = useApi<Partner>(`${path}/${open}`, token, open !== null)
  const [edit, setEdit] = useState<Partner | 'new' | null>(null)
  const [confirm, setConfirm] = useState<Confirmation>()
  const admin = user.role === 'admin'
  const canEdit = admin || (customers && user.role === 'manager')
  const noun = customers ? 'клиента' : 'поставщика'
  const value = edit === 'new' ? null : edit
  const columns: Column<Partner>[] = [
    { key: 'name', title: 'Организация', render: row => <button className="text-button name-link" onClick={() => setOpen(row.id)}>{partnerName(row)}</button> },
    ...(customers ? [{ key: 'inn', title: 'ИНН', render: (row: Partner) => 'inn' in row ? row.inn ?? '—' : '—' }] : []),
    { key: 'contact', title: 'Контактное лицо', render: row => row.contact_person ?? '—' },
    { key: 'phone', title: 'Телефон', render: row => row.phone ?? '—' },
    { key: 'email', title: 'Электронная почта', render: row => row.email ?? '—' },
    { key: 'address', title: 'Адрес', render: row => row.address ?? '—' },
    { key: 'actions', title: 'Действия', render: row => <div className="row-actions">
      <ButtonIcon icon={Eye} label="Просмотреть" onClick={() => setOpen(row.id)} />
      {canEdit && <ButtonIcon icon={Pencil} label="Редактировать" onClick={() => setEdit(row)} />}
      {admin && <ButtonIcon icon={Trash2} label="Удалить" danger onClick={() => setConfirm({
        title: `Удалить ${noun}?`, message: partnerName(row), danger: true, save: async () => {
          await api(`${path}/${row.id}`, { token, method: 'DELETE' })
          list.retry()
          notify('Запись удалена')
        },
      })} />}
    </div> },
  ]
  return <>
    <Heading title={title} description={customers ? 'Организации-покупатели и контактные данные.' : 'Поставщики офисной мебели и контактные данные.'}>
      {canEdit && <button className="button primary" onClick={() => setEdit('new')}><Plus size={18} />Добавить {noun}</button>}
    </Heading>
    <section className="panel data-panel"><Filters onApply={page.apply}><SearchInput placeholder={customers ? 'Название или ИНН' : 'Название поставщика'} /></Filters>
      <Result resource={list}>{rows => <PagedTable rows={rows} columns={columns} rowKey={row => row.id} page={page.page} setPage={page.setPage} />}</Result>
    </section>
    {open !== null && <Dialog title={`Карточка ${noun}`} onClose={() => setOpen(null)} wide><div className="dialog-body">
      <Result resource={details}>{row => <><ContactFacts row={row} />{customers && <a className="button secondary" href={`#/customers/${row.id}`}>История заказов <ArrowRight size={16} /></a>}</>}</Result>
    </div></Dialog>}
    {edit && <FormDialog title={`${value ? 'Редактировать' : 'Добавить'} ${noun}`} onClose={() => setEdit(null)} wide save={async data => {
      const inn = optional(data, 'inn')
      const savedInn = value && 'inn' in value ? value.inn : undefined
      const organization = customers
        ? { company_name: text(data, 'name'), ...(inn !== savedInn ? { inn } : {}) }
        : { name: text(data, 'name') }
      await api(value ? `${path}/${value.id}` : path, { token, method: value ? 'PATCH' : 'POST',
        data: { ...contactValues(data), ...organization },
      })
      list.retry()
      notify('Запись сохранена')
    }}>
      <div className="form-grid"><Field label="Название организации"><input name="name" maxLength={200} required defaultValue={value ? partnerName(value) : ''} /></Field>
        {customers && <Field label="ИНН"><input name="inn" inputMode="numeric" pattern="[0-9]{10}|[0-9]{12}" maxLength={12} defaultValue={value && 'inn' in value ? value.inn ?? '' : ''} /></Field>}</div>
      <ContactFields row={value} />
    </FormDialog>}
    {confirm && <Confirm action={confirm} onClose={() => setConfirm(undefined)} />}
  </>
}

export function Customers(props: PageProps) {
  const id = Number(props.segment)
  if (id > 0) return <CustomerOrders token={props.token} id={id} />
  return <Partners {...props} customers />
}
export function Suppliers(props: PageProps) { return <Partners {...props} customers={false} /> }
