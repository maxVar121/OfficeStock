import { useState, type ReactNode } from 'react'
import { ArrowDownToLine, Box, Building2, ChartColumn, ClipboardList, Clock3, LayoutGrid, LogOut, Menu, Package, PanelLeftClose, PanelLeftOpen, Settings2, Tags, Truck, Users, Warehouse } from 'lucide-react'
import type { Role, User } from '../types'
import { roles } from '../presentation'

const everyone: Role[] = ['admin', 'manager', 'warehouse_keeper']
const office: Role[] = ['admin', 'manager']
const warehouse: Role[] = ['admin', 'warehouse_keeper']

export const sections = [
  { path: '', label: 'Главная', icon: LayoutGrid, roles: everyone },
  { path: 'products', label: 'Каталог товаров', icon: Package, roles: everyone },
  { path: 'categories', label: 'Категории', icon: Tags, roles: everyone },
  { path: 'warehouse', label: 'Склад', icon: Warehouse, roles: everyone },
  { path: 'receipts', label: 'Поступления', icon: ArrowDownToLine, roles: warehouse },
  { path: 'orders', label: 'Заказы', icon: ClipboardList, roles: everyone },
  { path: 'reports', label: 'Отчёты', icon: ChartColumn, roles: everyone },
  { path: 'customers', label: 'Клиенты', icon: Building2, roles: office },
  { path: 'suppliers', label: 'Поставщики', icon: Truck, roles: warehouse },
  { path: 'movements', label: 'История операций', icon: Clock3, roles: warehouse },
  { path: 'users', label: 'Пользователи', icon: Users, roles: ['admin'] as Role[] },
]

export function Brand() {
  return <a className="brand" href="#/" aria-label="OfficeStock, главная"><span className="brand-mark"><Box size={23} strokeWidth={2.2} /></span><span className="brand-name">Office<span>Stock</span></span></a>
}

export function Layout({ user, section, children, logout, changePassword, signingOut }: {
  user: User; section: string; children: ReactNode; logout: () => void; changePassword: () => void; signingOut: boolean
}) {
  const [collapsed, setCollapsed] = useState(false)
  const [mobile, setMobile] = useState(false)
  const title = sections.find(item => item.path === section)?.label ?? 'OfficeStock'
  const initials = user.full_name.split(/\s+/).slice(0, 2).map(part => part[0]).join('').toUpperCase()
  return <div className={`workspace ${collapsed ? 'collapsed' : ''}`}>
    {mobile && <button className="mobile-backdrop" onClick={() => setMobile(false)} aria-label="Закрыть меню" />}
    <aside className={`sidebar ${mobile ? 'open' : ''}`}>
      <div className="sidebar-heading"><Brand /></div>
      <nav aria-label="Основная навигация">{sections.filter(item => item.roles.includes(user.role)).map(item =>
        <a key={item.path} href={`#/${item.path}`} title={item.label} aria-current={section === item.path ? 'page' : undefined}
          className={section === item.path ? 'active' : ''} onClick={() => setMobile(false)}>
          <item.icon size={19} strokeWidth={1.85} /><span>{item.label}</span>
        </a>
      )}</nav>
      <div className="sidebar-footer">
        <button onClick={() => setCollapsed(value => !value)} className="sidebar-toggle" aria-label={collapsed ? 'Развернуть меню' : 'Свернуть меню'} title={collapsed ? 'Развернуть меню' : 'Свернуть меню'}>
          {collapsed ? <PanelLeftOpen size={19} /> : <PanelLeftClose size={19} />}<span>Свернуть меню</span>
        </button>
      </div>
    </aside>
    <div className="working-area">
      <header className="topbar">
        <div className="topbar-left"><button className="icon-button mobile-menu" type="button" onClick={() => setMobile(value => !value)} aria-label="Открыть меню" aria-expanded={mobile}><Menu size={21} /></button><span>{title}</span></div>
        <div className="account">
          <div className="avatar" aria-hidden="true">{initials}</div>
          <div className="account-name"><strong>{user.full_name}</strong><small>{roles[user.role]}</small></div>
          <button className="icon-button" onClick={changePassword} title="Сменить пароль" aria-label="Сменить пароль"><Settings2 size={18} /></button>
          <button className="icon-button" onClick={logout} disabled={signingOut} title="Выйти" aria-label="Выйти"><LogOut size={18} /></button>
        </div>
      </header>
      <main className="main-content" id="workspace-main">{children}</main>
    </div>
  </div>
}
