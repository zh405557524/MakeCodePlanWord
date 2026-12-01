#!/usr/bin/env python3
"""汇总各项目开发中版本的模块清单，生成工作台根目录的 进行中.md 和 进行中.html。

用法：python3 scripts/progress.py            全部项目 → 进行中.md / 进行中.html
      python3 scripts/progress.py 喵喵漫剧   只看名字或别名里带“喵喵漫剧”的项目 → 进行中-喵喵漫剧.md / .html
读：workspace-registry.json 里 flow=v2 的项目 → 各版本 04-开发计划/开发计划.md 的“模块清单”表。
另外只读各代码仓库的提交记录（git log），找提交信息里带模块号的提交，用来发现清单没跟上的情况；不改任何仓库。
规则见 workflow/05-开发.md 第 12 节、workflow/04-开发计划.md 第 2 节。
"""
import html
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    _LA = ZoneInfo("America/Los_Angeles")
    NOW = datetime.now(_LA)
except Exception:  # 没有时区数据时用本机时间
    _LA = None
    NOW = datetime.now()

SCRIPTS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("MAKECODE_ROOT") or SCRIPTS.parent)
MAC_ROOT = "/Users/soul/work/MakeCodePlanWord"
OUT = ROOT / "看板"          # 进度页写在这里（M02-T033）
COLS = ["后端", "前端", "自审", "检验", "状态", "分支", "等谁"]
ALLOWED = {
    "后端": {"待开始", "进行中", "完成", "—", "-", ""},
    "前端": {"待开始", "进行中", "完成", "—", "-", ""},
    "自审": {"未开始", "通过", "有遗留", "—", "-", ""},
    "检验": {"未开始", "检验中", "有问题", "修复中", "待复测", "有没测", "通过", "—", "-", ""},
    "状态": {"草稿", "已审核", "执行中", "阻塞", "待检验", "待验收", "通过"},
    "等谁": {"Claude", "Codex", "用户", "—", "-", ""},
}
WAIT_BY_STATE = {"草稿": "用户", "已审核": "Claude", "执行中": "Claude", "阻塞": "用户",
                 "待检验": "Codex", "待验收": "用户", "通过": "—"}
DONE_STATES = ("已归档", "搁置")
DEV_STAGES = ("开发计划", "开发")   # 只展示在这两个阶段的版本；其余未归档的版本列在最后一行
ALIAS = {"进行中@状态": "执行中", "未开始@后端": "待开始", "未开始@前端": "待开始"}


def _load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TASK = _load("task")     # 任务生命周期、用时、超时的定义都在 task.py，页面只读不改


def clean(cell):
    cell = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", cell)  # 去掉链接，只留文字
    return cell.replace("**", "").replace("`", "").strip()


def version_state(vdir):
    readme = vdir / "README.md"
    if not readme.exists():
        return ""
    for line in readme.read_text(encoding="utf-8").splitlines()[:15]:
        m = re.match(r"\|\s*状态\s*\|(.*)\|\s*$", line)
        if m:
            text = clean(m.group(1))
            return re.split(r"[（(]", text)[0].strip() or text
    return ""


def module_table(plan):
    lines = plan.read_text(encoding="utf-8").splitlines()
    start = next((i for i, l in enumerate(lines) if l.startswith("## ") and "模块清单" in l), None)
    if start is None:
        return [], []
    rows = []
    for l in lines[start + 1:]:
        if l.startswith("## "):
            break
        if l.startswith("|"):
            rows.append([clean(c) for c in l.strip().strip("|").split("|")])
    if len(rows) < 3:
        return [], []
    return rows[0], [r for r in rows[2:] if any(r)]


def state_word(text, col=""):
    word = re.split(r"[（(，,；;：:\s]", text.strip())[0].strip() if text.strip() else ""
    return ALIAS.get(f"{word}@{col}", word)


LOG = ROOT / ".progress-log.jsonl"   # set-status.py / plan-status.py 记的变化时间
PLAN_STATUS = re.compile(r"状态[：:]\s*\*\*(.+?)\*\*|状态[：:]\s*((?:未就绪|待执行|执行中|已完成|待检验|阻塞)[^\n]*)")
PLAN_WORDS = ("未就绪", "待执行", "执行中", "已完成", "阻塞")


def load_log():
    """每个模块最近一次改进度的时间：{(项目, 版本, 模块): "11-26 03:05"}。"""
    times = {}
    try:
        for line in LOG.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if "模块" in e:
                times[(e.get("项目"), e.get("版本"), e["模块"])] = e.get("时间", "")[5:]
    except OSError:
        pass
    return times


def plan_info(f, folder):
    """给 Codex 的计划文件：开头“状态：**…**”那一行。待检验/ 里的算 Codex 做完了；
    其中写着“执行中”的是 Claude 收到结果、正在看（plan-status.py … 执行中 Claude）。"""
    try:
        head = f.read_text(encoding="utf-8").split("\n")[:20]
    except OSError:
        head = []
    raw = next(((m.group(1) or m.group(2) or "") for m in (PLAN_STATUS.search(l) for l in head) if m), "")
    word = next((w for w in PLAN_WORDS if raw.startswith(w)), "")
    if folder == "待检验":
        word = "执行中" if word == "执行中" else "已完成"
    elif folder == "已执行":
        word = "已完成"
    elif not word:
        word = "待执行"          # 旧计划没写或写法不对：当成可以交
    who, since, reason = "", "", ""
    m = re.match(r"(?:执行中|已完成)（(.+?)，(.+?)(?: 开始)?）", raw)
    if m:
        who, since = m.group(1), m.group(2)
    m = re.match(r"阻塞（(.+?)，(\d\d-\d\d \d\d:\d\d)：(.+)）", raw)
    if m:
        who, since, reason = m.group(1), m.group(2), m.group(3)
    declared = next((l.split("涉及模块", 1)[1] for l in head if "涉及模块" in l), "")   # 计划开头写的“涉及模块：M01、M05”
    # 只认冒号后面、括号或分号之前的模块号：“涉及模块：无（……M07 由 复检-M02M07M11.md 管）”算没有模块
    declared = re.split(r"[（(；;]", declared.lstrip("：: "), maxsplit=1)[0] if declared else ""
    if declared.startswith("无"):
        declared = "无"
    mods = ids_in_name(declared) if declared else ids_in_name(f.name)
    return {"名字": f.name, "文件夹": folder, "状态": word, "谁": who or ("Codex" if word == "执行中" else ""),
            "开始": since, "原因": reason, "模块": sorted(mods), "路径": str(f)}


def design_gaps(plan):
    """总计划“设计缺失清单”里还在等用户答复的行。"""
    lines = plan.read_text(encoding="utf-8").splitlines()
    start = next((i for i, l in enumerate(lines) if l.startswith("## ") and "设计缺失" in l), None)
    if start is None:
        return []
    header, rows = None, []
    for l in lines[start + 1:]:
        if l.startswith("## "):
            break
        if not l.startswith("|"):
            continue
        cells = [clean(c) for c in l.strip().strip("|").split("|")]
        if header is None:
            header = cells
        elif not set("".join(cells)) <= set("-: "):
            rows.append(dict(zip(header, cells)))
    return [r for r in rows if "待答复" in (r.get("用户答复") or (list(r.values())[-1] if r else ""))]


def acceptance(mfile):
    """模块计划第 8 节里的“用户验收：主流程”一段（旧计划叫“你怎么验收”）；都没有就退回第 8 节原来的验收路径。返回 (行列表, 是不是原文)。"""
    try:
        lines = Path(mfile).read_text(encoding="utf-8").splitlines() if mfile else []
    except OSError:
        return [], True
    s = next((i for i, l in enumerate(lines) if l.startswith("## ") and "验收" in l), None)
    if s is None:
        return [], True
    sec = []
    for l in lines[s + 1:]:
        if l.startswith("## "):
            break
        sec.append(l)
    b = next((i for i, l in enumerate(sec) if l.startswith("### ") and "用户验收" in l), None)   # 新写法：主功能的“用户验收：主流程”
    if b is None:
        b = next((i for i, l in enumerate(sec) if l.startswith("### ") and "你怎么验收" in l), None)
    if b is not None:
        blk = []
        for l in sec[b + 1:]:
            if l.startswith("### "):
                break
            if l.strip():
                blk.append(l)
        return blk, False
    steps = [l.strip() for l in sec if re.match(r"\s*\d+\.", l)]
    if not steps:
        rows = [l for l in sec if l.startswith("|")]
        if len(rows) >= 3:
            head = [clean(c) for c in rows[0].strip().strip("|").split("|")]
            for r in rows[2:]:
                d = dict(zip(head, [clean(c) for c in r.strip().strip("|").split("|")]))
                op, exp = d.get("用户操作", ""), d.get("预期结果", "")
                if op or exp:
                    steps.append(f"{d.get('步骤', len(steps) + 1)}. {op}{' → ' + exp if exp else ''}")
    return steps, True


def md_inline(s):
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", s)


def md_block(lines):
    """把“你怎么验收”那几行（- 开头的、1. 开头的）转成 HTML。"""
    out, kind = [], None
    for l in lines:
        m_ul, m_ol = re.match(r"\s*-\s+(.*)", l), re.match(r"\s*\d+\.\s+(.*)", l)
        want = "ul" if m_ul else "ol" if m_ol else None
        if want != kind:
            if kind:
                out.append(f"</{kind}>")
            if want:
                out.append(f"<{want}>")
            kind = want
        if m_ul or m_ol:
            out.append(f"<li>{md_inline((m_ul or m_ol).group(1))}</li>")
        else:
            out.append(f"<p>{md_inline(l)}</p>")
    if kind:
        out.append(f"</{kind}>")
    return "\n".join(out)


