"""制版软件接进 ERP 工艺台：garment-cad-mcp（Valentina）的本机服务。

每个 ERP 款版一个制版工程：var/cad/projects/<款版>。新版次从来源版的工程复制，
按 ERP 版次单上的尺寸做成「预览」，版师在 ERP 工艺台看过预览图后确认才提交，
提交后导出 AAMA DXF。AI 经 MCP 做的预览也排在同一个工程里，同样等版师确认。

ERP 容器经 host.docker.internal 调本服务，只接固定动作，带口令（var/cad/token）。
python -m services.cad           启动服务（127.0.0.1:18767）
服务器上跑在单独的容器里，只给 ERP 那个网络用（scenarios/cashmere_factory/cad-server.sh），监听地址由 ORDOS_CAD_BIND 定。
"""
from pathlib import Path
import json, math, os, re, secrets, shutil, tempfile, threading
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT / "demo/garment-cad-mcp"
HOME = Path(os.getenv("ORDOS_CAD_HOME") or ROOT / "var/cad")
PROJECTS = HOME / "projects"
TOKEN = HOME / "token"
os.environ.setdefault(
    "GARMENTCAD_VALENTINA_COMMAND", str(REPO / "scripts/valentina-command-host.sh")
)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from garmentcad.models import Operation, OperationDomain  # noqa: E402
from garmentcad.project import Project  # noqa: E402
from garmentcad.recipes import qualification_snapshot  # noqa: E402

# ERP 尺寸（毫米）↔ 制版工程里的变量（厘米）。改这四个变量就是改版。
VARS = {
    "#BodyLength": ("length_mm", "衣长"),
    "#HalfChest": ("width_mm", "半胸宽"),
    "#SleeveLength": ("sleeve_mm", "袖长"),
    "#SleeveTop": ("top_mm", "袖顶宽"),
}
NAMES = {"Front": "前片", "Back": "后片", "LeftSleeve": "左袖", "RightSleeve": "右袖"}
NAME = re.compile(r"^C\d{2}-V\d{1,3}$")
TOKEN_FORM = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
LOCK = threading.Lock()


def _ops(spec):
    """平针落肩圆领的四片：前后片、两只袖。尺寸全部挂在四个变量上。"""
    ops = []

    def op(domain, action, **args):
        ops.append(Operation(domain=domain, action=action, arguments=args))

    for var, (key, label) in VARS.items():
        op(
            OperationDomain.MEASUREMENTS,
            "measurement.increment_set",
            name=var,
            formula=f"{spec[key] / 10:g}",
            description=label + " cm",
        )

    def point(alias, start, angle, length):
        op(
            OperationDomain.PATTERN,
            "pattern.end_line",
            alias=alias,
            base_point={"alias": start},
            angle_deg=angle,
            formula_length=str(length),
        )
        return alias

    def panel(label, x0, depth):
        origin = point(label + ".O", "A", 0, x0)

        def xy(key, x, y):
            base = point(f"{label}.{key}X", origin, 0, x) if x != "0" else origin
            return point(f"{label}.{key}", base, 270, y) if y != "0" else base

        if depth:
            arm = "2+#SleeveTop/2"
            outline = [xy("L", "0", "2")]
            for i in range(13):
                a = i * math.pi / 12
                outline.append(
                    xy(f"N{i}", f"#HalfChest/2-{9 * math.cos(a):.5f}", f"{depth * math.sin(a):.5f}")
                )
            outline += [
                xy("R", "#HalfChest", "2"),
                xy("RA", "#HalfChest", arm),
                xy("RH", "#HalfChest", "#BodyLength"),
                xy("LH", "0", "#BodyLength"),
                xy("LA", "0", arm),
            ]
        else:
            outline = [
                origin,
                xy("R", "#SleeveTop", "0"),
                xy("RH", "#SleeveTop-10", "#SleeveLength"),
                xy("LH", "10", "#SleeveLength"),
            ]
        op(
            OperationDomain.PATTERN,
            "pattern.piece",
            alias=label,
            name=label,
            short_name=label,
            seam_allowance=False,
            nodes=[{"object": {"alias": a}, "type": "point"} for a in outline],
        )

    for label, x0, depth in [
        ("Front", "1", 8.5),
        ("Back", "#HalfChest+9", 2.5),
        ("LeftSleeve", "2*#HalfChest+18", 0),
        ("RightSleeve", "2*#HalfChest+#SleeveTop+28", 0),
    ]:
        panel(label, x0, depth)
    return ops


