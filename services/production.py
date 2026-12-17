"""在本机生成带标识的小样，保留每轮分镜、配音和审核依据。"""
from . import content as c, store, erp, materials, review_links
from pathlib import Path
from threading import Lock
import os, subprocess, json, zipfile, hashlib

# 商户台送审的单号：RV-<12 位制作编号>-<版>-<环节>。不是这个样子的是 ERP 工艺台按款版发起的
# （RV-C01-V2-1-P），没有本机制作记录。
TICKET = review_links.TICKET

lock = Lock()


def run(*args):
    return subprocess.check_output(
        list(map(str, args)), text=True, timeout=900, stderr=subprocess.PIPE
    ).strip()


def folder(ep):
    return store.DATA / "episodes" / ep["id"] / str(ep["version"])


def segments(script):
    return {
        f"S{i+1}-"
        + ("开场" if i == 0 else "收尾" if i == len(script) - 1 else "讲解"): materials.spoken(line)
        for i, line in enumerate(script)
    }


def direction(i, total):
    if not i:
        return "中近景固定，直视镜头，稍作停顿，轻轻点头。"
    if i == total - 1:
        return "目光回到镜头，语气放缓，镜头缓慢拉远。"
    return (
        "自然讲述，双手轻做示意，句末停顿。"
        if i % 2
        else "稍侧身，视线回到镜头，强调细节。"
    )


def compose(ep):
    root = folder(ep)
    skill = Path(
        os.getenv(
            "ORDOS_VOICE_ZIP",
            Path.home() / "Desktop/技能包/digital-human-voiceover.zip",
        )
    )
    for sub in ["audio", "srt", "预览分段", "未去水印的视频", "broll"]:
        (root / sub).mkdir(parents=True, exist_ok=True)
    doc = [
        "# " + ep["title"],
        ep["revision"] + " · 内部样片",
        ep["notes"],
        "".join(map(materials.spoken, ep["script"])),
    ]
    # 收尾画面跟着选题走：讲版型放三维样衣，讲工艺放平铺，其余放上身图。
    still = (
        c.ROOT
        / "demo/C01"
        / {
            "版型": "C01-preview.png",
            "工艺": "C01-jimeng.png",
        }.get(ep.get("tag"), "C01-model.png")
    )
    custom = root.parent / "xmax.mp4"
    material = custom if custom.exists() else c.ROOT / "demo/C01/C01-model.png"
    shots = [
        still,
        c.ROOT / "demo/C01/C01-model.png",
        c.ROOT / "demo/C01/C01-jimeng.png",
        c.ROOT / "demo/C01/C01-preview.png",
    ]
    plates = ["织片", "套口", "缩绒", "整烫", "检验"]
    if ep["tag"] in ("工艺", "素材") or ep["script"][1:-1] == c.track.CRAFT[1:-1]:
        run("node", c.ROOT / "services/craft.mjs", root / "broll")
    timeline = []
    for i, (name, line) in enumerate(segments(ep["script"]).items()):
        doc.extend(
            [
                "## " + name,
                line,
                direction(i, len(ep["script"])),
            ]
        )
        audio = root / "audio" / name
        run("say", "-v", "Tingting", "-o", audio.with_suffix(".aiff"), "--", line)
        run(
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            "-i",
            audio.with_suffix(".aiff"),
            "-af",
            "silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.06,"
            "areverse,silenceremove=start_periods=1:start_threshold=-48dB:start_silence=0.10,"
            "areverse,highpass=f=65,loudnorm=I=-16:TP=-1.5:LRA=9,apad=pad_dur=0.18",
            "-ar",
            44100,
            "-ac",
            2,
            audio.with_suffix(".wav"),
        )
        audio.with_suffix(".aiff").unlink()
        dur = float(
            run(
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "csv=p=0",
                audio.with_suffix(".wav"),
            )
        )
        if not 0 < dur <= 28:
            raise ValueError("请缩短每段口播至 28 秒以内")
        (root / "srt" / (name + ".srt")).write_text(
            f"1\n00:00:00,000 --> 00:00:{dur:06.3f}\n{line}\n".replace(".", ",", 1)
        )
        shot = shots[(i - 1) % len(shots)] if i else material
        if (root / "broll/织片.png").exists() and i:
            found = [x for x in plates if x in line]
            if len(found) == 1:
                shot = root / "broll" / (found[0] + ".png")
        timeline.append(dict(segment=name, seconds=dur, source=shot.name))
        src = (
            ["-stream_loop", -1, "-i", shot]
            if shot == custom
            else ["-loop", 1, "-framerate", 1, "-i", shot]
        )
        crop = (
            "crop=iw:trunc(ih*.91/2)*2:0:ih-oh,"
            if shot.name in ("C01-model.png", "C01-jimeng.png")
            else ""
        )
        run(
            "ffmpeg",
            "-loglevel",
            "error",
            "-y",
            *src,
            "-i",
            audio.with_suffix(".wav"),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-vf",
            crop
            + "scale=832:1120:force_original_aspect_ratio=decrease,pad=832:1120:(ow-iw)/2:(oh-ih)/2:color=0x18332e,setsar=1,fps=30",
            "-t",
            dur,
            "-r",
            30,
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            root / "预览分段" / (name + ".mp4"),
        )
    (root / "剪辑表.json").write_text(c.dump(timeline))
    (root / "文案与分镜.md").write_text("\n\n".join(doc))
    (root / "来源.json").write_text(
        c.dump(
            dict(
                study=ep["study"],
                refs=ep["refs"],
                material=str(material),
                script=ep["script"],
            )
        )
    )
    (root / "分段文案.json").write_text(c.dump(segments(ep["script"])))
    for wav in (root / "audio").glob("S*.wav"):
        run("ffmpeg", "-loglevel", "error", "-y", "-i", wav, wav.with_suffix(".mp3"))
    py = os.getenv("ORDOS_COMPOSE_PY", c.ROOT / "var/voice-env/bin/python")
    with zipfile.ZipFile(skill) as z:
        sub = z.read(
            next(n for n in z.namelist() if n.endswith("/scripts/make_subtitles.py"))
        ).decode()
    subtitle = root / "make_subtitles.py"
    subtitle.write_text(sub.replace("去水印的视频", "预览分段"))
    run(py, subtitle, root)
    return render(root, ep)