def to_accept(data):
    """所有“待验收”的模块：(标题, 行, 是不是原文)。"""
    out = []
    for v in data:
        for m in v["模块"]:
            if state_word(m["状态"], "状态") == "待验收":
                lines, raw = acceptance(m.get("计划文件", "").replace(MAC_ROOT, str(ROOT)))
                out.append((f"{v['项目']} {v['版本']} · {m['编号']} {short(m['模块'], 30)}", lines, raw,
                            m.get("计划文件", ""), anchor_id(v["项目"], v["版本"], m["编号"])))
    return out


OTHERS = []     # 不在开发阶段的版本
OVERVIEW = []   # 所有没归档的版本：项目、版本、阶段、模块进度
QUEUES = []     # 不按版本走的项目（如后端与后台）：三个文件夹里各有几份计划


def la_time(ts):
    try:
        return datetime.fromtimestamp(ts, ZoneInfo("America/Los_Angeles")).strftime("%m-%d %H:%M")
    except Exception:
        return datetime.fromtimestamp(ts).strftime("%m-%d %H:%M")


def ids_in_name(name):
    """从文件名里找出它说的是哪些模块：M08、M01至M06、M02～M12 都认。"""
    found = set()
    for p, a, b in re.findall(r"([ML])(\d{2})\s*(?:至|到|～|~|-)\s*[ML](\d{2})", name):
        found |= {f"{p}{i:02d}" for i in range(int(a), int(b) + 1)}
    found |= {f"{p}{n}" for p, n in re.findall(r"(?<![A-Za-z])([ML])(\d{2})(?!\d)", name)}   # M = 版本里的模块，L = 灵犀万象后端与后台的任务代号
    return found


def newer_files(plan_dir, master_mtime):
    """每个模块：比总计划改得晚的相关文件（模块计划、给 Codex 的计划）。"""
    late = {}
    files = list((plan_dir / "模块").glob("M*.md")) if (plan_dir / "模块").is_dir() else []
    for folder in ("待执行", "待检验", "已执行"):
        if (plan_dir / folder).is_dir():
            files += list((plan_dir / folder).glob("*.md"))
    for f in files:
        mt = f.stat().st_mtime
        if mt <= master_mtime + 60:
            continue
        label = f.name if f.parent.name == "模块" else f"{f.parent.name}/{f.name}"
        for mid in ids_in_name(f.name):
            if mid not in late or mt > late[mid][0]:
                late[mid] = (mt, label)
    return late


def repo_dir(mac_path):
    """登记表里写的是 Mac 上的路径；在 Claude 的环境里同一个仓库挂在 ~/mnt/<文件夹名>。
    登记路径是 git 仓库里的子文件夹时也认：从它往上找到带 .git（文件或文件夹，工作树里是文件）的那一级就算，
    但返回的仍是登记的那个路径（子文件夹），`git -C <子文件夹>` 本来就能用。往上找到用户目录或根目录还没有才算读不到。"""
    if not mac_path:
        return None
    stops = {Path.home(), Path.home().parent}
    for cand in (Path(mac_path), Path.home() / "mnt" / Path(mac_path).name):
        if (cand / ".git").exists():
            return cand
        if cand.exists():
            cur = cand.parent
            while cur not in stops and cur != cur.parent:
                if (cur / ".git").exists():
                    return cand          # 返回登记的那个子文件夹，不是仓库根
                cur = cur.parent
    return None


