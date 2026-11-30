#!/usr/bin/env python3
"""改总计划“模块清单”里某个模块的进度，然后重新生成进度页。只改那一行的那几栏。

用法：
  python3 scripts/set-status.py <项目> <版本> <模块号> 栏=值 [栏=值 ...]
例子：
  python3 /Users/soul/work/MakeCodePlanWord/scripts/set-status.py 喵喵漫剧网页端 v1.1.0 M08 后端=完成
  python3 /Users/soul/work/MakeCodePlanWord/scripts/set-status.py 喵喵漫剧网页端 v1.1.0 M08 前端=完成 自审=通过 状态=待检验
  python3 /Users/soul/work/MakeCodePlanWord/scripts/set-status.py 喵喵漫剧网页端 v1.1.0 M08 检验=检验中
  python3 /Users/soul/work/MakeCodePlanWord/scripts/set-status.py 喵喵漫剧网页端 v1.1.0 M08 检验=有问题 备注=M08-03删除按钮颜色不对

能改的栏和能填的词：
  后端、前端：待开始 / 进行中 / 完成 / —
  自审：未开始 / 通过 / 有遗留
  检验：未开始 / 检验中 / 有问题 / 修复中 / 待复测 / 通过
  状态：草稿 / 已审核 / 执行中 / 阻塞 / 待检验 / 待验收 / 通过
  等谁：Claude / Codex / 用户 / —      （不写时按“状态”自动填）
  只改“检验”时，“状态”“等谁”自动跟着变：
    检验中 → 待检验 / Codex（Codex 开工第一步）     有问题 → 执行中 / 用户（Codex 做完，有没过的；等用户看完报告发给 Claude）
    修复中 → 执行中 / Claude（Claude 开始修）       待复测 → 待检验 / Codex（Claude 修完、提交了）
    通过   → 看模块计划 §0 的“功能级别”：简单功能 → 通过 / —（Codex 全过就算通过，不用用户验收）；
             主功能（或没写）→ 待验收 / 用户（用户按 §8“用户验收：主流程”走一遍）
    有没测 → 待验收 / 用户（没有“不过”，但有没测到的；Claude 已把没测清单和建议一次性列给用户，等用户拍板）
  每次改动都记进工作台根目录的 .progress-log.jsonl（洛杉矶时间），进度页用它显示“从几点开始”。
  分支、备注：随便写，一句话，不能有竖线

把“状态”改成“通过”时，任务台账（任务台账.json）里这个模块还在“等你确认”的开发 / 修复任务也一起关成“通过”，
免得模块通过了、进度页还在“等你决定”里催你验收（task.py 改任务会顺带改模块清单，这里补上反方向）。
模块清单里多出“简称”等栏时（任务系统只把简称存在 任务台账.json 里、页面显示时合并），本脚本仍按表头定位那一行，不受影响。
"""
import fcntl
import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("MAKECODE_ROOT") or SCRIPTS.parent)
ALLOWED = {
    "后端": ["待开始", "进行中", "完成", "—"],
    "前端": ["待开始", "进行中", "完成", "—"],
    "自审": ["未开始", "通过", "有遗留", "—"],
    "检验": ["未开始", "检验中", "有问题", "修复中", "待复测", "有没测", "通过", "—"],
    "状态": ["草稿", "已审核", "执行中", "阻塞", "待检验", "待验收", "通过"],
    "等谁": ["Claude", "Codex", "用户", "—"],
}
FREE = ["分支", "备注"]
WAIT_BY_CHECK = {"有问题": "用户"}   # Codex 做完有问题：等用户去 Codex 看报告、发给 Claude；Claude 开始修（修复中）才是 Claude
WAIT_BY_STATE = {"草稿": "用户", "已审核": "Claude", "执行中": "Claude", "阻塞": "用户",
                 "待检验": "Codex", "待验收": "用户", "通过": "—"}
STATE_BY_CHECK = {"检验中": "待检验", "有问题": "执行中", "修复中": "执行中", "待复测": "待检验",
                  "有没测": "待验收", "通过": "待验收"}
# “检验=通过”时按模块计划 §0 的“功能级别”决定：简单功能 → 直接“通过”；主功能（或没写、读不到）→“待验收”，等用户走主流程。
# “有没测”：没有“不过”，但有没测到的项，Claude 已把没测清单（原因 + 建议放过 / 留到 M99）一次性列给用户，等用户拍板。
LOG = ROOT / ".progress-log.jsonl"


