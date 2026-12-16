"""Single local fitting room. Only short-lived Xmax credentials leave the server."""
import json, os, secrets, threading, time, urllib.request, urllib.error

BASE = "https://cloud.xmax.22duck.cn/open/api/v1/temporary-api-key"
lock = threading.Lock()
active = {}
permanent = os.environ.pop("ORDOS_ROOM_KEY", "").strip()
# 密钥只从环境变量或本机 var/xmax.key 读，不进仓库。回归用的隔离数据目录不读文件，免得测试花钱。
if not permanent and not os.getenv("ORDOS_DATA"):
    try:
        with open(os.path.join(os.path.dirname(__file__), "..", "var", "xmax.key")) as f:
            permanent = f.read().strip()
    except OSError:
        pass
# 每轮试穿 60 秒，从 AI 画面出来算起，到点前端自动断开。连接等待最多约 36 秒，另算。
seconds = 60
# 服务端兜底：等待 + 试穿之后还没结束就收回凭证。
grace = 45
points = 60


def enabled():
    return bool(
        permanent
        or (os.getenv("ORDOS_TRYON_LIVE") == "1" and os.getenv("XMAX_API_KEY"))
    )


def call(method, path="", payload=None):
    body = json.dumps(payload).encode() if payload else None
    req = urllib.request.Request(
        BASE + path,
        data=body,
        method=method,
        headers={
            "Content-Type": "application/json",
            "X-Api-Key": permanent or os.environ["XMAX_API_KEY"],
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            obj = json.load(response)
    except urllib.error.HTTPError as exc:
        raise ValueError(f"平台请求未完成（{exc.code}），请检查账户状态") from None
    except Exception:
        raise ValueError("无法连接 Xmax，请检查网络") from None
    if not obj.get("success"):
        raise ValueError("平台未能开通本次试穿，请检查积分和账号配置")
    return obj.get("data")


def open_room():
    if not enabled():
        raise ValueError("试衣间还没有连接 Xmax")
    with lock:
        if active and active["expires"] > time.monotonic():
            # 同一时间只开一面镜子。告诉后来的人大概等多久，而不是只报错。
            wait = max(5, int(active["expires"] - time.monotonic()))
            raise ValueError(f"前面有人正在试穿，约 {wait} 秒后轮到你，可以先看换装回放")
        data = call(
            "POST",
            payload=dict(
                expireSeconds=seconds + grace + 10,
                pointsLimit=points,
                temporaryApiKeySessionLimit=1,
            ),
        )
        key = data["temporaryApiKey"]
        if not key.startswith("tk-"):
            raise ValueError("未能创建临时会话")
        session = secrets.token_hex(16)
        active.update(key=key, session=session, expires=time.monotonic() + seconds + grace)
        timer = threading.Timer(seconds + grace, close_room, args=(session,))
        timer.daemon = True
        timer.start()
        return dict(session=session, key=key, seconds=seconds, points=points)


def close_room(session):
    with lock:
        if not active or active.get("session") != session:
            return dict(ended=True)
        key = active["key"]
        try:
            call("PUT", f"/{key}/inactive")
        except ValueError:
            return dict(ended=False)
        active.clear()
        try:
            spent = call("GET", f"/{key}/status").get("consumedCredit")
        except Exception:
            spent = None
        return dict(ended=True, spent=spent)
