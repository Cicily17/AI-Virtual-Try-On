// 已发布的研究可以直接使用。只有商户在制作页发送消息时，才把编号交给编导。
const Industry = (() => {
  let data,
    p,
    kind = '',
    who = '',
    topic = '',
    goods = '',
    lens = '',
    query = '',
    tab = 'topics'
  let entry = location.pathname === '/research' ? new URL(location.href) : null,
    warning = ''
  const list = (xs, id) => xs.find((x) => x.id === id)
  const opt = (value, label, selected) =>
    `<option value="${esc(value)}" ${value === selected ? 'selected' : ''}>${esc(label)}</option>`
  const kinds = () => [...new Set(p.topics.flatMap((t) => t.kinds))]
  const people = (t) => t.segments.map((id) => list(p.segments, id))
  async function open() {
    root.innerHTML = '<h1>行业调研</h1><p>正在读取知识库…</p>'
    try {
      data = await api('industry')
    } catch (e) {
      if (v === 5) root.innerHTML = '<h1>行业调研</h1><p>' + esc(e.message) + '</p>'
      return
    }
    if (v !== 5) return
    p = list(data.packs, p?.id) || data.packs[0]
    if (!p) {
      root.innerHTML = '<h1>行业调研</h1><p>平台还没有发布研究。</p>'
      return
    }
    if (entry) {
      const initial = entry.searchParams.get('goods'),
        industry = entry.searchParams.get('industry')
      const item = list(data.goods, initial)
      if (initial) {
        if (item) {
          goods = item.id
          if (entry.searchParams.has('topic')) {
            topic = entry.searchParams.get('topic')
            lens = entry.searchParams.get('lens') || ''
          } else kind = item.kind
        } else warning = '这件商品已下架或缺少商品图，请重新选择。'
      }
      const wanted = entry.hash.slice(1)
      if (['evidence', 'cases', 'results'].includes(wanted)) tab = wanted
      if (industry) p = list(data.packs, industry) || p
      entry = null
    }
    if (kind && !kinds().includes(kind)) {
      const suitable = data.packs.find((x) => x.topics.some((t) => t.kinds.includes(kind)))
      if (suitable) p = suitable
      else warning = '当前研究没有覆盖此品类。请切换行业或重置筛选条件。'
    }
    if (!list(p.segments, who)) who = ''
    render()
  }
  function browse(item) {
    if (T.asking) return
    warning = ''
    kind = item?.kind || ''
    goods = item?.id || ''
    topic = who = lens = query = ''
    tab = 'topics'
    v = 5
    draw()
  }
  function render() {
    const url = new URL('/research', location.origin)
    if (data.packs.length > 1) url.searchParams.set('industry', p.id)
    if (tab !== 'topics') url.hash = tab
    history.replaceState(null, '', url)
    root.innerHTML = `<div class="kb"><div class="line kb-head"><h1>行业调研</h1>
   <select id="industry" aria-label="行业">${data.packs.map((x) => opt(x.id, x.name, p.id)).join('')}</select>
   <small class="flex">${esc(p.region)}　/　${esc(p.author)}　·　${esc(p.version)}</small>
   <button id="kbExport">下载研究包</button></div>
   <section class="kb-banner"><div><h2>${esc(p.title)}</h2><details><summary>查看研究摘要</summary><p>${esc(p.summary)}</p></details></div>
    <div class="kb-stats">${p.stats.map(([k, n]) => `<span><b>${esc(n)}</b>${esc(k === '在售商品' ? '调研时在售商品' : k)}</span>`).join('')}</div></section>
   <div class="line kb-tabs">${[
     ['topics', '选题与人群'],
     ['evidence', '研究底稿 · ' + p.sources.length],
     ['cases', '模拟试读 · ' + p.cases.length],
     ['results', '账号回流'],
   ]
     .map(([k, t]) => `<button data-kbtab="${k}" aria-pressed="${tab === k}">${t}</button>`)
     .join('')}<small>查询不消耗模型额度</small></div>
   <div id="kbBody"></div></div>`
    $('#industry').onchange = (e) => {
      p = list(data.packs, e.target.value)
      kind = goods = topic = who = lens = query = warning = ''
      tab = 'topics'
      render()
    }
    $('#kbExport').onclick = () => {
      const a = document.createElement('a')
      a.href = URL.createObjectURL(new Blob([JSON.stringify(p, null, 2)], { type: 'application/json' }))
      a.download = p.id + '-' + p.version + '.json'
      a.click()
      setTimeout(() => URL.revokeObjectURL(a.href), 1000)
    }
    root.querySelectorAll('[data-kbtab]').forEach(
      (b) =>
        (b.onclick = () => {
          tab = b.dataset.kbtab
          render()
        }),
    )
    if (tab === 'topics') filters()
    if (tab === 'evidence') {
      $('#kbBody').innerHTML =
        `<article><h2>取样与局限</h2><p>${esc(p.method)}</p><small>${esc(p.date)} 整理 · 公开资料、内容样本和评论分开使用。样本编号可查看采回的原片资料。</small></article>
    <div class="line kb-filters">
      <select aria-label="证据类型" id="sourceKind">${opt('', '全部来源', '') + [...new Set(p.sources.map((x) => x.type))].map((k) => opt(k, k, '')).join('')}</select>
      <input id="sourceQuery" type="search" aria-label="搜索来源" placeholder="搜索来源标题、内容或编号"><small id="sourceCount"></small>
    </div>
    <div class="kb-grid" id="sources"></div>`
      function findSources() {
        const q = $('#sourceQuery').value.trim().toLowerCase(),
          type = $('#sourceKind').value
        const matches = p.sources.filter(
          (s) =>
            (!type || s.type === type) &&
            [s.id, s.title, s.summary, ...s.videos].join(' ').toLowerCase().includes(q),
        )
        $('#sourceCount').textContent = matches.length + ' 条来源'
        $('#sources').innerHTML =
          matches.map(source).join('') || '<p>没有符合条件的依据，请调整关键词或来源类型。</p>'
      }
      $('#sourceKind').onchange = $('#sourceQuery').oninput = findSources
      findSources()
    }
    if (tab === 'cases')
      $('#kbBody').innerHTML =
        `<article><h2>开拍前能改什么？</h2><p>这是研究者用不同视角做的 AI 模拟试读，只作创意推演，未访谈真实用户。制作时还可针对自己的故事与分镜试映。</p></article>
    <div class="kb-grid">${p.cases.map((c) => `<article><small>模拟视角 · ${esc(c.lens)}</small><h3>${esc(c.title)}</h3><p>${esc(c.finding)}</p><b>建议修改</b><p>${esc(c.change)}</p></article>`).join('') || '<p>此版没有附案例。</p>'}</div>`
    if (tab === 'results') {
      const rows = data.outcomes.filter((x) => x.id === p.id && x.version === p.version)
      $('#kbBody').innerHTML =
        `<article><div class="line"><h2 class="flex">本版关联的自有作品 · ${rows.length}</h2><button id="feedbackEntry">去复盘录入</button></div>
   <p>每件作品只展示最后一次记录，增量取最近两次的差。不自动改变选题评级，互动不代表成交。</p>
   ${rows.map((x) => `<hr><b>${esc(list(p.topics, x.topic)?.title)} · ${esc(list(p.segments, x.segment)?.name)}</b><p>播放 ${x.views}　互动 ${x.actions}　播放增量 ${x.delta ?? '待第二次记录'}</p><small>${x.prev ? bj(x.prev) + ' → ' : ''}${bj(x.at)}</small>`).join('') || '还没有关联作品。把带研究方向的故事片存成稿件后，在复盘中选择对应稿件记录快照。'}</article>`
      $('#feedbackEntry').onclick = () => {
        v = 2
        draw()
      }
    }
    $('#kbBody').onclick = (e) => {
      const b = e.target.closest('[data-video]')
      if (b) view(+b.dataset.video, b.dataset.paneName)
    }
  }
  function source(s) {
    return `<article class="kb-source"><small>${esc(s.type)}　·　${esc(s.date)}</small><b>${esc(s.title)}</b><p>${esc(s.summary)}</p>
   ${s.url ? `<a href="${esc(s.url)}" rel="noopener noreferrer" target="_blank">查看原文 ↗</a>` : ''}
   ${s.videos.length ? `<div class="line">${s.videos.map((n) => `<button class="chip" data-video="${n}" data-pane-name="${s.type === '评论检索' ? 'say' : 'copy'}">#${n}</button>`).join('')}</div>` : ''}</article>`
  }
  function filters() {
    $('#kbBody').innerHTML =
      `${warning ? '<p class="kb-missing">' + esc(warning) + '</p>' : ''}<div class="line kb-filters">
   <select id="kbKind" aria-label="商品品类">${
     opt('', '全部品类', kind) +
     kinds()
       .map((k) => opt(k, k, kind))
       .join('')
   }</select>
   <select id="kbWho" aria-label="筛选人群">${opt('', '全部人群', who) + p.segments.map((a) => opt(a.id, a.name, who)).join('')}</select>
   <input type="search" id="kbQuery" placeholder="搜索顾虑、拍法或资料" aria-label="搜索选题" value="${esc(query)}">
   <button id="kbReset">重置</button><small id="kbCount" aria-live="polite"></small></div>
   <div class="kb-columns"><div id="kbList"></div><div id="kbDetail"></div></div>`
    $('#kbReset').onclick = () => {
      kind = who = lens = query = topic = goods = warning = ''
      filters()
    }
    $('#kbKind').onchange = (e) => {
      kind = e.target.value
      goods = warning = ''
      filters()
    }
    $('#kbWho').onchange = (e) => {
      who = e.target.value
      lens = who
      topics()
    }
    $('#kbQuery').oninput = (e) => {
      query = e.target.value
      topics()
    }
    topics()
  }
  function topics() {
    const matches = p.topics.filter(
      (t) =>
        (!kind || t.kinds.includes(kind)) &&
        (!who || t.segments.includes(who)) &&
        [
          t.title,
          t.idea,
          t.why,
          t.risk,
          ...t.kinds,
          ...people(t).map((a) => a.name),
          ...t.needs,
          ...t.sources.map((id) => list(p.sources, id).title),
        ]
          .join(' ')
          .toLowerCase()
          .includes(query.trim().toLowerCase()),
    )
    const t = list(matches, topic) || matches[0]
    topic = t?.id || ''
    $('#kbCount').textContent = matches.length + ' 个方向 · ' + p.segments.length + ' 类假设人群'
    $('#kbList').innerHTML =
      matches
        .map(
          (x, i) =>
            `<button data-topic="${x.id}" aria-pressed="${x.id === topic}"><span>${String(i + 1).padStart(2, '0')}</span><div><b>${esc(x.title)}</b><small>${esc(x.level)}　·　${x.sources.length} 项依据</small></div></button>`,
        )
        .join('') || '<p>没有匹配项，请换个条件。</p>'
    $('#kbDetail').innerHTML = ''
    if (!t) {
      $('#kbDetail').innerHTML = '<article>可以清空筛选条件，查看这个行业的全部选题。</article>'
      return
    }
    root.querySelectorAll('[data-topic]').forEach(
      (b) =>
        (b.onclick = () => {
          topic = b.dataset.topic
          root.querySelectorAll('[data-topic]').forEach((k) => k.setAttribute('aria-pressed', k === b))
          detail(list(matches, topic))
          if ($('#kbDetail').getBoundingClientRect().top < 70) $('#kbDetail').scrollIntoView({ block: 'start' })
        }),
    )
    detail(t)
  }
  function detail(t) {
    const a = list(people(t), who || lens) || people(t)[0]
    lens = a.id
    const options = data.goods.filter((x) => t.kinds.includes(x.kind) && (!kind || x.kind === kind))
    const missing = (x) => t.needs.filter((k) => !k.split('/').some((f) => x.fields.includes(f)))
    options.sort((x, y) => missing(x).length - missing(y).length)
    const g = list(options, goods) || options[0]
    goods = g?.id || ''
    const url = new URL(location.href)
    url.searchParams.set('topic', topic)
    url.searchParams.set('lens', lens)
    if (goods) url.searchParams.set('goods', goods)
    else url.searchParams.delete('goods')
    history.replaceState(null, '', url)
    const miss = g ? missing(g) : []
    const refs = t.sources.map((id) => list(p.sources, id))
    $('#kbDetail').innerHTML =
      `<article class="kb-detail"><small>${esc(t.level)}　/　${esc(t.kinds.join(' · '))}</small><h2>${esc(t.title)}</h2><p>${esc(t.why)}</p>
   <div class="kb-pick">
   <div class="line"><b>目标人群</b><select aria-label="目标人群" id="kbLens" ${who ? 'disabled' : ''}>${people(
     t,
   )
     .map((r) => opt(r.id, r.name, lens))
     .join('')}</select><small>${who ? '按上方人群筛选' : '选择拍给谁看'}</small></div>
   ${
     g
       ? `<div class="kb-bind"><img alt="" src="${esc(g.image)}"><div><select aria-label="要拍的商品" id="kbGoods">${options.map((x) => opt(x.id, x.title, goods)).join('')}</select>
    <small class="${miss.length ? 'kb-missing' : ''}">${miss.length ? '待补 ' + esc(miss.join('、')) + '。仅以提问切入，不补编答案。' : '商品页已有 ' + esc(t.needs.join('、')) + ' 信息，发布前仍需核实。'}</small></div>
    <button class="solid" id="kbUse">带入制作 →</button></div>
    <a class="stock-link" target="_blank" rel="noopener" href="${footageLink(g.id)}">上传这款的补拍素材 ↗</a>`
       : '<p>暂无匹配的在售商品，可先按上面的提示补齐素材。</p>'
   }
   <small>带入后可编辑故事方向，确认前不会开拍。</small>
   </div>
   <div class="kb-evidence">
   <details><summary>查看选题依据 · ${refs.length}</summary>${refs.map(source).join('')}</details></div>

   <p>假设　${esc(a.goal)}</p><small>真人访谈可以问　${esc(a.question)}</small>
   <div class="kb-plan"><div><b>建议怎么拍</b><p>${esc(t.idea)}</p></div><div><b>哪些话不能说满</b><p>${esc(t.risk)}</p></div></div>
   <p><b>发布后验证</b>　${esc(t.measure)}</p>
</article>`
    $('#kbLens').onchange = (e) => {
      lens = e.target.value
      detail(t)
    }
    if (!g) return
    $('#kbGoods').onchange = (e) => {
      goods = e.target.value
      detail(t)
    }
    $('#kbUse').onclick = () => act(async () => {
      const context = { id: p.id, version: p.version, topic: t.id, segment: a.id }
      const info = await api('film_plan', { goods: g.id, research: context })
      pickFilm('', g.id)
      T.context = context
      T.brief = info.research
      T.plan = info.plan
      T.assets = info.assets
      v = 1
      making = 'film'
      draw()
    })
  }
  return { open, browse }
})()
