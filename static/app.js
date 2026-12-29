import { $, $$, escapeHTML as esc, icon, request, download, toast } from './common.js'

let docs = [],
  check = { records: [], totals: {} },
  current = 0,
  page = 0,
  zoom = 0,
  filter = 'all',
  tab = 'fields'
let busy = false,
  demo = false,
  raw = false,
  revision = 0,
  timer,
  checking = false,
  failed = false,
  focusKey = null
const fields = $('#fields')
const active = () => docs[current]
const state = () => check.records[current]
const titles = { ready: 'Ready', review: 'Review', duplicate: 'Duplicate' }
const symbols = { ready: 'circle-check', review: 'circle-alert', duplicate: 'copy' }
const money = (value) =>
  value !== '' && value != null && Number.isFinite(Number(value))
    ? Number(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : '—'
const badge = (s) => `<span class="badge ${s}">${icon(symbols[s])}${titles[s]}</span>`
const mobile = () => matchMedia('(max-width:760px)').matches
function panel(next) {
  $('#desk').dataset.panel = next
  $$('nav.mobile button').forEach((b) =>
    b.setAttribute('aria-pressed', String(b.dataset.panel === next)),
  )
  requestAnimationFrame(sizePaper)
}
$$('nav.mobile button').forEach((b) => (b.onclick = () => panel(b.dataset.panel)))
function confirmAction(title, description, action, label = 'Continue') {
  $('#question').textContent = title
  $('#explain').textContent = description
  $('#agree').textContent = label
  $('#agree').onclick = () => {
    $('#notice').close()
    action()
  }
  $('#notice').showModal()
}
$$('dialog .close').forEach((b) => (b.onclick = () => b.closest('dialog').close()))
$('#guide').onclick = () => $('#help').showModal()
function payload() {
  return {
    records: docs.map((d) => ({
      file: d.file,
      digest: d.digest,
      fields: d.fields,
      original: d.initial.fields,
      notes: d.notes,
      items: d.items.map(({ description, qty, rate, amount }) => ({ description, qty, rate, amount })),
      method: d.method,
      reviewed: d.reviewed,
      edited: d.edited,
    })),
  }
}
function actions() {
  const row = active(),
    status = state()
  const lock = busy || checking || failed
  $('#export').disabled = lock || !docs.length
  $('#summary').disabled = lock || !docs.length
  $('#upload').disabled = busy
  $('#samples').disabled = busy
  $('#clear').disabled = busy
  $('#try').disabled = busy
  $('#browse').disabled = busy
  $('#remove').disabled = !row || busy
  $('#undo').disabled = !row || busy || (!row.edited && !row.reviewed)
  const button = $('#confirm')
  button.disabled = !row || lock || !status
  if (!row || !status) button.innerHTML = 'Confirm ' + icon('check')
  else if (status.state === 'duplicate') button.innerHTML = 'View first copy ' + icon('arrow-right')
  else if (status.errors.length) button.innerHTML = 'Review issues ' + icon('arrow-right')
  else if (row.reviewed) button.innerHTML = 'Next document ' + icon('arrow-right')
  else button.innerHTML = 'Confirm ' + icon('check')
}
function progress(message) {
  $('#progress').textContent = message
}
function queue() {
  const ready = check.records.filter((r) => r.state === 'ready').length
  $('#fileCount').textContent = docs.length
  $('#yesCount').textContent = ready
  $('#noCount').textContent = docs.length - ready
  $('#mode').textContent = demo ? 'Sample batch' : 'Local batch'
  $('#samples').hidden = demo
  $('#clear').hidden = docs.length === 0
  $('#docs').innerHTML =
    docs
      .map((d, i) => {
        const f = d.fields,
          s = check.records[i]?.state
        if ((filter === 'held' && s === 'ready') || (filter === 'ready' && s !== 'ready')) return ''
        return `<button class="doc" data-doc="${i}" aria-pressed="${i === current}">
      <span class="doc-name"><b>${esc(f.vendor || d.file)}</b>${d.method === 'OCR' ? '<span title="Image recognition" class="ocr">OCR</span>' : ''}</span>
      <span class="doc-num">${esc(f.number || 'No number')} · ${esc(f.date || 'No date')}</span>
      <span class="doc-bottom">${s ? badge(s) : 'Checking…'}<b>${esc(f.currency)} ${money(f.total)}</b></span>
    </button>`
      })
      .join('') ||
    `<p class="nothing">${busy ? 'Reading documents…' : docs.length ? 'No matching documents.' : 'Import a batch to start.'}</p>`
  const totals = Object.entries(check.totals)
  $('#totals').innerHTML =
    totals
      .map(
        ([currency, g]) =>
          `<div><span>${esc(currency)} <small>× ${g.count}</small></span><strong>${money(g.total)}</strong></div>`,
      )
      .join('') || '<p>No ready invoices</p>'
  $$('[data-filter]').forEach((b) => b.setAttribute('aria-pressed', String(filter === b.dataset.filter)))
}
$('#docs').onclick = (e) => {
  const b = e.target.closest('[data-doc]')
  if (b) select(Number(b.dataset.doc))
}
$$('[data-filter]').forEach(
  (b) =>
    (b.onclick = () => {
      filter = b.dataset.filter
      const match = (i) =>
        filter === 'all' || (filter === 'ready') === (check.records[i]?.state === 'ready')
      const first = docs.findIndex((d, i) => match(i))
      if (!match(current) && first >= 0) select(first, false)
      else queue()
    }),
)
function review() {
  const r = state(),
    d = active()
  $('#state').innerHTML = r ? badge(r.state) : ''
  $('#itemCount').textContent = d ? d.items.length : ''
  $('#warningCount').textContent = ''
  $('#details').hidden = !d
  $('#noDetail').hidden = !!d
  if (!d || !r) {
    actions()
    return
  }
  const issues = [...r.errors, ...r.notes]
  const ready = r.state === 'ready'
  const title = ready
    ? d.reviewed
      ? 'Confirmed by you'
      : 'Amounts reconcile'
    : issues[0] || 'Check these values'
  const more = issues.length > 1 && !ready ? ' +' + (issues.length - 1) : ''
  $('#warningCount').textContent = !ready && issues.length ? issues.length : ''
  $('#banner').innerHTML =
    `<button class="note ${r.state}">${icon(symbols[r.state])}<span>${esc(title + more)}</span>${icon('chevron-right')}</button>`
  const passed = (v) => `<div class="checkrow good">${icon('check')}<span>${esc(v)}</span></div>`
  const warn = (v) => `<div class="checkrow">${icon('triangle-alert')}<span>${esc(v)}</span></div>`
  $('#checks').innerHTML =
    (r.errors.length
      ? r.errors.map(warn).join('')
      : passed('Required fields and arithmetic checks pass.')) +
    (r.duplicate === null ? passed('First occurrence in this batch.') : warn(r.notes[0])) +
    r.notes
      .slice(r.duplicate === null ? 0 : 1)
      .map((n) => (d.reviewed ? passed(n + ' Reviewed.') : warn(n)))
      .join('') +
    `<div class="trace"><h3>Reading method</h3><p>${d.method === 'OCR' ? 'Local neural OCR was used on at least one page.' : 'The original PDF contains searchable text.'} Document fields are assigned by layout and label rules.</p><p>${d.items.length} detail rows captured. A passing check does not prove that every line was recognized.</p></div>`
  actions()
}
$('#banner').onclick = () => openTab(tab === 'checks' ? 'fields' : 'checks')
function openTab(target) {
  tab = target
  $$('[data-tab]').forEach((b) => {
    b.setAttribute('aria-pressed', String(b.dataset.tab === target))
    $('#' + b.dataset.tab).hidden = b.dataset.tab !== target
  })
  $('#contents').scrollTop = 0
  showEvidence(null)
}
$$('[data-tab]').forEach((b) => (b.onclick = () => openTab(b.dataset.tab)))
function lineItems() {
  const items = active()?.items || []
  $('#items').innerHTML =
    items
      .map(
        (t, i) => `<fieldset data-line="${i}">
  <legend>Line ${i + 1}</legend><button class="delete-line" aria-label="Delete line ${i + 1}">${icon('x')}</button>
  <label>Description<input name="description" maxlength="300" value="${esc(t.description)}"></label>
  <div class="amounts">${[
    ['qty', 'Qty'],
    ['rate', 'Rate'],
    ['amount', 'Amount'],
  ]
    .map(
      ([key, name]) =>
        `<label>${name}<input name="${key}" inputmode="decimal" maxlength="18" value="${esc(t[key])}" ${!t[key] ? 'placeholder="Check"' : ''}></label>`,
    )
    .join('')}</div></fieldset>`,
      )
      .join('') +
    (items.length
      ? ''
      : '<p class="nothing">No detail rows were detected. Enter them manually or review the document fields.</p>') +
    '<button class="outline" id="add" ' +
    (items.length >= 100 ? 'disabled' : '') +
    '>' +
    icon('plus') +
    ' Add line</button>'
}
function details() {
  const d = active()
  if (d) {
    for (const [key, value] of Object.entries(d.fields)) fields.elements[key].value = value
    lineItems()
  }
  review()
}
function select(i, switchPanel = true) {
  current = Math.max(0, Math.min(i, docs.length - 1))
  page = zoom = 0
  raw = false
  focusKey = null
  queue()
  openTab('fields')
  details()
  renderPage()
  if (switchPanel && mobile()) panel('inspector')
  if (switchPanel) $('.doc[aria-pressed=true]')?.scrollIntoView({ block: 'nearest' })
}
function sizePaper() {
  const d = active(),
    area = $('#canvas')
  if (!d || raw || !area.clientWidth) return
  const p = d.pages[page]
  const width = Math.max(
    80,
    Math.min(area.clientWidth - 42, ((area.clientHeight - 42) * p.width) / p.height),
  )
  const w = width * Math.pow(1.2, zoom)
  $('#paper').style.width = w + 'px'
  $('#paper').style.height = (w * p.height) / p.width + 'px'
  $('#fit').textContent = zoom === 0 ? 'Fit' : Math.round(Math.pow(1.2, zoom) * 100) + '%'
}
new ResizeObserver(sizePaper).observe($('#canvas'))
function renderPage() {
  const d = active()
  $('#paper').hidden = !d || raw
  $('#text').hidden = !d || !raw
  $('#placeholder').hidden = !!d
  $('#filename').textContent = d?.file || 'Original'
  $('#pageNumber').textContent = d ? `${page + 1} / ${d.pages.length}` : '0 / 0'
  $('#back').disabled = !d || page === 0 || raw
  $('#forward').disabled = !d || page === d.pages.length - 1 || raw
  $('#reduce').disabled = raw || !d || zoom <= -1
  $('#enlarge').disabled = raw || !d || zoom >= 7
  $('#fit').disabled = raw || !d
  $('#asText').disabled = !d
  $('#asText').setAttribute('aria-pressed', String(raw))
  $('#method').innerHTML = d
    ? d.pages[page].via === 'OCR'
      ? icon('scan-line') + ' Offline OCR'
      : icon('file-text') + ' Embedded text'
    : ''
  if (!d) {
    $('#preview').removeAttribute('src')
    $('#text').textContent = ''
    return
  }
  $('#preview').src = d.pages[page].image
  $('#text').textContent = d.text
  sizePaper()
  paintBox()
}
function paintBox() {
  const box = focusKey?.box,
    el = $('#highlight')
  el.hidden = !box || focusKey?.page !== page || raw
  if (el.hidden) return
  Object.assign(el.style, {
    left: box[0] * 100 + '%',
    top: box[1] * 100 + '%',
    width: (box[2] - box[0]) * 100 + '%',
    height: (box[3] - box[1]) * 100 + '%',
  })
}
function showEvidence(key) {
  focusKey = key
  if (key && active()) {
    page = key.page || 0
    raw = false
    renderPage()
    if (zoom > 0 && !mobile() && key.box)
      $('#highlight').scrollIntoView({ block: 'center', inline: 'nearest' })
  } else paintBox()
}
$('#back').onclick = () => {
  if (page > 0) {
    page--
    renderPage()
  }
}
$('#forward').onclick = () => {
  if (page < active().pages.length - 1) {
    page++
    renderPage()
  }
}
$('#fit').onclick = () => {
  zoom = 0
  renderPage()
}
$('#enlarge').onclick = () => {
  zoom = Math.min(zoom + 1, 7)
  renderPage()
}
$('#reduce').onclick = () => {
  zoom = Math.max(zoom - 1, -1)
  renderPage()
}
$('#asText').onclick = () => {
  raw = !raw
  renderPage()
}
fields.addEventListener('focusin', (e) => showEvidence(active()?.evidence[e.target.name]))
fields.onsubmit = (e) => e.preventDefault()
$('#items').addEventListener('focusin', (e) => {
  const line = e.target.closest('[data-line]')
  if (line) showEvidence(active()?.items[Number(line.dataset.line)])
})

async function refresh() {
  clearTimeout(timer)
  const rev = ++revision
  checking = true
  actions()
  try {
    const info = await request('/api/check', { body: payload() })
    if (rev !== revision) return
    check = info
    failed = false
    queue()
    review()
  } catch (err) {
    if (rev === revision) {
      failed = true
      toast(err.message, true)
    }
  } finally {
    if (rev === revision) {
      checking = false
      actions()
    }
  }
}
function changed() {
  active().edited = true
  active().reviewed = false
  clearTimeout(timer)
  revision++
  checking = true
  actions()
  timer = setTimeout(refresh, 150)
}
fields.oninput = (e) => {
  if (!active() || !e.target.name) return
  active().fields[e.target.name] = e.target.value
  changed()
}
$('#items').oninput = (e) => {
  const line = e.target.closest('[data-line]')
  if (!line || !e.target.name) return
  active().items[Number(line.dataset.line)][e.target.name] = e.target.value
  changed()
}
$('#items').onclick = (e) => {
  const d = active()
  if (!d) return
  if (e.target.closest('#add')) {
    d.items.push({ description: '', qty: '', rate: '', amount: '' })
    changed()
    lineItems()
    $('#items fieldset:last-of-type input').focus()
  } else if (e.target.closest('.delete-line')) {
    const id = Number(e.target.closest('[data-line]').dataset.line)
    confirmAction(
      'Remove line ' + (id + 1) + '?',
      'The row will be removed from this review. Reset restores the original extraction.',
      () => {
        d.items.splice(id, 1)
        changed()
        lineItems()
      },
      'Remove line',
    )
  }
}
$('#confirm').onclick = async () => {
  const row = active(),
    s = state()
  if (!s || !row) return
  if (s.duplicate !== null) {
    filter = 'all'
    return select(s.duplicate)
  }
  if (s.errors.length) {
    const line = s.errors.find((a) => a.startsWith('Line '))
    openTab(line ? 'items' : 'checks')
    if (line) $('#items input[placeholder=Check]')?.focus()
    return
  }
  if (row.reviewed) {
    const next = docs.findIndex((_, i) => i !== current && check.records[i]?.state === 'review')
    filter = 'all'
    return select(next >= 0 ? next : (current + 1) % docs.length)
  }
  row.reviewed = true
  await refresh()
  if (!failed) toast('Confirmed. This record is included in the ledger.')
}
$('#undo').onclick = () => {
  const d = active()
  if (!d) return
  confirmAction(
    'Reset this invoice?',
    'Restore the fields and lines read from the original document.',
    async () => {
      Object.assign(d, structuredClone(d.initial), { edited: false, reviewed: false })
      await refresh()
      select(current)
    },
    'Restore',
  )
}
$('#remove').onclick = () => {
  if (!active()) return
  confirmAction(
    'Remove this document?',
    'Only the current batch changes. Your original file is untouched.',
    async () => {
      docs.splice(current, 1)
      filter = 'all'
      if (!docs.length) {
        demo = false
        panel('source')
      }
      await refresh()
      select(current, false)
    },
    'Remove',
  )
}
function empty() {
  clearTimeout(timer)
  revision++
  checking = failed = demo = false
  filter = 'all'
  docs = []
  check = { records: [], totals: {} }
  select(0, false)
  $('#progress').classList.remove('has-errors')
  $('#progress').onclick = null
  progress('Ready to import')
  panel('source')
}
$('#clear').onclick = () =>
  confirmAction(
    'Clear this batch?',
    'All files and corrections will leave this tab. Export first if you want a copy.',
    empty,
    'Clear batch',
  )

async function read(files, isDemo = false) {
  if (busy) return
  if (!files.length) return
  if (files.length + docs.length > 24) {
    toast('The batch limit is 24 documents.', true)
    return
  }
  busy = true
  demo = isDemo
  filter = 'all'
  const start = docs.length
  const problems = []
  actions()
  try {
    for (const [i, f] of files.entries()) {
      const label = isDemo ? 'sample ' + (i + 1) : f.name
      progress(`Reading ${label} · ${i + 1} of ${files.length}`)
      try {
        let body
        if (isDemo) body = { sample: f }
        else {
          if (f.size > 12 * 1024 * 1024) throw new Error('12 MB maximum.')
          body = new FormData()
          body.append('file', f)
        }
        const doc = await request('/api/read', { body })
        doc.initial = structuredClone({ fields: doc.fields, items: doc.items })
        doc.edited = doc.reviewed = false
        docs.push(doc)
        await refresh()
        if (docs.length === start + 1) select(start, false)
      } catch (err) {
        problems.push(label + ' · ' + err.message)
      }
    }
  } finally {
    busy = false
    if (!docs.length) demo = false
    await refresh()
    progress(
      problems.length
        ? `${problems.length} file(s) skipped. Click for details.`
        : `${docs.length} documents · Checked locally`,
    )
    $('#progress').classList.toggle('has-errors', !!problems.length)
    $('#progress').onclick = problems.length ? () => toast(problems.join(' / '), true) : null
    if (problems.length) toast(problems.slice(0, 2).join(' / '), true)
    actions()
  }
}
function importFiles(files) {
  if (busy || !files.length) return
  if (demo && docs.length) {
    confirmAction(
      'Start your own batch?',
      'Importing your files replaces the sample invoices and any changes made to them.',
      () => {
        empty()
        read(files)
        panel('queue')
      },
      'Import files',
    )
  } else {
    read(files)
    if (mobile()) panel('queue')
  }
}
function trySamples() {
  const go = () => {
    empty()
    panel('queue')
    read([0, 1, 2, 3, 4], true)
  }
  if (docs.length)
    confirmAction(
      'Open the sample batch?',
      'Replace the current batch with five fictional invoices. Export any corrections first.',
      go,
    )
  else go()
}
$('#try').onclick = $('#samples').onclick = trySamples
$('#browse').onclick = $('#upload').onclick = () => $('#files').click()
$('#files').onchange = (e) => {
  importFiles([...e.target.files])
  e.target.value = ''
}
let dragDepth = 0
for (const type of ['dragenter', 'dragover', 'dragleave', 'drop'])
  window.addEventListener(type, (e) => {
    if (!e.dataTransfer?.types.includes('Files')) return
    e.preventDefault()
    if (busy) return
    if (type === 'dragenter') dragDepth++
    if (type === 'dragleave') dragDepth = Math.max(0, dragDepth - 1)
    if (type === 'drop') {
      dragDepth = 0
      importFiles([...e.dataTransfer.files])
    }
    document.body.classList.toggle('dropping', dragDepth > 0)
  })
$('#export').onclick = $('#summary').onclick = () => {
  const ready = check.records.filter((r) => r.state === 'ready').length
  $('#report').innerHTML =
    `<p><strong>${ready} ready</strong> · ${docs.length - ready} held · ${docs.length} documents</p>` +
    Object.entries(check.totals)
      .map(
        ([code, g]) =>
          `<div class="total-item"><div><b>${esc(code)}</b> <small>× ${g.count}</small></div><strong>${money(g.total)}</strong></div>`,
      )
      .join('')
  $('#totalsDialog').showModal()
}
$('#saveExcel').onclick = async () => {
  $('#totalsDialog').close()
  try {
    await download('/api/export', 'Ledgerleaf-review.xlsx', payload())
    toast('Workbook prepared with five sheets.')
  } catch (err) {
    toast(err.message, true)
  }
}
empty()
if (!new URLSearchParams(location.search).has('empty')) trySamples()
