// Reika for Zen — the browser end of reika-desktopd (docs/companion/SPEC.md Phase 4).
// Ported from Clawd's resources/extension/background.js (MIT, see LICENSE.clawd) to a Firefox
// WebExtension. Instead of a WebSocket to 127.0.0.1 it talks to reika-desktopd through native
// messaging: Zen starts the `reika_desktopd` host (as Suzu), which relays to the daemon's
// Suzu-only Unix socket. Nothing listens on the network.
//
// It only answers the daemon's requests: snapshot, getPage, getDraft, putDraft. It reads only the
// active tab of the last focused window. It never clicks, presses keys or submits: the only page
// change it can make is replacing the text of the focused text field (putDraft) or putting the
// previous text back (restore, from the popup).
'use strict'

const HOST = 'reika_desktopd'
const PAGE_CHARS = 24000

let port = null
let retry = 1000
let state = { host: false, daemon: false, error: 'Starting…' }
// The last putDraft, so the popup can offer a one-click restore.
let lastWrite = null // { tabId, fieldId, old, url, at }

function setState(s) {
  state = { ...state, ...s }
  const ok = state.host && state.daemon
  browser.browserAction.setBadgeText({ text: ok ? (lastWrite ? '↺' : '') : '!' })
  browser.browserAction.setBadgeBackgroundColor({ color: ok ? '#7a6fd0' : '#d77757' })
  browser.runtime.sendMessage({ type: 'state', state: view() }).catch(() => {})
}

function view() {
  return {
    ...state,
    restore: lastWrite ? { preview: lastWrite.old.slice(0, 120), url: lastWrite.url, at: lastWrite.at } : null,
  }
}

// Every read Reika makes flashes the toolbar badge, so Suzu can see when she looks (review H1).
let flashTimer = null
function flashRead() {
  browser.browserAction.setBadgeText({ text: '👁' })
  browser.browserAction.setBadgeBackgroundColor({ color: '#f9e2af' })
  clearTimeout(flashTimer)
  flashTimer = setTimeout(() => setState({}), 2500)
}

function connect() {
  if (port) return
  try {
    port = browser.runtime.connectNative(HOST)
  } catch (e) {
    port = null
    setState({ host: false, daemon: false, error: `Native host missing: ${e.message || e}` })
    return schedule()
  }
  setState({ host: true, error: 'Waiting for reika-desktopd…' })
  port.onMessage.addListener((msg) => void onMessage(msg))
  port.onDisconnect.addListener((p) => {
    const why = (p && p.error && p.error.message) || 'native host exited'
    port = null
    setState({ host: false, daemon: false, error: `Native host: ${why}` })
    schedule()
  })
}

function schedule() {
  setTimeout(connect, retry)
  retry = Math.min(30000, retry * 2)
}

function send(obj) {
  if (port) port.postMessage(obj)
}

async function onMessage(msg) {
  if (!msg || typeof msg !== 'object') return
  if (msg.type === 'status') {
    // From the host: is the daemon socket connected?
    if (msg.daemon) {
      retry = 1000
      setState({ daemon: true, error: '' })
      send({ type: 'hello', version: browser.runtime.getManifest().version })
    } else setState({ daemon: false, error: msg.error || 'reika-desktopd is not running.' })
    return
  }
  if (typeof msg.id !== 'number' || typeof msg.method !== 'string') return
  const params = msg.params && typeof msg.params === 'object' ? msg.params : {}
  try {
    let result
    if (msg.method === 'snapshot') result = await snapshot()
    else if (msg.method === 'getPage') result = await getPage(params)
    else if (msg.method === 'getDraft') result = await getDraft()
    else if (msg.method === 'putDraft') result = await putDraft(params)
    else throw new Error(`Unknown method ${msg.method}`)
    send({ id: msg.id, result })
  } catch (e) {
    send({ id: msg.id, error: String((e && e.message) || e) })
  }
}

// ---------------------------------------------------------------------------------------------
// Tabs
// ---------------------------------------------------------------------------------------------

