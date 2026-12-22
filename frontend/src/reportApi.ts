import { downloadCsv, withQuery, type Query } from './api'
import type { MovementType, OrderStatus } from './types'

export type ReportType = 'sales' | 'orders' | 'stocks' | 'low-stock' | 'receipts' | 'shipments' | 'movements'
  | 'top-products' | 'customers' | 'sales-dynamics' | 'categories'
export type StockState = 'empty' | 'low' | 'sufficient'
export type SalesTotals = { order_count: number; units: number; amount: string; average: string }
export type StockTotals = { products: number; on_hand: number; reserved: number; available: number; low: number; empty: number }
export type ReceiptTotals = { document_count: number; units: number; amount: string }
export type StockReportRow = {
  product_id: number; sku: string; name: string; category: string; quantity_on_hand: number; quantity_reserved: number
  quantity_available: number; min_stock: number; state: StockState
}
export type MovementRow = {
  id: number; created_at: string; product: string; sku: string; movement_type: MovementType; quantity_delta: number
  reserved_delta: number; document: string | null; employee: string | null; reason: string | null
}
export type RecentOrder = {
  id: number; order_number: string; customer: string; created_at: string; status: OrderStatus; amount: string | null
}
export type DashboardSummary = {
  active_products: number; stock: StockTotals; low_stock: StockReportRow[]; customers: number | null
  suppliers: number | null; orders_in_progress: number; orders_ready: number; order_statuses: Partial<Record<OrderStatus, number>>
  sales: SalesTotals | null
}
export type ReportRow = Partial<StockReportRow & MovementRow & {
  id: number; order_number: string; customer: string; created_at: string; shipped_at: string | null; status: OrderStatus
  name: string; receipt_number: string; supplier: string; posted_at: string | null; positions: number
  units: number; amount: string; average: string; order_count: number; day: string
}>
export type ReportPage = {
  items: ReportRow[]; total: number; totals: Partial<SalesTotals & StockTotals & ReceiptTotals> | null
  bucket?: 'day' | 'week' | 'month'
}

const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'Europe/Moscow'

export function reportPeriod(fields: Record<string, string>, fallback = 'year'): Query {
  const { period: preset, date_from, date_to, ...other } = fields
  if (preset === 'custom') return { ...other, calendar_from: date_from, calendar_to: date_to, timezone }
  return { ...other, period: preset || fallback, timezone }
}

export function reportPath(type: ReportType, query: Query) {
  return withQuery(`/reports/${type}`, query)
}

export function exportReport(type: ReportType, query: Query, token: string) {
  const filename = `${type.replaceAll('-', '_')}_report_${new Date().toLocaleDateString('sv-SE')}.csv`
  return downloadCsv(withQuery(`/reports/${type}/export`, { ...query, timezone }), token, filename)
}
