import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { AlertCircle, ChevronLeft, ChevronRight, CircleCheck, Inbox, LoaderCircle, Search, X, type LucideIcon } from 'lucide-react'
import { ApiError } from './api'
import { useMutation, type Resource } from './hooks'

export type Notify = (message: string) => void
export const PAGE_SIZE = 10

export function Heading({ title, description, children }: { title: string; description?: string; children?: ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{children && <div className="heading-actions">{children}</div>}</div>
}
export function ButtonIcon({ icon: Icon, label, onClick, danger = false }: { icon: LucideIcon; label: string; onClick: () => void; danger?: boolean }) {
  return <button type="button" className={`icon-button ${danger ? 'danger-icon' : ''}`} aria-label={label} title={label} onClick={onClick}><Icon size={17} /></button>
}
export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: string }) {
  return <span className={`badge badge-${tone}`}><i aria-hidden="true" />{children}</span>
}
export function Busy() { return <div className="state" role="status"><LoaderCircle className="spinner" size={22} />Загрузка…</div> }
export function Empty({ text = 'Нет данных' }: { text?: string }) {
  return <div className="state empty"><Inbox size={25} /><strong>{text}</strong></div>
}
export function Problem({ error, retry }: { error: Error; retry?: () => void }) {
  return <div className="problem" role="alert"><AlertCircle size={19} /><div>{error instanceof ApiError && error.status === 403 && <strong>Доступ ограничен. </strong>}{error.message}</div>{retry && <button className="button secondary small" onClick={retry}>Повторить</button>}</div>
}
export function Result<T>({ resource, children }: { resource: Resource<T>; children: (value: T) => ReactNode }) {
  if (resource.loading) return <Busy />
  if (resource.error) return <Problem error={resource.error} retry={resource.retry} />
  return resource.data === undefined ? null : children(resource.data)
}
export function Toast({ message, dismiss }: { message: string; dismiss: () => void }) {
  useEffect(() => {
    const timeout = window.setTimeout(dismiss, 5000)
    return () => window.clearTimeout(timeout)
  }, [message, dismiss])
  return <div className="toast" role="status"><CircleCheck size={20} />{message}<ButtonIcon icon={X} label="Закрыть уведомление" onClick={dismiss} /></div>
}
export type Column<T> = { key: string; title: string; render: (row: T) => ReactNode; align?: 'right' }
export function Table<T>({ rows, columns, rowKey }: { rows: T[]; columns: Column<T>[]; rowKey: (row: T) => string | number }) {
  if (!rows.length) return <Empty />
  return <div className="table-scroll"><table><thead><tr>{columns.map(column =>
    <th className={column.align} scope="col" key={column.key}>{column.title}</th>
  )}</tr></thead><tbody>{rows.map(row =>
    <tr key={rowKey(row)}>{columns.map(column => <td className={column.align} key={column.key}>{column.render(row)}</td>)}</tr>
  )}</tbody></table></div>
}
export function PagedTable<T>({ rows, columns, rowKey, page, setPage }: {
  rows: T[]; columns: Column<T>[]; rowKey: (row: T) => string | number; page: number; setPage: (page: number) => void
}) {
  return <>
    <Table rows={rows.slice(0, PAGE_SIZE)} columns={columns} rowKey={rowKey} />
    <Pager page={page} setPage={setPage} shown={Math.min(rows.length, PAGE_SIZE)} hasNext={rows.length > PAGE_SIZE} />
  </>
}
export function Pager({ page, pageSize = PAGE_SIZE, setPage, shown, hasNext, total }: {
  page: number; pageSize?: number; setPage: (page: number) => void; shown: number; hasNext: boolean; total?: number
}) {
  if (!shown && page === 0) return null
  const start = page * pageSize
  return <div className="pagination">
    <span>{shown ? `${start + 1}–${start + shown}${total === undefined ? '' : ` из ${total}`}` : 'Нет записей на странице'}</span>
    <div><button className="icon-button" disabled={page === 0} onClick={() => setPage(page - 1)} aria-label="Предыдущая страница"><ChevronLeft size={17} /></button>
      <span>Страница {page + 1}</span><button className="icon-button" disabled={!hasNext} onClick={() => setPage(page + 1)} aria-label="Следующая страница"><ChevronRight size={17} /></button></div>
  </div>
}
export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>
}
export function SearchInput({ placeholder = 'Поиск по названию', defaultValue }: { placeholder?: string; defaultValue?: string }) {
  return <Field label="Поиск"><span className="searchbox"><Search size={17} /><input name="q" type="search" defaultValue={defaultValue} placeholder={placeholder} /></span></Field>
}
export function Filters({ onApply, children }: { onApply: (params: Record<string, string>) => void; children: ReactNode }) {
  const [version, setVersion] = useState(0)
  return <form className="filters" key={version} onSubmit={event => {
    event.preventDefault()
    const fields = Object.fromEntries([...new FormData(event.currentTarget)].map(([key, value]) => [key, String(value).trim()]))
    onApply(fields)
  }}>
    {children}<div className="filter-actions"><button className="button secondary" type="submit">Применить</button><button className="button ghost" type="button" onClick={() => { setVersion(x => x + 1); onApply({}) }}>Сбросить</button></div>
  </form>
}
export function usePage(initial: Record<string, string> = {}) {
  const [page, setPage] = useState(0)
  const [filters, setFilters] = useState(initial)
  return { page, setPage, filters, apply: (next: Record<string, string>) => { setPage(0); setFilters(next) },
    query: { ...filters, offset: page * PAGE_SIZE, limit: PAGE_SIZE + 1 } }
}
export function Dialog({ title, onClose, children, wide = false, busy = false }: { title: string; onClose: () => void; children: ReactNode; wide?: boolean; busy?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])
  return <dialog ref={ref} aria-label={title} className={wide ? 'wide-dialog' : ''} onCancel={event => {
    event.preventDefault()
    if (!busy) onClose()
  }}>
    <div className="dialog-heading"><h2>{title}</h2><button className="icon-button" onClick={onClose} disabled={busy} type="button" aria-label="Закрыть"><X size={20} /></button></div>
    {children}
  </dialog>
}
export function FormDialog({ title, onClose, save, children, wide = false, submit = 'Сохранить', danger = false, canSubmit = true }: {
  title: string; onClose: () => void; save: (data: FormData) => Promise<void>; children?: ReactNode
  wide?: boolean; submit?: string; danger?: boolean; canSubmit?: boolean
}) {
  const action = useMutation()
  async function submitForm(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!canSubmit) return
    const data = new FormData(event.currentTarget)
    if (await action.run(() => save(data))) onClose()
  }
  return <Dialog title={title} onClose={onClose} wide={wide} busy={action.pending}>
    <form onSubmit={submitForm}>
      <div className="dialog-body">{children}{action.error && <Problem error={action.error} />}</div>
      <div className="dialog-footer"><button type="button" disabled={action.pending} className="button secondary" onClick={onClose}>Закрыть</button>
        <button type="submit" className={`button ${danger ? 'danger' : 'primary'}`} disabled={action.pending || !canSubmit}>{action.pending ? 'Выполняется…' : submit}</button></div>
    </form>
  </Dialog>
}
export type Confirmation = { title: string; message: string; save: (data: FormData) => Promise<void>; reason?: boolean; danger?: boolean }
export function Confirm({ action, onClose }: { action: Confirmation; onClose: () => void }) {
  return <FormDialog title={action.title} save={action.save} onClose={onClose} submit="Подтвердить" danger={action.danger}>
    <p className="confirm-copy">{action.message}</p>
    {action.reason && <Field label="Причина отмены"><textarea name="reason" required maxLength={4000} rows={3} /></Field>}
  </FormDialog>
}
export function Facts({ values }: { values: [string, ReactNode][] }) {
  return <dl className="facts">{values.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value ?? '—'}</dd></div>)}</dl>
}
