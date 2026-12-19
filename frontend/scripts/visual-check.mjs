import { chromium } from '@playwright/test'
import { mkdir } from 'node:fs/promises'

const baseUrl = process.env.FRONTEND_URL || 'http://127.0.0.1:13000'
const mockEmptyApi = process.env.VISUAL_EMPTY_API === 'true'
const username = process.env.FRONTEND_TEST_USERNAME
const password = process.env.FRONTEND_TEST_PASSWORD

await mkdir('visual-checks', { recursive: true })

const browser = await chromium.launch({ headless: true })
const errors = []
if (!mockEmptyApi && (!username || !password)) {
  throw new Error('Set FRONTEND_TEST_USERNAME and FRONTEND_TEST_PASSWORD, or enable VISUAL_EMPTY_API=true.')
}

async function preparePage(page) {
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text())
  })
  if (!mockEmptyApi) return

  await page.route('**/api/v1/auth/login', (route) =>
    route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ access_token: 'visual-test-token', token_type: 'bearer', expires_in: 3600 }),
    }),
  )
  await page.route('**/api/v1/auth/me', (route) =>
    route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ username: 'visual-check', role: 'ADMIN', emp_code: null, departments: [] }),
    }),
  )
  await page.route('**/api/v1/employees**', (route) =>
    route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ items: [], total: 0, page: 1, page_size: 100 }),
    }),
  )
  await page.route('**/api/v1/attendance**', (route) => {
    if (route.request().method() !== 'GET') return route.continue()
    return route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ items: [], total: 0, page: 1, page_size: 100 }),
    })
  })
  await page.route('**/api/v1/analytics/departments/summary**', (route) =>
    route.fulfill({
      contentType: 'application/json',
      body: JSON.stringify({ month: new Date().toISOString().slice(0, 7), items: [] }),
    }),
  )
}

const desktop = await browser.newPage({ viewport: { width: 1440, height: 900 } })
await preparePage(desktop)
await desktop.goto(`${baseUrl}/login`, { waitUntil: 'networkidle' })
await desktop.screenshot({
  path: 'visual-checks/desktop-login.png',
  fullPage: true,
})

await desktop.fill('input[autocomplete="username"]', username || 'visual-check')
await desktop.fill('input[autocomplete="current-password"]', password || 'visual-check-password')
await desktop.getByRole('button', { name: 'Sign in' }).click()
await desktop.waitForURL(`${baseUrl}/`)
await desktop.getByRole('heading', { name: /Good .*visual-check/i }).waitFor()

const mobile = await browser.newPage({ viewport: { width: 390, height: 844 } })
await preparePage(mobile)
await mobile.goto(`${baseUrl}/login`, { waitUntil: 'networkidle' })
await mobile.screenshot({
  path: 'visual-checks/mobile-login.png',
  fullPage: true,
})

await mobile.fill('input[autocomplete="username"]', username || 'visual-check')
await mobile.fill('input[autocomplete="current-password"]', password || 'visual-check-password')
await mobile.getByRole('button', { name: 'Sign in' }).click()
await mobile.waitForURL(`${baseUrl}/`)
await mobile.getByRole('heading', { name: /Good .*visual-check/i }).waitFor()

for (const width of [1440, 1024, 768, 390, 320]) {
  await desktop.setViewportSize({ width, height: 900 })
  await desktop.waitForTimeout(150)
  const dimensions = await desktop.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    document: document.documentElement.scrollWidth,
  }))
  if (dimensions.document > dimensions.viewport) {
    errors.push(`Horizontal overflow at ${width}px: ${dimensions.document}px document`)
  }
  await desktop.screenshot({
    path: `visual-checks/dashboard-${width}.png`,
    fullPage: true,
  })
  if (width <= 768) {
    await desktop.getByRole('button', { name: 'Open navigation' }).click()
    await desktop.getByRole('link', { name: 'Overview' }).last().waitFor({ state: 'visible' })
    await desktop.getByRole('button', { name: 'Close navigation' }).last().click()
  }
}

await browser.close()
if (errors.length) {
  console.error(errors.join('\n'))
  process.exitCode = 1
}
console.log('VISUAL_CHECKS_COMPLETED')
