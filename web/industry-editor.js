const $ = (q) => document.querySelector(q)
const out = $('#editStatus'),
  box = $('#pack')
let packs = [],
  versions = [],
  checked,
  draft,
  dirty = false
function setDirty(value) {
  dirty = value
  $('#dirty').hidden = !dirty
  $('#saveFile').disabled = !box.value
}
function invalidate() {
  checked = null
  $('#publish').disabled = true
  $('#preview').replaceChildren()
  out.textContent = ''
}
async function request(k, d = {}) {
  const r = await fetch('./api/' + k, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(d),
  })
  if (r.status === 401) throw Error('请登录调研管理后重试')
  if (!r.ok) throw Error(r.status === 413 ? '文件过大' : (await r.json().catch(() => ({}))).error || '请检查组织者权限')
  return r.json()
}
function changeTab() {
  const key = ['#edit', '#study'].includes(location.hash) ? location.hash : '#active'
  for (const v of document.querySelectorAll('[data-admin]')) v.hidden = '#' + v.dataset.admin !== key
  for (const a of document.querySelectorAll('#adminTabs a')) {
    if (a.hash === key) a.setAttribute('aria-current', 'page')
    else a.removeAttribute('aria-current')
  }
  window.scrollTo(0, 0)
}
window.addEventListener('hashchange', changeTab)
changeTab()
window.addEventListener('beforeunload', (e) => {
  if (dirty) {
    e.preventDefault()
    e.returnValue = true
  }
})
async function run(fn) {
  $('#adminError').hidden = true
  try {
    await fn()
  } catch (e) {
    const message = e instanceof SyntaxError ? 'JSON 格式有误，请检查括号、引号和逗号。' : e.message
    if (location.hash === '#edit') {
      out.textContent = message
    } else {
      $('#adminError').hidden = false
      $('#adminError').textContent = message
    }
  }
}
function action(parent, text, fn, primary = false) {
  const b = el('button', text, parent)
  b.onclick = fn
  if (primary) b.className = 'primary'
  return b
}
function link(parent, title, url, style = '') {
  const a = el('a', title, parent)
  a.href = url
  a.className = style
  return a
}
function liveCard(p, i) {
  const card = el('section', '', $('#activePacks'))
  card.className = 'panel packContent'
  const area = el('div', '', card)
  const label = el('div', '', area)
  label.className = 'row'
  el('span', p.name + ' · 使用中', label).className = 'pill'
  el('small', '版本 ' + p.version + '　整理于 ' + p.date, label)
  el('h2', p.title, area).className = 'packTitle'
  el('p', p.summary, area).className = 'sub'
  const actions = el('div', '', area)
  actions.className = 'row'
  action(actions, '修订此版本', () => loadPack(i), true)
  const url = deskHost + '/research?industry=' + encodeURIComponent(p.id)
  link(actions, '查看选题 ↗', url, 'btn')
  link(actions, '发起调研 →', '#study')
  const counts = el('div', '', card)
  counts.className = 'packStats'
  for (const [key, name, tab] of [
    ['topics', '选题', 'topics'],
    ['segments', '人群', 'topics'],
    ['sources', '来源', 'evidence'],
    ['cases', '试读', 'cases'],
  ]) {
    const a = link(counts, '', url + '#' + tab)
    el('b', p[key].length, a)
    a.append(name + ' ↗')
  }
}
async function refresh() {
  const [history, active] = await Promise.all([request('industry_versions'), request('industry')])
  versions = history.versions
  packs = active.packs
  $('#which').replaceChildren(...packs.map((p, i) => new Option(p.name, i)))
  $('#activePacks').replaceChildren()
  packs.forEach(liveCard)
  if (!packs.length) $('#activePacks').textContent = '暂无已发布版本，可导入研究包。'
  $('#load').disabled = !packs.length
  $('#versions').replaceChildren(
    ...versions.map((x) => {
      const row = document.createElement('div')
      row.className = 'line'
      const title = el('div', '', row)
      el('b', x.name + '　' + x.version, title)
      el('small', '　' + x.id, title)
      if (x.active) el('span', '使用中', row).className = 'pill'
      else
        action(row, '切换到此版', () =>
          run(async () => {
            if (confirm('将商户使用的研究切换到 ' + x.name + ' ' + x.version + '？')) {
              await request('industry_release', { id: x.id, version: x.version })
              invalidate()
              await refresh()
            }
          }),
        )
      return row
    }),
  )
}
function canReplace() {
  return !dirty || confirm('替换当前未发布的修改？如需保留，请先下载草稿。')
}
function exists(x) {
  return versions.some((v) => v.id === x.id && v.version === x.version)
}
function loadPack(i) {
  if (!canReplace()) return
  const p = structuredClone(packs[i])
  const m = p.version.match(/^(.*\.)(\d{1,8})$/)
  const prefix = m ? m[1] : p.version.slice(0, 36) + '.'
  let n = m ? Number(m[2]) : 0
  do {
    p.version = prefix + ++n
  } while (exists(p))
  $('#which').value = i
  show(p, false)
  location.hash = 'edit'
}
function sync() {
  box.value = JSON.stringify(draft, null, 2)
  invalidate()
  setDirty(true)
}
const labels = {
  0: '统计项',
  1: '数值',
  id: '编号',
  name: '名称',
  title: '标题',
  version: '版本号',
  author: '整理人',
  date: '资料日期',
  region: '区域',
  summary: '摘要',
  method: '方法与局限',
  lens: '模拟视角',
  finding: '发现',
  change: '修改建议',
  goal: '人群假设',
  question: '访谈问题',
  idea: '建议拍法',
  risk: '表达边界',
  why: '选题理由',
  measure: '发布后验证',
  level: '依据等级',
  kinds: '适用品类',
  needs: '需核对的商品字段',
  sources: '来源编号',
  segments: '人群编号',
  type: '来源类型',
  url: '公开链接',
  videos: '样本编号',
}
const choices = {
  level: ['样本线索', '待验证', '待补资料', '访谈线索'],
  type: [
    '公开资料',
    '内容样本',
    '监督抽查',
    '评论检索',
    '店铺盘点',
    '外部问卷',
    '真人访谈',
    'AI 模拟',
    '账号复盘',
  ],
}
function fields(parent, obj, keys) {
  const g = el('div', '', parent)
  g.className = 'fields'
  for (const key of keys) {
    const list = Array.isArray(obj[key]),
      long = ['summary', 'method', 'goal', 'idea', 'risk', 'why', 'measure', 'finding', 'change'].includes(key)
    const wrap = el('label', (labels[key] || key) + (list ? '（逗号分隔）' : ''), g)
    if (long || key === 'title' || key === 'url') wrap.className = 'wide'
    const input = el(choices[key] ? 'select' : long ? 'textarea' : 'input', '', wrap)
    if (choices[key]) for (const choice of choices[key]) input.add(new Option(choice))
    if (long) input.rows = 3
    if (key === 'date') input.type = 'date'
    if (key === 'id' && obj !== draft) input.readOnly = true
    input.value = list ? obj[key].join(', ') : obj[key]
    input.oninput = () => {
      const entries = input.value
        .split(/[,，、]/)
        .map((x) => x.trim())
        .filter(Boolean)
      obj[key] = list ? (key === 'videos' ? entries.map(Number) : entries) : input.value
      sync()
    }
  }
}
function show(x, changed = true) {
  draft = x
  sync()
  setDirty(changed)
  $('#raw').open = false
  const area = $('#fields')
  area.replaceChildren()
  el('h2', '版本信息', area)
  fields(area, x, ['name', 'id', 'version', 'date', 'region', 'author', 'title', 'summary', 'method'])
  for (const [key, name] of [
    ['topics', '选题'],
    ['segments', '目标人群'],
    ['sources', '来源'],
    ['cases', '模拟试读'],
    ['stats', '样本统计'],
  ]) {
    const section = el('details', '', area)
    el('summary', name + ' · ' + x[key].length + ' 项', section)
    section.ontoggle = () => {
      if (!section.open || section.children.length > 1) return
      for (const entry of x[key]) {
        if (key === 'stats') {
          fields(section, entry, ['0', '1'])
          continue
        }
        const item = el('details', '', section)
        el('summary', (entry.id ? entry.id + '　' : '') + (entry.title || entry.name), item)
        fields(item, entry, Object.keys(entry))
      }
    }
  }
}
$('#load').onclick = () => loadPack(Number($('#which').value))
$('#upload').onclick = () => $('#file').click()
$('#file').onchange = (e) =>
  run(async () => {
    const f = e.target.files[0]
    e.target.value = ''
    if (!f || !canReplace()) return
    if (f.size > 1024 * 1024) throw Error('请上传小于 1 MB 的研究包')
    box.value = await f.text()
    box.oninput()
    $('#raw').open = true
    await apply()
  })
