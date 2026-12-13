"""在本机生成带标识的小样，保留每轮分镜、配音和审核依据。"""
from . import content as c, store, erp
from pathlib import Path
from threading import Lock
import os, subprocess, json, zipfile, hashlib

lock = Lock()


def run(*args):
    return subprocess.check_output(
        list(map(str, args)), text=True, timeout=150, stderr=subprocess.PIPE
    ).strip()


def folder(ep):
    return store.DATA / "episodes" / ep["id"] / str(ep["version"])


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
        "".join(ep["script"]),
    ]
    # 收尾画面跟着选题走：讲版型放三维样衣，讲工艺放平铺，其余放上身图。
    still = c.ROOT / "demo/C01" / {
        "版型": "C01-preview.png",
        "工艺": "C01-jimeng.png",
    }.get(ep.get("tag"), "C01-model.png")
    custom = root.parent / "xmax.mp4"
    material = custom if custom.exists() else c.ROOT / "demo/xmax/result.webm"
    for i, line in enumerate(ep["script"]):
        name = ["S1-开场", "S2-收尾"][i]
        doc.extend(
            [
                "## " + name,
                line,
                "固定机位，目视镜头自然讲述，轻微点头。"
                if not i
                else "缓慢拉远，自然收尾。",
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
        src = (
            ["-loop", 1, "-i", still]
            if i
            else ["-stream_loop", -1, "-i", material]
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
            "scale=832:1120:force_original_aspect_ratio=decrease,pad=832:1120:(ow-iw)/2:(oh-ih)/2:color=0x292821,setsar=1",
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
    (root / "分段文案.json").write_text(
        c.dump(dict(zip(["S1-开场", "S2-收尾"], ep["script"])))
    )
    for wav in (root / "audio").glob("S*.wav"):
        run("ffmpeg", "-loglevel", "error", "-y", "-i", wav, wav.with_suffix(".mp3"))
    py = os.getenv("ORDOS_COMPOSE_PY", c.ROOT / "var/voice-env/bin/python")
    with zipfile.ZipFile(skill) as z:
        code = z.read(
            next(n for n in z.namelist() if n.endswith("/scripts/compose.py"))
        ).decode()
        sub = z.read(
            next(n for n in z.namelist() if n.endswith("/scripts/make_subtitles.py"))
        ).decode()
    subtitle = root / "make_subtitles.py"
    subtitle.write_text(sub.replace("去水印的视频", "预览分段"))
    run(py, subtitle, root)
    adapter = root / "compose_preview.py"
    adapter.write_text(
        code.replace("去水印的视频", "预览分段").replace(
            "x={W - 210}:y=54", "x=W-w-24:y=100"
        )
    )
    run(
        py,
        adapter,
        root,
        "--title",
        erp.CFG["style_name"],
        "--sub",
        erp.CFG["style"]
        + "  /  "
        + (
            ep["tag"]
            if ep.get("tag") in [a[0] for a in c.ANGLES]
            else erp.CFG["colors"][0] + "色"
        ),
        "--brand",
        "AI 生成 · 内部小样",
        "--out",
        "preview.mp4",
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
        )
        if k in ep
    }


def new_draft(ep, script, title, notes):
    if (
        not isinstance(script, list)
        or len(script) != 2
        or any(not isinstance(x, str) or not 1 <= len(x.strip()) <= 95 for x in script)
    ):
        raise ValueError("请填写两段口播，每段限 95 字")
    title = (title or ep["title"]).strip()
    if not 1 <= len(title) <= 60:
        raise ValueError("请输入 60 字以内的标题")
    if ep.get("version"):
        ep.setdefault("archive", []).append(version_record(ep))
    ep.update(
        script=script, title=title, notes=notes[:500], version=ep.get("version", 0) + 1
    )
    for k in ("path", "digest", "kind"):
        ep.pop(k, None)
    root = folder(ep)
    root.mkdir(exist_ok=True, parents=True)
    (root / "分段文案.json").write_text(
        c.dump(dict(zip(["S1-开场", "S2-收尾"], script)))
    )
    (root / "动作描述.json").write_text(
        c.dump(
            dict(
                zip(
                    ["S1-开场", "S2-收尾"],
                    [
                        "中近景固定，直视镜头，稍作停顿，轻轻点头。",
                        "目光回到镜头，语气放缓，镜头缓慢拉远。",
                    ],
                )
            )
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
    action, ident, script=None, notes="", stage="脚本", title=None, expected=None
):
    with lock:
        ep = c.get("episodes", ident)
        reviews = ep["reviews"]
        if expected is not None and expected != ep.get("version", 0):
            raise ValueError("版本已更新，请重新打开制作单")
        if action == "sync":
            for r in reviews:
                if r["state"] == "待专家审核":
                    r.update(erp.call("expert", request={"ticket": r["ticket"]}))
        elif action in ("pack", "save"):
            changed = (
                script != ep["script"]
                or (title is not None and title != ep["title"])
                or notes != ep["notes"]
            )
            if action == "save" or changed or not ep.get("version") or ep.get("path"):
                new_draft(ep, script, title, notes)
            if action == "pack":
                path = compose(ep)
                ep.update(
                    path=str(path),
                    digest=hashlib.sha256(path.read_bytes()).hexdigest(),
                    kind="本机配音小样",
                )
        elif action == "send":
            if stage not in ("脚本", "成片", "工艺"):
                raise ValueError("请选择送审环节")
            if script is not None and (
                script != ep["script"]
                or title != ep["title"]
                or notes != ep["notes"]
                or not ep.get("version")
            ):
                if stage == "成片":
                    raise ValueError("请先保存这版脚本")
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
            source = c.detail(ep["study"])
            lines = [ep["title"], *ep["script"], ep["notes"], "依据"] + [
                x["title"] + " " + x["url"]
                for x in source["evidence"]
                if x["ref"] in ep["refs"]
            ]
            if ep.get("excerpts"):
                lines += ["选段依据"] + [
                    f'{x["start"]}–{x["end"]} 秒　{x["text"]}' for x in ep["excerpts"]
                ]
                if ep["script"] == [x["text"] for x in ep["excerpts"]]:
                    lines.append(
                        "注意：口播与他人原片选段逐字相同，只能作内部试制；发布前须改写或取得授权。"
                    )
            prior = [
                r for r in reviews if r["stage"] == stage and r["state"] == "退回修改"
            ]
            if prior:
                lines += ["上次退回意见", prior[-1]["ticket"], prior[-1]["opinion"]]
            if ep.get("path"):
                lines += [
                    ep.get("kind", "预览"),
                    f"http://127.0.0.1:{int(os.getenv('ORDOS_DESK_PORT','18766'))}/draft/{ident}/{v}",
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
            r = erp.call(
                "expert",
                request=dict(ticket=ticket, stage=stage, brief="\n".join(lines)),
            )
            reviews.append(dict(r, version=v))
        if not ep.get("version"):
            return ep
        active = [r for r in reviews if r["version"] == ep.get("version")]
        ep["state"] = (
            "退回修改"
            if any(r["state"] == "退回修改" for r in active)
            else "待专家审核"
            if any(r["state"] == "待专家审核" for r in active)
            else "、".join(r["stage"] + "通过" for r in active)
            or ("小样待审" if ep.get("digest") else "草稿已保存")
        )
        c.save("episodes", ep)
        return ep
