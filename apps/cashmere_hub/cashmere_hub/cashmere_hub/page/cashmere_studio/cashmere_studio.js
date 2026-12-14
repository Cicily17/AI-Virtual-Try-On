frappe.pages['cashmere-studio'].on_page_load = wrapper => {
 const page=frappe.ui.make_app_page({parent:wrapper,title:'羊绒工艺台',single_column:true})
 const root=$('<div style="padding:24px 0">').appendTo(page.main)
 const link=(el,label,dt,name)=>$('<button class="btn btn-default mr-2 mb-2">').text(label).appendTo(el).click(()=>frappe.set_route(name?'Form':'List',dt,name||{}))
 wrapper.refreshStudio=async()=>{
  const data=await frappe.xcall('cashmere_hub.studio.routes')
  root.empty()
  $('<h3>').text(data.revision+'　·　衣长 '+data.length+' mm　/　'+(data.sealed?'已封样':'未封样')).appendTo(root)
  link(root,'版次与封样','Cashmere Revision',data.revision)
  link(root,'生产工单','Work Order')
  link(root,'工序任务','Job Card')
  if(frappe.model.can_read('Ordos Review'))link(root,'专家审核','Ordos Review')
  $('<h4 class="mt-5">').text('生效物料清单　/　分码用纱与工序').appendTo(root)
  for(const r of data.rows){
   const row=$('<div class="border-bottom py-4">').appendTo(root)
   link(row,r.item,'BOM',r.bom)
   $('<span>').text(r.yarn.map(y=>y.code+'　'+y.qty+' '+y.unit+' / 件').join('、')).appendTo(row)
   row.append('<br>')
   for(const s of r.steps)link(row,s.name+' · '+s.minutes+' 分/件 × '+s.capacity+' 工位','Workstation',s.station)
  }
  if(!data.rows.length)root.append('当前无可读的生效 BOM')
 }
 page.set_primary_action('刷新',wrapper.refreshStudio)
}
frappe.pages['cashmere-studio'].on_page_show=wrapper=>wrapper.refreshStudio()
