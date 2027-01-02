// Drives the phone and desktop apps in Chromium against a running server that has at least one finished video.
//   node tests/ui.mjs [screenshot-folder]        PHONE_URL=https://... tests through Tailscale instead of the local remote port
import { createRequire } from 'node:module'
import fs from 'node:fs'
import { execSync } from 'node:child_process'
const require = createRequire(import.meta.url)
let pw
try { pw = require('playwright') } catch { pw = createRequire(execSync('npm root -g').toString().trim() + '/')('playwright') }
const PC = process.env.PC_URL ?? 'http://localhost:8787'
const PHONE = process.env.PHONE_URL ?? 'http://localhost:8788'
const shots = process.argv[2]
if (shots) fs.mkdirSync(shots, { recursive: true })
let failed = 0
const ok = (name, pass, extra = '') => { if (!pass) failed++; console.log(`${pass ? 'ok  ' : 'FAIL'} ${name}${extra ? '  ' + extra : ''}`) }
const pc = async (path, method = 'GET', body) => (await fetch(PC + '/api' + path, { method, headers: { 'Content-Type': 'application/json' }, body: body && JSON.stringify(body) })).json()

const browser = await pw.chromium.launch({ args: process.env.CHROME_ARGS?.split(' ') ?? [] })
const done = (await pc('/projects')).find((p) => p.video && !p.job)
if (done) done.stage = !!(await pc(`/projects/${done.id}`)).scenes[0].shot
if (!done) { console.log('No finished video to test with.'); process.exit(2) }

async function phone(width) {
  const context = await browser.newContext({ viewport: { width, height: width === 360 ? 740 : 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 2, acceptDownloads: true })
  await context.addInitScript(() => {
    window.__shared = null
    navigator.canShare = (d) => !!d.files
    navigator.share = async (d) => { window.__shared = { name: d.files[0].name, type: d.files[0].type, size: d.files[0].size, title: d.title } }
  })
  const page = await context.newPage()
  page.on('pageerror', (e) => ok(`${width} no script errors`, false, e.message))
  return { context, page }
}
const layout = (page) => page.evaluate(() => {
  const w = document.documentElement.clientWidth
  const shown = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 }
  const target = (e) => (e.closest('label.switch,.chips label,.swatches label,.pick') || e).getBoundingClientRect()
  return {
    wide: document.documentElement.scrollWidth > w || [...document.querySelectorAll('#root *')].some((e) => shown(e) && !e.closest('.strip') && e.getBoundingClientRect().right > w + 1),
    small: [...document.querySelectorAll('button,a,input,select,textarea')].filter((e) => shown(e) && !e.closest('p') && (target(e).height < 43.5 || target(e).width < 43.5)).map((e) => (e.ariaLabel || e.textContent || e.type).slice(0, 24)),
    clipped: [...document.querySelectorAll('textarea')].filter((e) => shown(e) && e.scrollHeight > e.clientHeight + 2).length,
    zoomy: [...document.querySelectorAll('input:not([type=range],[type=checkbox],[type=radio]),textarea,select')].some((e) => parseFloat(getComputedStyle(e).fontSize) < 16),
  }
})
async function pairPhone(page, width) {
  await page.goto(PHONE + '/library')
  await page.getByRole('heading', { name: 'Pair with your PC' }).waitFor()
  await page.getByLabel('Pairing code').fill('WRONG234')
  await page.getByRole('button', { name: 'Pair this device' }).tap()
  ok(`${width} wrong code is refused`, await page.getByRole('alert').waitFor().then(() => true))
  const { code } = await pc('/pair/start', 'POST', {})
  await page.goto('about:blank')
  await page.goto(`${PHONE}/pair#${code}`) // what scanning the QR code opens
  await page.getByRole('button', { name: 'Pair this device' }).tap()
  await page.getByRole('navigation', { name: 'Main' }).waitFor()
  ok(`${width} pairs from the QR link`, !page.url().includes(code))
}

