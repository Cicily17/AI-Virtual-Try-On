"""仅限组织者的 Atypica 调研。任务在供应商侧运行，发布与取回分离。"""

from html.parser import HTMLParser
import json
import hashlib
import re
import secrets
from threading import Lock
import os
import uuid

import httpx

from . import content, store
from .industry import check


class Report(HTMLParser):
    """外部报告只取文本供人工校阅，不执行脚本、不呈现嵌入页面。"""

    def __init__(self):
        super().__init__()
        self.hidden = 0
        self.lines = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.lines.append(data.strip())


PORTAL = "https://tryon.palandiyr.com/atypica/"
LOCK = Lock()
NEEDED = {
    "atypica_study_" + x
    for x in (
        "create",
        "get_messages",
        "submit_tool_result",
        "send_text_message",
        "get_report",
    )
}


def private(name):
    # 测试目录和生产凭据完全隔离。
    base = store.DATA if os.getenv("ORDOS_DATA") else store.DATA.parent
    return base / "private" / name


def key():
    value = os.getenv("ATYPICA_API_KEY", "").strip()
    if not value:
        try:
            value = private("atypica.key").read_text().strip()
        except OSError:
            return ""
    return value if value.isascii() and not any(x.isspace() for x in value) else ""


def protected():
    return os.getenv("ORDOS_DESK_OPEN") == "1" or os.getenv(
        "ORDOS_BIND", "127.0.0.1"
    ) not in ("127.0.0.1", "localhost", "::1")


def admin_ok(password):
    try:
        digest = private("atypica-admin.sha256").read_text().strip()
    except OSError:
        return False
    return secrets.compare_digest(hashlib.sha256(password).hexdigest(), digest)


def _reply(response):
    if "text/event-stream" in response.headers.get("content-type", ""):
        for part in response.text.replace("\r\n", "\n").split("\n\n"):
            lines = [x[5:].lstrip() for x in part.splitlines() if x.startswith("data:")]
            if not lines or lines == ["[DONE]"]:
                continue
            obj = json.loads("\n".join(lines))
            if obj.get("id") == 1:
                return obj
        raise KeyError("no reply")
    return response.json()


def rpc(method, params, credential=None):
    credential = key() if credential is None else credential
    check(credential, "Atypica 尚未授权，请在服务端配置专用 API Key。")
    try:
        r = httpx.post(
            "https://atypica.ai/mcp",
            timeout=55,
            follow_redirects=False,
            headers={
                "Authorization": "Bearer " + credential,
                "Accept": "application/json, text/event-stream",
            },
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
        )
    except httpx.HTTPError:
        raise ValueError(
            "连接 Atypica 超时或网络异常。若刚发起任务，请先核对平台记录，避免重复扣费。"
        ) from None
    if r.status_code in (401, 403):
        raise ValueError("Atypica 授权未通过，请检查密钥与账号权限。")
    if r.status_code == 402:
        raise ValueError("Atypica 额度不足，请核对平台账号。")
    if r.status_code == 429:
        raise ValueError("Atypica 请求过于频繁，请稍后重试。")
    try:
        r.raise_for_status()
        result = _reply(r)["result"]
        if not isinstance(result, dict) or result.get("isError"):
            raise KeyError()
        if method == "tools/list":
            return result
        structured = result.get("structuredContent")
        if isinstance(structured, dict):
            return structured
        for block in result.get("content", []):
            if block.get("type") == "text":
                try:
                    value = json.loads(block["text"])
                except ValueError:
                    continue
                if isinstance(value, dict):
                    return value
        raise KeyError()
    except (httpx.HTTPError, LookupError, ValueError, TypeError, AttributeError):
        raise ValueError(
            "Atypica 未返回有效结果，请先核对账号、任务和额度，避免重复创建。"
        ) from None


def call(tool, **args):
    return rpc("tools/call", dict(name="atypica_study_" + tool, arguments=args))