def _path(rev):
    if not NAME.match(rev or ""):
        raise ValueError("款版编号不对")
    return PROJECTS / rev


def _variables(path):
    root = ET.parse(path / "pattern/main.val").getroot()
    return {
        x.get("name"): float(x.get("formula"))
        for x in root.iter("increment")
        if x.get("name") in VARS
    }


def _area(points):
    return abs(
        sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))
    ) / 2


def _pieces(path):
    out = {}
    for p in qualification_snapshot(path)["pieces"]:
        pts = [(n["x_mm"], n["y_mm"]) for n in p["contour"]]
        xs, ys = [x for x, _ in pts], [y for _, y in pts]
        out[p["alias"]] = dict(
            points=[[round(x, 2), round(y, 2)] for x, y in pts],
            width=round(max(xs) - min(xs), 2),
            height=round(max(ys) - min(ys), 2),
            area_m2=round(_area(pts) / 1e6, 5),
            edges=[round(math.dist(a, b), 2) for a, b in zip(pts, pts[1:] + pts[:1])],
        )
    return out


def _checks(pieces, spec):
    """图纸尺寸对 ERP 版次单。目标值都由四个尺寸推出，允差 0.5 mm。"""
    rows = []

    def check(name, target, actual):
        rows.append(
            dict(name=name, target=target, actual=actual, ok=actual is not None and abs(actual - target) <= 0.5)
        )

    for key in ("Front", "Back"):
        p = pieces.get(key)
        check(NAMES[key] + "宽（半胸宽）", spec["width_mm"], p and p["width"])
        check(NAMES[key] + "长（衣长）", spec["length_mm"], p and p["height"])
    for key in ("LeftSleeve", "RightSleeve"):
        p = pieces.get(key)
        check(NAMES[key] + "顶宽", spec["top_mm"], p and p["width"])
        check(NAMES[key] + "长", spec["sleeve_mm"], p and p["height"])
    f, b = pieces.get("Front"), pieces.get("Back")
    if f and b:
        # 袖窿：前后片侧边最上面一段（肩点到袖窿底）相加要等于袖顶宽，袖子才装得上。
        def arm(p):
            right = max(x for x, _ in p["points"])
            ys = sorted(y for x, y in p["points"] if abs(x - right) < 0.5)
            return ys[1] - ys[0] if len(ys) > 1 else 0

        check("前后袖窿合计 = 袖顶宽", spec["top_mm"], round(arm(f) + arm(b), 2))
    check("衣片数", 4, len(pieces))
    return rows


def svg(pieces, ghost=None):
    """衣片轮廓图。ghost 是改版前的轮廓，画成虚线叠在下面。"""
    every = [pt for src in (pieces, ghost or {}) for p in src.values() for pt in p["points"]]
    x0, y0 = min(x for x, _ in every) - 40, min(y for _, y in every) - 90
    w, h = max(x for x, _ in every) - x0 + 40, max(y for _, y in every) - y0 + 110
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0:.0f} {y0:.0f} {w:.0f} {h:.0f}" font-family="sans-serif">',
        f'<rect x="{x0:.0f}" y="{y0:.0f}" width="{w:.0f}" height="{h:.0f}" fill="#faf8f4"/>',
    ]
    for key, p in pieces.items():
        pts = " ".join(f"{x},{y}" for x, y in p["points"])
        xs = [x for x, _ in p["points"]]
        ys = [y for _, y in p["points"]]
        cx, bottom = (min(xs) + max(xs)) / 2, max(ys)
        out.append(f'<polygon points="{pts}" fill="#e4d5bf" fill-opacity=".75" stroke="#665543" stroke-width="3"/>')
        out.append(
            f'<text x="{cx:.0f}" y="{min(ys) - 30:.0f}" text-anchor="middle" font-size="34" fill="#3d342e">{NAMES.get(key, key)}</text>'
            f'<text x="{cx:.0f}" y="{bottom + 50:.0f}" text-anchor="middle" font-size="30" fill="#3d342e">{p["width"]:g} × {p["height"]:g} mm</text>'
        )
    # 改前轮廓压在上面画虚线，改了哪里一眼看得出。
    for key, p in (ghost or {}).items():
        pts = " ".join(f"{x},{y}" for x, y in p["points"])
        out.append(f'<polygon points="{pts}" fill="none" stroke="#a3402f" stroke-width="4" stroke-dasharray="16 10"/>')
    return "\n".join(out + ["</svg>"])


