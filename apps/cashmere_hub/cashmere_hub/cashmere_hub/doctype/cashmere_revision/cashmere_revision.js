// 版次单就是工艺管理的工作面：概览页签放六关进度和下一步，其余页签按关分（图纸、用纱与工序、审核与打样、封样），
// 右上角主按钮是卡住的那一关里当前这个人该做的事，其余动作在「工艺操作」菜单。
// 数字来自 cashmere_hub.craft.detail（每次打开都现场核对本机制版工程）。下面 V.* 是纯渲染函数，回归测试直接调用。
frappe.provide('cashmere_hub.craft_view')

;(() => {
const V = cashmere_hub.craft_view
const M = 'cashmere_hub.craft.'
V.VIEW = ['Manufacturing User', 'Manufacturing Manager', 'System Manager', 'Cashmere Patternmaker', 'Ordos Expert']
const esc = s => frappe.utils.escape_html(s == null ? '' : String(s))
const n = v => (v == null || v === '' ? '—' : esc(v))
const mm = v => (v == null || v === '' ? '—' : esc(v) + ' mm')
const svgSrc = s => (s ? 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(s) : '')
const link = (dt, name, text) => frappe.utils.get_form_link(dt, name, true, esc(text || name))
const ok = t => `<span class="cr-ok">${esc(t)}</span>`
const bad = t => `<span class="cr-bad">${esc(t)}</span>`
const signed = v => (typeof v === 'number' && v > 0 ? '+' : '') + v

V.COLOR = {已封样: 'green', 待专家审核: 'blue', 退回修改: 'red', 打样不合格: 'red', 图纸有变动: 'red', 已作废: 'gray'}
V.color = s => V.COLOR[s] || 'orange'

// 动作：名字、谁能点。who 对应 detail.can 的键；view 表示能看的人都能点。
V.ACTIONS = {
  preview: {label: '按版次尺寸出图', who: 'design'},
  confirm: {label: '确认图纸预览', who: 'design'},
  sync: {label: '同步图纸入档', who: 'design'},
  bom_draft: {label: '生成用纱清单草稿', who: 'plan'},
  bom_new: {label: '新建用纱清单', who: 'plan'},
  bom_list: {label: '核对并提交用纱清单', who: 'plan'},
  send_review: {label: '送工艺审核', who: 'work'},
  open_ticket: {label: '打开审核单', who: 'view'},
  sample: {label: '录入打样实测', who: 'plan'},
  seal: {label: '封样', who: 'seal'},
  new_revision: {label: '新建改款版次', who: 'design'},
}
V.allowed = (d, key) => {
  const who = V.ACTIONS[key].who
  return who === 'view' || !!d.can[who]
}
V.stuck = d => d.gates.find(g => !g.ok)
// 主按钮：卡住那一关的动作，当前用户能做才给。
V.primary = d => {
  if (d.sealed) return null
  const g = V.stuck(d)
  return g && g.action && V.allowed(d, g.action) ? g.action : null
}
// 「工艺操作」菜单：主按钮以外这个人在这一版上能做的事。
V.menu = d => {
  if (d.sealed) return ['new_revision'].filter(k => V.allowed(d, k))
  const G = Object.fromEntries(d.gates.map(g => [g.key, g]))
  const fit = {
    preview: true,
    sync: !!d.cad.hash,
    bom_draft: G.bom.action === 'bom_draft',
    send_review: !G.review.ok && G.review.state !== '待专家审核',
    sample: !!d.cad.hash,
    new_revision: true,
  }
  return Object.keys(fit).filter(k => fit[k] && V.allowed(d, k) && k !== V.primary(d))
}

const why = g => (g.ok ? '' : `<div class="cr-warn">${g.why.map(w => `<div>${esc(w)}</div>`).join('')}<div class="cr-muted">${esc(g.todo)}</div></div>`)
const lines = g => (g.lines.length ? `<div class="cr-muted cr-lines">${g.lines.map(esc).join('<br>')}</div>` : '')
const table = (head, rows, cls = '') =>
  `<table class="cr-table ${cls}"><thead><tr>${head.map(h => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows
    .map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`)
    .join('')}</tbody></table>`

// 概览：六关进度、当前状态和下一步、五个要点（点一下跳到对应页签）。
V.overview = d => {
  const stuck = V.stuck(d)
  const steps = d.gates
    .map(
      (g, i) =>
        `<div class="cr-step ${g.ok ? 'done' : g === stuck ? 'now' : ''}"><span class="cr-dot">${g.ok ? '✓' : i + 1}</span>` +
        `<div class="cr-step-t"><b>${esc(g.title)}</b><small>${esc(g.owner)} · ${esc(g.state)}</small></div></div>`
    )
    .join('<i class="cr-line"></i>')
  let call
  if (d.sealed) {
    call = `<div class="cr-call cr-call-ok"><b>已封样</b>　图纸、用纱清单和审核单随版次单存档，可以接单。尺寸要改请在「工艺操作」里新建改款版次。</div>`
  } else {
    const act = V.primary(d)
    call =
      `<div class="cr-call"><div class="cr-call-h"><span class="indicator-pill ${V.color(d.status)}">${esc(d.status)}</span>` +
      `<span class="cr-muted">卡在「${esc(stuck.title)}」 · 负责：${esc(stuck.owner)}</span></div>` +
      (stuck.why.length ? `<ul>${stuck.why.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : '') +
      `<div class="cr-todo">下一步：${act ? `点右上角「${esc(V.ACTIONS[act].label)}」` : esc(stuck.todo)}</div></div>`
  }
  const G = Object.fromEntries(d.gates.map(g => [g.key, g]))
  const checks = d.cad.checks || []
  const okChecks = checks.filter(c => c.ok).length
  const ready = d.boms.filter(b => b.state === '已生效').length
  const passed = d.tickets.filter(t => t.current && t.state === '专家通过').pop()
  const waiting = d.tickets.filter(t => t.current && t.state !== '专家通过').pop()
  const s = d.sample
  const facts = [
    ['craft_drawing', '图纸', d.cad.hash ? `第 ${n(d.cad.revision)} 版 · 核对 ${okChecks}/${checks.length}` : '还没出图', G.cad.ok],
    ['craft_bom', '用纱清单', d.boms.length ? `${ready}/${d.boms.length} 个规格已生效` : '还没有', G.bom.ok],
    ['craft_review', '工艺审核', passed ? `${esc(passed.ticket)} 通过` : waiting ? `${esc(waiting.ticket)} ${esc(waiting.state)}` : '还没送审', G.review.ok],
    ['craft_review', '打样实测', s.length ? `衣长 ${s.length - d.diff[0].value >= 0 ? '+' : ''}${s.length - d.diff[0].value} / 半胸宽 ${s.width - d.diff[1].value >= 0 ? '+' : ''}${s.width - d.diff[1].value} mm` : '还没录', G.sample.ok],
    ['craft_seal', '商品图', d.image ? '已登记' : '缺', !!d.image && !G.seal.why.some(w => w.startsWith('商品图') || w.startsWith('缺本版商品图'))],
  ]
  const factHtml = facts
    .map(([tab, t, v, good]) => `<a class="cr-fact" data-tab="${tab}"><small>${esc(t)}</small><b class="${good ? 'cr-ok' : ''}">${good ? '✓ ' : ''}${v}</b></a>`)
    .join('')
  return `<div class="cr"><div class="cr-steps">${steps}</div>${call}<div class="cr-facts">${factHtml}</div></div>`
}

