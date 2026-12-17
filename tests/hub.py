"""暖城多味（企业展示 + 贡献者社区）的服务端回归：公开提交先待审、联系方式不外露、需求从征集到发布成果、口令和来源检查。
数据放临时目录，不碰 var/hub。"""
import os
import tempfile
import base64
from starlette.testclient import TestClient

os.environ["ORDOS_HUB_DATA"] = tempfile.mkdtemp()
os.environ.pop("ORDOS_HUB_PASSWORD", None)
from services import hub  # noqa: E402  必须先指定隔离目录

c = TestClient(hub.app, base_url="http://127.0.0.1")
H = {"origin": "http://127.0.0.1"}
ME = dict(person="王经理", phone="13800000000", wechat="wx-test")


def site():
    return c.get("/api/site").json()


def post(path, body, ok=200):
    r = c.post(path, json=body, headers=H)
    assert r.status_code == ok, (path, r.status_code, r.text)
    return r.json()


def act(**body):
    return post("/api/admin/act", body)["data"]


# 页面和初始数据：帕阑蒂和 AI 试衣间是真的，不带示例标；其余带示例标
for path in ("/", "/community", "/admin", "/img/work-tryon.jpg"):
    assert c.get(path).status_code == 200, path
s = site()
real = {o["id"]: o for o in s["orgs"]}
assert real["palandi"]["sample"] == 0 and real["qingchuan"]["sample"] == 1
assert any(w["id"] == "w-tryon" and w["link"] == "https://tryon.palandiyr.com" and not w["sample"] for w in s["works"])
assert "contact" not in str(s), "公开数据里不能有联系方式"
assert [(t["id"], t["person_id"]) for t in s["tools"]] == [("content-factory", "rongxu")]

# 模拟上一个版本的库，升级时保留原有项目，后续请求不能覆盖运营的编辑。
with hub.db() as db:
    db.execute("drop table tools")
    db.execute("pragma user_version=0")
    db.execute("update people set city='保留原值' where id='rongxu'")
assert site()["tools"][0]["id"] == "content-factory"
assert next(p for p in site()["people"] if p["id"] == "rongxu")["city"] == "保留原值"
act(do="review_tool", id="content-factory", status="已下线")
assert not site()["tools"]
act(do="review_tool", id="content-factory", status="已发布", fields={"summary": "保留运营修改"})
assert site()["tools"][0]["summary"] == "保留运营修改"

# 别的网站来的提交一律拒绝
assert c.post("/api/apply/org", json={}, headers={"origin": "http://evil.example"}).status_code == 403
assert c.post("/api/apply/nothing", json={"a": 1}, headers=H).status_code == 404
# 缺字段、手机号不对
assert post("/api/apply/org", dict(name="测试羊绒厂", industry="羊绒纺织", **ME), 400)["error"] == "请填写介绍"
assert post("/api/apply/org", dict(name="测试羊绒厂", industry="羊绒纺织", intro="做围巾", person="王", phone="abc"), 400)["error"] == "手机号格式不对"
# 机器人填了隐藏字段：表面成功，实际不存
post("/api/apply/org", dict(name="机器人厂", industry="其他", intro="x", website="http://spam", **ME))

# 企业入驻：先待审，公开页看不到；运营通过后才公开，联系方式仍只在后台
oid = post("/api/apply/org", dict(name="测试羊绒厂", industry="羊绒纺织", intro="源头工厂，做围巾", tags="围巾, AI 试穿", **ME))["id"]
assert oid not in [o["id"] for o in site()["orgs"]]
everything = c.get("/api/admin/all").json()
assert not any(o["name"] == "机器人厂" for o in everything["orgs"])
mine = next(o for o in everything["orgs"] if o["id"] == oid)
assert mine["status"] == "待审" and mine["contact"]["phone"] == ME["phone"] and mine["tags"] == ["围巾", "AI 试穿"]
act(do="org_status", id=oid, status="已入驻")
pub = next(o for o in site()["orgs"] if o["id"] == oid)
assert "contact" not in pub