def _registered(dxf):
    """ERP 版次单登记的 DXF（12 月 12 日那版）：读出各片外框，和工程现图对照。"""
    path = (ROOT / dxf).resolve() if dxf else None
    if not path or ROOT not in path.parents or path.suffix.lower() != ".dxf" or not path.exists():
        return None
    import ezdxf

    doc = ezdxf.readfile(path)
    dims = {}
    for block in doc.blocks:
        for line in block.query("POLYLINE LWPOLYLINE"):
            if line.dxftype() == "LWPOLYLINE":
                pts = [tuple(p) for p in line.get_points(format="xy")]
            else:
                pts = [tuple(p)[:2] for p in line.points()]
            if pts:
                xs, ys = [x for x, _ in pts], [y for _, y in pts]
                dims[block.name] = [round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1)]
    return dict(file=dxf, pieces=dims)


def _history(path):
    rows = []
    for f in sorted((path / ".garmentcad/revisions").glob("*.json"), key=lambda f: int(f.stem)):
        r = json.loads(f.read_text())
        rows.append(
            dict(n=r["number"], author=r.get("author"), message=r.get("message") or "", at=r.get("committed_at"), hash=r.get("content_hash"))
        )
    return rows


def _pending(path):
    rows = []
    for f in (path / ".garmentcad/changesets").glob("*.json"):
        c = json.loads(f.read_text())
        if c.get("status") != "preview":
            continue
        rows.append(
            dict(
                token=c["id"],
                author=c.get("author"),
                message=c.get("message") or "",
                at=c.get("created_at"),
                base=int(c.get("base_revision") or 0),
                changes=[
                    dict(name=o["arguments"].get("name"), formula=o["arguments"].get("formula"))
                    for o in c.get("operations", [])
                    if o.get("action") == "measurement.increment_set"
                ],
                ops=len(c.get("operations", [])),
            )
        )
    return sorted(rows, key=lambda r: r["at"] or "")


def _tidy(path):
    """基准版本已经落后的预览再也提交不了，作废掉，免得卡住出图。"""
    current = Project.open(path).current_revision
    for p in _pending(path):
        if p["base"] != current:
            Project.open(path).discard(p["token"])


def _token(path, token):
    if not TOKEN_FORM.match(str(token or "")) or token not in {p["token"] for p in _pending(path)}:
        raise ValueError("这条预览已经处理过、过期或不存在")
    return token


def _commit(project, ops, message, author):
    preview = project.preview(operations=ops, message=message, author=author)
    if not preview.ok:
        project.discard(preview.preview_token)  # 没通过的预览不留在工程里
        raise ValueError("制版软件拒绝这次改动：" + str(preview.summary.issues)[:300])
    project.commit(preview.preview_token)