def render(root, ep):
    # Single video stream avoids a framesync stall with long looped PNG overlays.
    target = root / "成片"
    target.mkdir(exist_ok=True)
    ass = root / "字幕.ass"
    with ass.open("a") as f:
        f.write(
            "\n"
            + r"Dialogue: 1,0:00:00.00,9:59:59.00,Main,,0,0,0,,{\an9\pos(805,36)\fs26\bord2}AI 生成 · 内部小样"
            + "\n"
        )
        f.write(
            r"Dialogue: 1,0:00:00.10,0:00:03.40,Title,,0,0,0,,{\fad(300,500)\fs52}绒序  /  "
            + erp.CFG["style_name"]
            + "\n"
        )
    manifest = root / "镜头顺序.txt"
    manifest.write_text(
        "".join(f"file '预览分段/{n}.mp4'\n" for n in segments(ep["script"]))
    )
    run(
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        manifest,
        "-vf",
        f"subtitles='{ass}'",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "19",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        target / "preview.mp4",
    )
    return root / "成片/preview.mp4"


def version_record(ep):
    return {
        k: ep[k]
        for k in (
            "title",
            "script",
            "notes",
            "version",
            "revision",
            "path",
            "digest",
            "kind",
            "submittedDigest",
            "originalStudy",
        )
        if k in ep
    }