# 贡献者申请 → 认证
pid = post("/api/apply/person", dict(name="测试工作室", role="内容创作者", skills="口播，剪辑", intro="拍短视频", **ME))["id"]
assert pid not in [p["id"] for p in site()["people"]]

# 公开投稿不能指定署名或绕过审核，联系方式与原始署名不公开。
submission = dict(title="口播分镜助手", author="待核实的投稿人", summary="把脚本拆成镜头", tags="拍摄，口播",
                  link="https://example.com/tool", person_id="rongxu", status="已发布", **ME)
post("/api/apply/tool", dict(submission, link="javascript:void(0)"), 400)
tid = post("/api/apply/tool", submission)["id"]
pending = next(t for t in hub.everything()["tools"] if t["id"] == tid)
assert pending["status"] == "待审" and not pending["person_id"] and pending["contact"]["phone"] == ME["phone"]
assert tid not in str(site())
publish = dict(do="review_tool", id=tid, status="已发布")
for unverified in ("", pid, "p-video"):
    post("/api/admin/act", dict(publish, fields=dict(person_id=unverified)), 400)
act(do="review_tool", id=tid, status="退回")
assert tid not in str(site())
act(do="person_status", id=pid, status="已认证")
assert pid in [p["id"] for p in site()["people"]]
post("/api/admin/act", dict(publish, fields=dict(person_id=pid, link="data:text/html,hello")), 400)
act(**publish, fields=dict(person_id=pid))
tool = next(t for t in site()["tools"] if t["id"] == tid)
assert tool["person_id"] == pid and tool["tags"] == ["拍摄", "口播"]
assert "author" not in tool and "contact" not in tool and ME["phone"] not in str(site())
act(do="person_status", id=pid, status="退回")
act(do="person_status", id=pid, status="已认证")
assert tid not in str(site()), "重新认证不能自动恢复已下线的工具"
act(**publish)

# 企业提需求：待审，审核时运营补交付标准、关联入驻企业，再发布
nid = post("/api/apply/need", dict(org_name="测试羊绒厂", title="围巾口播 10 条", kind="视频运营包", background="新品上市", **ME))["id"]
assert nid not in [n["id"] for n in site()["needs"]]
act(do="save", table="needs", id=nid, fields=dict(org_id=oid, deliver="10 条竖屏成片，每句有出处"))
# 没有选定贡献者不能直接跳到实施中
assert post("/api/admin/act", dict(do="need_status", id=nid, status="实施中"), 400)["error"] == "先选定贡献者"
act(do="need_status", id=nid, status="征集中")
n = next(n for n in site()["needs"] if n["id"] == nid)
assert n["org_name"] == "测试羊绒厂" and n["deliver"].startswith("10 条") and n["bids"] == 0

# 报名接单：只有征集中的需求能报；报名人数公开，报名人是谁不公开
bid1 = post("/api/apply/bid", dict(need_id=nid, name="测试工作室", message="两周拍完", quote="1 万", days="2 周", **ME))["id"]
bid2 = post("/api/apply/bid", dict(need_id=nid, name="路人甲", message="我也行", **ME))["id"]
assert post("/api/apply/bid", dict(need_id="n-erp", name="x", message="x", **ME), 400)["error"] == "这个需求现在不在征集中"
assert next(n for n in site()["needs"] if n["id"] == nid)["bids"] == 2
assert "路人甲" not in str(site())

# 选定一位：需求进入对接中，另一份标为未选中；没认证过的报名人会建一个待审档案
data = act(do="choose", id=bid2)
need = next(x for x in data["needs"] if x["id"] == nid)
assert need["status"] == "对接中"
stranger = next(p for p in data["people"] if p["id"] == need["person_id"])
assert stranger["name"] == "路人甲" and stranger["status"] == "待审"
assert {b["id"]: b["status"] for b in data["bids"]}[bid1] == "未选中"
assert post("/api/admin/act", dict(do="choose", id=bid1), 400)["error"] == "这个需求已经不在征集中"
# 改派给认证过的贡献者
act(do="assign", id=nid, person_id=pid)
assert post("/api/admin/act", dict(do="assign", id=nid, person_id=stranger["id"]), 400)["error"] == "只能指派已认证的贡献者"

