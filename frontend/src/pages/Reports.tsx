import { Download } from 'lucide-react'
import { useState } from 'react'
import { MetricCards, PeriodFields, ReportChart } from '../components/ReportVisuals'
import { useApi, useLookup, useMutation } from '../hooks'
import { count, moment, money, movementTypes, orderStatuses, signed, tones } from '../presentation'
import { exportReport, reportPath, reportPeriod, type ReportPage, type ReportRow, type ReportType, type StockState } from '../reportApi'
import type { Role } from '../types'
import { Badge, Field, Filters, Heading, PAGE_SIZE, Pager, Problem, Result, SearchInput, Table, usePage, type Column } from '../ui'
import type { PageProps } from '../workspace'

type Option = { id: number; name: string }
type Filter = 'customer' | 'supplier' | 'warehouse' | 'category' | 'product' | 'movement' | 'stock' | 'top' | 'order'
type Definition = {
  title: string; description: string; filters: Filter[]; columns: Column<ReportRow>[]
  sort?: [string, string][]; roles: Role[]; current?: boolean; ascending?: boolean
}

const office: Role[] = ['admin', 'manager']
const warehouse: Role[] = ['admin', 'warehouse_keeper']
const states: Record<StockState, { title: string; tone: string }> = {
  sufficient: { title: 'Достаточно', tone: 'green' },
  low: { title: 'Низкий остаток', tone: 'gold' },
  empty: { title: 'Нет в наличии', tone: 'red' },
}
const dateLabel = new Intl.DateTimeFormat('ru-RU', { timeZone: 'UTC', day: 'numeric', month: 'short' })
const monthLabel = new Intl.DateTimeFormat('ru-RU', { timeZone: 'UTC', month: 'short', year: '2-digit' })

function column(field: keyof ReportRow, title: string, format: 'text' | 'number' | 'money' | 'datetime' | 'signed' = 'text'): Column<ReportRow> {
  return { key: field, title, align: ['number', 'money', 'signed'].includes(format) ? 'right' : undefined,
    render: row => {
      const value = row[field]
      if (value === undefined || value === null || value === '') return '—'
      if (format === 'money') return money(value)
      if (format === 'number') return count(Number(value))
      if (format === 'signed') return signed(Number(value))
      if (format === 'datetime') return moment(String(value))
      return value
    } }
}

