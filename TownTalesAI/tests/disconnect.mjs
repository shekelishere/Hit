// Starts a real video from the phone app, takes the phone away, and checks the PC keeps working and the phone catches up.
//   node tests/disconnect.mjs ["idea"]      same environment as ui.mjs, plus DOWN_CMD / UP_CMD to cut and restore the phone's network
import { createRequire } from 'node:module'
import { execSync } from 'node:child_process'
let pw
try { pw = createRequire(import.meta.url)('playwright') } catch { pw = createRequire(execSync('npm root -g').toString().trim() + '/')('playwright') }
const PC = process.env.PC_URL ?? 'http://localhost:8787', PHONE = process.env.PHONE_URL ?? 'http://localhost:8788'
const pc = async (path, method = 'GET', body) => (await fetch(PC + '/api' + path, { method, headers: { 'Content-Type': 'application/json' }, body: body && JSON.stringify(body) })).json()
const wait = (s) => new Promise((r) => setTimeout(r, s * 1000))
let failed = 0
const ok = (name, pass, extra = '') => { if (!pass) failed++; console.log(`${pass ? 'ok  ' : 'FAIL'} ${name}  ${extra}`) }

const browser = await pw.chromium.launch({ args: process.env.CHROME_ARGS?.split(' ') ?? [] })
const context = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true })
let page = await context.newPage()
const { code } = await pc('/pair/start', 'POST', {})
await page.goto(`${PHONE}/pair#${code}`)
await page.getByRole('button', { name: 'Pair this device' }).tap()
await page.getByRole('navigation', { name: 'Main' }).waitFor()

await page.goto(PHONE + '/create')
if (process.argv[2]) await page.locator('#idea').fill(process.argv[2])
await page.getByLabel('Length').selectOption('32')
await page.getByLabel('Picture size').selectOption('draft')
await page.getByRole('button', { name: /Write this story|Invent a story/ }).tap()
await page.waitForURL(/\/project\//)
const id = page.url().split('/project/')[1].split(/[?#]/)[0]
const job = async () => (await pc('/jobs')).find((j) => j.project_id === id)
ok('the phone started a job', (await job()).status !== 'failed', id)
while ((await job()).status === 'queued') await wait(0.5)

await page.close()
if (process.env.DOWN_CMD) execSync(process.env.DOWN_CMD)
const before = await job()
console.log(`     phone gone at ${(before.progress * 100).toFixed(1)}%: ${before.message}`)
let now = before
for (let i = 0; i < 120 && now.progress <= before.progress + 0.005; i++) { await wait(1); now = await job() }
ok('the PC kept working without the phone', now.status === 'running' && now.progress > before.progress, `${(now.progress * 100).toFixed(1)}% ${now.message}`)
if (process.env.UP_CMD) execSync(process.env.UP_CMD)

page = await context.newPage()
for (let i = 0; i < 6; i++) { try { await page.goto(`${PHONE}/project/${id}`); break } catch { await wait(2) } }
const bar = page.getByRole('progressbar').first()
await bar.waitFor({ timeout: 30000 })
const shown = async () => parseFloat(await bar.getAttribute('aria-valuenow') ?? await bar.getAttribute('value') ?? 'NaN')
const first = await shown(), server = (await job()).progress * 100
ok('reopening shows the live progress, still paired', Math.abs(first - server) < 5, `phone ${first}, PC ${server.toFixed(1)}`)
let later = first
for (let i = 0; i < 120 && later <= first; i++) { await wait(1); later = await shown() }
ok('progress keeps moving on the phone', later > first, `${first} to ${later}`)
console.log(failed ? `${failed} failed` : 'All passed', id)
await browser.close()
process.exit(failed ? 1 : 0)
