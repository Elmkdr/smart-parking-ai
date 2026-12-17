/**
 * End-to-end smoke test of the client and administration UI in a real browser.
 *
 *   node e2e/smoke.mjs [screenshotDir]
 *
 * Requires: backend on :8000 with the sample data, `npm run dev` on :5173,
 * Microsoft Edge (or set E2E_CHANNEL=chrome). The admin credentials are read
 * from ../backend/.env and never printed. Creates one throw-away client
 * account (e2e.<timestamp>@example.com) with two reservations, and one
 * "E2E Test Parking" location that the test deletes itself. The client
 * account cannot be deleted from the UI (it has reservations) and must be
 * removed afterwards: python -m app.seed --remove-e2e-accounts (from backend/).
 *
 * AI detection (Phase 6) additionally needs the AI service on :8001. If the
 * "PKLot camera — UFPR05" location does not exist yet, the test creates it
 * (it is real app data and is kept), then stores two real detection runs and
 * applies one of them to that location's live space statuses.
 *
 * Prediction (Phase 7): recommendations with their explanation, the forecast
 * chart of that camera location, the "no history" message of a demo car park,
 * and the admin Predictions page (model evaluation from the AI service).
 */
import { readFileSync, readdirSync, mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright-core'

const BASE = process.env.E2E_BASE_URL ?? 'http://localhost:5173'
const SHOTS = process.argv[2] ?? 'e2e-screenshots'
mkdirSync(SHOTS, { recursive: true })

const env = Object.fromEntries(
  readFileSync(new URL('../../backend/.env', import.meta.url), 'utf8')
    .split(/\r?\n/)
    .filter((l) => l.includes('=') && !l.trim().startsWith('#'))
    .map((l) => [l.slice(0, l.indexOf('=')).trim(), l.slice(l.indexOf('=') + 1).trim()]),
)

const results = []
const consoleErrors = []
async function step(name, fn) {
  const t0 = Date.now()
  try {
    await fn()
    results.push({ name, ok: true, ms: Date.now() - t0 })
    console.log(`PASS  ${name} (${Date.now() - t0} ms)`)
  } catch (err) {
    results.push({ name, ok: false, error: err.message.split('\n')[0] })
    console.log(`FAIL  ${name}\n      ${err.message.split('\n').slice(0, 3).join('\n      ')}`)
  }
}

const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL ?? 'msedge', headless: true })
const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: 'en-GB' })
const page = await context.newPage()
page.setDefaultTimeout(15000)
page.on('pageerror', (e) => consoleErrors.push(`pageerror: ${e.message}`))
page.on('console', (m) => {
  // map tiles come from the internet; ignore their network noise
  if (m.type() === 'error' && !/tile\.openstreetmap|ERR_INTERNET|Failed to load resource/.test(m.text())) consoleErrors.push(m.text())
})

const email = `e2e.${Date.now()}@example.com`
const password = 'E2eTest123'
const shot = (name) => page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: false })
const expectVisible = async (locator) => locator.first().waitFor({ state: 'visible' })

// Expected counts come from the public API (not hard-coded): the UI must match the database.
const publicLots = await (await fetch(`${BASE}/api/v1/locations`)).json()
const LOTS = publicLots.length
const SPACES = publicLots.reduce((n, l) => n + l.availability.total_spaces, 0)
const lotsFound = `${LOTS} car park${LOTS === 1 ? '' : 's'} found`

await step('landing page shows hero and live availability from the API', async () => {
  await page.goto(BASE)
  await expectVisible(page.getByRole('heading', { name: /find a parking space/i }))
  await expectVisible(page.getByText(/spaces free/))
  await expectVisible(page.getByText('Parking Marina'))
  await shot('01-landing')
  await page.getByRole('heading', { name: /used honestly/i }).scrollIntoViewIfNeeded()
  await shot('02-landing-ai')
})

await step('protected page redirects to login', async () => {
  await page.goto(`${BASE}/reservations`)
  await page.waitForURL('**/login')
})

await step('registration rejects a weak password client-side', async () => {
  await page.goto(`${BASE}/register`)
  await page.getByLabel('Full name').fill('E2E Tester')
  await page.getByLabel('E-mail').fill(email)
  await page.getByLabel('Password', { exact: true }).fill('weakpass')
  await page.getByLabel('Confirm password').fill('weakpass')
  await page.getByRole('button', { name: 'Create account' }).click()
  await expectVisible(page.getByText('Use at least one letter and one digit'))
  await shot('03-register-validation')
})

