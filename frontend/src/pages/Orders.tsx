import { ArrowLeft, ArrowRight, Pencil, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { api, withQuery } from '../api'
import { Lines, WarehouseField, warehouseValue, type LineDraft } from '../components/Lines'
import { useApi, useLookup } from '../hooks'
import { day, indexBy, moment, money, optional, orderStatuses, period, text, tones } from '../presentation'
import type { Customer, Order, OrderDetail, OrderHistory, OrderLine, OrderListRow, OrderStatus, Product, User } from '../types'
import { Badge, ButtonIcon, Confirm, Empty, Facts, Field, Filters, FormDialog, Heading, PagedTable, Result, SearchInput, Table, usePage, type Confirmation } from '../ui'
import { navigate, type PageProps } from '../workspace'

function StatusOptions() { return <>{Object.entries(orderStatuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</> }

function OrderFields({ customers, order }: { customers: Customer[]; order?: Order }) {
  return <div className="form-grid">
    <Field label="Клиент"><select name="customer_id" required defaultValue={order?.customer_id ?? ''}><option value="">Выберите организацию</option>
      {customers.map(customer => <option key={customer.id} value={customer.id}>{customer.company_name}</option>)}</select></Field>
    <WarehouseField initial={order?.warehouse_id} />
    <Field label="Комментарий"><textarea name="comment" rows={2} maxLength={4000} defaultValue={order?.comment ?? ''} /></Field>
  </div>
}

function OrderList({ token, user, notify, segment }: PageProps) {
  const page = usePage()
  const manage = user.role !== 'warehouse_keeper'
  const customers = useLookup<Customer>('/customers', token, manage)
  const orders = useApi<OrderListRow[]>(withQuery('/orders', { ...page.query, ...period(page.filters) }), token)
  const [creating, setCreating] = useState(segment === 'new' && manage)
  const [lines, setLines] = useState<LineDraft[]>([])
  const products = useLookup<Product>('/products?is_active=true', token, creating)

  function closeCreate() {
    setCreating(false)
    if (window.location.hash === '#/orders/new') navigate('/orders')
  }

  return <>
    <Heading title="Заказы" description="Оптовые заказы: от черновика до отгрузки.">
      {manage && <button className="button primary" onClick={() => { setLines([]); setCreating(true) }}><Plus size={18} />Создать заказ</button>}
    </Heading>
    <section className="panel data-panel">
      <Filters onApply={page.apply}>
        <SearchInput placeholder="Номер заказа" />
        {manage && <Field label="Клиент"><select name="customer_id"><option value="">Все клиенты</option>{customers.data?.map(row => <option value={row.id} key={row.id}>{row.company_name}</option>)}</select></Field>}
        <Field label="Статус"><select name="status"><option value="">Все статусы</option><StatusOptions /></select></Field>
        <Field label="Дата с"><input type="date" name="date_from" /></Field><Field label="Дата по"><input type="date" name="date_to" /></Field>
      </Filters>
      <Result resource={orders}>{rows => <PagedTable rows={rows} rowKey={row => row.id} page={page.page} setPage={page.setPage} columns={[
        { key: 'id', title: 'Номер заказа', render: row => <a className="name-link" href={`#/orders/${row.id}`}>{row.order_number}</a> },
        { key: 'company', title: 'Клиент', render: row => row.customer_name },
        { key: 'date', title: 'Дата создания', render: row => day(row.created_at) },
        { key: 'items', title: 'Позиций', align: 'right', render: row => row.item_count },
        { key: 'amount', title: 'Стоимость', align: 'right', render: row => <strong>{money(row.total_amount)}</strong> },
        { key: 'status', title: 'Статус', render: row => <Badge tone={tones[row.status]}>{orderStatuses[row.status]}</Badge> },
        { key: 'open', title: 'Действия', render: row => <a className="icon-button" href={`#/orders/${row.id}`} aria-label={`Открыть ${row.order_number}`}><ArrowRight size={17} /></a> },
      ]} />}</Result>
    </section>
    {creating && <FormDialog title="Создать заказ" wide onClose={closeCreate} canSubmit={Boolean(customers.data && products.data)} save={async data => {
      const row = await api<OrderDetail>('/orders', { token, method: 'POST', data: {
        customer_id: Number(data.get('customer_id')), warehouse_id: warehouseValue(data), comment: optional(data, 'comment'),
        items: lines.map(line => ({ product_id: Number(line.product), quantity: Number(line.quantity) })),
      } })
      notify('Заказ создан')
      navigate(`/orders/${row.id}`)
    }}>
      <Result resource={customers}>{rows => <OrderFields customers={rows} />}</Result>
      <Result resource={products}>{rows => <Lines rows={lines} setRows={setLines} products={rows} />}</Result>
    </FormDialog>}
  </>
}

const steps: Partial<Record<OrderStatus, { slug: string; label: string; message: string; permission: 'office' | 'warehouse' }>> = {
  draft: { slug: 'confirm', label: 'Подтвердить заказ', message: 'Товарные позиции будут зарезервированы на складе.', permission: 'office' },
  confirmed: { slug: 'start-picking', label: 'Начать комплектование', message: 'Заказ будет передан в комплектование.', permission: 'warehouse' },
  picking: { slug: 'complete-picking', label: 'Завершить комплектование', message: 'Убедитесь, что все позиции собраны. Заказ перейдёт в готовые к отгрузке.', permission: 'warehouse' },
  ready_to_ship: { slug: 'ship', label: 'Отгрузить', message: 'Будут списаны товары и резерв заказа. Проверьте состав перед отгрузкой.', permission: 'warehouse' },
}

function OrderCard({ id, token, user, notify }: PageProps & { id: number }) {
  const path = `/orders/${id}`
  const manage = user.role !== 'warehouse_keeper'
  const fulfil = user.role !== 'manager'
  const order = useApi<OrderDetail>(path, token)
  const customer = useApi<Customer>(`/customers/${order.data?.customer_id}`, token, manage && Boolean(order.data))
  const products = useLookup<Product>('/products', token)
  const audit = useApi<OrderHistory[]>(`${path}/history`, token, manage)
  const people = useLookup<User>('/users', token, user.role === 'admin')
  const [dialog, setDialog] = useState<'meta' | 'add' | OrderLine | null>(null)
  const customers = useLookup<Customer>('/customers', token, dialog === 'meta')
  const names = indexBy(products.data)
  const peopleById = indexBy(people.data)
  const [confirm, setConfirm] = useState<Confirmation>()
  const [selected, setSelected] = useState('')
  const [quantity, setQuantity] = useState('1')
  const refresh = (message: string) => {
    order.retry()
    audit.retry()
    notify(message)
  }

  function runStep(slug: string, label: string, message: string, cancel = false) {
    setConfirm({
      title: `${label}?`, message, reason: cancel, danger: cancel,
      save: async data => {
        await api(`${path}/${slug}`, { token, method: 'POST', data: cancel ? { reason: text(data, 'reason') } : undefined })
        if (slug === 'ship' && user.role === 'warehouse_keeper') {
          notify('Заказ отгружен')
          navigate('/orders')
        } else refresh('Статус заказа обновлён')
      },
    })
  }
  return <Result resource={order}>{row => {
    const step = steps[row.status]
    const canEdit = manage && row.status === 'draft'
    const canCancel = manage && Boolean(step)
    const canAdvance = step && (step.permission === 'office' ? manage : fulfil)
    const existing = new Set(row.items.map(item => item.product_id))
    return <>
      <a className="back-link" href="#/orders"><ArrowLeft size={17} />Все заказы</a>
      <Heading title={row.order_number} description={`Оптовый заказ от ${day(row.created_at)}`}>
        {canEdit && <button className="button secondary" onClick={() => setDialog('meta')}><Pencil size={16} />Редактировать</button>}
        {canCancel && <button className="button secondary" onClick={() => runStep('cancel', 'Отменить заказ', 'Если у заказа есть резерв, он будет освобождён.', true)}>Отменить заказ</button>}
        {canAdvance && <button className="button primary" onClick={() => runStep(step.slug, step.label, step.message)}>{step.label}</button>}
      </Heading>
      <div className="detail-grid">
        <section className="panel pad-panel"><div className="detail-title"><h2>Сведения о заказе</h2><span data-testid="order-status"><Badge tone={tones[row.status]}>{orderStatuses[row.status]}</Badge></span></div>
          <Facts values={[
            ['Клиент', customer.data?.company_name ?? `Клиент №${row.customer_id}`],
            ['ИНН', customer.data?.inn], ['Контактное лицо', customer.data?.contact_person],
            ['Склад', `№${row.warehouse_id}`], ['Создан', moment(row.created_at)], ['Подтверждён', moment(row.confirmed_at)],
            ['Отгружен', moment(row.shipped_at)], ['Комментарий', row.comment],
          ]} />
        </section>
        <section className="panel pad-panel total-panel"><h2>Стоимость заказа</h2><strong>{money(row.total_amount)}</strong><p>Товарных позиций: {row.items.length}</p></section>
      </div>
      <section className="panel data-panel section-space"><div className="section-heading"><h2>Товарные позиции</h2>
        {canEdit && <button className="button secondary" onClick={() => { setSelected(''); setQuantity('1'); setDialog('add') }}><Plus size={17} />Добавить позицию</button>}</div>
        <Table rows={row.items} rowKey={item => item.id} columns={[
          { key: 'product', title: 'Товар', render: item => <strong>{names.get(item.product_id)?.name ?? `Товар №${item.product_id}`}</strong> },
          { key: 'sku', title: 'Артикул', render: item => <span className="mono">{names.get(item.product_id)?.sku ?? '—'}</span> },
          { key: 'count', title: 'Количество', align: 'right', render: item => item.quantity },
          { key: 'price', title: 'Цена за единицу', align: 'right', render: item => money(item.unit_price) },
          { key: 'total', title: 'Стоимость позиции', align: 'right', render: item => <strong>{money(item.line_total)}</strong> },
          ...(canEdit ? [{ key: 'actions', title: 'Действия', render: (item: OrderLine) => <div className="row-actions">
            <ButtonIcon icon={Pencil} label="Изменить количество" onClick={() => setDialog(item)} />
            <ButtonIcon icon={Trash2} label="Удалить позицию" danger onClick={() => setConfirm({
              title: 'Удалить позицию?', message: names.get(item.product_id)?.name ?? `Товар №${item.product_id}`, danger: true,
              save: async () => { await api(`${path}/items/${item.id}`, { token, method: 'DELETE' }); refresh('Позиция удалена') },
            })} /></div> }] : []),
        ]} />
      </section>
      {manage && <section className="panel data-panel section-space"><div className="section-heading"><h2>История статусов</h2></div>
        <Result resource={audit}>{rows => rows.length ? <ol className="timeline" data-testid="order-history">{rows.map(entry => <li key={entry.id}>
          <div><Badge tone={tones[entry.new_status]}>{orderStatuses[entry.new_status]}</Badge><strong>{moment(entry.changed_at)}</strong></div>
          <p>{peopleById.get(entry.changed_by)?.full_name ?? `Пользователь №${entry.changed_by}`}{entry.comment ? ` · ${entry.comment}` : ''}</p>
        </li>)}</ol> : <Empty text="Статус ещё не менялся" />}</Result>
      </section>}
      {dialog === 'meta' && <FormDialog title="Редактировать заказ" wide onClose={() => setDialog(null)} canSubmit={Boolean(customers.data)} save={async data => {
        await api(path, { token, method: 'PATCH', data: {
          customer_id: Number(data.get('customer_id')), warehouse_id: warehouseValue(data) ?? row.warehouse_id, comment: optional(data, 'comment'),
        } })
        refresh('Заказ обновлён')
      }}><Result resource={customers}>{rows => <OrderFields customers={rows} order={row} />}</Result></FormDialog>}
      {dialog === 'add' && <FormDialog title="Добавить позицию" onClose={() => setDialog(null)} canSubmit={Boolean(products.data)} save={async data => {
        await api(`${path}/items`, { token, method: 'POST', data: { product_id: Number(data.get('product_id')), quantity: Number(data.get('quantity')) } })
        refresh('Позиция добавлена')
      }}>
        <Result resource={products}>{rows => <Field label="Товар"><select name="product_id" required value={selected} onChange={event => setSelected(event.target.value)}><option value="">Выберите товар</option>
          {rows.filter(product => product.is_active && !existing.has(product.id)).map(product => <option value={product.id} key={product.id}>{product.sku} · {product.name}</option>)}</select></Field>}</Result>
        <Field label="Количество"><input name="quantity" required type="number" min="1" step="1" value={quantity} onChange={event => setQuantity(event.target.value)} /></Field>
        {selected && <p className="muted">Оптовая цена: {money(names.get(Number(selected))?.wholesale_price ?? '0')}</p>}
      </FormDialog>}
      {typeof dialog === 'object' && dialog !== null && <FormDialog title="Изменить количество" onClose={() => setDialog(null)} save={async data => {
        await api(`${path}/items/${dialog.id}`, { token, method: 'PATCH', data: { quantity: Number(data.get('quantity')) } })
        refresh('Количество обновлено')
      }}><Field label="Количество"><input name="quantity" required type="number" min="1" step="1" defaultValue={dialog.quantity} /></Field></FormDialog>}
      {confirm && <Confirm action={confirm} onClose={() => setConfirm(undefined)} />}
    </>
  }}</Result>
}

export function Orders(props: PageProps) {
  const id = Number(props.segment)
  if (id > 0) return <OrderCard {...props} id={id} />
  return <OrderList {...props} />
}
