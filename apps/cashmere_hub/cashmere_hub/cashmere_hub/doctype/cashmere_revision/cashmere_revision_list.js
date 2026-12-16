// 版次列表：每行的状态色块是工艺状态（六关折成一句），「当前负责」一栏和左侧筛选按岗位找自己的活。
frappe.listview_settings['Cashmere Revision'] = {
  add_fields: ['craft_status', 'craft_owner', 'docstatus'],
  has_indicator_for_draft: 1,
  get_indicator(doc) {
    const s = doc.craft_status || (doc.docstatus === 1 ? '已封样' : '待核对')
    const color = {已封样: 'green', 待专家审核: 'blue', 退回修改: 'red', 打样不合格: 'red', 图纸有变动: 'red', 已作废: 'gray', 待核对: 'gray'}[s] || 'orange'
    return [s, color, 'craft_status,=,' + s]
  },
  onload(list) {
    list.page.add_inner_button('重新核对状态', async () => {
      frappe.dom.freeze('逐个版次核对本机制版工程…')
      try {
        await frappe.xcall('cashmere_hub.craft.refresh_all')
      } finally {
        frappe.dom.unfreeze()
      }
      list.refresh()
    })
  },
}