def new_draft(ep, script, title, notes):
    if (
        not isinstance(script, list)
        or not 1 <= len(script) <= 32
        or any(
            not isinstance(x, str)
            or not 1 <= len(materials.spoken(x)) <= 95
            or len(x) > 140
            for x in script
        )
    ):
        raise ValueError("请填写 1 至 32 段口播，每段限 95 字（句尾的素材编号不计）")
    title = (title or ep["title"]).strip()
    if not 1 <= len(title) <= 60:
        raise ValueError("请输入 60 字以内的标题")
    if ep.get("version"):
        ep.setdefault("archive", []).append(version_record(ep))
    ep.update(
        script=script, title=title, notes=notes[:500], version=ep.get("version", 0) + 1
    )
    for k in ("path", "digest", "kind", "timeline", "submittedDigest", "originalStudy"):
        ep.pop(k, None)
    root = folder(ep)
    root.mkdir(exist_ok=True, parents=True)
    (root / "分段文案.json").write_text(c.dump(segments(script)))
    (root / "动作描述.json").write_text(
        c.dump(
            {name: direction(i, len(script)) for i, name in enumerate(segments(script))}
        )
    )
    (root / "稿件.json").write_text(
        c.dump(
            dict(
                study=ep["study"],
                refs=ep["refs"],
                excerpts=ep.get("excerpts", []),
                **version_record(ep),
            )
        )
    )


