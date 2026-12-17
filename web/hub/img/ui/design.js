// The query makes a design shareable. Without it the site opens in its default style.
const pairArt='img/pair-concept.webp'
const themes = {cloud:'云上暖城',night:'星河智造',field:'旷野来信'}
const design = () => document.documentElement.dataset.design
const iconPaths = {
 arrow:'M4 12h16m-7-7 7 7-7 7', jump:'M5 19 19 5M6 5h13v13',
 down:'m6 9 6 6 6-6', search:'M17 10a7 7 0 1 1-14 0 7 7 0 0 1 14 0Zm-2 5 6 6',
 spark:'M10 3C9 10 8 11 2 12c6 1 7 2 8 9 1-7 2-8 8-9-6-1-7-2-8-9Zm9-2v6m-3-3h6M19 16v4m-2-2h4',
 layers:'m2 8 10-5 10 5-10 5zm0 4 10 5 10-5M2 16l10 5 10-5',
 box:'M3 7 12 2l9 5v10l-9 5-9-5zM3 7l9 5 9-5m-9 5v10',
 home:'M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z',
 needs:'M8 4H4v18h16V4h-4M8 2h8v4H8zm0 9h8m-8 5h5',
 bids:'M4 8h16v13H4zm4 0V4h8v4m-12 5q8 4 16 0m-8 0v3',
 orgs:'M2 21h20M4 21V3h10v18m0-12h6v12M8 7h2m-2 4h2m-2 4h2',
 people:'M15 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2M12 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM16 4a4 4 0 0 1 0 7m1 4q5 0 5 6',
 tools:'M4 4h6v6H4zM4 14h6v6H4zM14 14h6v6h-6zM17 3v8m-4-4h8',
 models:'m12 2 9 5-9 5-9-5zm-9 10 9 5 9-5m-18 5 9 5 9-5',
 copy:'M8 8h12v13H8zM16 5V3H4v13h1',
 works:'M3 12h18v9H3zM8 12V7h8v5m-6-5V3h4v4',
 check:'m5 12 5 5 10-10', lock:'M5 10h14v11H5zm3 0V7a4 4 0 0 1 8 0v3m-4 5v2',
 pin:'M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 1 1 16 0Zm-5 0a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z'
}
const icon = name => '<svg aria-hidden="true" class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="'+iconPaths[name]+'"/></svg>'
const designLink = path => path+'?design='+design()
function setDesign(name){
 document.documentElement.dataset.design=Object.hasOwn(themes,name)?name:'cloud'
 for(const el of document.querySelectorAll('[data-switcher]')){
  el.innerHTML='<button type="button" class="theme-toggle" title="切换设计版面" aria-label="切换设计版面，当前'+themes[design()]+'" aria-expanded="false">'+icon('layers')+'<span>'+themes[design()]+'</span>'+icon('down')+'</button>'+
   '<div class="theme-menu" hidden>'+Object.entries(themes).map(([key,label],i)=>
    '<button type="button" data-theme="'+key+'" aria-pressed="'+(key===design())+'"><i></i>'+String.fromCharCode(65+i)+'　'+label+(key===design()?icon('check'):'')+'</button>').join('')+'</div>'
 }
 for(const a of document.querySelectorAll('[data-page]')) a.href=designLink(a.dataset.page)
}
function closeThemes(){
 document.querySelectorAll('.theme-menu').forEach(m=>{m.hidden=true;m.previousElementSibling.setAttribute('aria-expanded','false')})
}
document.addEventListener('click',e=>{
 const toggle=e.target.closest('.theme-toggle'), option=e.target.closest('[data-theme]')
 const show=toggle?.nextElementSibling.hidden
 closeThemes()
 if(show){toggle.nextElementSibling.hidden=false;toggle.setAttribute('aria-expanded','true')}
 if(option){
  const url=new URL(location.href)
  url.searchParams.set('design',option.dataset.theme)
  history.replaceState(null,'',url)
  const host=option.closest('[data-switcher]')
  setDesign(option.dataset.theme)
  host.querySelector('button').focus({preventScroll:true})
  document.dispatchEvent(new Event('designchange'))
 }
})
document.addEventListener('keydown',e=>{
 if(e.key==='Escape' && document.querySelector('.theme-menu:not([hidden])')){
  e.stopImmediatePropagation()
  document.querySelector('.theme-toggle[aria-expanded="true"]').focus()
  closeThemes()
 }
})
setDesign(new URLSearchParams(location.search).get('design'))
document.addEventListener('DOMContentLoaded',()=>setDesign(design()))