box.oninput = () => {
  invalidate()
  setDirty(true)
  draft = null
  $('#fields').textContent = '正在编辑原文，更新表单后可继续逐项修改。'
}
async function apply() {
  const raw = box.value
  const p = await request('industry_check', { pack: JSON.parse(raw) })
  if (raw === box.value) show(p)
}
$('#apply').onclick = () => run(apply)
$('#saveFile').onclick = () => {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(new Blob([box.value], { type: 'application/json' }))
  a.download = '行业调研草稿.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 1000)
}
$('#check').onclick = () =>
  run(async () => {
    invalidate()
    if (!box.value) throw Error('请先载入或导入研究包。')
    const raw = box.value
    const p = await request('industry_check', { pack: JSON.parse(raw) })
    if (raw !== box.value) return
    if (exists(p)) throw Error('此编号和版本已发布，请更换版本号。')
    const area = $('#preview')
    el('h2', '发布预览 · ' + p.name + ' ' + p.version, area)
    el('h3', p.title, area)
    el('p', p.summary, area)
    el('p', p.method, area).className = 'sub'
    for (const [title, rows] of [
      ['选题', p.topics],
      ['来源', p.sources],
      ['人群', p.segments],
      ['模拟试读', p.cases],
      ['样本统计', p.stats],
    ]) {
      const d = el('details', '', area)
      el('summary', title + ' · ' + rows.length, d)
      for (const r of rows) el('p', Object.values(r).join('　'), d)
    }
    out.textContent = '结构和引用检查通过。所有字段都会公开，请核实来源、授权与脱敏情况。'
    checked = p
    $('#publish').disabled = false
    area.scrollIntoView({ block: 'center' })
  })
