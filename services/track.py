"""Build a local niche pool from each immutable research snapshot."""
import re
from collections import Counter

# Topic-specific seeds, not measured search volume.
PROFILES = [
    (
        "缩绒|套口|工艺|织片|原绒|纱线|牧场|产地",
        "工艺",
        "选品买手",
        "套口 织片 缩绒 针密 纱线 工艺 牧场 原绒 产地",
        "缩水 漏针 色差",
        "验厂 打样 封样",
    ),
    (
        "起球|护理|洗护|清洗|缩水",
        "洗护",
        "羊绒新手",
        "护理 洗护 手洗 收纳 起球 缩水",
        "变形 掉毛 起球",
        "换季 晾晒 收纳",
    ),
    (
        "男装|男士|男款",
        "男装",
        "男士",
        "男装 男士 男款 半拉链 立领",
        "扎脖 袖长 显胖",
        "商务 通勤 出差",
    ),
    (
        "尺码|小个子|衣长|版型|肩线",
        "版型",
        "小个子",
        "尺码 衣长 肩线 袖长 版型 小个子",
        "压身高 袖长 显胖",
        "试穿 量体 对比",
    ),
    (
        "价格|选购|送礼|促销|折扣|卖货",
        "选购",
        "送礼人群",
        "价格 选购 折扣 促销 推荐 礼赠",
        "真假 预算 成分",
        "送礼 探店 年货",
    ),
    (
        "通勤|内搭|搭配|叠穿|穿搭|保暖|秋冬|大衣",
        "穿搭",
        "上班族",
        "大衣 圆领 开衫 叠穿 穿搭 搭配 内搭",
        "臃肿 保暖 扎脖",
        "通勤 秋冬 办公室",
    ),
]

# 手写的工艺口播，句尾是素材编号（见 services/materials.py）。选「工艺」方向时会按 ERP 现取的数字重起一版。
CRAFT = [
    "一件羊绒衫，为什么从织机上下来，还不能直接交货？今天把样厂这件燕麦圆领拆成五道工序，带你看每一步到底在检查什么。〔工序〕",
    "先把样衣放平。前片、后片，还有两只袖子，得先认清它们怎么连在一起。顺着肩膀往下摸，你会找到衣片相接的地方。〔过渡〕",
    "第一步叫织片。织机按版型织出一片片衣料。拿起两片袖子对一对，看看长短和宽窄，别等缝好了才发现两边有差异。〔织片〕",
    "第二步是套口。看领口这一圈，师傅要把相邻衣片的线圈对好，再把它们连接起来。这里可以翻到里面，看看接缝是否平顺。〔套口〕",
    "接下来是缩绒。我们会先记下处理前的尺寸，再和处理后的尺寸放在一起比较。手感可以用手摸，尺寸的变化得让尺子来回答。〔缩绒〕",
    "然后才是整烫。把衣服摊回台面，照着样版理顺肩线和下摆。左右袖口放在一起，对不对称，一眼就能看清楚。〔整烫〕",
    "最后是检验。举个例子，这件中码样版标的是六十二厘米。这个数字只是版上的目标，成衣究竟有多长，还得按同一个量法去核实。〔检验、版次〕",
    "所以你下次试穿圆领衫，可以先看肩线，再抬一抬手，最后看看放下手之后下摆停在哪里。你最想看哪一步的近景？下一次我们就从那里讲起。〔过渡〕",
]


def plan(query):
    profile = next((x for x in PROFILES if re.search(x[0], query)), None)
    _, angle, audience, items, pains, scenes = profile or (
        "",
        query,
        query + "人群",
        query,
        query + "怎么选",
        query + "试穿",
    )
    core = (
        [query] + (items + " " + pains + " " + scenes).split() if profile else [query]
    )
    groups = {
        "品类": [query, "羊绒衫" + angle, "羊绒针织" + angle],
        "产品": ["羊绒" + s for s in items.split()[:3]],
        "人群": [s + angle for s in (audience, "女装", "男装")],
        "痛点": ["羊绒" + s for s in pains.split()],
        "场景": [s + "羊绒衫" for s in scenes.split()],
    }
    return dict(
        angle=angle, audience=audience, groups=groups, core=list(dict.fromkeys(core))
    )


