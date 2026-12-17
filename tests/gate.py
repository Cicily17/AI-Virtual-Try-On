"""对外开放时的口令：内容工作台不要口令，组织者台的页面和接口都要。"""
import base64, os, tempfile

os.environ.setdefault("ORDOS_DATA", tempfile.mkdtemp())
os.environ["ORDOS_DESK_PASSWORD"] = "回归口令"
from services import desk
from starlette.testclient import TestClient

c = TestClient(desk.app, base_url="http://127.0.0.1", headers={"origin": "http://127.0.0.1"})
assert c.get("/").status_code == 200
assert c.post("/api/history", json={}).status_code == 200
# 没有商户代号查不到没归属的询单。
assert "请先入驻" in c.post("/api/mine", json={}).text
for key in ("overview", "approve", "reject", "flow", "report", "plan", "craft", "assign", "accept", "done", "allot",
            "reviews", "studio", "listings", "list_parse", "list_add", "list_image", "list_mark", "list_off", "以后新加的"):
    assert c.post("/api/" + key, json={"id": "x"}).status_code == 401, key
assert c.get("/operations").status_code == 401
# 商品图试衣间本来就公开，制作页选商品也要用。
assert c.get("/listing/x.jpg").status_code == c.get("/film/x/film.json").status_code == 404
word = base64.b64encode("任意:回归口令".encode()).decode()
assert c.get("/operations", headers={"authorization": "Basic " + word}).status_code == 200
# 定了不要口令（ORDOS_DESK_OPEN=1）：页面能开，手机号打码，也不能拿号码去搜。
from services import operations, store

with store.db() as db:
    db.execute("insert into leads(id,kind,summary,status,phone) values(?,?,?,?,?)", ("f" * 32, "优惠", "口令回归", "待跟进", "13812345678"))
assert operations.leads(dict(query="口令回归"))["items"][0]["phone"] == "13812345678" and operations.leads(dict(query="13812345"))["n"] == 1
os.environ.pop("ORDOS_DESK_PASSWORD")
os.environ["ORDOS_DESK_OPEN"] = "1"
assert c.get("/operations").status_code == 200
assert operations.leads(dict(query="口令回归"))["items"][0]["phone"] == "138****5678" and operations.leads(dict(query="13812345"))["n"] == 0
assert all("12345678" not in (x["phone"] or "") for x in store.leads(contact=True))
with store.db() as db:
    db.execute("delete from leads where id=?", ("f" * 32,))
print("内容工作台免口令、组织者台要口令，去掉口令时手机号打码 OK")