$('#publish').onclick = () =>
  run(async () => {
    if (!checked || !confirm('确认已核对全部公开资料，发布 ' + checked.name + ' ' + checked.version + '？'))
      return
    const saved = checked
    $('#publish').disabled = true
    try {
      await request('industry_release', { pack: saved })
    } catch (e) {
      $('#publish').disabled = checked !== saved
      throw e
    }
    if (checked === saved) {
      invalidate()
      setDirty(false)
      out.textContent = '已发布。历史稿件不变。'
    }
    await refresh()
  })

const researchOut = $('#researchOut'),
  tasks = $('#tasks'),
  brief = $('#brief')
const study = async (d) => request('industry_study', d)
async function execute(fn) {
  if ($('#jobs').inert) return
  $('#jobs').inert = true
  researchOut.textContent = '正在处理…'
  try {
    await fn()
    researchOut.textContent = ''
  } catch (e) {
    researchOut.textContent = e.message
  } finally {
    $('#jobs').inert = false
  }
}
function el(tag, text, parent) {
  const n = document.createElement(tag)
  n.textContent = text
  parent.append(n)
  return n
}
async function jobs() {
  const r = await study({ action: 'list' })
  $('#bindAccount').hidden = location.pathname !== '/atypica/' || location.protocol !== 'https:' || r.enabled
  const health = !r.enabled ? '等待账号授权' : r.verified ? '已验证调研权限' : r.checked ? '连接验证失败' : '已配置，待验证'
  $('#connected').textContent = `${health} · ${r.count} 个任务 · ${r.reports} 份报告`
  $('#connectionHint').textContent = r.portal
    ? '请从 HTTPS 管理入口查看研究或发起任务。'
    : r.enabled ? '验证只读取工具列表。发起研究会使用 Atypica 账号额度。' : '需要在服务端配置 Atypica API Key。'
  $('#privateResearch').hidden = !r.portal
  if (r.portal) $('#privateResearch').href = r.portal + '#study'
  $('#checkConnection').hidden = $('#start').hidden = !!r.portal
  $('#checkConnection').disabled = !r.enabled || !!r.portal
  $('#start').disabled = !r.enabled || !r.verified || !!r.portal
  tasks.replaceChildren()
  for (const t of r.tasks) {
    const row = el('div', '', tasks)
    row.className = 'line'
    const label = el('div', '', row)
    el('small', t.created.slice(0, 10) + '　·　AI 模拟研究', label)
    el('b', t.title.split(/[｜\n]/)[0], label)
    el('button', t.ready ? '查看报告' : '查看进度', row).onclick = () => execute(() => inspect(t.id))
  }
}
async function inspect(id) {
  const x = await study({ id, action: 'read' }),
    area = $('#result')
  area.replaceChildren()
  if (x.kind === 'report') {
    await jobs()
    el('h3', x.title, area)
    el('small', 'AI 模拟 · ' + x.date + '　只供内部校阅。摘录并脱敏后可加入研究包。', area)
    const pre = el('pre', x.text, area)
    pre.style = 'max-height:360px;overflow:auto'
    const summary = el('textarea', '', area)
    summary.placeholder = '填写经核实的公开摘要，保留人群及方法局限'
    summary.maxLength = 1200
    el('button', '加入编辑区的来源', area).onclick = () =>
      execute(async () => {
        if (!summary.value.trim()) throw Error('先填写摘要')
        if (!box.value) throw Error('请先到编辑与发布载入一个版本')
        const pack = await request('industry_check', { pack: JSON.parse(box.value) })
        const ref = 'sim-' + id
        if (pack.sources.some((s) => s.id === ref)) throw Error('已经加入过该研究')
        pack.sources.push({
          id: ref,
          type: 'AI 模拟',
          title: x.title || 'Atypica 模拟研究',
          date: x.date,
          summary: summary.value.trim(),
          url: '',
          videos: [],
        })
        show(pack)
        out.textContent = '已加入 ' + ref + '。请在相关选题的 sources 中引用，修改版本后再检查。'
        location.hash = 'edit'
      })
    return
  }
  const stage = x.plan ? '待确认方案' : x.questions?.length ? '待确认研究范围' :
    x.kind === 'running' ? '调研进行中' : '等待回复'
  el('h3', stage, area)
  const stages = { personas:'模拟人群', interviews:'模拟访谈', discussion:'小组讨论',
    social_observation:'社交观察', audience_call:'人群研究', desk_research:'资料研究', report:'生成报告' }
  const states = { running:'进行中', done:'完成', failed:'失败', interrupted:'中断' }
  for (const step of x.progress || []) {
    el('b', (stages[step.kind] || step.kind) + ' · ' + (states[step.state] || step.state), area)
    if (step.summary) el('p', step.summary, area)
  }
  if (x.kind === 'running') el('p', '研究在后台继续，稍后点「查看进度」刷新。', area)
  if (x.message) el('pre', x.message, area)
  function send(label, get) {
    el('button', label, area).onclick = () =>
      execute(async () => {
        const answer = get()
        if (!confirm('将此选择提交给 Atypica 继续调研？')) return
        const result = await study({ id, action: 'answer', confirmed: true, request: x.request, ...answer })
        area.textContent = result.warning || '已提交，稍后再查看进度。'
      })
  }
  if (x.kind === 'tool_result' && x.plan) {
    el('pre', typeof x.plan === 'string' ? x.plan : JSON.stringify(x.plan, null, 2), area)
    send('确认方案', () => ({ answer: { confirmed: true } }))
    send('退回重拟', () => ({ answer: { confirmed: false } }))
  } else if (x.kind === 'tool_result' && x.questions?.length) {
    const groups = x.questions.map((q, index) => {
      const g = el('fieldset', '', area)
      el('legend', q.question, g)
      for (const str of q.options) {
        const label = el('label', '', g),
          input = el('input', '', label)
        input.type = q.maxSelect === 1 ? 'radio' : 'checkbox'
        input.name = 'question-' + index
        input.value = str
        label.append(str + '　')
      }
      return () => {
        const answer = Array.from(g.querySelectorAll(':checked'), (i) => i.value)
        if (!answer.length || answer.length > (q.maxSelect || Infinity)) throw Error('请核对选择数量')
        return { label: q.label || q.question, answer }
      }
    })
    send('提交选择', () => ({
      answer: groups.length === 1 ? { answer: groups[0]().answer } : { answers: groups.map((g) => g()) },
    }))
    send('跳过', () => ({ answer: { skipped: true } }))
  } else if (['stalled', 'text_message'].includes(x.kind)) {
    const reply = el('textarea', '', area)
    reply.placeholder = '输入给研究员的回复'
    send('继续调研', () => ({ text: reply.value.trim() }))
  }
}
$('#bindKey').onclick = () => execute(async () => {
  const credential = $('#apiCredential').value.trim()
  $('#apiCredential').value = ''
  if (!credential) throw Error('请填写专用 API Key')
  await study({ action: 'bind', credential })
  await jobs()
})
$('#checkConnection').onclick = () => execute(async () => {
  try { await study({ action: 'verify' }) } finally { await jobs() }
})
let submission
$('#start').onclick = () =>
  execute(async () => {
    if (!brief.value.trim()) throw Error('请填写研究问题')
    if (!confirm('仅将上方研究问题发送给 Atypica，使用平台账号额度。确认内容已脱敏并发起调研？')) return
    const question = brief.value.trim()
    if (submission?.question !== question) {
      submission = { question, requestId: Array.from(crypto.getRandomValues(new Uint8Array(16)), n => n.toString(16).padStart(2,'0')).join('') }
    }
    const x = await study({ action: 'start', confirmed: true, ...submission })
    submission = null
    brief.value = ''
    await jobs()
    if (x.warning) { $('#result').textContent = x.warning; return }
    await inspect(x.id)
  })