def update(
    action, ident, script=None, notes="", stage="脚本", title=None, expected=None, desk_url=""
):
    if action == "sync":
        if not ident:
            raise ValueError("请先选择制作稿件")
        return review_links.reconcile(ident, expected)
    with lock:
        ep = c.get("episodes", ident)
        reviews = ep["reviews"]
        if expected is not None and expected != ep.get("version", 0):
            raise ValueError("版本已更新，请重新打开制作单")
        # 故事片的画面跟着脚本走，这里做不了它的视频；依据是带过来的商品页参数，不是 ERP 素材库。
        goods = ep.get("goods")
        if goods and (action in ("pack", "finish") or (action == "send" and stage == "工艺")):
            raise ValueError("故事片请回「拍成故事片」里改，改完重新存过来")
        own = goods["rows"] if goods else None
        if action in ("pack", "save"):
            changed = (
                script != ep["script"]
                or (title is not None and title != ep["title"])
                or notes != ep["notes"]
            )
            if action == "save" or changed or not ep.get("version") or ep.get("path") or ep.get("submittedDigest"):
                new_draft(ep, script, title, notes)
            if action == "pack":
                path = compose(ep)
                ep.update(
                    path=str(path),
                    digest=hashlib.sha256(path.read_bytes()).hexdigest(),
                    kind="本机配音小样 · 静音修剪 / 响度均衡",
                    timeline=json.loads((folder(ep) / "剪辑表.json").read_text()),
                )
        elif action == "finish":
            if ep.get("submittedDigest"):
                raise ValueError("恢复的送审稿请另存新版后制作视频")
            if any(r["version"] == ep.get("version") and r["stage"] == "成片" for r in reviews):
                raise ValueError("这一版成片已送审，请另存新版")
            from .avatar_import import process_draft

            if (
                not ep.get("version")
                or script != ep["script"]
                or title != ep["title"]
                or notes != ep["notes"]
            ):
                raise ValueError("请先保存当前稿件并准备对应的数字人分段")
            process_draft(ep)
        elif action == "send":
            if stage not in ("脚本", "成片", "工艺"):
                raise ValueError("请选择送审环节")
            code, rows = materials.code_of(ep.get("revision")), None
            if script is not None and (
                script != ep["script"]
                or title != ep["title"]
                or notes != ep["notes"]
                or not ep.get("version")
            ):
                if stage == "成片":
                    raise ValueError("请先保存这版脚本")
                # 先核依据再存稿：缺依据时不留新版本，页面上补完可以直接再送，不会撞上版本号。
                if isinstance(script, list) and all(isinstance(x, str) for x in script):
                    rows = materials.basis(script, ep.get("excerpts") or [], code, own)
                new_draft(ep, script, title, notes)
                ep["state"] = "草稿已保存"
                c.save("episodes", ep)
            if not ep.get("version"):
                raise ValueError("请先保存稿件")
            if stage == "成片" and not ep.get("digest"):
                raise ValueError("请先制作或导入成片")
            if (
                ep.get("path")
                and hashlib.sha256(Path(ep["path"]).read_bytes()).hexdigest()
                != ep["digest"]
            ):
                raise ValueError("视频已变更，请保存新版本")
            v = ep["version"]
            current = [r for r in reviews if r["version"] == v]
            if any(r["stage"] == stage for r in current):
                raise ValueError("已送审，修改后请重新生成")
            if stage == "成片" and not any(
                r["stage"] == "脚本" and r["state"] == "专家通过" for r in current
            ):
                raise ValueError("请先完成本版脚本审核")
            ticket = f"RV-{ident}-{v}-" + {"脚本": "S", "成片": "V", "工艺": "P"}[stage]
            # 每句口播都要有依据：素材编号、过渡句，或逐字引用的原片选段。缺了不送审。
            if rows is None:
                rows = materials.basis(ep["script"], ep.get("excerpts") or [], code, own)
            # 从内容库二创来的稿没有调研批次，依据是它参考的那条原片。
            source = c.detail(ep["study"]) if ep.get("study") else {"evidence": []}
            # 审核单上一句一段：上面是口播原句，下面是它的素材编号和这条素材写了什么，专家逐句对。
            # 自由文本一律压成单行：换行会被审阅页当成新的一句，备注里能造出假的依据行。
            one = lambda s: " ".join(str(s or "").split())
            lines = [one(ep["title"]), "口播逐句与依据（〔〕里是素材编号）"]
            for r in rows:
                lines += [
                    f'S{r["n"]}　{" ".join(r["text"].split())}',
                    f'　　〔{"、".join(r["ids"])}〕' + "；".join(r["facts"]),
                ]
            loose = [f'S{r["n"]}' for r in rows if r["demo"]]
            if loose:
                lines.append(
                    "注意：" + "、".join(loose) + " 引用的素材是演示占位，没有原件，补件前不能对外发布。"
                )
            lines += ["备注　" + one(ep["notes"]), "调研依据"] + [
                one(x["title"]) + " " + x["url"]
                for x in source["evidence"]
                if x["ref"] in ep["refs"]
            ]
            if goods:
                visuals = "含商户提供的素材，详见分镜备注，配音为合成声音。" if goods.get("sources") else "画面和配音是 AI 生成的。"
                lines.append(
                    f'商品　{one(goods["title"])}，依据是店铺商品页上的参数，没有核对过质检报告。{visuals}片尾是店铺原图。'
                )
            if ep.get("source"):
                lines.append(
                    f'内容库 #{ep["source"]["vid"]}　{one(ep["source"].get("account"))}　'
                    f'{one(ep["source"].get("text"))[:80]}（只借结构和节奏，原句不照搬）'
                )
            if ep.get("excerpts"):
                lines += ["选段依据"] + [
                    f'{x["start"]}–{x["end"]} 秒　{one(x["text"])}' for x in ep["excerpts"]
                ]
                if ep["script"] == [x["text"] for x in ep["excerpts"]]:
                    lines.append(
                        "注意：口播与他人原片选段逐字相同，只能作内部试制；发布前须改写或取得授权。"
                    )
            prior = [
                r for r in reviews if r["stage"] == stage and r["state"] == "退回修改"
            ]
            if prior:
                lines += ["上次退回意见", prior[-1]["ticket"], one(prior[-1]["opinion"])]
            base = desk_url or "http://127.0.0.1:" + os.getenv("ORDOS_DESK_PORT", "18766")
            lines += [f"制作稿件　{base}/?review={ticket}"]
            if ep.get("path"):
                lines += [
                    ep.get("kind", "预览"),
                    f"{base}/draft/{ident}/{v}",
                    ep["digest"],
                ]
            if stage == "工艺":
                lines += [
                    "核对纸样、衣长及横机工艺，单独办理封样。",
                    c.dump(
                        erp.call(
                            "revision",
                            revision=ep.get("revision") or erp.CFG["revision"],
                        )
                    ),
                ]
            lines.append(review_links.MARK + review_links.fingerprint(ep, ticket))
            request = dict(ticket=ticket, stage=stage, brief="\n".join(lines))
            if goods:
                request["film"] = goods["film"]
            r = erp.call(
                "expert",
                # 审核单记在这条内容自己的款版上，封样时按款版核对。
                revision=ep.get("revision") or erp.CFG["revision"],
                request=request,
            )
            reviews.append(dict(r, version=v))
        if not ep.get("version"):
            return ep
        review_links.update_state(ep)
        c.save("episodes", ep)
        return ep
