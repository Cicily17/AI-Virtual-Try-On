#!/usr/bin/env python3
"""羊绒工艺台端到端回归：改款 → 制版出图 → 用纱与工序 → 工艺审核 → 打样实测 → 封样。

    python3 tests/craft_e2e.py            （在仓库根目录运行）

- 自己起一个制版服务（services/cad.py，临时制版目录，端口 18797），不碰 var/cad 和 18765/18766/18767。
- ERP 部分在容器里一个进程跑完，finally 回滚，不留单。专家通过、版师封样只在这个回滚事务里模拟。
- 页面部分用 Playwright 在无头 Chrome 里加载版次单表单脚本 cashmere_revision.js 和列表脚本，喂 ERP 部分抓到的真实 detail() 数据。
- 跑完对比 Cashmere Revision、Item、BOM、Ordos Review、ToDo 的行数，停掉制版服务，删掉临时制版目录。

环境变量：CRAFT_E2E_DIR 工作目录（缺省新建临时目录，跑完删除）；CRAFT_E2E_PORT 制版服务端口（缺省 18797）；
CRAFT_E2E_KEEP=1 保留工作目录（日志、页面截图、数据）。「必测」有一条不过，退出码为 1；「观察」只报告。
"""
import base64
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = "c01-ordos-7b29.lab.localhost"
BENCH = "/home/frappe/frappe-bench"
CONTAINER = "erpnext-lab-erp-1"
PY = ROOT / "demo/garment-cad-mcp/.venv/bin/python"
PLAYWRIGHT = ROOT / "demo/xmax/node_modules/playwright-core/index.mjs"
FORM_JS = ROOT / "apps/cashmere_hub/cashmere_hub/cashmere_hub/doctype/cashmere_revision/cashmere_revision.js"
LIST_JS = ROOT / "apps/cashmere_hub/cashmere_hub/cashmere_hub/doctype/cashmere_revision/cashmere_revision_list.js"
COUNTED = ("Cashmere Revision", "Item", "BOM", "Ordos Review", "ToDo", "Comment", "Version", "Notification Log")
PROTECTED_PORTS = {18765, 18766, 18767}


# =====================================================================
# ERP 部分：整段源码送进容器，在一个进程里执行 erp_main，最后回滚。
# =====================================================================


