import { Archive, Eye, Pencil, Plus, RotateCcw } from 'lucide-react'
import { useState } from 'react'
import { api, withQuery } from '../api'
import { useApi, useLookup } from '../hooks'
import { indexBy, money, optional, text } from '../presentation'
import type { Category, Product } from '../types'
import { Badge, ButtonIcon, Confirm, Dialog, Facts, Field, Filters, FormDialog, Heading, PagedTable, Result, SearchInput, usePage, type Confirmation } from '../ui'
import type { PageProps } from '../workspace'

export function Products({ token, user, notify }: PageProps) {
  const page = usePage()
  const products = useApi<(Product & { quantity_available: number | null })[]>(withQuery('/products', { ...page.query, include_availability: true }), token)
  const categories = useLookup<Category>('/categories', token)
  const names = indexBy(categories.data)
  const [edit, setEdit] = useState<Product | 'new' | null>(null)
  const [open, setOpen] = useState<number | null>(null)
  const [confirm, setConfirm] = useState<Confirmation>()
  const details = useApi<Product>(`/products/${open}`, token, open !== null)
  const admin = user.role === 'admin'
  const value = edit === 'new' ? null : edit

  return <>
    <Heading title="Каталог товаров" description="Офисная мебель, характеристики и оптовые цены.">
      {admin && <button className="button primary" onClick={() => setEdit('new')}><Plus size={18} />Добавить товар</button>}
    </Heading>
    <section className="panel data-panel">
      <Filters onApply={page.apply}>
        <SearchInput placeholder="Название или артикул" />
        <Field label="Категория"><select name="category_id"><option value="">Все категории</option>{categories.data?.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></Field>
        <Field label="Цена от"><input type="number" min="0" step="0.01" name="min_price" placeholder="₽" /></Field>
        <Field label="Цена до"><input type="number" min="0" step="0.01" name="max_price" placeholder="₽" /></Field>
        <Field label="Статус"><select name="is_active"><option value="">Все товары</option><option value="true">Активные</option><option value="false">Архив</option></select></Field>
        <Field label="Сортировка"><select name="sort_by"><option value="name">По названию</option><option value="price">По цене</option></select></Field>
        <Field label="Порядок"><select name="sort_order"><option value="asc">По возрастанию</option><option value="desc">По убыванию</option></select></Field>
      </Filters>
      {categories.error && <div className="panel-notice"><Result resource={categories}>{() => null}</Result></div>}
      <Result resource={products}>{rows => <PagedTable rows={rows} rowKey={row => row.id} page={page.page} setPage={page.setPage} columns={[
        { key: 'name', title: 'Товар', render: row => <button className="text-button name-link" onClick={() => setOpen(row.id)}>{row.name}</button> },
        { key: 'sku', title: 'Артикул', render: row => <span className="mono">{row.sku}</span> },
        { key: 'category', title: 'Категория', render: row => names.get(row.category_id)?.name ?? `№${row.category_id}` },
        { key: 'material', title: 'Материал', render: row => row.material ?? '—' },
        { key: 'color', title: 'Цвет', render: row => row.color ?? '—' },
        { key: 'price', title: 'Оптовая цена', align: 'right', render: row => money(row.wholesale_price) },
        { key: 'stock', title: 'Доступно', align: 'right', render: row => row.quantity_available ?? '—' },
        { key: 'status', title: 'Статус', render: row => <Badge tone={row.is_active ? 'green' : 'neutral'}>{row.is_active ? 'Активен' : 'Архив'}</Badge> },
        { key: 'actions', title: 'Действия', render: row => <div className="row-actions">
          <ButtonIcon icon={Eye} label="Просмотреть" onClick={() => setOpen(row.id)} />
          {admin && <><ButtonIcon icon={Pencil} label="Редактировать" onClick={() => setEdit(row)} />
            <ButtonIcon icon={row.is_active ? Archive : RotateCcw} label={row.is_active ? 'Архивировать' : 'Восстановить'} onClick={() => setConfirm({
              title: row.is_active ? 'Архивировать товар?' : 'Восстановить товар?',
              message: row.name,
              save: async () => {
                await api(`/products/${row.id}/${row.is_active ? 'archive' : 'restore'}`, { token, method: 'PATCH' })
                products.retry()
                notify(row.is_active ? 'Товар архивирован' : 'Товар восстановлен')
              },
            })} /></>}
        </div> },
      ]} />}</Result>
    </section>
    {edit && <FormDialog title={value ? 'Редактировать товар' : 'Добавить товар'} wide canSubmit={Boolean(categories.data)} onClose={() => setEdit(null)} save={async data => {
      await api(value ? `/products/${value.id}` : '/products', {
        token, method: value ? 'PATCH' : 'POST',
        data: {
          name: text(data, 'name'), sku: text(data, 'sku'), category_id: Number(data.get('category_id')),
          wholesale_price: text(data, 'wholesale_price'), min_stock: Number(data.get('min_stock')),
          material: optional(data, 'material'), color: optional(data, 'color'), dimensions: optional(data, 'dimensions'),
          description: optional(data, 'description'),
        },
      })
      products.retry()
      notify(value ? 'Товар обновлён' : 'Товар добавлен')
    }}>
      <div className="form-grid">
        <Field label="Название"><input name="name" required maxLength={200} defaultValue={value?.name} /></Field>
        <Field label="Артикул"><input name="sku" required maxLength={64} defaultValue={value?.sku} /></Field>
        <Result resource={categories}>{rows => <Field label="Категория"><select name="category_id" required defaultValue={value?.category_id ?? ''}><option value="">Выберите категорию</option>{rows.map(row => <option key={row.id} value={row.id}>{row.name}</option>)}</select></Field>}</Result>
        <Field label="Оптовая цена"><input name="wholesale_price" type="number" min="0" step="0.01" required defaultValue={value?.wholesale_price} /></Field>
        <Field label="Материал"><input name="material" maxLength={120} defaultValue={value?.material ?? ''} /></Field>
        <Field label="Цвет"><input name="color" maxLength={80} defaultValue={value?.color ?? ''} /></Field>
        <Field label="Габариты"><input name="dimensions" maxLength={120} defaultValue={value?.dimensions ?? ''} /></Field>
        <Field label="Минимальный остаток"><input name="min_stock" type="number" required min="0" step="1" defaultValue={value?.min_stock ?? 0} /></Field>
      </div>
      <Field label="Описание"><textarea name="description" rows={3} maxLength={4000} defaultValue={value?.description ?? ''} /></Field>
    </FormDialog>}
    {open !== null && <Dialog title="Карточка товара" onClose={() => setOpen(null)} wide><div className="dialog-body">
      <Result resource={details}>{row => <><h3>{row.name}</h3><Facts values={[
        ['Артикул', row.sku], ['Категория', names.get(row.category_id)?.name ?? `№${row.category_id}`], ['Материал', row.material],
        ['Цвет', row.color], ['Габариты', row.dimensions], ['Оптовая цена', money(row.wholesale_price)], ['Минимальный остаток', row.min_stock],
        ['Доступно', products.data?.find(item => item.id === row.id)?.quantity_available],
        ['Описание', row.description], ['Статус', row.is_active ? 'Активен' : 'Архив'],
      ]} /></>}</Result>
    </div></Dialog>}
    {confirm && <Confirm action={confirm} onClose={() => setConfirm(undefined)} />}
  </>
}
