"""开演前自检：python -m services.preflight。只读；加 --clean 才清理失去本地记录的回归测试审核单。"""
import re, shutil, socket, sqlite3, subprocess, sys, os
from pathlib import Path
from . import erp

ROOT = erp.ROOT
failed = []


def check(name, ok, fix="", need=True):
    print(("  通过  " if ok else "  缺失  " if need else "  提醒  ") + name + ("" if ok or not fix else "　→ " + fix))
    if need and not ok:
        failed.append(name)
    return ok


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def episodes():
    """正式数据和回归数据里所有制作编号。"""
    found = set()
    for folder in ("var/store", "var/review-qa"):
        path = ROOT / folder / "shop.db"
        if path.exists():
            with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as c:
                try:
                    found |= {r[0] for r in c.execute("select id from episodes")}
                except sqlite3.OperationalError:
                    pass
    return found


def clean(names):
    source = f"""import frappe
frappe.init({erp.SITE!r})
frappe.connect()
frappe.set_user("Administrator")
try:
    for name in {names!r}:
        doc = frappe.get_doc("Ordos Review", name)
        assert (doc.brief or "").startswith({erp.QA!r}), name
        for todo in frappe.get_all("ToDo", filters={{"reference_type": "Ordos Review", "reference_name": name}}, pluck="name"):
            frappe.delete_doc("ToDo", todo, force=1)
        if doc.docstatus == 1:
            doc.cancel()
        frappe.delete_doc("Ordos Review", name, force=1)
        print("  已清理", name)
    frappe.db.commit()
finally:
    frappe.db.rollback()
    frappe.destroy()
"""
    subprocess.run(
        ["docker", "exec", "-i", "-w", erp.BENCH + "/sites", "erpnext-lab-erp-1", erp.BENCH + "/env/bin/python", "-"],
        input=source,
        text=True,
        check=True,
        timeout=120,
    )


def main():
    sys.stdout.reconfigure(line_buffering=True)
    print("一　本机工具")
    for tool, why in [("docker", "ERP"), ("node", "页面回归"), ("ffmpeg", "小样合成"), ("ffprobe", "小样合成"), ("say", "本机配音"), ("textutil", "Word 简报")]:
        check(f"{tool}（{why}）", shutil.which(tool))
    check("项目虚拟环境", (ROOT / "demo/garment-cad-mcp/.venv/bin/python").is_file(), "按 README 重建 demo/garment-cad-mcp/.venv")
    check("配音合成环境", Path(os.getenv("ORDOS_COMPOSE_PY", ROOT / "var/voice-env/bin/python")).is_file(), "缺了就做不了小样；可用 ORDOS_COMPOSE_PY 指向别处")
    check("配音技能包", Path(os.getenv("ORDOS_VOICE_ZIP", Path.home() / "Desktop/技能包/digital-human-voiceover.zip")).is_file(), "可用 ORDOS_VOICE_ZIP 指向压缩包")
    check("故事片字体", all((ROOT / "var/fonts" / f).is_file() for f in ("NotoSansSC-Bold.otf", "NotoSerifSC-Bold.otf")), "从 notofonts/noto-cjk 的 SubsetOTF/SC 下载到 var/fonts；没有就用系统字体", need=False)
    check("Xmax 网页 SDK", (ROOT / "demo/xmax/node_modules/@xmaxai/web-sdk/dist/browser").is_dir(), "在 demo/xmax 里 npm install")
    check("Chrome（页面回归用）", Path("/Applications/Google Chrome.app").exists(), need=False)
    print("二　相邻工程与数据")
    check("../erpnext-lab", (ROOT.parent / "erpnext-lab/lab.sh").is_file())
    check("../viral-video-watch", (ROOT.parent / "viral-video-watch/scripts/wb.py").is_file())
    check("媒体比赛库", (ROOT / "var/research/workbench.db").is_file(), "没有就只剩历史素材线索", need=False)
    print("三　服务")
    check("试衣间 18765", listening(int(os.getenv("ORDOS_PORT", "18765"))), "./services/start.sh", need=False)
    check("组织者台与商户台 18766", listening(int(os.getenv("ORDOS_DESK_PORT", "18766"))), "./services/start.sh", need=False)
    check("Mira 4970", listening(4970), "需要 AI 问答时再开", need=False)
    print("四　ERP")
    try:
        rev = erp.call("revision", revision=erp.CFG["revision"], today=erp.asof())
        check(f"{rev['revision']} 可读，基准日 {rev['as_of']}", True)
        print("        " + rev["next"])
        # 演示单据的日期要跟着当天走：在途纱过了到货日，试算会一直提示逾期。
        late = [x for x in erp.plan(None, (), erp.need_by())["review"] if "逾期" in x]
        check("演示日期已拨到当天", not late, "python3 scenarios/cashmere_factory/run.py --roll", need=False)
        tickets = erp.call("tickets", role="review")
    except Exception as exc:
        check("ERP 连接", False, "../erpnext-lab/lab.sh up；详情：" + str(exc)[:160])
        tickets = None
    if tickets is not None:
        local = episodes()
        # 只核对商户台送审的单（RV-<12 位制作编号>-…，同 production.TICKET）。
        # ERP 工艺台按款版发起的工艺审核（RV-C01-V2-1-P）本来就没有本机制作记录。
        own = [t for t in tickets if re.fullmatch(r"RV-[a-f0-9]{12}-\d+-[SVP]", t["ticket"])]
        lost = [t for t in own if t["ticket"].split("-")[1] not in local]
        stale = [t["ticket"] for t in lost if t["test"]]
        real = [t["ticket"] for t in lost if not t["test"]]
        waiting = [t["ticket"] for t in tickets if t["state"] == "待专家审核" and not t["test"]]
        print(
            f"        审核单 {len(tickets)} 张，其中回归测试 {sum(t['test'] for t in tickets)} 张，正式待审 {len(waiting)} 张"
            + (f"，工艺台发起 {len(tickets) - len(own)} 张" if len(own) < len(tickets) else "")
        )
        check("正式审核单都能对上本地制作记录", not real, "本地找不到：" + "、".join(real))
        if stale and "--clean" in sys.argv:
            clean(stale)
        else:
            check("没有失去本地记录的回归测试审核单", not stale, "加 --clean 清理：" + "、".join(stale), need=False)
    print("自检未通过：" + "、".join(failed) if failed else "自检通过")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
