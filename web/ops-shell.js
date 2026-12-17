// 组织者台与知识库共用导航。锚点可直接收藏，也支持浏览器前进和后退。
const paths = {
  home: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  leads: 'M3 5Q3 3 5 3H19Q21 3 21 5V15Q21 17 19 17H9L4 21V17Q3 17 3 15ZM7 8H17M7 12H13',
  approvals: 'M9 5H5V21H19V5H15M9 3H15V7H9zM8 13L11 16L16 11',
  reviews: 'M13 3H4V21H18V15M10 14L11 10L19 2L22 5L14 13Z',
  goods: 'M3 7L12 2L21 7V17L12 22L3 17ZM3 7L12 12L21 7M12 12V22M7.5 4.5L16.5 9.5',
  shops:
    'M4 13V21H20V13M9 21V15H15V21M2 9L5 3H19L22 9M2 9A3.33 3.33 0 0 0 8.66 9A3.34 3.34 0 0 0 15.34 9A3.33 3.33 0 0 0 22 9Z',
  knowledge: 'M12 6Q8 3 2 4V19Q8 18 12 21Q16 18 22 19V4Q16 3 12 6V21',
  craft: 'M3 7L12 2L21 7L12 12ZM3 12L12 17L21 12M3 17L12 22L21 17',
  procurement:
    'M2 4H14V17H9M5 17H2V4M14 8H18L22 13V17H21M17 17H14M5 18A2 2 0 1 0 9 18A2 2 0 1 0 5 18M17 18A2 2 0 1 0 21 18A2 2 0 1 0 17 18',
  channels: 'M3 3V21H22M8 16V11M13 16V6M18 16V9',
  connections: 'M8 8L10 6M5 11L2 14L10 22L13 19M3 21L6 18M11 5L14 2L22 10L19 13L11 5M21 3L18 6M14 16L17 13',
  refresh: 'M20 10A8 8 0 1 0 19 17M20 4V10H14',
  arrow: 'M5 12H19M13 6L19 12L13 18',
  out: 'M6 18L18 6M7 6H18V17',
  menu: 'M3 5H21M3 12H21M3 19H21',
  next: 'M9 5L16 12L9 19',
  close: 'M5 5L19 19M5 19L19 5',
}
function icon(name) {
  return '<svg aria-hidden="true" class="ico" viewBox="0 0 24 24"><path d="' + paths[name] + '"/></svg>'
}
const pages = [
  ['工作台', ['home', '经营总览'], ['leads', '询单管理'], ['approvals', '待批事项'], ['reviews', '内容审核']],
  [
    '业务管理',
    ['goods', '商品管理'],
    ['shops', '入驻商户'],
    ['knowledge', '行业知识库'],
    ['craft', '工艺与用纱'],
    ['procurement', '采购跟催'],
  ],
  ['数据中心', ['channels', '渠道与简报'], ['connections', '数据连接']],
]
const titles = Object.fromEntries(pages.flatMap((group) => group.slice(1)))
const researchPortal = location.pathname === '/atypica/'
const deskHost = researchPortal ? 'http://139.155.152.223:8096' : ''
const navUrl = (id) => (id === 'knowledge' ? (researchPortal ? '/atypica/' : '/industry-admin.html') : deskHost + '/operations#' + id)
const adminPage = researchPortal || location.pathname === '/industry-admin.html'
const shell = document.querySelector('#shell')
shell.innerHTML = `
  <button class="shade" aria-label="关闭导航" tabindex="-1"></button>
  <aside id="rail" aria-label="管理导航">
    <a class="brand" href="/operations"><svg viewBox="0 0 44 44" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M5 18L22 7L39 18L22 29ZM5 25L22 14L39 25L22 36Z"/><path d="M5 11L22 22L39 11M5 32L22 21L39 32"/></svg>绒序 <span>组织者台</span></a>
    <nav>${pages.map(([group, ...items]) => `<small>${group}</small>${items.map(([id, name]) => `<a href="${navUrl(id)}" data-page="${id}">${icon(id)}${name}<b hidden></b></a>`).join('')}`).join('')}</nav>
    <div class="bottom"><i></i>演示产区 <span>管理端</span></div>
  </aside>
  <header><button class="menu" aria-controls="rail" aria-expanded="false" aria-label="打开导航">${icon('menu')}</button><span class="crumb">组织者台 ${icon('next')}</span><strong id="crumb"></strong>
  <div class="links">
  <a hidden id="erp" target="_blank" rel="noopener">样厂 ERP ${icon('out')}</a>
  <a hidden id="room" target="_blank" rel="noopener">顾客试衣间 ${icon('out')}</a>
  <a href="/">商户台 ${icon('out')}</a></div></header>`
function openNav(open) {
  document.body.classList.toggle('open', open)
  document.querySelector('.menu').setAttribute('aria-expanded', String(open))
  if (open) document.querySelector('[aria-current=page]').focus()
}
shell.querySelector('.menu').onclick = () => openNav(true)
shell.querySelector('.shade').onclick = () => openNav(false)
shell.querySelector('nav').onclick = () => openNav(false)
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && document.body.classList.contains('open')) {
    openNav(false)
    shell.querySelector('.menu').focus()
  }
})
function markPage(id) {
  for (const a of shell.querySelectorAll('[data-page]')) {
    if (a.dataset.page === id) a.setAttribute('aria-current', 'page')
    else a.removeAttribute('aria-current')
  }
  document.querySelector('#crumb').textContent = titles[id]
  document.title = titles[id] + ' · 绒序组织者台'
}
function external(sel, url) {
  const el = document.querySelector(sel)
  el.hidden = !url
  if (url) el.href = url
}
if (researchPortal) {
  for (const a of document.querySelectorAll('a[href="/operations"],a[href="/research"],#shell a[href="/"]')) {
    a.href = deskHost + a.getAttribute('href')
    a.rel = 'noopener noreferrer'
  }
}
if (adminPage) markPage('knowledge')
