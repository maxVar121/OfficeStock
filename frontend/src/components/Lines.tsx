import { Plus, Trash2 } from 'lucide-react'
import type { Product } from '../types'
import { Field, ButtonIcon } from '../ui'
import { cents, moneyCents } from '../presentation'

export type LineDraft = { key: string; product: string; quantity: string; price: string }
export function blankLine(): LineDraft { return { key: crypto.randomUUID(), product: '', quantity: '1', price: '' } }
const integer = /^\d+$/

export function Lines({ rows, setRows, products, purchase = false }: {
  rows: LineDraft[]; setRows: (rows: LineDraft[]) => void; products: Product[]; purchase?: boolean
}) {
  const productById = new Map(products.map(product => [String(product.id), product]))
  const unit = (row: LineDraft) => purchase ? row.price : productById.get(row.product)?.wholesale_price ?? ''
  const total = (row: LineDraft) => cents(unit(row)) * (integer.test(row.quantity) ? BigInt(row.quantity) : 0n)
  const update = (key: string, patch: Partial<LineDraft>) => setRows(rows.map(row => row.key === key ? { ...row, ...patch } : row))

  return <section className="lines">
    <div className="lines-heading"><h3>Товарные позиции</h3><button type="button" className="button secondary small" onClick={() => setRows([...rows, blankLine()])}><Plus size={16} />Добавить позицию</button></div>
    {!rows.length && <p className="muted">Позиции пока не добавлены.</p>}
    {rows.map((row, i) => <div className="line-editor" key={row.key}>
      <Field label={`Товар ${i + 1}`}><select required value={row.product} onChange={event => update(row.key, { product: event.target.value })}>
        <option value="">Выберите товар</option>
        {products.map(product => <option key={product.id} value={product.id} disabled={rows.some(other => other.key !== row.key && other.product === String(product.id))}>{product.sku} · {product.name}</option>)}
      </select></Field>
      <Field label={`Количество ${i + 1}`}><input type="number" min="1" step="1" required value={row.quantity} onChange={event => update(row.key, { quantity: event.target.value })} /></Field>
      {purchase
        ? <Field label={`Закупочная цена ${i + 1}`}><input type="number" min="0" step="0.01" required value={row.price} onChange={event => update(row.key, { price: event.target.value })} /></Field>
        : <div className="line-number"><small>Оптовая цена</small><span>{row.product ? moneyCents(cents(unit(row))) : '—'}</span></div>}
      <div className="line-number"><small>Сумма</small><strong>{moneyCents(total(row))}</strong></div>
      <ButtonIcon icon={Trash2} label={`Убрать позицию ${i + 1}`} onClick={() => setRows(rows.filter(other => other.key !== row.key))} />
    </div>)}
    <div className="line-total"><span>Предварительная сумма</span><strong>{moneyCents(rows.reduce((sum, row) => sum + total(row), 0n))}</strong></div>
  </section>
}

export function warehouseValue(data: FormData) {
  const value = data.get('warehouse_id')
  return value ? Number(value) : undefined
}

export function WarehouseField({ initial }: { initial?: number }) {
  return <Field label="Склад"><input type="number" name="warehouse_id" step="1" min="1" placeholder="Основной склад (MAIN)" defaultValue={initial} /></Field>
}
