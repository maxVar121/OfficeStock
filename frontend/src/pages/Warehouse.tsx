import { ArrowDownRight, History, MinusCircle, PencilLine } from 'lucide-react'
import { useState } from 'react'
import { api, withQuery } from '../api'
import { useApi, useLookup } from '../hooks'
import { count, indexBy, moment, movementTypes, period, signed, text } from '../presentation'
import type { Category, Movement, Product, Stock, User } from '../types'
import { Badge, ButtonIcon, Field, Filters, FormDialog, Heading, PagedTable, Result, SearchInput, usePage } from '../ui'
import type { PageProps } from '../workspace'

export function Warehouse({ token, user, search, notify }: PageProps) {
  const low = search.get('low') === '1'
  const page = usePage()
  const endpoint = low ? '/warehouse/low-stock' : '/warehouse/stocks'
  const stock = useApi<Stock[]>(withQuery(endpoint, page.query), token)
  const categories = useLookup<Category>('/categories', token)
  const names = indexBy(categories.data)
  const canOperate = user.role !== 'manager'
  const [operation, setOperation] = useState<{ stock: Stock; kind: 'write-off' | 'adjust' }>()
  return <>
    <Heading title={low ? 'Низкие остатки' : 'Складские остатки'} description="Фактическое наличие, резерв и доступное к продаже количество.">
      <a className="button secondary" href={low ? '#/warehouse' : '#/warehouse?low=1'}><ArrowDownRight size={17} />{low ? 'Все остатки' : 'Низкие остатки'}</a>
    </Heading>
    <section className="panel data-panel">
      <Filters onApply={filters => {
        if (page.page === 0 && withQuery(endpoint, filters) === withQuery(endpoint, page.filters)) {
          stock.retry()
        }
        page.apply(filters)
      }}>
        <SearchInput placeholder="Название или артикул" />
        <Field label="Категория"><select name="category_id"><option value="">Все категории</option>{categories.data?.map(row => <option value={row.id} key={row.id}>{row.name}</option>)}</select></Field>
        <Field label="Склад"><input type="number" min="1" name="warehouse_id" placeholder="Основной (MAIN)" /></Field>
        <Field label="Фильтр наличия"><select name="out_of_stock"><option value="">Все остатки</option><option value="true">Нет в наличии</option><option value="false">В наличии</option></select></Field>
        {!low && <Field label="Порог"><select name="low_stock"><option value="">Любой остаток</option><option value="true">Низкий остаток</option><option value="false">Достаточный</option></select></Field>}
        <Field label="Сортировка"><select name="sort_by"><option value="quantity_available">Доступное количество</option><option value="quantity_on_hand">Фактическое количество</option></select></Field>
        <Field label="Порядок"><select name="sort_order"><option value="asc">По возрастанию</option><option value="desc">По убыванию</option></select></Field>
      </Filters>
      <Result resource={stock}>{rows => <PagedTable rows={rows} rowKey={row => row.product_id} page={page.page} setPage={page.setPage} columns={[
        { key: 'name', title: 'Товар', render: row => <strong>{row.name}</strong> },
        { key: 'sku', title: 'Артикул', render: row => <span className="mono">{row.sku}</span> },
        { key: 'category', title: 'Категория', render: row => names.get(row.category_id)?.name ?? `№${row.category_id}` },
        { key: 'hand', title: 'Факт', align: 'right', render: row => count(row.quantity_on_hand) },
        { key: 'reserved', title: 'Резерв', align: 'right', render: row => count(row.quantity_reserved) },
        { key: 'available', title: 'Доступно', align: 'right', render: row => <strong>{count(row.quantity_available)}</strong> },
        { key: 'min', title: 'Минимум', align: 'right', render: row => count(row.min_stock) },
        { key: 'status', title: 'Наличие', render: row => row.quantity_available === 0 ? <Badge tone="red">Нет в наличии</Badge> :
          row.quantity_available <= row.min_stock ? <Badge tone="gold">Низкий остаток</Badge> : <Badge tone="green">Достаточно</Badge> },
        ...(canOperate ? [{ key: 'actions', title: 'Действия', render: (row: Stock) => <div className="row-actions">
          {row.quantity_available > 0 && <ButtonIcon icon={MinusCircle} label="Списать товар" danger onClick={() => setOperation({ kind: 'write-off', stock: row })} />}
          <ButtonIcon icon={PencilLine} label="Скорректировать остаток" onClick={() => setOperation({ kind: 'adjust', stock: row })} />
          <a className="icon-button" href={`#/movements?product_id=${row.product_id}`} title="История товара" aria-label="История товара"><History size={17} /></a>
        </div> }] : []),
      ]} />}</Result>
    </section>
    {operation && <StockOperation operation={operation} token={token} close={() => setOperation(undefined)} saved={(message) => {
      stock.retry()
      notify(message)
    }} />}
  </>
}