class Rejected(Exception):
    """拒绝改动，理由照“没有改。……”的风格打印。"""


def now_la():
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Los_Angeles"))
    except Exception:
        return datetime.now()


def fail(msg):
    raise Rejected(msg)


def find_project(key):
    reg = json.loads((ROOT / "workspace-registry.json").read_text(encoding="utf-8"))
    names = [p["name"] for p in reg["projects"]]
    exact = [p for p in reg["projects"] if key == p["name"] or key in p.get("aliases", [])]
    if len(exact) == 1:
        return exact[0]["name"]
    part = [p["name"] for p in reg["projects"] if key in p["name"]]
    if len(part) == 1:
        return part[0]
    fail(f"找不到唯一的项目“{key}”。" + (f"带这几个字的有：{'、'.join(part)}，请写全名。" if part else f"登记的项目有：{'、'.join(names)}"))


def validate_changes(args):
    """把“栏=值”列表校验成一个 {栏: 值} 字典，用词不对就 Rejected。"""
    changes = {}
    for arg in args:
        if "=" not in arg:
            fail(f"“{arg}”不是“栏=值”的写法。")
        k, v = arg.split("=", 1)
        k, v = k.strip(), v.strip()
        if k in ALLOWED:
            if v == "-":
                v = "—"
            if v not in ALLOWED[k]:
                fail(f"“{k}”只能填：{' / '.join(ALLOWED[k])}，你填的是“{v}”。别的说明写到 备注=… 里。")
        elif k in FREE:
            if "|" in v or "\n" in v:
                fail(f"“{k}”里不能有竖线和换行。")
        else:
            fail(f"没有“{k}”这一栏。能改的栏：{'、'.join(list(ALLOWED) + FREE)}")
        changes[k] = v
    return changes


def module_plan_files(project, version, module):
    d = ROOT / "projects" / project / version / "04-开发计划" / "模块"
    if not d.is_dir():
        return []
    return sorted(f for f in d.glob(f"{module}*.md") if f.name[len(module):len(module) + 1] in ("-", "_", " ", "."))


def plan_level(path):
    """读一份模块计划 §0 的“功能级别”。返回 简单功能 / 主功能 / None（没写或还是模板占位）。"""
    try:
        for l in Path(path).read_text(encoding="utf-8").splitlines():
            if l.startswith("|") and "功能级别" in l:
                cells = [c.strip() for c in l.strip().strip("|").split("|")]
                val = " ".join(cells[1:]) if len(cells) > 1 else ""
                has_s, has_m = "简单功能" in val, "主功能" in val
                if has_s and not has_m:
                    return "简单功能"
                if has_m and not has_s:
                    return "主功能"
                return None
    except OSError:
        return None
    return None


def module_level(project, version, module):
    """模块的功能级别：这个模块的计划全部写明“简单功能”才算简单功能；其他情况一律按主功能（宁可多让用户看一眼）。"""
    levels = [plan_level(f) for f in module_plan_files(project, version, module)]
    return "简单功能" if levels and all(x == "简单功能" for x in levels) else "主功能"


def derive_changes(changes, level="主功能"):
    """只改“检验”或“状态”时，自动把“状态”“等谁”补齐；“通过”带上日期。返回新字典（不改入参）。
    level 是模块计划写的功能级别：简单功能的“检验=通过”直接到“状态=通过”，主功能到“待验收”。"""
    changes = dict(changes)
    if "检验" in changes and "状态" not in changes and changes["检验"] in STATE_BY_CHECK:
        changes["状态"] = STATE_BY_CHECK[changes["检验"]]
        if changes["检验"] == "通过" and level == "简单功能":
            changes["状态"] = "通过"
    if "检验" in changes and "等谁" not in changes and changes["检验"] in WAIT_BY_CHECK:
        changes["等谁"] = WAIT_BY_CHECK[changes["检验"]]
    if "状态" in changes and "等谁" not in changes:
        changes["等谁"] = WAIT_BY_STATE[changes["状态"]]
    if changes.get("状态") == "通过":
        changes["状态"] = f"通过（{now_la().strftime('%Y-%m-%d')}）"
    return changes


