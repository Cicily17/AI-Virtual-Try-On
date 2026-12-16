"""把 src/方案讲解.src.html 里的 {{图片名}} 换成内嵌图片，生成单文件 ../方案讲解.html。"""
import base64, pathlib, re
here = pathlib.Path(__file__).resolve().parent
html = (here / "方案讲解.src.html").read_text(encoding="utf-8")
def inline(m):
    data = base64.b64encode((here.parent / "img" / f"{m.group(1)}.jpg").read_bytes()).decode()
    return "data:image/jpeg;base64," + data
out = re.sub(r"\{\{(\w+)\}\}", inline, html)
(here.parent / "方案讲解.html").write_text(out, encoding="utf-8")
print(len(out), "bytes")