async function activeTab() {
  let [tab] = await browser.tabs.query({ active: true, lastFocusedWindow: true })
  if (!tab) {
    // No window has had focus yet (e.g. right after start, or headless): the last focused
    // normal window still names one.
    const win = await browser.windows.getLastFocused({ windowTypes: ['normal'] }).catch(() => null)
    if (win) [tab] = await browser.tabs.query({ active: true, windowId: win.id })
  }
  if (!tab || tab.id === undefined || !/^https?:/.test(tab.url || '')) return null
  return tab
}

async function inTab(tabId, func, args = []) {
  // Top frame only; runs in this extension's content-script sandbox, not in the page's own JS.
  const [res] = await browser.scripting.executeScript({ target: { tabId }, func, args })
  if (!res || res.error) throw new Error((res && res.error && res.error.message) || 'The page could not be scripted.')
  return res.result
}

async function snapshot() {
  const tab = await activeTab()
  if (!tab) return null
  let field = { field_id: null, text: null }
  try {
    field = await inTab(tab.id, pageFocusedField)
  } catch (e) {
    /* a page that cannot be scripted still has a URL and title */
  }
  // Without private-window permission, "last focused" resolves to the newest NORMAL window even
  // while Suzu is in a private one (review M3). focused=false tells the daemon not to take this
  // tab as "what Suzu sees" at summon.
  // The page's own selection (Phase 6): the Wayland primary selection is unreliable while typing
  // with dead keys (fcitx5 compose puts a lone accent there).
  let selection = null
  try {
    selection = await inTab(tab.id, pageSelection)
  } catch (e) {
    /* unscriptable page: the daemon falls back to the primary selection */
  }
  const win = await browser.windows.get(tab.windowId).catch(() => null)
  return { tab_id: tab.id, field_id: field.field_id, url: tab.url, title: tab.title || '', draft: field.text,
    selection, focused: !!(win && win.focused) }
}

async function getPage({ max_chars }) {
  const tab = await activeTab()
  if (!tab) throw new Error('No web page is active in Zen.')
  const cap = Math.max(1000, Math.min(Number(max_chars) || PAGE_CHARS, 60000))
  await browser.scripting.executeScript({ target: { tabId: tab.id }, files: ['vendor/Readability.js'] })
  const out = await inTab(tab.id, pageExtract, [cap])
  if (!out) throw new Error('The page could not be read.')
  flashRead()
  return out
}

async function getDraft() {
  const tab = await activeTab()
  if (!tab) throw new Error('No web page is active in Zen.')
  const f = await inTab(tab.id, pageFocusedField)
  flashRead()
  return { found: f.field_id !== null, text: f.text || '', kind: f.kind, url: tab.url, title: tab.title || '' }
}

async function putDraft({ tab_id, field_id, text }) {
  if (typeof text !== 'string') throw new Error('text is required')
  const tab = await activeTab()
  // reika-desktopd already compared tab and field with the summon grant; check again here,
  // at the moment of writing, so nothing changes between its check and this write.
  if (!tab || tab.id !== tab_id) throw new Error('refused: a different tab is active')
  if (!field_id) throw new Error('refused: no field')
  // Focus is checked inside the same injected call as the write (review L2): no gap between them.
  const r = await inTab(tab.id, pageWriteField, [field_id, text, true])
  if (!r.ok) throw new Error(`refused: ${r.error}`)
  lastWrite = { tabId: tab.id, fieldId: field_id, old: r.old, url: tab.url, at: Date.now() }
  setState({})
  return { ok: true, message: 'Put the new text in the box. Nothing was posted. Suzu can restore the old draft from the Reika button.' }
}

async function restore() {
  if (!lastWrite) return { ok: false, error: 'Nothing to restore.' }
  const w = lastWrite
  try {
    const r = await inTab(w.tabId, pageWriteField, [w.fieldId, w.old, false])
    if (!r.ok) return { ok: false, error: r.error }
  } catch (e) {
    return { ok: false, error: String((e && e.message) || e) }
  }
  lastWrite = null
  setState({})
  return { ok: true }
}