def apply_status(project, version, module, changes):
    """把 changes 写进总计划模块清单里的那一行。返回 (before, after, header)。不写日志、不重新生成页面。"""
    plan = ROOT / "projects" / project / version / "04-开发计划" / "开发计划.md"
    if not plan.exists():
        fail(f"找不到总计划：{plan}")
    with open(plan, "r+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)          # 几个对话同时改时排队，不互相覆盖
        lines = f.read().split("\n")
        start = next((i for i, l in enumerate(lines) if l.startswith("## ") and "模块清单" in l), None)
        if start is None:
            fail("总计划里没有“模块清单”一节。")
        header_i = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("|")), None)
        if header_i is None:
            fail("“模块清单”一节里没有表格。")
        header = [c.strip() for c in lines[header_i].strip().strip("|").split("|")]
        missing = [k for k in changes if k not in header]
        if missing:
            fail(f"模块清单没有这几栏：{'、'.join(missing)}。这份总计划是旧格式，先按 templates/version/04-开发计划/开发计划.md 把表头补齐。")
        row_i = None
        for i in range(header_i + 2, len(lines)):
            if not lines[i].startswith("|"):
                break
            if lines[i].strip().strip("|").split("|")[0].strip() == module:
                row_i = i
                break
        if row_i is None:
            fail(f"模块清单里没有 {module} 这一行。")
        cells = [c.strip() for c in lines[row_i].strip().strip("|").split("|")]
        if len(cells) != len(header):
            fail(f"{module} 这一行的格子数（{len(cells)}）和表头（{len(header)}）对不上，可能某个格子里有竖线，先手动修好。")
        before = dict(zip(header, cells))
        for k, v in changes.items():
            cells[header.index(k)] = v
        lines[row_i] = "| " + " | ".join(cells) + " |"
        f.seek(0)
        f.write("\n".join(lines))
        f.truncate()
    return before, dict(zip(header, cells)), header


def log_change(project, version, module, changes):
    try:
        with open(LOG, "a", encoding="utf-8") as log:
            log.write(json.dumps({"时间": now_la().strftime("%Y-%m-%d %H:%M"), "项目": project, "版本": version,
                                  "模块": module, "改动": changes}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def regenerate():
    subprocess.run([sys.executable, str(SCRIPTS / "progress.py")], check=False)


def close_confirm_tasks(project, version, module):
    """模块改成“通过”后：把任务台账里这个模块还在“等你确认”的开发 / 修复任务关成“通过”。
    其他没关闭的任务不动，只提示一句。只在命令行运行 set-status.py 时调用；
    task.py 自己改模块行用的是 apply_status，不会走到这里，不会来回触发。"""
    notes = []
    if not (ROOT / "看板" / "任务台账.json").exists():
        return notes
    try:
        spec = importlib.util.spec_from_file_location("task_for_set_status", SCRIPTS / "task.py")
        tk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tk)
        with tk.ledger_rw() as ledger:
            for tid, t in ledger.get("任务", {}).items():
                if (t.get("项目"), t.get("版本"), t.get("模块")) != (project, version, module) or t.get("类型") == "测试":
                    continue
                fid = tk.full_id(t, tid)
                if t.get("状态") == "等你确认":
                    tk.record(t, "通过", "模块清单改成通过（set-status.py），任务跟着关闭")
                    tk.log_progress({"时间": tk.stamp_now(), "任务": fid, "模块": module, "项目": project,
                                     "版本": version, "状态": "通过"})
                    notes.append(f"任务 {fid} 等你确认 → 通过（跟着模块一起关）")
                elif t.get("状态") not in tk.CLOSED:
                    notes.append(f"任务 {fid} 还是“{t.get('状态')}”，没动；确实做完了用 task.py set {fid} … 改")
    except Exception as e:                      # 台账读写出问题不影响模块清单已经改好的结果
        notes.append(f"（没同步任务台账：{e}）")
    return notes


def main():
    if len(sys.argv) < 5 or any("=" not in a for a in sys.argv[4:]):
        print(__doc__)
        return 2
    try:
        project = find_project(sys.argv[1])
        version, module = sys.argv[2], sys.argv[3].upper()
        changes = derive_changes(validate_changes(sys.argv[4:]), module_level(project, version, module))
        before, after, _ = apply_status(project, version, module, changes)
    except Rejected as e:
        print("没有改。" + str(e))
        return 1
    log_change(project, version, module, changes)
    print(f"已更新 {project} {version} {module}：" + "；".join(f"{k} {before[k] or '（空）'} → {v}" for k, v in changes.items()))
    print("现在这一行：" + "，".join(f"{k} {after.get(k, '')}" for k in ["后端", "前端", "自审", "检验", "状态", "等谁"] if k in after), flush=True)
    if str(changes.get("状态", "")).startswith("通过"):
        for n in close_confirm_tasks(project, version, module):
            print(n, flush=True)
    regenerate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