def erp_main(cfg):
    import json
    import re
    import sys
    import traceback

    import frappe
    import requests

    D, P, E, S = (
        "designer@ordos.example",
        "planner@ordos.example",
        "review@ordos.example",
        "sales@ordos.example",
    )
    TITLES = ["改款", "制版出图", "用纱与工序", "工艺审核", "打样实测", "封样"]
    XSS = "<img src=x onerror=alert(1)>"

    def emit(kind, obj):
        sys.stdout.write(kind + "\t" + json.dumps(obj, ensure_ascii=False, default=str) + "\n")
        sys.stdout.flush()

    def host(cmd, **kw):
        emit("H", dict(cmd=cmd, **kw))
        line = sys.stdin.readline()
        return json.loads(line) if line.strip() else {}

    def rec(sid, title, ok, detail="", level="必测"):
        emit("R", dict(id=sid, title=title, ok=bool(ok), detail=str(detail)[:2500], level=level))
        return ok

    def text(exc):
        s = str(exc) or exc.__class__.__name__
        return re.sub(r"<[^>]+>", "", s).strip()

    def where(exc):
        """最里面两层业务代码的位置，方便定位。"""
        frames = [f for f in traceback.extract_tb(exc.__traceback__) if "cashmere_hub" in f.filename or "craft_e2e" in f.filename]
        return " ← ".join(f"{f.filename.split('/apps/')[-1]}:{f.lineno}" for f in frames[-2:][::-1])

    def fixture(name, data):
        emit("F", dict(name=name, data=data))

    def as_(user):
        frappe.set_user(user)

    def clear():
        frappe.local.message_log = []

    def attempt(sid, title, fn, level="必测"):
        """fn 返回 (是否通过, 说明)。抛异常算不通过。"""
        clear()
        try:
            ok, detail = fn()
        except Exception as exc:  # noqa: BLE001
            rec(sid, title, False, f"异常 {type(exc).__name__}：{text(exc)}（{where(exc)}）", level)
            clear()
            return None
        rec(sid, title, ok, detail, level)
        clear()
        return ok

    def refused(sid, title, user, frags, fn, *args, perm=False, level="必测", **kw):
        """期望被拒绝。frags 是报错里应出现的片段（任一即可）；perm=True 期望权限错误。
        调用前后用保存点隔开：意外成功时撤掉它在 ERP 里写的东西。"""
        as_(user)
        clear()
        frags = (frags,) if isinstance(frags, str) else tuple(frags or ())
        frappe.db.savepoint("e2e_probe")
        try:
            out = fn(*args, **kw)
        except Exception as exc:  # noqa: BLE001
            msg = text(exc)
            if not product_error(exc):
                rec(sid, title, False, f"没测成（前置步骤没成功或测试异常）：{type(exc).__name__} {msg}（{where(exc)}）", level)
                return None
            good = isinstance(exc, frappe.PermissionError) if perm else True
            good = good and (not frags or any(f in msg for f in frags))
            rec(sid, title, good, f"拒绝 {type(exc).__name__}：{msg}" + ("" if good else f"（期望含 {frags}；{where(exc)}）"), level)
            return msg
        else:
            rec(sid, title, False, f"没有拒绝，返回 {json.dumps(out, ensure_ascii=False, default=str)[:600]}", level)
            return None
        finally:
            frappe.db.rollback(save_point="e2e_probe")
            clear()

    def product_error(exc):
        """业务代码（frappe/erpnext/本应用）抛的拒绝；测试自己的 KeyError 之类不算。"""
        return isinstance(exc, (frappe.ValidationError, frappe.PermissionError)) or type(exc).__module__.startswith(("frappe", "erpnext", "cashmere_hub"))

    def guarded(sid, title, user, fn, judge, level="必测"):
        """被拒算通过；没被拒时由 judge(返回值) 判断。前后用保存点隔开。"""
        as_(user)
        clear()
        frappe.db.savepoint("e2e_probe")
        try:
            out = fn()
        except Exception as exc:  # noqa: BLE001
            if product_error(exc):
                rec(sid, title, True, f"拒绝 {type(exc).__name__}：{text(exc)}", level)
            else:
                rec(sid, title, False, f"没测成：{type(exc).__name__} {text(exc)}（{where(exc)}）", level)
        else:
            ok, detail = judge(out)
            rec(sid, title, ok, detail, level)
        finally:
            frappe.db.rollback(save_point="e2e_probe")
            clear()

    def gate(d, key):
        return next(g for g in d["gates"] if g["key"] == key)

    def short(g):
        return f"{g['title']}：{g['state']}；why={g['why']}；todo={g['todo']}；lines={g['lines']}"

    def cadapi(action, rev, spec, **extra):
        """绕过 ERP 直接调本机制版服务（模拟版师助理经 MCP 或别处改图）。"""
        body = dict(action=action, revision=rev, spec=spec, author="e2e 外部改图")
        body.update(extra)
        r = requests.post(cfg["url"], json=body, headers={"x-ordos-cad": cfg["token"]}, timeout=120)
        data = r.json()
        if r.status_code != 200:
            raise RuntimeError(f"制版服务 {r.status_code}：{data.get('error')}")
        return data

    def revdoc(name):
        return frappe.get_doc("Cashmere Revision", name)

    def status_is(sid, title, name, want, owner=None):
        """版次单上存的工艺状态（列表筛选和工作区计数用的快照）要跟着每一步变。"""

        def check():
            got, who = frappe.db.get_value("Cashmere Revision", name, ["craft_status", "craft_owner"])
            return got == want and (owner is None or who == owner), f"工艺状态 {got}，当前负责 {who}（期望 {want}{'，' + owner if owner else ''}）"

        attempt(sid, title, check)

    def checks_ok(checks):
        return bool(checks) and all(c["ok"] for c in checks)

    frappe.init(cfg["site"])
    frappe.connect()
    frappe.local.conf["ordos_cad_url"] = cfg["url"]
    frappe.local.conf["ordos_cad_token"] = cfg["token"]
    from frappe.model.workflow import apply_workflow

    from cashmere_hub import craft
    from cashmere_hub.bridge import execute

    st = {}
    try:
        # ---------------- 0 准备：确认连的是自己的制版服务，把 C01-V1 入档到临时制版目录 ----------------
        as_(D)

        def p01():
            now = craft.cad("state", revdoc("C01-V1"))
            return now.get("exists") is False, f"临时制版目录里还没有 C01-V1 工程：{now}"

        if not attempt("0.1", "连上临时制版服务（站点配置在本进程内改指 18797）", p01):
            raise SystemExit("临时制版服务不对，停止，以免碰正式制版目录")

        def p02():
            out = craft.cad_preview("C01-V1")
            doc = revdoc("C01-V1")
            r = craft.record(doc)
            st["v1_area"] = r.get("area_m2")
            ok = out.get("stored") and doc.cad_hash and checks_ok(r.get("checks")) and str(doc.cad_project).startswith(cfg["home"])
            return ok, f"返回 {out}；第 {doc.cad_revision} 版 {doc.cad_hash[:12]}…，面积 {r.get('area_m2')} m²，工程 {doc.cad_project}"

        attempt("0.2", "版师把 C01-V1 出图入档（临时目录里从零打版）", p02)

        # ---------------- 1 看板与详情：版师、计划员、专家能看，销售不能 ----------------
        for i, (user, label, can) in enumerate(
            [
                (D, "版师", dict(design=True, plan=False, work=True, expert=False, seal=True)),
                (P, "计划员", dict(design=False, plan=True, work=True, expert=False, seal=False)),
                (E, "专家", dict(design=False, plan=False, work=False, expert=True, seal=False)),
            ],
            1,
        ):

            def p1(user=user, can=can):
                as_(user)
                rows = craft.board()
                d = craft.detail("C01-V1")
                names = [r["revision"] for r in rows]
                v1 = next(r for r in rows if r["revision"] == "C01-V1")
                ok = (
                    {"C01-V1", "C01-V2", "C02-V1", "C03-V1"} <= set(names)
                    and len(v1["gates"]) == 6
                    and [g["title"] for g in d["gates"]] == TITLES
                    and d["can"] == can
                    and d["cad"]["live"]["exists"]
                )
                if user == D:
                    fixture("board_start", rows)
                    fixture("detail_v1", d)
                return ok, f"看板 {len(rows)} 行 {names}；C01-V1 卡在 {v1['stuck']}；详情六关 {[g['title'] + ('✓' if g['ok'] else '✗') for g in d['gates']]}；can={d['can']}"

            attempt(f"1.{i}", f"{label}能看看板和 C01-V1 详情", p1)

        def p16():
            as_(D)
            reg = craft.detail("C01-V1")["cad"]["registered"] or {}
            return bool(reg.get("pieces")), f"登记纸样 {reg}"

        attempt("1.6", "C01-V1 详情把版次单登记的 DXF（12 月 12 日那版）各片外框列出来对照", p16)

        def p17():
            perms = {dt: frappe.has_permission(dt, "read", user=E) for dt in ("Cashmere Revision", "Workstation", "Ordos Review")}
            return all(perms.values()), f"专家读权限 {perms}"

        attempt("1.7", "专家能读款版、工位和审核单（设计：专家加了款版和工位的只读权限）", p17)
        refused("1.4", "销售打开看板被拒", S, None, craft.board, perm=True)
        refused("1.5", "销售打开详情被拒", S, None, craft.detail, "C01-V1", perm=True)

        # ---------------- 2 改款 ----------------
        refused("2.1", "计划员不能新建改款版次", P, None, craft.new_revision, "C01-V1", 650, 570, 480, 400, perm=True)
        refused("2.2", "尺寸没变不新建版次", D, "不用新建版次", craft.new_revision, "C01-V1", 620, 560, 480, 400)
        refused("2.3", "尺寸超范围被拒", D, "1 到 2000", craft.new_revision, "C01-V1", 0, 560, 480, 400)

        def p24():
            as_(D)
            nums = [int(n.rsplit("-V", 1)[1]) for n in frappe.get_all("Cashmere Revision", filters={"style": "C01"}, pluck="name")]
            name = craft.new_revision("C01-V1", 650, 570, 480, 400)
            st["new"] = name
            doc = revdoc(name)
            d = craft.detail(name)
            g = gate(d, "spec")
            ok = (
                name == f"C01-V{max(nums) + 1}"
                and doc.previous_revision == "C01-V1"
                and (doc.length_mm, doc.width_mm, doc.sleeve_mm, doc.top_mm) == (650, 570, 480, 400)
                and doc.docstatus == 0
                and g["ok"]
                and "衣长 620→650 mm" in g["lines"][0]
                and "半胸宽 560→570 mm" in g["lines"][0]
                and not gate(d, "cad")["ok"]
            )
            return ok, f"新版次 {name}，来源 {doc.previous_revision}，{g['lines']}；制版出图 {gate(d, 'cad')['state']} {gate(d, 'cad')['why']}"

        attempt("2.4", "版师从 C01-V1 新建改款版次（衣长 650、半胸宽 570）", p24)
        NEW = st.get("new")
        if not NEW:
            raise SystemExit("没建出新版次，后面的步骤跑不了")
        status_is("S.1", "新建版次后工艺状态「待出图」，负责版师", NEW, "待出图", "版师")
        V = NEW.split("-")[-1]

        def frozen():
            doc = revdoc(NEW)
            doc.length_mm = 660
            doc.save()

        refused("2.5", "版次参数冻结：直接改衣长被拒", D, "冻结", frozen)
        # 前置关没过时的拦截（编号归到各自那一关）
        refused("6.1", "送审：制版出图没过前拒绝", P, "制版出图", craft.send_review, NEW)
        refused("5.1", "用纱草稿：本版没出图入档前拒绝", P, "还没出图入档", craft.bom_draft, NEW)

        # ---------------- 3 制版出图 ----------------
        refused("3.1", "计划员不能出图", P, None, craft.cad_preview, NEW, perm=True)

        def p32():
            as_(D)
            out = craft.cad_preview(NEW)
            st["t1"] = out.get("token")
            cand = out.get("candidate") or {}
            fixture("cad_preview", out)
            ok = bool(out.get("token")) and checks_ok(cand.get("checks")) and "<svg" in (cand.get("svg") or "") and "stroke-dasharray" in cand.get("svg", "")
            return ok, f"预览 {out.get('token')}，说明「{out.get('note')}」，核对 {[c['name'] + ('对' if c['ok'] else '不对') for c in cand.get('checks', [])]}，svg {len(cand.get('svg') or '')} 字"

        attempt("3.2", "版师按版次尺寸出图：得到预览编号、全部核对通过、有轮廓图（叠改前虚线）", p32)
        status_is("S.2", "排了预览后工艺状态「待确认图纸」", NEW, "待确认图纸", "版师")

        def p33():
            as_(D)
            d = craft.detail(NEW)
            g = gate(d, "cad")
            pend = d["cad"]["live"]["pending"]
            fixture("detail_pending", d)
            ok = len(pend) == 1 and pend[0]["token"] == st.get("t1") and not g["ok"] and g["state"] == "待确认" and any("预览等版师确认" in w for w in g["why"])
            return ok, f"待确认预览 {[(p['token'], p['author'], p['message']) for p in pend]}；{short(g)}"

        attempt("3.3", "详情显示待确认预览，制版出图关未过", p33)

        def p34():
            as_(D)
            out = craft.cad_preview(NEW)
            return out.get("pending") is True and not out.get("token"), f"返回 {out}"

        attempt("3.4", "有预览没处理时再点出图：不另排预览", p34)
        refused("3.5", "计划员不能确认提交图纸", P, None, craft.cad_commit, NEW, st.get("t1"), perm=True)

        def p36():
            as_(D)
            out = craft.cad_commit(NEW, st["t1"])
            doc = revdoc(NEW)
            r = craft.record(doc)
            files = json.loads(doc.cad_files or "{}")
            exts = sorted({f.rsplit(".", 1)[-1] for f in files})
            st["hash1"], st["rev1"], st["files"] = doc.cad_hash, doc.cad_revision, sorted(files)
            ok = (
                out.get("hash") == doc.cad_hash
                and doc.cad_revision
                and doc.cad_synced
                and checks_ok(r.get("checks"))
                and {"dxf", "val", "svg"} <= set(exts)
                and r.get("area_m2")
                and r.get("spec") == craft.spec(doc)
            )
            return ok, f"入档第 {doc.cad_revision} 版 {doc.cad_hash[:12]}…，文件 {sorted(files)}，面积 {r.get('area_m2')} m²，核对 {len(r.get('checks') or [])} 项全对={checks_ok(r.get('checks'))}"

        attempt("3.6", "版师确认提交：ERP 记下图纸版本、校验值、核对结果和 DXF/VAL/SVG", p36)
        status_is("S.3", "图纸入档后工艺状态「待建用纱清单」，负责计划员", NEW, "待建用纱清单", "计划员")

        def p36b():
            files = frappe.get_all("File", filters=dict(attached_to_doctype="Cashmere Revision", attached_to_name=NEW), pluck="file_name")
            return bool(files), f"版次单上的附件 {files}；图纸文件实际存在版次单的长文本字段 cad_files 里（{len(st.get('files') or [])} 个），从工艺台「下载」取"

        attempt("3.6b", "轮廓图、DXF、纸样文件挂成版次单附件（设计原话「挂成附件」）", p36b, level="观察")

        def p37():
            as_(P)
            name = next(f for f in st["files"] if f.endswith(".dxf"))
            frappe.local.response = frappe._dict(docs=[])
            craft.download(NEW, name)
            resp = frappe.local.response
            content = resp.get("filecontent") or ""
            frappe.local.response = frappe._dict(docs=[])
            ok = resp.get("type") == "download" and resp.get("filename") == name and "SECTION" in content and len(content) > 1000
            return ok, f"{name} 下载 type={resp.get('type')}，{len(content)} 字，开头 {content[:40]!r}"

        attempt("3.7", "计划员能下载入档的 DXF", p37)
        refused("3.8", "下载不存在的文件被拒", P, "没有这个文件", craft.download, NEW, "../../site_config.json")
        refused("3.9", "销售不能下载图纸", S, None, craft.download, NEW, (st.get("files") or ["x"])[0], perm=True)

        def p310():
            as_(D)
            d = craft.detail(NEW)
            g = gate(d, "cad")
            c = d["cad"]
            ok = g["ok"] and c["live"]["hash"] == c["hash"] and c["archived"] and c["source_area"] and not c["live"]["pending"]
            return ok, f"{short(g)}；本机第 {c['live']['cad_revision']} 版，入档第 {c['revision']} 版；面积 {c['area']} / 来源版 {c['source_area']}"

        attempt("3.10", "入档后制版出图关通过，本机工程与入档一致", p310)

        # 放弃第二条预览
        def p311():
            spec = dict(length_mm=655, width_mm=570, sleeve_mm=480, top_mm=400)
            out = cadapi("preview", NEW, spec)
            st["t2"] = out.get("token")
            as_(P)
            cand = craft.cad_candidate(NEW, st["t2"])
            bad = [c["name"] for c in cand["checks"] if not c["ok"]]
            return bool(st["t2"]) and bad, f"外部排了预览 {st['t2']}（衣长 655）；计划员看预览图，按版次单 650 核对不对的项：{bad}"

        attempt("3.11", "外部排第二条预览（衣长 655），计划员能看预览图且核对标出不对", p311)
        refused("3.12", "计划员不能放弃预览", P, None, craft.cad_discard, NEW, st.get("t2"), perm=True)

        def p313():
            as_(D)
            out = craft.cad_discard(NEW, st["t2"])
            d = craft.detail(NEW)
            g = gate(d, "cad")
            ok = out.get("ok") and not d["cad"]["live"]["pending"] and g["ok"] and d["cad"]["hash"] == st["hash1"]
            return ok, f"返回 {out}；{short(g)}"

        attempt("3.13", "版师放弃这条预览：工程里没有待确认预览，制版关仍通过", p313)

        def p314():
            as_(D)
            out = craft.cad_preview(NEW)
            doc = revdoc(NEW)
            return out.get("stored") and not out.get("token") and doc.cad_hash == st["hash1"], f"返回 {out}；校验值未变={doc.cad_hash == st['hash1']}"

        attempt("3.14", "尺寸已一致时再点出图：不排预览，重新入档同一版", p314)

        def p315():
            as_(D)
            try:
                out = craft.cad_discard(NEW, st["t1"])
            except Exception as exc:  # noqa: BLE001
                return True, f"拒绝：{text(exc)}"
            return False, f"已提交的预览 {st['t1']} 还能被「放弃」，返回 {out}（services/cad.py discard 不查状态，会把已提交的变更集改成 discarded）"

        attempt("3.15", "放弃一条已经提交过的预览应被拒", p315, level="观察")

        # AI 代做预览
        def p316():
            as_(P)
            had = revdoc("C01-V2").cad_hash
            out = execute("cad_preview", revision="C01-V2")
            st["ai"] = out.get("预览编号")
            doc = revdoc("C01-V2")
            as_(D)
            d = craft.detail("C01-V2")
            pend = d["cad"]["live"]["pending"]
            g = gate(d, "cad")
            fixture("detail_ai", d)
            ok = (
                st["ai"]
                and all(not x.endswith("不对") for x in out.get("预览核对", []))
                and doc.cad_hash == had
                and len(pend) == 1
                and pend[0]["token"] == st["ai"]
                and "AI 版师助理（planner@ordos.example）" in (pend[0]["author"] or "")
                and not g["ok"]
            )
            return ok, f"AI 返回 {out}；ERP 入档没变={doc.cad_hash == had}；工程里预览作者「{pend[0]['author'] if pend else None}」；{short(g)}"

        attempt("3.16", "AI（计划员经 bridge）给 C01-V2 排预览：只排不入档，作者记为 AI", p316)

        def p317():
            as_(P)
            out = execute("cad_preview", revision="C01-V2")
            return not out.get("预览编号") and "已有" in (out.get("说明") or ""), f"返回 {out}"

        attempt("3.17", "AI 再提请一次：已有待确认预览，不重复排", p317)

        def p318():
            as_(D)
            out = craft.cad_commit("C01-V2", st["ai"])
            doc = revdoc("C01-V2")
            d = craft.detail("C01-V2")
            g = gate(d, "cad")
            hist = d["cad"]["history"]
            ok = doc.cad_hash and checks_ok(craft.record(doc).get("checks")) and g["ok"]
            return ok, f"返回 {out}；{short(g)}；历史末三条 {[(h['n'], h['author'], h['message']) for h in hist[-3:]]}"

        attempt("3.18", "版师确认 AI 的预览：C01-V2 入档，制版关通过", p318)

        def p319():
            as_(P)
            had = revdoc("C02-V1").cad_hash
            try:
                out = execute("cad_preview", revision="C02-V1")
            except Exception as exc:  # noqa: BLE001
                gone = host("exists", rev="C02-V1")
                doc = revdoc("C02-V1")
                ok = "还没有制版工程" in text(exc) and not gone.get("exists") and doc.cad_hash == had
                return ok, f"拒绝：{text(exc)}；临时目录里没建 C02-V1 工程={not gone.get('exists')}"
            return False, f"没有拒绝，返回 {out}"

        attempt("3.19", "AI 对没有任何制版工程的 C02-V1 提请：拒绝，不从零打版", p319)
        refused("3.20", "销售不能经 bridge 让 AI 出图", S, None, execute, "cad_preview", revision=NEW, perm=True)

        # ---------------- 4 图纸在 ERP 外被改 ----------------
        spec650 = dict(length_mm=650, width_mm=570, sleeve_mm=480, top_mm=400)
        spec660 = dict(spec650, length_mm=660)

        def p41():
            t = cadapi("preview", NEW, spec660)["token"]
            done = cadapi("commit", NEW, spec660, token=t)
            as_(D)
            d = craft.detail(NEW)
            g = gate(d, "cad")
            st["drift_detail"] = d
            ok = (
                not g["ok"]
                and any("图纸尺寸和版次单不一致" in w and "660" in w and "650" in w for w in g["why"])
                and "按版次尺寸出图" in g["todo"]
                and g["action"] == "preview"
                and d["cad"]["live"]["drift"]
            )
            return ok, f"外部提交到第 {done['cad_revision']} 版（衣长 660）；{short(g)}；本机 drift={d['cad']['live']['drift']}"

        attempt("4.1", "外部把图纸改到衣长 660 并提交：制版关掉回未通过，原因写清楚", p41)
        status_is("S.4", "打开详情发现图纸在外面被改：工艺状态「图纸有变动」", NEW, "图纸有变动", "版师")

        def p42():
            g = gate(st["drift_detail"], "cad")
            said = " ".join(g["why"])
            return "660" in said or "衣长" in said, f"why={g['why']}（工程里衣长已是 660，ERP 650；原因里{'有' if '660' in said else '没有'}说哪项尺寸不一致）"

        attempt("4.2", "掉关原因指出哪项尺寸和版次单不一致", p42, level="观察")
        refused("4.3", "同步入档：图纸尺寸和版次单不一致时拒绝", D, ("图纸尺寸和版次单不一致", "衣长"), craft.cad_sync, NEW)
        refused("4.4", "图纸掉关时不能送审", P, "制版出图", craft.send_review, NEW)

        def p45():
            as_(D)
            out = craft.cad_preview(NEW)
            cand = out.get("candidate") or {}
            craft.cad_commit(NEW, out["token"])
            d = craft.detail(NEW)
            g = gate(d, "cad")
            doc = revdoc(NEW)
            st["hash2"] = doc.cad_hash
            ok = out.get("token") and checks_ok(cand.get("checks")) and g["ok"] and doc.cad_hash != st["hash1"]
            return ok, f"预览「{out.get('note')}」→ 提交；入档第 {doc.cad_revision} 版；{short(g)}"

        attempt("4.5", "版师按版次单重新出图（660→650）并确认：制版关恢复通过", p45)

        def p46():
            hand = host("hand_edit", rev=NEW)
            as_(D)
            d = craft.detail(NEW)
            g = gate(d, "cad")
            st["hand_detail"] = d
            live = d["cad"]["live"]
            ok = not g["ok"] and live["modified_outside"] and live["hash"] != d["cad"]["hash"]
            return ok, f"宿主机直接改 {hand.get('file')}（加一行注释，不提交）；modified_outside={live['modified_outside']}；{short(g)}"

        attempt("4.6", "有人直接改工程文件（未经制版软件提交）：制版关掉回", p46)

        def p47():
            g = gate(st["hand_detail"], "cad")
            said = " ".join(g["why"])
            return any(k in said for k in ("制版软件外", "未提交", "没记成", "手工", "手改", "直接改")), f"why={g['why']}"

        attempt("4.7", "手改后的掉关原因说得清（不是「第 N 版和第 N 版不一样」）", p47, level="观察")

        def p48():
            as_(D)
            before = revdoc(NEW)
            try:
                out = craft.cad_sync(NEW)
            except Exception as exc:  # noqa: BLE001
                return True, f"拒绝：{text(exc)}"
            doc = revdoc(NEW)
            d = craft.detail(NEW)
            live = d["cad"]["live"]
            files_before = sorted(json.loads(before.cad_files or "{}"))
            files_after = sorted(json.loads(doc.cad_files or "{}"))
            ok = not live["modified_outside"] and doc.cad_revision != before.cad_revision
            return ok, (
                f"同步成功 {out}：入档校验值 {before.cad_hash[:12]}→{doc.cad_hash[:12]}，图纸版本 {before.cad_revision}→{doc.cad_revision}；"
                f"工程仍 modified_outside={live['modified_outside']}（改动没提交）；DXF 文件 {[f for f in files_before if f.endswith('.dxf')]}→{[f for f in files_after if f.endswith('.dxf')]}；"
                f"制版关 {gate(d, 'cad')['ok']}"
            )

        attempt("4.8", "手改未提交时点「同步图纸入档」：应拒绝或先提交导出，不能把未提交状态配旧 DXF 入档", p48)

        def p49():
            host("hand_restore", rev=NEW)
            as_(D)
            d = craft.detail(NEW)
            if not gate(d, "cad")["ok"]:
                craft.cad_sync(NEW)
                d = craft.detail(NEW)
            g = gate(d, "cad")
            doc = revdoc(NEW)
            st["hash2"] = doc.cad_hash
            return g["ok"] and not d["cad"]["live"]["modified_outside"], f"还原文件后：{short(g)}；入档 {doc.cad_hash[:12]}…"

        attempt("4.9", "还原手改（必要时再同步）：制版关恢复", p49)

        def p410():
            host("hide", rev=NEW)
            try:
                as_(D)
                d = craft.detail(NEW)
                g = gate(d, "cad")
                return not g["ok"] and any("找不到" in w for w in g["why"]), short(g)
            finally:
                host("unhide", rev=NEW)

        attempt("4.10", "本机工程目录不见了：制版关掉回并说明", p410)

        def p411():
            frappe.local.conf["ordos_cad_token"] = "wrong-token"
            try:
                as_(D)
                d = craft.detail(NEW)
                return bool(d["cad"]["offline"]), f"详情照常打开，offline={d['cad']['offline']}"
            except Exception as exc:  # noqa: BLE001
                return False, f"详情整页报错：{text(exc)}（craft.live 只接住 CadDown，口令错/服务 4xx 走 frappe.throw）"
            finally:
                frappe.local.conf["ordos_cad_token"] = cfg["token"]

        attempt("4.11", "口令配错时详情页照常打开并提示制版服务问题", p411, level="观察")

        def p412():
            frappe.local.conf["ordos_cad_url"] = cfg["down_url"]
            try:
                as_(D)
                d = craft.detail(NEW)
                g = gate(d, "cad")
                return bool(d["cad"]["offline"]) and any("没能核对" in x for x in g["lines"]), f"offline={d['cad']['offline']}；{short(g)}"
            finally:
                frappe.local.conf["ordos_cad_url"] = cfg["url"]

        attempt("4.12", "制版服务停了：详情照常打开，注明没能核对本机工程", p412)

        # ---------------- 5 用纱与工序 ----------------
        refused("5.2", "首版没有来源版，不能生成草稿", P, "首版没有来源版", craft.bom_draft, "C02-V1")
        refused("5.3", "销售不能生成用纱草稿", S, None, craft.bom_draft, NEW, perm=True)
        src_items = frappe.get_all("Item", filters={"custom_cashmere_revision": "C01-V1"}, pluck="name", order_by="name")

        def verify_drafts(out, n_item, n_bom):
            st["made"] = out["made"]
            area, src_area = craft.record(revdoc(NEW))["area_m2"], craft.record(revdoc("C01-V1"))["area_m2"]
            ratio = area / src_area
            lines, bad = [], []
            for it in src_items:
                code = it[: -len("V1")] + V
                item = frappe.db.get_value("Item", code, ["custom_cashmere_revision", "stock_uom"], as_dict=True)
                if not item or item.custom_cashmere_revision != NEW:
                    bad.append(f"{code} 料号缺或没挂到 {NEW}")
                    continue
                sb = frappe.get_doc("BOM", frappe.db.get_value("BOM", {"item": it, "docstatus": 1, "is_active": 1, "is_default": 1}))
                drafts = frappe.get_all("BOM", filters={"item": code, "docstatus": 0}, pluck="name")
                if len(drafts) != 1:
                    bad.append(f"{code} 草稿 {drafts}")
                    continue
                nb = frappe.get_doc("BOM", drafts[0])
                for a, b in zip(sb.items, nb.items):
                    want = round(a.qty * ratio, 3) if (a.uom or "").lower() == "kg" else a.qty
                    if a.item_code != b.item_code or abs(b.qty - want) > 1e-9:
                        bad.append(f"{code} {b.item_code} {b.qty} ≠ {want}")
                if [(o.operation, o.workstation, o.time_in_mins) for o in sb.operations] != [(o.operation, o.workstation, o.time_in_mins) for o in nb.operations]:
                    bad.append(f"{code} 工序和来源版不同")
                g_src = round(sum(r.qty for r in sb.items if (r.uom or "").lower() == "kg") * 1000 / sb.quantity)
                g_new = round(sum(r.qty for r in nb.items if (r.uom or "").lower() == "kg") * 1000 / nb.quantity)
                lines.append(f"{code} {g_src}→{g_new} g")
            ok = (
                len(out["made"]) == len(src_items) == 6
                and abs(out["ratio"] - round(ratio, 4)) < 1e-9
                and ratio > 1
                and not bad
                and frappe.db.count("Item") == n_item + 6
                and frappe.db.count("BOM") == n_bom + 6
            )
            return ok, f"比例 {out['ratio']}（{area}/{src_area}），新建 {len(out['made'])} 张草稿；克重 {lines}；问题 {bad}"

        def p54():
            as_(P)
            n_item, n_bom = frappe.db.count("Item"), frappe.db.count("BOM")
            frappe.db.savepoint("e2e_bom")
            try:
                out = craft.bom_draft(NEW)
            except Exception:
                frappe.db.rollback(save_point="e2e_bom")
                st["bom_bug"] = True
                raise
            return verify_drafts(out, n_item, n_bom)

        attempt("5.4", "计划员生成用纱草稿：每个来源规格一张料号和清单，克重按面积比例换算，工序照搬", p54)
        status_is("S.5", "生成用纱草稿后工艺状态「用纱待提交」", NEW, "用纱待提交", "计划员")

        def p54b():
            # 绕过料号复制的缺陷（copy_doc 把来源料号的 default_bom 一起抄了，ERPNext 拒收），
            # 按 bom_draft 的做法先建好料号、清空 default_bom，再点一次生成草稿，好让后面几关接着测。
            as_(P)
            n_item, n_bom = frappe.db.count("Item"), frappe.db.count("BOM")
            for it in src_items:
                code = it[: -len("V1")] + V
                if not frappe.db.exists("Item", code):
                    x = frappe.copy_doc(frappe.get_doc("Item", it))
                    x.update(dict(item_code=code, item_name=code, custom_cashmere_revision=NEW, default_bom=None))
                    x.insert(ignore_permissions=True)
            out = craft.bom_draft(NEW)
            return verify_drafts(out, n_item, n_bom)

        if st.get("bom_bug"):
            attempt("5.4b", "（测试绕过料号复制缺陷后）生成用纱草稿：克重按面积比例换算、工序照搬", p54b)

        def p55():
            as_(D)
            d = craft.detail(NEW)
            g = gate(d, "bom")
            rows = d["boms"]
            gm = [(r["item"], r["grams"], r["source_grams"], r["state"]) for r in rows]
            ok = not g["ok"] and g["state"] == "草稿待提交" and "6 个规格的用纱清单还没提交（草稿 6 张）" in g["why"] and len(rows) == 6 and all(r["state"] == "草稿" and r["grams"] > r["source_grams"] for r in rows)
            return ok, f"{short(g)}；{gm}"

        attempt("5.5", "草稿阶段用纱关未过，详情列出克重与来源版对比", p55)
        refused("6.2", "送审：用纱清单还是草稿时拒绝", P, "用纱与工序", craft.send_review, NEW)

        def p56():
            as_(P)
            n_item, n_bom = frappe.db.count("Item"), frappe.db.count("BOM")
            out = craft.bom_draft(NEW)
            return not out["made"] and frappe.db.count("Item") == n_item and frappe.db.count("BOM") == n_bom, f"再点一次返回 {out}，料号/清单数不变"

        attempt("5.6", "再点生成草稿不重复", p56)

        def p57():
            as_(P)
            done = []
            for name in st["made"]:
                b = frappe.get_doc("BOM", name)
                b.submit()
                b.reload()
                done.append((name, b.docstatus, b.is_active, b.is_default))
            d = craft.detail(NEW)
            g = gate(d, "bom")
            return g["ok"] and all(x[1:] == (1, 1, 1) for x in done), f"提交 {done}；{short(g)}"

        attempt("5.7", "计划员逐张提交：用纱关通过", p57)
        status_is("S.6", "用纱清单在 ERP 里逐张提交后（BOM 钩子）工艺状态「待送审」", NEW, "待送审", "计划员或版师")

        def p58():
            as_("Administrator")
            frappe.db.savepoint("e2e_sku")
            try:
                code = f"C01-燕麦-S-{V}"
                frappe.db.set_value("Item", code, "custom_cashmere_revision", None)
                as_(D)
                g = gate(craft.detail(NEW), "bom")
                return not g["ok"], f"把 {code} 从本版摘掉（少一个颜色尺码）后：{short(g)}"
            finally:
                frappe.db.rollback(save_point="e2e_sku")

        attempt("5.8", "少一个颜色×尺码规格时用纱关不应通过（设计：每个颜色×尺码都有生效清单）", p58, level="观察")

        def p59():
            as_(D)
            doc = revdoc(NEW)
            doc.gauge, doc.wales_10cm, doc.courses_10cm = "12G", 60, 80
            doc.save()
            d = craft.detail(NEW)
            sheet = d["knit"]["sheet"]
            t = {p["name"]: {r["label"]: r["values"] for r in p["rows"]} for p in sheet["pieces"]}
            z = sheet["sample"]
            # 半胸宽 570 mm × 横密 6 针/cm + 两边缝耗；罗纹 60 mm + 大身 590 mm，纵密 8 转/cm。
            ok = (
                sheet["ok"]
                and not sheet["density"]["demo"]
                and sheet["sizes"] == ["S", "M", "L"]
                and [p["name"] for p in sheet["pieces"]] == ["后片", "前片", "袖片"]
                and t["后片"]["起针（含缝耗）"][z] == t["前片"]["起针（含缝耗）"][z] == "344 针"
                and t["后片"]["总转数"][z] == t["前片"]["总转数"][z] == "520 转"
                and t["后片"]["折合宽 × 长"][z] == "57.0 × 65.0 cm"
            )
            return ok, f"排针单 {z} 码：{sheet['summary']}；问题 {sheet['warn']}"

        attempt("5.9", "版师填针型和洗后横密、纵密后，小工艺页按版次尺寸排出各码的排针单", p59)

        def p59b():
            as_(D)
            doc = revdoc(NEW)
            doc.waist_mm = 530
            doc.save()
            x = craft.detail(NEW)["knit"]["sheet"]
            z = x["sample"]
            back = {r["label"]: r["values"][z] for r in x["pieces"][0]["rows"]}
            seen = next(r for r in x["inputs"] if r["label"] == "半腰宽")
            doc = revdoc(NEW)
            doc.waist_mm = 0
            doc.save()
            straight = {r["label"] for r in craft.detail(NEW)["knit"]["sheet"]["pieces"][0]["rows"]}
            ok = x["ok"] and "收腰（两边各）" in back and back["总转数"] == "520 转" and seen["origin"] == "版次单" and "收腰（两边各）" not in straight
            return ok, f"收腰 {back.get('收腰（两边各）')}，放回 {back.get('放回（两边各）')}，总转数 {back['总转数']}；清空后不收腰"

        attempt("5.10", "填了半腰宽就两边对称收腰，总转数不变；清空回到直身", p59b)

        # ---------------- 6 工艺审核 ----------------
        def p63():
            as_("Administrator")
            doc = revdoc(NEW)
            frappe.get_doc(dict(doctype="Ordos Review", ticket="RV-e2e0000stale-1-P", revision=NEW, stage="工艺", brief="商户台发起的工艺审核：口播里提到的克重（不带图纸校验值）")).insert()
            frappe.get_doc(dict(doctype="Ordos Review", ticket="RV-e2e000000qa-1-P", revision=NEW, stage="工艺", brief=craft.QA + " 回归测试单 图纸校验值 " + doc.cad_hash)).insert()
            as_(E)
            for t in ("RV-e2e0000stale-1-P", "RV-e2e000000qa-1-P"):
                rv = frappe.get_doc("Ordos Review", t)
                rv.opinion = "e2e 模拟通过"
                rv.save()
                apply_workflow(rv, "审核通过")
            states = {t: frappe.db.get_value("Ordos Review", t, "workflow_state") for t in ("RV-e2e0000stale-1-P", "RV-e2e000000qa-1-P")}
            as_(D)
            d = craft.detail(NEW)
            g = gate(d, "review")
            tk = {t["ticket"]: (t["current"], t["test"]) for t in d["tickets"]}
            ok = (
                set(states.values()) == {"专家通过"}
                and not craft.approved(revdoc(NEW))
                and not g["ok"]
                and tk.get("RV-e2e0000stale-1-P") == (False, False)
                and tk.get("RV-e2e000000qa-1-P") == (False, True)
                and any("不带当前图纸校验值" in x for x in g["lines"])
            )
            return ok, f"两张已通过的单 {states}；approved={craft.approved(revdoc(NEW))}；{short(g)}；tickets={tk}"

        attempt("6.3", "不带当前校验值的通过单、回归测试单都不算数", p63)

        def p64():
            as_(P)
            ticket = craft.send_review(NEW)
            st["ticket1"] = ticket
            rv = frappe.get_doc("Ordos Review", ticket)
            doc = revdoc(NEW)
            todo = frappe.db.get_value("ToDo", dict(reference_type="Ordos Review", reference_name=ticket, allocated_to=E), ["name", "status"], as_dict=True)
            ok = (
                ticket == f"RV-{NEW}-1-P"
                and rv.stage == "工艺"
                and rv.revision == NEW
                and doc.cad_hash in rv.brief
                and rv.workflow_state == "待专家审核"
                and todo
                and todo.status == "Open"
            )
            st["brief"] = rv.brief
            return ok, f"{ticket}，状态 {rv.workflow_state}，专家待办 {todo}；审核单含当前校验值={doc.cad_hash in rv.brief}；摘要首两行 {rv.brief.splitlines()[:2]}"

        attempt("6.4", "两关过后计划员送审：建 RV-<款版>-1-P，写着当前校验值，专家有待办", p64)
        status_is("S.7", "送审后工艺状态「待专家审核」，负责专家", NEW, "待专家审核", "专家")

        def p65():
            b = st.get("brief") or ""
            need = ["工艺审核", "图纸", "尺寸", "衣长 650 mm（来源版 620）", "图纸核对", "衣片面积", "用纱与工序", "小工艺排针（基础版草稿）　12G", "后片起针 344 针、共 520 转"]
            miss = [x for x in need if x not in b]
            return not miss, f"缺 {miss}；全文：{b}"

        attempt("6.5", "审核单写明尺寸差异、图纸版本与校验值、各片核对、面积、用纱工序、排针单", p65)
        refused("6.6", "在审时不能重复送审", P, "已经有一张在审或通过的工艺单", craft.send_review, NEW)
        refused("6.7", "销售不能送审", S, None, craft.send_review, NEW, perm=True)

        def p68():
            as_(D)
            g = gate(craft.detail(NEW), "review")
            return not g["ok"] and g["state"] == "待专家审核", short(g)

        attempt("6.8", "专家审核前工艺审核关未过（待专家审核）", p68)

        def planner_edit_opinion():
            rv = frappe.get_doc("Ordos Review", st["ticket1"])
            rv.opinion = "计划员改了专家意见"
            rv.save()
            return frappe.db.get_value("Ordos Review", rv.name, "opinion")

        refused("6.9a", "计划员不能改审核单里的专家意见", P, None, planner_edit_opinion, level="观察")

        def planner_approve():
            frappe.db.set_value("Ordos Review", st["ticket1"], "opinion", "专家已填意见（模拟）")
            rv = frappe.get_doc("Ordos Review", st["ticket1"])
            apply_workflow(rv, "审核通过")
            return frappe.db.get_value("Ordos Review", rv.name, "workflow_state")

        refused("6.9", "计划员不能代专家点通过", P, None, planner_approve)

        def forge_insert():
            doc = revdoc(NEW)
            frappe.get_doc(
                dict(doctype="Ordos Review", ticket=f"RV-{NEW}-8-P", revision=NEW, stage="工艺", brief="伪造 校验值 " + doc.cad_hash, workflow_state="专家通过", opinion="伪造")
            ).insert()
            return dict(state=frappe.db.get_value("Ordos Review", f"RV-{NEW}-8-P", "workflow_state"), approved=craft.approved(revdoc(NEW)))

        def forged(out):
            got = out["state"] == "专家通过" or any(t.endswith(("-8-P", "-9-P")) for t in out["approved"])
            return not got, f"没报错，结果 {out}" + ("（伪造的通过单能当封样依据）" if got else "（状态被框架改回，不算数）")

        guarded("6.12", "计划员不能直接建一张「专家通过」的审核单", P, forge_insert, forged)

        def forge_state():
            doc = revdoc(NEW)
            frappe.get_doc(dict(doctype="Ordos Review", ticket=f"RV-{NEW}-9-P", revision=NEW, stage="工艺", brief="伪造 校验值 " + doc.cad_hash)).insert()
            rv = frappe.get_doc("Ordos Review", f"RV-{NEW}-9-P")
            rv.workflow_state = "专家通过"
            rv.opinion = "伪造"
            rv.save()
            return dict(state=frappe.db.get_value("Ordos Review", rv.name, "workflow_state"), approved=craft.approved(revdoc(NEW)))

        guarded("6.13", "计划员不能把审核单状态直接改成「专家通过」", P, forge_state, forged)

        def p610():
            as_(E)
            rv = frappe.get_doc("Ordos Review", st["ticket1"])
            rv.opinion = "e2e：尺寸改动与按面积估算的克重可用，安排打样"
            rv.save()
            apply_workflow(rv, "审核通过")
            rv.reload()
            todo = frappe.db.get_value("ToDo", dict(reference_type="Ordos Review", reference_name=rv.name, allocated_to=E), "status")
            as_(D)
            g = gate(craft.detail(NEW), "review")
            ok = rv.workflow_state == "专家通过" and rv.docstatus == 1 and g["ok"] and any(st["ticket1"] in x for x in g["lines"])
            return ok, f"{rv.name} {rv.workflow_state} docstatus={rv.docstatus}，待办 {todo}；{short(g)}"

        attempt("6.10", "专家填意见并通过：工艺审核关通过", p610)
        status_is("S.8", "专家在审核单上点通过后（审核单钩子）工艺状态「待打样」，负责车间", NEW, "待打样", "车间")
        refused("6.11", "已有通过单时不能再送审", P, "已经有一张在审或通过的工艺单", craft.send_review, NEW)

        # ---------------- 7 打样实测 ----------------
        refused("7.1", "销售不能录打样", S, None, craft.save_sample, NEW, 655, 566, 262, perm=True)
        refused("7.2", "实测数为零被拒", P, "大于零", craft.save_sample, NEW, 0, 566, 262)

        def p73():
            as_(P)
            craft.save_sample(NEW, 670, 570, 262, "e2e 第一次打样")
            as_(D)
            g = gate(craft.detail(NEW), "sample")
            return not g["ok"] and g["state"] == "不合格" and any("打样超出允差" in w and "+20" in w for w in g["why"]), short(g)

        attempt("7.3", "打样衣长 670（超差 +20）：打样关不合格并写明差值", p73)
        status_is("S.9", "打样超差后工艺状态「打样不合格」", NEW, "打样不合格", "车间")

        def p74():
            as_(P)
            craft.save_sample(NEW, 655, 566, 262, "e2e 第二次打样 " + XSS)
            as_(D)
            d = craft.detail(NEW)
            g = gate(d, "sample")
            fixture("detail_ready", d)
            fixture("board_ready", craft.board())
            as_(P)
            fixture("detail_planner", craft.detail(NEW))
            as_(E)
            fixture("detail_expert", craft.detail(NEW))
            return g["ok"] and any("衣长差 +5 mm，半胸宽差 -4 mm" in x for x in g["lines"]), short(g)

        attempt("7.4", "打样 655/566（允差内）：打样关通过", p74)
        status_is("S.10", "打样合格后工艺状态「待封样」，负责版师", NEW, "待封样", "版师")

        def write_field(field, value):
            doc = revdoc(NEW)
            doc.set(field, value)
            doc.save()
            return frappe.db.get_value("Cashmere Revision", NEW, field)

        refused("7.5", "版师不能绕过工艺台在版次单里直接改打样实测", D, None, write_field, "sample_length_mm", 999, level="观察")
        refused("7.6", "版师不能在版次单里直接改图纸校验值（只读字段）", D, None, write_field, "cad_hash", "伪造的校验值", level="观察")

        # ---------------- 8 封样 ----------------
        # 封样要本机真有这张图（8.13）；用仓库里来源版没登记过的一张
        IMG = "demo/C01/C01-preview.png"

        def seal(note, image=IMG):
            doc = revdoc(NEW)
            doc.review_note = note
            doc.image_path = image
            doc.submit()
            return doc.docstatus

        t1 = st.get("ticket1", "RV-?")
        refused("8.1", "缺商品图不能封样", D, "封样须有版师意见及商品图", seal, f"依据 {t1}", "")
        refused("8.2", "版师意见没写审核单号不能封样", D, "工艺审核单号", seal, "版师确认，可以封样")
        refused("8.3", "写的是不带校验值的通过单号不能封样", D, "工艺审核单号", seal, "依据 RV-e2e0000stale-1-P")
        refused("8.4", "计划员不能封样", P, None, seal, f"依据 {t1}")

        def offline_seal():
            frappe.local.conf["ordos_cad_url"] = cfg["down_url"]
            try:
                return seal(f"依据 {t1}")
            finally:
                frappe.local.conf["ordos_cad_url"] = cfg["url"]

        refused("8.5", "制版服务连不上时不能封样（封样前要现场核对工程）", D, "封样前要核对本机制版工程", offline_seal)

        def changed_after_review():
            t = cadapi("preview", NEW, spec660)["token"]
            cadapi("commit", NEW, spec660, token=t)
            t = cadapi("preview", NEW, spec650)["token"]
            cadapi("commit", NEW, spec650, token=t)
            st["outside_changed"] = True

        attempt("8.6a", "（准备）专家通过后，外部把图改到 660 再改回 650，各自提交", lambda: (changed_after_review() or True, "已改"))
        refused("8.6", "审核后图纸又改过（ERP 未同步）：封样被拒", D, "制版出图", seal, f"依据 {t1}")

        def p87():
            as_(D)
            out = craft.cad_sync(NEW)
            doc = revdoc(NEW)
            d = craft.detail(NEW)
            g = gate(d, "review")
            ok = gate(d, "cad")["ok"] and doc.cad_hash != st["hash2"] and not craft.approved(doc) and not g["ok"]
            return ok, f"同步 {out}；旧审核单 {t1} 不再算数={not craft.approved(doc)}；{short(g)}"

        attempt("8.7", "版师同步入档后：制版关过，但旧审核单不再作封样依据", p87)
        refused("8.8", "拿图纸改动前的审核单封样被拒", D, ("工艺审核单号", "当前图纸校验值"), seal, f"依据 {t1}")

        def p89():
            as_(P)
            t2 = craft.send_review(NEW)
            st["ticket2"] = t2
            as_(E)
            rv = frappe.get_doc("Ordos Review", t2)
            rv.opinion = "e2e：改动后复核，可以封样"
            rv.save()
            apply_workflow(rv, "审核通过")
            as_(D)
            redo = ""
            g = gate(craft.detail(NEW), "sample")
            if not g["ok"]:
                # 新版关卡要求打样按当前图纸做：图纸改过就由计划员按新图重录一次
                redo = f"（打样关因「{'；'.join(g['why'])}」未过，计划员按当前图纸重录打样）"
                as_(P)
                craft.save_sample(NEW, 652, 568, 263, "e2e 按改过的图纸重新打样")
                as_(D)
            out = seal(f"依据 {t2}，e2e 回滚测试封样")
            doc = revdoc(NEW)
            return doc.docstatus == 1 and t2 == f"RV-{NEW}-2-P", f"重新送审 {t2} → 专家通过{redo} → 封样 docstatus={doc.docstatus}，版师意见「{doc.review_note}」"

        attempt("8.9", "重新送审、专家通过后，版师写明单号和商品图封样成功（提交时现场核对工程）", p89)
        status_is("S.11", "封样后工艺状态「已封样」", NEW, "已封样", "")

        def p813():
            there = host("repo_file", rev=NEW, path=IMG)
            return there.get("exists"), f"版次单商品图路径 {IMG}，仓库里有这个文件={there.get('exists')}（封样只查这一栏非空、且和来源版不同）"

        attempt("8.13", "封样时商品图得是真有的本版图片", p813, level="观察")

        def p810():
            as_(P)
            out = execute("revision", revision=NEW)
            ok = out["sealed"] is True and out["next"].startswith("已封样") and st.get("ticket2") in out["craft"]
            return ok, f"返回 sealed={out['sealed']} next={out['next']} craft={out['craft']}"

        attempt("8.10", "封样后计划员经 bridge 查 revision：sealed=True，下一步「已封样…」", p810)
        # 每项用本来有权做这件事的人去点，拒绝理由才是「已封样」而不是没权限
        for i, (label, who, fn, args) in enumerate(
            [
                ("出图", D, craft.cad_preview, (NEW,)),
                ("确认图纸", D, craft.cad_commit, (NEW, "x")),
                ("放弃预览", D, craft.cad_discard, (NEW, "x")),
                ("同步入档", D, craft.cad_sync, (NEW,)),
                ("生成用纱草稿", P, craft.bom_draft, (NEW,)),
                ("送审", D, craft.send_review, (NEW,)),
            ],
            1,
        ):
            refused(f"8.11.{i}", f"已封样：{label}被拒", who, "已封样", fn, *args)
        refused("8.11.7", "已封样：录打样被拒", P, "已封样", craft.save_sample, NEW, 650, 570, 260)
        refused("8.11.8", "已封样：AI 经 bridge 出图被拒", P, "已封样", execute, "cad_preview", revision=NEW)

        def p812():
            as_(D)
            d = craft.detail(NEW)
            fixture("detail_sealed", d)
            rows = craft.board()
            row = next(r for r in rows if r["revision"] == NEW)
            ok = d["sealed"] and gate(d, "seal")["ok"] and all(g["ok"] for g in d["gates"]) and row["sealed"] and row["todo"] == "已封样，可以接单"
            return ok, f"六关 {[g['title'] + ('✓' if g['ok'] else '✗') for g in d['gates']]}；看板 {row['todo']}"

        attempt("8.12", "封样后详情六关全过，看板显示已封样可接单", p812)

        # ---------------- 9 回归 ----------------
        def p91():
            as_(P)
            out = execute("studio", revision="C01-V1")
            rows = out.get("rows") or []
            keys_ok = all({"item", "bom", "yarn", "steps"} <= set(r) for r in rows)
            ok = {"revision", "sealed", "length", "rows", "next"} <= set(out) and out["revision"] == "C01-V1" and out["sealed"] is False and out["length"] == 620 and len(rows) == 6 and keys_ok
            return ok, f"键 {sorted(out)}；{len(rows)} 行；第一行 {rows[0]['item'] if rows else None} 用纱 {rows[0]['yarn'] if rows else None} 工序 {len(rows[0]['steps']) if rows else 0} 道；next={out.get('next')}"

        attempt("9.1", "bridge studio C01-V1 返回 revision/sealed/length/rows(item,bom,yarn,steps)", p91)

        def sales_order(code):
            return frappe.get_doc(
                dict(
                    doctype="Sales Order",
                    customer="云杉服饰（虚构）",
                    company="Huanyu Equipment",
                    transaction_date="2026-12-14",
                    delivery_date="2026-12-28",
                    currency="CNY",
                    selling_price_list="Standard Selling",
                    items=[dict(item_code=code, qty=10, rate=480, warehouse="成品 - HYE", delivery_date="2026-12-28")],
                )
            ).insert()

        refused("9.2", "未封样款版（C01-V1）的料号不能提交销售订单", "Administrator", "未封样", lambda: sales_order("C01-燕麦-M-V1").submit())

        def p93():
            as_("Administrator")
            frappe.db.savepoint("e2e_so")
            try:
                so = sales_order(f"C01-燕麦-M-{V}")
                so.submit()
                return so.docstatus == 1, f"{so.name} 提交成功"
            finally:
                frappe.db.rollback(save_point="e2e_so")

        attempt("9.3", f"已封样的 {NEW} 料号可以提交销售订单（check_release 放行）", p93, level="观察")

        def p94():
            as_(P)
            out = execute("revision", revision="C01-V1")
            return out["sealed"] is False and out["next"].startswith("未封样。卡在"), f"next={out['next']}"

        attempt("9.4", "bridge revision C01-V1：未封样，下一步按卡住的关说", p94)

        def p95():
            t = cadapi("preview", NEW, spec660)["token"]
            as_(P)
            out = execute("revision", revision=NEW)
            as_(D)
            d = craft.detail(NEW)
            g = gate(d, "cad")
            return g["ok"] and out["next"].startswith("已封样，可以接单"), f"外部仍能给已封样的 {NEW} 排预览 {t}；详情制版关 {short(g)}；bridge next={out['next']}"

        attempt("9.5", "封样后制版工程仍可被外部排预览，但不影响已封样版次的关卡与下一步", p95, level="观察")
    finally:
        frappe.db.rollback()
        try:
            gone = not frappe.db.exists("Cashmere Revision", st.get("new") or "C01-V999")
            rec("10.1", "回滚后本进程内查不到新版次", gone, f"{st.get('new')} 存在={not gone}")
        finally:
            frappe.destroy()
            emit("DONE", {})