def setup(db):
    db.execute("""create table if not exists industry_tasks(
        id text primary key, title text, token text, created text, report text)""")
    db.execute("""create table if not exists industry_connection(
        provider text primary key, fingerprint text, success integer, checked text)""")


def state(db):
    setup(db)
    credential = key()
    saved = db.execute(
        "select fingerprint,success,checked from industry_connection where provider='atypica'"
    ).fetchone()
    same = bool(
        credential
        and saved
        and saved[0] == hashlib.sha256(credential.encode()).hexdigest()
    )
    count, reports = db.execute(
        "select count(*),count(report) from industry_tasks"
    ).fetchone()
    return dict(
        enabled=bool(credential),
        verified=bool(same and saved[1]),
        checked=saved[2] if same else "",
        count=count,
        reports=reports,
    )


def status():
    with store.db() as db:
        return state(db)


def verify(candidate=None):
    credential = key() if candidate is None else candidate
    check(credential, "尚未配置调研账号。请向平台负责人申请 Atypica 授权。")
    ok = False
    try:
        methods = {
            x.get("name")
            for x in rpc("tools/list", {}, credential).get("tools", [])
            if isinstance(x, dict)
        }
        check(NEEDED <= methods, "账号没有完整的 Atypica 调研工具权限。")
        if candidate is not None:
            path = private("atypica.key")
            path.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
            try:
                with os.fdopen(
                    os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w"
                ) as out:
                    out.write(candidate)
            except FileExistsError:
                raise ValueError("已有账号，不能覆盖。请刷新页面并验证连接。") from None
        ok = True
    finally:
        with store.db() as db:
            setup(db)
            db.execute(
                "insert or replace into industry_connection values(?,?,?,?)",
                (
                    "atypica",
                    hashlib.sha256(credential.encode()).hexdigest(),
                    int(ok),
                    content.now(),
                ),
            )
    return status()


def bind(value):
    # 仅允许受保护的 HTTPS 调研入口进行首次绑定，后续换钥由部署端处理。
    with LOCK:
        check(not key(), "已配置账号，请验证现有连接。")
        check(
            isinstance(value, str)
            and re.fullmatch(r"atypica_[A-Za-z0-9._~-]{8,4096}", value),
            "请填写 Atypica 专用 API Key。",
        )
        return verify(candidate=value)


def task(data):
    if data.get("action") == "verify":
        return verify()
    if data.get("action") in ("start", "answer"):
        with LOCK:
            return _task(data)
    return _task(data)


def validate_choice(questions, output):
    check(isinstance(output, dict) and questions, "请刷新并确认调研问题")
    if output == {"skipped": True}:
        return
    choices = [output] if len(questions) == 1 else output.get("answers")
    check(
        isinstance(choices, list) and len(choices) == len(questions), "请答完本轮问题"
    )
    for q, choice in zip(questions, choices):
        check(isinstance(choice, dict), "请核对答案格式")
        if len(questions) > 1:
            check(
                choice.get("label") == (q.get("label") or q["question"]),
                "问题已变更，请刷新",
            )
        selected = choice.get("answer")
        check(
            isinstance(selected, list)
            and 0 < len(selected) <= (q.get("maxSelect") or len(q["options"]))
            and all(isinstance(v, str) and v in q["options"] for v in selected)
            and len(set(selected)) == len(selected),
            "请核对所选答案和选项数量",
        )


def warning(result):
    if (
        result.get("reason") == "quota_exceeded"
        or result.get("status") == "saved_no_ai"
    ):
        return "问题已保存，但账号额度不足。请在 Atypica 核对额度，不要重复创建任务。"
    if result.get("status") == "ai_failed":
        return "问题已保存，但研究员未能启动，请查看原任务。"
    return ""


