const $ = (s) => document.querySelector(s)
async function post(k, id, extra) {
  const r = await fetch('/api/' + k, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ id, ...extra }),
  })
  if (!r.ok) throw Error((await r.json().catch(() => ({}))).error || '')
  return r.json()
}
function told(r) {
  if (!r) return ''
  if (typeof r === 'string') {
    try {
      r = JSON.parse(r)
    } catch {
      return r
    }
  }
  return r.todo
    ? '已交' + (r.岗位 || '销售') + ' · ' + r.todo + (r.quotation ? '　报价草稿 ' + r.quotation : '')
    : JSON.stringify(r)
}
// 询单里带看图页地址的（DIY 新设计），地址换成能点的链接。
function linked(p, text) {
  for (const x of text.split(/(https?:\/\/\S+\/look\/[a-f0-9]+)/)) {
    if (/^https?:/.test(x))
      p.append(
        Object.assign(document.createElement('a'), {
          href: x,
          target: '_blank',
          rel: 'noopener',
          textContent: '设计图 ↗',
        }),
      )
    else p.append(x)
  }
}
const money = (n) => '¥' + Math.round(n).toLocaleString('en-US')
// 试算结果：一行一个方案，列是完工日、赶不赶得上、补纱、成本、毛利。
// 产区里还有按产能表估算的厂时，每家厂各占两行，可以把询单分给其中一家。
function plan(x, out, lead) {
  const a = x.普通,
    own = [
      ['普通', a],
      ['加急', x.加急],
    ]
  if (x.叠加) own.push(['排在已跟进的 ' + x.叠加.with + ' 张单之后', x.叠加])
  const groups = [[x.主厂 || '本厂', 'ERP 实算', own, null]].concat(
    (x.工厂 || []).map((f) =>
      f.error
        ? [f.name, '没算出来', [[f.error, {}]], null]
        : [
            f.name,
            '按表估算' + (f.demo ? ' · 演示数据' : ''),
            [
              ['普通', f.普通],
              ['加急', f.加急],
            ],
            f,
          ],
    ),
  )
  const many = groups.length > 1,
    box = node('div', '', out),
    t = node('table', '', box),
    head = node('tr', '', t)
  box.className = 'scroll'
  for (const h of [
    ...(many ? ['工厂'] : []),
    '方案',
    '完工日',
    '赶得上吗',
    '补纱',
    '成本',
    '毛利',
    ...(many ? [''] : []),
  ])
    node('th', h, head)
  for (const [name, basis, rows, f] of groups)
    rows.forEach(([title, p], i) => {
      const tr = node('tr', '', t),
        yarn = Object.entries(p.kg || {})
          .map(([k, v]) => k.split('-纱-').pop() + ' ' + v + ' kg')
          .join('、')
      if (many) {
        const td = node('td', i ? '' : name, tr)
        if (!i) node('small', basis, td)
      }
      node('td', title, tr)
      node('td', p.finish, tr)
      node('td', p.on_time == null ? '—' : p.on_time ? '赶得上' : '赶不上', tr).className =
        p.on_time == null ? '' : p.on_time ? 'yes' : 'no'
      node('td', p.finish ? yarn || '不用补' : '—', tr)
      node('td', p.cost ? money(p.cost.total) : '—', tr)
      node('td', p.cost ? money(p.cost.margin) + ' · ' + p.cost.rate + '%' : '—', tr)
      if (!many) return
      const cell = node('td', '', tr)
      if (f && !i) {
        const b = node('button', '分给这家', cell)
        b.onclick = async () => {
          if (!confirm('把这张询单分给' + f.name + '？这家厂没有接 ERP，只记分配，不写 ERP。')) return
          b.disabled = true
          let o
          try {
            const y = await post('allot', lead.id, { factory: f.id })
            o = { text: '已分给' + y.工厂 + '　' + y.说明 }
          } catch (e) {
            o = { text: e.message || '未完成' }
          }
          outs[lead.id] = o
          show(out, o, lead)
          refresh()
        }
      }
    })
  node(
    'small',
    (a.need_by ? '客户要 ' + a.need_by : '客户未填交期，不判断赶不赶得上') +
      (a.amount ? '　·　估价 ' + money(a.amount) + '（模板单价，非正式报价）' : '') +
      (a.cost
        ? '　·　' +
          (many ? x.主厂 || '本厂' : '') +
          '成本含纱 ' +
          money(a.cost.material) +
          '、工 ' +
          money(a.cost.labor) +
          '（假设费率）'
        : '') +
      (a.as_of ? '　·　基准日 ' + a.as_of : '') +
      '　·　完工不含打样和运输' +
      (a.sealed === false ? '　·　未封样，不可承诺' : ''),
    out,
  )
}
// 工艺草稿：看得出的写出来，看不出的列成「要版师补的」；尺寸以实物为准，排针单给小工艺师傅核对。
function craft(x, out, lead) {
  const box = node('div', '', out)
  box.className = 'sheet'
  node('b', '工艺草稿　待版师确认', box)
  node('small', x.note, box)
  const t = node('table', '', node('div', '', box)),
    line = (k, v) => {
      const tr = node('tr', '', t)
      node('th', k, tr)
      return typeof v === 'string' ? node('td', v, tr) : node('td', '', tr)
    }
  line(
    '款式',
    Object.entries(x.sheet)
      .filter(([k, v]) => typeof v === 'string' && k !== 'note' && v !== '无')
      .map(([k, v]) => k + ' ' + v)
      .join('　') + (x.sheet.parts.length ? '　部件 ' + x.sheet.parts.join('、') : ''),
  )
  if (x.sheet.note) line('提醒', x.sheet.note)
  if (x.base) {
    const { 规格: size, ...cm } = x.size,
      real = Object.keys(x.given).some((k) => !['横密', '纵密', '款式标记'].includes(k))
    line('底款', x.base + '　' + size + ' 码')
    line(
      '尺寸',
      Object.entries(cm)
        .map(([k, v]) => k + ' ' + v + ' cm')
        .join('　') + (real ? '（量过的用实物，其余照底款）' : '（照底款，还没量实物）'),
    )
  }
  const yarn = line('配纱', '')
  for (const r of x.yarns) {
    const p = node('div', '', yarn)
    for (const c of [r.seen, r.hex]) {
      const i = node('i', '', p)
      i.style.background = c
    }
    node(
      'span',
      r.names.join('、') +
        ' → ' +
        r.code +
        ' ' +
        r.name +
        '　色差 ' +
        r.gap +
        (r.ok ? '' : '，要打色样') +
        (r.need != null
          ? '　约 ' +
            Math.round(r.need * 1000) +
            ' 克' +
            (r.ok ? (r.short ? '，缺 ' + Math.round(r.short * 1000) + ' 克' : '，库存够') : '')
          : ''),
      p,
    )
  }
  if (x.changes.length) line('怎么改的', x.changes.join('；'))
  if (x.plan)
    line(
      '打样 1 件',
      '成衣约 ' +
        x.plan.grams +
        ' 克，领纱约 ' +
        x.plan.yarn +
        ' 克（含损耗）　工时 ' +
        Object.entries(x.plan.minutes)
          .map(([k, v]) => k + ' ' + v + ' 分')
          .join('、') +
        '　最早 ' +
        x.plan.finish +
        ' 做完' +
        (x.plan.ready ? '' : '（等纱到齐再开织）'),
    )
  const todo = line('要版师补的', '')
  if (x.todo.length) for (const s of x.todo) node('div', s, todo).className = 'no'
  else todo.textContent = '没有'
  if (x.base) fitting(x, line('实物尺寸', ''), out, lead)
  if (x.knit) knit(x.knit, box)
  const acts = node('div', '', box)
  acts.className = 'actions'
  if (x.knit?.pieces.length) node('button', '打印给小工艺师傅', acts).onclick = () => paper(x, box, lead)
  node('button', '重新看图出一份', acts).onclick = (e) => redo(e.target, { again: true }, x, out, lead)
}
async function redo(b, body, x, out, lead) {
  b.disabled = true
  let o
  try {
    o = { craft: await post('craft', lead.id, body) }
  } catch (e) {
    // 填错一个数不该把整张草稿冲掉。
    o = { craft: { ...x, wrong: e.message || '没出成，请稍后再试' } }
  }
  outs[lead.id] = o
  show(out, o, lead)
}
// 照片量不准尺寸：实物样衣或顾客给的尺寸填进来，只重算，不再看图。
function fitting(x, cell, out, lead) {
  const form = node('form', '', cell)
  form.className = 'fitting'
  const now = x.typed || x.given
  const field = (key, label, unit) => {
    const l = node('label', label, form),
      i = node('input', '', l)
    Object.assign(i, { name: key, inputMode: 'decimal', value: now[key] ?? '', placeholder: unit, autocomplete: 'off' })
  }
  for (const k of ['衣长', '胸围', '腰围', '肩宽', '袖长']) field(k, k, 'cm')
  field('横密', '洗后横密', '针/10cm')
  field('纵密', '洗后纵密', '转/10cm')
  if (x.knit) {
    const s = node('select', '', node('label', '款式标记', form))
    s.name = '款式标记'
    for (const v of ['', ...x.knit.shapes]) {
      const op = node('option', v || '看图定', s)
      op.value = v
      op.selected = v === (now.款式标记 || '')
    }
  }
  const read = () => Object.fromEntries(new FormData(form))
  form.oninput = () => (x.typed = read())
  const b = node('button', '按实物尺寸重算', form)
  form.onsubmit = (e) => {
    e.preventDefault()
    x.typed = read()
    redo(b, { given: x.typed }, x, out, lead)
  }
  if (x.wrong) node('div', x.wrong, cell).className = 'no'
  node('small', '照片上量不准，拿实物样衣或顾客给的尺寸填，空着的照底款。衣长从领口量到底边罗纹，胸围、腰围填一整圈。', cell)
}
// 小工艺排针单：和 ERP 版次单「小工艺」页同一套算法，这里只排样衣码。
function knit(x, box) {
  const part = node('div', '', box)
  part.className = 'needles'
  node('b', '小工艺排针单　' + x.sample + ' 码 · ' + x.shape + '　草稿', part)
  const d = x.density,
    say = (t) => (node('div', t, part).className = 'no')
  if (x.pieces.length) {
    if (d.demo)
      say('还没有试片密度，先按 ' + d.gauge + ' 模板密度（横密 ' + d.wales + '、纵密 ' + d.courses + '）试算，只看结构，针数不能上机')
    else node('small', '洗后横密 ' + d.wales + ' 针/10cm，纵密 ' + d.courses + ' 转/10cm', part)
  }
  for (const s of [...x.warn, ...x.rest]) say(s)
  if (!x.pieces.length) return
  const grid = node('div', '', part)
  grid.className = 'pieces'
  for (const p of x.pieces) {
    const t = node('table', '', grid)
    node('caption', p.name + ' ×' + p.count, t)
    for (const r of p.rows) {
      const tr = node('tr', '', t)
      node('th', r.label, tr)
      node('td', r.values[x.sample], tr)
    }
  }
  node('small', x.notes.join(' '), part)
}
// 厂里照纸做：只印草稿本身，不印填写框和按钮。
function paper(x, box, lead) {
  const w = open('', '_blank')
  if (!w) return alert('浏览器拦住了打印窗口，请允许弹出窗口后再点一次')
  const body = box.cloneNode(true)
  for (const el of body.querySelectorAll('form')) el.closest('tr').remove()
  for (const el of body.querySelectorAll('button,.actions')) el.remove()
  w.document.title = x.label + ' 工艺草稿'
  const css = w.document.createElement('style')
  css.textContent =
    'body{font:13px/1.6 "PingFang SC","Microsoft YaHei",sans-serif;margin:24px;color:#222}table{border-collapse:collapse;width:100%;margin:8px 0}th,td{border:1px solid #999;padding:4px 8px;text-align:left;vertical-align:top}th{font-weight:500;width:110px}caption{text-align:left;font-weight:600}small{display:block;color:#555}.no{color:#8a3415}i{display:inline-block;width:14px;height:14px;margin-right:4px;-webkit-print-color-adjust:exact;print-color-adjust:exact}.pieces{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.pieces table{align-self:start;margin:4px 0;font-size:12px}.pieces th,.pieces td{width:auto;padding:2px 6px;white-space:nowrap}'
  w.document.head.append(css)
  const h = w.document.createElement('h2')
  h.textContent = x.label + '　询单 ' + lead.id.slice(0, 8)
  w.document.body.append(h, w.document.adoptNode(body))
  w.focus()
  w.print()
}
function show(out, o, lead) {
  out.replaceChildren()
  if (o?.plan) plan(o.plan, out, lead)
  else if (o?.craft) craft(o.craft, out, lead)
  else if (o) out.textContent = o.text
}
function order(x) {
  return (
    (x.existing ? '此前已接单' : '已接单 · ' + x.方案 + '方案') +
    '　销售订单 ' +
    x.sales_order +
    '　交货 ' +
    x.delivery +
    '　工单草稿 ' +
    x.work_orders.length +
    ' 张（' +
    x.work_orders.map((w) => w.工单).join('、') +
    '），待计划员下达' +
    (x.material_request ? '　补纱申请 ' + x.material_request + ' 待采购审批' : '')
  )
}
function node(tag, t, parent) {
  const el = document.createElement(tag)
  el.textContent = t
  parent.append(el)
  return el
}