def _ensure(rev, spec, source=None, author="版师", build=True):
    """没有工程就建：有来源版工程从它复制（保留历史），否则按四个尺寸从零打版。
    build=False（AI 提请）时不从零打版：那一步会直接提交，要版师自己点。"""
    path = _path(rev)
    if path.exists():
        return path, None
    PROJECTS.mkdir(parents=True, exist_ok=True)
    if source and _path(source).exists():
        shutil.copytree(_path(source), path, ignore=shutil.ignore_patterns("project.lock"))
        for f in (path / ".garmentcad/changesets").glob("*.json"):
            c = json.loads(f.read_text())
            if c.get("status") == "preview":  # 来源版没确认的预览不带过来
                c["status"] = "discarded"
                f.write_text(json.dumps(c, ensure_ascii=False, indent=2))
        manifest = json.loads((path / "garment.json").read_text())
        manifest["name"] = rev
        (path / "garment.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
        return path, f"从 {source} 的制版工程复制"
    if not build:
        raise ValueError(f"{rev} 还没有制版工程，请版师先在 ERP 版次单点「按版次尺寸出图」")
    # 先在旁边的临时目录打好再挪过去：打版失败不留半个工程。
    work = PROJECTS / f".{rev}.{secrets.token_hex(4)}"
    try:
        _commit(Project.create(work, name=rev), _ops(spec), f"{rev} 按版次尺寸打版", author)
        work.rename(path)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return path, "按版次尺寸从零打版"


def _image_ok(image):
    """版次单登记的商品图在本机在不在（相对仓库根目录）。没登记时不判断。"""
    if not image:
        return None
    path = (ROOT / image).resolve()
    return ROOT in path.parents and path.is_file()


def state(rev, spec, dxf=None, image=None):
    path = _path(rev)
    if not path.exists():
        return dict(exists=False, revision=rev, image_ok=_image_ok(image))
    _tidy(path)
    project = Project.open(path)
    st = project.status()
    pieces = _pieces(path)
    variables = _variables(path)
    drift = [
        dict(name=VARS[k][1], cad=variables.get(k, 0) * 10, erp=spec[VARS[k][0]])
        for k in VARS
        if abs(variables.get(k, 0) * 10 - spec[VARS[k][0]]) > 0.01
    ]
    exports = sorted(path.glob(".garmentcad/changesets/*/artifacts/exports/*.dxf"), key=lambda f: f.stat().st_mtime)
    current = project.current_revision
    return dict(
        exists=True,
        revision=rev,
        project=str(path.relative_to(ROOT)) if ROOT in path.parents else str(path),
        cad_revision=current,
        hash=st["content_hash"],
        modified_outside=st["externally_modified"],
        variables={VARS[k][1]: v for k, v in variables.items()},
        drift=drift,
        pieces={k: {x: v[x] for x in ("width", "height", "area_m2")} for k, v in pieces.items()},
        area_m2=round(sum(p["area_m2"] for p in pieces.values()), 5),
        checks=_checks(pieces, spec),
        history=_history(path),
        pending=_pending(path),
        exported=exports[-1].name if exports else None,
        registered=_registered(dxf),
        image_ok=_image_ok(image),
        svg=svg(pieces),
    )


def preview(rev, spec, source=None, author="版师", build=True):
    """按 ERP 尺寸生成一条待确认的改版预览；只预览不提交。"""
    path, made = _ensure(rev, spec, source, author, build)
    _tidy(path)
    project = Project.open(path)
    variables = _variables(path)
    waiting = [p for p in _pending(path) if p["changes"]]
    if waiting:
        return dict(state(rev, spec), made=made, token=None, note=f"已有 {len(waiting)} 条改版预览等版师确认，先处理那条")
    changes = [
        (k, variables.get(k), spec[VARS[k][0]] / 10)
        for k in VARS
        if variables.get(k) is None or abs(variables[k] - spec[VARS[k][0]] / 10) > 1e-6
    ]
    if not changes:
        return dict(state(rev, spec), made=made, token=None, note="图纸尺寸已和版次单一致，不用改")
    ops = [
        Operation(
            domain=OperationDomain.MEASUREMENTS,
            action="measurement.increment_set",
            arguments=dict(name=k, formula=f"{new:g}", description=VARS[k][1] + " cm"),
        )
        for k, _, new in changes
    ]
    message = "按版次单改：" + "，".join(
        f"{VARS[k][1]} {'无' if old is None else format(old, 'g')}→{new:g} cm" for k, old, new in changes
    )
    result = project.preview(operations=ops, message=message, author=author)
    if not result.ok:
        project.discard(result.preview_token)
        raise ValueError("制版软件拒绝这次改动：" + str(result.summary.issues)[:300])
    return dict(state(rev, spec), made=made, token=result.preview_token, note=message)


def candidate(rev, token, spec):
    """把一条预览在临时副本里提交，画出改后的衣片，叠上改前的虚线。原工程不动。"""
    path = _path(rev)
    _token(path, token)
    before = _pieces(path)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / rev
        shutil.copytree(path, copy, ignore=shutil.ignore_patterns("project.lock"))
        Project.open(copy).commit(token)
        after = _pieces(copy)
    return dict(
        token=token,
        svg=svg(after, before),
        pieces={k: {x: v[x] for x in ("width", "height", "area_m2")} for k, v in after.items()},
        checks=_checks(after, spec),
    )


def commit(rev, token, spec, author="版师", dxf=None):
    """版师确认：提交预览，再导出 AAMA DXF。返回给 ERP 存档的文件。"""
    path = _path(rev)
    project = Project.open(path)
    project.commit(_token(path, token))
    return export(rev, spec, author, dxf)


def export(rev, spec, author="版师", dxf=None):
    path = _path(rev)
    project = Project.open(path)
    name = f"{rev}-r{project.current_revision + 1}.dxf"
    _commit(
        project,
        [
            Operation(
                domain=OperationDomain.EXPORT,
                action="export.pattern",
                arguments=dict(format="dxf_aama", output_path="artifacts/exports/" + name, details_only=True),
            )
        ],
        "导出 AAMA DXF",
        author,
    )
    return files(rev, spec, dxf)


def files(rev, spec, dxf=None):
    """ERP 入档用：当前这版还没导出 DXF 就先导出，再把轮廓图、纸样、DXF 一起返回。"""
    path = _path(rev)
    history = _history(path)
    if history and history[-1]["message"] != "导出 AAMA DXF":
        return export(rev, spec, dxf=dxf)
    s = state(rev, spec, dxf)
    dxf = sorted(path.glob(".garmentcad/changesets/*/artifacts/exports/*.dxf"), key=lambda f: f.stat().st_mtime)
    return dict(
        s,
        files={
            f"{rev}-r{s['cad_revision']}.svg": s["svg"],
            f"{rev}-r{s['cad_revision']}.val": (path / "pattern/main.val").read_text(),
            **({dxf[-1].name: dxf[-1].read_text(errors="replace")} if dxf else {}),
        },
    )


def discard(rev, token):
    path = _path(rev)
    Project.open(path).discard(_token(path, token))
    return dict(ok=True)


def handle(body):
    action, rev = body.get("action"), body.get("revision")
    spec = {k: float(body.get("spec", {}).get(k, 0)) for k in ("length_mm", "width_mm", "sleeve_mm", "top_mm")}
    if action != "discard" and min(spec.values()) <= 0:
        raise ValueError("尺寸缺失")
    author = str(body.get("author") or "版师")[:60]
    with LOCK:
        if action == "state":
            return state(rev, spec, body.get("dxf"), body.get("image"))
        if action == "preview":
            source = body.get("source")
            if source:
                _path(source)
            return preview(rev, spec, source, author, body.get("build", True) is True)
        if action == "candidate":
            return candidate(rev, body["token"], spec)
        if action == "commit":
            return commit(rev, body["token"], spec, author, body.get("dxf"))
        if action == "files":
            return files(rev, spec, body.get("dxf"))
        if action == "discard":
            return discard(rev, body["token"])
    raise ValueError("未知动作")


def token():
    HOME.mkdir(parents=True, exist_ok=True)
    if not TOKEN.exists():
        TOKEN.write_text(secrets.token_hex(16))
        TOKEN.chmod(0o600)
    return TOKEN.read_text().strip()


def main():
    from starlette.applications import Starlette
    from starlette.requests import Request
    from starlette.responses import JSONResponse
    from starlette.routing import Route
    from starlette.concurrency import run_in_threadpool
    import uvicorn

    key = token()

    async def api(req: Request):
        if not secrets.compare_digest(req.headers.get("x-ordos-cad", ""), key):
            return JSONResponse({"error": "口令不对"}, status_code=403)
        try:
            return JSONResponse(await run_in_threadpool(handle, await req.json()))
        except Exception as exc:  # 给 ERP 一句能看懂的话
            return JSONResponse({"error": str(exc)[:400]}, status_code=400)

    port = int(os.getenv("ORDOS_CAD_PORT", "18767"))
    uvicorn.run(Starlette(routes=[Route("/cad", api, methods=["POST"])]), host=os.getenv("ORDOS_CAD_BIND", "127.0.0.1"), port=port)


if __name__ == "__main__":
    main()