# =====================================================================
# 页面部分：无头 Chrome 加载版次单表单脚本 cashmere_revision.js 和列表脚本，
# 桩 frappe 和一个假的 frm，喂 ERP 部分抓到的真实 detail() 数据。
# =====================================================================

HARNESS = r"""
import fs from 'node:fs'
const [,, pw, jqPath, formPath, listPath, fixPath, outDir] = process.argv
const {chromium} = await import(pw)
const jq = fs.readFileSync(jqPath, 'utf8'), formJs = fs.readFileSync(formPath, 'utf8'), listJs = fs.readFileSync(listPath, 'utf8')
const FIX = JSON.parse(fs.readFileSync(fixPath, 'utf8'))
const results = []
const rec = (id, title, ok, detail = '', level = '必测') => results.push({id, title, ok: !!ok, detail: String(detail).slice(0, 2000), level})
const VIEW = ['Manufacturing User', 'Manufacturing Manager', 'System Manager', 'Cashmere Patternmaker', 'Ordos Expert']
const ROLES = {
  designer: ['Cashmere Patternmaker', 'Manufacturing User'],
  planner: ['Manufacturing User'],
  expert: ['Ordos Expert'],
  sales: ['Sales User'],
}
// 只给截图用的近似 Frappe 变量，真实样式以 ERP 页面为准。
const CSS = `:root{--border-color:#e2e6e9;--text-muted:#7c7c7c;--text-color:#171717;--subtle-fg:#f8f8f8;--control-bg:#f3f3f3;--green-600:#16794c;--orange-500:#e86c13;--orange-600:#c45a0a;--orange-400:#f08a3c;--bg-orange:#fff4ea}
body{font-family:-apple-system,"PingFang SC",sans-serif;padding:16px 24px;max-width:1280px;color:#171717}
.hd{display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #e2e6e9;padding-bottom:10px;margin-bottom:10px}
.hd button{margin-left:6px}.primary{background:#171717;color:#fff;border:0;border-radius:6px;padding:5px 12px}.ind{font-size:12px;padding:2px 8px;border-radius:10px;background:#fff1e7}
.field-l{font-size:11px;color:#999;margin:22px 0 6px;text-transform:uppercase;letter-spacing:.05em}.indicator-pill{padding:2px 8px;border-radius:10px;background:#fff1e7;font-size:12px}
.stub-dialog{position:fixed;inset:40px;background:#fff;border:1px solid #ccc;padding:16px;overflow:auto;z-index:9}`
const STUB = String.raw`
window.__log={calls:[],alerts:[],msgs:[],routes:[],dialogs:[],frozen:0,primary:[],cleared:0,indicator:null,buttons:[],scrolled:[],set:[],submitted:0,reloaded:0}
const esc=txt=>{if(!txt)return '';const m={'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;','/':'&#x2F;','${'`'}':'&#x60;','=':'&#x3D;'};return String(txt).replace(/[&<>"'${'`'}=/]/g,c=>m[c]||c)}
class Dialog{constructor(o){this.o=o;this.fields_dict={};this.$wrapper=$('<div class="stub-dialog">');$('<div class="stub-title">').text(o.title).appendTo(this.$wrapper)
 for(const f of o.fields||[]){const w=$('<div class="stub-field">').attr('data-fieldname',f.fieldname||'').appendTo(this.$wrapper);if(f.fieldtype==='HTML'&&f.options)w.html(f.options);if(f.label)$('<label>').text(f.label+'：'+(f.default??'')).appendTo(w);if(f.fieldname)this.fields_dict[f.fieldname]={$wrapper:w,df:f}}
 if(o.primary_action_label)$('<button class="stub-primary">').text(o.primary_action_label).appendTo(this.$wrapper).on('click',()=>o.primary_action(this.get_values()))
 if(o.secondary_action_label)$('<button class="stub-secondary">').text(o.secondary_action_label).appendTo(this.$wrapper).on('click',()=>o.secondary_action())}
 get_values(){return Object.fromEntries((this.o.fields||[]).filter(f=>f.fieldname&&!['HTML','Column Break','Section Break'].includes(f.fieldtype)).map(f=>[f.fieldname,f.default]))}
 get_primary_btn(){return this.$wrapper.find('.stub-primary')}
 show(){this.$wrapper.appendTo(document.body);__log.dialogs.push(this.o.title)} hide(){this.$wrapper.remove()}}
const handlers={}
window.frappe={
 provide:p=>{let o=window;for(const k of p.split('.')){o[k]=o[k]||{};o=o[k]}return o},
 ui:{Dialog,form:{on:(dt,h)=>{handlers[dt]=h}}},
 utils:{escape_html:esc,get_form_link:(dt,name,html,text)=>'<a href="/desk/'+encodeURIComponent(dt.toLowerCase().replace(/ /g,'-'))+'/'+encodeURIComponent(name)+'">'+(text||esc(name))+'</a>'},
 user:{has_role:r=>(Array.isArray(r)?r:[r]).some(x=>window.__roles.includes(x))},
 set_route:(...a)=>__log.routes.push(a),new_doc:dt=>__log.routes.push(['new',dt]),
 dom:{freeze:()=>__log.frozen++,unfreeze:()=>__log.frozen--},
 show_alert:m=>__log.alerts.push(m),msgprint:m=>__log.msgs.push(m),
 listview_settings:{},
 xcall:async(method,args)=>{__log.calls.push([method,args]);const x=method.split('.').pop(),F=window.__fix
  if(x==='detail')return F.detail;if(x==='cad_preview')return F.cad_preview;if(x==='cad_candidate')return F.cad_preview.candidate
  if(x==='send_review')return 'RV-X-1-P';if(x==='bom_draft')return {made:[],ratio:1};return {}}}
window.__handlers=handlers
window.__makeFrm=doc=>{
 const hd=$('<div class="hd"><b class="ttl"></b><span><span class="ind"></span><span class="bar"></span><button class="primary" style="display:none"></button></span></div>').appendTo(document.body)
 hd.find('.ttl').text(doc.name)
 const primary=hd.find('.primary'),bar=hd.find('.bar'),fields_dict={}
 for(const f of ['craft_overview','craft_drawing','craft_bom','craft_knit','craft_review','craft_seal']){$('<div class="field-l">').text(f).appendTo(document.body);fields_dict[f]={$wrapper:$('<div class="fw">').attr('data-f',f).appendTo(document.body)}}
 return {doc,fields_dict,craft:null,is_new:()=>!!doc.__islocal,is_dirty:()=>false,toggle_display:()=>{},
  scroll_to_field:f=>__log.scrolled.push(f),reload_doc:()=>{__log.reloaded++},set_value:async v=>{__log.set.push(v)},savesubmit:()=>{__log.submitted++},
  add_custom_button:(label,fn,group)=>{__log.buttons.push([group||'',label]);return $('<button class="custom">').text(label).attr('data-group',group||'').appendTo(bar).on('click',fn)},
  page:{set_primary_action:(l,fn)=>{__log.primary.push(l);primary.text(l).off('click').on('click',fn).show()},clear_primary_action:()=>{__log.cleared++;primary.hide()},set_indicator:(l,c)=>{__log.indicator=[l,c];hd.find('.ind').text(l+' · '+c)}}}
}
`
async function open(browser, name, detail, role, doc) {
  const page = await browser.newPage({viewport: {width: 1440, height: 1000}})
  const errors = [], dialogs = []
  page.on('pageerror', e => errors.push(e.message))
  page.on('console', m => { if (m.type() === 'error') errors.push('console: ' + m.text()) })
  page.on('dialog', d => { dialogs.push(d.type() + ':' + d.message()); d.dismiss().catch(() => {}) })
  await page.setContent('<!doctype html><html><head><meta charset="utf-8"><style>' + CSS + '</style></head><body></body></html>')
  await page.addScriptTag({content: jq})
  await page.addScriptTag({content: 'window.__fix=' + JSON.stringify({detail, cad_preview: FIX.cad_preview}) + ';window.__roles=' + JSON.stringify(ROLES[role]) + ';window.__xss=0;'})
  await page.addScriptTag({content: STUB})
  await page.addScriptTag({content: formJs})
  await page.evaluate(async doc => {
    const h = __handlers['Cashmere Revision'], frm = __makeFrm(doc)
    window.__frm = frm
    h.setup && h.setup(frm)
    h.refresh(frm)
  }, doc || {name: detail.revision, docstatus: detail.sealed ? 1 : 0, image_path: detail.image, review_note: detail.review_note})
  await page.waitForFunction(() => __log.indicator || window.__stop, null, {timeout: 1500}).catch(() => {})
  await page.waitForTimeout(100)
  return {page, errors, dialogs, shot: async () => page.screenshot({path: outDir + '/ui-' + name + '.png', fullPage: true})}
}
const log = page => page.evaluate(() => JSON.parse(JSON.stringify(__log)))
const menu = L => L.buttons.filter(b => b[0] === '工艺操作').map(b => b[1])
const browser = await chromium.launch({channel: 'chrome', headless: true})
try {
  const ready = FIX.detail_ready, v1 = FIX.detail_v1, pend = FIX.detail_pending, sealed = FIX.detail_sealed
  // U1 版师打开 C01-V1
  {
    const {page, errors, shot} = await open(browser, 'v1-designer', v1, 'designer')
    await shot()
    const L = await log(page)
    rec('U.1', '版次单脚本加载、刷新无报错，读一次工艺详情', errors.length === 0 && L.calls.filter(c => c[0].endsWith('.detail')).length === 1, `错误 ${errors.join('|') || '无'}；调用 ${JSON.stringify(L.calls.map(c => c[0]))}`)
    const ov = await page.evaluate(() => { const w = document.querySelector('[data-f=craft_overview]'); return {steps: w.querySelectorAll('.cr-step').length, done: w.querySelectorAll('.cr-step.done').length, now: w.querySelectorAll('.cr-step.now').length, pill: w.querySelector('.indicator-pill')?.textContent, todo: w.querySelector('.cr-todo')?.textContent, facts: w.querySelectorAll('.cr-fact').length} })
    const okGates = v1.gates.filter(g => g.ok).length
    rec('U.2', '概览：六关进度（过了的打勾、卡住的高亮）、工艺状态和下一步，标题旁的状态色块', ov.steps === 6 && ov.done === okGates && ov.now === 1 && ov.pill === v1.status && /下一步/.test(ov.todo || '') && L.indicator && L.indicator[0] === v1.status, JSON.stringify(ov) + ' 状态 ' + JSON.stringify(L.indicator))
    await page.locator('.cr-fact').first().click()
    const L2 = await log(page)
    rec('U.3', '概览五个要点，点一下跳到对应页签', ov.facts === 5 && L2.scrolled[0] === 'craft_drawing', `要点 ${ov.facts} 个，点第一个跳到 ${L2.scrolled[0]}`)
    const img = await page.evaluate(() => { const i = document.querySelector('[data-f=craft_drawing] .cr-pic img'); return i ? {src: i.getAttribute('src').slice(0, 26), w: i.naturalWidth} : null })
    const checks = await page.evaluate(() => document.querySelectorAll('[data-f=craft_drawing] .cr-table tbody tr').length)
    rec('U.4', '图纸页签：入档的衣片轮廓图、逐项核对表', img && img.src.startsWith('data:image/svg+xml') && img.w > 0 && checks >= v1.cad.checks.length, `图 ${JSON.stringify(img)}，表格行 ${checks}（核对 ${v1.cad.checks.length} 项）`)
    const want = v1.gates.find(g => !g.ok)
    const expectPrimary = want.key === 'review' && want.state === '待办' ? '送工艺审核' : null
    rec('U.5', '版师看 C01-V1（卡在工艺审核、还没送审）：右上角主按钮「送工艺审核」，没有计划员的用纱草稿和录打样', L.primary.at(-1) === expectPrimary && !menu(L).includes('生成用纱清单草稿') && !menu(L).includes('录入打样实测') && menu(L).includes('按版次尺寸出图') && menu(L).includes('新建改款版次'), `主按钮 ${JSON.stringify(L.primary)}（期望 ${expectPrimary}）；工艺操作 ${JSON.stringify(menu(L))}`)
    await page.close()
  }
  // U2 待封样：版师、计划员、专家
  {
    const {page, errors, shot} = await open(browser, 'ready-designer', ready, 'designer')
    await shot()
    const L = await log(page)
    const boms = await page.evaluate(() => document.querySelectorAll('[data-f=craft_bom] .cr-table tbody tr').length)
    const tix = await page.evaluate(() => document.querySelectorAll('[data-f=craft_review] .cr-table')[0]?.querySelectorAll('tbody tr').length || 0)
    rec('U.6', '用纱、审核与打样页签：每个规格一行、每张审核单一行、打样对照表', boms === ready.boms.length && tix === ready.tickets.length && (await page.evaluate(() => document.querySelectorAll('[data-f=craft_review] .cr-table').length)) === 2, `用纱 ${boms}/${ready.boms.length}，审核单 ${tix}/${ready.tickets.length}`)
    rec('U.7', '版师看待封样的版次：主按钮「封样」', errors.length === 0 && L.primary.at(-1) === '封样' && ready.status === '待封样', `状态 ${ready.status}；主按钮 ${JSON.stringify(L.primary)}；工艺操作 ${JSON.stringify(menu(L))}`)
    await page.locator('.hd .primary').click()
    await page.waitForSelector('.stub-dialog', {timeout: 2000}).catch(() => {})
    const dlg = await page.evaluate(() => { const d = document.querySelector('.stub-dialog'); return d ? {title: d.querySelector('.stub-title').textContent, rows: d.querySelectorAll('.cr-table tr').length, text: d.innerText} : null })
    const passed = ready.tickets.filter(t => t.current && t.state === '专家通过').pop()
    await page.locator('.stub-dialog .stub-primary').click().catch(() => {})
    await page.waitForTimeout(100)
    const L2 = await log(page)
    rec('U.8', '封样弹框：前几关和商品图、版师意见逐项打勾，版师意见预填通过的审核单号；确定后写入并提交版次单', dlg && dlg.rows >= 6 && passed && dlg.text.includes(passed.ticket) && L2.set.length === 1 && L2.set[0].review_note.includes(passed.ticket) && L2.submitted === 1, `弹框 ${JSON.stringify(dlg && {title: dlg.title, rows: dlg.rows})}；写入 ${JSON.stringify(L2.set)}；提交 ${L2.submitted} 次`)
    await page.close()
  }
  for (const [id, key, role, label, wantMenu, notMenu] of [
    ['U.9', 'detail_planner', 'planner', '计划员', ['录入打样实测', '重新核对'], ['按版次尺寸出图', '同步图纸入档', '新建改款版次']],
    ['U.10', 'detail_expert', 'expert', '专家', ['重新核对'], ['按版次尺寸出图', '同步图纸入档', '新建改款版次', '送工艺审核', '录入打样实测', '生成用纱清单草稿']],
  ]) {
    const d = FIX[key]
    const {page, errors, shot} = await open(browser, role, d, role)
    await shot()
    const L = await log(page)
    rec(id, `${label}看待封样的版次：没有主按钮（封样是版师的事），工艺操作只有自己能做的`, errors.length === 0 && L.primary.length === 0 && L.cleared >= 1 && wantMenu.every(x => menu(L).includes(x)) && notMenu.every(x => !menu(L).includes(x)), `主按钮 ${JSON.stringify(L.primary)}，清掉标准提交 ${L.cleared} 次；工艺操作 ${JSON.stringify(menu(L))}；错误 ${errors.join('|') || '无'}`)
    await page.close()
  }
  // U3 待确认预览
  {
    const {page, errors, shot} = await open(browser, 'pending', pend, 'designer')
    const L = await log(page)
    const listed = await page.evaluate(() => document.querySelectorAll('[data-f=craft_drawing] [data-act=candidate]').length)
    await page.locator('.hd .primary').click()
    await page.waitForSelector('.stub-dialog', {timeout: 2000}).catch(() => {})
    await shot()
    const dlg = await page.evaluate(() => { const d = document.querySelector('.stub-dialog'); if (!d) return null; const i = d.querySelector('img'); return {img: !!i && i.getAttribute('src').startsWith('data:image/svg+xml') && i.naturalWidth > 0, rows: d.querySelectorAll('table tbody tr').length, primary: d.querySelector('.stub-primary')?.textContent, secondary: d.querySelector('.stub-secondary')?.textContent} })
    await page.locator('.stub-dialog .stub-primary').click().catch(() => {})
    await page.waitForTimeout(100)
    const L2 = await log(page)
    const commit = L2.calls.find(c => c[0].endsWith('.cad_commit'))
    const token = pend.cad.live.pending.at(-1).token
    rec('U.11', '有待确认预览：主按钮「确认图纸预览」，图纸页签列出预览；弹框有预览图和核对表，确认后提交这条预览并刷新', errors.length === 0 && L.primary.at(-1) === '确认图纸预览' && listed === pend.cad.live.pending.length && dlg && dlg.img && dlg.rows > 0 && dlg.primary === '确认提交并导出' && dlg.secondary === '放弃这条预览' && commit && commit[1].token === token && L2.reloaded === 1, `主按钮 ${JSON.stringify(L.primary)}；预览 ${listed} 条；弹框 ${JSON.stringify(dlg)}；提交 ${JSON.stringify(commit)}；刷新 ${L2.reloaded}`)
    await page.close()
  }
  // U4 已封样
  {
    const {page, errors, shot} = await open(browser, 'sealed', sealed, 'designer')
    await shot()
    const L = await log(page)
    const txt = await page.evaluate(() => document.querySelector('[data-f=craft_overview]').innerText)
    const done = await page.evaluate(() => document.querySelectorAll('[data-f=craft_overview] .cr-step.done').length)
    rec('U.12', '已封样：概览写已封样、六关全勾，没有主按钮，工艺操作只剩新建改款版次', errors.length === 0 && txt.includes('已封样') && done === 6 && L.primary.length === 0 && JSON.stringify(menu(L)) === JSON.stringify(['新建改款版次', '重新核对']) && L.indicator[0] === '已封样' && L.indicator[1] === 'green', `六关打勾 ${done}；主按钮 ${JSON.stringify(L.primary)}；工艺操作 ${JSON.stringify(menu(L))}；状态 ${JSON.stringify(L.indicator)}`)
    await page.close()
  }
  // U5 销售、新建
  {
    const {page, errors} = await open(browser, 'sales', ready, 'sales')
    const L = await log(page)
    rec('U.13', '销售打开版次单：不调工艺接口，也不出工艺内容', errors.length === 0 && L.calls.length === 0 && (await page.evaluate(() => document.querySelector('[data-f=craft_overview]').innerHTML)) === '', `调用 ${JSON.stringify(L.calls)}`)
    await page.close()
    const fresh = await open(browser, 'new', ready, 'designer', {name: 'new-cashmere-revision-1', __islocal: 1, docstatus: 0})
    const L2 = await log(fresh.page)
    rec('U.14', '还没保存的新版次单：不调工艺接口，提示从来源版改款', L2.calls.length === 0 && (await fresh.page.evaluate(() => document.querySelector('[data-f=craft_overview]').innerText)).includes('新建改款版次'), `调用 ${JSON.stringify(L2.calls)}`)
    await fresh.page.close()
  }
  // U6 转义
  {
    const X = '<img src=x onerror=window.__xss++>'
    const d = JSON.parse(JSON.stringify(ready))
    d.revision = X; d.review_note = X; d.image = X; d.status = X; d.owner = X
    for (const g of d.gates) { g.why = [X]; g.lines = [X]; g.state = X; g.owner = X; g.todo = X; g.title = X; g.ok = false; g.ticket = X }
    d.gates[0].ok = true
    d.cad.checks.forEach(c => { c.name = X; c.target = X; c.actual = X })
    d.cad.history.forEach(h => { h.message = X; h.author = X; h.at = X; h.n = X })
    d.cad.files = [X + '.dxf']; d.cad.revision = X; d.cad.synced = X; d.cad.area = X; d.cad.offline = X
    if (d.cad.live) d.cad.live.pending = [{token: X, message: X, author: X}]
    d.boms.forEach(b => { b.yarn = X; b.item = X; b.bom = X; b.state = X; b.grams = X; b.source_grams = X; b.steps = [{name: X, minutes: 1, station: X}] })
    d.tickets.forEach(t => { t.ticket = X; t.opinion = X; t.state = X; t.at = X })
    d.sample.note = X; d.sample.weight = X
    d.knit = {gauge: X, wales: 1, courses: 1, sheet: {ok: false, shape: X, shape_from: X, sample: X, sizes: [X, 'M'], warn: [X], notes: [X], summary: X,
      density: {gauge: X, wales: X, courses: X, rib: X, demo: false, rib_from: X},
      inputs: [{label: X, values: {[X]: X, M: X}, origin: X}],
      pieces: [{name: X, count: X, rows: [{label: X, values: {[X]: X, M: X}}]}]}}
    const {page, errors, dialogs, shot} = await open(browser, 'xss', d, 'designer', {name: 'C01-V3', docstatus: 0})
    await shot()
    const injected = await page.evaluate(() => document.querySelectorAll('img[src="x"]').length)
    const fired = await page.evaluate(() => window.__xss)
    rec('U.15', '文本和数字字段都转义（款版、意见、审核单、图纸历史、核对项、预览说明、用纱、打样、排针单等）', injected === 0 && fired === 0 && dialogs.length === 0, `生成的 <img src=x> ${injected} 个，触发 ${fired} 次，错误 ${errors.join('|') || '无'}`)
    await page.close()
  }
  // U7 列表
  {
    const page = await browser.newPage()
    await page.setContent('<!doctype html><meta charset="utf-8">')
    await page.addScriptTag({content: 'window.frappe={listview_settings:{}}'})
    await page.addScriptTag({content: listJs})
    const got = await page.evaluate(() => { const s = frappe.listview_settings['Cashmere Revision']; return {draft: s.has_indicator_for_draft, fields: s.add_fields, a: s.get_indicator({craft_status: '待送审', docstatus: 0}), b: s.get_indicator({craft_status: '已封样', docstatus: 1}), c: s.get_indicator({craft_status: '退回修改', docstatus: 0}), e: s.get_indicator({docstatus: 0})} })
    rec('U.16', '版次列表：状态色块用工艺状态（待办橙、已封样绿、退回红），草稿也显示，点色块按状态筛选', got.draft && got.fields.includes('craft_status') && got.a[0] === '待送审' && got.a[1] === 'orange' && got.a[2] === 'craft_status,=,待送审' && got.b[1] === 'green' && got.c[1] === 'red' && got.e[1] === 'gray', JSON.stringify(got))
    await page.close()
  }
} catch (e) {
  rec('U.x', '页面测试异常', false, e.stack || String(e))
} finally {
  await browser.close()
  console.log('UI_RESULTS=' + JSON.stringify(results))
}
"""


