"""只安装在比赛站。专家从 Desk 打开审核单；提交不代替款版封样。"""
import json
import frappe

assert frappe.local.site == "c01-ordos-7b29.lab.localhost"


def ensure(dt, key, **kw):
    if not frappe.db.exists(dt, key):
        frappe.get_doc(dict(doctype=dt, **kw)).insert()


name = "Ordos Review"
role = "Ordos Expert"
ensure("Role", role, role_name=role, desk_access=1)
frappe.get_doc("User", "review@ordos.example").add_roles(role)
fields = []
for field, label, kind in [
    ("ticket", "审核编号", "Data"),
    ("stage", "审核环节", "Data"),
    ("revision", "款版", "Data"),
    ("brief", "决策依据与待审内容", "Long Text"),
    ("opinion", "专家意见（退回必填）", "Small Text"),
]:
    fields.append(
        dict(
            fieldname=field,
            label=label,
            fieldtype=kind,
            in_list_view=int(kind == "Data"),
            reqd=int(field != "opinion"),
            set_only_once=int(field != "opinion"),
        )
    )
ensure(
    "DocType",
    name,
    name=name,
    module="Cashmere Hub",
    custom=1,
    track_changes=1,
    is_submittable=1,
    autoname="field:ticket",
    fields=fields,
    permissions=[
        dict(role="Manufacturing User", read=1, create=1, write=1),
        dict(role=role, read=1, write=1, submit=1),
        dict(role="System Manager", read=1, write=1, create=1, submit=1),
    ],
)
for state in ("待专家审核", "专家通过", "退回修改"):
    ensure("Workflow State", state, workflow_state_name=state)
for action in ("审核通过", "退回修改"):
    ensure("Workflow Action Master", action, workflow_action_name=action)
ensure(
    "Workflow",
    "绒序专家审核",
    workflow_name="绒序专家审核",
    document_type=name,
    is_active=1,
    send_email_alert=0,
    workflow_state_field="workflow_state",
    states=[
        dict(state=s, doc_status=d, allow_edit=role)
        for s, d in [("待专家审核", "0"), ("专家通过", "1"), ("退回修改", "0")]
    ],
    transitions=[
        dict(
            state="待专家审核",
            action=a,
            next_state=n,
            allowed=role,
            allow_self_approval=0,
            condition=c,
        )
        for a, n, c in [
            ("审核通过", "专家通过", "doc.opinion"),
            ("退回修改", "退回修改", "doc.opinion"),
        ]
    ],
)
frappe.db.commit()
print("Ordos Review ready")
from cashmere_hub.reviews import route

for rev in frappe.get_all(
    "Ordos Review", filters={"workflow_state": "待专家审核"}, pluck="name"
):
    route(frappe.get_doc("Ordos Review", rev))
# The native workflow remains the only writer of the decision.
script = r"""
frappe.ui.form.on('Ordos Review', {
 refresh(frm) {
   if(frm.is_new()) return;
   const pending=frm.doc.workflow_state==='待专家审核';
   const field=frm.fields_dict.brief.$wrapper;
   field.find('.ordos-evidence').remove();
   const box=$('<div class="ordos-evidence"></div>').prependTo(field);
   // 只认结构化制作单号。域名来自本站部署配置，不能由送审人填写。
   const linked=/^RV-([a-f0-9]{12})-([1-9]\d{0,8})-([SVP])$/.exec(frm.doc.name);
   const desk=__CONTENT_DESK__;
   if(linked && {S:'脚本',V:'成片',P:'工艺'}[linked[3]]===frm.doc.stage){
     const target=desk+'/?review='+encodeURIComponent(frm.doc.name);
     $('<a class="btn btn-default btn-sm mb-2" target="_blank" rel="noopener noreferrer"></a>')
       .attr('href',target).text('查看第 '+linked[2]+' 版送审稿 ↗').appendTo(box);
     const url=desk+'/draft/'+linked[1]+'/'+linked[2];
     const lines=(frm.doc.brief||'').split(/\r?\n/);
     if(frappe.user.has_role('Ordos Expert') && lines.some(s=>/^[a-f0-9]{64}$/.test(s)) && !desk.startsWith('http://127.0.0.1:')){
       const api='/api/method/cashmere_hub.review_media.preview?ticket='+encodeURIComponent(frm.doc.name);
       $('<p class="text-muted small"></p>').text('第 '+linked[2]+' 版 · 专家内部审阅').appendTo(box);
       $('<video controls playsinline preload="metadata" style="display:block;max-height:460px;max-width:100%"></video>')
         .on('error',function(){
           $(this).replaceWith($('<p class="text-muted small"></p>').text('本单暂无已核验的私有视频。请查看送审稿或联系制作人。'));
         }).attr('src',api).appendTo(box);
     }else if(desk.startsWith('http://127.0.0.1:') && lines.includes(url)){
       $('<video controls playsinline preload="metadata" style="display:block;max-height:390px;max-width:100%"></video>').attr('src',url).appendTo(box);
     }
   }
   // 送审单里一句一段：S1　原句，下一行是〔素材编号〕和这条素材写了什么。排成表给专家逐句对。
   const lines=[...(frm.doc.brief||'').matchAll(/^(S\d+)　(.*)\n　　〔([^〕\n]*)〕(.*)$/mg)];
   if(lines.length){
     const table=$('<table class="table table-bordered" style="font-size:13px"><thead><tr><th style="width:3.5em">句</th><th>口播原句</th><th style="width:8em">素材编号</th><th>这条素材写了什么</th></tr></thead><tbody></tbody></table>').appendTo(box);
     for(const [,n,text,ids,fact] of lines){
       const weak=ids==='过渡'||ids==='原片选段'||fact.includes('演示占位');
       $('<tr>').css('background',weak?'#fff6e0':'').append($('<td>').text(n),$('<td>').text(text),$('<td>').text(ids),$('<td>').text(fact)).appendTo(table.find('tbody'));
     }
     $('<p class="text-muted small">逐句核对：左边的说法要能在右边的素材里找到。浅黄色是过渡句、他人原片或演示占位，重点看。</p>').appendTo(box);
   }
   if(frm.doc.stage==='工艺') frm.add_custom_button('查看款版',()=>frappe.set_route('Form','Cashmere Revision',frm.doc.revision));
   if(!pending||!frappe.user.has_role('Ordos Expert')||frm.doc.owner===frappe.session.user)return;
   frm.set_intro('填写意见后选择通过或退回。退回时请注明需要补拍或核对的内容。','blue');
   for(const action of ['审核通过','退回修改']){
     frm.add_custom_button(action,()=>{
       const opinion=(frm.doc.opinion||'').trim();
       if(!opinion)return frappe.msgprint('请先填写专家意见');
       frappe.confirm('确认'+action+'本版？', async()=>{
         if(frm.is_dirty())await frm.save();
         await frappe.xcall('frappe.model.workflow.apply_workflow',{doc:frm.doc,action});
         await frm.reload_doc();
       })
     })
   }
 }
})
"""
script = script.replace("__CONTENT_DESK__",json.dumps((frappe.conf.get("ordos_desk_url") or "http://127.0.0.1:18766").rstrip("/")))
title = "绒序专家审阅"
if frappe.db.exists("Client Script", title):
    cs = frappe.get_doc("Client Script", title)
    cs.script = script
    cs.save()
else:
    frappe.get_doc(
        dict(
            doctype="Client Script",
            name=title,
            dt=name,
            view="Form",
            enabled=1,
            script=script,
        )
    ).insert()
frappe.db.commit()
