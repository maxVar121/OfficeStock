import { expect, test, type Page } from '@playwright/test'

const password = process.env.OFFICESTOCK_E2E_PASSWORD ?? ''
const screenshots = process.env.OFFICESTOCK_E2E_SCREENSHOTS

async function signIn(page: Page, login = 'ui-admin') {
  await page.getByLabel('Логин').fill(login)
  await page.getByLabel('Пароль', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  await expect(page.getByRole('navigation', { name: 'Основная навигация' })).toBeVisible()
}

test('отчёты показывают продажи, меняют период и скачивают CSV', async ({ page }) => {
  await page.goto('/')
  await signIn(page)
  await page.getByRole('link', { name: 'Отчёты', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Отчёты' })).toBeVisible()
  await expect(page.getByRole('columnheader', { name: 'Дата отгрузки' })).toBeVisible()
  const downloadEvent = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Экспорт CSV' }).click()
  expect((await downloadEvent).suggestedFilename()).toMatch(/^sales_report_\d{4}-\d{2}-\d{2}\.csv$/)
  await page.getByRole('button', { name: 'Закрыть уведомление' }).click()
  await page.getByLabel('Период').selectOption('custom')
  await page.getByLabel('Дата начала').fill('2000-01-01')
  await page.getByLabel('Дата окончания').fill('2000-01-01')
  await page.getByRole('button', { name: 'Применить' }).click()
  await expect(page.getByText('Нет данных', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Сбросить' }).click()
  await page.getByLabel('Тип отчёта').selectOption('sales-dynamics')
  const timeline = page.getByRole('img', { name: 'Динамика продаж' })
  await expect(timeline).toBeVisible()
  await expect.poll(() => timeline.evaluate(element => {
    const container = element.parentElement!
    return container.scrollWidth <= container.clientWidth
  })).toBe(true)
  if (screenshots) await page.screenshot({ path: `${screenshots}/officestock-reports.png`, animations: 'disabled', fullPage: true })
  await page.getByLabel('Тип отчёта').selectOption('categories')
  await expect(page.getByRole('img', { name: 'Распределение продаж по категориям' })).toBeVisible()
  await page.getByLabel('Тип отчёта').selectOption('top-products')
  await expect(page.getByRole('img', { name: 'Популярные товары по количеству' })).toBeVisible()
  await page.setViewportSize({ width: 390, height: 844 })
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
  await expect(page.getByRole('img', { name: 'Популярные товары по количеству' })).toBeVisible()
})

test('кладовщику доступны только складские отчёты', async ({ page }) => {
  await page.goto('/#/reports')
  await signIn(page, 'ui-keeper')
  await expect(page.getByLabel('Тип отчёта').locator('option[value="sales"]')).toHaveCount(0)
  await page.getByLabel('Тип отчёта').selectOption('shipments')
  await expect(page.getByRole('columnheader', { name: 'Сотрудник' })).toBeVisible()
})

test('защищённый маршрут, ошибка входа, профиль, выход', async ({ page }) => {
  await page.goto('/#/orders')
  await expect(page).toHaveURL(/#\/login/)
  await expect(page.getByRole('heading', { name: 'Вход в OfficeStock' })).toBeVisible()
  if (screenshots) await page.screenshot({ path: `${screenshots}/officestock-login.png`, animations: 'disabled' })
  await page.getByLabel('Логин').fill('bad-user')
  await page.getByLabel('Пароль', { exact: true }).fill('incorrect')
  await page.getByRole('button', { name: 'Показать пароль' }).click()
  await expect(page.getByLabel('Пароль', { exact: true })).toHaveAttribute('type', 'text')
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Неверные учётные данные')
  await signIn(page)
  await expect(page.getByText('Алексей Смирнов')).toBeVisible()
  await page.getByRole('link', { name: 'Главная', exact: true }).click()
  await expect(page.getByText('Активные товары', { exact: true })).toBeVisible()
  await expect(page.getByText('Мало в наличии', { exact: false })).toBeVisible()
  await expect(page.getByRole('link', { name: 'DEMO-ORDER-10' })).toBeVisible()
  if (screenshots) await page.screenshot({ path: `${screenshots}/officestock-dashboard.png`, animations: 'disabled', fullPage: true })
  await page.getByRole('button', { name: 'Выйти' }).click()
  await expect(page).toHaveURL(/#\/login/)
})

test('каталог: загрузка, создание, поиск, редактирование и пустая выдача', async ({ page }) => {
  await page.goto('/')
  await signIn(page)
  let release = () => {}
  const gate = new Promise<void>(resolve => { release = resolve })
  await page.route(/\/api\/products\?/, async route => { await gate; await route.continue() }, { times: 1 })
  await page.getByRole('link', { name: 'Каталог товаров' }).click()
  await expect(page.getByText('Загрузка…').first()).toBeVisible()
  release()
  await page.getByRole('button', { name: 'Добавить товар' }).click()
  const modal = page.getByRole('dialog')
  await modal.getByLabel('Название').fill('Тестовый письменный стол')
  await modal.getByLabel('Артикул').fill('UX-001')
  await modal.getByLabel('Категория').selectOption({ label: 'Офисные столы' })
  await modal.getByLabel('Оптовая цена').fill('1000.25')
  await modal.getByRole('button', { name: 'Сохранить' }).click()
  await expect(modal).toBeHidden()
  await page.getByLabel('Поиск').fill('UX-001')
  await page.getByRole('button', { name: 'Применить' }).click()
  const row = page.getByRole('row').filter({ hasText: 'UX-001' })
  await expect(row).toContainText('Тестовый письменный стол')
  await row.getByRole('button', { name: 'Редактировать' }).click()
  await modal.getByLabel('Цвет').fill('Графит')
  await modal.getByRole('button', { name: 'Сохранить' }).click()
  await expect(row).toContainText('Графит')
  await page.getByLabel('Поиск').fill('нет-совпадений-999')
  await page.getByRole('button', { name: 'Применить' }).click()
  await expect(page.getByText('Нет данных', { exact: true })).toBeVisible()
})

test('поступление проходит через черновик и подтверждение проведения', async ({ page }) => {
  await page.goto('/')
  await signIn(page)
  await page.getByRole('link', { name: 'Поступления' }).click()
  await page.getByRole('button', { name: 'Создать поступление' }).click()
  const modal = page.getByRole('dialog')
  await modal.getByLabel('Номер документа').fill('UX-RECEIPT')
  await modal.getByRole('combobox', { name: 'Поставщик', exact: true }).selectOption({ index: 1 })
  await modal.getByRole('button', { name: 'Добавить позицию' }).click()
  await modal.getByLabel('Товар 1').selectOption({ label: 'DEMO-DESK-01 · Стол офисный 1400' })
  await modal.getByLabel('Количество 1').fill('5')
  await modal.getByLabel('Закупочная цена 1').fill('200.50')
  await modal.getByRole('button', { name: 'Сохранить' }).click()
  await expect(modal).toBeHidden()
  const row = page.getByRole('row').filter({ hasText: 'UX-RECEIPT' })
  await expect(row).toContainText('Черновик')
  await row.getByRole('button', { name: 'Провести' }).click()
  await modal.getByRole('button', { name: 'Подтвердить' }).click()
  await expect(row).toContainText('Проведено')
})

test('заказ создаётся, подтверждается, комплектуется и отгружается', async ({ page }) => {
  await page.goto('/')
  await signIn(page)
  await page.getByRole('link', { name: 'Заказы', exact: true }).click()
  await page.getByRole('button', { name: 'Создать заказ' }).click()
  const modal = page.getByRole('dialog')
  await modal.getByRole('combobox', { name: 'Клиент', exact: true }).selectOption({ index: 1 })
  await modal.getByRole('button', { name: 'Добавить позицию' }).click()
  await modal.getByLabel('Товар 1').selectOption({ label: 'DEMO-DESK-01 · Стол офисный 1400' })
  await modal.getByLabel('Количество 1').fill('2')
  await modal.getByRole('button', { name: 'Сохранить' }).click()
  await expect(page).toHaveURL(/#\/orders\/\d+/)
  for (const [action, status] of [
    ['Подтвердить заказ', 'Подтверждён'],
    ['Начать комплектование', 'Комплектуется'],
    ['Завершить комплектование', 'Готов к отгрузке'],
    ['Отгрузить', 'Отгружен'],
  ]) {
    await page.getByRole('button', { name: action, exact: true }).click()
    await modal.getByRole('button', { name: 'Подтвердить', exact: true }).click()
    await expect(page.getByTestId('order-status')).toHaveText(status)
  }
  await expect(page.getByRole('heading', { name: 'История статусов' })).toBeVisible()
  await expect(page.getByTestId('order-history').getByRole('listitem')).toHaveCount(4)
})

test('менеджер видит разрешённые разделы, прямой вход в админку закрыт', async ({ page }) => {
  await page.goto('/')
  await signIn(page, 'ui-manager')
  await expect(page.getByRole('link', { name: 'Клиенты' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Поступления' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Пользователи' })).toHaveCount(0)
  await expect(page.getByRole('link', { name: 'Поставщики' })).toHaveCount(0)
  await page.goto('/#/users')
  await expect(page.getByRole('heading', { name: 'Доступ ограничен' })).toBeVisible()
})

test('истёкшая серверная сессия отправляет на вход', async ({ page }) => {
  await page.goto('/')
  await signIn(page)
  await page.evaluate(async () => {
    const saved = JSON.parse(sessionStorage.getItem('officestock.session.v1')!)
    const response = await fetch('/api/auth/logout', {
      method: 'POST', headers: { Authorization: `Bearer ${saved.token}` },
    })
    if (response.status !== 204) throw new Error('Сессию не удалось отозвать')
  })
  await page.getByRole('link', { name: 'Каталог товаров' }).click()
  await expect(page).toHaveURL(/#\/login/)
})

test('на мобильном экране доступна навигация без горизонтальной прокрутки страницы', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByLabel('Логин').fill('ui-keeper')
  await page.getByLabel('Пароль', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Обзор' })).toBeVisible()
  await page.getByRole('button', { name: 'Открыть меню' }).click()
  await page.getByRole('link', { name: 'Склад', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Складские остатки' })).toBeVisible()
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
})

test('изменение контакта сохраняет прежний ИНН клиента', async ({ page }) => {
  await page.goto('/')
  await signIn(page, 'ui-manager')
  await page.getByRole('link', { name: 'Клиенты', exact: true }).click()
  const row = page.getByRole('row').filter({ hasText: 'Демо-клиент «Вектор»' })
  await row.getByRole('button', { name: 'Редактировать' }).click()
  const modal = page.getByRole('dialog')
  await modal.getByLabel('Телефон').fill('+7 900 000-00-01')
  await modal.getByRole('button', { name: 'Сохранить' }).click()
  await expect(modal).toBeHidden()
  await expect(row).toContainText('0000000001')
  await expect(row).toContainText('+7 900 000-00-01')
})

test('сохранение черновика ждёт загрузки справочников', async ({ page }) => {
  await page.goto('/')
  await signIn(page)
  await expect(page.getByText('Активные товары', { exact: true })).toBeVisible()
  let release = () => {}
  const gate = new Promise<void>(resolve => { release = resolve })
  await page.route(/\/api\/customers\?/, async route => { await gate; await route.continue() }, { times: 1 })
  try {
    await page.getByRole('link', { name: 'Заказы', exact: true }).click()
    await page.getByRole('button', { name: 'Создать заказ' }).click()
    await expect(page.getByRole('dialog').getByRole('button', { name: 'Сохранить' })).toBeDisabled()
  } finally {
    release()
  }
  await expect(page.getByRole('dialog').getByRole('button', { name: 'Сохранить' })).toBeEnabled()
})