// ---------------------------------------------------------------------------------------------
// Page functions. Each runs inside the tab and must be self-contained (they are serialised).
// Field ids live in this extension's sandbox (globalThis.__reika); the page cannot see or forge them.
// ---------------------------------------------------------------------------------------------

function pageSelection() {
  // Text selected inside a <textarea>/<input> is not part of window.getSelection(): read the
  // focused box's own range first (seen live: a term selected in the post box came back empty).
  let el = document.activeElement
  while (el && el.shadowRoot && el.shadowRoot.activeElement) el = el.shadowRoot.activeElement
  if (el && (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') && el.type !== 'password' &&
      typeof el.selectionStart === 'number' && el.selectionEnd > el.selectionStart) {
    const t = String(el.value || '').slice(el.selectionStart, el.selectionEnd)
    if (t.trim()) return t.slice(0, 16000)
  }
  const t = String(window.getSelection ? window.getSelection() : '')
  return t.trim() ? t.slice(0, 16000) : null
}

function pageFocusedField() {
  const R = (globalThis.__reika = globalThis.__reika || { ids: new WeakMap(), els: new Map() })
  let el = document.activeElement
  while (el && el.shadowRoot && el.shadowRoot.activeElement) el = el.shadowRoot.activeElement
  const textInput = (e) => e.tagName === 'INPUT' && /^(text|search|email|url)$/i.test(e.type || 'text')
  // Never credentials, payment or one-time codes (review H1): such a field counts as not editable.
  const sensitive = (e) => e.tagName === 'INPUT' && (/^numeric$/i.test(e.inputMode || '') ||
    /(^|\s)(cc-[a-z-]+|one-time-code|current-password|new-password|username|webauthn)(\s|$)/i.test(e.autocomplete || ''))
  const editable = (e) =>
    !!e && !e.disabled && !e.readOnly && !sensitive(e) && (e.isContentEditable || e.tagName === 'TEXTAREA' || textInput(e))
  if (!editable(el)) return { field_id: null, text: null, kind: null }
  let id = R.ids.get(el)
  if (!id) {
    id = crypto.randomUUID()
    R.ids.set(el, id)
    R.els.set(id, new WeakRef(el))
  }
  const text = el.isContentEditable ? el.innerText : el.value
  return { field_id: id, text: text || '', kind: el.isContentEditable ? 'rich' : el.tagName.toLowerCase() }
}

// Replaces the text of the field with this id. Never clicks, presses keys or submits.
// mustBeFocused: the field must be the deep activeElement right now (putDraft; not restore).
function pageWriteField(fieldId, text, mustBeFocused) {
  const R = globalThis.__reika
  const ref = R && R.els.get(fieldId)
  const el = ref && ref.deref()
  if (!el || !el.isConnected) return { ok: false, error: 'the text box is gone (page changed?)' }
  if (mustBeFocused) {
    let a = document.activeElement
    while (a && a.shadowRoot && a.shadowRoot.activeElement) a = a.shadowRoot.activeElement
    if (a !== el) return { ok: false, error: 'a different field is focused' }
  }
  const textInput = el.tagName === 'INPUT' && /^(text|search|email|url)$/i.test(el.type || 'text')
  // Never credentials, payment or one-time codes (review H1): such a field counts as not editable.
  const sensitive = (e) => e.tagName === 'INPUT' && (/^numeric$/i.test(e.inputMode || '') ||
    /(^|\s)(cc-[a-z-]+|one-time-code|current-password|new-password|username|webauthn)(\s|$)/i.test(e.autocomplete || ''))
  if (el.disabled || el.readOnly || sensitive(el) || !(el.isContentEditable || el.tagName === 'TEXTAREA' || textInput))
    return { ok: false, error: 'the element is not an editable text field' }
  if (el.isContentEditable) {
    const old = el.innerText
    el.focus()
    const sel = window.getSelection()
    const range = document.createRange()
    range.selectNodeContents(el)
    sel.removeAllRanges()
    sel.addRange(range)
    // insertText goes through the editor's own input handling (Lexical, Draft.js, ProseMirror).
    // It dispatches beforeinput/input, never key or click events.
    let ok = false
    try {
      ok = document.execCommand('insertText', false, text)
    } catch (e) {
      ok = false
    }
    if (!ok || el.innerText.replace(/\s+$/, '') !== text.replace(/\s+$/, '')) el.innerText = text
    return { ok: true, old }
  }
  const old = el.value
  // The native setter, so frameworks (React and friends) notice the change.
  const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, text)
  // input only (frameworks pick it up via the native setter). No synthetic `change`: pages often
  // submit or navigate on change (review L3).
  el.dispatchEvent(new Event('input', { bubbles: true }))
  return { ok: true, old }
}