def _task(data):
    with store.db() as db:
        setup(db)
        if data.get("action") == "list":
            return dict(
                **state(db),
                tasks=[
                    dict(id=i, title=t, created=d, ready=bool(ready))
                    for i, t, d, ready in db.execute(
                        "select id,title,created,report is not null from industry_tasks order by rowid desc"
                    )
                ],
            )
        if data.get("action") == "start":
            if protected():
                check(state(db)["verified"], "请先验证 Atypica 调研权限。")
            question = str(data.get("question") or "").strip()
            check(
                0 < len(question) <= 5000 and data.get("confirmed") is True,
                "请填写研究问题并确认发起",
            )
            request = data.get("requestId")
            if request:
                check(
                    isinstance(request, str) and re.fullmatch(r"[0-9a-f]{32}", request),
                    "调研请求编号无效",
                )
                old = db.execute(
                    "select title from industry_tasks where id=?", (request,)
                ).fetchone()
                if old:
                    check(old[0] == question[:100], "请刷新后重新提交研究问题")
                    return dict(id=request)
            result = call("create", content=question)
            token = result.get("userChatToken") or result.get("token")
            check(
                isinstance(token, str) and token,
                "Atypica 未返回任务编号。请先在平台核对，避免重复创建。",
            )
            ident = request or uuid.uuid4().hex
            db.execute(
                "insert into industry_tasks values(?,?,?,?,null)",
                (ident, question[:100], token, content.now()),
            )
            return (
                dict(id=ident, warning=warning(result))
                if warning(result)
                else dict(id=ident)
            )
        check(data.get("action") in ("read", "answer"), "未知调研操作")
        ident = data.get("id")
        row = db.execute(
            "select token,report from industry_tasks where id=?", (ident,)
        ).fetchone()
        check(row, "没有这个平台任务")
        token, saved = row
        if saved:
            return json.loads(saved)
        study = call("get_messages", userChatToken=token, tail=6)
        nxt = study["next"]
        kind = nxt["kind"]
        if data.get("action") == "answer":
            check(data.get("confirmed") is True, "请确认后提交")
            if kind == "tool_result" and nxt["toolCallId"] == data.get("request"):
                output = data.get("answer")
                if nxt["toolType"] == "tool-makeStudyPlan":
                    check(
                        isinstance(output, dict)
                        and type(output.get("confirmed")) is bool,
                        "请确认或退回方案",
                    )
                elif nxt["toolType"] == "tool-requestInteraction":
                    validate_choice(nxt.get("questions"), output)
                else:
                    raise ValueError("请在 Atypica 核对这个研究步骤")
                reply = call(
                    "submit_tool_result",
                    userChatToken=token,
                    toolCallId=nxt["toolCallId"],
                    output=output,
                )
            elif kind in ("text_message", "stalled") and data.get("text"):
                reply = call(
                    "send_text_message",
                    userChatToken=token,
                    text=str(data["text"])[:3000],
                )
            else:
                raise ValueError("任务状态有变，请刷新后再答复")
            return dict(
                kind="stalled" if warning(reply) else "running", warning=warning(reply)
            )
        if kind == "artifact_ready" and nxt.get("artifactType") == "report":
            raw = call("get_report", token=nxt["token"])
            doc = Report()
            doc.feed(raw["content"])
            report = dict(
                kind="report",
                title=raw.get("title") or study.get("title"),
                date=raw["generatedAt"][:10],
                text="\n".join(doc.lines)[:100000],
            )
            db.execute(
                "update industry_tasks set report=? where id=?",
                (content.dump(report), ident),
            )
            return report
        return dict(
            kind=kind,
            plan=nxt.get("plan"),
            questions=nxt.get("questions"),
            request=nxt.get("toolCallId"),
            steps=len(study.get("steps", [])),
            progress=[
                dict(
                    kind=step["kind"],
                    state=step["state"],
                    summary=step.get("summary", "")[:1000],
                )
                for step in study.get("steps", [])
            ],
            message=next(
                (
                    e["text"]
                    for e in reversed(study.get("conversation", []))
                    if e["type"] == "agent"
                ),
                "",
            ),
        )