# 推进到完成，未完成前不能发布成果
for step in ("实施中", "待验收"):
    act(do="need_status", id=nid, status=step)
assert post("/api/admin/act", dict(do="publish", id=nid), 400)["error"] == "需求验收完成后才能发布成果"
act(do="need_status", id=nid, status="已完成")
r = post("/api/admin/act", dict(do="publish", id=nid, link="https://example.com/demo"))
wid = r["id"]
work = next(w for w in site()["works"] if w["id"] == wid)
assert work["org_id"] == oid and work["person_id"] == pid and work["need_id"] == nid and work["state"] == "已上线"
assert post("/api/admin/act", dict(do="publish", id=nid), 400)["error"] == "这个需求的成果已经发布过"
# 补要点（一行一条，带空格的词不拆开）和封面
act(do="save", table="works", id=wid, fields=dict(points="每句口播带出处\nAI 剪辑 一键出片", featured=True))
work = next(w for w in site()["works"] if w["id"] == wid)
assert work["points"] == ["每句口播带出处", "AI 剪辑 一键出片"] and work["featured"] == 1
png = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 32).decode()
post("/api/admin/upload", dict(kind="work", id=wid, data=png))
cover = next(w for w in site()["works"] if w["id"] == wid)["cover"]
assert cover.startswith("/media/work-") and c.get(cover).status_code == 200
assert post("/api/admin/upload", dict(kind="work", id=wid, data="data:text/plain;base64,aGk="), 400)
# 下线成果：公开页不再出现
act(do="save", table="works", id=wid, fields=dict(published=False))
assert wid not in [w["id"] for w in site()["works"]]

# 企业直接邀请贡献者：进后台待处理
iid = post("/api/apply/invite", dict(person_id=pid, org_name="测试羊绒厂", message="想做数字人", **ME))["id"]
assert post("/api/apply/invite", dict(person_id=stranger["id"], org_name="x", message="x", **ME), 400)["error"] == "找不到这位贡献者"
assert next(b for b in c.get("/api/admin/all").json()["bids"] if b["id"] == iid)["status"] == "待处理"
act(do="bid_status", id=iid, status="已联系")

# 运营直接发需求：不经待审，直接征集中
data = act(do="create", table="needs", fields=dict(title="运营直发", org_id="palandi", kind="品牌数字人", background="品牌想要数字人"))
assert next(n for n in data["needs"] if n["title"] == "运营直发")["status"] == "征集中"
assert post("/api/admin/act", dict(do="create", table="needs", fields=dict(title="没企业", kind="品牌数字人")), 400)["error"] == "请选择入驻企业或填写企业名称"

# 清掉示例：示例企业、贡献者、需求、成果都没了，真实的和刚建的都在
act(do="clear_samples")
s = site()
assert not any(x["sample"] for k in ("orgs", "people", "needs", "works") for x in s[k])
assert {"palandi", oid} <= {o["id"] for o in s["orgs"]} and "rongxu" in {p["id"] for p in s["people"]}
assert "w-tryon" in {w["id"] for w in s["works"]}
assert {"content-factory", tid} == {t["id"] for t in s["tools"]}

# 设了口令：后台和后台接口要口令，公开页不要
os.environ["ORDOS_HUB_PASSWORD"] = "pw-test"
try:
    assert c.get("/admin").status_code == 401 and c.get("/api/admin/all").status_code == 401
    assert c.get("/admin", auth=("x", "pw-test")).status_code == 200
    assert c.get("/").status_code == 200 and c.get("/api/site").status_code == 200
finally:
    os.environ.pop("ORDOS_HUB_PASSWORD")
print("hub ok")