const salesColumns = [
  column('order_number', 'Номер заказа'), column('customer', 'Организация-клиент'), column('created_at', 'Дата создания', 'datetime'),
  column('shipped_at', 'Дата отгрузки', 'datetime'), column('units', 'Единиц', 'number'), column('amount', 'Стоимость заказа', 'money'),
]
const stockColumns: Column<ReportRow>[] = [
  column('sku', 'Артикул'), column('name', 'Товар'), column('category', 'Категория'),
  column('quantity_on_hand', 'Фактический остаток', 'number'), column('quantity_reserved', 'Резерв', 'number'),
  column('quantity_available', 'Доступно', 'number'), column('min_stock', 'Минимум', 'number'),
  { key: 'state', title: 'Состояние', render: row => row.state && <Badge tone={states[row.state].tone}>{states[row.state].title}</Badge> },
]
const analyticsColumns = [
  column('units', 'Единиц', 'number'), column('order_count', 'Отгруженных заказов', 'number'), column('amount', 'Стоимость продаж', 'money'),
]
const salesSort: [string, string][] = [['shipped_at', 'Дата отгрузки'], ['created_at', 'Дата создания'], ['amount', 'Стоимость'], ['units', 'Количество'], ['customer', 'Клиент']]
const analyticsSort: [string, string][] = [['amount', 'Стоимость продаж'], ['units', 'Количество единиц'], ['order_count', 'Количество заказов']]
const stockSettings: Pick<Definition, 'current' | 'ascending' | 'filters' | 'columns' | 'sort'> = {
  current: true, ascending: true, filters: ['warehouse', 'category', 'stock'], columns: stockColumns,
  sort: [['quantity_available', 'Доступное количество'], ['quantity_on_hand', 'Фактическое количество'],
    ['quantity_reserved', 'Резерв'], ['min_stock', 'Минимальный остаток'], ['name', 'Название'], ['sku', 'Артикул']],
}
const definitions: Record<ReportType, Definition> = {
  sales: { title: 'Продажи', description: 'Количество и стоимость отгруженных заказов за выбранный период.',
    roles: office, filters: ['customer', 'warehouse'], columns: salesColumns, sort: salesSort },
  orders: { title: 'Реестр заказов', description: 'Заказы по дате создания с фильтрами по клиенту, складу и статусу.',
    roles: office, filters: ['customer', 'warehouse', 'order'],
    sort: [['created_at', 'Дата создания'], ['order_number', 'Номер заказа'], ['status', 'Статус'], ['amount', 'Стоимость'], ['units', 'Количество']],
    columns: [...salesColumns.slice(0, 3),
      { key: 'status', title: 'Статус', render: row => row.status && <Badge tone={tones[row.status]}>{orderStatuses[row.status]}</Badge> },
      ...salesColumns.slice(4)] },
  stocks: { ...stockSettings, title: 'Складские остатки', description: 'Фактическое, зарезервированное и доступное количество на выбранном складе.',
    roles: ['admin', 'manager', 'warehouse_keeper'] },
  'low-stock': { ...stockSettings, title: 'Низкие остатки', description: 'Товары, у которых доступное количество достигло минимального остатка или опустилось ниже.',
    roles: warehouse },
  receipts: { title: 'Поступления', description: 'Проведённые поступления по дате проведения и закупочной стоимости.',
    roles: warehouse, filters: ['supplier', 'warehouse'], sort: [['posted_at', 'Дата проведения'], ['supplier', 'Поставщик'], ['units', 'Количество'], ['amount', 'Закупочная стоимость']],
    columns: [column('receipt_number', 'Номер документа'), column('supplier', 'Поставщик'), column('posted_at', 'Дата проведения', 'datetime'),
      column('positions', 'Позиций', 'number'), column('units', 'Единиц', 'number'), column('amount', 'Закупочная стоимость', 'money')] },
  shipments: { title: 'Отгрузки', description: 'Выполненные отгрузки и сотрудники, оформившие их.',
    roles: warehouse, filters: ['customer', 'warehouse'], sort: salesSort.filter(([key]) => key !== 'created_at'),
    columns: salesColumns.filter(item => item.key !== 'created_at').concat(column('employee', 'Сотрудник')) },
  movements: { title: 'Движение товаров', description: 'Операции из складского журнала с документами и изменениями остатков.',
    roles: warehouse, filters: ['product', 'category', 'warehouse', 'movement'],
    sort: [['created_at', 'Дата операции'], ['product', 'Товар'], ['quantity_delta', 'Изменение остатка'], ['reserved_delta', 'Изменение резерва']],
    columns: [column('created_at', 'Дата и время', 'datetime'), column('product', 'Товар'), column('sku', 'Артикул'),
      { key: 'movement_type', title: 'Операция', render: row => row.movement_type ? movementTypes[row.movement_type] : '—' },
      column('quantity_delta', 'Изменение остатка', 'signed'), column('reserved_delta', 'Изменение резерва', 'signed'),
      column('document', 'Документ-основание'), column('employee', 'Сотрудник'), column('reason', 'Комментарий')] },
  'top-products': { title: 'Популярные товары', description: 'Рейтинг товаров по отгруженным единицам или стоимости продаж.',
    roles: office, filters: ['top', 'category', 'warehouse'], sort: [['units', 'Количество единиц'], ['amount', 'Стоимость продаж']],
    columns: [column('sku', 'Артикул'), column('name', 'Товар'), column('category', 'Категория'), ...analyticsColumns] },
  customers: { title: 'Продажи по клиентам', description: 'Объём отгруженных заказов по организациям-покупателям.',
    roles: office, filters: ['customer', 'warehouse'], sort: analyticsSort,
    columns: [column('name', 'Организация-клиент'), ...analyticsColumns, column('average', 'Средняя стоимость заказа', 'money')] },
  'sales-dynamics': { title: 'Динамика продаж', description: 'Стоимость и объём отгрузок по календарным интервалам.',
    roles: office, filters: ['warehouse'], columns: [column('day', 'Начало интервала'), ...analyticsColumns] },
  categories: { title: 'Продажи по категориям', description: 'Распределение отгруженных единиц и стоимости продаж по категориям мебели.',
    roles: office, filters: ['warehouse'], sort: analyticsSort, columns: [column('name', 'Категория'), ...analyticsColumns] },
}