const safe = (v) =>
  String(v ?? '').replace(
    /[&<>"']/g,
    (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[ch],
  )
const note = (s) => `<div class="empty">${safe(s)}</div>`
const pill = (s, t = '') => `<span class="pill ${t}">${safe(s)}</span>`
const state = (s) =>
  pill(s, s.startsWith('待') ? 'warn' : s.includes('退回') ? 'red' : s === '跟进中' ? 'blue' : '')
const more = (href, text) => `<a class="more" href="${safe(href)}">${safe(text)} ${icon('arrow')}</a>`
const bubble = (id, tone) => `<span class="bubble ${tone}">${icon(id)}</span>`
const count = (n) => (n == null ? '—' : n.toLocaleString('zh-CN'))
const descriptions = {
  leads: '按提交时间倒序排列。优惠线索只在本站跟进，交期试算不含打样和运输。',
  approvals: 'AI 助手提请的事项需人工批准后执行。下方保留全部待批事项和最近 20 条记录。',
  reviews: '查看 ERP 审核进度。通过和退回由专家在 ERP 中操作。',
  goods: '管理上架、推荐和优惠。点击商品旁的调研入口，为这款商品选择选题。',
  shops: '从商户专属链接进入的访问、试穿和询单归到对应商户。',
  craft: '按生产规格查看用纱与工位，封样前请勿承诺交期。',
  procurement: '查看 ERP 采购岗最近 30 条任务，刷新看板不会发起跟催。',
  channels: '累计数据。只统计授权导入的订单，回放和互动不计成交。',
  connections: '检查试衣间、内容工厂、行业知识库和 ERP 的关联情况。',
}
const labels = {
  ops_evidence: '调研样本',
  ops_summary: '经营数据',
  ops_leads: '询单列表',
  reviews: 'ERP 审核',
  listings: '商品',
  ops_pipeline: '行业与内容',
  ops_catalog: '试衣间目录',
  ops_purchase: '采购记录',
  studio: 'ERP 工艺',
  materials: '素材库',
}
const needs = {
  home: ['reviews', 'listings', 'ops_pipeline'],
  leads: ['ops_leads'],
  approvals: ['ops_purchase'],
  reviews: ['reviews'],
  goods: ['listings'],
  craft: ['studio', 'materials'],
  procurement: ['ops_purchase'],
  connections: ['reviews', 'ops_evidence', 'ops_catalog', 'ops_pipeline', 'studio', 'ops_purchase'],
}
const data = {},
  fail = {},
  outs = {},
  updated = {},
  pending = new Map()
let current,
  params,
  period = 7,
  busy = 0,
  leadKey = '',
  request = 0
function pageKeys() {
  return ['ops_summary', ...(needs[current] || [])]
}
function read(k) {
  const q = k === 'ops_leads' ? Object.fromEntries(params) : {}
  const key = k + JSON.stringify(q)
  if (pending.has(key)) return pending.get(key)
  const call = post(k, null, q)
    .then(
      (result) => {
        if (k === 'ops_leads' && leadKey !== key) return
        const changed = JSON.stringify(result) !== JSON.stringify(data[k])
        data[k] = result
        updated[k] = Date.now()
        delete fail[k]
        if (!busy && pageKeys().includes(k) && changed) paint()
      },
      (e) => {
        updated[k] = Date.now()
        if (k !== 'ops_leads' || leadKey === key) {
          fail[k] = e.message || '服务暂不可用'
          if (pageKeys().includes(k)) paint()
        }
      },
    )
    .finally(() => pending.delete(key))
  pending.set(key, call)
  return call
}
async function refresh(manual = false) {
  const num = ++request
  $('#refresh').disabled = true
  if (manual) $('#stamp').textContent = '正在更新…'
  await Promise.all(pageKeys().map(read))
  if (request !== num) return
  $('#refresh').disabled = false
  if (manual && !busy) paint()
  showStatus()
}
function showStatus() {
  const bad = pageKeys().filter((k) => fail[k])
  $('#errors').hidden = !bad.length
  $('#errors').textContent = bad
    .map((k) => labels[k] + '读取失败' + (data[k] ? '，保留上次结果' : '') + ' · ' + fail[k])
    .join('　')
  $('#stamp').textContent = bad.length
    ? '部分数据未更新'
    : new Date().toLocaleTimeString('zh-CN', { hour12: false }) + ' 更新'
}
function route() {
  const [id, q] = location.hash.slice(1).split('?')
  current = Object.hasOwn(titles, id) && id !== 'knowledge' ? id : 'home'
  params = new URLSearchParams(q)
  markPage(current)
  $('h1').textContent = titles[current]
  $('#scope').textContent = descriptions[current] || '试衣间、询单和内容运营'
  for (const v of document.querySelectorAll('[data-view]')) v.hidden = v.dataset.view !== current
  $('#errors').hidden = true
  if (current === 'leads') {
    if (history.state?.leadSearch) params.set('query', history.state.leadSearch)
    const key = 'ops_leads' + JSON.stringify(Object.fromEntries(params))
    if (leadKey !== key) {
      delete data.ops_leads
      leadKey = key
    }
    fillFilters()
  }
  if (current === 'goods') {
    $('#goodsFilter').value = params.get('status') || ''
    $('#goodsQuery').value = ''
  }
  if (current === 'reviews') $('#reviewFilter').value = params.get('state') || ''
  window.scrollTo(0, 0)
  paint()
  refresh()
}
function badge(id, v) {
  const el = $('[data-page="' + id + '"] b')
  el.hidden = !v
  el.textContent = v || ''
}
function paint() {
  const s = data.ops_summary,
    rows = data.reviews
  if (s) {
    external('#room', s.room)
    external('#erp', s.erpUrl && s.erpUrl + '/desk/绒序样厂')
    badge('leads', s.statuses.待跟进)
    badge('approvals', s.approvals.filter((a) => a.status === '待批').length)
    if (current === 'home') $('#scope').textContent = '业务基准日 ' + s.m.基准日 + '　·　主款 ' + s.m.款版
  }
  if (rows) badge('reviews', rows.filter((r) => r.state === '待专家审核').length)
  const view = {
    home: overview,
    leads: leadList,
    approvals: approvalList,
    reviews: reviewList,
    goods: drawGoods,
    shops: shops,
    channels: channels,
    craft: studio,
    procurement: purchase,
    connections: connections,
  }
  view[current]()
}
function waiting(k) {
  return fail[k] ? '读取失败，请刷新重试' : '正在读取…'
}
function overview() {
  const { ops_summary: s, listings: g, reviews: r, ops_pipeline: p } = data
  const kinds = s?.pending || {},
    goods = g?.filter((x) => !x.off),
    missing = goods?.filter((x) => !x.cover).length
  const todo = s ? s.statuses.待跟进 || 0 : null,
    approve = s?.approvals.filter((x) => x.status === '待批').length
  const audit = r?.filter((x) => x.state === '待专家审核').length
  const unlinked = r?.filter((x) => x.episode && !x.linked).length
  const cards = [
    [
      'leads',
      '待跟进询单',
      todo,
      s ? ['批发', '定制', '优惠'].map((k) => k + ' ' + (kinds[k] || 0)).join(' · ') : '',
      'green',
      '?status=待跟进',
      'ops_summary',
    ],
    [
      'approvals',
      '待批事项',
      approve,
      s ? (approve ? 'AI 提请，等待决定' : '暂无待批准事项') : '',
      'warn',
      '',
      'ops_summary',
    ],
    [
      'reviews',
      '待专家审核',
      audit,
      r
        ? '已退回 ' +
          r.filter((x) => x.state === '退回修改').length +
          ' · 已通过 ' +
          r.filter((x) => x.state === '专家通过').length
        : '',
      'blue',
      '?state=待专家审核',
      'reviews',
    ],
    [
      'goods',
      '在售商品',
      goods?.length,
      g ? '有图 ' + (goods.length - missing) + ' · 待补图 ' + missing : '',
      'green',
      '?status=在售',
      'listings',
    ],
  ]
  $('#stats').innerHTML = cards
    .map(
      ([id, label, v, detail, tone, q, key]) =>
        `<a class="kpi" href="#${id}${q}"><span>${label}</span>${bubble(id, tone)}<b>${count(v)}</b><small>${detail || waiting(key)}</small></a>`,
    )
    .join('')
  const tasks = [
    ['leads', '跟进客户需求', todo, 'green', '?status=待跟进'],
    ['approvals', '处理 AI 提请', approve, 'warn', ''],
    ['reviews', '核对未关联稿件', unlinked, 'red', '?state=未关联本站稿件'],
    ['reviews', '查看待审内容', audit, 'blue', '?state=待专家审核'],
    ['goods', '补齐商品图片', missing, 'warn', '?status=待补图'],
    ['channels', '核对未归因订单', s?.m.未归因, 'warn', ''],
  ].filter((x) => x[2])
  if (p && !p.posts) tasks.push(['knowledge', '查看内容回流', '暂无数据', 'gray', '/research#results'])
  const waitingFor = ['ops_summary', 'reviews', 'listings', 'ops_pipeline'].find((k) => !data[k])
  $('#reminders').innerHTML =
    tasks
      .slice(0, 4)
      .map(
        ([id, name, n, tone, q]) =>
          `<a class="task" href="${q.startsWith('/') ? q : '#' + id + q}">${bubble(id, tone)}<span>${name}</span><b>${typeof n === 'number' ? n : pill(n)}</b>${icon('next')}</a>`,
      )
      .join('') || note(waitingFor ? waiting(waitingFor) : '当前没有待处理事项')
  if (s) {
    drawChart()
    $('#latest').innerHTML =
      s.latest
        .map(
          (x) =>
            `<a class="recent" href="#leads?id=${encodeURIComponent(x.id)}"><span class="type">${safe(x.kind)}</span><span>${safe(shortText(x.summary))}</span><small>${safe(x.created.slice(5, 16))}</small>${state(x.status)}${icon('next')}</a>`,
        )
        .join('') || note('暂无询单，顾客提交后会在这里显示')
  } else $('#chart').innerHTML = $('#latest').innerHTML = note(waiting('ops_summary'))
  const pack = p?.packs[0]
  $('#library').innerHTML =
    `<div class="feature"><small>行业知识库${p?.packs.length > 1 ? ' · ' + p.packs.length + ' 个行业' : ''}</small><h2>${pack ? safe(pack.name) + '产品调研' : p ? '还没有生效的调研' : waiting('ops_pipeline')}</h2><p>${pack ? pack.segments + ' 类人群　' + pack.topics + ' 个选题　' + pack.sources + ' 条来源' : ''}</p>${more('/industry-admin.html', '管理知识库')}</div>
  <div class="panel quick"><div><small>渠道净成交</small><b>${!s ? '—' : s.m.已导入订单 ? money(s.m.净成交元) : '尚未导入订单'}</b></div>${more('#channels', '渠道核对')}</div>`
}
function shortText(s) {
  return s.replace(/https?:\/\/\S+/g, '[链接]').replace(/1\d{10}/g, '[联系电话]')
}
const series = [
  ['访问', '#207562'],
  ['试穿完成', '#d39749'],
]
function drawChart() {
  const days = Object.entries(data.ops_summary.days).slice(-period)
  const values = series.map(([name]) => days.map(([, v]) => v[name] || 0))
  const peak = Math.max(4, ...values.flat()),
    unit = Math.pow(10, Math.floor(Math.log10(peak / 4)))
  const top = 4 * Math.ceil(peak / 4 / unit) * unit
  const w = Math.max(240, $('#chart').clientWidth),
    x = (i) => 27 + ((w - 46) * i) / (period - 1),
    y = (n) => 151 - (138 * n) / top
  let svg = `<svg viewBox="0 0 ${w} 184" aria-label="最近 ${period} 天访问与试穿完成次数"><defs><linearGradient id="wash" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#308c75" stop-opacity=".17"/><stop offset="1" stop-color="#308c75" stop-opacity=".01"/></linearGradient></defs>`
  for (let i = 0; i <= 4; i++) {
    const n = (top * i) / 4
    svg += `<text y="${y(n) + 4}" x="0">${n}</text><path d="M27 ${y(n)} H${w - 15}" stroke="#e1e9e4" stroke-dasharray="4 4"/>`
  }
  const every = Math.ceil(period / Math.floor(w / 43))
  for (const [i, [, color]] of series.entries()) {
    const pts = values[i].map((n, j) => `${x(j)} ${y(n)}`).join(' L')
    if (!i) svg += `<path d="M${pts} V151 H27Z" fill="url(#wash)"/>`
    svg += `<path d="M${pts}" fill="none" stroke="${color}" stroke-width="2.4" stroke-linejoin="round"/>`
    svg += values[i]
      .map(
        (n, j) =>
          `<circle cx="${x(j)}" cy="${y(n)}" r="${period > 14 ? 2 : 3.7}" fill="${color}" stroke="white" stroke-width="1.5"/>`,
      )
      .join('')
  }
  const step = x(1) - x(0)
  days.forEach(([date], j) => {
    if (j === period - 1 || (!(j % every) && j <= period - 1 - every))
      svg += `<text x="${x(j)}" text-anchor="middle" y="177">${date.slice(5).replace('-', '/')}</text>`
    const desc = date + '\n访问 ' + values[0][j] + '　试穿完成 ' + values[1][j]
    svg += `<rect x="${Math.max(0, x(j) - step / 2)}" width="${Math.min(w, x(j) + step / 2) - Math.max(0, x(j) - step / 2)}" height="157" fill="transparent" tabindex="0" aria-label="${desc}"/>`
  })
  $('#chart').innerHTML =
    `<div class="legend">${series.map(([k, c], i) => `<i style="background:${c}"></i>${k}<b>${count(values[i].reduce((a, b) => a + b, 0))}</b>`).join('')}</div><div class="graph">${svg}</svg><div class="tip" hidden></div></div>`
  const tip = $('.tip')
  document.querySelectorAll('#chart rect').forEach((rect, i) => {
    rect.onpointerenter = rect.onfocus = () => {
      tip.textContent = rect.getAttribute('aria-label')
      tip.style.left = Math.max(80, Math.min(w - 80, x(i))) + 'px'
      tip.hidden = false
    }
    rect.onpointerleave = rect.onblur = () => (tip.hidden = true)
  })
}
$('#period').onclick = (e) => {
  if (e.target.tagName !== 'BUTTON') return
  period = parseInt(e.target.textContent)
  for (const b of $('#period').children) b.setAttribute('aria-pressed', b === e.target)
  if (data.ops_summary) drawChart()
}
new ResizeObserver(() => {
  if (current === 'home' && data.ops_summary) drawChart()
}).observe($('#chart'))

function fillFilters() {
  const form = $('#filters').elements
  const statuses = ['待跟进', '跟进中', '已分配', '已接单', '已处理']
  form.status.innerHTML =
    '<option value="">全部状态</option>' + statuses.map((s) => `<option>${s}</option>`).join('')
  for (const key of ['status', 'kind', 'query']) form[key].value = params.get(key) || ''
}
$('#filters').onsubmit = (e) => {
  e.preventDefault()
  const next = new URLSearchParams(new FormData(e.target))
  for (const k of [...next.keys()]) if (!next.get(k)) next.delete(k)
  applyFilters(next)
}
function applyFilters(next) {
  // 联系电话等自由输入不写入链接。
  const leadSearch = next.get('query') || ''
  next.delete('query')
  history.pushState({ leadSearch }, '', '#leads' + (next.size ? '?' + next : ''))
  route()
}
$('#reset').onclick = (e) => {
  e.preventDefault()
  applyFilters(new URLSearchParams())
}
for (const sel of $('#filters').querySelectorAll('select')) sel.onchange = () => $('#filters').requestSubmit()
function leadList() {
  const d = data.ops_leads,
    box = $('#list')
  const expanded = new Set(Array.from(box.querySelectorAll('details[open]'), (n) => n.dataset.id))
  box.replaceChildren()
  $('#pager').replaceChildren()
  $('#count').textContent = d ? '共 ' + d.n + ' 条' + (params.has('id') ? ' · 单条详情' : '') : ''
  if (!d || !d.items.length) {
    box.innerHTML = note(!d ? waiting('ops_leads') : '没有符合条件的询单')
    if (d && params.size) node('button', '查看全部询单', box).onclick = () => $('#reset').click()
    return
  }
  for (const r of d.items) {
    const row = node('article', '', box),
      detail = node('details', '', row)
    detail.dataset.id = r.id
    detail.open = expanded.has(r.id) || params.get('id') === r.id
    const summary = node('summary', '', detail)
    summary.className = 'switchrow'
    const meta = [
      r.id.slice(0, 8),
      r.created.slice(0, 16),
      r.merchant && '商户 ' + r.merchant,
      r.source && '来自 ' + r.source,
    ]
      .filter(Boolean)
      .join('　')
    summary.innerHTML = `${pill(r.kind, 'gray')}<span class="main"><b class="clip">${safe(shortText(r.summary))}</b><small>${safe(meta)}</small></span>${state(r.status + (r.factory ? ' · ' + r.factory : ''))}${icon('next')}`
    const a = node('div', '', detail)
    a.className = 'body'
    linked(node('p', '', a), r.summary)
    if (r.phone) {
      const t = node('p', '联系电话　', a)
      t.className = 'contact'
      // 没设口令时号码是打码的，不给拨号链接。
      if (r.phone.includes('*')) t.append(r.phone + '（未设口令，已打码）')
      else node('a', r.phone, t).href = 'tel:' + r.phone
    }
    const desk = r.kind === '定制' ? '版师' : '销售',
      buttons = node('div', '', a),
      out = node('output', '', a)
    buttons.className = 'actions'
    function action(title, key) {
      const b = node('button', title, buttons)
      b.onclick = async () => {
        if (
          key === 'assign' &&
          !confirm(
            '将这条需求写入' + desk + '岗 ERP 待办' + (r.kind === '批发' ? '，并建一张报价草稿' : '') + '？',
          )
        )
          return
        if (
          key === 'accept' &&
          !confirm('将在 ERP 让报价生效、生成销售订单，并建工单草稿和补纱申请草稿。款版须已封样。继续？')
        )
          return
        busy++
        for (const el of buttons.children) el.disabled = true
        let o
        try {
          const x = await post(key, r.id)
          o =
            key === 'plan'
              ? { plan: x }
              : key === 'craft'
                ? { craft: x }
                : { text: key === 'accept' ? order(x) : x.todo ? told(x) : x.状态 }
        } catch (e) {
          o = { text: e.message || '请检查数量矩阵及 ERP 连接。' }
        } finally {
          outs[r.id] = o
          show(out, o, r)
          busy--
          for (const el of buttons.children) el.disabled = false
          if (!['plan', 'craft'].includes(key)) refresh()
        }
      }
      return b
    }
    // 这两个是最该先点的：询单收着的时候也摆在行上，点了就展开出结果。
    function lead(title, key) {
      const b = action(title, key),
        q = node('button', title, summary)
      q.className = 'ahead'
      q.onclick = () => {
        detail.open = true
        b.click()
      }
      summary.querySelector('.main').after(q)
    }
    if (r.matrix) lead('试算交期', 'plan')
    if (data.ops_summary?.craft && r.kind === '定制' && /\/look\/[a-f0-9]{16}/.test(r.summary))
      lead('工艺草稿', 'craft')
    if (r.kind !== '优惠' && !['已处理', '已接单'].includes(r.status)) action('交给' + desk, 'assign')
    if (r.matrix && r.status !== '已接单') action('接单排产', 'accept')
    if (!['已处理', '已接单'].includes(r.status)) action('标记已处理', 'done')
    show(out, outs[r.id], r)
  }
  const max = Math.ceil(d.n / d.size)
  if (max > 1)
    for (const [label, n] of [
      ['上一页', d.page - 1],
      [d.page + ' / ' + max, 0],
      ['下一页', d.page + 1],
    ]) {
      const el = node(n ? 'button' : 'small', label, $('#pager'))
      if (!n && label === '上一页') el.remove()
      else if (n > max) el.remove()
      else if (n)
        el.onclick = () => {
          params.set('page', n)
          applyFilters(params)
        }
    }
}
function approvalList() {
  const box = $('#queue'),
    d = data.ops_summary
  box.replaceChildren()
  if (!d || !d.approvals.length) {
    box.innerHTML = note(d ? '还没有 AI 提请的事项' : waiting('ops_summary'))
    return
  }
  const sorted = [...d.approvals].sort((a, b) => Number(b.status === '待批') - Number(a.status === '待批'))
  for (const a of sorted) {
    const row = node('article', '', box)
    const flow = a.action !== '交接'
    const label = flow
      ? '发起一次 Flow 采购跟催（消耗模型额度）'
      : '把询单 ' + a.target.slice(0, 8) + ' 交给对应岗位并建报价草稿'
    row.innerHTML = `<div class="split"><div class="row">${state(a.status)}<b>${safe(label)}</b></div><small>#${a.id} · ${safe(a.created)}</small></div>`
    if (a.note) node('p', a.note, row)
    if (!flow) node('a', '查看询单', row).href = '#leads?id=' + encodeURIComponent(a.target)
    const say = node('output', a.status === '已批准' ? told(a.result) : '', row)
    if (a.status !== '待批') continue
    const buttons = node('div', '', row)
    buttons.className = 'row'
    for (const [title, key] of [
      ['批准', 'approve'],
      ['驳回', 'reject'],
    ]) {
      if (flow && key === 'approve' && (!data.ops_purchase?.live || fail.ops_purchase)) {
        say.textContent = 'Flow 未连接，暂不能批准跟催'
        continue
      }
      const b = node('button', title, buttons)
      b.onclick = async () => {
        if (!confirm('确认' + title + '「' + label + '」？')) return
        busy++
        for (const x of buttons.children) x.disabled = true
        try {
          await post(key, a.id)
          buttons.replaceChildren()
          say.textContent = '已' + title
        } catch (e) {
          say.textContent = e.message || '操作未完成'
          for (const x of buttons.children) x.disabled = false
          return
        } finally {
          busy--
        }
        refresh()
      }
    }
  }
}
function erpPath(path) {
  const base = data.ops_summary?.erpUrl
  return base ? base + '/desk/' + path : ''
}
function routeLink(parent, text, path) {
  if (erpPath(path)) node('a', text, parent).href = erpPath(path)
}
let renderedReviews = ''
function reviewList() {
  const rows = data.reviews,
    box = $('#reviews')
  if (!rows) {
    renderedReviews = ''
    box.innerHTML = note(waiting('reviews'))
    return
  }
  const n = (s) => rows.filter((x) => x.state === s).length
  $('#tally').textContent = '待审 ' + n('待专家审核') + '　退回 ' + n('退回修改') + '　通过 ' + n('专家通过')
  const filter = $('#reviewFilter').value
  // 其他看板数据晚返回时保留当前节点，避免在用户按下和松开之间换掉链接。
  const signature = JSON.stringify([filter, rows])
  if (signature === renderedReviews) return reviewErpLinks(box)
  const matches = rows.filter(
    (x) => !filter || x.state === filter || (filter === '未关联本站稿件' && x.episode && !x.linked),
  )
  const opened = new Set(Array.from(box.querySelectorAll('details[open]'), (el) => el.dataset.ticket))
  box.innerHTML =
    matches
      .reverse()
      .map(
        (x) => `<details class="ticket" data-ticket="${safe(x.ticket)}" ${opened.has(x.ticket) ? 'open' : ''}>
    <summary class="switchrow"><span class="main"><b>${safe(x.title)}</b><small>${safe([x.stage, x.version&&'第 '+x.version+' 版', x.revision, x.created].filter(Boolean).join(' · '))} ${x.episode ? x.linked ? pill(x.version===x.currentVersion?'已关联制作稿':'已关联历史版本') : pill('未关联本站稿件', 'warn') : ''}</small></span>${state(x.state)}${icon('next')}</summary>
    <div class="body"><b>审核单 ${safe(x.ticket)}</b><p>${safe(x.opinion || '暂无专家意见')}</p>
    ${x.linked ? `<div class="row" style="margin:14px 0"><a class="btn primary" href="/?review=${encodeURIComponent(x.ticket)}">查看第 ${x.version} 版送审稿 →</a>${x.watch ? `<a class="btn" target="_blank" rel="noopener noreferrer" href="${safe(x.watch)}">▶ 专家看片 · 第 ${x.version} 版 ↗</a>` : ''}<a class="btn" href="/?episode=${x.episode}">当前制作稿 · 第 ${x.currentVersion} 版</a></div>` : x.episode ? '<p>'+safe(x.reason)+'。请核对制作记录和 ERP 单号。</p>' : '<p>工艺台直接发起，按款版审核。</p>'}
    <div data-erp-review="${safe(x.ticket)}"></div></div></details>`,
      )
      .join('') || note('暂无符合条件的审核单')
  renderedReviews = signature
  reviewErpLinks(box)
}
function reviewErpLinks(box) {
  const base = erpPath('')
  for (const slot of box.querySelectorAll('[data-erp-review]')) {
    if (slot.dataset.base === base) continue
    slot.dataset.base = base
    slot.innerHTML = base
      ? more(erpPath('ordos-review/' + encodeURIComponent(slot.dataset.erpReview)), '进入 ERP 审核单')
      : '<p>请在 ERP 按审核单号查询。</p>'
  }
}
$('#reviewFilter').onchange = reviewList
function shops() {
  const s = data.ops_summary
  $('#shops').innerHTML = s?.merchants.length
    ? '<table><tr><th>商户</th><th>选的款</th><th>访问</th><th>试穿</th><th>询单</th></tr>' +
      s.merchants
        .map(
          (r) =>
            `<tr>${[r.name, r.styles.join('、'), r.访问, r.试穿完成, r.询单].map((v) => '<td>' + safe(v) + '</td>').join('')}</tr>`,
        )
        .join('') +
      '</table>'
    : note(s ? '暂无入驻商户，商户可在商户台「我的询单」中登记。' : waiting('ops_summary'))
}
function channels() {
  const m = data.ops_summary?.m
  if (!m) {
    $('#metrics').innerHTML = note(waiting('ops_summary'))
    return
  }
  function describe(x) {
    return x && typeof x === 'object'
      ? Object.entries(x)
          .map(([k, v]) => k + ' ' + describe(v))
          .join('　') || '暂无'
      : String(x ?? '暂无')
  }
  $('#metrics').innerHTML =
    (m.已导入订单 ? '' : '<p class="notice">尚未导入渠道订单，当前无法判断成交金额与归因。</p>') +
    Object.entries(m)
      .map(
        ([k, v]) =>
          `<div class="checkline"><strong>${safe(k)}</strong><div>${!m.已导入订单 && ['净成交元', '已归因', '未归因'].includes(k) ? '—' : safe(describe(v))}</div></div>`,
      )
      .join('')
}
function connections() {
  const { ops_summary: s, ops_catalog: c, ops_purchase: f, studio: d, ops_pipeline: p, reviews: r } = data
  const rows = []
  function line(key, name, status, detail, href, tone = '') {
    if (fail[key]) {
      status = '读取失败'
      tone = 'red'
      detail = fail[key]
    } else if (!data[key]) {
      status = '读取中'
      tone = 'gray'
      detail = ''
    }
    rows.push(
      `<div class="checkline">${pill(status, tone)}<div><b>${safe(name)}</b><p class="sub">${safe(detail)}</p></div>${more(href, '查看')}</div>`,
    )
  }
  const diff = c?.diff || c?.unmatched
  line(
    'ops_catalog',
    '商品 → 试衣间 → 内容工厂',
    diff ? '需核对' : '一致',
    c &&
      `在售有图 ${c.expected} 款，试衣间 ${c.shown} 款，选题与故事片 ${c.studio} 款。按商品编号核对，两段差异分别为 ${c.diff} 和 ${c.unmatched} 款。`,
    '#goods',
    diff ? 'warn' : '',
  )
  const m = s?.m
  line(
    'ops_summary',
    '试衣间 → 询单管理',
    '已读取',
    m &&
      `累计访问 ${m.事件次数.访问 || 0} 次，试穿完成 ${m.事件次数.试穿完成 || 0} 次。批发 ${m.询单.批发 || 0} 条，定制 ${m.询单.定制 || 0} 条，优惠 ${m.询单.优惠 || 0} 条。`,
    '#leads',
  )
  const refs = data.ops_evidence
  const missingRef = refs?.refs !== refs?.found
  line(
    'ops_evidence',
    '内容库 → 调研来源',
    missingRef ? '缺样本' : refs?.refs ? '一致' : '暂无引用',
    refs &&
      `内容库 ${refs.total} 条。已发布的调研引用 ${refs.refs} 个不同样本编号，其中 ${refs.found} 个能在本站找到。`,
    '/research#evidence',
    missingRef ? 'warn' : refs?.refs ? '' : 'gray',
  )
  line(
    'ops_pipeline',
    '行业调研 → 制作',
    p?.used || p?.tagged ? '已引用' : '暂无引用',
    p &&
      `生效行业 ${p.packs.length} 个。本站 ${p.episodes} 条稿件中 ${p.tagged} 条引用调研，${p.films} 部故事片中 ${p.used} 部引用调研，${p.screened} 部已试映。${p.errors ? '另有 ' + p.errors + ' 个故事片文件无法读取。' : ''}`,
    '/industry-admin.html',
    p?.used || p?.tagged ? '' : 'gray',
  )
  line(
    'ops_pipeline',
    '自有账号 → 调研效果',
    p?.attributed ? '有回流' : p?.posts ? '待匹配' : '暂无回流',
    p && `已回流 ${p.posts} 条作品，关联到调研选题 ${p.attributed} 条。仅统计可匹配的作品，互动不能推算销量。`,
    '/research#results',
    p?.attributed ? '' : 'gray',
  )
  line(
    'ops_pipeline',
    'Atypica 调研',
    p?.atypicaStatus?.verified ? '已验证' : p?.atypica ? (p.atypicaStatus?.checked ? '验证失败' : '待验证') : '未授权',
    p && `已发起 ${p.atypicaStatus?.count || 0} 个真实任务，已取回 ${p.atypicaStatus?.reports || 0} 份报告。${p.atypica ? '调研管理可验证连接。' : '当前可用本地 Codex 和已发布的研究。'}`,
    p?.studyUrl || '/industry-admin.html#study',
    p?.atypicaStatus?.verified ? '' : 'gray',
  )
  const missing = r?.filter((x) => x.episode && !x.linked).length
  line(
    'reviews',
    '制作稿件 → ERP 审核',
    missing ? '缺关联' : '已读取',
    r &&
      `ERP 共 ${r.length} 张审核单，${r.filter(x=>x.linked).length} 张已关联 ${new Set(r.filter(x=>x.linked).map(x=>x.episode)).size} 份制作稿，${missing} 张未关联。${missing ? '可查看送审标题和审核状态。' : ''}`,
    '#reviews' + (missing ? '?state=未关联本站稿件' : ''),
    missing ? 'warn' : '',
  )
  line(
    'studio',
    'ERP 款版与工艺',
    '已读取',
    d && `${d.revision} · ${d.rows.length} 个规格 · ${d.sealed ? '已封样' : '未封样，不可承诺交期'}`,
    '#craft',
  )
  line(
    'ops_purchase',
    'ERP 采购跟催',
    f?.live ? '组件可用' : '仅历史',
    f?.live ? '可手动同步 Flow 进度。' : '当前 ERP 未安装 Flow，不能发起跟催。',
    '#procurement',
    f?.live ? '' : 'warn',
  )
  line(
    'ops_summary',
    '渠道订单 → 成交归因',
    m?.已导入订单 ? '已导入' : '未导入',
    m?.已导入订单 ? `导入 ${m.已导入订单} 单，已归因 ${m.已归因} 单。` : '暂无授权导入的订单，成交额未知。',
    '#channels',
    m?.已导入订单 ? '' : 'gray',
  )
  $('#sources').innerHTML = rows.join('')
  $('#plants').textContent =
    (s?.plants.join('　') || '') + '　本站只统计当前环境的数据。本地与线上不自动同步客户、稿件和订单。'
}
function purchase() {
  const d = data.ops_purchase
  $('#sync').hidden = !d?.live
  $('#flow').innerHTML = !d
    ? note(waiting('ops_purchase'))
    : (!d.live ? '<div class="notice">仅显示 ERP 历史记录。当前 ERP 未安装 Flow，不能发起跟催。</div>' : '') +
      (d.rows
        .map(
          (r) =>
            `<article><div class="split"><strong>${safe(r.title || r.task)}</strong>${state(r.status)}</div><small>${safe(r.task)} · ${safe(r.modified)} · 工具错误 ${r.tool_errors || 0}</small><pre>${safe(r.report || '尚无报告')}</pre></article>`,
        )
        .join('') || note('暂无采购记录'))
}
$('#sync').onclick = async (e) => {
  e.target.disabled = true
  try {
    await post('flow')
    await refresh(true)
  } catch (err) {
    alert(err.message || '同步失败')
  } finally {
    e.target.disabled = false
  }
}

const checks = {
  织片: '核对针密、片长和左右衣片。',
  套口: '对齐肩线、领口和袖窿，检查漏针。',
  缩绒: '记录缩前缩后尺寸，复核手感与缩水。',
  整烫: '按样版定型，复量衣长和胸宽。',
  检验: '核对尺寸公差、色差与缝合质量。',
}
function studio() {
  const d = data.studio,
    prev = $('#sku').selectedOptions[0]?.textContent
  external('#craftUrl', erpPath('工艺管理'))
  if (!d?.rows.length) {
    $('#style').textContent = d ? '暂无生效 BOM' : waiting('studio')
    return
  }
  $('#sku').replaceChildren()

  $('#style').textContent = d.revision + '　/　' + d.length + ' mm　·　' + (d.sealed ? '已封样' : '待封样')
  const sel = $('#sku')
  d.rows.forEach((r, i) =>
    sel.add(new Option(r.item, i, false, prev ? r.item === prev : r.item.includes('燕麦-M'))),
  )
  $('#next').textContent = d.next + '　'
  routeLink($('#next'), '版次单 ↗', 'cashmere-revision/' + encodeURIComponent(d.revision))
  sel.onchange = () => {
    const r = d.rows[sel.value],
      steps = $('#steps')
    $('#yarn').textContent =
      r.yarn
        .map(
          (y) =>
            y.code +
            '　' +
            (y.unit.toLowerCase() === 'kg' ? Math.round(y.qty * 1000) + ' g' : y.qty + ' ' + y.unit) +
            '/件',
        )
        .join('、') +
      '　·　标准工时 ' +
      r.steps.reduce((n, x) => n + x.minutes, 0) +
      ' 分/件　'
    routeLink($('#yarn'), '查用纱清单 ↗', 'bom/' + encodeURIComponent(r.bom))
    steps.replaceChildren()
    $('#focus').textContent = ''
    r.steps.forEach((x, i) => {
      const title = x.name.replace(/^青川-/, ''),
        b = node('button', '0' + (i + 1), steps)
      node('b', title, b)
      b.append(x.minutes + ' 分 · ' + x.capacity + ' 工位')
      b.onclick = () => {
        for (const t of steps.children) t.classList.toggle('active', t === b)
        $('#focus').textContent = '工艺检查建议　' + (checks[title] || '查阅工位说明') + '　'
        routeLink($('#focus'), '查看工位 ↗', 'workstation/' + encodeURIComponent(x.station))
      }
    })
    steps.firstChild?.click()
  }
  sel.onchange()
  const materials = data.materials
  $('#docs').textContent = materials
    ? '素材库 ' +
      materials.rows.length +
      ' 条 · 企业原件 ' +
      (materials.rows
        .filter((r) => r.kind !== 'ERP 工艺数据')
        .map((r) => '〔' + r.id + '〕' + r.kind + (r.demo ? '（演示占位）' : ''))
        .join('、') || '暂无')
    : waiting('materials')
}
// 商品上架：贴分享文字就先拆一遍，把商品名和品类填上，人看一眼再传图上架。
let typed = false,
  parsing
$('#gTitle').oninput = () => (typed = true)
$('#paste').oninput = () => {
  clearTimeout(parsing)
  parsing = setTimeout(async () => {
    const text = $('#paste').value,
      x = await post('list_parse', null, { text }).catch(() => null)
    if (text !== $('#paste').value) return
    if (!x) {
      $('#gFound').textContent = '暂未解析出商品信息，请重新粘贴。'
      return
    }
    if (!typed) $('#gTitle').value = x.title
    $('#gKind').value = x.kind
    $('#gFound').textContent =
      x.douyin || x.wechat
        ? '认出：' +
          [
            x.brand && '品牌 ' + x.brand,
            x.article && '货号 ' + x.article,
            x.douyin && '抖音口令',
            x.wechat && '微信小店链接（' + x.shop + '）',
          ]
            .filter(Boolean)
            .join('　·　')
        : '还没认出抖音或微信小店的分享文字'
  }, 300)
}
// 商品图在页面上缩到 1280 像素以内再传。
async function shrink(file) {
  const img = await createImageBitmap(file),
    r = Math.min(1, 1280 / Math.max(img.width, img.height)),
    c = document.createElement('canvas')
  c.width = Math.round(img.width * r)
  c.height = Math.round(img.height * r)
  const g = c.getContext('2d')
  g.fillStyle = '#fff'
  g.fillRect(0, 0, c.width, c.height)
  g.drawImage(img, 0, 0, c.width, c.height)
  return c.toDataURL('image/jpeg', 0.86)
}
// 商品图可以后补：没图也能上架，补图后才摆进试衣间。
$('#gAdd').onclick = async () => {
  const b = $('#gAdd'),
    file = $('#gPhoto').files[0]
  b.disabled = true
  try {
    const x = await post('list_add', null, {
      text: $('#paste').value,
      title: $('#gTitle').value,
      kind: $('#gKind').value,
      image: file ? await shrink(file) : '',
    })
    $('#goodsQuery').value = $('#goodsFilter').value = ''
    $('#gMsg').value = x.existed
      ? '「' +
        x.title +
        '」已经在售，没有重复上架' +
        (x.added?.length ? '，补上了' + x.added.join('、') + '。' : '。')
      : '已上架「' +
        x.title +
        '」' +
        (file ? '，试衣间刷新就能看到。' : '，还没有商品图，在下面补图后才会摆进试衣间。')
    $('#paste').value = $('#gTitle').value = ''
    $('#gPhoto').value = ''
    $('#gFound').textContent = ''
    typed = false
    shelf()
  } catch (e) {
    $('#gMsg').value = e.message || '没上架成功'
  } finally {
    b.disabled = false
  }
}

function shelf() {
  delete data.listings
  refresh(true)
}
$('#goodsQuery').oninput = drawGoods
$('#goodsFilter').onchange = drawGoods
function drawGoods() {
  const box = $('#gList'),
    query = $('#goodsQuery').value.trim().toLowerCase(),
    status = $('#goodsFilter').value
  if (!data.listings) {
    box.innerHTML = note(waiting('listings'))
    return
  }
  const rows = data.listings.filter(
    (x) =>
      (!status ||
        { 在售: !x.off, 待补图: !x.off && !x.cover, 推荐: x.pick && !x.off, 已下架: x.off }[status]) &&
      [x.brand, x.title, x.article, x.kind].join(' ').toLowerCase().includes(query),
  )
  $('#goodsTotal').textContent = '共 ' + rows.length + ' 款'
  box.replaceChildren()
  if (!rows.length) {
    box.innerHTML = note('暂无符合条件的商品')
    return
  }

  const t = node('table', '', box),
    head = node('tr', '', t)
  for (const h of ['图', '商品', '品类', '购买码', '状态', '']) node('th', h, head)
  for (const r of rows) {
    const tr = node('tr', '', t),
      cell = node('td', r.cover ? '' : '待补图', tr)
    if (r.cover) node('img', '', cell).src = r.cover
    node('td', [r.brand, r.title, r.article && '货号 ' + r.article].filter(Boolean).join(' · '), tr)
    node('td', r.kind, tr)
    node('td', r.channels.join('、'), tr)
    node(
      'td',
      (r.off ? '已下架' : '在售') + (r.pick ? ' · 推荐' : '') + (r.offer ? ' · 加微信 ' + r.offer : ''),
      tr,
    )
    const act = node('td', '', tr)
    if (!r.off && r.cover) {
      const link = node('a', '选题调研 ↗', tr.children[1].appendChild(document.createElement('small')))
      link.href = '/research?goods=' + encodeURIComponent(r.id)
    }
    const b = node('button', r.off ? '重新上架' : '下架', act)
    b.onclick = async () => {
      b.disabled = true
      await post('list_off', r.id, { off: !r.off }).catch((e) => alert(e.message))
      shelf()
    }
    // 推荐的排在试衣间最前面的「推荐」里；优惠是加微信好友才给的，写短一点，清空就是取消
    const top = node('button', r.pick ? '取消推荐' : '设为推荐', act)
    top.onclick = async () => {
      top.disabled = true
      await post('list_mark', r.id, { pick: !r.pick }).catch((e) => alert(e.message))
      shelf()
    }
    const cut = node('button', '微信优惠', act)
    cut.onclick = async () => {
      const v = prompt('加微信好友给什么优惠？比如：4 折。留空就是取消。', r.offer || '')
      if (v === null) return
      await post('list_mark', r.id, { offer: v }).catch((e) => alert(e.message))
      shelf()
    }
    // 采过资料的封面跟着店铺第一张主图走，在这里换单张图不起作用，不给键
    const pic = node('button', r.image ? '换图' : '补图', act)
    pic.hidden = !!r.gallery?.length
    const pick = node('input', '', act)
    pick.type = 'file'
    pick.accept = 'image/jpeg,image/png,image/webp'
    pick.hidden = true
    pic.onclick = () => pick.click()
    pick.onchange = async () => {
      if (!pick.files[0]) return
      pic.disabled = true
      try {
        await post('list_image', r.id, { image: await shrink(pick.files[0]) })
        shelf()
      } catch (e) {
        pic.disabled = false
        alert(e.message || '商品图片处理失败')
      }
    }
  }
}
$('#download').onclick = async (e) => {
  const b = e.currentTarget
  b.disabled = true
  b.textContent = '生成中…'
  try {
    const r = await fetch('/api/report', { method: 'POST', body: '{}' })
    if (!r.ok) throw Error((await r.json()).error || '请重试')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(await r.blob())
    a.download = '绒序经营简报.docx'
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 3000)
  } catch (err) {
    alert('简报生成失败。' + err.message)
  } finally {
    b.disabled = false
    b.textContent = '下载内部 Word 简报'
  }
}
$('#refresh').innerHTML = icon('refresh') + '刷新数据'
$('#refresh').onclick = () => refresh(true)
for (const a of document.querySelectorAll('.panelhead a.more')) a.innerHTML += icon('next')
window.addEventListener('popstate', route)
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && !busy) refresh()
})
route()
setInterval(() => {
  if (document.hidden || busy || pending.size) return
  if (current === 'leads' && !$('#list button:disabled')) refresh()
  if (['home', 'approvals'].includes(current)) read('ops_summary').then(showStatus)
  if (['home', 'reviews', 'connections', 'approvals'].includes(current)) {
    const key = needs[current][0]
    if (Date.now() - (updated[key] || 0) > 29000) refresh()
  }
}, 5000)
