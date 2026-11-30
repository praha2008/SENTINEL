// Drives the running app (http://localhost:5173) with Playwright: starts a demo
// session, visits every screen, saves screenshots and reports console errors.
// Usage: node scripts/screenshots.cjs [outDir] [--mobile] [--scale=2]
const { chromium } = require('playwright')
const path = require('path')
const out = process.argv[2] || path.join(__dirname, '..', 'docs', 'screenshots')
const mobile = process.argv.includes('--mobile')
const scaleArg = process.argv.find((a) => a.startsWith('--scale='))
const scale = scaleArg ? Number(scaleArg.split('=')[1]) : 1
const BASE = process.env.BASE_URL || 'http://localhost:5173'
const pages = [
  ['dashboard', '/'], ['transactions', '/transactions'], ['social', '/social'], ['people', '/people'],
  ['budgets', '/budgets'], ['goals', '/goals'], ['recurring', '/recurring'], ['reports', '/reports'],
  ['ingest', '/ingest'], ['import', '/import'], ['assistant', '/assistant'], ['settings', '/settings'],
]
;const errors = []
;(async () => {
  const browser = await chromium.launch()
  const ctx = await browser.newContext(mobile ? { viewport: { width: 390, height: 844 }, deviceScaleFactor: scale, isMobile: true, hasTouch: true, reducedMotion: 'reduce' } : { viewport: { width: 1440, height: 900 }, deviceScaleFactor: scale, reducedMotion: 'reduce' })
  const page = await ctx.newPage()
  page.on('console', (m) => { if (m.type() === 'error') errors.push(`[${page.url()}] ${m.text()}`) })
  page.on('pageerror', (e) => errors.push(`[${page.url()}] PAGEERROR ${e.message}`))
  await page.goto(BASE + '/')
  await page.waitForSelector('text=Explore the live demo')
  await page.screenshot({ path: path.join(out, `${mobile ? 'm-' : ''}login.png`) })
  await page.click('text=Explore the live demo')
  await page.waitForSelector('text=Safe to spend today', { timeout: 30000 })
  for (const [name, url] of pages) {
    if (url !== '/') {
      await page.evaluate((u) => { window.history.pushState({}, '', u); window.dispatchEvent(new PopStateEvent('popstate')) }, url)
    }
    await page.waitForTimeout(1600)
    await page.screenshot({ path: path.join(out, `${mobile ? 'm-' : ''}${name}.png`), fullPage: !mobile })
  }
  if (!mobile) {
    // A few interactive states
    await page.getByRole('link', { name: 'Auto-Capture' }).click()
    await page.waitForSelector('textarea')
    await page.fill('textarea', 'Your A/c XX1234 is debited by Rs.180.00 on 30-Nov-26 through UPI to RAHUL@OKAXIS. Avl Bal: Rs.2820.')
    await page.getByRole('button', { name: 'Preview parse' }).click()
    await page.waitForTimeout(800)
    await page.screenshot({ path: path.join(out, 'ingest-preview.png') })
    await page.getByRole('link', { name: 'Assistant' }).click()
    await page.waitForSelector('text=Can I afford to spend ₹500 today?')
    await page.getByText('Can I afford to spend ₹500 today?').click()
    await page.waitForTimeout(500)
    await page.getByText('How much did I spend on others?').click()
    await page.waitForTimeout(800)
    await page.screenshot({ path: path.join(out, 'assistant-answers.png') })
    await page.getByRole('button', { name: 'Add transaction' }).first().click()
    await page.waitForTimeout(600)
    await page.screenshot({ path: path.join(out, 'add-transaction.png') })
    await page.keyboard.press('Escape')
    await page.getByRole('radio', { name: 'spider' }).click()
    await page.evaluate(() => { window.history.pushState({}, '', '/'); window.dispatchEvent(new PopStateEvent('popstate')) })
    await page.waitForTimeout(1500)
    await page.screenshot({ path: path.join(out, 'dashboard-spider.png') })
    await page.getByRole('radio', { name: 'jarvis' }).click()
  }
  console.log(errors.length ? 'CONSOLE ERRORS:\n' + errors.join('\n') : 'No console errors')
  await browser.close()
})().catch((e) => { console.error(e); console.error('CONSOLE ERRORS SO FAR:\n' + errors.join('\n')); process.exit(1) })
