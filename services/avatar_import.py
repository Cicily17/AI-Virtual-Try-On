"""Import an already generated digital-human production without spending credits."""
import argparse, hashlib, json, shutil
from pathlib import Path
from . import content as c, production as prod


def load(root, study, ref, title):
    src = next(x for x in c.detail(study)["evidence"] if x["ref"] == ref)
    script = list(json.loads((root / "分段文案.json").read_text()).values())
    if len(script) == 1:
        first, sep, last = script[0].partition("。")
        if not last:
            raise ValueError("需要明确的分段依据")
        script = [first + sep, last]
    if len(script) != 2:
        raise ValueError("当前只支持两段式工作台稿件")
    files = list((root / "成片").glob("*.mp4"))
    if len(files) != 1:
        raise ValueError("请只保留一份明确的交付成片")
    file = files[0]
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
    for f in ("文案与分镜.md", "字幕.srt", "视频映射.json"):
        if (root / f).exists():
            shutil.copyfile(root / f, folder / f)
    ep.update(kind="即梦数字人口播", path=str(path), digest=digest)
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