$('#export').onclick = () =>
  execute(async () => {
    if (!brief.value.trim()) throw Error('请填写研究问题')
    const base = packs[$('#which').value] || packs[0]
    if (!base) throw Error('暂无可用的研究模板')
    const demo = {
      ...base,
      stats: base.stats.slice(0, 1),
      segments: base.segments.slice(0, 1),
      topics: [{ ...base.topics[0], segments: [base.segments[0].id], sources: [base.sources[0].id] }],
      sources: base.sources.slice(0, 1),
      cases: base.cases.slice(0, 1),
    }
    const text = [
      '请为行业内容平台完成一次研究。',
      brief.value,
      '请核验公开原始资料，注明时间、样本数与局限。将真实证据、分析假设和模拟试读分开，删除个人信息，不虚构访谈。按下列结构写 JSON 文件。示例只说明字段，所有数据按本轮研究重新填写。更新行业时递增版本号，新行业使用独立小写 id。选题必须引用本包已登记的人群、来源，写明需核对的商品字段、禁用推断和验证方法。用 services.industry.validate 校验后交给运营复核，不自动发布。',
      JSON.stringify(demo, null, 2),
    ].join('\n\n')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(new Blob([text], { type: 'text/plain' }))
    a.download = '行业调研任务.txt'
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  })
run(async () => {
  await refresh()
  await jobs()
})
