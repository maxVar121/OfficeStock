import { ArrowDownRight, Ban, Boxes, ChartNoAxesColumn, ClipboardList, PackageCheck, TriangleAlert, type LucideIcon } from 'lucide-react'
import { count } from '../presentation'
import { Empty, Field } from '../ui'
import { useState, type CSSProperties } from 'react'

export function PeriodFields({ defaultPeriod }: { defaultPeriod: 'month' | 'year' }) {
  const [selected, setSelected] = useState<string>(defaultPeriod)
  const [start, setStart] = useState('')
  return <>
    <Field label="Период"><select name="period" value={selected} onChange={event => setSelected(event.target.value)}>
      <option value="today">Сегодня</option><option value="week">Текущая неделя</option>
      <option value="month">Текущий месяц</option><option value="year">Текущий год</option>
      <option value="custom">Произвольный период</option>
    </select></Field>
    {selected === 'custom' && <>
      <Field label="Дата начала"><input type="date" name="date_from" required value={start} onChange={event => setStart(event.target.value)} /></Field>
      <Field label="Дата окончания"><input type="date" name="date_to" required min={start || undefined} /></Field>
    </>}
  </>
}

type Metric = { label: string; value: string; icon?: LucideIcon; href?: string }
const metricIcons = [Boxes, PackageCheck, ClipboardList, ChartNoAxesColumn, TriangleAlert, Ban]

export function MetricCards({ metrics }: { metrics: Metric[] }) {
  if (!metrics.length) return null
  return <div className="metric-grid report-metrics">{metrics.map(({ label, value, icon, href }, index) => {
    const Display = icon ?? metricIcons[index % metricIcons.length]
    const content = <><span className="metric-icon"><Display size={19} /></span>
      <span className="metric-title">{label}</span><strong>{value}</strong></>
    return href ? <a key={label} className="metric-card" href={href}>{content}<ArrowDownRight className="metric-arrow" size={16} /></a>
      : <div key={label} className="metric-card">{content}</div>
  })}</div>
}

type Bar = { label: string; value: number; formatted?: string }
export function ReportChart({ title, bars, timeline = false }: { title: string; bars: Bar[]; timeline?: boolean }) {
  const max = bars.reduce((largest, bar) => Math.max(largest, bar.value), 0)
  if (!bars.length) return null
  return <section className="panel report-chart">
    <div className="section-heading"><h2>{title}</h2></div>
    {max === 0 ? <Empty text="Нет значений для графика" /> : <div className="report-chart-scroll">
      <div role="img" aria-label={title} aria-description={bars.map(bar => `${bar.label} — ${bar.formatted ?? count(bar.value)}`).join(', ')}
        className={timeline ? 'report-bars timeline' : 'report-bars'}>
        {bars.map(bar => <div key={bar.label} className="report-bar">
          <span className="report-bar-name" title={bar.label}>{bar.label}</span>
          <span className="report-bar-track"><span style={{ '--bar-size': `${100 * bar.value / max}%` } as CSSProperties} /></span>
          <strong title={bar.formatted ?? count(bar.value)}>{bar.formatted ?? count(bar.value)}</strong>
        </div>)}
      </div>
    </div>}
  </section>
}