await step('registration succeeds and opens the parkings page', async () => {
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByLabel('Confirm password').fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()
  await page.waitForURL('**/parkings')
  await expectVisible(page.getByText(lotsFound))
  await page.locator('.leaflet-marker-icon > div').first().waitFor()
  // the base map really loaded (OpenStreetMap tiles need internet access)
  await page.locator('.leaflet-tile-loaded').first().waitFor({ timeout: 20000 })
  await page.waitForTimeout(800)
  await shot('04-find-parking')
})

await step('search filters the list', async () => {
  await page.getByPlaceholder(/search by name/i).fill('marina')
  await expectVisible(page.getByText('1 car park found'))
  await page.getByPlaceholder(/search by name/i).fill('')
  await expectVisible(page.getByText(lotsFound))
})

await step('recommendations: three ranked car parks, each score explained', async () => {
  const cards = page.getByTestId('recommendation')
  await cards.first().waitFor()
  const n = await cards.count()
  if (n !== Math.min(3, LOTS)) throw new Error(`expected ${Math.min(3, LOTS)} recommendations, got ${n}`)
  await expectVisible(page.getByText('#1', { exact: true }))
  await cards.first().getByRole('button', { name: 'Why?' }).click()
  await expectVisible(cards.first().getByText('Free spaces now'))
  await expectVisible(cards.first().getByText('Predicted availability'))
  await page.getByText('Recommended for you').scrollIntoViewIfNeeded()
  await shot('04b-recommendations')
  // another priority re-ranks through the API
  const reranked = page.waitForResponse((r) => r.url().includes('/recommendations?') && r.url().includes('w_price=0.5'))
  await page.getByRole('button', { name: 'Cheapest' }).click()
  await reranked
  await cards.first().waitFor()
})

let spaceCode
await step('book a space: choose window, pick a space, see price, confirm', async () => {
  await page.getByRole('link', { name: /Parking Marina/ }).first().click()
  await page.waitForURL(/\/parkings\/\d+$/)
  await expectVisible(page.getByRole('heading', { name: 'Parking Marina' }))
  // 2 hours instead of the default 1 — wait for the availability of the new window
  await Promise.all([
    page.waitForResponse((r) => r.url().includes('/spaces?') && decodeURIComponent(r.url()).includes('end=')),
    page.getByLabel(/Duration/).selectOption('120'),
  ])
  await page.locator('[aria-busy="false"]').first().waitFor()
  const free = page.locator('button[role="option"]:not([disabled])')
  await free.first().waitFor()
  spaceCode = (await free.nth(2).textContent()).trim()
  await free.nth(2).click()
  await expectVisible(page.getByText(/2 h × /))
  await expectVisible(page.getByText(/5,00/)) // 2 x 2.50 TND
  // a demo car park has no recorded history: no curve, and the page says why
  await expectVisible(page.getByText(/No occupancy history for this car park/))
  await shot('05-booking')
  await page.getByRole('button', { name: 'Confirm reservation' }).click()
  await page.waitForURL('**/reservations/current')
  await expectVisible(page.getByText('Starts in').or(page.getByText('Time remaining')))
  await expectVisible(page.getByText(spaceCode, { exact: true }))
  await page.waitForTimeout(1200)
  await shot('06-current-booking')
})

await step('the booked space is no longer selectable for the same window', async () => {
  await page.goBack()
  await page.waitForURL(/\/parkings\/\d+$/)
  await Promise.all([
    page.waitForResponse((r) => r.url().includes('/spaces?')),
    page.getByLabel(/Duration/).selectOption('120'),
  ])
  await page.locator('[aria-busy="false"]').first().waitFor()
  const booked = page.getByRole('option', { name: new RegExp(`Space ${spaceCode},`) })
  await booked.waitFor()
  if (!(await booked.isDisabled())) throw new Error(`${spaceCode} is still selectable`)
})