for (const width of [360, 390, 430]) {
  const { context, page } = await phone(width)
  await pairPhone(page, width)
  for (const [name, path] of [['home', '/'], ['create', '/create'], ['queue', '/queue'], ['library', '/library'], ['settings', '/settings'], ['project', `/project/${done.id}`]]) {
    await page.goto(PHONE + path)
    await page.waitForTimeout(700)
    const l = await layout(page)
    ok(`${width} ${name} layout`, !l.wide && !l.small.length && !l.zoomy, l.wide || l.small.length || l.zoomy ? JSON.stringify(l) : '')
    if (shots) await page.screenshot({ path: `${shots}/${name}-${width}.png` })
  }
  for (const tab of ['Story', 'Look and sound']) {
    await page.getByRole('button', { name: tab, exact: true }).tap()
    await page.waitForTimeout(250)
    const l = await layout(page)
    ok(`${width} ${tab} tab layout`, !l.wide && !l.small.length, JSON.stringify(l.small))
  }
  await page.getByRole('button', { name: /^Scenes/ }).tap()
  await page.locator('.scene').nth(1).tap()
  const sheet = page.getByRole('dialog')
  await sheet.waitFor()
  await page.waitForTimeout(400)
  const box = await sheet.boundingBox()
  ok(`${width} scene sheet fits`, box.x >= 0 && box.x + box.width <= width && box.y >= 0 && !(await layout(page)).wide && !(await layout(page)).clipped)
  if (shots) await page.screenshot({ path: `${shots}/sheet-${width}.png` })
  await page.goBack()
  await sheet.waitFor({ state: 'detached' })
  ok(`${width} back button closes the sheet, not the page`, page.url().endsWith(done.id))

  if (width === 390) {
    const before = await pc(`/projects/${done.id}`)
    await page.locator('.scene').nth(1).tap()
    const field = page.getByRole('dialog').getByLabel(done.stage ? 'Line' : 'Narration', { exact: true })
    await field.fill(before.scenes[1].text + ' Nobody asked.')
    await page.getByRole('dialog').getByText('Saved').waitFor()
    await page.waitForTimeout(1200)
    const after = await pc(`/projects/${done.id}`)
    ok('edit on the phone is saved on the PC', after.scenes[1].text.endsWith('Nobody asked.') && after.video.stale)
    ok('only the video goes stale, pictures are kept', after.scenes.every((s) => !s.image_stale))
    await field.fill(before.scenes[1].text)
    let stale = true
    for (let i = 0; i < 20 && stale; i++) { await page.waitForTimeout(500); stale = (await pc(`/projects/${done.id}`)).video.stale }
    ok('undoing the edit makes the video current again', !stale)
    await page.getByRole('button', { name: 'Close', exact: true }).tap()

    await page.getByRole('button', { name: 'Watch full screen' }).first().tap()
    await page.waitForFunction(() => document.querySelector('.player video')?.currentTime > 0.4, null, { timeout: 15000 })
    const v = await page.evaluate(() => { const e = document.querySelector('.player video'); const r = e.getBoundingClientRect(); return { w: e.videoWidth, h: e.videoHeight, full: r.width === innerWidth && r.height > innerHeight * 0.8 } })
    ok('plays full screen', v.w === 1080 && v.h === 1920 && v.full, JSON.stringify(v))
    if (shots) await page.screenshot({ path: `${shots}/player-${width}.png` })
    await page.getByRole('dialog').getByRole('button', { name: 'Share' }).tap()
    await page.waitForFunction(() => window.__shared, null, { timeout: 30000 })
    const shared = await page.evaluate(() => window.__shared)
    ok('hands the whole video to the share sheet', shared.size === done.video.bytes && shared.type === 'video/mp4', JSON.stringify(shared))
    const [d] = await Promise.all([page.waitForEvent('download'), page.getByRole('dialog').getByRole('link', { name: /Download/ }).tap()])
    ok('downloads the whole video', fs.statSync(await d.path()).size === done.video.bytes, d.suggestedFilename())
    await page.getByRole('button', { name: 'Close video' }).tap()

    await page.goto(PHONE + '/')
    await page.evaluate(() => navigator.serviceWorker.ready.then(() => navigator.serviceWorker.controller || new Promise((r) => navigator.serviceWorker.addEventListener('controllerchange', r))))
    await page.reload(); await page.waitForTimeout(800)
    const m = await page.evaluate(() => fetch('/manifest.webmanifest').then((r) => r.json()))
    ok('is installable', m.display === 'standalone' && m.icons.some((i) => i.sizes === '512x512') && m.icons.some((i) => i.purpose === 'maskable'))
    await context.setOffline(true)
    await page.getByText('Reconnecting').waitFor({ timeout: 15000 })
    ok('says so when the connection drops', true)
    await page.reload()
    await page.getByText('Looking for your PC').waitFor({ timeout: 15000 })
    ok('opens without a connection', true)
    if (shots) await page.screenshot({ path: `${shots}/offline-${width}.png` })
    await context.setOffline(false)
    await page.getByRole('navigation', { name: 'Main' }).waitFor({ timeout: 20000 })
    ok('reconnects by itself', true)
  }
  const { devices } = await pc('/devices')
  await pc(`/devices/${devices[0].id}`, 'DELETE')
  await page.goto(PHONE + '/library')
  await page.getByRole('heading', { name: 'Pair with your PC' }).waitFor()
  ok(`${width} removed device is locked out`, true)
  await context.close()
}

for (const width of [1024, 1440, 1920]) {
  const page = await browser.newPage({ viewport: { width, height: 900 } })
  page.on('pageerror', (e) => ok(`${width} no script errors`, false, e.message))
  for (const [name, path] of [['home', '/'], ['create', '/create'], ['queue', '/queue'], ['library', '/library'], ['settings', '/settings'], ['project', `/project/${done.id}`]]) {
    await page.goto(PC + path)
    await page.waitForTimeout(700)
    ok(`${width} desktop ${name}`, !(await layout(page)).wide && (await page.locator('.side-nav').count()) === 1 && (await page.locator('.tabs').count()) === 0)
    if (shots) await page.screenshot({ path: `${shots}/${name}-${width}.png` })
  }
  await page.close()
}
await browser.close()
console.log(failed ? `${failed} failed` : 'All passed')
process.exit(failed ? 1 : 0)