def evaluate(obj):
    spec = plan(obj["query"])
    market = obj.get("market") or {}
    videos = {v["ref"]: v for v in market.get("videos", [])}
    pool = []
    for e in obj["evidence"]:
        v = videos.get(e["ref"], {})
        text = e["title"] + " ".join(t["text"] for t in v.get("transcript", []))
        hits = [k for k in spec["core"] if k.lower() in text.lower()]
        promo = re.search(
            "立减|[0-9]折|下单|链接|特惠|优惠|专场|购物车|促销|团购", text
        )
        teach = re.search(
            "教程|怎么|误区|分享|穿搭|搭配|攻略|收藏|测评|对比|揭秘|关注|技巧|评测",
            text,
        )
        story = re.search("牧场|产地|手艺|工艺|故事|小镇|绒都|编织", text)
        if promo or v.get("selling") == "是":
            intent, reason = (
                "卖货",
                ("促销词 · " + promo[0] if promo else "原库轻拆标注带货"),
            )
        elif teach:
            intent, reason = "吸粉", "知识或互动词 · " + teach[0]
        elif story:
            intent, reason = "品牌", "溯源词 · " + story[0]
        else:
            intent, reason = "待判", "缺少明确意图信号"
        pool.append(
            dict(
                ref=e["ref"],
                hits=hits,
                intent=intent,
                reason=reason,
                pct=v.get("pct"),
                account=v.get("account"),
                angle=v.get("angle"),
            )
        )
    pool.sort(
        key=lambda x: (bool(x["hits"]), x["pct"] or 0, len(x["hits"])), reverse=True
    )
    return dict(
        **spec,
        pool=pool,
        counts=Counter(x["intent"] for x in pool),
        accounts=len({x["account"] for x in pool if x["account"]}),
        matched=sum(bool(x["hits"]) for x in pool),
    )


def outline(tag, start, close):
    if tag == "工艺":
        return CRAFT
    body = {
        "通勤": [
            "把你平时最常穿的大衣找出来，今天只换内搭。先别急着扣扣子，让领子自然落下来，看看里面露出来的这一圈。",
            "第一遍把大衣敞开穿。低一下头，再抬起来。如果两层领子挤在一起，试着把内搭领口理平，再看一次。",
            "第二遍扣上大衣，从侧面看看肩膀。平时背包的那一侧尤其容易堆起来，把包背上再试，比一直站着更接近日常。",
            "然后伸手做一个拿东西的动作。留意腋下会不会紧，放下手以后袖口停在哪儿，下摆会不会跟着往上跑。",
            "最后把大衣脱掉看看。通勤一整天，在办公室单穿的时间也许更长，内搭单独穿起来的样子同样重要。",
        ],
        "版型": [
            "第一步，把两件衣服放在同一张桌子上，理平肩线。别拉扯下摆，也不要一件挂着量，一件平铺量。",
            "先核对量衣长的起点和终点。同样写着衣长，量法如果不同，数字放在一起也容易让人误会。",
            "再看肩宽和袖长。把两件的肩点对齐，看看袖口相差多少。落肩款还得连着肩线一起看。",
            "想知道多出来的两厘米落在哪儿？可以在旧衣服下摆下方做个标记，再配上日常穿的裤子，对镜子看看比例。",
            "镜头里看到的是轮廓。真正坐下、伸手、弯腰时的感觉，还得留给上身试穿来确认。",
        ],
        "选购": [
            "第一个问题，最常在哪儿穿？出门套大衣，重点看看两层袖子叠起来能不能活动。放在办公室单穿，就把领口和下摆多看一眼。",
            "第二个问题，回家以后准备怎么打理？找到衣服里面的洗护标，先确认自己能不能照着做。",
            "然后把吊牌翻过来，核对纤维名称和含量。看不清就请店员拍一张近照，别用镜头里的绒毛多少判断成分。",
            "拿一件旧毛衫平铺，对照同样的量法看胸宽、袖长和衣长。不同款的中码可能落在不同位置。",
            "如果准备送人，把尺码和换货条件也记下来。能不能换到合适的尺寸，往往比包装的颜色更值得提前问清。",
        ],
    }
    return [start, *body.get(tag, []), close]


def proposal(obj, ref):
    """Turn the selected research source into a shot plan without copying its claims."""
    r = obj.get("radar") or evaluate(obj)
    sample = next((x for x in r["pool"] if x["ref"] == ref), None)
    if sample is None:
        raise ValueError("未找到该样本")
    goal = sample["intent"]
    title = obj["query"]
    hook, end = {
        "卖货": (
            "选这件羊绒衫之前，先把三个细节看清楚。",
            "想进一步确认，可以带着自己的常穿尺寸来核对实物，价格和库存以商家确认为准。",
        ),
        "吸粉": (
            "试穿羊绒衫，别只站着看正面。今天教你一个在家就能做的对照。",
            "你平时试衣最容易忽略哪一步？下次我们把它单独拿出来看。",
        ),
        "品牌": (
            "一件羊绒衫背后的工序，藏在你平时很少注意的地方。",
            "下一次，我们把镜头留给做这件衣服的人。",
        ),
        "待判": (
            "今天用一件燕麦圆领，做一次近距离观察。",
            "如果只能再补拍一个细节，你会选哪里？",
        ),
    }[goal]
    script = outline("通勤", hook, end)
    if r["angle"] == "工艺" or goal == "品牌":
        script = [hook, *CRAFT[1:-1], end]
    if r["angle"] == "版型":
        script = outline("版型", hook, end)
    if goal == "卖货" and r["angle"] == "选购":
        script = outline("选购", hook, end)
    return dict(
        tag=goal,
        refs=[ref],
        title=(title + " · " + goal + "方向")[:60],
        script=script,
        notes=f"样本 #{ref} · {sample['reason']}。仅借鉴内容意图，实拍前核实款版、授权与宣传依据。",
    )