// 图纸：轮廓图（入档的；实心是本版，红虚线是来源版）、入档信息、逐项核对、待确认预览、图纸历史。
V.drawing = d => {
  const c = d.cad
  const G = d.gates.find(g => g.key === 'cad')
  const pic = c.svg
    ? `<img src="${svgSrc(c.svg)}" alt="衣片轮廓"><div class="cr-muted">${c.archived ? `ERP 入档的衣片轮廓（制版工程第 ${n(c.revision)} 版导出）` : '本机制版工程现图，还没入档'}</div>`
    : `<div class="cr-empty">还没有图纸。版师点「按版次尺寸出图」后，这里显示衣片轮廓。</div>`
  const kv = []
  if (c.hash) kv.push(['入档图纸', `第 ${n(c.revision)} 版 · 校验值 ${esc(c.hash.slice(0, 12))}… · ${esc(c.synced)}`])
  if (c.live && c.live.exists) kv.push(['本机制版工程', `第 ${n(c.live.cad_revision)} 版 · ${c.live.hash === c.hash ? ok('和入档一致') : bad('和入档不一致')}`])
  if (c.offline) kv.push(['本机制版工程', bad(c.offline)])
  if (c.area) kv.push(['衣片面积', `${n(c.area)} m²` + (c.source_area ? `（来源版 ${n(c.source_area)} m²，${n(signed(+((c.area / c.source_area - 1) * 100).toFixed(1)))}%）` : '')])
  if (c.registered) kv.push(['登记纸样', `${esc(c.registered.file)}：` + Object.entries(c.registered.pieces).map(([k, v]) => `${esc(k)} ${n(v.join('×'))}`).join('，')])
  const kvHtml = kv.length ? `<table class="cr-kv">${kv.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${v}</td></tr>`).join('')}</table>` : ''
  const checks = c.checks.length
    ? `<h6 class="cr-h">图纸核对 ${c.checks.filter(x => x.ok).length}/${c.checks.length}</h6>` +
      table(['核对项', '版次单', '图纸', ''], c.checks.map(x => [esc(x.name), n(x.target), n(x.actual), x.ok ? ok('对') : bad('不对')]))
    : ''
  const pend = (!d.sealed && c.live && c.live.pending) || []
  const pendHtml = pend.length
    ? `<div class="cr-pending"><b>制版工程里有 ${pend.length} 条预览等版师确认</b>` +
      pend
        .map(
          p =>
            `<div class="cr-pend-row"><span>${esc(p.message || '未写说明')}<span class="cr-muted">　${esc(p.author || '')}</span></span>` +
            `<span><button class="btn btn-xs btn-default" data-act="candidate" data-token="${esc(p.token)}">看预览图</button>` +
            (d.can.design ? ` <button class="btn btn-xs btn-default" data-act="discard" data-token="${esc(p.token)}">放弃</button>` : '') +
            `</span></div>`
        )
        .join('') +
      `</div>`
    : ''
  const files = c.files.length
    ? `<div class="cr-files">${c.files.map(f => `<button class="btn btn-xs btn-default" data-act="download" data-file="${esc(f)}">下载 ${esc(f.split('.').pop().toUpperCase())}</button>`).join(' ')}</div>`
    : ''
  const hist = c.history.length
    ? `<details class="cr-hist"><summary>图纸历史（${c.history.length} 版）</summary>` +
      table(['版', '谁', '做了什么', '时间'], c.history.slice().reverse().map(x => [n(x.n), esc(x.author || ''), esc(x.message), esc((x.at || '').slice(0, 16).replace('T', ' '))])) +
      `</details>`
    : ''
  return `<div class="cr">${why(G)}<div class="cr-grid"><div class="cr-pic">${pic}</div><div>${kvHtml}${pendHtml}${checks}${files}${hist}</div></div>${lines(G)}</div>`
}

// 用纱与工序：每个颜色×尺码一行，克重和来源版对比。
V.bom = d => {
  const G = d.gates.find(g => g.key === 'bom')
  const rows = d.boms.map(r => [
    r.item ? link('Item', r.item) : '—',
    r.bom ? link('BOM', r.bom) : '—',
    r.state === '已生效' ? ok('已生效') : bad(r.state),
    esc(r.yarn),
    n(r.grams),
    n(r.source_grams),
    n(r.minutes) + (r.steps.length ? `<div class="cr-muted">${r.steps.map(s => `${esc(s.name.split('-').pop())} ${n(+s.minutes.toFixed(1))}`).join('、')}</div>` : ''),
  ])
  const body = rows.length ? table(['成品料号', '用纱清单', '状态', '纱线', '克重 g/件', '来源版 g', '工时 分/件'], rows) : `<div class="cr-empty">还没有成品料号和用纱清单。</div>`
  const note = d.previous
    ? '新版次照搬来源版的规格和工序，克重按两版图纸面积比例估算（只打了样衣码，其他尺码用同一比例）。打样称重后按实测改用纱清单。'
    : '首版的用纱清单由计划员在 ERP 里建。'
  return `<div class="cr">${why(G)}${body}<div class="cr-muted cr-lines">${esc(note)}</div></div>`
}

// 小工艺：排针单（cashmere_hub/knit.py 按版次尺寸和洗后密度现算）。列是尺码，样衣码加粗；收放针写成 2-1-6。
V.knit = d => {
  const s = d.knit.sheet
  if (!s) return `<div class="cr cr-muted">排针单没算出来，请刷新。</div>`
  const den = s.density
  const head = den.demo
    ? `<div class="cr-warn">还没填洗后密度：先按 ${esc(den.gauge)} 模板密度（横密 ${n(den.wales)}、纵密 ${n(den.courses)}）试算，只看结构，针数不能上机。试片洗后量好，填在上面「针型与洗后密度」并保存。</div>`
    : `<div class="cr-muted cr-lines">${esc(den.gauge || '针型未填')}　洗后横密 ${n(den.wales)} 针/10cm、纵密 ${n(den.courses)} 转/10cm、罗纹纵密 ${n(den.rib)}（${esc(den.rib_from)}）</div>`
  const shape = `<div class="cr-muted cr-lines">款式：${esc(s.shape)}（${esc(s.shape_from)}）</div>`
  const warn = s.warn.length ? `<div class="cr-warn">${s.warn.map(w => `<div>${esc(w)}</div>`).join('')}</div>` : ''
  if (!s.pieces.length) return `<div class="cr">${shape}${warn}</div>`
  const cols = s.sizes.map(z => (z === s.sample ? `<b>${esc(z)}（样衣码）</b>` : esc(z)))
  const inputs = table(['尺寸 cm', ...cols, '来源'], s.inputs.map(r => [esc(r.label), ...s.sizes.map(z => n(r.values[z])), `<span class="cr-muted">${esc(r.origin)}</span>`]), 'cr-knit')
  const pieces = s.pieces
    .map(p => `<h6 class="cr-h">${esc(p.name)} ×${esc(p.count)}</h6>` + table(['', ...cols, ''], p.rows.map(r => [esc(r.label), ...s.sizes.map(z => n(r.values[z])), '']), 'cr-knit'))
    .join('')
  return `<div class="cr">${head}${shape}${warn}<h6 class="cr-h">尺寸（${esc(s.sample)} 是样衣码，其他码按档差推）</h6>${inputs}${pieces}<div class="cr-muted cr-lines">${s.notes.map(esc).join('<br>')}</div></div>`
}

// 审核与打样：本版的工艺审核单、打样实测对照。
V.review = d => {
  const G = Object.fromEntries(d.gates.map(g => [g.key, g]))
  const tickets = d.tickets.length
    ? table(
        ['审核单', '状态', '依据当前图纸', '专家意见', '送审时间'],
        d.tickets.map(t => [link('Ordos Review', t.ticket), esc(t.state), t.current ? ok('是') : t.test ? '回归测试' : bad('否'), esc(t.opinion), esc(t.at)])
      )
    : ''
  const s = d.sample
  const grams = (d.boms.find(r => r.item.includes('-' + d.sample_size + '-')) || {}).grams
  const sample = s.length
    ? table(
        ['', '实测', '版次单', '差'],
        [
          ['衣长', mm(s.length), mm(d.diff[0].value), mm(signed(s.length - d.diff[0].value))],
          ['半胸宽', mm(s.width), mm(d.diff[1].value), mm(signed(s.width - d.diff[1].value))],
          ['克重', n(s.weight) + ' g', grams ? n(grams) + ' g（用纱清单）' : '—', ''],
        ]
      ) + (s.note ? `<div class="cr-muted cr-lines">打样记录：${esc(s.note)}</div>` : '')
    : ''
  return (
    `<div class="cr"><h6 class="cr-h">工艺审核</h6>${why(G.review)}${tickets}${lines(G.review)}` +
    `<div class="cr-muted cr-lines">审核单写着当前图纸和用纱清单的校验值；图纸或用纱清单再改，这张单就不能拿来封样。通过或退回只能由专家在审核单里点。</div>` +
    `<h6 class="cr-h">打样实测</h6>${why(G.sample)}${sample}` +
    `<div class="cr-muted cr-lines">洗后量衣长、半胸宽，称整件克重。衣长、半胸宽与版次单相差不超过 ±${n(s.tolerance)} mm 算合格（演示公差）。</div></div>`
  )
}

// 封样：前几关和封样材料逐项打勾。
V.sealList = d => {
  const rows = d.gates.slice(1, 5).map(g => [esc(g.title), g.ok ? ok('✓ 通过') : bad(g.state), esc(g.ok ? g.lines.join('；') : g.why.join('；'))])
  const G = d.gates[5]
  const pic = G.why.find(w => w.startsWith('商品图') || w.startsWith('缺本版商品图'))
  rows.push(['商品图', d.image && !pic ? ok('✓ 已登记') : bad('缺'), esc(pic || d.image || '')])
  const note = G.why.find(w => w.includes('审核单') && !w.startsWith('商品图'))
  rows.push(['版师意见', d.review_note && !note ? ok('✓ 写明审核单号') : bad('待填'), esc(note || d.review_note)])
  return table(['', '', ''], rows, 'cr-check')
}
V.seal = d =>
  d.sealed
    ? `<div class="cr"><div class="cr-call cr-call-ok"><b>已封样</b>　图纸、用纱清单和审核单随版次单存档。</div></div>`
    : `<div class="cr">${V.sealList(d)}<div class="cr-muted cr-lines">前几关都过了以后，版师点右上角「封样」：填商品图和版师意见（写明审核单号）后提交。提交时系统会再查一遍前几关，并现场核对本机制版工程。</div></div>`

const STYLE = `
.cr{font-size:13px}.cr-muted{color:var(--text-muted)}.cr-ok{color:var(--green-600)}.cr-bad{color:var(--orange-600)}
.cr-steps{display:flex;align-items:flex-start;margin:6px 0 16px;overflow-x:auto}
.cr-step{display:flex;gap:8px;align-items:flex-start;flex:none}
.cr-line{flex:1 1 16px;min-width:16px;height:1px;background:var(--border-color);margin:13px 10px 0}
.cr-dot{width:26px;height:26px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:12px;font-weight:600;background:var(--control-bg);color:var(--text-muted);border:1px solid var(--border-color);flex:none}
.cr-step.done .cr-dot{background:var(--green-50,#ecfdf3);color:var(--green-600);border-color:var(--green-300,#86efac)}
.cr-step.now .cr-dot{background:var(--orange-500);color:#fff;border-color:var(--orange-500)}
.cr-step-t b{display:block;font-weight:600;color:var(--text-color);line-height:1.3}.cr-step-t small{display:block;color:var(--text-muted);font-size:11.5px;white-space:nowrap}
.cr-step.now .cr-step-t b{color:var(--orange-600)}
.cr-call{border:1px solid var(--border-color);border-radius:var(--border-radius-md,8px);padding:12px 14px;background:var(--subtle-fg)}
.cr-call-ok{border-color:var(--green-300,#86efac);background:var(--green-50,#ecfdf3)}
.cr-call-h{display:flex;gap:10px;align-items:center}.cr-call ul{margin:8px 0 0;padding-left:18px}.cr-todo{margin-top:8px;font-weight:600}
.cr-facts{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px;margin-top:12px}
.cr-fact{display:block;border:1px solid var(--border-color);border-radius:var(--border-radius-md,8px);padding:9px 12px;color:inherit;cursor:pointer}
.cr-fact:hover{background:var(--subtle-fg);text-decoration:none}.cr-fact small{color:var(--text-muted)}.cr-fact b{display:block;margin-top:2px;font-weight:500}
.cr-grid{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);gap:20px;align-items:start}
.cr-pic img{width:100%;max-width:560px;border:1px solid var(--border-color);border-radius:var(--border-radius-md,8px);background:#faf8f4;display:block;margin-bottom:6px}
.cr-empty{padding:18px;border:1px dashed var(--border-color);border-radius:var(--border-radius-md,8px);color:var(--text-muted);margin:4px 0}
.cr-table{width:100%;border-collapse:collapse;margin:4px 0}.cr-table th,.cr-table td{padding:6px 10px 6px 0;border-bottom:1px solid var(--border-color);text-align:left;vertical-align:top}
.cr-table th{color:var(--text-muted);font-weight:500;font-size:12px}.cr-check thead{display:none}.cr-check td:first-child{width:110px;font-weight:500}.cr-check td:nth-child(2){width:120px}
.cr-knit{table-layout:fixed}.cr-knit th:first-child{width:170px}.cr-knit th:last-child{width:190px}
.cr-kv{width:100%;margin-bottom:10px}.cr-kv th{color:var(--text-muted);font-weight:400;width:96px;padding:4px 0;vertical-align:top}.cr-kv td{padding:4px 0}
.cr-h{margin:16px 0 6px;font-weight:600;font-size:13px;color:var(--text-color)}.cr-lines{margin-top:6px}
.cr-warn{border-left:3px solid var(--orange-400);background:var(--bg-orange,#fff7ed);padding:8px 12px;margin:0 0 12px;border-radius:0 6px 6px 0}
.cr-pending{border:1px solid var(--orange-300,#fdba74);border-radius:var(--border-radius-md,8px);padding:10px 12px;margin:0 0 12px}
.cr-pend-row{display:flex;justify-content:space-between;gap:10px;margin-top:6px}.cr-files{margin:10px 0}.cr-hist{margin-top:10px}.cr-hist summary{color:var(--text-muted);cursor:pointer}
@media(max-width:900px){.cr-facts{grid-template-columns:repeat(2,minmax(0,1fr))}.cr-grid{grid-template-columns:1fr}}`

function style() {
  if (!document.getElementById('cr-style')) $('<style id="cr-style">').text(STYLE).appendTo(document.head)
}

const HTML = ['craft_overview', 'craft_drawing', 'craft_bom', 'craft_knit', 'craft_review', 'craft_seal']
function put(frm, field, html) {
  const f = frm.fields_dict[field]
  if (f) f.$wrapper.html(html)
}

async function call(method, args, busy) {
  frappe.dom.freeze(busy || '处理中…')
  try {
    return await frappe.xcall(M + method, args)
  } finally {
    frappe.dom.unfreeze()
  }
}

async function load(frm) {
  const seq = (frm._craft_seq = (frm._craft_seq || 0) + 1)
  const name = frm.doc.name
  put(frm, 'craft_overview', '<div class="cr cr-muted">正在读取工艺进度并核对本机制版工程…</div>')
  let d
  try {
    d = await frappe.xcall(M + 'detail', {revision: name})
  } catch (e) {
    put(frm, 'craft_overview', '<div class="cr cr-bad">工艺进度没读出来，请点「工艺操作 → 重新核对」或刷新页面。</div>')
    return
  }
  if (seq !== frm._craft_seq || frm.doc.name !== name) return
  frm.craft = d
  render(frm, d)
}

function render(frm, d) {
  put(frm, 'craft_overview', V.overview(d))
  put(frm, 'craft_drawing', V.drawing(d))
  put(frm, 'craft_bom', V.bom(d))
  put(frm, 'craft_knit', V.knit(d))
  put(frm, 'craft_review', V.review(d))
  put(frm, 'craft_seal', V.seal(d))
  frm.fields_dict.craft_overview.$wrapper.find('[data-tab]').on('click', e => frm.scroll_to_field(e.currentTarget.dataset.tab, false))
  const drawing = frm.fields_dict.craft_drawing.$wrapper
  drawing.find('[data-act="candidate"]').on('click', async e => {
    const token = e.currentTarget.dataset.token
    const pic = await call('cad_candidate', {revision: d.revision, token}, '画预览图…')
    const p = d.cad.live.pending.find(x => x.token === token) || {}
    confirmPreview(frm, d, token, p.message, pic)
  })
  drawing.find('[data-act="discard"]').on('click', async e => {
    await call('cad_discard', {revision: d.revision, token: e.currentTarget.dataset.token})
    frm.reload_doc()
  })
  drawing.find('[data-act="download"]').on('click', e => window.open('/api/method/' + M + 'download?' + $.param({revision: d.revision, name: e.currentTarget.dataset.file})))
  frm.page.set_indicator(d.status, V.color(d.status))
  buttons(frm, d)
}

function buttons(frm, d) {
  const p = V.primary(d)
  if (!frm.is_dirty()) {
    if (p) frm.page.set_primary_action(V.ACTIONS[p].label, () => run(frm, d, p))
    else if (frm.doc.docstatus === 0) frm.page.clear_primary_action()
  }
  for (const k of V.menu(d)) frm.add_custom_button(V.ACTIONS[k].label, () => run(frm, d, k), '工艺操作')
  frm.add_custom_button('重新核对', () => load(frm), '工艺操作')
  for (const f of d.cad.files) frm.add_custom_button('下载 ' + f.split('.').pop().toUpperCase(), () => window.open('/api/method/' + M + 'download?' + $.param({revision: d.revision, name: f})), '图纸文件')
}

async function run(frm, d, key) {
  const revision = d.revision
  if (key === 'preview') {
    const r = await call('cad_preview', {revision}, '制版软件出图中…')
    if (r.token) confirmPreview(frm, d, r.token, r.note, r.candidate)
    else {
      frappe.show_alert({message: r.note || '图纸已入档', indicator: r.pending ? 'orange' : 'green'})
      frm.reload_doc()
    }
  } else if (key === 'confirm') {
    const p = d.cad.live.pending[d.cad.live.pending.length - 1]
    const pic = await call('cad_candidate', {revision, token: p.token}, '画预览图…')
    confirmPreview(frm, d, p.token, p.message, pic)
  } else if (key === 'sync') {
    await call('cad_sync', {revision}, '同步图纸…')
    frappe.show_alert({message: '图纸已入档', indicator: 'green'})
    frm.reload_doc()
  } else if (key === 'bom_draft') {
    const r = await call('bom_draft', {revision}, '照搬来源版、按面积算克重…')
    frappe.msgprint(`建了 ${r.made.length} 张用纱清单草稿，克重按图纸面积 × ${r.ratio} 换算。请逐张核对后提交（「工艺操作 → 核对并提交用纱清单」）。`)
    frm.reload_doc()
  } else if (key === 'bom_new') {
    frappe.new_doc('BOM')
  } else if (key === 'bom_list') {
    frappe.route_options = {item: ['in', d.boms.map(b => b.item)], docstatus: 0}
    frappe.set_route('List', 'BOM')
  } else if (key === 'send_review') {
    const t = await call('send_review', {revision}, '核对图纸、建审核单…')
    frappe.msgprint(`已建工艺审核单 ${frappe.utils.escape_html(t)}，专家在 ERP 待办里能看到。`)
    frm.reload_doc()
  } else if (key === 'open_ticket') {
    frappe.set_route('Form', 'Ordos Review', V.stuck(d).ticket)
  } else if (key === 'sample') sample(frm, d)
  else if (key === 'seal') seal(frm, d)
  else if (key === 'new_revision') newRevision(frm, d)
}

function confirmPreview(frm, d, token, note, pic) {
  const dlg = new frappe.ui.Dialog({
    title: '图纸预览：' + d.revision,
    size: 'extra-large',
    fields: [{fieldtype: 'HTML', fieldname: 'pic'}],
    primary_action_label: '确认提交并导出',
    primary_action: async () => {
      dlg.hide()
      await call('cad_commit', {revision: d.revision, token}, '提交图纸、导出 DXF…')
      frappe.show_alert({message: '图纸已提交入档', indicator: 'green'})
      frm.reload_doc()
    },
    secondary_action_label: d.can.design ? '放弃这条预览' : undefined,
    secondary_action: d.can.design
      ? async () => {
          dlg.hide()
          await call('cad_discard', {revision: d.revision, token})
          frm.reload_doc()
        }
      : undefined,
  })
  if (!d.can.design) dlg.get_primary_btn().hide()
  const rows = pic.checks.map(x => [esc(x.name), n(x.target), n(x.actual), x.ok ? '对' : '<b class="cr-bad">不对</b>'])
  dlg.fields_dict.pic.$wrapper.html(
    `<div class="cr"><p>${esc(note || '')}</p><img style="width:100%;border:1px solid var(--border-color);border-radius:6px" src="${svgSrc(pic.svg)}">` +
      `<p class="cr-muted">实心是改后的衣片，红色虚线是改前。关掉这个窗口不提交，预览留在工程里，可以回来再看。</p>${table(['核对项', '版次单', '预览', ''], rows)}</div>`
  )
  dlg.show()
}

function newRevision(frm, d) {
  const v = Object.fromEntries(d.diff.map(x => [x.key, x.value]))
  const dlg = new frappe.ui.Dialog({
    title: '从 ' + d.revision + ' 改款',
    fields: [
      {fieldtype: 'Int', fieldname: 'length_mm', label: '衣长 mm', default: v.length_mm, reqd: 1},
      {fieldtype: 'Int', fieldname: 'width_mm', label: '半胸宽 mm', default: v.width_mm, reqd: 1},
      {fieldtype: 'Column Break'},
      {fieldtype: 'Int', fieldname: 'sleeve_mm', label: '袖长 mm', default: v.sleeve_mm, reqd: 1},
      {fieldtype: 'Int', fieldname: 'top_mm', label: '袖顶宽 mm', default: v.top_mm, reqd: 1},
      {fieldtype: 'Section Break'},
      {fieldtype: 'HTML', fieldname: 'tip', options: `<p class="text-muted">新版次号自动顺延，图纸从 ${esc(d.revision)} 的制版工程复制，再按这里的尺寸出预览。</p>`},
    ],
    primary_action_label: '新建版次',
    primary_action: async values => {
      dlg.hide()
      const name = await call('new_revision', {source: d.revision, ...values})
      frappe.set_route('Form', 'Cashmere Revision', name)
    },
  })
  dlg.show()
}

function sample(frm, d) {
  const s = d.sample
  const dlg = new frappe.ui.Dialog({
    title: '打样实测：' + d.revision,
    fields: [
      {fieldtype: 'Int', fieldname: 'length_mm', label: '洗后衣长 mm', default: s.length, reqd: 1, description: '版次单 ' + d.diff[0].value + ' mm'},
      {fieldtype: 'Int', fieldname: 'width_mm', label: '洗后半胸宽 mm', default: s.width, reqd: 1, description: '版次单 ' + d.diff[1].value + ' mm'},
      {fieldtype: 'Float', fieldname: 'weight_g', label: '整件克重 g', default: s.weight, reqd: 1},
      {fieldtype: 'Small Text', fieldname: 'note', label: '打样记录（机台、试穿意见）', default: s.note},
    ],
    primary_action_label: '保存',
    primary_action: async values => {
      dlg.hide()
      await call('save_sample', {revision: d.revision, ...values})
      frm.reload_doc()
    },
  })
  dlg.show()
}

function seal(frm, d) {
  const t = d.tickets.filter(x => x.current && x.state === '专家通过').pop()
  const dlg = new frappe.ui.Dialog({
    title: '封样：' + d.revision,
    fields: [
      {fieldtype: 'HTML', fieldname: 'list', options: `<div class="cr">${V.sealList(d)}</div>`},
      {fieldtype: 'Data', fieldname: 'image_path', label: '商品图路径', default: frm.doc.image_path, reqd: 1, description: '仓库里的本版商品图，不能和来源版是同一张'},
      {fieldtype: 'Small Text', fieldname: 'review_note', label: '版师意见', default: frm.doc.review_note || (t ? `依据 ${t.ticket}，同意封样` : ''), reqd: 1, description: '写明本版已通过的工艺审核单号'},
    ],
    primary_action_label: '封样（提交版次单）',
    primary_action: async values => {
      dlg.hide()
      await frm.set_value(values)
      frm.savesubmit()
    },
  })
  dlg.show()
}

frappe.ui.form.on('Cashmere Revision', {
  setup() {
    style()
  },
  refresh(frm) {
    style()
    // 工艺状态、当前负责给列表和工作区用；表单里由概览展示，不重复列字段。
    frm.toggle_display(['craft_status', 'craft_owner'], false)
    if (frm.is_new()) {
      for (const f of HTML) put(frm, f, '')
      put(frm, 'craft_overview', '<div class="cr cr-muted">改款请从来源版的「工艺操作 → 新建改款版次」建，图纸会从来源版的制版工程复制。</div>')
      return
    }
    if (!frappe.user.has_role(V.VIEW)) {
      for (const f of HTML) put(frm, f, '')
      return
    }
    load(frm)
  },
})
})()
