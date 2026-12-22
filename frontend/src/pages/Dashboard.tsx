import { ArrowRight, Building2, ClipboardList, Layers3, PackageCheck, TriangleAlert, Truck } from 'lucide-react'
import { useState } from 'react'
import { withQuery } from '../api'
import { MetricCards, PeriodFields, ReportChart } from '../components/ReportVisuals'
import { useApi } from '../hooks'
import { count, day, moment, money, movementTypes, orderStatuses, tones } from '../presentation'
import { reportPeriod, type DashboardSummary, type MovementRow, type RecentOrder, type StockTotals } from '../reportApi'
import { Badge, Empty, Filters, Heading, Result } from '../ui'
import type { PageProps } from '../workspace'

export function Dashboard({ token, user }: PageProps) {
  const canManageOrders = user.role !== 'warehouse_keeper'
  const canReadMovements = user.role !== 'manager'
  const [filters, setFilters] = useState<Record<string, string>>({})
  const summary = useApi<DashboardSummary>(withQuery('/dashboard/summary', canManageOrders ? reportPeriod(filters, 'month') : {}), token)
  const orders = useApi<RecentOrder[]>('/dashboard/recent-orders', token)
  const movements = useApi<MovementRow[]>('/dashboard/recent-movements', token, canReadMovements)
  return <>
    <Heading title="Обзор" description="Текущие показатели продаж и складского учёта.">
      {canManageOrders && <a className="button primary" href="#/orders/new">Новый заказ<ArrowRight size={16} /></a>}
    </Heading>
    <Result resource={summary}>{data => <MetricCards metrics={[
      { label: 'Активные товары', value: count(data.active_products), icon: Layers3, href: '#/products' },
      { label: 'Фактический остаток, ед.', value: count(data.stock.on_hand), icon: PackageCheck, href: '#/warehouse' },
      { label: 'Зарезервировано, ед.', value: count(data.stock.reserved) },
      { label: 'Доступно, ед.', value: count(data.stock.available) },
      { label: 'Требуют пополнения', value: count(data.stock.low), icon: TriangleAlert, href: '#/warehouse?low=1' },
      { label: 'Нет доступного запаса', value: count(data.stock.empty) },
      ...(data.customers === null ? [] : [{ label: 'Организации-клиенты', value: count(data.customers), icon: Building2, href: '#/customers' }]),
      ...(data.suppliers === null ? [] : [{ label: 'Поставщики', value: count(data.suppliers), icon: Truck, href: '#/suppliers' }]),
      { label: 'Заказы в работе', value: count(data.orders_in_progress), icon: ClipboardList, href: '#/orders' },
      { label: 'Ожидают отгрузки', value: count(data.orders_ready), icon: Truck },
    ]} />}</Result>
    {canManageOrders && <section className="dashboard-sales">
      <div className="report-heading"><h2>Продажи за период</h2><a className="text-link" href="#/reports">Все отчёты <ArrowRight size={15} /></a></div>
      <div className="panel report-filter-panel"><Filters onApply={setFilters}><PeriodFields defaultPeriod="month" /></Filters></div>
      <Result resource={summary}>{({ sales }) => sales && <MetricCards metrics={[
        { label: 'Отгруженные заказы', value: count(sales.order_count) },
        { label: 'Стоимость отгруженных заказов', value: money(sales.amount) },
        { label: 'Средняя стоимость заказа', value: money(sales.average) },
      ]} />}</Result>
    </section>}
    <div className="dashboard-grid">
      <section className="panel recent-panel"><div className="section-heading">
        <div><h2>Последние заказы</h2><p>Заказы по дате создания</p></div>
        <a className="text-link" href="#/orders">Все заказы <ArrowRight size={15} /></a></div>
        <Result resource={orders}>{rows => rows.length ? <div className="recent-list">{rows.map(order =>
          <a key={order.id} href={`#/orders/${order.id}`} aria-label={order.order_number} className="recent-row">
            <span className="recent-icon"><ClipboardList size={18} /></span>
            <span className="recent-name"><strong>{order.order_number}</strong><small>{order.customer}</small></span>
            <span className="recent-date">{day(order.created_at)}</span>
            <strong className="recent-money">{order.amount === null ? '—' : money(order.amount)}</strong>
            <Badge tone={tones[order.status]}>{orderStatuses[order.status]}</Badge>
          </a>)}</div> : <Empty />}</Result>
      </section>
      <section className="panel balance-panel"><div className="section-heading"><div><h2>Состояние остатков</h2><p>По доступному количеству</p></div></div>
        <Result resource={summary}>{({ stock }) => <StockBalance stock={stock} />}</Result>
      </section>
      <section className="panel"><div className="section-heading"><div><h2>Требуют пополнения</h2><p>Доступное количество на уровне порога или ниже</p></div>
        <a className="text-link" href="#/warehouse?low=1">Остатки <ArrowRight size={15} /></a>
        </div><Result resource={summary}>{data => data.low_stock.length ? <div className="low-list">{data.low_stock.map(row =>
          <div key={row.product_id} className="low-row"><span><strong>{row.name}</strong><small>{row.sku}</small></span>
          <span>Доступно <strong>{count(row.quantity_available)}</strong></span><span>Минимум <strong>{count(row.min_stock)}</strong></span></div>
        )}</div> : <Empty text="Низких остатков нет" />}</Result>
      </section>
      <Result resource={summary}>{data => <ReportChart title="Заказы по статусам"
        bars={Object.entries(orderStatuses).flatMap(([key, label]) => {
          const value = data.order_statuses[key as keyof typeof orderStatuses]
          return value === undefined ? [] : [{ label, value }]
        })} />}</Result>
      {canReadMovements && <section className="panel low-panel"><div className="section-heading"><div><h2>Последние складские операции</h2></div>
        <a className="text-link" href="#/movements">Журнал <ArrowRight size={15} /></a></div>
        <Result resource={movements}>{rows => rows.length ? <div className="low-list">{rows.map(row =>
          <div key={row.id} className="low-row"><span><strong>{row.product}</strong><small>{row.sku}</small></span>
            <span>{movementTypes[row.movement_type]}</span><span>{moment(row.created_at)}</span></div>
        )}</div> : <Empty />}</Result>
      </section>}
    </div>
  </>
}

function StockBalance({ stock }: { stock: StockTotals }) {
  if (!stock.products) return <Empty />
  const sufficient = stock.products - stock.low
  const lowAvailable = stock.low - stock.empty
  const firstStop = sufficient / stock.products * 100
  const secondStop = (sufficient + lowAvailable) / stock.products * 100
  return <div className="balance-content">
    <div className="donut" role="img" aria-label={`Достаточно ${sufficient}, мало ${lowAvailable}, отсутствует ${stock.empty}`}
      style={{ background: `conic-gradient(var(--blue) 0% ${firstStop}%, #e8ad56 ${firstStop}% ${secondStop}%, #e5e9f2 ${secondStop}% 100%)` }}>
      <div><strong>{count(stock.products)}</strong><small>позиций</small></div>
    </div>
    <ul className="chart-legend"><li><i />Достаточно <strong>{count(sufficient)}</strong></li>
      <li><i />Мало в наличии <strong>{count(lowAvailable)}</strong></li><li><i />Нет в наличии <strong>{count(stock.empty)}</strong></li></ul>
  </div>
}
