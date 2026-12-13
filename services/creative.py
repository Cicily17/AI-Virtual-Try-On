import os, json, subprocess, tempfile, shutil, sys
from .erp import ROOT, call
from pathlib import Path

DEMO = ROOT / "demo"
PY = DEMO / "garment-cad-mcp/.venv/bin/python"


def run(args, timeout=90, **kwargs):
    p = subprocess.run(args, capture_output=True, timeout=timeout, **kwargs)
    if p.returncode:
        raise RuntimeError("外部工具未完成，检查环境与额度")
    return p.stdout.decode()


def product(revision="C01-V1", live=False):
    rec = call("revision", revision=revision)
    prompt = json.loads((DEMO / "studio" / (revision[-2:] + ".json")).read_text())[
        "即梦提示草稿"
    ]
    if f'{rec["length_mm"]/10:g} cm' not in prompt:
        raise ValueError("商品图与版次不符")
    args = [
        str(Path.home() / ".local/bin/dreamina-canvas"),
        "node",
        "create",
        "image",
        "--title",
        revision,
        "--mode",
        "t2i",
        "--model",
        "seedream_5.5",
        "--prompt",
        prompt,
        "--format",
        "json",
        "--non-interactive",
    ]
    if live:
        project = os.environ["ORDOS_CANVAS_ID"]
        args += ["--project-id", project, "--run", "--wait", "--credit-ceiling", "6"]
    else:
        args += ["--dry-run"]
    return json.loads(run(args, timeout=420))


def pattern():
    # 在隔离副本里从初版重建，不改原先封样资料。
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "C01"
        folder.mkdir()
        (folder.parent / "garment-cad-mcp").symlink_to(
            DEMO / "garment-cad-mcp", target_is_directory=True
        )
        for name in ("mcp_test.py", "check.py"):
            shutil.copy(DEMO / "C01" / name, folder / name)
            run([PY, "-B", folder / name], timeout=180)
        data = json.loads((folder / "check.json").read_text())
        for rev in ("C01-V1", "C01-V2"):
            item = call("revision", revision=rev)
            stem = Path(item["cad"]).stem
            if (
                data[stem + ".dxf"]["pieces"]["FRONT"]["dimensions"][1]
                != item["length_mm"]
            ):
                raise ValueError("CAD版本尺寸不一致")
            out = ROOT / "var/cad" / rev
            out.mkdir(exist_ok=True, parents=True)
            for suffix in (".val", ".dxf"):
                shutil.copy(folder / (stem + suffix), out)
        return data


def xmax(source=None, output=None):
    args = [shutil.which("node") or "/opt/homebrew/bin/node", DEMO / "xmax/test.mjs"]
    if source is None:
        return run(args)
    key = os.environ["XMAX_API_KEY"]
    env = {k: v for k, v in os.environ.items() if k != "XMAX_API_KEY"}
    env.update(ORDOS_INPUT=str(source), ORDOS_OUTPUT=str(output))
    return run(args + ["--live"], input=key.encode(), env=env, timeout=65)
