#!/usr/bin/env python3
"""改一份给 Codex 的计划（检验 / 复检 / 修复 / 联调）开头那一行“状态”，然后重新生成进度页。

用法：
  python3 scripts/plan-status.py <计划文件的绝对路径 或 任务号> <状态> [谁]
  python3 scripts/plan-status.py <计划文件的绝对路径 或 任务号> 阻塞 "要你决定：……"
第一个参数也可以写任务号（M10-T015 或 T015）：按任务现在走到哪，自动找到对应的计划文件
（执行阶段用执行计划，检测阶段用检测计划）。
状态只能填五个词：
  未就绪   提前写好、代码还没写完，不能交给 Codex（进度页不提醒你交）
  待执行   可以交给 Codex 了（进度页列在“等你做的事 · 交给 Codex”）
  执行中   Codex 开工第一步改；会写上谁、几点开始（进度页列在“正在进行”）
           Claude 收到 Codex 的检验结果也改这个（谁写 Claude，计划留在 待检验/ 不动），
           进度页就不再提醒用户“去 Codex 看结果”，改成“正在进行 · Claude 在看结果”
  已完成   Codex 做完改；文件在 待执行/ 里时自动移到同级的 待检验/
  阻塞     卡住了、要用户决定：先运行这条（第三个参数写要用户决定什么），再在对话里问用户；
           用户答复后运行“执行中”继续（进度页把它排在“等你做的事”最前面，标“要你决定”）
“谁”不写时是 Codex。
计划属于某个任务（登记在 任务台账.json 里）时，改完会顺带把台账里那个任务的状态改好（见 task.py 2.4 的对应表）。
例子：
  python3 /Users/soul/work/MakeCodePlanWord/scripts/plan-status.py /Users/soul/work/MakeCodePlanWord/projects/喵喵漫剧网页端/v1.1.0/04-开发计划/待执行/联调-M10-资产详情.md 执行中
  python3 /Users/soul/work/MakeCodePlanWord/scripts/plan-status.py /Users/soul/work/MakeCodePlanWord/projects/喵喵漫剧网页端/v1.1.0/04-开发计划/待检验/复检-M02M07M11.md 执行中 Claude
每次改动都记进工作台根目录的 .progress-log.jsonl（洛杉矶时间）。
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("MAKECODE_ROOT") or SCRIPTS.parent)
MAC_ROOT = "/Users/soul/work/MakeCodePlanWord"
WORDS = ["未就绪", "待执行", "执行中", "已完成", "阻塞"]
LOG = ROOT / ".progress-log.jsonl"
STATUS = re.compile(r"状态[：:]\s*\*\*(.+?)\*\*")
LOOSE = re.compile(r"状态[：:]\s*(未就绪|待执行|执行中|已完成|待检验|阻塞)")   # 没加粗的旧写法：只换这几个字，后面的说明留着
FOLDERS = ("待执行", "待检验", "已执行")


class Rejected(Exception):
    pass


def now_la():
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Los_Angeles"))
    except Exception:
        return datetime.now()


def fail(msg):
    raise Rejected(msg)


def _load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def resolve(arg):
    p = Path(arg).expanduser()
    if p.exists():
        return p
    if arg.startswith(MAC_ROOT):          # 在 Claude 的环境里，同一个工作台挂在别的路径
        q = ROOT / arg[len(MAC_ROOT):].lstrip("/")
        if q.exists():
            return q
    fail(f"找不到文件：{arg}")


def status_text(word, who, reason, stamp):
    return {"未就绪": "未就绪", "待执行": "待执行",
            "执行中": f"执行中（{who}，{stamp.strftime('%m-%d %H:%M')} 开始）",
            "已完成": f"已完成（{who}，{stamp.strftime('%m-%d %H:%M')}）",
            "阻塞": f"阻塞（{who}，{stamp.strftime('%m-%d %H:%M')}：{reason}）"}[word]


def apply_plan_status(path, word, who="Codex", reason=""):
    """把计划开头那一行状态改成 word，必要时把文件从 待执行/ 移到 待检验/。
    返回 {path, before, text, moved, folder}。不写日志、不重新生成页面、不碰台账。"""
    path = Path(path)
    box = next((a for a in path.parents if a.name in FOLDERS), None)
    if path.suffix != ".md" or box is None:
        fail("只能改 待执行、待检验、已执行 三个文件夹（含它们的子文件夹）里的 .md 计划。")
    stamp = now_la()
    text = status_text(word, who, reason, stamp)
    lines = path.read_text(encoding="utf-8").split("\n")
    hit = next((i for i, l in enumerate(lines[:20]) if STATUS.search(l)), None)
    loose = next((i for i, l in enumerate(lines[:20]) if LOOSE.search(l)), None) if hit is None else None
    if loose is not None:                 # 旧写法：只替换状态那几个字（连同紧跟的括号），后面的说明留着
        before = LOOSE.search(lines[loose]).group(0)
        lines[loose] = LOOSE.sub(f"状态：**{text}**", lines[loose], count=1)
    elif hit is None:                     # 没有状态行：在标题下面加一行
        title = next((i for i, l in enumerate(lines) if l.startswith("# ")), -1)
        lines.insert(title + 1, "")
        lines.insert(title + 2, f"> 状态：**{text}**")
        before = "（没有状态行）"
    else:
        before = STATUS.search(lines[hit]).group(1)
        lines[hit] = STATUS.sub(f"状态：**{text}**", lines[hit], count=1)
    path.write_text("\n".join(lines), encoding="utf-8")
    moved, new_path = "", path
    if word == "已完成" and box.name == "待执行":
        target = box.parent / "待检验" / path.relative_to(box)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            fail(f"状态已改，但 待检验/ 里已经有同名文件，没有移动：{target}")
        path.rename(target)
        moved = f"，已移到 待检验/{path.relative_to(box)}"
        new_path = target
    folder = next((a.name for a in new_path.parents if a.name in FOLDERS), box.name)
    return {"path": new_path, "before": before, "text": text, "moved": moved, "folder": folder}


def log_change(path, word, who, reason):
    try:
        with open(LOG, "a", encoding="utf-8") as log:
            log.write(json.dumps({"时间": now_la().strftime("%Y-%m-%d %H:%M"), "计划": str(path.relative_to(ROOT)),
                                  "状态": word, "谁": who, "原因": reason}, ensure_ascii=False) + "\n")
    except (OSError, ValueError):
        pass


def main():
    if len(sys.argv) not in (3, 4):
        print(__doc__)
        return 2
    word = sys.argv[2].strip()
    extra = sys.argv[3].strip() if len(sys.argv) == 4 else ""
    who = extra if extra and word != "阻塞" else "Codex"
    reason = extra if word == "阻塞" else ""
    task = _load("task")
    try:
        if word == "阻塞" and not reason:
            fail("阻塞要写清楚要用户决定什么，例如：… 阻塞 \"要你决定：能不能重启本机 8080 后端\"")
        if "*" in reason or "\n" in reason:
            fail("原因里不能有星号和换行。")
        if word not in WORDS:
            fail(f"状态只能填：{' / '.join(WORDS)}，你填的是“{word}”。")
        arg = sys.argv[1].strip()
        tid = task.parse_task_id(arg)
        if tid:                           # 第一个参数写的是任务号
            path = task.resolve_task_plan(tid, word)
        else:
            path = resolve(arg)
        info = apply_plan_status(path, word, who, reason)
        note = task.sync_task_from_plan(path, info["path"], word, who, info["folder"], reason)
    except (Rejected, task.Rejected) as e:
        print("没有改。" + str(e))
        return 1
    log_change(info["path"], word, who, reason)
    print(f"已更新 {info['path'].name}：{info['before']} → {info['text']}{info['moved']}"
          + (f"\n{note}" if note else ""), flush=True)
    subprocess.run([sys.executable, str(SCRIPTS / "progress.py")], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
