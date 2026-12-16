"""从详情长图里切出「颜色展示」那种一格一色的小方图，做款式小图标用。

  uv run --no-project --with pillow --with numpy python .claude/skills/shop-listing/tiles.py <详情长图> <输出目录>

做法：取图左边缘的底色，找「一行里有成块非底色」的横带，再在横带里找方块（宽高 100–500 像素、接近正方形）。
每块存成 t01.jpg…，另出一张 tiles-sheet.jpg：每块下面带着原图里紧挨着的那条文字，方便人或智能体对照色名。
不认字：色名要看 tiles-sheet.jpg 自己读，读不准就别用这一格。
"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw


def runs(flags, low, high):
    out, start = [], None
    for i, on in enumerate(list(flags) + [False]):
        if on and start is None:
            start = i
        elif not on and start is not None:
            if low <= i - start <= high:
                out.append((start, i))
            start = None
    return out


def main(src, folder):
    img = Image.open(src).convert("RGB")
    a = np.asarray(img).astype(int)
    h, w, _ = a.shape
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    found = []
    # 底色按段取：长图里不同段底色不一样，逐行取最左边那一像素当这一行的底色。
    bg = a[:, 3:4, :]
    off = (np.abs(a - bg).max(axis=2) > 10)
    for top, bottom in runs(off.sum(axis=1) > 0.12 * w, 100, 500):
        band = off[top:bottom]
        for left, right in runs(band.sum(axis=0) > 0.3 * (bottom - top), 100, int(0.6 * w)):
            tw, th = right - left, bottom - top
            if 0.6 <= tw / th <= 1.6:
                found.append((left, top, right, bottom))
    sheet_cell = 220
    cols = 4
    rows = max(1, (len(found) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * sheet_cell, rows * (sheet_cell + 100)), "white")
    pen = ImageDraw.Draw(sheet)
    # 去掉方块边上的投影：边缘那几列、几行的中位灰度明显低于白底时切掉。
    def trim(left, top, right, bottom):
        g = np.asarray(img.convert("L")).astype(int)
        while right - left > 50 and np.median(g[top:bottom, right - 1]) < 248:
            right -= 1
        while bottom - top > 50 and np.median(g[bottom - 1, left:right]) < 248:
            bottom -= 1
        while right - left > 50 and np.median(g[top:bottom, left]) < 248:
            left += 1
        while bottom - top > 50 and np.median(g[top, left:right]) < 248:
            top += 1
        return left, top, right, bottom

    found = [trim(*box) for box in found]
    for n, (left, top, right, bottom) in enumerate(found, 1):
        tile = img.crop((left, top, right, bottom))
        tile.save(folder / f"t{n:02d}.jpg", quality=92)
        label = img.crop((left, bottom, right, min(h, bottom + 100)))
        x, y = ((n - 1) % cols) * sheet_cell, ((n - 1) // cols) * (sheet_cell + 100)
        thumb = tile.copy()
        thumb.thumbnail((sheet_cell - 10, sheet_cell - 10))
        sheet.paste(thumb, (x + 5, y + 5))
        lab = label.copy()
        lab.thumbnail((sheet_cell - 10, 95))
        sheet.paste(lab, (x + 5, y + sheet_cell))
        pen.text((x + 8, y + 8), f"t{n:02d} {right - left}x{bottom - top}", fill="red")
        print(f"t{n:02d} 左上 ({left},{top}) 右下 ({right},{bottom})")
    sheet.save(folder / "tiles-sheet.jpg", quality=90)
    print(f"{len(found)} 块 → {folder}/t01.jpg…，对照图 {folder}/tiles-sheet.jpg")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