await step('history lists the booking; cancelling it works', async () => {
  await page.goto(`${BASE}/reservations`)
  await expectVisible(page.getByText('Confirmed'))
  await shot('07-history')
  await page.getByRole('button', { name: 'Cancel' }).first().click()
  await expectVisible(page.getByRole('dialog'))
  await page.getByRole('button', { name: 'Cancel booking' }).click()
  await expectVisible(page.getByText(/cancelled\./))
  await expectVisible(page.locator('article').getByText('Cancelled'))
})

await step('current booking page shows the empty state after cancellation', async () => {
  await page.goto(`${BASE}/reservations/current`)
  await expectVisible(page.getByText('No current or upcoming booking'))
})

await step('profile: update name, add and delete a vehicle', async () => {
  await page.goto(`${BASE}/profile`)
  await page.getByLabel('Full name').fill('E2E Tester Renamed')
  await page.getByRole('button', { name: 'Save changes' }).click()
  await expectVisible(page.getByText('Profile updated.'))
  await page.getByRole('button', { name: 'Add', exact: true }).click()
  await page.getByLabel('Plate number').fill('999 tun 1234')
  await page.getByLabel('Brand').fill('Peugeot')
  await page.getByRole('dialog').getByRole('button', { name: 'Save' }).click()
  await expectVisible(page.getByText('999 TUN 1234'))
  await shot('08-profile')
  await page.getByRole('button', { name: 'Delete 999 TUN 1234' }).click()
  await page.getByRole('button', { name: 'Remove' }).click()
  await expectVisible(page.getByText('No vehicle yet'))
})

await step('session survives a page reload', async () => {
  await page.reload()
  await expectVisible(page.getByText('E2E Tester Renamed').first())
})

await step('client cannot open the admin area', async () => {
  await page.goto(`${BASE}/admin`)
  await page.waitForURL('**/parkings')
})

await step('logout', async () => {
  await page.getByRole('button', { name: /E2E Tester Renamed/ }).click()
  await page.getByRole('menuitem', { name: 'Log out' }).click()
  await page.waitForURL(BASE + '/')
  await expectVisible(page.getByRole('link', { name: 'Log in' }).first())
})

await step('wrong password shows the API error', async () => {
  await page.goto(`${BASE}/login`)
  await page.getByLabel('E-mail').fill(email)
  await page.getByLabel('Password').fill('NotTheRight1')
  await page.getByRole('button', { name: 'Log in' }).click()
  await expectVisible(page.getByText('Incorrect email or password'))
})

await step('administrator login lands on the admin area', async () => {
  await page.getByLabel('E-mail').fill(env.ADMIN_EMAIL)
  await page.getByLabel('Password').fill(env.ADMIN_PASSWORD)
  await page.getByRole('button', { name: 'Log in' }).click()
  await page.waitForURL('**/admin')
  await expectVisible(page.getByRole('heading', { name: 'Dashboard', exact: true }))
})

// ---- administration ----------------------------------------------------------------
const API = `${BASE}/api/v1`
const clientToken = async () =>
  (await (await page.request.post(`${API}/auth/login`, { data: { email, password } })).json()).access_token

await step('admin dashboard: KPI tiles, three charts and a table view', async () => {
  const kpis = page.getByRole('region', { name: 'Key figures' })
  await expectVisible(kpis.getByText('Total spaces'))
  await expectVisible(kpis.getByText(String(SPACES), { exact: true }))
  await page.waitForFunction(() => document.querySelectorAll('.recharts-surface').length >= 3)
  await page.locator('.recharts-bar-rectangle path, .recharts-rectangle').first().waitFor()
  await page.waitForTimeout(900) // let the chart animations finish before the screenshot
  await shot('12-admin-dashboard')
  await page.getByRole('heading', { name: 'Car parks right now' }).scrollIntoViewIfNeeded()
  await shot('13-admin-dashboard-lower')
  await page.getByRole('button', { name: 'Table' }).first().click()
  await expectVisible(page.getByRole('columnheader', { name: /revenue/i }))
  await page.getByRole('button', { name: 'Chart' }).first().click()
})

await step('live monitor shows every space of the active car parks', async () => {
  await page.getByRole('link', { name: 'Live monitor' }).first().click()
  await page.waitForURL('**/admin/live')
  await page.locator('li[data-state]').first().waitFor()
  const n = await page.locator('li[data-state]').count()
  if (n !== SPACES) throw new Error(`expected ${SPACES} space tiles, got ${n}`)
  await shot('14-admin-live')
})