# =====================================================================
# 宿主机：起停制版服务、跑 ERP 进程（带宿主机回调）、跑页面、汇总。
# =====================================================================


def docker_py(source, timeout=120):
    r = subprocess.run(
        ["docker", "exec", "-i", "-w", BENCH + "/sites", CONTAINER, BENCH + "/env/bin/python", "-"],
        input=source,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-800:])
    return r.stdout


def erp_counts():
    out = docker_py(
        f"""import frappe,json
frappe.init({SITE!r})
frappe.connect()
try:
    print("COUNTS="+json.dumps({{t: frappe.db.count(t) for t in {COUNTED!r}}}|{{"revisions": sorted(frappe.get_all("Cashmere Revision", pluck="name"))}}, ensure_ascii=False))
finally:
    frappe.db.rollback()
    frappe.destroy()
"""
    )
    return json.loads(out.split("COUNTS=")[-1])


def listening(port):
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


class Cad:
    def __init__(self, home, port, log):
        self.home, self.port, self.log = home, port, log
        self.proc = None

    def start(self):
        if listening(self.port):
            raise RuntimeError(f"端口 {self.port} 已被占用，换 CRAFT_E2E_PORT")
        env = dict(os.environ, ORDOS_CAD_HOME=str(self.home), ORDOS_CAD_PORT=str(self.port))
        self.proc = subprocess.Popen(
            [str(PY), "-B", "-m", "services.cad"],
            cwd=ROOT,
            env=env,
            stdout=open(self.log, "w"),
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        for _ in range(150):
            if self.proc.poll() is not None:
                raise RuntimeError("制版服务没起来：" + Path(self.log).read_text()[-600:])
            if listening(self.port) and (self.home / "token").exists():
                return (self.home / "token").read_text().strip()
            time.sleep(0.2)
        raise RuntimeError("制版服务 30 秒内没起来")

    def stop(self):
        if not self.proc:
            return True
        if self.proc.poll() is None:
            self.proc.send_signal(signal.SIGTERM)
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(5)
        return self.proc.poll() is not None and not listening(self.port)


def host_action(req, home, backup):
    """ERP 进程在事务中途请宿主机做的事：手改工程文件、藏起工程目录、看工程在不在。"""
    rev = req.get("rev", "")
    if not re.fullmatch(r"C\d{2}-V\d{1,3}", rev):
        return {"error": "款版编号不对"}
    project = home / "projects" / rev
    if req["cmd"] == "exists":
        return {"exists": project.exists()}
    if req["cmd"] == "repo_file":
        f = (ROOT / req.get("path", "")).resolve()
        return {"exists": ROOT in f.parents and f.is_file()}
    if req["cmd"] == "hand_edit":
        f = project / "pattern/main.val"
        raw = f.read_text()
        backup[rev] = raw
        cut = raw.rstrip().rfind("</")
        f.write_text(raw[:cut] + "<!-- e2e：有人在制版软件外直接改了文件 -->\n" + raw[cut:])
        return {"file": str(f.relative_to(home))}
    if req["cmd"] == "hand_restore":
        (project / "pattern/main.val").write_text(backup.pop(rev))
        return {"ok": True}
    if req["cmd"] == "hide":
        project.rename(project.with_name(rev + ".hidden"))
        return {"ok": True}
    if req["cmd"] == "unhide":
        project.with_name(rev + ".hidden").rename(project)
        return {"ok": True}
    return {"error": "未知动作"}


def run_erp(cfg, home, timeout=900):
    """把本文件源码送进容器执行 erp_main(cfg)。第一行是源码（base64），之后 stdin 用来回答宿主机回调。"""
    boot = "import sys,base64,json;g={'__name__':'craft_e2e_erp','__file__':'/tmp/craft_e2e/tests/craft_e2e.py'};exec(compile(base64.b64decode(sys.stdin.readline()).decode(),'craft_e2e.py','exec'),g);g['erp_main'](json.loads(sys.stdin.readline()))"
    proc = subprocess.Popen(
        ["docker", "exec", "-i", "-w", BENCH + "/sites", CONTAINER, BENCH + "/env/bin/python", "-u", "-c", boot],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )
    err = []
    threading.Thread(target=lambda: err.extend(proc.stderr), daemon=True).start()
    timer = threading.Timer(timeout, proc.kill)
    timer.start()
    proc.stdin.write(base64.b64encode(Path(__file__).read_bytes()).decode() + "\n")
    proc.stdin.write(json.dumps(cfg) + "\n")
    proc.stdin.flush()
    results, fixtures, backup, done = [], {}, {}, False
    try:
        for line in proc.stdout:
            kind, _, body = line.rstrip("\n").partition("\t")
            if kind == "R":
                r = json.loads(body)
                results.append(r)
                print(f"  {'通过' if r['ok'] else '失败' if r['level'] == '必测' else '注意'}  {r['id']:<7} {r['title']}", flush=True)
            elif kind == "F":
                f = json.loads(body)
                fixtures[f["name"]] = f["data"]
            elif kind == "H":
                try:
                    reply = host_action(json.loads(body), home, backup)
                except Exception as exc:  # noqa: BLE001
                    reply = {"error": str(exc)}
                proc.stdin.write(json.dumps(reply, ensure_ascii=False) + "\n")
                proc.stdin.flush()
            elif kind == "DONE":
                done = True
            elif line.strip():
                print("  [erp] " + line.rstrip(), flush=True)
        proc.wait()
    finally:
        timer.cancel()
        # 中途出错时把手改的文件还原，免得影响后面的检查（临时目录最后会删掉）
        for rev, raw in backup.items():
            (home / "projects" / rev / "pattern/main.val").write_text(raw)
    tail = "".join(err)[-1500:]
    if not done or proc.returncode:
        results.append(dict(id="0.x", title="ERP 进程正常结束", ok=False, level="必测", detail=f"退出码 {proc.returncode}：{tail}"))
    return results, fixtures


def jquery(work):
    path = work / "jquery.min.js"
    if path.exists():
        return path
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:8190/assets/frappe/node_modules/jquery/dist/jquery.min.js", headers={"Host": SITE}
        )
        path.write_bytes(urllib.request.urlopen(req, timeout=15).read())
    except Exception:  # noqa: BLE001
        out = subprocess.run(
            ["docker", "exec", CONTAINER, "cat", BENCH + "/apps/frappe/node_modules/jquery/dist/jquery.min.js"],
            capture_output=True,
            check=True,
        ).stdout
        path.write_bytes(out)
    return path


