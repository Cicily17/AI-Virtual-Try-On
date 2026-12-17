"""评测用的人物照片：全是 AI 生成的，不是真人。已经有的不重画。python -m evals.people"""
import asyncio
from pathlib import Path

from services import diy

HERE = Path(__file__).parent / "人物"
LOOK = "手机拍的真实感生活照，一位虚构的{who}正面站在室内，看着镜头，表情自然，从头到大腿入画，双臂自然下垂，穿纯白色圆领 T 恤和深色长裤，背景是{wall}，{light}。皮肤有真实纹理，不磨皮。没有文字和水印。"
PEOPLE = {
    "女1": dict(who="三十岁中国女性，肤色白皙，黑色齐肩直发，身材匀称", wall="浅灰色的墙", light="窗边自然光"),
    "女2": dict(who="四十五岁中国女性，肤色小麦色，深棕色短卷发，身材微丰满", wall="米白色的墙", light="偏黄的室内灯光"),
    "女3": dict(who="二十六岁中国女性，肤色中等，黑色长发扎起，身材娇小", wall="浅色木柜", light="自然光"),
    "男1": dict(who="三十五岁中国男性，肤色中等，黑色短发，身材匀称", wall="浅灰色的墙", light="窗边自然光"),
    "男2": dict(who="五十岁中国男性，肤色偏深，花白短发，身材壮实", wall="白色的墙", light="偏暗的室内光"),
    "男3": dict(who="二十八岁中国男性，肤色白皙，戴黑框眼镜，黑色短发，身材偏瘦", wall="浅色书架", light="自然光"),
}


async def one(name, x):
    path = HERE / (name + ".jpg")
    if not path.exists():
        path.write_bytes(await diy.paint(LOOK.format(**x), [], "1728x2304"))
        print(name, "画好了")


async def main():
    HERE.mkdir(exist_ok=True)
    # 一张一张来：中转接口同时来好几张会断开。
    for k, v in PEOPLE.items():
        await one(k, v)


asyncio.run(main())