// Readable text of the page. Reddit threads get post + comments without the page chrome
// (Clawd's extractor); everything else goes through Mozilla Readability, then visible text.
// Unlike Clawd, it never scrolls: the page Suzu looks at does not move.
function pageExtract(maxChars) {
  let title = document.title
  let text = ''
  let byline = ''
  const clean = (s) => (s || '').replace(/\n{3,}/g, '\n\n').trim()
  const post = document.querySelector('shreddit-post')
  const oldPost = /(^|\.)reddit\.com$/.test(location.hostname) ? document.querySelector('.thing.link') : null
  if (post || oldPost) {
    const postTitle = post
      ? post.getAttribute('post-title') || (document.querySelector('h1') || {}).innerText
      : (oldPost.querySelector('a.title') || {}).innerText
    const sub = post ? post.getAttribute('subreddit-prefixed-name') : (document.querySelector('.redditname a') || {}).innerText
    const author = post ? post.getAttribute('author') : oldPost.getAttribute('data-author')
    const bodyEl = post ? post.querySelector('[slot="text-body"]') : oldPost.querySelector('.usertext-body')
    const body = bodyEl ? bodyEl.innerText : ''
    const parts = [`${sub || 'Reddit'} · posted by u/${author || '?'}`, `TITLE: ${clean(postTitle)}`,
      body ? `POST:\n${clean(body)}` : '(link or media post without text)']
    const comments = post ? [...document.querySelectorAll('shreddit-comment')] : [...document.querySelectorAll('.comment')]
    if (comments.length) parts.push(`COMMENTS (${comments.length} loaded):`)
    for (const c of comments.slice(0, 120)) {
      const who = c.getAttribute('author') || c.getAttribute('data-author') || '?'
      const depth = Number(c.getAttribute('depth') || 0)
      const t = c.querySelector(':scope > [slot="comment"]') || c.querySelector(':scope > .entry .usertext-body')
      const score = c.getAttribute('score')
      if (t && t.innerText.trim())
        parts.push(`${'  '.repeat(Math.min(depth, 6))}- u/${who}${score ? ` (${score} points)` : ''}: ${clean(t.innerText)}`)
    }
    text = parts.join('\n\n')
    title = postTitle || title
  }
  try {
    if (!text && typeof Readability !== 'undefined') {
      const art = new Readability(document.cloneNode(true)).parse()
      if (art && art.textContent && art.textContent.trim().length > 400) {
        title = art.title || title
        text = art.textContent
        byline = art.byline || ''
      }
    }
  } catch (e) {
    /* fall back to the visible text */
  }
  if (!text) text = document.body ? document.body.innerText : ''
  text = text.replace(/\n\s*\n\s*\n+/g, '\n\n').trim()
  return { url: location.href, title, byline, text: text.slice(0, maxChars), length: text.length, truncated: text.length > maxChars }
}

// ---------------------------------------------------------------------------------------------
// Popup
// ---------------------------------------------------------------------------------------------

browser.runtime.onMessage.addListener((msg, sender) => {
  // Only this extension's own popup page (no content script is ever registered; page functions
  // run via executeScript and send nothing). A content script's sender.url is the web page's.
  if (sender.id !== browser.runtime.id || !String(sender.url || '').startsWith(browser.runtime.getURL('popup.html')))
    return undefined
  if (msg && msg.type === 'getState') return Promise.resolve(view())
  if (msg && msg.type === 'restore') return restore()
  return undefined
})

connect()
