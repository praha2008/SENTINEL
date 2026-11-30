// End-to-end check of the core user journey against the running app
// (frontend :5173 → API :8000). Uses a fresh, uniquely named account each run.
// Usage: node scripts/e2e.cjs     (exit code 0 = every step passed)
const { chromium } = require('playwright')
const BASE = process.env.BASE_URL || 'http://localhost:5173'
const email = `e2e-${Date.now()}@example.com`
const password = 'Sentinel2026'
const steps = []
const step = async (name, fn) => {
  try { await fn(); steps.push(['PASS', name]); console.log('PASS', name) } catch (e) { steps.push(['FAIL', name]); console.log('FAIL', name, '\n   ', e.message.split('\n')[0]); throw e }
}
const go = (page, path) => page.evaluate((u) => { history.pushState({}, '', u); dispatchEvent(new PopStateEvent('popstate')) }, path)

;(async () => {
  const browser = await chromium.launch()
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
  const errors = []
  page.on('pageerror', (e) => errors.push(e.message))
  page.setDefaultTimeout(10000)
  try {
    await step('register a new account', async () => {
      await page.goto(BASE + '/register')
      await page.getByLabel('Full name').fill('E2E Student')
      await page.getByLabel('Email').fill(email)
      await page.getByLabel(/^Password/).fill(password)
      await page.getByRole('button', { name: /Create account/ }).click()
      await page.getByText('Launch SENTINEL').waitFor()
    })
    await step('onboarding: configurable allowance, balance and reserve', async () => {
      await page.getByLabel(/^Monthly income/).fill('3000')
      await page.getByLabel(/^Money you have right now/).fill('1200')
      await page.getByLabel(/^Emergency reserve/).fill('200')
      await page.getByRole('button', { name: 'Launch SENTINEL' }).click()
      await page.getByText('Safe to spend today').waitFor()
    })
    await step('add a person', async () => {
      await go(page, '/people')
      await page.getByRole('button', { name: 'Add person' }).first().click()
      const d = page.getByRole('dialog')
      await d.getByLabel('Name').fill('Rahul')
      await d.getByRole('button', { name: /Add person|Save/ }).last().click()
      await page.getByText('Rahul').first().waitFor()
    })
    await step('add a ₹600 bill split equally with Rahul', async () => {
      await page.getByRole('button', { name: 'Add transaction' }).first().click()
      const d = page.getByRole('dialog')
      await d.getByLabel(/^Amount/).fill('600')
      await d.getByLabel(/^Paid to/).fill('Pizza Hut')
      await d.getByRole('switch', { name: 'Split this bill' }).click()
      await d.getByLabel('Split person 1').selectOption({ label: 'Rahul' })
      await d.getByRole('button', { name: 'Split equally' }).click()
      if ((await d.getByLabel('My share').inputValue()) !== '300.00') throw new Error('my share not 300.00')
      await d.getByRole('button', { name: 'Add transaction' }).click()
      await d.waitFor({ state: 'detached' })
    })
    await step('only my share (₹300) counts as spending; Rahul owes ₹300', async () => {
      await go(page, '/')
      await page.getByText('Spent this period').waitFor()
      const spent = await page.locator('text=Spent this period').locator('xpath=ancestor::*[contains(@class,"panel")][1]').innerText()
      if (!spent.includes('₹300')) throw new Error('dashboard spent: ' + spent.replace(/\n/g, ' '))
      await go(page, '/people')
      await page.getByText('owes ₹300').waitFor()
    })
    await step('settle up with Rahul', async () => {
      await page.getByText('Rahul').first().click()
      await page.getByRole('button', { name: 'Settle up' }).click()
      const d = page.getByRole('dialog')
      await d.getByLabel('Amount').fill('300')
      await d.getByRole('button', { name: /Record|Settle/ }).last().click()
      await d.waitFor({ state: 'detached' })
      await page.getByText('Settled').first().waitFor()
    })
    await step('capture a bank SMS (consent required first)', async () => {
      await go(page, '/ingest')
      await page.getByRole('switch').first().click()
      await page.getByLabel('Bank message').fill('Your A/c XX4321 is debited by Rs.120.00 on 29-Nov-26 through UPI to SWIGGY@ICICI. Avl Bal: Rs.780.')
      await page.getByRole('button', { name: 'Capture transaction' }).click()
      await page.getByText('created').first().waitFor()
    })
    await step('captured transaction appears in the list, auto-categorised', async () => {
      await go(page, '/transactions')
      await page.getByText(/swiggy/i).first().waitFor()
      await page.getByRole('cell', { name: 'Restaurants' }).first().waitFor() // food delivery → Restaurants
    })
    await step('assistant answers from real data', async () => {
      await go(page, '/assistant')
      await page.getByText('How much did I spend this month?').click()
      await page.getByText(/₹420/).waitFor() // 300 (my pizza share) + 120 (Swiggy)
    })
    await step('sign out and back in (refresh-cookie session)', async () => {
      await page.getByRole('button', { name: /Sign out|Log out/ }).first().click()
      await page.getByRole('button', { name: /Sign in/ }).waitFor()
      await page.getByLabel('Email').fill(email)
      await page.getByLabel(/^Password/).fill(password)
      await page.getByRole('button', { name: /Sign in/ }).click()
      await page.getByText('Safe to spend today').waitFor()
      await page.reload()
      await page.getByText('Safe to spend today').waitFor()
    })
    if (errors.length) throw new Error('page errors: ' + errors.join('; '))
  } catch (e) {
    await page.screenshot({ path: '/tmp/e2e-failure.png' }).catch(() => {})
    console.log(`\n${steps.filter((s) => s[0] === 'PASS').length}/${steps.length} steps passed; screenshot /tmp/e2e-failure.png`)
    await browser.close()
    process.exit(1)
  }
  console.log(`\nAll ${steps.length} end-to-end steps passed`)
  await browser.close()
})()
