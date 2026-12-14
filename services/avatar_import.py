"""Import an already generated digital-human production without spending credits."""
import zipfile, tempfile, re, os, argparse, hashlib, json, shutil
from pathlib import Path
from . import content as c, production as prod


def finish(root):
    """Work on a copy. The skill checks segment order, duplicates, tracks and watermark confidence."""
    skill = Path(
        os.getenv(
            "ORDOS_VOICE_ZIP",
            Path.home() / "Desktop/技能包/digital-human-voiceover.zip",
        )
    )
    py = os.getenv("ORDOS_COMPOSE_PY", c.ROOT / "var/voice-env/bin/python")
    with zipfile.ZipFile(skill) as z:
        for name in ("finish_episode.py", "make_subtitles.py"):
            (root / name).write_bytes(
                z.read(next(n for n in z.namelist() if n.endswith("/scripts/" + name)))
            )
    args = ["--review", root / "复核.json"] if (root / "复核.json").exists() else []
    prod.run(py, root / "finish_episode.py", root, *args)
    prod.run(py, root / "make_subtitles.py", root)
    movie = root / "成片/口播.mp4"
    prod.run(
        "ffmpeg",
        "-v",
        "error",
        "-i",
        root / "成片" / (root.name + "-合成.mp4"),
        "-vf",
        f"subtitles='{root}/字幕.ass'",
        "-af",
        "highpass=f=65,loudnorm=I=-16:TP=-1.5:LRA=9",
        "-ar",
        "48000",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        movie,
    )
    return movie


def process_draft(ep):
    """Import a complete set of generated clips for exactly this saved script."""
    source = prod.folder(ep)
    names = prod.segments(ep["script"])
    if (
        not (source / "分段文案.json").is_file()
        or json.loads((source / "分段文案.json").read_text()) != names
    ):
        raise ValueError("分段文案和当前稿件不符，请核对版本")
    raw = source / "未去水印的视频"
    for name in names:
        if (
            not (raw / (name + ".mp4")).is_file()
            or not (source / "audio" / (name + ".mp3")).is_file()
        ):
            raise ValueError(f"第 {ep['version']} 版缺少 {name} 的即梦原片或对应 MP3")
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp)
        for f in ["分段文案.json", "复核.json"]:
            if (source / f).exists():
                shutil.copyfile(source / f, dest / f)
        for sub, ext in [("未去水印的视频", ".mp4"), ("audio", ".mp3")]:
            (dest / sub).mkdir()
            for n in names:
                shutil.copyfile(source / sub / (n + ext), dest / sub / (n + ext))
        try:
            movie = finish(dest)
        except prod.subprocess.CalledProcessError as exc:
            if (dest / "合成检查.json").exists():
                shutil.copyfile(dest / "合成检查.json", source / "待复核.json")
            raise ValueError(
                "合片中止，请检查段号、重复片段、音画时长和角标复核记录"
            ) from exc
        if ep.get("path"):
            prod.new_draft(ep, ep["script"], ep["title"], ep["notes"])
        folder = prod.folder(ep)
        path = folder / "成片/preview.mp4"
        path.parent.mkdir(exist_ok=True)
        shutil.copyfile(movie, path)
        for name in ["合成检查.json", "字幕.ass", "字幕.srt"]:
            shutil.copyfile(dest / name, folder / name)
        checks = json.loads((dest / "合成检查.json").read_text())
        count = sum(bool(row["box"]) for row in checks.values())
        ep.update(
            path=str(path),
            digest=hashlib.sha256(path.read_bytes()).hexdigest(),
            kind=f"即梦数字人 · {len(checks)} 段 / {count} 段去角标 / 响度均衡",
            timeline=[
                dict(segment=n, seconds=checks[n]["duration"], source=n) for n in names
            ],
        )


def load(root, study, ref, title):
    src = next(x for x in c.detail(study)["evidence"] if x["ref"] == ref)
    lines = json.loads((root / "分段文案.json").read_text())
    if not lines or not all(re.fullmatch(r"S[0-9]+(?:-[^/\\\n]+)?", n) for n in lines):
        raise ValueError("请使用 S1-段名 格式")
    names = sorted(lines, key=lambda n: int(n.split("-")[0][1:]))
    script = [lines[n] for n in names]
    if (root / "未去水印的视频").is_dir() and any(
        (root / "未去水印的视频").glob("*.mp4")
    ):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            for name in [
                "分段文案.json",
                "文案与分镜.md",
                "视频映射.json",
                "复核.json",
            ]:
                if (root / name).is_file():
                    shutil.copyfile(root / name, dest / name)
            for sub, ext in [("未去水印的视频", ".mp4"), ("audio", ".mp3")]:
                (dest / sub).mkdir()
                for name in names:
                    shutil.copyfile(
                        root / sub / (name + ext), dest / sub / (name + ext)
                    )
            return register(dest, finish(dest), study, ref, title, src, script)
    files = list((root / "成片").glob("*.mp4"))
    if len(files) != 1:
        raise ValueError("请只保留一份明确的交付成片")
    return register(root, files[0], study, ref, title, src, script)


def register(root, file, study, ref, title, src, script):
    digest = hashlib.sha256(file.read_bytes()).hexdigest()
    ident = hashlib.sha256((study + str(ref) + digest).encode()).hexdigest()[:12]
    with c.store.db() as db:
        if db.execute("select 1 from episodes where id=?", (ident,)).fetchone():
            return c.get("episodes", ident)
    ep = dict(
        id=ident,
        study=study,
        at=c.now(),
        revision=c.erp.CFG["revision"],
        tag="数字人",
        refs=[ref],
        reviews=[],
        state="小样待审",
    )
    prod.new_draft(
        ep,
        script,
        title,
        "数字人口播 · "
        + src["title"].split(" · ")[0]
        + "。作品说明节选，待核对原稿授权。",
    )
    folder = prod.folder(ep)
    path = folder / "成片/preview.mp4"
    path.parent.mkdir(exist_ok=True)
    shutil.copyfile(file, path)
    for f in ("文案与分镜.md", "字幕.srt", "视频映射.json", "合成检查.json"):
        if (root / f).exists():
            shutil.copyfile(root / f, folder / f)
    ep.update(
        kind="即梦数字人口播 · 角标已检测 / 响度已处理"
        if (folder / "合成检查.json").exists()
        else "已有成片 · 未检测角标",
        path=str(path),
        digest=digest,
    )
    c.save("episodes", ep)
    c.log(study, choice=ident, tag=ep["tag"], refs=[ref])
    return ep


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("study")
    p.add_argument("ref", type=int)
    p.add_argument("title")
    print(load(**vars(p.parse_args()))["id"])