await step('locations: create a car park through the form (client-side validation first)', async () => {
  await page.getByRole('link', { name: 'Locations & spaces' }).click()
  await page.waitForURL('**/admin/locations')
  await expectVisible(page.getByRole('link', { name: 'Parking Marina' }))
  await page.getByRole('button', { name: 'New location' }).click()
  const dlg = page.getByRole('dialog')
  await dlg.getByLabel('Name').fill('E2E Test Parking')
  await dlg.getByLabel('Address').fill('1 Avenue des Tests')
  await dlg.getByLabel('Hourly rate (TND)').fill('abc')
  await dlg.getByRole('button', { name: 'Create location' }).click()
  await expectVisible(dlg.getByText('A price such as 1.50 (max 1000)'))
  await dlg.getByLabel('Hourly rate (TND)').fill('3.25')
  await dlg.locator('.leaflet-container').click({ position: { x: 120, y: 60 } }) // place the pin on the map
  await shot('15-admin-location-form')
  await dlg.getByRole('button', { name: 'Create location' }).click()
  await expectVisible(page.getByText('Location created.'))
  await expectVisible(page.getByRole('link', { name: 'E2E Test Parking' }))
})

await step('spaces: bulk-create, change a status inline, edit and delete one', async () => {
  await page.getByRole('link', { name: 'E2E Test Parking' }).click()
  await page.waitForURL(/\/admin\/locations\/\d+$/)
  await page.getByLabel('Prefix').fill('E')
  await page.getByLabel('How many').fill('6')
  await expectVisible(page.getByText('Creates E-01 … E-06'))
  await page.getByRole('button', { name: 'Add', exact: true }).click()
  await expectVisible(page.getByText('6 spaces created.'))
  await expectVisible(page.getByRole('heading', { name: 'Spaces (6)' }))
  await page.getByLabel('Status of E-02').selectOption('OUT_OF_SERVICE')
  await expectVisible(page.getByText(/5 free, 0 reserved,\s*0 occupied, 1 out of service/))
  await page.getByRole('button', { name: 'Edit E-03' }).click()
  await page.getByRole('dialog').getByLabel('Type').selectOption('EV')
  await page.getByRole('dialog').getByRole('button', { name: 'Save' }).click()
  await expectVisible(page.getByText('Space E-03 updated.'))
  await page.getByRole('button', { name: 'Delete E-06' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click()
  await expectVisible(page.getByRole('heading', { name: 'Spaces (5)' }))
  await shot('16-admin-spaces')
})

await step('locations: deactivate hides it from clients, then delete it', async () => {
  await page.getByRole('button', { name: 'Edit location' }).click()
  await page.getByRole('dialog').getByLabel(/Active \(visible/).uncheck()
  await page.getByRole('dialog').getByRole('button', { name: 'Save changes' }).click()
  await expectVisible(page.getByText(/INACTIVE/))
  const pub = await (await page.request.get(`${API}/locations`)).json()
  if (pub.some((l) => l.name === 'E2E Test Parking')) throw new Error('inactive location still listed publicly')
  await page.getByRole('link', { name: 'All locations' }).click()
  await page.getByRole('button', { name: 'Delete E2E Test Parking' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click()
  await expectVisible(page.getByText('E2E Test Parking deleted.'))
  await page.getByRole('link', { name: 'E2E Test Parking' }).waitFor({ state: 'detached' })
})

await step('reservations: filter by client, apply an allowed status change', async () => {
  // the test client books a second space through the API (2 h starting in 3 h)
  const token = await clientToken()
  const marina = (await (await page.request.get(`${API}/locations?q=marina`)).json())[0]
  const start = new Date(Math.ceil((Date.now() + 3 * 3600e3) / 900e3) * 900e3)
  const end = new Date(start.getTime() + 2 * 3600e3)
  const spaces = await (await page.request.get(`${API}/locations/${marina.id}/spaces`, { params: { start: start.toISOString(), end: end.toISOString() } })).json()
  const target = spaces.find((x) => x.is_available)
  const res = await page.request.post(`${API}/reservations`, {
    headers: { Authorization: `Bearer ${token}` },
    data: { space_id: target.id, start_time: start.toISOString(), end_time: end.toISOString() },
  })
  if (res.status() !== 201) throw new Error(`booking failed: ${res.status()}`)
  const booking = await res.json()

  await page.getByRole('link', { name: 'Reservations' }).click()
  await page.waitForURL('**/admin/reservations')
  await page.getByLabel('Client').fill(email)
  const rows = page.locator('tbody tr')
  await page.waitForFunction(() => document.querySelectorAll('tbody tr').length === 2)
  // the cancelled one is final, the new one can change
  await expectVisible(rows.getByText('Final'))
  const select = page.getByLabel(`Change status of reservation ${booking.id}`)
  const options = await select.locator('option').allTextContents()
  if (options.join('|') !== 'Set to…|In progress|Completed|Cancelled') throw new Error(`unexpected transitions: ${options}`)
  await shot('17-admin-reservations')
  await select.selectOption('CANCELLED')
  await expectVisible(page.getByRole('dialog').getByText('The space will be released.'))
  await page.getByRole('dialog').getByRole('button', { name: 'Apply' }).click()
  await expectVisible(page.getByText(`Reservation #${booking.id} → Cancelled.`))
  await page.waitForFunction(() => document.querySelectorAll('tbody tr td:last-child').length === 2 &&
    [...document.querySelectorAll('tbody tr td:last-child')].every((td) => td.textContent.includes('Final')))
})

await step('users: deactivate blocks the client, reactivate, delete refused (has reservations)', async () => {
  await page.getByRole('link', { name: 'Users' }).click()
  await page.waitForURL('**/admin/users')
  await page.getByLabel('Search').fill(email)
  await page.waitForFunction(() => document.querySelectorAll('tbody tr').length === 1)
  await page.getByRole('button', { name: 'Deactivate' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Deactivate' }).click()
  await expectVisible(page.locator('tbody').getByText('Inactive'))
  const login = await page.request.post(`${API}/auth/login`, { data: { email, password } })
  if (login.ok()) throw new Error('a deactivated account could still log in')
  await page.getByRole('button', { name: 'Reactivate' }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Reactivate' }).click()
  await expectVisible(page.locator('tbody').getByText('Active', { exact: true }))
  await page.getByRole('button', { name: `Delete ${email}` }).click()
  await page.getByRole('dialog').getByRole('button', { name: 'Delete' }).click()
  await expectVisible(page.getByText('This user has reservations and cannot be deleted; deactivate the account instead'))
  await page.getByRole('dialog').getByRole('button', { name: 'Keep' }).click()
  await page.getByLabel('Search').fill(env.ADMIN_EMAIL)
  await expectVisible(page.getByText('Manage your account in Profile'))
  await page.getByLabel('Search').fill('')
  await page.waitForFunction(() => document.querySelectorAll('tbody tr').length > 1)
  await shot('18-admin-users')
})

await step('AI page: service online, measured metrics, YOLO labelled as not trained by us', async () => {
  await page.getByRole('link', { name: 'AI detection' }).click()
  await page.waitForURL('**/admin/ai')
  await expectVisible(page.getByText('Trained classifier — MobileNetV3-Small'))
  await expectVisible(page.getByText('Online'))
  await expectVisible(page.getByText('not trained by us'))
})

await step('AI page: a camera is linked to a parking location (created once if missing)', async () => {
  const row = page.getByRole('listitem').filter({ hasText: 'UFPR05 — 5th floor view' })
  await expectVisible(row)
  const create = row.getByRole('button', { name: 'Create parking location' })
  if (await create.count()) {
    await create.click()
    await expectVisible(page.getByText(/created with 40 outlined spaces/))
  }
  await expectVisible(row.getByRole('link'))
})

let aiLocationId
await step('AI page: trained classifier on a real test-day sample, applied to the live status', async () => {
  await page.getByLabel('Parking location (camera)').selectOption({ label: 'PKLot camera — UFPR05' })
  aiLocationId = await page.getByLabel('Parking location (camera)').inputValue()
  const sample = page.getByRole('radiogroup', { name: 'Sample images' }).getByRole('radio').first()
  await sample.click()
  await page.getByRole('checkbox').check()
  const done = page.waitForResponse((r) => r.url().endsWith('/ai/detections') && r.request().method() === 'POST', { timeout: 120000 })
  await page.getByRole('button', { name: 'Run detection' }).click()
  const run = await (await done).json()
  if (run.total_spaces !== 40 || run.occupied_count + run.free_count !== 40) throw new Error(`unexpected counts ${JSON.stringify(run)}`)
  await expectVisible(page.getByRole('heading', { name: `Detection #${run.id} — PKLot camera — UFPR05` }))
  await expectVisible(page.getByText(/Agreement with the official PKLot annotation/))
  await expectVisible(page.getByRole('img', { name: /Annotated image/ }))
  // the live status now matches the detection
  const token = await page.evaluate(() => localStorage.getItem('sp_token'))
  const r = await page.request.get(`${API}/locations/${aiLocationId}/spaces`, { headers: { Authorization: `Bearer ${token}` } })
  const occ = (await r.json()).filter((s) => s.status === 'OCCUPIED').length
  if (occ !== run.occupied_count) throw new Error(`live status has ${occ} occupied, detection said ${run.occupied_count}`)
  await page.getByRole('img', { name: /Annotated image/ }).scrollIntoViewIfNeeded()
  await shot('19-admin-ai-classifier')
})

await step('AI page: YOLO (pretrained) on an uploaded image; history lists both runs', async () => {
  const dir = new URL('../../ai/service/assets/samples/pklot-ufpr05/', import.meta.url)
  const file = readdirSync(dir).find((f) => f.endsWith('.jpg'))
  await page.getByRole('radio', { name: 'Upload image or video' }).click()
  await page.getByLabel('Image or video file').setInputFiles(fileURLToPath(new URL(file, dir)))
  await page.getByRole('radio', { name: /YOLO/ }).check()
  await page.getByRole('checkbox').uncheck()
  const done = page.waitForResponse((r) => r.url().endsWith('/ai/detections') && r.request().method() === 'POST', { timeout: 120000 })
  await page.getByRole('button', { name: 'Run detection' }).click()
  const res = await done
  if (res.status() !== 201) throw new Error(`detection failed: ${res.status()} ${await res.text()}`)
  const run = await res.json()
  await expectVisible(page.getByRole('heading', { name: `Detection #${run.id} — PKLot camera — UFPR05` }))
  await expectVisible(page.getByText('No — pretrained on COCO'))
  await expectVisible(page.getByText(/Amber boxes = vehicles found by YOLO/))
  const history = page.getByRole('table')
  await expectVisible(history.getByText('YOLO (pretrained)'))
  await expectVisible(history.getByText('Trained classifier'))
  await shot('19b-admin-ai-yolo')
})

await step('camera car park page: predicted occupancy chart for the chosen day', async () => {
  const cam = (await (await fetch(`${BASE}/api/v1/locations`)).json()).find((l) => l.camera_id === 'pklot-ufpr05')
  if (!cam) throw new Error('the UFPR05 camera location is missing')
  await page.goto(`${BASE}/parkings/${cam.id}`)
  await expectVisible(page.getByRole('heading', { name: /Predicted occupancy — / }))
  await expectVisible(page.getByText(/learned from the real recordings of PKLot UFPR05/))
  await page.locator('.recharts-area-curve').first().waitFor()
  await page.getByRole('heading', { name: /Predicted occupancy — / }).scrollIntoViewIfNeeded()
  await shot('19c-location-forecast')
})

await step('admin Predictions page: interactive chart, table view, measured evaluation', async () => {
  await page.goto(`${BASE}/admin`)
  await page.getByRole('link', { name: 'Predictions' }).first().click()
  await page.waitForURL('**/admin/predictions')
  await page.locator('.recharts-area-curve').first().waitFor()
  await expectVisible(page.getByText('deployed', { exact: true }))
  await expectVisible(page.getByText('How the model was chosen and tested'))
  // hover the curve: tooltip with the predicted share
  const box = await page.locator('.recharts-surface').first().boundingBox()
  await page.mouse.move(box.x + box.width * 0.45, box.y + box.height * 0.5)
  await expectVisible(page.getByText('Predicted occupied'))
  await shot('19d-admin-predictions')
  // another car park and a Saturday
  const next = page.waitForResponse((r) => r.url().includes('/ai/forecast/pklot-pucpr'))
  await page.getByLabel('Car park').selectOption('pklot-pucpr')
  await next
  const sat = page.waitForResponse((r) => r.url().includes('date=2026-12-19'))
  await page.getByLabel('Date').fill('2026-12-19')
  await sat
  await expectVisible(page.getByText(/weekend profile/))
  await page.getByRole('button', { name: 'Table', exact: true }).first().click()
  await expectVisible(page.getByRole('columnheader', { name: 'Predicted occupied' }))
  await page.getByText('How the model was chosen and tested').scrollIntoViewIfNeeded()
  await shot('19e-admin-predictions-eval')
})

await step('the API itself refuses admin endpoints to a client (403)', async () => {
  const token = await clientToken()
  const r = await page.request.get(`${API}/stats/overview`, { headers: { Authorization: `Bearer ${token}` } })
  if (r.status() !== 403) throw new Error(`expected 403, got ${r.status()}`)
})

// ---- responsive checks -------------------------------------------------------------
const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true })
const m = await mobile.newPage()
m.setDefaultTimeout(15000)
m.on('pageerror', (e) => consoleErrors.push(`mobile pageerror: ${e.message}`))
{
  const r = await m.request.post(`${API}/auth/login`, { data: { email: env.ADMIN_EMAIL, password: env.ADMIN_PASSWORD } })
  const { access_token } = await r.json()
  await mobile.addInitScript((t) => localStorage.setItem('sp_token', t), access_token)
}
for (const [name, path] of [['09-mobile-landing', '/'], ['10-mobile-parkings', '/parkings'], ['20-mobile-admin', '/admin'], ['21-mobile-admin-reservations', '/admin/reservations'], ['22-mobile-admin-ai', '/admin/ai'], ['23-mobile-admin-predictions', '/admin/predictions']]) {
  await step(`mobile (390 px): ${path} has no horizontal overflow`, async () => {
    await m.goto(BASE + path)
    await m.waitForLoadState('networkidle').catch(() => {})
    await m.waitForTimeout(800)
    // any visible element sticking out of the viewport (also catches content clipped by overflow:hidden)
    const offenders = await m.evaluate(() => {
      const w = window.innerWidth
      return [...document.querySelectorAll('body *')]
        .filter((el) => {
          const r = el.getBoundingClientRect()
          // tables and the admin tab bar scroll horizontally inside their own box: that is intended
          return r.width > 0 && r.height > 0 && r.right > w + 1 && !el.closest('.leaflet-container, .overflow-x-auto, .overflow-auto')
        })
        .slice(0, 3)
        .map((el) => `${el.tagName.toLowerCase()}.${String(el.className).split(' ')[0]} right=${Math.round(el.getBoundingClientRect().right)}`)
    })
    if (offenders.length) throw new Error(`elements wider than the ${390}px screen: ${offenders.join(', ')}`)
    await m.screenshot({ path: `${SHOTS}/${name}.png` })
  })
}
await step('mobile: menu button opens navigation; map tab shows the map', async () => {
  await m.goto(`${BASE}/parkings`)
  await m.getByRole('button', { name: 'Open menu' }).click()
  await expectVisible(m.getByRole('navigation', { name: 'Mobile' }))
  await m.getByRole('button', { name: 'Close menu' }).click()
  await m.getByRole('tab', { name: 'Map' }).click()
  await m.locator('.leaflet-marker-icon > div').first().waitFor()
  await m.locator('.leaflet-tile-loaded').first().waitFor({ timeout: 20000 })
  await m.waitForTimeout(800)
  // every car park pin must be inside the visible map area (map fitted after being un-hidden)
  const inView = await m.evaluate(() => {
    const box = document.querySelector('.leaflet-container').getBoundingClientRect()
    const pins = [...document.querySelectorAll('.leaflet-marker-icon > div')]
    return [pins.filter((el) => {
      const r = el.getBoundingClientRect()
      return r.left >= box.left && r.right <= box.right && r.top >= box.top && r.bottom <= box.bottom
    }).length, pins.length]
  })
  const [visible, total] = inView
  if (total !== LOTS || visible !== total) throw new Error(`only ${visible}/${total} car park pins are visible on the mobile map`)
  await m.screenshot({ path: `${SHOTS}/11-mobile-map.png` })
})

await step('no JavaScript errors in the browser console', async () => {
  if (consoleErrors.length) throw new Error(consoleErrors.slice(0, 5).join(' | '))
})

await browser.close()
const failed = results.filter((r) => !r.ok)
console.log(`\n${results.length - failed.length}/${results.length} steps passed · test account: ${email}`)
process.exit(failed.length ? 1 : 0)