def page_js(work, src):
    """页面脚本取容器里部署的那份（和 ERP 部分跑的服务端代码同一版）；取不到才用本机源码。"""
    inner = BENCH + "/apps/cashmere_hub/" + str(src).split("apps/cashmere_hub/", 1)[1]
    got = subprocess.run(["docker", "exec", CONTAINER, "cat", inner], capture_output=True)
    if got.returncode == 0 and got.stdout:
        path = work / src.name
        path.write_bytes(got.stdout)
        return path, f"容器里部署的 {src.name}"
    return src, f"本机源码 {src.name}"


def run_ui(work, fixtures):
    need = {"detail_ready", "detail_pending", "detail_planner", "detail_expert", "detail_sealed", "detail_v1", "cad_preview"}
    miss = sorted(need - set(fixtures))
    if miss:
        return [dict(id="U.0", title="页面测试数据齐全", ok=False, level="必测", detail=f"ERP 部分没抓到 {miss}，页面测试跳过")]
    fix = work / "fixtures.json"
    fix.write_text(json.dumps(fixtures, ensure_ascii=False))
    harness = work / "harness.mjs"
    harness.write_text(HARNESS)
    js, where = page_js(work, FORM_JS)
    lst, where2 = page_js(work, LIST_JS)
    print(f"  页面脚本：{where}、{where2}")
    r = subprocess.run(
        ["node", str(harness), PLAYWRIGHT.as_uri(), str(jquery(work)), str(js), str(lst), str(fix), str(work)],
        capture_output=True,
        text=True,
        timeout=300,
        cwd=work,
    )
    if "UI_RESULTS=" not in r.stdout:
        return [dict(id="U.x", title="页面测试跑完", ok=False, level="必测", detail=(r.stderr or r.stdout)[-1500:])]
    results = json.loads(r.stdout.split("UI_RESULTS=")[-1].strip().splitlines()[0])
    for x in results:
        print(f"  {'通过' if x['ok'] else '失败' if x['level'] == '必测' else '注意'}  {x['id']:<7} {x['title']}", flush=True)
    return results