def created_date(vdir):
    readme = vdir / "README.md"
    if readme.exists():
        m = re.search(r"\|\s*创建日期\s*\|\s*(\d{4}-\d{2}-\d{2})", readme.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return ""


CACHE_FILE = ROOT / ".progress-cache.json"
_CACHE = {}        # {"项目|版本": {"t": epoch, "latest": {模块: [...]}, "missing": [...]}}
_CACHE_DIRTY = False


def load_cache():
    global _CACHE
    try:
        _CACHE = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        _CACHE = {}


def save_cache():
    if _CACHE_DIRTY:
        try:
            CACHE_FILE.write_text(json.dumps(_CACHE, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


def module_commits(proj, version, since):
    """只读各仓库的提交记录，找提交信息里带模块号（M08）的提交。返回 (每个模块最近一次提交, 读不到的仓库)。
    后端是几个 App 共用的：提交信息里带本版本号或本 App 标识的才算；一个都不带时才退回只看模块号。
    结果缓存到 .progress-cache.json，5 分钟内不重新跑 git log（页面每 10 秒重生成时省时间）。"""
    global _CACHE_DIRTY
    key = f"{proj['name']}|{version}"
    ent = _CACHE.get(key)
    if ent and NOW.timestamp() - ent.get("t", 0) < 300:
        return {k: tuple(v) for k, v in ent["latest"].items()}, list(ent["missing"])
    repos = [("前端", proj.get("appRepo"))] + [("后端", r) for r in proj.get("backendRepos", [])]
    marks = [x.lower() for x in [version, proj.get("appCode"), proj.get("backendAppCode")] + proj.get("aliases", []) if x]
    latest, missing = {}, []
    for side, mac_path in repos:
        if not mac_path:
            continue
        d = repo_dir(mac_path)
        if d is None:
            missing.append(Path(mac_path).name)
            continue
        cmd = ["git", "-C", str(d), "log", "--all", "-n", "2000", "--format=%ct%x09%h%x09%s"]
        if since:
            cmd.insert(5, f"--since={since}")
        cmd += ["--", "."]          # 只看这个子文件夹里的提交，免得算进同一大仓库别的文件夹
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=15).stdout
        except Exception:
            missing.append(Path(mac_path).name)
            continue
        rows = [l.split("\t", 2) for l in out.splitlines() if l.count("\t") >= 2]
        tagged = [r for r in rows if any(m in r[2].lower() for m in marks)]
        for ts, sha, subject in (tagged or rows):
            for mid in set(re.findall(r"(?<![A-Za-z0-9])M\d{2}(?!\d)", subject)):
                if mid not in latest or int(ts) > latest[mid][0]:
                    latest[mid] = (int(ts), side, sha, Path(mac_path).name)
    missing = sorted(set(missing))
    if not missing:          # 有读不到的仓库（例如在 Claude 环境里）就不写缓存，免得覆盖 Mac 上查到的结果
        _CACHE[key] = {"t": NOW.timestamp(), "latest": {k: list(v) for k, v in latest.items()}, "missing": missing}
        _CACHE_DIRTY = True
    return latest, missing


def collect():
    reg = json.loads((ROOT / "workspace-registry.json").read_text(encoding="utf-8"))
    out = []
    load_cache()
    times = load_log()
    for proj in reg.get("projects", []):
        if proj.get("flow") != "v2":
            continue
        ws = ROOT / "projects" / proj["name"]
        if not ws.is_dir():
            continue
        if (ws / "开发计划" / "待执行").is_dir():   # 没有版本文件夹、直接用三个文件夹的项目
            def names(folder):
                d = ws / "开发计划" / folder
                return sorted(str(f.relative_to(d)) for f in d.rglob("*.md")) if d.is_dir() else []
            plans = [plan_info(f, folder) for folder in ("待执行", "待检验")
                     for f in sorted((ws / "开发计划" / folder).rglob("*.md")) if (ws / "开发计划" / folder).is_dir()]
            for pi in plans:
                pi["路径"] = pi["路径"].replace(str(ROOT), MAC_ROOT)
            QUEUES.append({"项目": proj["name"], "待执行": names("待执行"), "待检验": names("待检验"),
                           "已执行": len(names("已执行")), "路径": f"{MAC_ROOT}/projects/{proj['name']}/开发计划",
                           "计划": plans})
        for vdir in sorted(p for p in ws.iterdir() if p.is_dir() and re.match(r"v\d", p.name)):
            vstate = version_state(vdir)
            if any(d in vstate for d in DONE_STATES):
                continue
            plan = vdir / "04-开发计划" / "开发计划.md"
            header, rows = module_table(plan) if plan.exists() else ([], [])
            stage = re.split(r"[·•\s]", vstate)[0] if vstate else ""
            if stage not in DEV_STAGES or not rows:
                OTHERS.append(f"{proj['name']} {vdir.name}（{vstate or '状态未写'}）")
                OVERVIEW.append((proj["name"], vdir.name, vstate or "状态未写", ""))
                continue
            mods = []
            master_mtime = plan.stat().st_mtime
            late = newer_files(plan.parent, master_mtime)
            commits, missing = module_commits(proj, vdir.name, created_date(vdir))
            for r in rows:
                d = dict(zip(header, r))
                mfile = next(iter(sorted((vdir / "04-开发计划" / "模块").glob(f"{d.get('编号', '')}-*.md"))), None) if d.get("编号") else None
                item = {"编号": d.get("编号", ""), "模块": d.get("模块", ""), "问题": [], "多写": False,
                        "计划文件": str(mfile).replace(str(ROOT), MAC_ROOT) if mfile else "",
                        "备注": d.get("备注", ""), "变化": times.get((proj["name"], vdir.name, d.get("编号", "")), "")}
                item["检验"] = d.get("检验", d.get("联调", ""))  # 旧计划的“联调”栏
                for c in COLS:
                    if c != "检验":
                        item[c] = d.get(c, "")
                word = state_word(item["状态"], "状态")
                if not item["等谁"]:
                    item["等谁"] = WAIT_BY_STATE.get(word, "")
                for c, ok in ALLOWED.items():
                    if state_word(item[c], c) not in ok:
                        item["问题"].append(c)       # 开头不是规定的词
                    elif item[c] not in ok and c != "状态":
                        item["多写"] = True           # 开头是规定的词，后面多写了说明
                hit = late.get(item["编号"])
                item["落后"] = f"{hit[1]} 在 {la_time(hit[0])} 改过，比清单晚" if hit else ""
                c = commits.get(item["编号"])
                item["提交"] = f"{la_time(c[0])} {c[1]} {c[2]}" if c else ""
                if c:
                    not_started = all(state_word(item[k], k) in ("待开始", "—", "-", "") for k in ("后端", "前端"))
                    if not_started and item["编号"] != "M99":
                        item["落后"] = (item["落后"] + "；" if item["落后"] else "") + f"{c[3]} 已有提交 {c[2]}（{la_time(c[0])}），清单还写着没开始"
                    elif c[0] > master_mtime + 60 and not item["落后"]:
                        item["落后"] = f"{c[3]} 在 {la_time(c[0])} 有新提交 {c[2]}，比清单晚"
                mods.append(item)
            todo = sorted(p.name for p in (vdir / "04-开发计划" / "待执行").glob("*.md")) \
                if (vdir / "04-开发计划" / "待执行").is_dir() else []
            review = sorted(p.name for p in (vdir / "04-开发计划" / "待检验").glob("*.md")) \
                if (vdir / "04-开发计划" / "待检验").is_dir() else []
            plans = []
            for folder in ("待执行", "待检验"):
                d = vdir / "04-开发计划" / folder
                if d.is_dir():
                    plans += [plan_info(f, folder) for f in sorted(d.glob("*.md"))]
            for pi in plans:
                pi["路径"] = pi["路径"].replace(str(ROOT), MAC_ROOT)
            done = sum(1 for m in mods if state_word(m["状态"], "状态") == "通过")
            OVERVIEW.append((proj["name"], vdir.name, vstate, f"{done} / {len(mods)} 个模块通过"))
            out.append({"项目": proj["name"], "版本": vdir.name, "阶段": vstate, "模块": mods,
                        "待执行": todo, "待检验": review, "清单时间": la_time(master_mtime), "读不到": missing,
                        "计划": plans, "设计缺失": design_gaps(plan),
                        "路径": f"{MAC_ROOT}/projects/{proj['name']}/{vdir.name}/04-开发计划"})
    return out


def load_ledger():
    f = ROOT / "看板" / "任务台账.json"
    if not f.exists():
        return {"下一个流水号": 1, "超时分钟": {}, "模块": {}, "任务": {}}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {"下一个流水号": 1, "超时分钟": {}, "模块": {}, "任务": {}}
    for k in ("超时分钟", "模块", "任务"):
        data.setdefault(k, {})
    return data


# 阶段 · 状态里状态那一段的显示文字（命令词 → 页面词）
DISPLAY = {"规划中": "规划中", "等待审核": "等待审核", "待执行": "审核通过 · 待执行", "执行中": "执行中",
           "待检测": "执行完 · 待检测", "检测中": "检测中", "待结论": "检测完 · 待结论", "结论中": "结论中",
           "等你确认": "等你确认", "通过": "已关闭：通过", "不通过": "已关闭：不通过", "卡住": "卡住"}
STATUS_TODO_ORDER = {"等待审核": 0, "待执行": 1, "待检测": 2, "待结论": 3, "等你确认": 4}
LEVEL_RANK = {"紧急": 0, "日常": 1, "闲时": 2}
KIND = {s: "ai" for s in TASK.AI_STATES}
KIND.update({s: "decide" for s in TASK.DECIDE_STATES})
KIND.update({s: "handoff" for s in TASK.HANDOFF_STATES})
KIND.update({"通过": "closed", "不通过": "closed"})


def task_sentence(fid, status, ex, ck, reason, follow):
    return {
        "规划中": f"Claude 正在写 {fid} 的计划",
        "等待审核": f"{fid} 的计划写好了，请审核",
        "待执行": f"{fid} 审核通过，请交给 {ex} 执行",
        "执行中": f"{ex} 正在执行 {fid}",
        "待检测": f"{ex} 已执行完 {fid}，请交给 {ck} 检测",
        "检测中": f"{ck} 正在检测 {fid}",
        "待结论": f"{ck} 已检测完 {fid}，请反馈给 Claude",
        "结论中": f"Claude 正在给 {fid} 写结论",
        "等你确认": f"{fid} 结论：通过。请你验收确认",
        "通过": f"{fid} 已关闭：通过",
        "不通过": f"{fid} 已关闭：不通过，后续任务 {follow or '（未填）'}",
        "卡住": f"{fid} 卡住了，要你决定：{TASK.strip_decide(reason) or '见历史'}",
    }.get(status, status)


def task_from_to(status, ex, ck, blocked_who):
    return {
        "等待审核": "看板上的计划 → 告诉 Claude 通过或意见",
        "待执行": f"看板上的计划路径 → {ex}",
        "待检测": f"看板上的结果或检测计划路径 → {ck}",
        "待结论": "看板上的检测结果 → Claude",
        "等你确认": "自己在 App / 网页上验收 → 告诉 Claude 通过或哪步不对",
        "卡住": f"去 {blocked_who} 那边答复它",
    }.get(status, "")


def anchor_id(proj, ver, mid):
    return "acc-" + re.sub(r"[^0-9A-Za-z一-鿿]", "", f"{proj}{ver}{mid}")


def extract_report(abs_path):
    """从计划里抠出标题带“交付报告”“问题记录”的那几节原文（含标题，到下一个标题为止）。"""
    try:
        lines = Path(abs_path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    out, grab = [], False
    for l in lines:
        if re.match(r"^#{1,4}\s", l):
            grab = any(k in l for k in ("交付报告", "问题记录"))
            if grab:
                out.append(l)
            continue
        if grab:
            out.append(l)
    return "\n".join(out).strip()


def result_label(v):
    """推荐卡片 / 进行中.md“对方的结果”旁边那行：角色，完成时间 完成 · 执行用时 X（待检测）或 … 检测用时 X（待结论）。
    这些是已经结束的那一段的用时，不随时间走；没走到结算阶段就返回 ''。"""
    fin = {"待检测": "执行", "待结论": "检测"}.get(v.get("状态"), "")
    if not fin:
        return ""
    role = v["ck"] if v["状态"] == "待结论" else v["ex"]
    dur_label = "检测用时" if v["状态"] == "待结论" else "执行用时"
    used = TASK.fmt_dur(v.get("times", {}).get(fin, 0))   # 不满 1 分钟也写“不到 1 分钟”，走过就写
    s = role
    if v.get("开始"):
        s += f"，{v['开始']} 完成"
    s += f" · {dur_label} {used}"
    return s


def elapsed_line(times, status):
    """已经结束的阶段的用时，报告原文上方那一行：执行用时 …（待检测及以后）· 检测用时 …（待结论及以后）。
    没走到的阶段不写；走过的就写，哪怕不满 1 分钟（写“不到 1 分钟”）。数字取自 phase_times 里已冻结的那几段，不随时间走。"""
    parts = []
    r = TASK.rank(status)
    if r >= TASK.rank("待检测"):
        parts.append(f"执行用时 {TASK.fmt_dur(times.get('执行', 0))}")
    if r >= TASK.rank("待结论"):
        parts.append(f"检测用时 {TASK.fmt_dur(times.get('检测', 0))}")
    return " · ".join(parts)


def task_view(tid, t, ledger, now_dt):
    status = t["状态"]
    fid = TASK.full_id(t, tid)
    ex = TASK.ROLE_DISPLAY.get(t["执行方"], t["执行方"])
    ck = TASK.ROLE_DISPLAY.get(t["检测方"], t["检测方"])
    reason = next((h.get("说明", "") for h in reversed(t["历史"]) if h["状态"] == "卡住"), "")
    blocked_who = TASK.ROLE_DISPLAY.get(TASK.who_for(t, t.get("卡住前") or "规划中"), "对应的 AI")
    times = TASK.phase_times(t, now_dt)
    seg = TASK.current_segment_start(t)
    lim = TASK.timeout_limits(ledger).get(status) if status in TASK.AI_STATES else None
    used = (now_dt - seg).total_seconds() if seg else 0.0
    mkey = f"{t['项目']}/{t['版本']}/{t['模块']}"
    plan_names = [Path(t["计划"][r]).name for r in ("执行", "检测") if t["计划"].get(r)]
    prel = t["计划"].get("执行") or t["计划"].get("检测") or ""
    instr = {"等待审核": "看一下 Claude 写的计划，通过或提意见告诉 Claude", "待执行": f"把这份计划交给 {ex}",
             "待检测": f"把结果或检测计划交给 {ck}", "待结论": "把检测结果反馈给 Claude",
             "等你确认": "自己在 App / 网页上验收，没问题告诉 Claude 改成通过",
             "卡住": "答复上面的问题，答复后对应的 AI 继续"}.get(status, "")
    qreasons = TASK.wait_reasons(ledger, tid)
    stage_status = (f"{TASK.PHASE.get(status, '')} · 审核通过 · 排队中" if qreasons
                    else f"{TASK.PHASE.get(status, '')} · {DISPLAY.get(status, status)}")
    return {
        "任务": fid, "tid": tid, "serial": int(tid[1:]), "简称": t["简称"], "类型": t["类型"],
        "项目": t["项目"], "版本": t["版本"], "模块": TASK.mod_display(t["项目"], t["模块"]), "状态": status,
        "模块简称": ledger.get("模块", {}).get(mkey, {}).get("简称", ""),
        "阶段": TASK.PHASE.get(status, ""), "阶段状态": stage_status,
        "排队": bool(qreasons), "排队原因": [TASK.reason_text(r) for r in qreasons],
        "kind": KIND.get(status, ""), "做什么": task_sentence(fid, status, ex, ck, reason, t.get("后续", "")),
        "卡住原因": TASK.strip_decide(reason) if status == "卡住" else "",
        "卡住前": (t.get("卡住前") or "") if status == "卡住" else "",   # 流程图红格按卡住前的状态定位（计划预检⑦）
        "从哪拿": task_from_to(status, ex, ck, blocked_who), "等级": ledger.get("模块", {}).get(mkey, {}).get("等级", "日常"),
        "times": times, "总用时": sum(times.values()), "seg_epoch": seg.timestamp() if seg else None,
        "limit": lim, "用时": TASK.fmt_dur(used) if seg else "", "over": bool(seg and lim and used > lim * 60),
        "开始": t["历史"][-1]["时间"][5:] if t["历史"] else "", "来源": t.get("来源", ""),
        "计划名": "、".join(plan_names), "后续": t.get("后续", ""), "指示": instr,
        "计划路径": (MAC_ROOT + "/" + prel) if prel else "", "ex": ex, "ck": ck,
        **_handoff_extras(t, tid, status, ex, ck),
        "anchor": anchor_id(t["项目"], t["版本"], t["模块"]),
        "工作空间": t.get("工作空间") or [], **_ws_display(t),
    }


def _ws_display(t):
    ws = t.get("工作空间") or []
    if not ws:
        return {"在哪做": "主工程", "在哪做详": "主工程（涉及项目登记的全部仓库）"}
    short = "；".join(f"{w['端']} · {'主工程' if w.get('类型') == '主工程' else '工作树 ' + w.get('名字', '')}" for w in ws)
    detail = "；".join(f"{w['端']} {w.get('目录', '')}" + (f" · 分支 {w['分支']}" if w.get("分支") else "")
                       + (f" · 端口 {w['端口']}" if w.get("端口") else "") + ("" if w.get("核实", True) else " · 没核实") for w in ws)
    return {"在哪做": short, "在哪做详": detail}


def _handoff_extras(t, tid, status, ex, ck):
    fid = TASK.full_id(t, tid)
    exec_rel, chk_rel = t["计划"].get("执行"), t["计划"].get("检测")
    exec_abs = (MAC_ROOT + "/" + exec_rel) if exec_rel else ""
    chk_abs = (MAC_ROOT + "/" + chk_rel) if chk_rel else ""
    report, copy, op = "", "", ""
    if status in ("待检测", "待结论"):
        src = chk_rel if (status == "待结论" and chk_rel) else exec_rel or chk_rel
        report = extract_report(ROOT / src) if src else ""
        op = "看结果"
    elif status in ("待执行", "等待审核"):
        op = "看计划"
    elif status == "等你确认":
        op = "怎么验收"
    if status == "待执行":
        copy = f"请执行 {fid} {t['简称']}：{exec_abs}"
    elif status == "待检测":
        where = chk_abs or exec_abs
        copy = (f"{fid} 做完了：{where}" if t["检测方"] == "Claude" else f"请检测 {fid} {t['简称']}：{where}")
    elif status == "待结论":
        copy = f"{fid} 检测完了：{chk_abs or exec_abs}"
    if copy:
        for w in (t.get("工作空间") or []):
            if w.get("类型") != "主工程":
                copy += (f"（{w['端']}在工作树 {w.get('名字', '')} 里做：{w.get('目录', '')}"
                         + (f"，分支 {w['分支']}" if w.get("分支") else "") + (f"，端口 {w['端口']}" if w.get("端口") else "") + "）")
    return {"报告": report, "复制": copy, "操作": op}


def recent_module(ledger):
    """你最近一次把某任务从“等你决定 / 等你转交”推走，发生在哪个模块。"""
    best_ts, best = "", None
    for tid, t in ledger["任务"].items():
        hist = t["历史"]
        for i in range(1, len(hist)):
            if hist[i - 1]["状态"] in (TASK.DECIDE_STATES | TASK.HANDOFF_STATES):
                if hist[i]["时间"] > best_ts:
                    best_ts, best = hist[i]["时间"], (t["项目"], t["版本"], t["模块"])
    return best


def merge_status(repo, branch):
    """工作树分支有没有合进主工程当前分支。返回 (merged/pending/unknown, 主分支)。5 分钟缓存。"""
    global _CACHE_DIRTY
    if not repo or not branch:
        return ("unknown", "")
    key = f"merge::{repo}::{branch}"
    ent = _CACHE.get(key)
    if ent and NOW.timestamp() - ent.get("t", 0) < 300:
        return tuple(ent["r"])
    d = repo_dir(repo)
    r = ("unknown", "")
    if d is not None:
        try:
            main = subprocess.run(["git", "-C", str(d), "branch", "--show-current"],
                                  capture_output=True, text=True, timeout=10).stdout.strip()
            chk = subprocess.run(["git", "-C", str(d), "merge-base", "--is-ancestor", branch, main],
                                 capture_output=True, text=True, timeout=10)
            r = ("merged" if chk.returncode == 0 else "pending" if chk.returncode == 1 else "unknown", main)
        except Exception:
            r = ("unknown", "")
        _CACHE[key] = {"t": NOW.timestamp(), "r": list(r)}   # 看不到路径时不写缓存，免得覆盖 Mac 上查到的结果
        _CACHE_DIRTY = True
    return r


def _task_dirs(t, repos):
    ws = t.get("工作空间") or []
    if not ws:
        return list(repos)
    return [w.get("目录") or w.get("仓库") or "" for w in ws if (w.get("目录") or w.get("仓库"))]


def _task_repos(t, repos):
    ws = t.get("工作空间") or []
    if not ws:
        return list(repos)
    return [w.get("仓库") or w.get("目录") or "" for w in ws if (w.get("仓库") or w.get("目录"))]


def board_extras(ledger, data):
    """漏登、冲突、超上限、待合并。返回 dict；也给 merge_map（任务号 → 待合并 / 查不到）。"""
    shown_ver = {(v["项目"], v["版本"]) for v in data}
    queue_proj = {q["项目"] for q in QUEUES}
    def inscope(t):
        return (t["项目"], t["版本"]) in shown_ver or t["项目"] in queue_proj
    reposcache = {}
    def prepos(proj):
        if proj not in reposcache:
            reposcache[proj] = TASK._project_repos(proj)
        return reposcache[proj]
    running = [(tid, t) for tid, t in ledger.get("任务", {}).items()
               if inscope(t) and t["状态"] in ("执行中", "检测中")]
    bydir = {}
    for tid, t in running:
        fid = TASK.full_id(t, tid)
        for d in _task_dirs(t, prepos(t["项目"])):
            bydir.setdefault(d, set()).add(fid)
    conflict_tids, conflict_lines = set(), []
    for d, ids in sorted(bydir.items()):
        if len(ids) >= 2:
            conflict_lines.append(f"可能冲突：{Path(d).name} 同时有 " + "、".join(sorted(ids)) + " 在跑")
            conflict_tids |= ids
    unlogged = []
    for d in TASK._progress_plan_dirs():
        for f in sorted(Path(d).rglob("*.md")):
            try:
                head = f.read_text(encoding="utf-8").split("\n")[:25]
            except OSError:
                continue
            if not any(re.match(r">?\s*任务[：:]", l) for l in head):
                unlogged.append(str(f))
    # 待合并（先算，下面的工作树上限要用）
    merge_rows, merge_map = [], {}
    for tid, t in ledger.get("任务", {}).items():
        if t["状态"] != "通过" or not inscope(t):
            continue
        fid = TASK.full_id(t, tid)
        for w in (t.get("工作空间") or []):
            if w.get("类型") == "主工程":
                continue
            st, main = merge_status(w.get("仓库", ""), w.get("分支", ""))
            if st == "merged":
                continue
            merge_map[tid] = "待合并" if st == "pending" else "合并情况查不到"
            if st == "pending":
                copy = (f"请把 {fid} {t['简称']} 的分支 {w.get('分支', '')} 合回主工程当前分支 {main or '（查不到）'}："
                        f"仓库 {w.get('仓库', '')}，工作树 {w.get('目录', '')}。合并前先确认主工程没有没提交的改动；有冲突就停下问我。")
                merge_rows.append({"任务": fid, "简称": t["简称"], "类型": t["类型"], "kind": "merge",
                                   "阶段状态": "已关闭 · 待合并", "要你做什么": "等你转交",
                                   "从哪拿": "看板上的分支 → 开发执行方 合并", "复制": copy, "操作": "复制",
                                   "在哪做": f"工作树 {w.get('名字', '')}", "在哪做详": w.get("目录", "")})
    # 工作树上限：同一个仓库里开着的工作树任务——没关闭的，加上已关闭但还是“待合并”的；只在主工程做的不算。
    # AI 自己同时做几个任务不限，只数怕要合并的分支。
    limit = ledger.get("工作树上限", ledger.get("同仓库上限", 3))
    byrepo_wt = {}
    for tid, t in ledger.get("任务", {}).items():
        if not inscope(t):
            continue
        wt_repos = {(w.get("仓库") or w.get("目录")) for w in (t.get("工作空间") or [])
                    if w.get("类型") == "工作树" and (w.get("仓库") or w.get("目录"))}
        if not wt_repos:
            continue
        pending = merge_map.get(tid) == "待合并"
        if t["状态"] not in TASK.CLOSED or pending:
            fid = TASK.full_id(t, tid)
            for r in wt_repos:
                byrepo_wt.setdefault(r, []).append((int(tid[1:]), fid, pending))
    overlimit_lines = []
    for r, items in sorted(byrepo_wt.items()):
        if len(items) > limit:
            items.sort()
            pend = sum(1 for it in items if it[2])
            extra = f"（含待合并 {pend} 个）" if pend else ""
            overlimit_lines.append(f"{Path(r).name} 开着 {len(items)} 个工作树任务{extra}，超过上限 {limit}："
                                   + "、".join(it[1] for it in items))
    return {"unlogged": unlogged, "conflict_lines": conflict_lines, "overlimit_lines": overlimit_lines,
            "conflict_tids": conflict_tids, "merge_rows": merge_rows, "merge_map": merge_map}


def now_and_todo(data):
    """正在进行（AI 在做的任务）、等你做的事（等你决定 / 等你转交的任务）。以任务台账为准，
    没有任务的旧模块、没登记成任务的计划、设计缺失、统一联调照旧列出，任务栏写 —。"""
    ledger = load_ledger()
    now_dt = NOW
    shown_ver = {(v["项目"], v["版本"]) for v in data}
    queue_proj = {q["项目"] for q in QUEUES}
    recent = recent_module(ledger)
    extras = board_extras(ledger, data)
    super_map = TASK.superseded_map(ledger)     # 2.4 兜底：被当家任务接手的更早任务，不进等你做的事 / 推荐 / 统计
    now, todo = [], []
    covered_mod, covered_plan = set(), set()
    views = []
    for tid, t in ledger["任务"].items():
        # 只显示当前开发中版本的任务，加上不按版本走的项目（如灵犀）；搁置 / 已归档版本的任务不上看板
        if (t["项目"], t["版本"]) not in shown_ver and t["项目"] not in queue_proj:
            continue
        for r in ("执行", "检测"):
            if t["计划"].get(r):
                covered_plan.add(t["计划"][r])
        if t["状态"] not in TASK.CLOSED:
            covered_mod.add((t["项目"], t["版本"], t["模块"]))
        if tid in super_map:                    # 已被后建的当家任务接手：不上看板（covered 已记，不会退回旧条目）
            continue
        v = task_view(tid, t, ledger, now_dt)
        v["冲突"] = v["任务"] in extras["conflict_tids"]
        views.append(v)
    queue = []
    for v in views:
        if v.get("排队"):                       # 排队中：不进“等你做的事”、不算数、不推荐，单独列
            queue.append(v)
        elif v["kind"] == "ai":
            now.append(v)
        elif v["kind"] in ("decide", "handoff"):
            v["要你做什么"] = "等你决定" if v["kind"] == "decide" else "等你转交"
            todo.append(v)
    queue.sort(key=lambda v: v["serial"])
    extras["queue"] = queue

    def key(v):
        a = 0 if v["状态"] == "卡住" else 1
        b = LEVEL_RANK.get(v["等级"], 1)
        rec = 0 if recent and (v["项目"], v["版本"], v["模块"]) == recent else 1
        srank = STATUS_TODO_ORDER.get(v["状态"], 9)
        return (a, b, rec, v["serial"] if rec == 0 else srank, v["serial"])

    todo.sort(key=key)

    # ---- 没有任务的旧东西：模块（后端 / 前端进行中、待验收、阻塞、检验中）、计划、设计缺失、统一联调 ----
    legacy_now, legacy_todo = [], []
    groups = [(f"{v['项目']} {v['版本']}", v["项目"], v["版本"], v["计划"], v["模块"], v.get("设计缺失", [])) for v in data]
    groups += [(q["项目"], q["项目"], "—", q.get("计划", []), [], []) for q in QUEUES]
    for label, proj, ver, plans, mods, gaps in groups:
        for p in plans:
            rel = p["路径"].replace(MAC_ROOT + "/", "")
            if rel in covered_plan:
                continue                 # 已经登记成任务，任务那一行已经列了
            name = p["名字"][:-3] if p["名字"].endswith(".md") else p["名字"]
            if p["状态"] == "执行中":
                legacy_now.append({"任务": "—", "简称": short(name, 24), "类型": "—",
                                   "阶段状态": "执行 · 执行中（计划，未登记任务）", "做什么": f"{p['谁'] or 'Codex'}：{label} {name}",
                                   "开始": p["开始"], "seg_epoch": None, "limit": None, "用时": "", "over": False})
            elif p["状态"] == "阻塞" and p["文件夹"] == "待执行":
                legacy_todo.append({"任务": "—", "简称": short(name, 24), "类型": "—", "kind": "legacy",
                                    "阶段状态": "卡住（计划，未登记任务）", "要你做什么": "等你决定",
                                    "从哪拿": f"去 {p['谁'] or 'Codex'} 那边答复它", "做什么": f"{p['原因'] or '见计划'}"})
            elif p["文件夹"] in ("待执行", "待检验"):
                legacy_todo.append({"任务": "—", "简称": short(name, 24), "类型": "—", "kind": "legacy",
                                    "阶段状态": f"{p['文件夹']}（计划，未登记任务）", "要你做什么": "没登记任务", "没登记": True,
                                    "从哪拿": "让 Claude 补登任务", "做什么": p["路径"]})
        others_done = all(state_word(m["状态"], "状态") in ("通过", "待验收") for m in mods if m["编号"] != "M99")
        for m in mods:
            mid = m["编号"]
            if (proj, ver, mid) in covered_mod:
                continue                 # 这个模块有任务了，交给任务那几行
            st, ck = state_word(m["状态"], "状态"), state_word(m["检验"], "检验")
            title = short(m["模块"], 28)
            if st == "通过":
                continue
            if ck == "修复中":
                legacy_now.append({"任务": "—", "简称": title, "类型": "—", "阶段状态": "检测 · 修问题（模块，未登记任务）",
                                   "做什么": f"Claude：{label} 修 {title} 检验出的问题", "开始": m["变化"],
                                   "seg_epoch": None, "limit": None, "用时": "", "over": False})
            elif "进行中" in (state_word(m["后端"], "后端"), state_word(m["前端"], "前端")):
                sides = "、".join(s for s in ("后端", "前端") if state_word(m[s], s) == "进行中")
                legacy_now.append({"任务": "—", "简称": title, "类型": "—", "阶段状态": f"执行 · 写代码（{sides}）",
                                   "做什么": f"Claude：{label} 写 {title} 的代码（{sides}）", "开始": m["变化"],
                                   "seg_epoch": None, "limit": None, "用时": "", "over": False})
            elif ck == "检验中":
                legacy_now.append({"任务": "—", "简称": title, "类型": "—", "阶段状态": "检测 · 检验中（模块，未登记任务）",
                                   "做什么": f"Codex：{label} 检验 {title}", "开始": m["变化"],
                                   "seg_epoch": None, "limit": None, "用时": "", "over": False})
            if mid == "M99":
                if others_done and st == "草稿":
                    legacy_todo.append({"任务": "—", "简称": title, "类型": "—", "kind": "legacy", "阶段状态": "统一联调",
                                        "要你做什么": "等你转交", "从哪拿": "你自己走一遍，或交给 Codex",
                                        "做什么": "前面的模块都通过或待验收了，可以开始"})
                continue
            if st == "草稿" and m["等谁"] == "用户":
                legacy_todo.append({"任务": "—", "简称": title, "类型": "—", "kind": "legacy", "阶段状态": "审核计划",
                                    "要你做什么": "等你决定", "从哪拿": "看板上的计划 → 告诉 Claude", "做什么": short(m["备注"], 60)})
            elif st == "待验收":
                legacy_todo.append({"任务": "—", "简称": title, "类型": "—", "kind": "legacy", "阶段状态": "等你确认",
                                    "要你做什么": "等你决定", "从哪拿": "自己在 App / 网页上验收 → 告诉 Claude",
                                    "做什么": "怎么验收看下面的“验收专区”"})
            elif st == "阻塞":
                legacy_todo.append({"任务": "—", "简称": title, "类型": "—", "kind": "legacy", "阶段状态": "卡住",
                                    "要你做什么": "等你决定", "从哪拿": "去对应的 AI 答复",
                                    "做什么": short(m["备注"], 80) or "卡住了，见模块计划"})
        for g in gaps:
            gid = g.get("ID") or next(iter(g.values()), "")
            legacy_todo.append({"任务": "—", "简称": short(f"{gid}", 24), "类型": "—", "kind": "legacy",
                                "阶段状态": "回复设计缺失", "要你做什么": "等你决定",
                                "从哪拿": "看板上的缺失 → 告诉 Claude", "做什么": short(g.get("缺什么", ""), 60)})
    now = now + legacy_now
    now.sort(key=lambda v: (0 if v.get("over") else 1, v.get("开始") or ""))
    rec = next((x for x in todo if x.get("kind") in ("decide", "handoff")), None)   # 推荐只从真任务里挑
    todo = todo + extras["merge_rows"] + legacy_todo    # 任务行 → 待合并 → 旧条目
    extras["推荐"] = rec
    return now, todo, extras


def summarize(now, todo, extras, data):
    tasks_now = [n for n in now if n["任务"] != "—"]
    decide = [t for t in todo if t.get("kind") == "decide"]
    handoff = [t for t in todo if t.get("kind") == "handoff"]
    done_mods = sum(1 for v in data for m in v["模块"] if state_word(m["状态"], "状态") == "通过")
    return {"ai": len(tasks_now), "decide": len(decide), "handoff": len(handoff),
            "done": done_mods, "over": sum(1 for n in now if n.get("over")), "推荐": extras.get("推荐")}


PHASE_TAG = {"规划": "idle", "开发": "run", "bug 修复": "bad", "完成": "ok"}


def who_working(t):
    if t["状态"] == "执行中":
        return TASK.ROLE_DISPLAY.get(t["执行方"], t["执行方"])
    if t["状态"] == "检测中":
        return TASK.ROLE_DISPLAY.get(t["检测方"], t["检测方"])
    return "规划方"


def fallback_phase(m):
    st, ck = state_word(m["状态"], "状态"), state_word(m["检验"], "检验")
    if st == "通过":
        return "完成"
    if ck in ("有问题", "修复中", "待复测"):
        return "bug 修复"
    if st in ("草稿", "已审核"):
        return "规划"
    return "开发"


def module_board(ledger, proj, ver, m, merge_map=None):
    """模块那一行的任务信息（都算出来，不存）：简称、等级、模块阶段、当前任务、球在谁手里。"""
    merge_map = merge_map or {}
    mid = m["编号"]
    meta = ledger.get("模块", {}).get(f"{proj}/{ver}/{mid}", {})
    short_name = meta.get("简称") or short(m["模块"], 20)
    level = meta.get("等级", "日常")
    tasks = [(tid, t) for tid, t in ledger.get("任务", {}).items()
             if t["项目"] == proj and t["版本"] == ver and t["模块"] == mid]
    opens = [(tid, t) for tid, t in tasks if t["状态"] not in TASK.CLOSED]
    if not tasks:
        phase = fallback_phase(m)
    elif not opens:
        last = max(tasks, key=lambda it: int(it[0][1:]))
        phase = "完成" if last[1]["状态"] == "通过" else "开发"
    elif any(t["类型"] == "修复" for _, t in opens):
        phase = "bug 修复"
    elif any(TASK.PHASE.get(t["状态"]) != "规划" for _, t in opens if t["类型"] in ("开发", "修复")):
        phase = "开发"
    else:
        phase = "规划"
    super_map = TASK.superseded_map(ledger)   # 被接手的任务（2.4 兜底）在“当前任务”里写“已由 T0xx 接手”
    parts = []
    for tid in sorted((tid for tid, _ in opens), key=lambda x: int(x[1:])):
        if tid in super_map:
            parts.append(f"{tid} 已由 {super_map[tid].split('-')[-1]} 接手")
        elif TASK.wait_reasons(ledger, tid):
            parts.append(f"{tid} 排队")
        else:
            parts.append(tid)
    parts += [f"{tid} {merge_map[tid]}" for tid, _ in tasks if tid in merge_map]   # 已关闭但待合并 / 查不到
    cur = "、".join(parts) or "—"
    if opens:
        ai = next((t for _, t in opens if t["状态"] in TASK.AI_STATES), None)
        if ai:
            ball = who_working(ai)
        elif any(t["状态"] in TASK.HANDOFF_STATES for _, t in opens):
            ball = "你（转交）"
        else:
            ball = "你（决定）"
    elif tasks:
        ball = "—"
    else:
        ball = m["等谁"] or "—"
    return {"简称": short_name, "等级": level, "阶段": phase, "当前任务": cur, "球": ball}


def split_passed(mods):
    """状态是“通过”的模块单独放到最下面，主表只列没通过的。"""
    active = [m for m in mods if state_word(m["状态"], "状态") != "通过"]
    passed = [m for m in mods if state_word(m["状态"], "状态") == "通过"]
    return active, passed


def short(text, n=14):
    return text if len(text) <= n else text[:n] + "…"


def _where(x):
    v = x.get("版本")
    return x["项目"] + ("" if v in (None, "", "—", "-") else " " + v)


def mod_task_html(x):
    """“模块 · 任务”一格（v1.1.0 R01）：第一行模块号 + 模块简称，灰字项目和版本；
    第二行任务简称，和模块简称一样时省略。没有任务号的旧条目照旧只写简称。"""
    if "tid" not in x:
        return html.escape(x.get("简称", ""))
    ms = x.get("模块简称") or ""
    first = (f'<b>{html.escape(x["模块"])}{(" " + html.escape(ms)) if ms else ""}</b>'
             f' <span class="muted">· {html.escape(_where(x))}</span>')
    second = "" if x["简称"] == ms else f'<div>{html.escape(x["简称"])}</div>'
    return first + second


def mod_task_md(x):
    if "tid" not in x:
        return x.get("简称", "")
    ms = x.get("模块简称") or ""
    head = f"{x['模块']}{(' ' + ms) if ms else ''}（{_where(x)}）"
    return head if x["简称"] == ms else f"{head}：{x['简称']}"


def to_md(data):
    stamp = NOW.strftime("%Y-%m-%d %H:%M")
    ledger = load_ledger()
    L = ["# 进行中", "",
         f"> 由 `scripts/progress.py` 生成，不要手改。生成时间：{stamp}（洛杉矶时间）。", ""]
    waiting = {}
    for v in data:
        for m in v["模块"]:
            w = m["等谁"]
            if w and w not in ("—", "-"):
                waiting.setdefault(w, []).append(f"{v['项目']} {v['版本']} {m['编号']}")
    now, todo, extras = now_and_todo(data)
    s = summarize(now, todo, extras, data)
    L += ["三个角色：**规划方**（写计划、核对结果、写结论）· **开发执行方**（开发、修复）· **测试执行方**（测试、检测）。谁来担任由你转交时定。", ""]
    if extras["unlogged"]:
        names = "、".join(Path(p).name for p in extras["unlogged"][:5]) + (f" 等 {len(extras['unlogged'])} 份" if len(extras["unlogged"]) > 5 else "")
        L += [f"> ⚠ 有 {len(extras['unlogged'])} 份计划没登记任务，让 Claude 补登：{names}", ""]
    rec = s["推荐"]
    if rec:
        L += ["## 推荐解决", ""]
        if rec.get("kind") == "legacy":
            L += [f"**{rec['简称']}**（{rec['阶段状态']}）：{rec.get('要你做什么', '')}。{rec.get('做什么', '')}", ""]
        else:
            L += [f"**{rec['任务']} {rec['简称']}** · {rec['要你做什么']} · {rec['类型']} · {rec['等级']}",
                  f"- 现在的情况：{rec['做什么']}",
                  f"- 哪个模块：{rec['模块']}（{rec['项目']} {rec['版本']}）",
                  f"- 这个任务是做什么的：{rec['来源'] or '（计划里没写）'}",
                  f"- 要你做什么：{rec['指示']}",
                  f"- 从哪拿 → 送到哪：{rec['从哪拿']}"]
            rl = result_label(rec)
            if rl:
                L.append(f"- 对方的结果：{rl}")
            if rec["计划路径"]:
                L.append(f"- 计划：`{rec['计划路径']}`")
            L.append("")
    L += [f"AI 在做 {s['ai']}" + (f"（{s['over']} 个超时）" if s["over"] else "")
          + f" · 等你决定 {s['decide']} · 等你转交 {s['handoff']} · 已完成模块 {s['done']}", ""]
    for line in extras["conflict_lines"] + extras["overlimit_lines"]:
        L.append(f"> {line}")
    if extras["conflict_lines"] or extras["overlimit_lines"]:
        L.append("")
    L += ["## 正在进行", ""]
    if now:
        L += ["| 任务 | 模块 · 任务 | 在哪做 | 类型 | 阶段 · 状态 | 在做什么 | 从几点开始 | 已用时 |", "|---|---|---|---|---|---|---|---|"]
        L += [f"| {n['任务']} | {mod_task_md(n)} | {('可能冲突：' if n.get('冲突') else '') + n.get('在哪做', '主工程')} | {n['类型']} | {n['阶段状态']} | {n['做什么']} | {n['开始'] or '—'} | {n.get('用时') or '—'}"
              + ("（超时）" if n.get("over") else "") + " |" for n in now]
    else:
        L.append("现在没有 AI 在做事。")
    L += ["", "## 等你做的事", ""]
    if todo:
        L += ["**等你决定** = 要你拍板（审核、确认、答复卡住）；**等你转交** = 把东西交给另一个 AI。"
              "排序：卡住 → 紧急模块 → 你刚处理过的模块 → 其余。", ""]
        L += ["| 任务 | 模块 · 任务 | 在哪做 | 类型 | 阶段 · 状态 | 要你做什么 | 从哪拿 → 送到哪 |", "|---|---|---|---|---|---|---|"]
        L += [f"| {x['任务']} | {mod_task_md(x)} | {x.get('在哪做', '') or '—'} | {x['类型']} | "
              f"{x['阶段状态'] + ('（要你决定：' + short(x['卡住原因'], 60) + '）' if x.get('卡住原因') else '')} | "
              f"{x.get('要你做什么', '')} | {x.get('从哪拿', '') or '—'} |" for x in todo]
    else:
        L.append("现在没有等你做的事。")
    L.append("")
    queue = extras.get("queue") or []
    if queue:
        L += [f"## 排队中（{len(queue)}）", "",
              "前面的任务做完了会自动挪到上面“等你做的事”。排队中的任务不算进“等你转交”，也不会被推荐。", "",
              "| 任务 | 模块 · 任务 | 在哪做 | 类型 | 阶段 · 状态 | 在等谁 |", "|---|---|---|---|---|---|"]
        L += [f"| {x['任务']} | {mod_task_md(x)} | {x.get('在哪做', '') or '—'} | {x['类型']} | "
              f"{x['阶段状态']} | {'；'.join(x.get('排队原因', [])) or '—'} |" for x in queue]
        L.append("")
    acc = to_accept(data)
    if acc:
        L += ["## 验收专区", "", "每个等你验收的模块怎么验收。看完回 Claude 一句“Mxx 通过”，有不对的告诉它第几步、看到了什么。", ""]
        for title, lines, raw, path, _anchor in acc:
            L += [f"### {title}", ""]
            if raw:
                L += [f"这个模块的计划还没写“你怎么验收”，下面是计划第 8 节的验收路径原文（`{path}`）：", ""]
            L += lines or ["（计划里没找到验收路径）"]
            L.append("")
    L.append("## 现在等谁")
    L.append("")
    for w in ("用户", "Claude", "Codex"):
        if waiting.get(w):
            L.append(f"- **{w}**（{len(waiting[w])}）：" + "；".join(waiting[w]))
    L.append("")
    L += ["## 所有没归档的版本", "", "| 项目 | 版本 | 阶段 | 模块 |", "|---|---|---|---|"]
    L += [f"| {a} | {b} | {short(c, 30)} | {d} |" for a, b, c, d in OVERVIEW]
    L.append("")
    for q in QUEUES:
        L += [f"## {q['项目']}（不按版本走{'，' + q['范围'] if q.get('范围') else ''}）", "",
              f"待执行 {len(q['待执行'])} 份，待检验 {len(q['待检验'])} 份" + ("。" if q.get("范围") else f"，已执行 {q['已执行']} 份。"), ""]
        if q["待执行"]:
            L.append("**待执行**（给 Claude 的开发计划、给 Codex 的检验计划都放这里，见上面“等你做的事”）：")
            L += [f"- `{q['路径']}/待执行/{n}`" for n in q["待执行"]]
            L.append("")
        if q["待检验"]:
            L.append("**Codex 做完、等你去 Codex 看的（待检验）**：" + "、".join(q["待检验"]))
            L.append("")
    for v in data:
        L += [f"## {v['项目']} {v['版本']}（{v['阶段'] or '状态未写'}）", ""]
        if v["计划"]:
            L.append("**给 Codex 的计划**：")
            L += [f"- {p['状态']}{('（' + p['谁'] + '，' + p['开始'] + ' 开始）') if p['状态'] == '执行中' and p['开始'] else ''}：`{p['路径']}`"
                  for p in v["计划"]]
            L.append("")
        L += [f"模块清单最后更新：{v['清单时间']}（洛杉矶时间）。", ""]
        if v["读不到"]:
            L += [f"读不到这些代码仓库的提交记录（这台机器上没有，或没连上）：{'、'.join(v['读不到'])}。", ""]
        active, passed = split_passed(v["模块"])
        mid_cols = ["后端", "前端", "自审", "检验", "状态", "分支"]
        head = ["| 编号 | 简称 | 模块 | 等级 | 模块阶段 | 当前任务 | 后端 | 前端 | 自审 | 检验 | 状态 | 分支 | 球在谁手里 | 最近变化 | 最近提交 |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]

        def md_rows(mods):
            out = []
            for m in mods:
                b = module_board(ledger, v["项目"], v["版本"], m, extras["merge_map"])
                cells = [TASK.mod_display(v["项目"], m["编号"]), b["简称"], short(m["模块"], 20), b["等级"], b["阶段"], b["当前任务"]] + [
                    (short(m[c]) + "⚠") if c in m["问题"] else (state_word(m[c], c) if c in ALLOWED else short(m[c], 30)) for c in mid_cols] + [b["球"], m["变化"], m["提交"]]
                out.append("| " + " | ".join(cells) + " |")
            return out

        if active:
            L += head + md_rows(active)
        else:
            L.append("模块都通过了。")
        if any(m["问题"] for m in v["模块"]):
            L += ["", "⚠ = 这一栏没用规定的词，已截短显示；原文见总计划。"]
        stale = [m for m in active if m["落后"]]
        if stale:
            L += ["", "**这几行可能落后了**（相关文件或代码提交比模块清单晚，清单可能没跟着更新）："]
            L += [f"- {m['编号']}：{m['落后']}" for m in stale]
        if passed:
            L += ["", f"**已通过（{len(passed)} 个）**", ""] + head + md_rows(passed)
        L.append("")
    return "\n".join(L) + "\n"


# ---- v1.1.0 指挥中心：页面只是外壳，数据全部写进 进行中.data.js（window.BOARD）----
# 样式和脚本在 scripts/assets/board.css、board.js；算数据的部分（上面所有函数）一行都不改。
SHELL = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<link rel="stylesheet" href="../scripts/assets/board.css">
</head><body class="th-dark" data-datafile="__DATAFILE__">
<div id="boot" style="padding:40px;font:15px -apple-system,'PingFang SC',sans-serif;color:#93a9cf;background:#030814;min-height:100vh;margin:0">正在加载指挥中心……（第一次打开请确认同目录下有 __DATAFILE__）</div>
<div id="app"></div>
<script src="__DATAFILE__"></script>
<script src="../scripts/assets/board.js"></script>
</body></html>
"""

TAG = {"完成": "ok", "通过": "ok", "进行中": "run", "执行中": "run", "已审核": "run", "检验中": "run", "修复中": "run",
       "待检验": "wait", "待验收": "wait", "有遗留": "wait", "待复测": "wait", "有没测": "wait", "草稿": "idle", "待开始": "idle", "未开始": "idle",
       "阻塞": "bad", "有问题": "bad"}
MID_COLS = ["后端", "前端", "自审", "检验", "状态", "分支"]


def cell_info(m, c):
    """模块清单一格：原文、显示词、标签色、是不是没按规定词写（问题）。给模块管理视图用。"""
    raw = m.get(c, "")
    bad = c in m.get("问题", [])
    if not raw or raw in ("—", "-"):
        return {"原文": raw, "词": "—", "类": "", "问题": False}
    if c == "分支" and not bad:
        return {"原文": raw, "词": short(raw, 24), "类": "", "问题": False}
    word = state_word(raw, c)
    cls = TAG.get(word)
    if bad or cls is None:
        return {"原文": raw, "词": short(raw), "类": "", "问题": True}
    return {"原文": raw, "词": word, "类": cls, "问题": False}


def build_board(data, key=""):
    """把 to_md / 原 to_html 算出的同一批数据，整理成页面要用的 window.BOARD（纯 JSON）。
    推荐、排序、用时、超时、冲突、待合并、漏登……都复用上面的函数，这里不新算业务逻辑。"""
    ledger = load_ledger()
    now, todo, extras = now_and_todo(data)
    s = summarize(now, todo, extras, data)
    acc = to_accept(data)
    queue = extras.get("queue") or []
    # 项目图标：registry 里每个项目可写 "icon": all/code/video/service；没写按 code（计划 C3）
    reg = json.loads((ROOT / "workspace-registry.json").read_text(encoding="utf-8"))
    icon_of = {p["name"]: p.get("icon", "code") for p in reg.get("projects", [])}
    code_of = {p["name"]: p.get("code", "") for p in reg.get("projects", [])}   # 项目代号（2.1）

    # 给每条任务一个稳定 uid（右栏详情、点击、推荐都按 uid 对应）
    seq = {"n": 0}

    def give_uid(item, prefix=""):
        if item.get("uid"):
            return item["uid"]
        fid = item.get("任务")
        if fid and fid != "—":
            u = (prefix + "-" + fid) if prefix else fid
        else:
            seq["n"] += 1
            u = f"{prefix or 'x'}-{seq['n']}"
        item["uid"] = u
        return u

    for n in now:
        give_uid(n)
        n["超时上限分钟"] = n.get("limit")   # 队列卡进度条用：已用 ÷ 超时上限（计划 C2）
    for x in todo:
        give_uid(x, "merge" if x.get("kind") == "merge" else "")
    for q in queue:
        give_uid(q)

    # 左栏项目：完成率、等你几件、AI 几件
    proj, order = {}, []

    def pentry(name):
        if name not in proj:
            proj[name] = {"项目": name, "完成": 0, "总": 0, "版本": [], "等你": 0, "AI": 0, "不按版本": False}
            order.append(name)
        return proj[name]

    for v in data:
        e = pentry(v["项目"])
        if v["版本"] not in e["版本"]:
            e["版本"].append(v["版本"])
        for m in v["模块"]:
            e["总"] += 1
            if state_word(m["状态"], "状态") == "通过":
                e["完成"] += 1
    for q in QUEUES:
        pentry(q["项目"])["不按版本"] = True
    for n in now:
        if n.get("项目") in proj:
            proj[n["项目"]]["AI"] += 1
    for x in todo:
        if x.get("kind") in ("decide", "handoff") and x.get("项目") in proj:
            proj[x["项目"]]["等你"] += 1
    projects = []
    for name in order:
        e = proj[name]
        e["完成率"] = round(e["完成"] / e["总"] * 100) if e["总"] else 0
        e["版本标签"] = "、".join(e["版本"]) or ("不按版本" if e["不按版本"] else "")
        e["图标"] = icon_of.get(name, "code")   # 左栏项目图标 icon-project-*（计划 C2/C3）
        e["代号"] = code_of.get(name, "")        # 项目代号（2.1）；没登记就空
        projects.append(e)

    # 2.2 切项目先展示推荐：每个项目的推荐用现有推荐规则（todo 已按同一 key 排好）在该项目自己的任务里挑第一个
    rec_by_proj = {}
    for x in todo:
        if x.get("kind") in ("decide", "handoff"):
            p = x.get("项目")
            if p and p not in rec_by_proj and x.get("uid"):
                rec_by_proj[p] = x["uid"]

    # 四张数字卡按项目重算（左栏选了项目时用，T037 预检④）；算法和全局 summarize 一致
    proj_stats = {}
    for name in order:
        pt_now = [n for n in now if n.get("项目") == name and n.get("任务") != "—"]
        proj_stats[name] = {
            "ai": len(pt_now),
            "decide": sum(1 for t in todo if t.get("项目") == name and t.get("kind") == "decide"),
            "handoff": sum(1 for t in todo if t.get("项目") == name and t.get("kind") == "handoff"),
            "done": sum(1 for v in data if v["项目"] == name for m in v["模块"] if state_word(m["状态"], "状态") == "通过"),
            "over": sum(1 for n in pt_now if n.get("over")),
        }

    # 模块色块 + 阶段统计（进度环旁边）
    cells, pcount = [], {"完成": 0, "开发": 0, "bug 修复": 0, "规划": 0}
    for v in data:
        for m in v["模块"]:
            b = module_board(ledger, v["项目"], v["版本"], m, extras["merge_map"])
            pcount[b["阶段"]] = pcount.get(b["阶段"], 0) + 1
            cells.append({"编号": TASK.mod_display(v["项目"], m["编号"]), "阶段": b["阶段"], "阶段类": PHASE_TAG.get(b["阶段"], "idle"),
                          "简称": b["简称"], "项目": v["项目"], "版本": v["版本"]})
    total_m = sum(pcount.values())
    ring_pct = round(pcount.get("完成", 0) / total_m * 100) if total_m else 0
    ring_line = (f"{len(projects)} 个项目 · {total_m} 个模块 · 完成 {pcount.get('完成', 0)} · "
                 f"开发 {pcount.get('开发', 0)} · bug 修复 {pcount.get('bug 修复', 0)} · 规划 {pcount.get('规划', 0)}")

    # 模块管理视图：每个版本一块
    versions = []
    for v in data:
        mods = []
        for m in v["模块"]:
            b = module_board(ledger, v["项目"], v["版本"], m, extras["merge_map"])
            mods.append({"编号": TASK.mod_display(v["项目"], m["编号"]), "简称": b["简称"], "模块": m["模块"], "等级": b["等级"],
                         "阶段": b["阶段"], "阶段类": PHASE_TAG.get(b["阶段"], "idle"), "当前任务": b["当前任务"],
                         "球": b["球"], "变化": m["变化"], "提交": m["提交"], "落后": m["落后"],
                         "通过": state_word(m["状态"], "状态") == "通过",
                         "栏": {c: cell_info(m, c) for c in MID_COLS}})
        versions.append({"项目": v["项目"], "版本": v["版本"], "阶段": v["阶段"], "清单时间": v["清单时间"],
                         "读不到": v["读不到"], "计划": v["计划"], "模块": mods})

    # AI 运行状态：Claude / Claude Code / Codex 各一行
    roles = ["规划方", "开发执行方", "测试执行方"]
    legacy = {"Claude": "规划方", "Claude Code": "开发执行方", "Codex": "测试执行方"}   # 计划文件里写的旧名字
    running = {r: [] for r in roles}
    for n in now:
        if n.get("任务") and n["任务"] != "—":
            role = n["ck"] if n.get("状态") == "检测中" else n.get("ex", "")
        else:
            role = (n.get("做什么", "").split("：", 1)[0] or "").strip()
        role = legacy.get(role, role)
        running.setdefault(role, []).append({
            "任务": n.get("任务", "—"), "tid": n.get("tid", ""), "简称": n.get("简称", ""),
            "用时": n.get("用时", ""), "seg_epoch": n.get("seg_epoch"), "limit": n.get("limit"),
            "over": n.get("over", False), "工作空间": n.get("工作空间", []), "在哪做": n.get("在哪做", "主工程"),
            "项目": n.get("项目", ""), "uid": n.get("uid")})   # 项目：给左栏筛选用（T034 第 4 条）
    role_kind = {"规划方": "写计划、下结论", "开发执行方": "写代码、修复", "测试执行方": "测试、检测"}
    ai_state = [{"名字": r, "角色": role_kind.get(r, ""), "任务": running.get(r, [])} for r in roles]

    # 已完成：最近关闭的任务（本次开发中版本范围内）
    shown_ver = {(v["项目"], v["版本"]) for v in data}
    queue_proj = {q["项目"] for q in QUEUES}

    def inscope(t):
        return (t["项目"], t["版本"]) in shown_ver or t["项目"] in queue_proj

    closed = []
    for tid, t in ledger.get("任务", {}).items():
        if t["状态"] in TASK.CLOSED and inscope(t):
            closed.append({"任务": TASK.full_id(t, tid), "简称": t["简称"], "状态": t["状态"], "类型": t["类型"],
                           "时间": t["历史"][-1]["时间"] if t["历史"] else "", "项目": t["项目"], "版本": t["版本"],
                           "工作空间": t.get("工作空间") or [], **_ws_display(t)})
    closed.sort(key=lambda c: c["时间"], reverse=True)   # 按关闭时间倒序，最新的在前（计划 9 块）
    closed = closed[:20]

    # 提醒铃铛：漏登、冲突、超上限、超时
    alerts = []
    for p in extras["unlogged"]:
        alerts.append({"类型": "漏登", "文字": f"计划没登记任务：{Path(p).name}", "文件": p.replace(str(ROOT), MAC_ROOT)})
    for line in extras["conflict_lines"]:
        alerts.append({"类型": "冲突", "文字": line})
    for line in extras["overlimit_lines"]:
        alerts.append({"类型": "超上限", "文字": line})
    for n in now:
        if n.get("over"):
            alerts.append({"类型": "超时", "文字": f"{n['任务']} {n.get('简称', '')} 已超时", "任务": n.get("uid", "")})

    rec = extras.get("推荐")
    accept = [{"标题": t, "行": md_block(ls) if ls else "", "原文": raw, "路径": path, "anchor": anchor,
               "项目": t.split(" ", 2)[0], "版本": (t.split(" ", 2) + ["", ""])[1]}
              for (t, ls, raw, path, anchor) in acc]
    return {
        "生成时间": NOW.strftime("%Y-%m-%d %H:%M:%S"),
        "范围": key or "全部",
        # 单项目页（带了项目名）：打开时左栏默认选中这个项目（取按版本走的主项目）
        "默认项目": (data[0]["项目"] if (key and data) else (projects[0]["项目"] if (key and projects) else "")),
        "统计": {"ai": s["ai"], "decide": s["decide"], "handoff": s["handoff"], "done": s["done"], "over": s["over"]},
        "统计按项目": proj_stats,
        "完成率": ring_pct, "环统计": ring_line, "模块格子": cells,
        "提醒": alerts,
        "项目": projects,
        "推荐uid": rec.get("uid") if rec else None,
        "推荐uid按项目": rec_by_proj,
        "正在进行": now, "等你做的事": todo, "排队中": queue, "已完成": closed,
        "AI": ai_state,
        "模块管理": versions,
        "验收": accept,
        "版本总览": [{"项目": a, "版本": b, "阶段": c, "模块": d} for a, b, c, d in OVERVIEW],
    }


def to_html(data=None, data_file="进行中.data.js", scope=""):
    """只生成外壳：标题 + 引用 board.css / data.js / board.js。所有任务数据在 data.js 里。"""
    title = "进行中" + (f"：{scope}" if scope else "")
    return SHELL.replace("__TITLE__", html.escape(title)).replace("__DATAFILE__", html.escape(data_file))


def main():
    data = collect()
    key = " ".join(sys.argv[1:]).strip()
    suffix = ""
    if key:
        reg = json.loads((ROOT / "workspace-registry.json").read_text(encoding="utf-8"))
        hit = {p["name"] for p in reg.get("projects", [])
               if any(key.lower() in n.lower() for n in [p["name"]] + p.get("aliases", []))}
        if not hit:
            names = "、".join(p["name"] for p in reg.get("projects", []))
            print(f"没有名字或别名里带“{key}”的项目。登记的项目有：{names}")
            return 1
        legacy = sorted(p["name"] for p in reg.get("projects", []) if p["name"] in hit and p.get("flow") != "v2")
        data = [v for v in data if v["项目"] in hit]
        OVERVIEW[:] = [o for o in OVERVIEW if o[0] in hit]
        # 不按版本走的工作区（如“灵犀万象后端与后台”）里也有这个项目的计划：只留文件名或内容提到它的那几份
        marks = [key] + [a for p in reg.get("projects", []) if p["name"] in hit for a in [p["name"]] + p.get("aliases", [])] \
            + [p["appRepo"] for p in reg.get("projects", []) if p["name"] in hit and p.get("appRepo")]
        kept = []
        for q in QUEUES:
            if q["项目"] in hit:
                kept.append(q)
                continue
            mine = []
            for pi in q.get("计划", []):
                local = Path(pi["路径"].replace(MAC_ROOT, str(ROOT)))
                try:
                    body = local.read_text(encoding="utf-8")
                except OSError:
                    body = ""
                if any(m and (m in pi["名字"] or m in body) for m in marks):
                    mine.append(pi)
            if mine:
                rel = lambda pi: pi["路径"].split(f"/{pi['文件夹']}/", 1)[-1]
                kept.append(dict(q, 项目=q["项目"], 范围=f"只列和“{key}”有关的", 计划=mine,
                                 待执行=[rel(pi) for pi in mine if pi["文件夹"] == "待执行"],
                                 待检验=[rel(pi) for pi in mine if pi["文件夹"] == "待检验"]))
        QUEUES[:] = kept
        suffix = "-" + re.sub(r"[\\/\s]", "", key)
        print("匹配到的项目：" + "、".join(sorted(hit)))
        if legacy:
            print("其中还是旧流程、进度页读不了的：" + "、".join(legacy))
    board = build_board(data, key)
    md = to_md(data)
    if key:
        md = md.replace("# 进行中", f"# 进行中：{key}", 1)
    datafile = f"进行中{suffix}.data.js"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / datafile).write_text("window.BOARD = " + json.dumps(board, ensure_ascii=False) + ";\n", encoding="utf-8")
    (OUT / f"进行中{suffix}.html").write_text(to_html(data, datafile, key), encoding="utf-8")
    (OUT / f"进行中{suffix}.md").write_text(md, encoding="utf-8")
    save_cache()
    n = sum(len(v["模块"]) for v in data)
    print(f"已生成 看板/进行中{suffix}.md、看板/进行中{suffix}.html、看板/{datafile}：开发中 {len(data)} 个版本、{n} 个模块；没归档的版本共 {len(OVERVIEW)} 个", flush=True)
    if not key:     # set-status.py / plan-status.py 改完状态只调不带项目名的这一次：把已有的单项目页面也一起刷新
        for f in sorted(OUT.glob("进行中-*.html")):
            sub = f.stem[len("进行中-"):]
            if sub:
                subprocess.run([sys.executable, str(Path(__file__).resolve()), sub], check=False,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
