#!/usr/bin/env python3
"""Claude Code 的 UserPromptSubmit 钩子：开工、卡住答复后自动改任务状态。

装在 ~/.claude/settings.json 里，用户每发一条消息时 Claude Code 自动运行（出处 workflow/05-开发.md 第 13 节）。
只做两件事，别的都不动：
  - 消息里认出的任务是“待执行”、执行方是 Claude Code → 自动改“执行中”（开工）。
  - 会话记着的任务是“卡住”、卡住前在 Claude Code 手里（执行中 / 检测中）→ 自动“继续”。
任何情况都以退出码 0 结束，绝不拦用户的消息；改了才向标准输出写一句事实（会进 Claude Code 上下文），
没改不输出。状态只通过同目录的 task.py 改，不自己写台账；读台账、认工作台根目录沿用 task.py 的做法
（认 MAKECODE_ROOT 环境变量）。会话→任务的记忆放工作台根目录 .task-sessions.json，只留最近 50 个会话。
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("MAKECODE_ROOT") or SCRIPTS.parent).resolve()
LEDGER = ROOT / "看板" / "任务台账.json"
SESSIONS = ROOT / ".task-sessions.json"
SESSION_LIMIT = 50

# 用户消息原文所在的字段（§1 用临时钩子抓真实 stdin 确认过）。
MESSAGE_FIELD = "prompt"

# 消息里带模块前缀的任务号，如 M09-T017、L06-T014、KB01-T041、GPU01-T003（新写法 代号+模块号）；
# 前后不接字母数字，路径里也能认出来。认的是后面的流水号，前缀老写法 / 新写法都行（C3）。
TASK_IN_TEXT = re.compile(r"(?<![0-9A-Za-z])([A-Za-z]{1,3}\d{2,})-[Tt](\d+)(?![0-9A-Za-z])")
CLOSED = {"通过", "不通过"}


def read_sessions():
    try:
        data = json.loads(SESSIONS.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def remember(session_id, full_id):
    items = [x for x in read_sessions() if x.get("session") != session_id]
    items.append({"session": session_id, "task": full_id})
    SESSIONS.write_text(json.dumps(items[-SESSION_LIMIT:], ensure_ascii=False, indent=2), encoding="utf-8")


def remembered(session_id):
    for x in reversed(read_sessions()):
        if x.get("session") == session_id:
            return x.get("task")
    return None


def load_tasks():
    try:
        return json.loads(LEDGER.read_text(encoding="utf-8")).get("任务", {})
    except Exception:
        return {}


def task_refs_in_text(text):
    """消息原文里像任务号的，取出 (前缀, T流水号)，按流水号去重；数个数在查台账之前。
    同一个流水号写了老写法和新写法（M10-T001 和 KB10-T001）算一个。"""
    refs, seen = [], set()
    for pref, serial in TASK_IN_TEXT.findall(text):
        tid = f"T{int(serial):03d}"
        if tid not in seen:
            seen.add(tid)
            refs.append((pref, tid))
    return refs


def valid_open_task(pref, tid, tasks, taskmod):
    """流水号在台账里、还没关闭，且前缀是这个任务的（老写法模块号 M10 或新写法 KB10）→ 返回任务记录。"""
    t = tasks.get(tid)
    if not t or t.get("状态") in CLOSED:
        return None
    raw = t.get("模块", "")
    disp = taskmod.mod_display(t.get("项目", ""), raw) if taskmod else raw
    return t if pref in (raw, disp) else None


def load_task_module():
    """导入同目录 task.py，复用排队判断（出处在那里，不在钩子里写第二份）。"""
    spec = importlib.util.spec_from_file_location("task_hook_task", SCRIPTS / "task.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def queue_reasons(full_id):
    """这个任务排队的原因（空=不排队）。出错当作不排队，绝不拦消息。"""
    try:
        mod = load_task_module()
        ledger = mod.read_ledger()
        return mod.wait_reasons(ledger, full_id.split("-")[-1]), mod
    except Exception:
        return [], None


def set_status(full_id, status):
    """只通过 task.py 改状态，env 里带着同一个 MAKECODE_ROOT；成功返回 True。"""
    r = subprocess.run(
        [sys.executable, str(SCRIPTS / "task.py"), "set", full_id, status],
        capture_output=True, text=True, env=dict(os.environ, MAKECODE_ROOT=str(ROOT)))
    return r.returncode == 0


def main():
    try:
        data = json.loads(sys.stdin.read())
    except Exception:
        return
    # 不是 JSON 对象，或 session_id / prompt 不是字符串：当作没有要做的事，静默退出 0。
    if not isinstance(data, dict):
        return
    session_id = data.get("session_id")
    message = data.get(MESSAGE_FIELD)
    if not isinstance(session_id, str) or not isinstance(message, str):
        return
    # 没会话号、或空回合（含 Claude Code 自己发起的空回合）：不认任务、不改状态。
    if not session_id or not message:
        return

    tasks = load_tasks()
    try:
        taskmod = load_task_module()
    except Exception:
        taskmod = None
    # 先在原文里数所有像任务号的（按流水号去重、查台账之前）。
    ids = task_refs_in_text(message)
    if len(ids) >= 2:
        return  # 两个及以上任务号：这一回合不记、不换、不改、不输出。
    if len(ids) == 1:
        pref, tid = ids[0]
        t = valid_open_task(pref, tid, tasks, taskmod)
        if not t:
            return  # 只有一个但台账里没有/已关闭/前缀对不上：这一回合什么都不动。
        full_id = f"{pref}-{tid}"
        remember(session_id, full_id)
    else:
        # 一个任务号都没有：沿用这个会话记着的任务，照原规则往下走。
        full_id = remembered(session_id)
        t = tasks.get(full_id.split("-")[-1]) if full_id else None
        if not t:
            return

    if t.get("状态") == "待执行" and t.get("执行方") == "ClaudeCode":
        reasons, mod = queue_reasons(full_id)
        if reasons:
            print(f'任务台账：{full_id} 还在排队，{mod.reason_text(reasons[0])}，没有自动改成执行中。')
            return
        if set_status(full_id, "执行中"):
            print(f'任务台账：{full_id} 已自动从“待执行”改成“执行中”。计划里“开工第一步”那条命令不用再运行。')
        return

    if t.get("状态") == "卡住":
        back = t.get("卡住前") or ""
        mine = (back == "执行中" and t.get("执行方") == "ClaudeCode") \
            or (back == "检测中" and t.get("检测方") == "ClaudeCode")
        if mine and set_status(full_id, "继续"):
            print(f'任务台账：{full_id} 已自动从“卡住”回到“{back}”。“答复后 … 继续”那条命令不用再运行。')


if __name__ == "__main__":
    # 兜底：出任何没想到的错都不输出、退出码 0，绝不拦用户的消息。
    try:
        main()
    except Exception:
        pass
