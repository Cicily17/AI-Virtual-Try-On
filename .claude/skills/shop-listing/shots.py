"""从详情长图里切出一张张整图（「模特实拍」「模特展示」那种），给店铺主图里没有模特图、或模特图不对的商品挑主图。

  uv run --no-project --with pillow --with numpy python .claude/skills/shop-listing/shots.py <输出目录> <详情长图…>

做法：一行颜色几乎一样的算分隔，连续 400 像素以上不是分隔的算一张图；左右留着的同色边（圆角卡片）切掉，上下再收一点切掉圆角。
每张存成 s01.jpg…，另出一张带编号的对照图 shots-sheet.jpg。文字表格、礼盒图也会被切出来，挑的时候跳过。
哪张是模特上身、是不是这一件、颜色对不对，要自己看对照图；「品牌故事」里的人是创始人，不是这件衣服的模特图。
挑好的那张用 roles.swift 裁掉头当试穿图：swift .claude/skills/shop-listing/roles.swift <品类> <目录> <那张>。
"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw


def blocks(flat, low=400):
    out, start = [], None
    for i, on in enumerate(list(~flat) + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            if i - start >= low:
                out.append((start, i))
            start = None
    return out


def main(folder, *sources):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    shots = []
    for src in sources:
        img = Image.open(src).convert("RGB")
        a = np.asarray(img).astype(int)
        flat = a.std(axis=(1, 2)) < 6
        for top, bottom in blocks(flat):
            part = a[top:bottom]
            edge = part.std(axis=(0, 2)) < 6
            left = int(np.argmin(edge)) if edge[0] else 0
            right = len(edge) - int(np.argmin(edge[::-1])) if edge[-1] else len(edge)
            # 有左右同色边的是圆角卡片，上下也收一点，把圆角切掉。
            inset = int((right - left) * 0.05) if left or right < len(edge) else 0
            box = (left + inset, top + inset, right - inset, bottom - inset)
            if box[2] - box[0] < 300:
                continue
            name = f"s{len(shots) + 1:02d}.jpg"
            img.crop(box).save(folder / name, quality=93)
            shots.append((name, Path(src).name, img.crop(box)))
    # 对照图：每张缩到 240 高，下面写编号和出自哪张长图。
    cells = [(n, s, im.resize((max(1, im.width * 240 // im.height), 240))) for n, s, im in shots]
    width, rows, x, y, line = 1400, [], 0, 0, 0
    for n, s, im in cells:
        if x + im.width > width:
            x, y = 0, y + 270
        rows.append((x, y, n, s, im))
        x += im.width + 10
    sheet = Image.new("RGB", (width, y + 270), "white")
    draw = ImageDraw.Draw(sheet)
    for x, y, n, s, im in rows:
        sheet.paste(im, (x, y))
        draw.text((x + 4, y + 244), f"{n}  {s}", fill="black")
    sheet.save(folder / "shots-sheet.jpg", quality=85)
    print({"shots": len(shots), "sheet": str(folder / "shots-sheet.jpg")})


if __name__ == "__main__":
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