export function Reports({ token, user, notify }: PageProps) {
  const available = (Object.keys(definitions) as ReportType[]).filter(key => definitions[key].roles.includes(user.role))
  const [selected, setSelected] = useState<ReportType>()
  const type = selected ?? available[0]
  return <>
    <Heading title="Отчёты" />
    <div className="report-selector"><Field label="Тип отчёта">
      <select value={type} onChange={event => setSelected(event.target.value as ReportType)}>
        {available.map(key => <option value={key} key={key}>{definitions[key].title}</option>)}
      </select>
    </Field></div>
    <Report key={type} type={type} token={token} notify={notify} />
  </>
}

function Report({ type, token, notify }: { type: ReportType; token: string; notify: PageProps['notify'] }) {
  const config = definitions[type]
  const { page, setPage, filters, apply } = usePage()
  const pageSize = type === 'sales-dynamics' ? 48 : PAGE_SIZE
  const query = config.current ? filters : reportPeriod(filters)
  const result = useApi<ReportPage>(reportPath(type, { ...query, offset: page * pageSize, limit: pageSize }), token)
  const download = useMutation()
  return <>
    <div className="report-heading"><div><h2>{config.title}</h2><p>{config.description}</p></div>
      <button className="button secondary" disabled={download.pending || result.loading || !!result.error} onClick={() => void download.run(async () => {
        await exportReport(type, query, token)
        notify('CSV выгружен')
      })}><Download size={17} />{download.pending ? 'Выгрузка…' : 'Экспорт CSV'}</button>
    </div>
    <ReportFilters config={config} token={token} lowOnly={type === 'low-stock'} onApply={apply} />
    {download.error && <Problem error={download.error} />}
    <Result resource={result}>{data => {
      const metrics = summaryCards(data)
      const chart = chartFor(type, data, filters.sort_by)
      return <>
        <MetricCards metrics={metrics} />
        {chart}
        <section className="panel">
          <Table rows={data.items} columns={config.columns} rowKey={row => row.id ?? row.product_id ?? row.day ?? ''} />
          <Pager page={page} pageSize={pageSize} setPage={setPage} shown={data.items.length} hasNext={(page + 1) * pageSize < data.total} total={data.total} />
        </section>
      </>
    }}</Result>
  </>
}

