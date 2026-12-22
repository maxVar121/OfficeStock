import { Eye, FileCheck2, Pencil, Plus, X } from 'lucide-react'
import { useState } from 'react'
import { api, withQuery } from '../api'
import { Lines, WarehouseField, warehouseValue, type LineDraft } from '../components/Lines'
import { useApi, useLookup } from '../hooks'
import { day, indexBy, money, optional, period, receiptStatuses, text, tones } from '../presentation'
import type { Product, Receipt, Supplier } from '../types'
import { Badge, ButtonIcon, Confirm, Dialog, Facts, Field, Filters, FormDialog, Heading, PagedTable, Result, SearchInput, Table, usePage, type Confirmation } from '../ui'
import { navigate, type PageProps } from '../workspace'

export function Receipts({ token, user, notify, segment }: PageProps) {
  const page = usePage()
  const receipts = useApi<Receipt[]>(withQuery('/receipts', { ...page.query, ...period(page.filters) }), token)
  const suppliers = useLookup<Supplier>('/suppliers', token)
  const products = useLookup<Product>('/products', token)
  const company = indexBy(suppliers.data)
  const productNames = indexBy(products.data)
  const [open, setOpen] = useState<number | null>(Number(segment) || null)
  const details = useApi<Receipt>(`/receipts/${open}`, token, open !== null)
  const [edit, setEdit] = useState<Receipt | 'new' | null>(null)
  const [lines, setLines] = useState<LineDraft[]>([])
  const [confirmation, setConfirmation] = useState<Confirmation>()
  const value = edit === 'new' ? null : edit

  function start(row: Receipt | 'new') {
    setOpen(null)
    setEdit(row)
    setLines(row === 'new' ? [] : row.items.map(item => ({
      key: String(item.id), product: String(item.product_id), quantity: String(item.quantity), price: item.purchase_price,
    })))
  }
  function change(row: Receipt, action: 'post' | 'cancel') {
    setOpen(null)
    setConfirmation({
      title: action === 'post' ? 'Провести поступление?' : 'Отменить черновик?',
      message: action === 'post' ? `Документ ${row.receipt_number} пополнит склад. После проведения документ закрыт для редактирования.` : `Черновик ${row.receipt_number} будет отменён.`,
      danger: action === 'cancel',
      save: async () => {
        await api(`/receipts/${row.id}/${action}`, { token, method: 'POST' })
        receipts.retry()
        if (segment) navigate('/receipts')
        notify(action === 'post' ? 'Поступление проведено' : 'Черновик отменён')
      },
    })
  }
  function actions(row: Receipt) {
    return row.status === 'draft' ? <>
      <ButtonIcon icon={Pencil} label="Редактировать" onClick={() => start(row)} />
      <ButtonIcon icon={FileCheck2} label="Провести" onClick={() => change(row, 'post')} />
      {user.role === 'admin' && <ButtonIcon icon={X} label="Отменить черновик" danger onClick={() => change(row, 'cancel')} />}
    </> : null
  }
  function closeDetails() {
    setOpen(null)
    if (segment) navigate('/receipts')
  }

  return <>
    <Heading title="Поступления" description="Документы поставок и пополнение складских остатков."><button className="button primary" onClick={() => start('new')}><Plus size={18} />Создать поступление</button></Heading>
    <section className="panel data-panel">
      <Filters onApply={page.apply}>
        <SearchInput placeholder="Номер документа" />
        <Field label="Поставщик"><select name="supplier_id"><option value="">Все поставщики</option>{suppliers.data?.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></Field>
        <Field label="Статус"><select name="status"><option value="">Все статусы</option>{Object.entries(receiptStatuses).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></Field>
        <Field label="Дата с"><input name="date_from" type="date" /></Field><Field label="Дата по"><input name="date_to" type="date" /></Field>
      </Filters>
      <Result resource={receipts}>{rows => <PagedTable rows={rows} rowKey={row => row.id} page={page.page} setPage={page.setPage} columns={[
        { key: 'number', title: 'Документ', render: row => <button className="text-button name-link" onClick={() => setOpen(row.id)}>{row.receipt_number}</button> },
        { key: 'supplier', title: 'Поставщик', render: row => company.get(row.supplier_id)?.name ?? `Поставщик №${row.supplier_id}` },
        { key: 'created', title: 'Создано', render: row => day(row.created_at) },
        { key: 'posted', title: 'Проведено', render: row => day(row.posted_at) },
        { key: 'price', title: 'Стоимость', align: 'right', render: row => <strong>{money(row.total_amount)}</strong> },
        { key: 'status', title: 'Статус', render: row => <Badge tone={tones[row.status]}>{receiptStatuses[row.status]}</Badge> },
        { key: 'actions', title: 'Действия', render: row => <div className="row-actions"><ButtonIcon icon={Eye} label="Просмотреть" onClick={() => setOpen(row.id)} />{actions(row)}</div> },
      ]} />}</Result>
    </section>
    {open !== null && <Dialog title="Документ поступления" onClose={closeDetails} wide><div className="dialog-body">
      <Result resource={details}>{row => <>
        <div className="detail-title"><h3>{row.receipt_number}</h3><Badge tone={tones[row.status]}>{receiptStatuses[row.status]}</Badge><div className="row-actions">{actions(row)}</div></div>
        <Facts values={[
          ['Поставщик', company.get(row.supplier_id)?.name ?? `№${row.supplier_id}`], ['Склад', `№${row.warehouse_id}`],
          ['Создано', day(row.created_at)], ['Проведено', day(row.posted_at)], ['Стоимость', money(row.total_amount)], ['Комментарий', row.comment],
        ]} />
        <Table rows={row.items} rowKey={item => item.id} columns={[
          { key: 'product', title: 'Товар', render: item => productNames.get(item.product_id)?.name ?? `№${item.product_id}` },
          { key: 'qty', title: 'Количество', align: 'right', render: item => item.quantity },
          { key: 'price', title: 'Закупочная цена', align: 'right', render: item => money(item.purchase_price) },
        ]} />
      </>}</Result>
    </div></Dialog>}
    {edit && <FormDialog title={value ? 'Редактировать поступление' : 'Создать поступление'} wide canSubmit={Boolean(suppliers.data && products.data)} onClose={() => {
      setEdit(null)
      if (segment) navigate('/receipts')
    }} save={async data => {
      await api(value ? `/receipts/${value.id}` : '/receipts', { token, method: value ? 'PATCH' : 'POST',
        data: {
          receipt_number: text(data, 'receipt_number'), supplier_id: Number(data.get('supplier_id')), warehouse_id: warehouseValue(data),
          comment: optional(data, 'comment'), items: lines.map(row => ({ product_id: Number(row.product), quantity: Number(row.quantity), purchase_price: row.price })),
        },
      })
      receipts.retry()
      notify('Черновик поступления сохранён')
    }}>
      <div className="form-grid">
        <Field label="Номер документа"><input name="receipt_number" required maxLength={64} defaultValue={value?.receipt_number} /></Field>
        <Result resource={suppliers}>{rows => <Field label="Поставщик"><select name="supplier_id" required defaultValue={value?.supplier_id ?? ''}><option value="">Выберите поставщика</option>{rows.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></Field>}</Result>
        <WarehouseField initial={value?.warehouse_id} />
        <Field label="Комментарий"><textarea name="comment" rows={2} maxLength={4000} defaultValue={value?.comment ?? ''} /></Field>
      </div>
      <Result resource={products}>{items => <Lines rows={lines} setRows={setLines} products={items} purchase />}</Result>
    </FormDialog>}
    {confirmation && <Confirm action={confirmation} onClose={() => setConfirmation(undefined)} />}
  </>
}
