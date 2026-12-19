'use strict'
const dot = document.getElementById('dot')
const label = document.getElementById('status')
const box = document.getElementById('restoreBox')
const preview = document.getElementById('preview')
const btn = document.getElementById('restore')
const note = document.getElementById('restoreMsg')

function show(s) {
  const ok = !!(s && s.host && s.daemon)
  dot.className = ok ? 'dot ok' : 'dot'
  label.textContent = ok ? 'Connected to reika-desktopd' : (s && s.error) || 'Not connected'
  if (s && s.restore) {
    box.hidden = false
    preview.textContent = s.restore.preview || '(empty)'
    btn.disabled = false
  } else box.hidden = true
}

browser.runtime.sendMessage({ type: 'getState' }).then(show, () => show(null))
browser.runtime.onMessage.addListener((m) => {
  if (m && m.type === 'state') show(m.state)
})
btn.addEventListener('click', async () => {
  btn.disabled = true
  const r = await browser.runtime.sendMessage({ type: 'restore' })
  note.textContent = r && r.ok ? 'Restored.' : `Could not restore: ${(r && r.error) || 'unknown error'}`
  if (!(r && r.ok)) btn.disabled = false
})
