#!/usr/bin/env python3
"""检查一个版本的开发计划有没有守住 workflow/04-开发计划.md 的硬规定。

用法：python3 scripts/check-plan.py <版本文件夹的绝对路径>
例如：python3 scripts/check-plan.py /Users/soul/work/MakeCodePlanWord/projects/钢琴视奏/v2.2.0
“错误”必须改；“提醒”看一眼。有错误时退出码是 1。
"""
import re
import sys
from pathlib import Path

MODULE_MAX, MASTER_MAX, RESULT_MAX_CHARS = 400, 150, 400
NEW_TEMPLATE = "2026-12"  # 模块计划 §0“模板版本”不早于它的，查 check_rules 里新加的几项（2026-11-30 加）
MODULE_SECTIONS = ["接口改动总览", "开工条件", "规范", "界面与设计依据", "契约", "任务列表",
                   "不改动范围", "模块验收路径", "审核记录"]
MASTER_SECTIONS = ["接口改动总览", "打样", "模块清单", "问题清单"]
ALLOWED = {
    "后端": {"待开始", "进行中", "完成", "—", "-"},
    "前端": {"待开始", "进行中", "完成", "—", "-"},
    "自审": {"未开始", "通过", "有遗留", "—", "-"},
    "检验": {"未开始", "检验中", "有问题", "修复中", "待复测", "通过", "—", "-"},
    "状态": {"草稿", "已审核", "执行中", "阻塞", "待检验", "待验收", "通过"},
    "等谁": {"Claude", "Codex", "用户", "—", "-"},
}
errors, warns = [], []


def section(lines, keyword):
    """返回标题里含 keyword 的二级章节的行（不含标题）。"""
    start = next((i for i, l in enumerate(lines) if l.startswith("## ") and keyword in l), None)
    if start is None:
        return None
    out = []
    for l in lines[start + 1:]:
        if l.startswith("## "):
            break
        out.append(l)
    return out