function ReportFilters({ config, token, lowOnly, onApply }: {
  config: Definition; token: string; lowOnly: boolean; onApply: (fields: Record<string, string>) => void
}) {
  const has = (field: Filter) => config.filters.includes(field)
  const warehouses = useLookup<Option>('/reports/warehouses', token, has('warehouse'))
  const customers = useLookup<Option>('/reports/customer-options', token, has('customer'))
  const suppliers = useLookup<Option>('/suppliers', token, has('supplier'))
  const categories = useLookup<Option>('/categories', token, has('category'))
  const products = useLookup<Option & { sku: string }>('/products', token, has('product'))
  return <>
    <Filters onApply={onApply}>
      {!config.current && <PeriodFields defaultPeriod="year" />}
      {has('warehouse') && <OptionField label="Склад" name="warehouse_id" values={warehouses.data} initial={config.current ? 'Основной склад' : 'Все склады'} />}
      {has('customer') && <OptionField label="Клиент" name="customer_id" values={customers.data} initial="Все клиенты" />}
      {has('supplier') && <OptionField label="Поставщик" name="supplier_id" values={suppliers.data} initial="Все поставщики" />}
      {has('category') && <OptionField label="Категория" name="category_id" values={categories.data} initial="Все категории" />}
      {has('product') && <OptionField label="Товар" name="product_id" values={products.data?.map(product => ({ ...product, name: `${product.sku} · ${product.name}` }))} initial="Все товары" />}
      {has('order') && <>
        <SearchInput placeholder="Номер заказа" />
        <Field label="Статус"><select name="status"><option value="">Все статусы</option>
          {Object.entries(orderStatuses).map(([id, name]) => <option value={id} key={id}>{name}</option>)}
        </select></Field>
      </>}
      {has('movement') && <Field label="Тип операции"><select name="movement_type"><option value="">Все операции</option>
        {Object.entries(movementTypes).map(([id, name]) => <option value={id} key={id}>{name}</option>)}
      </select></Field>}
      {has('stock') && <>
        <SearchInput placeholder="Название или артикул" />
        <Field label="Наличие"><select name="out_of_stock"><option value="">Любое</option><option value="false">В наличии</option><option value="true">Нет в наличии</option></select></Field>
        <Field label="Состояние запаса"><select name="state"><option value="">Все состояния</option>
          {Object.entries(states).filter(([id]) => !lowOnly || id !== 'sufficient').map(([id, state]) =>
            <option value={id} key={id}>{state.title}</option>)}
        </select></Field>
      </>}
      {has('top') && <Field label="Количество товаров"><select name="top" defaultValue="10"><option value="5">Топ 5</option><option value="10">Топ 10</option></select></Field>}
      {config.sort && <>
        <Field label="Сортировка"><select name="sort_by">
          {config.sort.map(([id, name]) => <option value={id} key={id}>{name}</option>)}
        </select></Field>
        <Field label="Порядок"><select name="sort_order" defaultValue={config.ascending ? 'asc' : 'desc'}>
          <option value="desc">По убыванию</option><option value="asc">По возрастанию</option>
        </select></Field>
      </>}
    </Filters>
    {[warehouses, customers, suppliers, categories, products].map((resource, index) => resource.error &&
      <Problem key={index} error={resource.error} retry={resource.retry} />)}
  </>
}

function OptionField({ label, name, values, initial }: { label: string; name: string; values?: Option[]; initial: string }) {
  return <Field label={label}><select name={name}><option value="">{initial}</option>
    {values?.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
  </select></Field>
}

function summaryCards({ totals, total }: ReportPage) {
  if (!totals) return [{ label: 'Записей в отчёте', value: count(total) }]
  const metrics = [
    { key: 'order_count', label: 'Отгруженные заказы' }, { key: 'document_count', label: 'Проведённые поступления' },
    { key: 'products', label: 'Товарных позиций' }, { key: 'units', label: 'Единиц товаров' },
    { key: 'amount', label: totals.document_count === undefined ? 'Стоимость отгруженных заказов' : 'Закупочная стоимость', currency: true },
    { key: 'average', label: 'Средняя стоимость заказа', currency: true }, { key: 'on_hand', label: 'Фактический остаток' },
    { key: 'reserved', label: 'Резерв' }, { key: 'available', label: 'Доступно' },
    { key: 'low', label: 'Требуют пополнения' }, { key: 'empty', label: 'Нет в наличии' },
  ] as const
  return metrics.flatMap(metric => {
    const value = totals[metric.key]
    return value === undefined ? [] : [{ label: metric.label, value: 'currency' in metric ? money(value) : count(Number(value)) }]
  })
}

function chartFor(type: ReportType, data: ReportPage, sortBy?: string) {
  if (type !== 'sales-dynamics' && type !== 'categories' && type !== 'top-products') return null
  const byUnits = type === 'top-products' && sortBy !== 'amount'
  const bars = data.items.map(row => ({
    label: row.day ? (data.bucket === 'month' ? monthLabel : dateLabel).format(new Date(row.day)) :
      (row.sku ? `${row.name} · ${row.sku}` : row.name ?? ''),
    value: byUnits ? row.units ?? 0 : Number(row.amount ?? 0),
    formatted: byUnits ? count(row.units ?? 0) : money(row.amount ?? '0'),
  }))
  const title = type === 'sales-dynamics' ? 'Динамика продаж' :
    type === 'categories' ? 'Распределение продаж по категориям' :
      byUnits ? 'Популярные товары по количеству' : 'Популярные товары по стоимости'
  return <>{data.bucket && <p className="report-interval">Интервал группировки — {({ day: 'день', week: 'неделя', month: 'месяц' })[data.bucket]}</p>}
    <ReportChart title={title} bars={bars} timeline={type === 'sales-dynamics'} />
  </>
}