function StockOperation({ operation, token, close, saved }: {
  operation: { stock: Stock; kind: 'write-off' | 'adjust' }; token: string; close: () => void; saved: (message: string) => void
}) {
  const { stock, kind } = operation
  const writeOff = kind === 'write-off'
  return <FormDialog title={writeOff ? 'Списать товар' : 'Скорректировать остаток'}
    submit={writeOff ? 'Списать' : 'Скорректировать'} danger={writeOff} onClose={close} save={async data => {
      const quantity = Number(data.get('quantity'))
      await api(writeOff ? '/warehouse/write-offs' : '/warehouse/adjustments', {
        token, method: 'POST', data: {
          product_id: stock.product_id, warehouse_id: stock.warehouse_id, reason: text(data, 'reason'),
          ...(writeOff ? { quantity } : { quantity_on_hand: quantity }),
        },
      })
      saved(writeOff ? 'Товар списан' : 'Остаток скорректирован')
    }}>
    <p>{stock.name} · {stock.sku}</p>
    <p className="muted">Доступно {count(stock.quantity_available)}, в резерве {count(stock.quantity_reserved)}</p>
    <Field label={writeOff ? 'Количество' : 'Фактический остаток'}>
      <input name="quantity" type="number" step={1} required min={writeOff ? 1 : stock.quantity_reserved}
        max={writeOff ? stock.quantity_available : 2147483647}
        defaultValue={writeOff ? 1 : stock.quantity_on_hand} />
    </Field>
    <Field label="Причина"><textarea name="reason" required maxLength={4000} rows={3} /></Field>
  </FormDialog>
}

export function Movements({ token, user, search }: PageProps) {
  const selectedProduct = search.get('product_id') ?? ''
  const page = usePage({ product_id: selectedProduct })
  const movements = useApi<Movement[]>(withQuery('/warehouse/movements', { ...page.query, ...period(page.filters) }), token)
  const products = useLookup<Product>('/products', token)
  const users = useLookup<User>('/users', token, user.role === 'admin')
  const labels = indexBy(products.data)
  const actors = indexBy(users.data)
  const [query, setQuery] = useState('')
  const [picked, setPicked] = useState(selectedProduct)
  const matchingProducts = products.data?.filter(product => product.id === Number(picked) ||
    !query || `${product.sku} ${product.name}`.toLowerCase().includes(query.toLowerCase()))
  return <>
    <Heading title="История операций" description="Журнал складских движений и документов-оснований." />
    <section className="panel data-panel">
      <Filters onApply={filters => {
        const onlyMatch = query.trim() && !picked && matchingProducts?.length === 1 ? String(matchingProducts[0].id) : ''
        const nextId = Object.keys(filters).length ? filters.product_id || onlyMatch : ''
        setPicked(nextId)
        page.apply({ ...filters, product_id: nextId })
        setQuery('')
      }}>
        <Field label="Найти товар в списке"><input type="search" value={query} onChange={event => setQuery(event.target.value)} placeholder="Название или артикул" /></Field>
        <Field label="Товар"><select name="product_id" value={picked} onChange={event => setPicked(event.target.value)}><option value="">Все товары</option>{picked && !labels.has(Number(picked)) && <option value={picked}>Товар №{picked}</option>}{matchingProducts?.map(product => <option key={product.id} value={product.id}>{product.sku} · {product.name}</option>)}</select></Field>
        <Field label="Операция"><select name="movement_type"><option value="">Все операции</option>{Object.entries(movementTypes).map(([key, label]) => <option value={key} key={key}>{label}</option>)}</select></Field>
        <Field label="Дата с"><input name="date_from" type="date" /></Field><Field label="Дата по"><input name="date_to" type="date" /></Field>
      </Filters>
      <Result resource={movements}>{rows => <PagedTable rows={rows} rowKey={row => row.id} page={page.page} setPage={page.setPage} columns={[
        { key: 'date', title: 'Дата и время', render: row => moment(row.created_at) },
        { key: 'product', title: 'Товар', render: row => <strong>{labels.get(row.product_id)?.name ?? `Товар №${row.product_id}`}</strong> },
        { key: 'sku', title: 'Артикул', render: row => <span className="mono">{labels.get(row.product_id)?.sku ?? '—'}</span> },
        { key: 'type', title: 'Операция', render: row => <Badge tone="blue">{movementTypes[row.movement_type]}</Badge> },
        { key: 'fact', title: 'Изменение факта', align: 'right', render: row => signed(row.quantity_delta) },
        { key: 'reserved', title: 'Изменение резерва', align: 'right', render: row => signed(row.reserved_delta) },
        { key: 'document', title: 'Документ', render: row => row.goods_receipt_id ? <a className="name-link" href={`#/receipts/${row.goods_receipt_id}`}>Поступление №{row.goods_receipt_id}</a> : row.sales_order_id ? (user.role === 'admin' ? <a className="name-link" href={`#/orders/${row.sales_order_id}`}>Заказ №{row.sales_order_id}</a> : `Заказ №${row.sales_order_id}`) : '—' },
        { key: 'who', title: 'Исполнитель', render: row => row.performed_by ? actors.get(row.performed_by)?.full_name ?? `Пользователь №${row.performed_by}` : '—' },
        { key: 'reason', title: 'Комментарий', render: row => row.reason ?? '—' },
      ]} />}</Result>
    </section>
  </>
}