def versions():
    """被测代码的指纹：本机文件的 sha256 前 12 位，以及容器里那份是否一致（应用代码是拷进容器的）。"""
    import hashlib

    out = {}
    for rel in (
        "services/cad.py",
        "apps/cashmere_hub/cashmere_hub/craft.py",
        "apps/cashmere_hub/cashmere_hub/knit.py",
        "apps/cashmere_hub/cashmere_hub/knit_rules.json",
        "apps/cashmere_hub/cashmere_hub/bridge.py",
        "apps/cashmere_hub/cashmere_hub/cashmere_hub/doctype/cashmere_revision/cashmere_revision.py",
        "apps/cashmere_hub/cashmere_hub/cashmere_hub/doctype/cashmere_revision/cashmere_revision.js",
        "apps/cashmere_hub/cashmere_hub/cashmere_hub/doctype/cashmere_revision/cashmere_revision_list.js",
    ):
        mine = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()[:12]
        if rel.startswith("apps/"):
            inner = BENCH + "/apps/cashmere_hub/" + rel.split("apps/cashmere_hub/", 1)[1]
            got = subprocess.run(["docker", "exec", CONTAINER, "cat", inner], capture_output=True).stdout
            mine += "" if hashlib.sha256(got).hexdigest()[:12] == mine else "（容器里不一样）"
        out[rel] = mine
    return out


