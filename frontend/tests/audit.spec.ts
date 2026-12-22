import { readFile } from 'node:fs/promises'
import { expect, test, type Page } from '@playwright/test'

const password = process.env.OFFICESTOCK_E2E_PASSWORD ?? ''
const screenshots = process.env.OFFICESTOCK_AUDIT_SCREENSHOTS
const sku = 'AUDIT-20'
const productName = 'Стол для аудита'
const customer = 'ООО Мебельный горизонт'
const supplier = 'ООО Линия офиса'

async function signIn(page: Page, login: string) {
  await page.getByLabel('Логин').fill(login)
  await page.getByLabel('Пароль', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Войти', exact: true }).click()
  await expect(page.getByRole('navigation', { name: 'Основная навигация' })).toBeVisible()
}

async function switchRole(page: Page, login: string) {
  await page.getByRole('button', { name: 'Выйти' }).click()
  await expect(page).toHaveURL(/#\/login$/)
  await signIn(page, login)
}

async function capture(page: Page, filename: string) {
  if (screenshots) await page.screenshot({ path: `${screenshots}/${filename}.png`, animations: 'disabled', fullPage: true })
}

async function open(page: Page, label: string) {
  await page.getByRole('navigation', { name: 'Основная навигация' }).getByRole('link', { name: label, exact: true }).click()
}

async function findStock(page: Page, article: string) {
  await open(page, 'Склад')
  await page.getByRole('searchbox', { name: 'Поиск' }).fill(article)
  await page.getByRole('button', { name: 'Применить' }).click()
  const row = page.getByRole('row').filter({ hasText: article })
  await expect(row).toBeVisible()
  return row
}

async function assertStock(page: Page, onHand: number, reserved: number, available: number) {
  const cells = (await findStock(page, sku)).getByRole('cell')
  await expect(cells.nth(3)).toHaveText(String(onHand))
  await expect(cells.nth(4)).toHaveText(String(reserved))
  await expect(cells.nth(5)).toHaveText(String(available))
}

async function transition(page: Page, action: string, status: string) {
  await page.getByRole('button', { name: action, exact: true }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Подтвердить', exact: true }).click()
  await expect(page.getByTestId('order-status')).toHaveText(status)
}

async function sessionHeaders(page: Page) {
  const token = await page.evaluate(() => JSON.parse(sessionStorage.getItem('officestock.session.v1')!).token as string)
  return { Authorization: `Bearer ${token}` }
}

test('полный цикл поставки, заказа и отчёта через три роли', async ({ page }) => {
  test.setTimeout(80_000)
  page.setDefaultTimeout(10_000)
  const requests: string[] = []
  page.on('request', request => { requests.push(new URL(request.url()).pathname) })
  const dialog = page.getByRole('dialog')
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Вход в OfficeStock' })).toBeVisible()
  await capture(page, '01-login')
  await signIn(page, 'ui-admin')
  await expect(page.getByText('Активные товары', { exact: true })).toBeVisible()
  await capture(page, '02-dashboard')

  const category = 'Аудит <Мебель>'
  await open(page, 'Категории')
  const categoryRequest = requests.length
  await page.getByRole('button', { name: 'Добавить категорию' }).click()
  await dialog.getByLabel('Название').fill(category)
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  await expect(page.getByText(category, { exact: true })).toBeVisible()
  expect(requests.slice(categoryRequest)).not.toContain('/api/products')

  const catalogRequest = requests.length
  await open(page, 'Каталог товаров')
  await page.getByRole('button', { name: 'Добавить товар' }).click()
  await dialog.getByLabel('Название').fill(productName)
  await dialog.getByLabel('Артикул').fill(sku)
  await dialog.getByLabel('Оптовая цена').fill('120.50')
  await dialog.getByLabel('Категория').selectOption({ label: category })
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  const catalogRow = page.getByRole('row').filter({ hasText: sku })
  await expect(catalogRow.getByRole('cell').nth(6)).toHaveText('0')
  await capture(page, '03-catalog')
  expect(requests.slice(catalogRequest)).not.toContain('/api/warehouse/stocks')
  await catalogRow.getByRole('button', { name: 'Архивировать' }).click()
  await dialog.getByRole('button', { name: 'Подтвердить' }).click()
  await expect(catalogRow.getByText('Архив', { exact: true })).toBeVisible()
  await catalogRow.getByRole('button', { name: 'Восстановить' }).click()
  await dialog.getByRole('button', { name: 'Подтвердить' }).click()
  await expect(catalogRow.getByText('Активен', { exact: true })).toBeVisible()
  await open(page, 'Категории')
  await expect(page.getByRole('row').filter({ hasText: category }).getByRole('cell').nth(2)).toHaveText('1')
  await capture(page, '04-categories')

  await open(page, 'Поставщики')
  await page.getByRole('button', { name: 'Добавить поставщика' }).click()
  await dialog.getByLabel('Название организации').fill(supplier)
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  await expect(page.getByRole('row').filter({ hasText: supplier })).toBeVisible()
  await capture(page, '05-suppliers')

  await open(page, 'Поступления')
  await page.getByRole('button', { name: 'Создать поступление' }).click()
  await dialog.getByLabel('Номер документа').fill('AUDIT-RECEIPT')
  await dialog.getByRole('combobox', { name: 'Поставщик', exact: true }).selectOption({ label: supplier })
  await dialog.getByRole('button', { name: 'Добавить позицию' }).click()
  await dialog.getByLabel('Товар 1').selectOption({ label: `${sku} · ${productName}` })
  await dialog.getByLabel('Количество 1').fill('20')
  await dialog.getByLabel('Закупочная цена 1').fill('75.00')
  const receiptResponse = page.waitForResponse(response => response.url().endsWith('/api/receipts') && response.request().method() === 'POST')
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  const receipt = await (await receiptResponse).json() as { id: number }
  const receiptRow = page.getByRole('row').filter({ hasText: 'AUDIT-RECEIPT' })
  await receiptRow.getByRole('button', { name: 'Провести' }).click()
  await dialog.getByRole('button', { name: 'Подтвердить' }).click()
  await expect(receiptRow).toContainText('Проведено')
  expect((await page.request.post(`/api/receipts/${receipt.id}/post`, { headers: await sessionHeaders(page) })).status()).toBe(409)
  await capture(page, '06-receipts')
  await assertStock(page, 20, 0, 20)
  await capture(page, '07-warehouse')

  await open(page, 'Клиенты')
  await page.getByRole('button', { name: 'Добавить клиента' }).click()
  await dialog.getByLabel('Название организации').fill(customer)
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  await expect(page.getByRole('row').filter({ hasText: customer })).toBeVisible()
  await capture(page, '08-customers')
  await open(page, 'Пользователи')
  const managerRow = page.getByRole('row').filter({ hasText: 'ui-manager' })
  await managerRow.getByRole('button', { name: 'Редактировать' }).click()
  await dialog.getByLabel('Полное имя').fill('Анна Орлова Аудит')
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  await expect(dialog).toBeHidden()
  await expect(managerRow).toContainText('Анна Орлова Аудит')
  await capture(page, '09-users')

  await switchRole(page, 'ui-manager')
  const listRequests = requests.length
  await open(page, 'Заказы')
  await expect(page.getByRole('table')).toBeVisible()
  expect(requests.slice(listRequests).filter(path => /^\/api\/orders\/\d+$/.test(path))).toEqual([])
  await page.getByRole('button', { name: 'Создать заказ' }).click()
  const client = dialog.getByRole('combobox', { name: 'Клиент', exact: true })
  await client.selectOption({ label: customer })
  await dialog.getByRole('button', { name: 'Добавить позицию' }).click()
  const item = dialog.getByLabel('Товар 1')
  await item.selectOption({ label: `${sku} · ${productName}` })
  const productId = Number(await item.inputValue())
  const customerId = Number(await client.inputValue())
  await dialog.getByLabel('Количество 1').fill('5')
  await dialog.getByRole('button', { name: 'Сохранить' }).click()
  await expect(page).toHaveURL(/#\/orders\/\d+$/)
  const orderPath = new URL(page.url()).hash.slice(1)
  const orderNumber = await page.getByRole('heading', { level: 1 }).textContent()
  expect(orderNumber).toMatch(/^ORD-/)
  await transition(page, 'Подтвердить заказ', 'Подтверждён')
  await assertStock(page, 20, 5, 15)
  const managerHeaders = await sessionHeaders(page)
  expect((await page.request.post(`/api${orderPath}/ship`, { headers: managerHeaders })).status()).toBe(403)
  const competing = await page.request.post('/api/orders', {
    headers: managerHeaders, data: { customer_id: customerId, items: [{ product_id: productId, quantity: 16 }] },
  })
  expect(competing.status()).toBe(201)
  const competingOrder = await competing.json() as { id: number; items: { id: number }[] }
  const competingPath = `/api/orders/${competingOrder.id}`
  expect((await page.request.post(`${competingPath}/confirm`, { headers: managerHeaders })).status()).toBe(409)
  expect((await page.request.patch(`${competingPath}/items/${competingOrder.items[0].id}`, { headers: managerHeaders, data: { quantity: 2 } })).status()).toBe(200)
  expect((await page.request.post(`${competingPath}/confirm`, { headers: managerHeaders })).status()).toBe(200)
  await assertStock(page, 20, 7, 13)
  expect((await page.request.post(`${competingPath}/cancel`, { headers: managerHeaders, data: { reason: 'Проверка отмены' } })).status()).toBe(200)
  await assertStock(page, 20, 5, 15)

  await switchRole(page, 'ui-keeper')
  await page.goto(`/#${orderPath}`)
  await transition(page, 'Начать комплектование', 'Комплектуется')
  await transition(page, 'Завершить комплектование', 'Готов к отгрузке')
  await page.getByRole('button', { name: 'Отгрузить', exact: true }).click()
  await dialog.getByRole('button', { name: 'Подтвердить' }).click()
  const keeperHeaders = await sessionHeaders(page)
  await expect.poll(async () => (await page.request.get(`/api${orderPath}`, { headers: keeperHeaders })).status()).toBe(404)
  expect((await page.request.post(`/api${orderPath}/ship`, { headers: keeperHeaders })).status()).toBe(409)
  await assertStock(page, 15, 0, 15)
  await page.getByRole('row').filter({ hasText: sku }).getByRole('link', { name: 'История товара' }).click()
  await expect(page.getByRole('row').filter({ hasText: 'Отгрузка' }).filter({ hasText: sku })).toBeVisible()
  await expect(page.getByRole('row').filter({ hasText: 'Поступление' }).filter({ hasText: sku })).toBeVisible()
  await capture(page, '10-movements')

  await switchRole(page, 'ui-manager')
  await page.goto(`/#${orderPath}`)
  await expect(page.getByTestId('order-status')).toHaveText('Отгружен')
  await expect(page.getByTestId('order-history').getByRole('listitem')).toHaveCount(4)
  await capture(page, '11-order')
  await open(page, 'Отчёты')
  await page.getByRole('combobox', { name: 'Клиент', exact: true }).selectOption({ label: customer })
  await page.getByRole('button', { name: 'Применить' }).click()
  await expect(page.getByRole('row').filter({ hasText: orderNumber! })).toContainText(/602,50/)
  await capture(page, '12-reports')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Экспорт CSV' }).click()
  const file = await download
  const bytes = await readFile((await file.path())!)
  expect(bytes.subarray(0, 3)).toEqual(Buffer.from([0xef, 0xbb, 0xbf]))
  expect(bytes.toString('utf8')).toContain(`${customer};`)
  expect(bytes.toString('utf8')).toContain('602,50')

  await page.getByLabel('Тип отчёта').selectOption('orders')
  await page.getByRole('combobox', { name: 'Клиент', exact: true }).selectOption({ label: customer })
  await page.getByRole('combobox', { name: 'Статус', exact: true }).selectOption('cancelled')
  await page.getByRole('button', { name: 'Применить' }).click()
  await expect(page.getByRole('row').filter({ hasText: customer })).toContainText('Отменён')
})

test('кладовщик списывает товар и корректирует фактический остаток из таблицы', async ({ page }) => {
  await page.goto('/')
  await signIn(page, 'ui-keeper')
  const row = await findStock(page, 'DEMO-DESK-01')
  const cells = row.getByRole('cell')
  const before = Number((await cells.nth(3).textContent())?.replace(/\s/g, ''))
  await row.getByRole('button', { name: 'Списать товар' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Количество').fill('1')
  await dialog.getByLabel('Причина').fill('Повреждение упаковки')
  await dialog.getByRole('button', { name: 'Списать', exact: true }).click()
  await expect(cells.nth(3)).toHaveText(String(before - 1))
  await row.getByRole('button', { name: 'Скорректировать остаток' }).click()
  await dialog.getByLabel('Фактический остаток').fill(String(before))
  await dialog.getByLabel('Причина').fill('Контрольный пересчёт')
  await dialog.getByRole('button', { name: 'Скорректировать', exact: true }).click()
  await expect(cells.nth(3)).toHaveText(String(before))
  await row.getByRole('link', { name: 'История товара' }).click()
  await expect(page.getByText('Контрольный пересчёт', { exact: true })).toBeVisible()
  await expect(page.getByText('Повреждение упаковки', { exact: true })).toBeVisible()
})

test('каталог меняет страницу и применяет сортировку с первой страницы', async ({ page }) => {
  await page.goto('/#/products')
  await signIn(page, 'ui-manager')
  const rows = page.getByRole('table').getByRole('row')
  await expect(rows).toHaveCount(11)
  const firstProduct = await rows.nth(1).getByRole('cell').nth(1).textContent()
  await page.getByRole('button', { name: 'Следующая страница' }).click()
  await expect(page.getByText('Страница 2')).toBeVisible()
  await expect(rows.nth(1).getByRole('cell').nth(1)).not.toHaveText(firstProduct ?? '')
  await page.getByRole('combobox', { name: 'Сортировка' }).selectOption('price')
  await page.getByRole('combobox', { name: 'Порядок' }).selectOption('desc')
  await page.getByRole('button', { name: 'Применить' }).click()
  await expect(page.getByText('Страница 1')).toBeVisible()
  const prices = await page.getByRole('table').locator('tbody td:nth-child(6)').allTextContents()
  const values = prices.map(price => Number(price.replace(/[^\d,]/g, '').replace(',', '.')))
  expect(values).toEqual(values.toSorted((left, right) => right - left))
})
