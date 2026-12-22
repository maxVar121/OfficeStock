import type { MovementType, OrderStatus, ReceiptStatus, Role } from './types'

export const roles: Record<Role, string> = { admin: 'Администратор', manager: 'Менеджер', warehouse_keeper: 'Кладовщик' }
export const orderStatuses: Record<OrderStatus, string> = {
  draft: 'Черновик', confirmed: 'Подтверждён', picking: 'Комплектуется', ready_to_ship: 'Готов к отгрузке', shipped: 'Отгружен', cancelled: 'Отменён',
}
export const receiptStatuses: Record<ReceiptStatus, string> = { draft: 'Черновик', posted: 'Проведено', cancelled: 'Отменено' }
export const movementTypes: Record<MovementType, string> = { receipt: 'Поступление', write_off: 'Списание', adjustment: 'Корректировка', reserve: 'Резервирование', release: 'Освобождение', shipment: 'Отгрузка' }
export const tones = { draft: 'neutral', confirmed: 'blue', picking: 'gold', ready_to_ship: 'blue', shipped: 'green', posted: 'green', cancelled: 'red' } as const
const number = new Intl.NumberFormat('ru-RU')
const date = new Intl.DateTimeFormat('ru-RU', { day: '2-digit', month: 'short', year: 'numeric' })
const dateTime = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeStyle: 'short' })

export function cents(value: string | number) {
  const parsed = /^(\d+)(?:\.(\d{0,2}))?$/.exec(String(value))
  if (!parsed) return 0n
  const [, whole, decimal = ''] = parsed
  return BigInt(whole) * 100n + BigInt(decimal.padEnd(2, '0'))
}
export function moneyCents(value: bigint) { return `${number.format(value / 100n)},${String(value % 100n).padStart(2, '0')} ₽` }
export function money(value: string | number) { return moneyCents(cents(value)) }
export function count(value: number) { return number.format(value) }
export function day(value?: string | null) { return value ? date.format(new Date(value)) : '—' }
export function moment(value?: string | null) { return value ? dateTime.format(new Date(value)) : '—' }
export function signed(value: number) { return value > 0 ? `+${count(value)}` : count(value) }
export function indexBy<T extends { id: number }>(list: T[] | undefined) { return new Map(list?.map(row => [row.id, row])) }
export function text(data: FormData, key: string) { return String(data.get(key) ?? '').trim() }
export function optional(data: FormData, key: string) { return text(data, key) || null }

export function period(params: Record<string, string>) {
  const { date_from, date_to, ...other } = params
  const start = date_from ? new Date(`${date_from}T00:00:00`) : null
  const end = date_to ? new Date(`${date_to}T00:00:00`) : null
  if (end) end.setDate(end.getDate() + 1)
  return { ...other, date_from: start?.toISOString(), date_to: end?.toISOString() }
}
