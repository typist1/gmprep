/** Drives headless Chrome for checks. Use with tools/demo.py:
 *
 *   import { open } from '<repo>/tools/browser.mjs'
 *   const page = await open()                 // the app at $DEMO
 *   await page.go('#/insights')
 *   await page.waitFor("document.querySelector('h1')")
 *   await page.click('.go'); await page.type('text'); await page.key('ArrowRight')
 *   console.log(await page.js('document.title'), page.errors)
 *   await page.shot('/tmp/x.png'); await page.size(390, 800); await page.close()
 */
import { spawn } from 'node:child_process'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
const sleep = (ms) => new Promise((done) => setTimeout(done, ms))

export async function open(address = process.env.DEMO, width = 1280, height = 860) {
  const profile = mkdtempSync(join(tmpdir(), 'gmprep-'))
  const chrome = spawn(CHROME, [
    '--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`,
    '--no-first-run', '--mute-audio', `--window-size=${width},${height}`, 'about:blank',
  ])
  // A script that crashes must not leave its Chrome running.
  process.once('exit', () => chrome.kill())
  const port = await new Promise((done, fail) => {
    let text = ''
    chrome.stderr.on('data', (data) => {
      text += data
      const match = /ws:\/\/127\.0\.0\.1:(\d+)\//.exec(text)
      if (match) done(match[1])
    })
    chrome.on('exit', () => fail(new Error(`Chrome stopped: ${text}`)))
  })
  let target
  while (!target) {
    const tabs = await (await fetch(`http://127.0.0.1:${port}/json`)).json()
    target = tabs.find((tab) => tab.type === 'page')
    if (!target) await sleep(100)
  }
  const socket = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((done) => (socket.onopen = done))
  const waiting = new Map()
  const errors = []
  let last = 0
  socket.onmessage = ({ data }) => {
    const { id, result, method, params } = JSON.parse(data)
    if (id) waiting.get(id)?.(result)
    else if (method === 'Runtime.exceptionThrown') {
      errors.push(params.exceptionDetails.exception?.description ?? params.exceptionDetails.text)
    } else if (method === 'Runtime.consoleAPICalled' && params.type === 'error') {
      errors.push(params.args.map((arg) => arg.value ?? arg.description).join(' '))
    }
  }
  const send = (method, params = {}) =>
    new Promise((done) => {
      waiting.set(++last, done)
      socket.send(JSON.stringify({ id: last, method, params }))
    })
  async function js(expression) {
    const { result, exceptionDetails } = await send('Runtime.evaluate', {
      expression, awaitPromise: true, returnByValue: true,
    })
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? expression)
    return result.value
  }
  async function waitFor(expression, ms = 15000) {
    const end = Date.now() + ms
    while (Date.now() < end) {
      const value = await js(`!!(${expression})`)
      if (value) return
      await sleep(100)
    }
    throw new Error(`Waited too long for ${expression}`)
  }
  const size = (w, h) =>
    send('Emulation.setDeviceMetricsOverride', {
      width: w, height: h, deviceScaleFactor: 1, mobile: w < 768,
    })
  await send('Runtime.enable')
  await size(width, height)
  await send('Page.navigate', { url: address })
  await waitFor("document.querySelector('header')")
  return {
    errors, js, send, size, sleep, waitFor,
    go: (hash) => js(`location.hash = ${JSON.stringify(hash)}`),
    click: async (selector) => {
      await waitFor(`document.querySelector(${JSON.stringify(selector)})`)
      await js(`document.querySelector(${JSON.stringify(selector)}).click()`)
    },
    type: (text) => send('Input.insertText', { text }),
    key: (key) =>
      js(`document.body.dispatchEvent(new KeyboardEvent('keydown', { key: ${JSON.stringify(key)}, bubbles: true }))`),
    /** Plays a move by clicking its two squares, like "e2e4". */
    move: async (uci) => {
      for (const square of [uci.slice(0, 2), uci.slice(2, 4)]) {
        const box = await js(`(() => { const r = document.querySelector('[data-square="${square}"]')
          .getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 } })()`)
        for (const type of ['mousePressed', 'mouseReleased']) {
          await send('Input.dispatchMouseEvent', { type, ...box, button: 'left', clickCount: 1 })
        }
        await sleep(80)
      }
    },
    shot: async (path) => {
      const { data } = await send('Page.captureScreenshot')
      writeFileSync(path, Buffer.from(data, 'base64'))
    },
    close: async () => {
      socket.close()
      chrome.removeAllListeners('exit')
      chrome.kill()
      await new Promise((done) => chrome.on('close', done))
      rmSync(profile, { recursive: true, force: true })
    },
  }
}