def width(s):
    return sum(2 if ord(c) > 0x2E7F else 1 for c in s)


def pad(s, n):
    return s + " " * max(0, n - width(s))


def main():
    os.chdir(ROOT)
    port = int(os.getenv("CRAFT_E2E_PORT", "18797"))
    if port in PROTECTED_PORTS:
        sys.exit("不能用正式服务的端口")
    given = os.getenv("CRAFT_E2E_DIR")
    work = Path(given).resolve() if given else Path(tempfile.mkdtemp(prefix="craft-e2e-"))
    work.mkdir(parents=True, exist_ok=True)
    home = work / "cadhome"
    real = (ROOT / "var/cad").resolve()
    if home.resolve() == real or real in home.resolve().parents:
        sys.exit("临时制版目录不能在 var/cad 里")
    if home.exists():
        shutil.rmtree(home)
    down = port + 1
    if listening(down):
        sys.exit(f"端口 {down} 有服务在听，测「制版服务停了」要用一个空端口")
    results, fixtures = [], {}
    cad = Cad(home, port, work / "cad.log")
    print(f"工作目录 {work}，临时制版目录 {home}，端口 {port}")
    tested = versions()
    print("被测代码：" + "，".join(f"{k.rsplit('/', 1)[-1]} {v}" for k, v in tested.items()))
    before = erp_counts()
    try:
        token = cad.start()
        print(f"制版服务已起（pid {cad.proc.pid}）")
        cfg = dict(
            site=SITE,
            url=f"http://host.docker.internal:{port}/cad",
            down_url=f"http://host.docker.internal:{down}/cad",
            token=token,
            home=str(home),
        )
        print("ERP 部分（单进程，结束回滚）：")
        r, fixtures = run_erp(cfg, home)
        results += r
    except Exception as exc:  # noqa: BLE001
        results.append(dict(id="0.x", title="准备环境", ok=False, level="必测", detail=str(exc)[-1500:]))
    finally:
        stopped = cad.stop()
        shutil.rmtree(home, ignore_errors=True)
    after = erp_counts()
    results.append(dict(id="10.2", title="临时制版服务已停（按自己的 pid）", ok=stopped, level="必测", detail=f"pid {cad.proc and cad.proc.pid}，端口 {port} 在听={listening(port)}"))
    results.append(dict(id="10.3", title="临时制版目录已删", ok=not home.exists(), level="必测", detail=str(home)))
    diff = {k: (before[k], after[k]) for k in before if before[k] != after[k]}
    results.append(dict(id="10.4", title="ERP 没留下新单（版次、料号、用纱清单、审核单、待办等行数前后一致）", ok=not diff, level="必测", detail=f"前 {before}；变化 {diff or '无'}"))
    print("页面部分（无头 Chrome）：")
    try:
        results += run_ui(work, fixtures)
    except Exception as exc:  # noqa: BLE001
        results.append(dict(id="U.x", title="页面测试跑完", ok=False, level="必测", detail=str(exc)[-1500:]))
    (work / "report.json").write_text(json.dumps(dict(versions=tested, results=results), ensure_ascii=False, indent=1))

    print("\n" + pad("编号", 8) + pad("结果", 6) + pad("级别", 6) + "步骤")
    for r in results:
        mark = "通过" if r["ok"] else "失败"
        print(pad(r["id"], 8) + pad(mark, 6) + pad(r["level"], 6) + r["title"])
    bad = [r for r in results if not r["ok"]]
    if bad:
        print("\n未通过的说明：")
        for r in bad:
            print(f"- {r['id']} [{r['level']}] {r['title']}\n    {r['detail']}")
    hard = [r for r in bad if r["level"] == "必测"]
    drop = not given and os.getenv("CRAFT_E2E_KEEP") != "1"
    print(
        f"\n共 {len(results)} 项：通过 {sum(r['ok'] for r in results)}，必测失败 {len(hard)}，观察未过 {len(bad) - len(hard)}。"
        + ("工作目录已删（CRAFT_E2E_KEEP=1 可保留报告和截图）" if drop else f"报告 {work / 'report.json'}，截图 {work}/ui-*.png")
    )
    if drop:
        shutil.rmtree(work, ignore_errors=True)
    sys.exit(1 if hard else 0)


if __name__ == "__main__":
    main()
