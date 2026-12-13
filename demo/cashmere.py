"""只读比赛场景，既不访问真实账号，也不向 ERP 写入。"""
import json, sys, tempfile
from pathlib import Path
from contextlib import closing
from knit import plan

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root.parents[1] / "viral-video-watch/scripts"))
from workbench import db, judge

sample = json.loads((root / "cashmere.json").read_text())

def topics():
    now = sample["asof"]
    with tempfile.TemporaryDirectory() as tmp, closing(db.connect(tmp)) as c:
        c.execute("INSERT INTO niches(id,name,created_at) VALUES(1,'羊绒',?)",(now,))
        for i,(account,angle,product,total) in enumerate(sample["videos"],1):
            c.execute("INSERT INTO videos(vid,account_id,account_name,published_at,first_seen_at) VALUES(?,?,?,'2026-12-11T09:00:00+08:00',?)",(i,account,account,now))
            c.execute("INSERT INTO niche_videos(niche_id,vid,added_at) VALUES(1,?,?)",(i,now))
            c.execute("INSERT INTO labels(niche_id,vid,relevant,selling,product,angle,created_at) VALUES(1,?,'是','是',?,?,?)",(i,product,angle,now))
            if total is not None:
                c.execute("INSERT INTO snapshots(vid,taken_at,likes,comments,shares,favorites,total) VALUES(?,?,?,0,0,0,?)",(i,now,total,total))
        result = judge.compute(c,c.execute("SELECT * FROM niches").fetchone(),now)
        rows = result["videos"]
        result["videos"] = [v for v in rows if v["product"]=="圆领羊绒衫" and v["has_metrics"]]
        return [{"选题":r["name"],"账号":r["accounts_7d"],"复投":r["repeats_7d"],
                 "互动":r["engagement_7d"],"视频":[v["vid"] for v in result["videos"] if v["angle"]==r["name"]]}
                for r in judge.board_angles(result)]

def route(kind, channel):
    if kind in ("批发","商家定制"):
        return "询价草稿，需数量、尺码、交期" if kind=="批发" else "设计需求，需版师确认"
    if kind!="零售" or channel not in sample["platforms"]:
        return "入口不可用"
    return sample["platforms"][channel] or "尚未验证商品映射，保留款号，不发起交易"

def simulate(rfq, expedited=False):
    if rfq not in sample["inquiries"]:
        raise ValueError("未知询单")
    return {"模拟":True,"款版":sample["style"],"询单":rfq,**plan(sample["inquiries"][rfq],expedited)}

if __name__=="__main__":
    print(json.dumps(topics(), ensure_ascii=False))