def cells(line):
    return [re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", c).replace("**", "").strip() for c in line.strip().strip("|").split("|")]


def check_master(path):
    lines = path.read_text(encoding="utf-8").splitlines()
    name = path.name
    for k in MASTER_SECTIONS:
        if section(lines, k) is None:
            errors.append(f"{name}：缺“{k}”一节")
    body = len(lines) - len(section(lines, "接口改动总览") or []) - len(section(lines, "问题清单") or [])
    if body > MASTER_MAX:
        warns.append(f"{name}：{body} 行（不含总览和问题清单），超过 {MASTER_MAX} 行")
    if "改进度" not in "\n".join(lines):
        errors.append(f"{name}：缺“改进度”一节（写明模块清单用 set-status.py 改，见 workflow/04-开发计划.md 第 13 节）")
    table = [l for l in (section(lines, "模块清单") or []) if l.startswith("|")]
    if len(table) >= 3:
        header = cells(table[0])
        for col in ALLOWED:
            if col not in header:
                errors.append(f"{name}：模块清单缺“{col}”一栏")
        for row in table[2:]:
            d = dict(zip(header, cells(row)))
            for col, ok in ALLOWED.items():
                v = d.get(col, "")
                word = re.split(r"[（(]", v)[0].strip() if col == "状态" else v
                if col in d and word not in ok and v != "":
                    errors.append(f"{name}：{d.get('编号', '?')} 的“{col}”写的是“{v[:20]}”，只能写：{' / '.join(sorted(ok))}")


def check_module(path):
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    name = path.name
    if len(lines) > MODULE_MAX:
        warns.append(f"{name}：{len(lines)} 行，超过 {MODULE_MAX} 行，考虑再拆")
    for k in MODULE_SECTIONS:
        if section(lines, k) is None:
            errors.append(f"{name}：缺“{k}”一节")
    if "AC 对照表" not in text:
        errors.append(f"{name}：缺 AC 对照表")
    if "改进度" not in text or not ("set-status.py" in text or "task.py" in text):
        errors.append(f"{name}：缺“改进度”一节（开工、每做完一段、修问题、卡住时运行的 task.py / set-status.py 命令，见 workflow/04-开发计划.md 第 13 节）")
    if "会改的文件和目录" not in text:
        errors.append(f"{name}：基本信息里缺“会改的文件和目录”")
    if "测试基线" not in text:
        errors.append(f"{name}：开工条件里缺“测试基线”")
    check_level(name, lines)
    for l in section(lines, "界面与设计依据") or []:
        if l.startswith("|") and "待确认" in l:
            errors.append(f"{name}：§4 有“待确认”行，不能审核通过：{l[:50]}")
    tasks = re.findall(r"^#{3,4} ([BF]-\d+)", text, flags=re.M)
    refs = len(re.findall(r"对应接口改动", text))
    if tasks and refs < len(tasks):
        errors.append(f"{name}：{len(tasks)} 个任务里只有 {refs} 个写了“对应接口改动”")
    if re.search(r"^#{3,4} J-\d+", text, flags=re.M) or "假数据目录" in text:
        warns.append(f"{name}：还有联调任务（J-xx）或假数据的写法，是旧格式")
    for l in lines:
        if re.match(r"\s*-\s*\**结果\**[：:]", l) and len(l) > RESULT_MAX_CHARS:
            warns.append(f"{name}：有任务“结果”超过 {RESULT_MAX_CHARS} 字，长的说明写进问题清单或检验报告")
            break
    new = check_rules(name, text, lines)
    vague = ["按需", "酌情", "适当地", "优化一下", "参考现有实现", "参考类似页面"]
    if new:
        vague += ["若干", "等等", "完善", "必要时"]
    for word in vague:
        if word in text:
            warns.append(f"{name}：出现模糊词“{word}”")


def repo_paths(lines):
    """§0“涉及仓库（绝对路径）”一行里写的仓库目录。"""
    row = next((l for l in lines if l.startswith("|") and "涉及仓库" in l), "")
    found = re.findall(r"`(/[^`\s]+)`", row) or re.findall(r"(/Users/[^\s`'，；、（）()|]+)", row)
    return list(dict.fromkeys(p.rstrip("/") for p in found))


def check_rules(name, text, lines):
    """写计划必须读仓库规范、计划吸收仓库 16（workflow/04-开发计划.md「输入」第 4 条、第 4 节 §2 §3 §6）。
    只对 §0 写了“模板版本”且不早于 NEW_TEMPLATE 的计划报错误；旧计划只提醒仓库缺 CLAUDE.md。返回是不是新模板。"""
    m = re.search(r"^\|\s*模板版本\s*\|\s*(\d{4}-\d{2})", text, flags=re.M)
    new = bool(m and m.group(1) >= NEW_TEMPLATE)
    repos = repo_paths(lines)
    for r in repos:
        rp = Path(r)
        if rp.is_dir() and not (rp / "CLAUDE.md").exists():
            warns.append(f"{name}：仓库 {r} 根目录没有 CLAUDE.md，Claude Code 在这个仓库开对话时不会自动读规则")
    if not new:
        return False
    rules = section(lines, "规范") or []
    rows = [l for l in rules if l.startswith("|") and not re.match(r"^\|[\s:|-]+\|?$", l)]
    if not any("落在哪个任务" in l for l in rows):
        errors.append(f"{name}：§2 已读规范的表缺“落在哪个任务”一栏")
    body = [l for l in rows if "落在哪个任务" not in l]
    need = {"AGENTS.md": 0}
    for r in repos:
        rp = Path(r)
        if not rp.is_dir():
            warns.append(f"{name}：找不到仓库 {r}，没法核对它的规范文件")
            continue
        need["AGENTS.md"] += 1
        for f in sorted((rp / ".cursor" / "rules").glob("00-*.mdc"))[:1]:
            need[f.name] = need.get(f.name, 0) + 1
        if (rp / ".cursor" / "rules" / "16-先规划再编码.mdc").exists():
            need["16-先规划再编码.mdc"] = need.get("16-先规划再编码.mdc", 0) + 1
    for f, n in need.items():
        got = sum(1 for l in body if f in l)
        if got < n:
            errors.append(f"{name}：§2 已读规范里写了 {f} 的只有 {got} 行，涉及的 {n} 个仓库每个都要有一行（读哪些见 workflow/04-开发计划.md「输入」第 4 条）")
    if "```mermaid" not in text and "无多步流程" not in text:
        errors.append(f"{name}：§3 缺主流程图（Mermaid，含失败路径；简单功能没有多步流程写“无多步流程”）")
    blocks = re.split(r"^(?=#{3,4} [BF]-\d+)", text, flags=re.M)[1:]
    for b in blocks:
        tid = re.match(r"#{3,4} ([BF]-\d+)", b).group(1)
        b = re.split(r"^#{2,4} (?![BF]-\d+)", b, flags=re.M)[0]
        miss = [k for k in ("前置检查", "本任务验收") if k not in b]
        if miss:
            errors.append(f"{name}：{tid} 缺“{'”“'.join(miss)}”")
        files_line = next((l for l in b.splitlines() if "仓库与文件" in l), None)
        if files_line is not None and "旧代码改动说明" not in text:
            seg = b[b.index(files_line):]
            seg = re.split(r"^- (?:前置检查|具体做法)", seg, flags=re.M)[0]
            mod = [l for l in seg.splitlines() if re.match(r"\s*-\s*修改 ", l)]
            if len(mod) > 10:
                warns.append(f"{name}：{tid} 要修改 {len(mod)} 个已有文件（超过 10 个），计划最上面没有“旧代码改动说明”；确认是不是改旧方法超过 3 个")
            elif not mod and re.search(r"修改", seg) and re.search(r"\d+ 个", seg):
                warns.append(f"{name}：{tid} 的“仓库与文件”没有逐个列出要修改的文件，数不出改了多少已有文件，自己核一遍有没有超过 10 个")
        soft = [k for k in ("核心代码骨架", "连带改动") if k not in b]
        if soft:
            warns.append(f"{name}：{tid} 没写“{'”“'.join(soft)}”（没有就写“无”）")
    return True


def check_level(name, lines):
    """功能级别（§0）和用户验收（§8）：没写级别、主功能没写主流程或超过 8 步，都报错。规则见 workflow/04-开发计划.md 第 4 节。"""
    level = None
    for l in lines:
        if l.startswith("|") and "功能级别" in l:
            val = " ".join(c.strip() for c in l.strip().strip("|").split("|")[1:])
            s_, m_ = "简单功能" in val, "主功能" in val
            level = "简单功能" if s_ and not m_ else "主功能" if m_ and not s_ else "没选"
            break
    if level is None:
        errors.append(f"{name}：基本信息里缺“功能级别”（简单功能 / 主功能，二选一）")
        return
    if level == "没选":
        errors.append(f"{name}：“功能级别”没选，只能写“简单功能”或“主功能”其中一个")
        return
    s = next((i for i, l in enumerate(lines) if l.startswith("### ") and "用户验收" in l), None)
    block = []
    if s is not None:
        for l in lines[s + 1:]:
            if l.startswith("#"):
                break
            block.append(l)
    if level == "简单功能":
        if s is not None and not any("Codex 测试通过即通过" in l for l in block):
            warns.append(f"{name}：简单功能的“用户验收”一段应写“Codex 测试通过即通过，不需要用户验收”")
        return
    steps = [l for l in block if re.match(r"\s*\d+[.、]", l)]
    if s is None or not steps:
        errors.append(f"{name}：主功能要在 §8 写“### 用户验收：主流程”，按顺序写用户自己走的步骤（最多 8 步）")
    elif len(steps) > 8:
        errors.append(f"{name}：“用户验收：主流程”有 {len(steps)} 步，超过 8 步；只留主流程，各种情况的测试交给 Codex")
    elif len(steps) < 3:
        warns.append(f"{name}：“用户验收：主流程”只有 {len(steps)} 步，确认是不是主功能")


def check_codex_doc(path):
    text = path.read_text(encoding="utf-8")
    name = f"待执行/{path.name}"
    if "/Users/" not in text:
        errors.append(f"{name}：没有任何绝对路径，Codex 找不到文档")
    rel = [p for p in re.findall(r"`([^`\n]+\.md)`", text) if not p.startswith("/") and "/" in p and "{" not in p]
    if rel:
        errors.append(f"{name}：有 {len(set(rel))} 处文档写的是相对路径，例如 `{rel[0]}`，要改成绝对路径")
    if "只能改哪些文件" not in text:
        warns.append(f"{name}：没有“只能改哪些文件”一节")
    if not ("plan-status.py" in text or "task.py" in text):
        errors.append(f"{name}：没写改进度：开工要运行 plan-status.py … 执行中（或 task.py set），做完要运行 plan-status.py … 已完成（workflow/04-开发计划.md 第 13 节）")


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    vdir = Path(sys.argv[1])
    plan_dir = vdir / "04-开发计划"
    master = plan_dir / "开发计划.md"
    if not master.exists():
        print(f"找不到 {master}")
        return 2
    check_master(master)
    modules = sorted((plan_dir / "模块").glob("M*.md")) if (plan_dir / "模块").is_dir() else []
    for m in modules:
        if not m.name.startswith("M99"):
            check_module(m)
    for d in sorted((plan_dir / "待执行").glob("*.md")) if (plan_dir / "待执行").is_dir() else []:
        check_codex_doc(d)
    print(f"检查了总计划、{len(modules)} 份模块计划")
    for e in errors:
        print("错误  " + e)
    for w in warns:
        print("提醒  " + w)
    if not errors and not warns:
        print("没有发现问题")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
