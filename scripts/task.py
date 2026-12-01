#!/usr/bin/env python3
"""任务台账：建任务、改任务状态、改简称、查任务。三个角色改任务状态都只用这一条命令。

工作台所有任务的唯一出处是 任务台账.json。任务号 = 模块号-T流水号（M10-T015 / L06-T014）；
流水号整个工作台一条、三位起、只增不减，所以只写 T015 也能唯一找到。

用法：
  task.py new 项目=喵喵漫剧网页端 版本=v1.1.0 模块=M10 类型=开发 简称=造型详情离线提示 来源="用户 11-26：断网时详情页报错" \\
      [执行计划=<全路径>] [检测计划=<全路径>] [执行方=Claude] [检测方=Codex] [状态=等待审核] [等=T013,T014:做完] [旧文件=是]
      → 已建 M10-T015 造型详情离线提示（开发，执行方 开发执行方，检测方 测试执行方）
      一个模块里任务是串行的：前一个只差结论 / 确认（待结论 / 结论中 / 等你确认）时，建新任务会把它关掉
      （新任务是修复 → 前一个“不通过”并挂后续；否则“通过”）；前一个还没做完就拒绝（没有 --强制 这条路）。
  task.py wait M10-T015 T013 T014:做完   这个任务要等 T013 通过、T014 做完（写整份新名单；清空写 wait M10-T015 清空）
  task.py set M10-T015 执行中            （也可以只写 T015；任务还在排队时会拒绝开工，确实要开加 --强制）
  task.py set M10-T015 待检测
  task.py set M10-T015 卡住 "要你决定：能不能重启本机 8080 后端"
  task.py set M10-T015 继续
  task.py set M10-T015 不通过 --后续 M10-T016
  task.py set M10-T015 执行中 --强制       （往回改必须加 --强制，会记进历史）
  task.py plan M10-T015 检测计划=<全路径> [旧文件=是]   补登或更换计划文件
  task.py name M10-T015 新简称                 改任务简称（4～10 字）
  task.py name 喵喵漫剧网页端 v1.1.0 M10 手机端造型详情   改模块简称
  task.py show M10-T015                        看一个任务（含各阶段用时）
  task.py timeout 执行中=90                      改超时上限（分钟，5～1440）
  task.py list [项目]                           列出没关闭的任务
  task.py check [项目]                          查漏登：没登记任务的计划、计划文件找不到、过了规划却没计划
  task.py ws M09-T008 端=后端 目录=<工作树全路径> 分支=<分支> [端口=8081] [名字=] [仓库=]   记这端在哪做
  task.py ws M09-T008 端=后端 主工程 [仓库=<仓库路径>]       这端在主工程做
  task.py ws M09-T008 清空 | task.py ws M09-T008            清空 / 只看
  task.py limit 工作树=3                        改同一仓库开着的工作树任务（含待合并）上限（1～10；旧写法 同仓库=3 也认）

类型：开发 / 修复 / 测试。默认执行方、检测方：开发 = Claude Code 执行、Codex 检测；修复 = Claude Code 执行并自己复检代码/编译/单测（改了页面要点开看的、大的修复写 检测方=Codex）；
      测试 = Codex 执行、Claude 检测。命令里角色写 规划 / 开发 / 测试（旧写法 Claude / ClaudeCode / Codex 也认）；页面显示 规划方 / 开发执行方 / 测试执行方，
      不写死是哪个模型（2026-12-01）。下面说的 Claude Code 指开发执行方、Codex 指测试执行方、Claude 指规划方。
状态词（命令里写左边）：规划中 · 等待审核 · 待执行 · 执行中 · 待检测 · 检测中 · 待结论 · 结论中 · 等你确认 · 通过 · 不通过；
      另有 卡住 / 继续。状态只能往后走或进出“卡住”，要往回改加 --强制。
简称 4～10 字，“对什么做什么”，不带版本号、编号、括号。计划文件名和一级标题都要以任务号开头（补登旧文件加 旧文件=是）。
规则出处：workflow/05-开发.md 的“任务”一节。读写台账加文件锁；时间一律洛杉矶时间。
"""
import contextlib
import fcntl
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("MAKECODE_ROOT") or SCRIPTS.parent).resolve()
BOARD_DIR = ROOT / "看板"                 # 进度页和台账都放这里（M02-T033）；根目录只留 看进度.command
LEDGER = BOARD_DIR / "任务台账.json"
LOCK = BOARD_DIR / ".任务台账.lock"
OLD_LEDGER = ROOT / "任务台账.json"       # 挪之前的位置
LOG = ROOT / ".progress-log.jsonl"

TYPES = ["开发", "修复", "测试"]
TYPE_DEFAULT = {"开发": ("ClaudeCode", "Codex"), "修复": ("ClaudeCode", "ClaudeCode"), "测试": ("Codex", "Claude")}
# 修复任务默认 Claude Code 修完自己复检（2026-11-27 用户定）；改动大、风险高的照旧写 检测方=Codex
# 要在模拟器/浏览器/真机上点页面验收的一律写 检测方=Codex（2026-11-30 用户定：Claude Code 只做代码审核与编译检测）
# 2026-12-01：角色按职能显示，不写死模型（谁来担任由用户转交时定）。台账里存的值不变（Claude / ClaudeCode / Codex）。
ROLE_DISPLAY = {"Claude": "规划方", "ClaudeCode": "开发执行方", "Codex": "测试执行方"}
ROLE_INPUT = {"claude": "Claude", "claudecode": "ClaudeCode", "claude code": "ClaudeCode", "codex": "Codex",
              "规划": "Claude", "规划方": "Claude", "开发": "ClaudeCode", "开发执行方": "ClaudeCode",
              "测试": "Codex", "测试执行方": "Codex"}

ORDER = ["规划中", "等待审核", "待执行", "执行中", "待检测", "检测中", "待结论", "结论中", "等你确认", "通过"]
CLOSED = {"通过", "不通过"}
AI_STATES = {"规划中", "执行中", "检测中", "结论中"}
DECIDE_STATES = {"等待审核", "等你确认", "卡住"}
HANDOFF_STATES = {"待执行", "待检测", "待结论"}
# 2.4：做完只差结论 / 确认（建下一个任务时串行地把它关掉）；在等用户（兜底：被后建的当家任务接手）
DONE_AWAITING = {"待结论", "结论中", "等你确认"}
WAIT_USER_STATES = HANDOFF_STATES | DECIDE_STATES
PHASE = {"规划中": "规划", "等待审核": "规划", "待执行": "规划", "执行中": "执行", "待检测": "执行",
         "检测中": "检测", "待结论": "检测", "结论中": "结论", "等你确认": "结论", "通过": "结论", "不通过": "结论"}
AI_PHASE = {"规划中": "规划", "执行中": "执行", "检测中": "检测", "结论中": "结论"}
PHASES = ["规划", "执行", "检测", "结论"]
PHASE_PLAN = {"规划": "执行", "执行": "执行", "检测": "检测", "结论": "检测"}
DEFAULT_TIMEOUT = {"规划中": 30, "结论中": 30, "执行中": 60, "检测中": 60}
# 任务状态 → 模块清单（只对开发、修复；测试任务不动模块行）
MODULE_SYNC = {"执行中": {"状态": "执行中"}, "待检测": {"状态": "待检验"}, "检测中": {"检验": "检验中"},
               "等你确认": {"状态": "待验收"}, "通过": {"状态": "通过"}}


class Rejected(Exception):
    pass


def fail(msg):
    raise Rejected(msg)


def _load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def now_la():
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("America/Los_Angeles"))
    except Exception:
        return datetime.now()


def _la():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("America/Los_Angeles")
    except Exception:
        return None


def parse_stamp(text):
    try:
        dt = datetime.strptime(text.strip(), "%Y-%m-%d %H:%M")
    except (ValueError, AttributeError):
        return None
    tz = _la()
    return dt.replace(tzinfo=tz) if tz else dt


def stamp_now():
    return now_la().strftime("%Y-%m-%d %H:%M")


# ---------- 台账读写（带文件锁、先临时文件再改名） ----------

def _default_ledger():
    return {"下一个流水号": 1, "超时分钟": dict(DEFAULT_TIMEOUT), "模块": {}, "任务": {}}


def check_ledger_location():
    """新位置没有台账、根目录还有旧的：不自动挪、不新建空台账，免得两份台账各写各的。"""
    if not LEDGER.exists() and OLD_LEDGER.exists():
        print(f"任务台账还在根目录，请运行一次：mkdir -p '{BOARD_DIR}' && mv '{OLD_LEDGER}' '{BOARD_DIR}/'")
        sys.exit(1)


def _read_raw():
    check_ledger_location()
    if not LEDGER.exists():
        return _default_ledger()
    data = json.loads(LEDGER.read_text(encoding="utf-8"))
    data.setdefault("下一个流水号", 1)
    data.setdefault("超时分钟", dict(DEFAULT_TIMEOUT))
    data.setdefault("模块", {})
    data.setdefault("任务", {})
    return data


def _write_raw(data):
    fd, tmp = tempfile.mkstemp(dir=str(BOARD_DIR), prefix=".任务台账-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, LEDGER)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def read_ledger():
    check_ledger_location()
    BOARD_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_SH)
        return _read_raw()


@contextlib.contextmanager
def ledger_rw():
    """整段读改写都拿着排它锁，几个进程同时改也不丢数据。"""
    check_ledger_location()
    BOARD_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "a") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        data = _read_raw()
        yield data
        _write_raw(data)


# ---------- 任务号、角色、简称 ----------

TASK_RE = re.compile(r"^(?:[A-Za-z]{1,3}\d{2,}-)?[Tt](\d+)$")


def parse_task_id(arg):
    """把 M10-T015 / KB01-T015 / GPU01-T015 / T015 / T15 规整成 'T015'；不是任务号返回 ''。
    认的是后面的流水号，前面写老写法（M10）还是新写法（KB01）都行（C3）。"""
    m = TASK_RE.match(arg.strip()) if arg else None
    return f"T{int(m.group(1)):03d}" if m else ""


def role_in(value, field):
    key = value.strip().lower().replace("-", "")
    if key not in ROLE_INPUT:
        fail(f"{field}只能写 规划 / 开发 / 测试（旧写法 Claude / ClaudeCode / Codex 也认），你写的是“{value}”。")
    return ROLE_INPUT[key]


def check_short(name):
    name = name.strip()
    if not (4 <= len(name) <= 10):
        fail(f"简称“{name}”是 {len(name)} 个字；要 4～10 个字，“对什么做什么”，不带版本号、编号、括号。")
    if any(c in name for c in "（）()【】[]"):
        fail(f"简称“{name}”里不要带括号。")
    return name


def find_task(ledger, tid):
    t = ledger["任务"].get(tid)
    if not t:
        have = "、".join(sorted(ledger["任务"])) or "（空）"
        fail(f"台账里没有任务 {tid}。现有任务：{have}")
    return t


_CODE_CACHE = None


def project_codes():
    """{项目名: 代号}；没登记 code 的项目取不到就当没有代号。读一次缓存住。"""
    global _CODE_CACHE
    if _CODE_CACHE is None:
        try:
            reg = json.loads((ROOT / "workspace-registry.json").read_text(encoding="utf-8"))
            _CODE_CACHE = {p["name"]: p.get("code", "") for p in reg.get("projects", [])}
        except Exception:
            _CODE_CACHE = {}
    return _CODE_CACHE


def mod_display(project, module):
    """模块号的显示写法（C2）：有代号 → 代号 + 模块号去掉开头字母后的数字（M01→01、L06→06、M00→00）；
    没代号照旧写 M01。台账、模块清单、set-status 里的模块号不动，只在显示时换。"""
    code = project_codes().get(project, "")
    if not code:
        return module
    digits = re.sub(r"^[A-Za-z]+", "", module)
    return f"{code}{digits}" if digits else f"{code}{module}"


def old_full_id(t, tid):
    """老写法 模块号-T流水号（M01-T041），计划文件名 / 一级标题放宽检查时认它。"""
    return f"{t['模块']}-{tid}"


def full_id(t, tid):
    return f"{mod_display(t['项目'], t['模块'])}-{tid}"


def rank(status):
    if status == "不通过":
        return ORDER.index("通过")
    return ORDER.index(status) if status in ORDER else -1


# ---------- 排队：同模块一次一个（2.0/2.1）、显式“等”（2.2） ----------

def followed_task(ledger, tid):
    """要等的任务不通过、生成了后续时，顺着“后续”一路找到最后一个任务号（T0xx）。"""
    seen = set()
    cur = tid
    while cur in ledger["任务"] and cur not in seen:
        seen.add(cur)
        t = ledger["任务"][cur]
        if t["状态"] == "不通过" and t.get("后续"):
            nxt = parse_task_id(t["后续"])
            if nxt and nxt in ledger["任务"]:
                cur = nxt
                continue
        break
    return cur


def parse_wait_specs(tokens):
    """['T019', 'T025:做完', 'M02-T026'] → [{"任务":"T019","到":"通过"}, …]；写法不对直接拒。"""
    out = []
    for tok in tokens:
        name, _, to = tok.partition(":")
        wtid = parse_task_id(name)
        if not wtid:
            fail(f"等的任务号写得不对：“{tok}”（写 T019 或 M02-T019，要“做完”就写 T019:做完）。")
        to = to.strip() or "通过"
        if to not in ("通过", "做完"):
            fail(f"“到”只能是 通过 或 做完，你写的是“{to}”。")
        out.append({"任务": wtid, "到": to})
    return out


def wait_reasons(ledger, tid):
    """这个任务为什么排队。返回原因列表（空=不排队）。只有“待执行”会排队（2.1）。
    每条：{"类型": "同模块"/"显式", "任务": 全任务号, "tid": T0xx, "到": "关闭"/"通过"/"做完", "现状": 状态或"台账里没有"}。"""
    t = ledger["任务"].get(tid)
    if not t or t["状态"] != "待执行":
        return []
    reasons = []
    serial = int(tid[1:])
    # 1 同模块一次一个（兜底）：同模块里流水号更小、没关闭、已过规划阶段的任务
    for otid, ot in ledger["任务"].items():
        if otid == tid or int(otid[1:]) >= serial:
            continue
        if (ot["项目"], ot["版本"], ot["模块"]) == (t["项目"], t["版本"], t["模块"]) \
                and ot["状态"] not in CLOSED and rank(ot["状态"]) >= rank("待执行"):
            reasons.append({"类型": "同模块", "任务": full_id(ot, otid), "tid": otid,
                            "到": "关闭", "现状": ot["状态"]})
    # 2 显式“等”
    for w in t.get("等") or []:
        wtid = parse_task_id(w.get("任务", ""))
        to = w.get("到", "通过")
        if not wtid or wtid not in ledger["任务"]:
            reasons.append({"类型": "显式", "任务": w.get("任务", ""), "tid": wtid, "到": to, "现状": "台账里没有"})
            continue
        ftid = followed_task(ledger, wtid)
        ot = ledger["任务"][ftid]
        ok = (ot["状态"] == "通过") if to == "通过" else (rank(ot["状态"]) >= rank("待检测"))
        if not ok:
            reasons.append({"类型": "显式", "任务": full_id(ot, ftid), "tid": ftid, "到": to, "现状": ot["状态"]})
    return reasons


def is_queued(ledger, tid):
    return bool(wait_reasons(ledger, tid))


def wait_item_text(ledger, w):
    """显式“等”的一条，写成“T021 通过：已满足”或“T021 通过：还没（现在：检测中）”。"""
    wtid = parse_task_id(w.get("任务", ""))
    to = w.get("到", "通过")
    if not wtid or wtid not in ledger["任务"]:
        return f"{w.get('任务', '')} {to}：台账里没有这个任务"
    ftid = followed_task(ledger, wtid)
    ot = ledger["任务"][ftid]
    ok = (ot["状态"] == "通过") if to == "通过" else (rank(ot["状态"]) >= rank("待检测"))
    name = full_id(ot, ftid)
    return f"{name} {to}：已满足" if ok else f"{name} {to}：还没（现在：{ot['状态']}）"


def reason_text(r):
    """把一条排队原因写成一句话（看板“在等谁”、拦截提示都用它）。"""
    if r["类型"] == "同模块":
        return f"等同模块 {r['任务']} 关闭（现在：{r['现状']}）"
    if r["现状"] == "台账里没有":
        return f"等 {r['任务']} {r['到']}（台账里没有这个任务）"
    return f"等 {r['任务']} {r['到']}（现在：{r['现状']}）"


def find_wait_cycles(ledger, graph):
    """graph: {tid: [等的 tid, …]}。找出成环的部分，返回 [[全任务号, …], …]（去重）。"""
    cycles, seen = [], set()
    def fid(tid):
        t = ledger["任务"].get(tid)
        return full_id(t, tid) if t else tid
    def dfs(node, stack):
        for nxt in graph.get(node, []):
            if nxt in stack:
                cyc = stack[stack.index(nxt):] + [nxt]
                key = frozenset(cyc[:-1])
                if key not in seen:
                    seen.add(key)
                    cycles.append([fid(x) for x in cyc])
            elif nxt in graph:
                dfs(nxt, stack + [nxt])
    for start in graph:
        dfs(start, [start])
    return cycles


def module_blockers(ledger, project, version, module, exclude_tid=None):
    """同模块里还没关闭、且不在“结论中”的任务（2.0 建任务时的拦截用）。按流水号排序。"""
    out = []
    for tid, t in ledger["任务"].items():
        if tid == exclude_tid:
            continue
        if (t["项目"], t["版本"], t["模块"]) == (project, version, module) \
                and t["状态"] not in CLOSED and t["状态"] != "结论中":
            out.append((tid, t))
    return sorted(out, key=lambda it: int(it[0][1:]))


def module_open_tasks(ledger, project, version, module, exclude_tid=None):
    """同模块没关闭的任务，按流水号排序 [(tid, t), …]。"""
    out = [(tid, t) for tid, t in ledger["任务"].items()
           if tid != exclude_tid and (t["项目"], t["版本"], t["模块"]) == (project, version, module)
           and t["状态"] not in CLOSED]
    return sorted(out, key=lambda it: int(it[0][1:]))


def superseded_map(ledger):
    """2.4 兜底：以前留下的同模块多个任务。返回 {被接手的 tid: 当家任务全号}。
    当家 = 模块里没关闭的任务中流水号最大的那个；被接手 = 同模块更早、没关闭、状态在等用户的。"""
    by_mod = {}
    for tid, t in ledger["任务"].items():
        if t["状态"] in CLOSED:
            continue
        by_mod.setdefault((t["项目"], t["版本"], t["模块"]), []).append(tid)
    out = {}
    for tids in by_mod.values():
        if len(tids) < 2:
            continue
        tids.sort(key=lambda x: int(x[1:]))
        head = tids[-1]
        head_fid = full_id(ledger["任务"][head], head)
        for tid in tids[:-1]:
            if ledger["任务"][tid]["状态"] in WAIT_USER_STATES:
                out[tid] = head_fid
    return out


def superseded_note(ledger, tid):
    """show / list 里给被接手的任务加的尾注，例如“（已由 KB01-T043 接手）”；不是就返回 ''。"""
    head = superseded_map(ledger).get(tid)
    return f"（已由 {head} 接手）" if head else ""


def who_for(t, status):
    if status in ("执行中", "待检测"):
        return t["执行方"]
    if status in ("检测中", "待结论"):
        return t["检测方"]
    if status in ("规划中", "结论中", "通过", "不通过"):
        return "Claude"
    if status in ("等待审核", "待执行", "等你确认"):
        return "用户"
    if status == "卡住":
        back = t.get("卡住前") or ""
        return who_for(t, back) if back in AI_STATES else "用户"
    return "用户"


def record(t, status, note=""):
    t["状态"] = status
    t["历史"].append({"时间": stamp_now(), "状态": status, "谁": who_for(t, status), "说明": note})


DECIDE_PREFIX = re.compile(r"^\s*要你决定[：:]\s*")


def strip_decide(reason):
    """去掉卡住原因开头的“要你决定：”前缀（显示时用；台账里存的原话不改）。"""
    return DECIDE_PREFIX.sub("", reason or "")


# ---------- 用时、超时 ----------

def phase_times(t, now=None):
    now = now or now_la()
    times = {p: 0.0 for p in PHASES}
    entries = [(parse_stamp(h["时间"]), h["状态"]) for h in t["历史"]]
    entries = [(dt, st) for dt, st in entries if dt]
    for i, (dt, st) in enumerate(entries):
        end = entries[i + 1][0] if i + 1 < len(entries) else now
        if st in AI_PHASE:
            times[AI_PHASE[st]] += max(0.0, (end - dt).total_seconds())
    return times


def fmt_dur(seconds):
    if seconds < 60:
        return "不到 1 分钟"
    m = int(seconds // 60)
    d, h, mi = m // 1440, (m % 1440) // 60, m % 60
    if d:
        return f"{d} 天 {h} 小时"
    if h:
        return f"{h} 小时 {mi:02d} 分"
    return f"{mi} 分钟"


def timeout_limits(ledger):
    lim = dict(DEFAULT_TIMEOUT)
    lim.update({k: v for k, v in ledger.get("超时分钟", {}).items() if k in DEFAULT_TIMEOUT})
    return lim


def current_segment_start(t):
    """当前“AI 在做”的这一段是什么时候开始的（最后一次进入当前状态）。"""
    if t["状态"] not in AI_STATES or not t["历史"]:
        return None
    return parse_stamp(t["历史"][-1]["时间"])


# ---------- 关联文件（计划、模块行） ----------

def _rel(path):
    p = Path(path).resolve()
    return str(p.relative_to(ROOT)) if str(p).startswith(str(ROOT)) else str(path)


def _abs(rel):
    p = Path(rel)
    return p if p.is_absolute() else ROOT / rel


def plan_role_of(t, path):
    rel = _rel(path)
    if t["计划"].get("执行") == rel:
        return "执行"
    if t["计划"].get("检测") == rel:
        return "检测"
    return ""


def ws_summary(t):
    """工作空间一句话，放在“任务：”行末尾。没有记录时返回 ''。"""
    parts = []
    for w in t.get("工作空间") or []:
        if w.get("类型") == "主工程":
            parts.append(f"{w['端']} 主工程")
        else:
            seg = (f"{w['端']} 工作树 {w.get('名字', '')}").rstrip()
            extra = [x for x in (w.get("分支", ""), (f"端口 {w['端口']}" if w.get("端口") else "")) if x]
            if extra:
                seg += f"（{'，'.join(extra)}）"
            if w.get("核实") is False:
                seg += "（没核实）"
            parts.append(seg)
    return "、".join(parts)


def marker_line(t, tid):
    fid = full_id(t, tid)
    line = f"> 任务：**{fid} {t['简称']}** · 类型：{t['类型']} · 来源：{t['来源']}"
    ws = ws_summary(t)
    return line + (f" · 工作空间：{ws}" if ws else "")


def _write_marker(path, marker):
    lines = path.read_text(encoding="utf-8").split("\n")
    title_i = next((i for i, l in enumerate(lines) if l.startswith("# ")), None)
    mi = next((i for i, l in enumerate(lines[:25]) if re.match(r">?\s*任务[：:]", l)), None)
    if mi is not None:
        lines[mi] = marker
    elif title_i is not None:
        lines.insert(title_i + 1, marker)
    else:
        lines.insert(0, marker)
    path.write_text("\n".join(lines), encoding="utf-8")


def update_markers(t, tid):
    """把这个任务已登记的每份计划开头的“任务：”行重写一遍（工作空间变了时用）。"""
    for role in ("执行", "检测"):
        rel = t["计划"].get(role)
        if rel and _abs(rel).exists():
            _write_marker(_abs(rel), marker_line(t, tid))


def register_plan(t, tid, role, raw_path, old_file):
    """把计划文件登记到任务，并在文件开头写/更新“任务：”那一行。"""
    path = Path(raw_path).expanduser()
    if not path.exists() and str(path).startswith("/Users/soul/work/MakeCodePlanWord"):
        path = ROOT / str(path)[len("/Users/soul/work/MakeCodePlanWord"):].lstrip("/")
    if not path.exists():
        fail(f"找不到计划文件：{raw_path}")
    fid = full_id(t, tid)
    ok_ids = (fid, old_full_id(t, tid))        # 新写法 KB01-T041 或老写法 M01-T041 开头都算对（C5）
    if not old_file:
        lines = path.read_text(encoding="utf-8").split("\n")
        title_i = next((i for i, l in enumerate(lines) if l.startswith("# ")), None)
        if not path.name.startswith(ok_ids):
            fail(f"计划文件名要以任务号开头（{fid}-…），现在是“{path.name}”。补登旧文件请加 旧文件=是。")
        title = lines[title_i][2:].strip() if title_i is not None else ""
        if not title.startswith(ok_ids):
            fail(f"计划一级标题要以任务号开头（# {fid} …），现在是“{title}”。补登旧文件请加 旧文件=是。")
    _write_marker(path, marker_line(t, tid))
    t["计划"][role] = _rel(path)


def sync_module_row(t, changes, note_sink):
    """把 changes 同步到模块清单那一行。只对开发、修复、按版本走、模块行存在的任务；否则记一句跳过。"""
    if t["类型"] == "测试":
        return
    if not changes:
        return
    if t.get("版本") in ("—", "-", "", None):
        note_sink.append(f"（{t['模块']} 不按版本走，没动模块清单）")
        return
    setst = _load("set-status")
    try:
        setst.apply_status(t["项目"], t["版本"], t["模块"], setst.derive_changes(changes))
    except setst.Rejected as e:
        note_sink.append(f"（没动模块清单：{e}）")


def _module_skippable(t, note_sink, say_version=False):
    """测试任务、不按版本走的任务：不动模块清单。返回 True 表示跳过。"""
    if t["类型"] == "测试":
        return True
    if t.get("版本") in ("—", "-", "", None):
        if say_version:
            note_sink.append(f"（{t['模块']} 不按版本走，没动模块清单）")
        return True
    return False


def read_module_row(t):
    """只读总计划模块清单里这个任务模块那一行，返回 (当前值 dict, 表头)。找不到总计划 / 这一节 / 这一行就返回 None。"""
    plan = ROOT / "projects" / t["项目"] / t["版本"] / "04-开发计划" / "开发计划.md"
    if not plan.exists():
        return None
    lines = plan.read_text(encoding="utf-8").split("\n")
    start = next((i for i, l in enumerate(lines) if l.startswith("## ") and "模块清单" in l), None)
    if start is None:
        return None
    header_i = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("|")), None)
    if header_i is None:
        return None
    header = [c.strip() for c in lines[header_i].strip().strip("|").split("|")]
    for i in range(header_i + 2, len(lines)):
        if not lines[i].startswith("|"):
            break
        cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
        if cells and cells[0] == t["模块"]:
            return (dict(zip(header, cells)), header) if len(cells) == len(header) else None
    return None


def block_module(t, reason, note_sink):
    """卡住：先把模块清单现在的“状态”记进任务的“卡住前模块状态”，再改成 阻塞。
    表头有“备注”栏的同时写备注（去掉“要你决定：”前缀，最多 60 字）；没有的只改状态。"""
    if _module_skippable(t, note_sink, say_version=True):
        return
    setst = _load("set-status")
    row = read_module_row(t)
    if row is None:
        note_sink.append(f"（模块清单里没有 {t['模块']} 这一行，没动模块清单）")
        return
    before, header = row
    t["卡住前模块状态"] = before.get("状态", "")
    changes = {"状态": "阻塞"}
    if "等谁" in header:
        changes["等谁"] = "用户"
    if "备注" in header:
        changes["备注"] = strip_decide(reason)[:60]
    try:
        setst.apply_status(t["项目"], t["版本"], t["模块"], changes)
    except setst.Rejected as e:
        note_sink.append(f"（没动模块清单：{e}）")
        return
    if "备注" not in header:
        note_sink.append("（模块清单没有备注栏，只改了状态）")


def unblock_module(t, back_status, note_sink):
    """继续：把模块清单的“状态”改回卡住前的样子（有备注栏的清空备注），然后删掉“卡住前模块状态”。
    卡住前没记（老任务）时，退回按 back_status 对应的模块状态。"""
    if _module_skippable(t, note_sink):
        t.pop("卡住前模块状态", None)
        return
    setst = _load("set-status")
    restore = t.get("卡住前模块状态") or MODULE_SYNC.get(back_status, {}).get("状态", "")
    if not restore:
        t.pop("卡住前模块状态", None)
        return
    row = read_module_row(t)
    if row is None:
        note_sink.append(f"（模块清单里没有 {t['模块']} 这一行，没动模块清单）")
        t.pop("卡住前模块状态", None)
        return
    _before, header = row
    bare = re.split(r"[（(]", restore)[0]
    changes = {"状态": restore}
    if "等谁" in header:
        changes["等谁"] = setst.WAIT_BY_STATE.get(bare, "")
    if "备注" in header:
        changes["备注"] = ""
    try:
        setst.apply_status(t["项目"], t["版本"], t["模块"], changes)
    except setst.Rejected as e:
        note_sink.append(f"（没动模块清单：{e}）")
    t.pop("卡住前模块状态", None)


def sync_plan_file(t, tid, status, reason, note_sink):
    """任务状态变了，把当前阶段对应的计划文件状态行跟着改（复用 plan-status）。返回提示。"""
    ps = _load("plan-status")
    mapping = {"等待审核": ("执行", "未就绪", "Claude"), "待执行": ("执行", "待执行", t["执行方"]),
               "执行中": ("执行", "执行中", t["执行方"]), "待检测": ("执行", "已完成", t["执行方"]),
               "检测中": ("检测", "执行中", t["检测方"]), "待结论": ("检测", "已完成", t["检测方"])}
    if status == "卡住":
        phase = PHASE.get(t.get("卡住前") or "规划中", "执行")
        role, word, who = PHASE_PLAN[phase], "阻塞", who_for(t, t.get("卡住前") or "规划中")
    elif status in mapping:
        role, word, who = mapping[status]
    else:
        return
    rel = t["计划"].get(role) or t["计划"].get("检测" if role == "执行" else "执行")
    if not rel:
        return
    path = _abs(rel)
    if not path.exists():
        note_sink.append(f"（计划文件不在了，没同步状态行：{rel}）")
        return
    who_disp = ROLE_DISPLAY.get(who, who)
    try:
        info = ps.apply_plan_status(path, word, who_disp, reason)
    except ps.Rejected as e:
        note_sink.append(f"（没同步计划状态行：{e}）")
        return
    newrel = _rel(info["path"])
    for r in ("执行", "检测"):
        if t["计划"].get(r) == rel:
            t["计划"][r] = newrel


def log_progress(entry):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def regenerate():
    subprocess.run([sys.executable, str(SCRIPTS / "progress.py")], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ---------- 状态推进 ----------

def transition(ledger, tid, word, reason="", follow="", force=False):
    """只改台账里的状态和历史，返回 (最终状态, 提示)。不碰计划文件和模块行。"""
    t = find_task(ledger, tid)
    fid = full_id(t, tid)
    cur = t["状态"]
    if word == "继续":
        if cur != "卡住":
            fail(f"{fid} 现在不是“卡住”，不用“继续”。")
        back = t.get("卡住前") or "规划中"
        t["卡住前"] = ""
        record(t, back, "从卡住继续")
        return back, f"{fid} 从卡住回到 {back}。"
    if word == "卡住":
        if not reason:
            fail(f"卡住要写清楚：task.py set {fid} 卡住 \"要你决定：……\"")
        if "|" in reason or "\n" in reason:
            fail("卡住原因里不能有竖线和换行。")
        if cur == "卡住":
            fail(f"{fid} 已经是卡住。先 task.py set {fid} 继续。")
        t["卡住前"] = cur
        record(t, "卡住", reason)
        return "卡住", f"{fid} 卡住了，排到“等你做的事”最前面。答复后 task.py set {fid} 继续。"
    if word == "不通过":
        if not follow:
            fail(f"不通过要带后续任务：task.py set {fid} 不通过 --后续 M10-T016（后续任务要先建好）。")
        fid2 = parse_task_id(follow)
        if not fid2 or fid2 not in ledger["任务"]:
            fail(f"后续任务 {follow} 还没建。先 task.py new 建好它，再写 --后续。")
        t["后续"] = full_id(ledger["任务"][fid2], fid2)
        if cur == "卡住":
            t["卡住前"] = ""
        record(t, "不通过", f"后续 {t['后续']}")
        return "不通过", f"{fid} 已关闭：不通过，后续 {t['后续']}。"
    if word not in ORDER:
        fail(f"状态只能填：{' / '.join(ORDER)} / 卡住 / 继续，你填的是“{word}”。")
    final, note = word, ""
    if word == "待结论" and t["检测方"] == "Claude":
        final = "结论中"
        note = f"{fid} 是 Claude 检测的测试任务，“待结论”这步跳过，直接记成“结论中”。"
    if final == "执行中" and cur == "待执行":
        reasons = wait_reasons(ledger, tid)
        if reasons and not force:
            fail(f"还在排队：{reason_text(reasons[0])}。确实要开工加 --强制")
        if reasons:
            note = (note + " " if note else "") + f"{fid} 还在排队（{reason_text(reasons[0])}），已强制开工。"
    if cur == "卡住" and not force:
        fail(f"{fid} 现在卡住。先 task.py set {fid} 继续回到原状态，或加 --强制。")
    if rank(final) <= rank(cur) and not force:
        fail(f"{fid} 现在是“{cur}”，“{final}”不在它后面。状态只能往后走；要往回改加 --强制。")
    back_note = "（强制回退）" if rank(final) < rank(cur) else ("（强制）" if force and rank(final) <= rank(cur) else "")
    record(t, final, (note or "") + back_note)
    return final, note


# ---------- 给 plan-status.py 复用 ----------

def resolve_task_plan(tid, word):
    ledger = read_ledger()
    t = find_task(ledger, tid)
    status = t["状态"]
    eff = t.get("卡住前") or "规划中" if status == "卡住" else status
    if status in ("待检测", "待结论"):
        prefer = ["检测", "执行"]
    else:
        prefer = ["检测", "执行"] if PHASE.get(eff, "执行") == "检测" else ["执行", "检测"]
    for role in prefer:
        rel = t["计划"].get(role)
        if rel and _abs(rel).exists():
            return _abs(rel)
    fail(f"{full_id(t, tid)} 还没登记对应的计划文件，没法按任务号找。先 task.py plan 登记，或直接写计划全路径。")


def sync_task_from_plan(old_path, new_path, word, who, folder, reason=""):
    """plan-status.py 改完一份计划后调用：如果这份计划属于某个任务，把任务状态跟着改好。
    old_path 是改之前的位置（用来在台账里认领），new_path 是改之后的位置（移动过就跟着更新）。"""
    if not LEDGER.exists():
        return ""
    old_rel, new_rel = _rel(old_path), _rel(new_path)
    if not any(t["计划"].get("执行") in (old_rel, new_rel) or t["计划"].get("检测") in (old_rel, new_rel)
               for t in _read_raw()["任务"].values()):
        return ""           # 不属于任何任务：不碰台账（也不会凭空建出空台账）
    with ledger_rw() as ledger:
        hit = None
        for tid, t in ledger["任务"].items():
            role = "执行" if t["计划"].get("执行") in (old_rel, new_rel) else \
                   "检测" if t["计划"].get("检测") in (old_rel, new_rel) else ""
            if role:
                hit = (tid, t, role)
                break
        if not hit:
            return ""
        tid, t, role = hit
        t["计划"][role] = new_rel          # 计划被移动过（待执行/ → 待检验/）就跟着改
        fid = full_id(t, tid)
        if word == "阻塞":
            if t["状态"] != "卡住":
                t["卡住前"] = t["状态"]
            record(t, "卡住", reason)
            target = "卡住"
        else:
            if word == "未就绪":
                target = "等待审核"
            elif word == "执行中" and who == "Claude" and folder == "待检验":
                target = "检测中" if t["检测方"] == "Claude" else "结论中"
            elif word == "执行中":
                target = "执行中" if role == "执行" else "检测中"
            elif word == "待执行":
                target = "待执行" if role == "执行" else None
            elif word == "已完成":
                target = "待检测" if role == "执行" else "待结论"
            else:
                target = None
            if target is None:
                return ""
            if target == "待结论" and t["检测方"] == "Claude":
                target = "检测中"
            if t["状态"] != target:
                record(t, target, "由计划状态同步")
        notes = []
        if target in MODULE_SYNC:
            sync_module_row(t, MODULE_SYNC[target], notes)
        elif target == "卡住":
            block_module(t, reason, notes)
        log_progress({"时间": stamp_now(), "任务": fid, "模块": t["模块"], "项目": t["项目"],
                      "版本": t["版本"], "状态": target})
        return f"台账里 {fid} 跟着改成 {target}。" + ("".join(notes))


# ---------- 命令 ----------

def parse_kv(args):
    kv, flags, pos = {}, {}, []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--后续":
            flags["后续"] = args[i + 1] if i + 1 < len(args) else ""
            i += 2
            continue
        if a == "--强制":
            flags["强制"] = True
            i += 1
            continue
        if "=" in a:
            k, v = a.split("=", 1)
            kv[k.strip()] = v.strip()
        else:
            pos.append(a)
        i += 1
    return kv, flags, pos


def cmd_new(args):
    kv, flags, pos = parse_kv(args)
    need = ["项目", "版本", "模块", "类型", "简称", "来源"]
    miss = [k for k in need if not kv.get(k)]
    if miss:
        fail(f"建任务缺这几样：{'、'.join(miss)}。必填：{'、'.join(need)}（来源写一句：哪个任务或用户哪句话引出来的）。")
    setst = _load("set-status")
    project = setst.find_project(kv["项目"])
    version = kv["版本"]
    module = kv["模块"].upper()
    ttype = kv["类型"]
    if ttype not in TYPES:
        fail(f"类型只能是 {' / '.join(TYPES)}，你写的是“{ttype}”。")
    short = check_short(kv["简称"])
    d_exec, d_check = TYPE_DEFAULT[ttype]
    executor = role_in(kv["执行方"], "执行方") if kv.get("执行方") else d_exec
    checker = role_in(kv["检测方"], "检测方") if kv.get("检测方") else d_check
    status = kv.get("状态", "规划中")
    if status not in ORDER:
        fail(f"建任务时状态只能填：{' / '.join(ORDER)}，你写的是“{status}”。卡住 / 继续 用 set。")
    old_file = kv.get("旧文件", "") in ("是", "yes", "true", "1")
    wait_specs = parse_wait_specs([x for x in re.split(r"[，,]", kv["等"]) if x.strip()]) if kv.get("等") else []
    force = flags.get("强制", False)
    with ledger_rw() as ledger:
        # 2.4 串行：同模块没关闭的任务——没做完的一律拒绝（不再有 --强制 这条路）；
        # 只差结论 / 确认（待结论 / 结论中 / 等你确认）的，建新任务时顺手把它关掉。
        opens = module_open_tasks(ledger, project, version, module)
        not_done = [(btid, bt) for btid, bt in opens if bt["状态"] not in DONE_AWAITING]
        if not_done:
            lst = "、".join(f"{full_id(bt, btid)}（现在：{bt['状态']}）" for btid, bt in not_done)
            msg = (f"没有建。{mod_display(project, module)} 还有 {lst}没做完；"
                   f"一个模块里任务是串行的，等它做完再建")
            if force:
                one = full_id(not_done[-1][1], not_done[-1][0])
                msg += f"。前一个确实不做了，先 `task.py set {one} 不通过 --强制` 或 `通过 --强制` 把它关掉，再建"
            fail(msg)
        n = ledger["下一个流水号"]
        tid = f"T{n:03d}"
        ledger["下一个流水号"] = n + 1
        t = {"模块": module, "项目": project, "版本": version, "简称": short, "类型": ttype,
             "执行方": executor, "检测方": checker, "状态": status, "卡住前": "",
             "来源": kv["来源"], "计划": {"执行": "", "检测": ""}, "工作空间": [], "后续": "", "历史": []}
        if wait_specs:
            t["等"] = wait_specs
        record(t, status, "建任务")
        ledger["任务"][tid] = t
        mkey = f"{project}/{version}/{module}"
        ledger["模块"].setdefault(mkey, {"简称": short, "等级": "日常"})
        fid = full_id(t, tid)
        notes = []
        # 串行地关掉前一个（opens 到这里都只差结论 / 确认）：修复 → 前一个不通过并挂本任务为后续；
        # 开发 / 测试 → 前一个通过、历史记“由 X 接着做”。只关任务记录，模块清单由新任务自己推进。
        for ptid, pt in opens:
            if ttype == "修复":
                pt["后续"] = fid
                if pt["状态"] == "卡住":
                    pt["卡住前"] = ""
                record(pt, "不通过", f"后续 {fid}")
                notes.append(f"{full_id(pt, ptid)} 已结束（不通过，后续 {fid}）")
            else:
                if pt["状态"] == "卡住":
                    pt["卡住前"] = ""
                record(pt, "通过", f"由 {fid} 接着做")
                notes.append(f"{full_id(pt, ptid)} 已结束（通过，由 {fid} 接着做）")
            log_progress({"时间": stamp_now(), "任务": full_id(pt, ptid), "模块": pt["模块"],
                          "项目": pt["项目"], "版本": pt["版本"], "状态": pt["状态"]})
        if kv.get("执行计划"):
            register_plan(t, tid, "执行", kv["执行计划"], old_file)
        if kv.get("检测计划"):
            register_plan(t, tid, "检测", kv["检测计划"], old_file)
        if status in MODULE_SYNC:
            sync_module_row(t, MODULE_SYNC[status], notes)
        log_progress({"时间": stamp_now(), "任务": fid, "模块": module, "项目": project,
                      "版本": version, "状态": status})
    regenerate()
    print(f"已建 {fid} {short}（{ttype}，执行方 {ROLE_DISPLAY[executor]}，检测方 {ROLE_DISPLAY[checker]}，状态 {status}）"
          + ("".join("\n" + x for x in notes)), flush=True)
    return 0


def cmd_set(args):
    if len(args) < 2:
        fail("用法：task.py set <任务号> <状态> [原因] [--后续 Y] [--强制]")
    tid = parse_task_id(args[0])
    if not tid:
        fail(f"第一个要写任务号（M10-T015 或 T015），你写的是“{args[0]}”。")
    kv, flags, pos = parse_kv(args[1:])
    if not pos:
        fail("要写一个状态词，例如 执行中、待检测、卡住、继续。")
    word = pos[0]
    reason = pos[1] if len(pos) > 1 else ""
    with ledger_rw() as ledger:
        # 2.4 兜底：当家任务（同模块没关闭里流水号最大）通过时，被它接手的更早、还在等用户的任务一起通过。
        # 在推进前先记下它们（推进后 tid 关闭，模块里的“当家”就变了）。
        supersede = []
        t0 = ledger["任务"].get(tid)
        if t0:
            opens = module_open_tasks(ledger, t0["项目"], t0["版本"], t0["模块"])
            if opens and opens[-1][0] == tid:
                supersede = [(ptid, pt) for ptid, pt in opens[:-1] if pt["状态"] in WAIT_USER_STATES]
        final, note = transition(ledger, tid, word, reason, flags.get("后续", ""), flags.get("强制", False))
        t = ledger["任务"][tid]
        fid = full_id(t, tid)
        notes = [note] if note else []
        sync_plan_file(t, tid, final, reason, notes)
        if word == "卡住":
            block_module(t, reason, notes)
        elif word == "继续":
            unblock_module(t, final, notes)
        elif final in MODULE_SYNC:
            sync_module_row(t, MODULE_SYNC[final], notes)
        if final == "通过":
            for ptid, pt in supersede:
                if pt["状态"] == "卡住":
                    pt["卡住前"] = ""
                record(pt, "通过", f"由 {fid} 接手并通过")
                notes.append(f"{full_id(pt, ptid)} 跟着关：由 {fid} 接手并通过")
                log_progress({"时间": stamp_now(), "任务": full_id(pt, ptid), "模块": pt["模块"],
                              "项目": pt["项目"], "版本": pt["版本"], "状态": "通过"})
        log_progress({"时间": stamp_now(), "任务": fid, "模块": t["模块"], "项目": t["项目"],
                      "版本": t["版本"], "状态": final})
    regenerate()
    print(f"{fid} → {final}" + "".join("\n" + x for x in notes if x), flush=True)
    return 0


def cmd_plan(args):
    if len(args) < 2:
        fail("用法：task.py plan <任务号> 执行计划=<全路径> | 检测计划=<全路径> [旧文件=是]")
    tid = parse_task_id(args[0])
    if not tid:
        fail(f"第一个要写任务号，你写的是“{args[0]}”。")
    kv, _flags, _pos = parse_kv(args[1:])
    old_file = kv.get("旧文件", "") in ("是", "yes", "true", "1")
    done = []
    with ledger_rw() as ledger:
        t = find_task(ledger, tid)
        for role in ("执行", "检测"):
            key = f"{role}计划"
            if kv.get(key):
                register_plan(t, tid, role, kv[key], old_file)
                done.append(f"{role}计划 = {t['计划'][role]}")
        if not done:
            fail("要写 执行计划=… 或 检测计划=…。")
    regenerate()
    print(f"{full_id(find_task(read_ledger(), tid), tid)} 登记：" + "；".join(done), flush=True)
    return 0


def cmd_wait(args):
    if not args or not parse_task_id(args[0]):
        fail("用法：task.py wait <任务号> T019 [T025:做完] …（整份名单）  或  task.py wait <任务号> 清空")
    tid = parse_task_id(args[0])
    rest = args[1:]
    if not rest:
        fail("要写要等的任务号（整份名单），或写 清空。例：task.py wait M01-T021 T019 T025:做完")
    with ledger_rw() as ledger:
        t = find_task(ledger, tid)
        fid = full_id(t, tid)
        if rest == ["清空"]:
            t.pop("等", None)
            msg = "已清空（不再等任何任务）"
        else:
            specs = parse_wait_specs(rest)
            t["等"] = specs
            msg = "、".join(f"{full_id(ledger['任务'][w['任务']], w['任务']) if w['任务'] in ledger['任务'] else w['任务']} {w['到']}" for w in specs)
    regenerate()
    print(f"{fid} 等：{msg}", flush=True)
    return 0


def cmd_name(args):
    if len(args) == 2 and parse_task_id(args[0]):
        tid = parse_task_id(args[0])
        new = check_short(args[1])
        with ledger_rw() as ledger:
            t = find_task(ledger, tid)
            old = t["简称"]
            t["简称"] = new
        regenerate()
        print(f"{tid} 简称：{old} → {new}", flush=True)
        return 0
    if len(args) == 4:
        setst = _load("set-status")
        project, version, module, new = setst.find_project(args[0]), args[1], args[2].upper(), check_short(args[3])
        with ledger_rw() as ledger:
            mkey = f"{project}/{version}/{module}"
            entry = ledger["模块"].setdefault(mkey, {"简称": new, "等级": "日常"})
            old = entry.get("简称", "")
            entry["简称"] = new
        regenerate()
        print(f"模块 {mkey} 简称：{old or '（空）'} → {new}", flush=True)
        return 0
    fail("用法：task.py name <任务号> <新简称>  或  task.py name <项目> <版本> <模块号> <新简称>")


def cmd_show(args):
    if not args or not parse_task_id(args[0]):
        fail("用法：task.py show <任务号>")
    tid = parse_task_id(args[0])
    ledger = read_ledger()
    t = find_task(ledger, tid)
    fid = full_id(t, tid)
    lim = timeout_limits(ledger)
    times = phase_times(t)
    print(f"{fid} {t['简称']}（{t['类型']}）{superseded_note(ledger, tid)}")
    print(f"  项目/版本/模块：{t['项目']} / {t['版本']} / {t['模块']}")
    print(f"  执行方 {ROLE_DISPLAY.get(t['执行方'], t['执行方'])} · 检测方 {ROLE_DISPLAY.get(t['检测方'], t['检测方'])}")
    qreasons = wait_reasons(ledger, tid)
    print(f"  状态：{t['状态']}" + ("（排队中）" if qreasons else "")
          + (f"（卡住前：{t['卡住前']}）" if t['状态'] == '卡住' else ""))
    if qreasons:
        print("  在等：" + "；".join(reason_text(r) for r in qreasons))
    if t.get("等"):      # 不管自己是什么状态都逐条算（排队只看“待执行”，但显示要说真话）
        print("  等：" + "；".join(wait_item_text(ledger, w) for w in t["等"]))
    if t["状态"] == "卡住":
        reason = next((h.get("说明", "") for h in reversed(t["历史"]) if h["状态"] == "卡住"), "")
        if strip_decide(reason):
            print(f"  要你决定：{strip_decide(reason)}")
    print(f"  来源：{t['来源']}")
    if t["后续"]:
        print(f"  后续：{t['后续']}")
    for r in ("执行", "检测"):
        if t["计划"].get(r):
            print(f"  {r}计划：{_abs(t['计划'][r])}")
    total = 0.0
    for p in PHASES:
        if times[p] > 0:
            print(f"  {p}用时：{fmt_dur(times[p])}")
            total += times[p]
    print(f"  合计 AI 用时：{fmt_dur(total) if total else '不到 1 分钟'}")
    start = current_segment_start(t)
    if start:
        used = (now_la() - start).total_seconds()
        over = used > lim.get(t["状态"], 9999) * 60
        print(f"  当前这段（{t['状态']}）已用：{fmt_dur(used)}" + ("  ← 超时" if over else ""))
    return 0


def cmd_timeout(args):
    kv, _f, _p = parse_kv(args)
    if not kv:
        fail("用法：task.py timeout 执行中=90（值 5～1440 分钟；能改：规划中 / 执行中 / 检测中 / 结论中）")
    changed = []
    with ledger_rw() as ledger:
        lim = ledger.setdefault("超时分钟", dict(DEFAULT_TIMEOUT))
        for k, v in kv.items():
            if k not in DEFAULT_TIMEOUT:
                fail(f"只能改这几项的上限：{' / '.join(DEFAULT_TIMEOUT)}，你写的是“{k}”。")
            if not re.fullmatch(r"\d+", v) or not (5 <= int(v) <= 1440):
                fail(f"“{k}”要填 5～1440 的整数分钟，你写的是“{v}”。")
            lim[k] = int(v)
            changed.append(f"{k}={v}")
    regenerate()
    print("超时上限已改：" + "、".join(changed) + "（分钟）", flush=True)
    return 0


def cmd_list(args):
    ledger = read_ledger()
    key = args[0] if args else ""
    proj = None
    if key:
        proj = _load("set-status").find_project(key)
    sup = superseded_map(ledger)
    rows = []
    for tid, t in sorted(ledger["任务"].items()):
        if t["状态"] in CLOSED:
            continue
        if proj and t["项目"] != proj:
            continue
        tail = f"（已由 {sup[tid]} 接手）" if tid in sup else ""
        rows.append((full_id(t, tid), t["简称"], t["类型"], t["状态"], t["项目"], t["版本"], tail))
    if not rows:
        print("没有没关闭的任务。" + (f"（项目：{proj}）" if proj else ""))
        return 0
    for fid, short, ttype, status, project, version, tail in rows:
        print(f"{fid}  {short}  [{ttype}]  {status}  —  {project} {version}{tail}")
    print(f"共 {len(rows)} 个没关闭的任务。")
    return 0


WS_ENDS = ["前端", "后端", "后台", "工作台"]


def _registry():
    return json.loads((ROOT / "workspace-registry.json").read_text(encoding="utf-8"))


def _project_repos(project):
    p = next((x for x in _registry().get("projects", []) if x["name"] == project), None)
    if not p:
        return []
    repos = p.get("repositories")
    if repos:
        return repos
    return ([p["appRepo"]] if p.get("appRepo") else []) + list(p.get("backendRepos", []))


def _git_common(d):
    try:
        r = subprocess.run(["git", "-C", str(d), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True, timeout=10)
    except Exception:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def _current_branch(repo):
    try:
        r = subprocess.run(["git", "-C", str(repo), "branch", "--show-current"],
                           capture_output=True, text=True, timeout=10)
    except Exception:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def _auto_repo(目录, repos):
    tgt = _git_common(目录)
    if not tgt:
        fail("这个目录不是 git 仓库或工作树，自动找不到对应仓库，请写 仓库=…。")
    hit = [r for r in repos if _git_common(r) == tgt]
    if len(hit) != 1:
        fail(f"按 git 自动找仓库找到 {len(hit)} 个（在这个项目登记的仓库里），请写 仓库=… 指定。")
    return hit[0]


def cmd_ws(args):
    if not args or not parse_task_id(args[0]):
        fail("用法：task.py ws <任务号> 端=… 目录=… 分支=… [端口=] [名字=] [仓库=] | 端=… 主工程 | 清空")
    tid = parse_task_id(args[0])
    kv, _f, pos = parse_kv(args[1:])
    if not kv and "清空" not in pos and "主工程" not in pos:
        t = find_task(read_ledger(), tid)
        ws = t.get("工作空间") or []
        print(f"{full_id(t, tid)} 工作空间：" + (ws_summary(t) or "主工程（默认）"))
        for w in ws:
            print(f"  {w['端']} · {w.get('类型', '工作树')} · 目录 {w.get('目录', '')}"
                  + (f" · 分支 {w['分支']}" if w.get("分支") else "") + (f" · 端口 {w['端口']}" if w.get("端口") else "")
                  + ("" if w.get("核实", True) else " · 没核实（这台机器看不到）"))
        return 0
    with ledger_rw() as ledger:
        t = find_task(ledger, tid)
        t.setdefault("工作空间", [])
        if "清空" in pos:
            t["工作空间"] = []
            note = "已清空工作空间，回到默认（主工程）。"
        else:
            端 = kv.get("端")
            if 端 not in WS_ENDS:
                fail(f"端只能是：{' / '.join(WS_ENDS)}，你写的是“{kv.get('端')}”。")
            repos = _project_repos(t["项目"])
            if "主工程" in pos:
                repo = kv.get("仓库") or (repos[0] if len(repos) == 1 else None)
                if not repo:
                    fail("主工程要写 仓库=…（这个项目登记了多个仓库，分不出是哪个）。")
                entry = {"端": 端, "类型": "主工程", "名字": Path(repo).name, "目录": repo, "仓库": repo,
                         "分支": _current_branch(repo), "端口": kv.get("端口", ""), "核实": Path(repo).exists()}
            else:
                目录 = kv.get("目录")
                if not 目录:
                    fail("工作树要写 目录=…（或写 主工程）。")
                if not kv.get("分支"):
                    fail("工作树要写 分支=…。")
                exists = Path(目录).exists()
                仓库 = kv.get("仓库")
                if not 仓库:
                    if not exists:
                        fail("这台机器看不到这个目录，自动找不到仓库，必须写 仓库=…。")
                    仓库 = _auto_repo(目录, repos)
                entry = {"端": 端, "类型": "工作树", "名字": kv.get("名字") or Path(目录).name, "目录": 目录,
                         "仓库": 仓库, "分支": kv["分支"], "端口": kv.get("端口", ""), "核实": exists}
            t["工作空间"] = [w for w in t["工作空间"] if w["端"] != 端] + [entry]
            note = f"{端} 记为 " + ("主工程" if entry["类型"] == "主工程" else f"工作树 {entry['名字']}")
            if entry.get("核实") is False:
                note += "（没核实：这台机器看不到这个目录）"
        update_markers(t, tid)
        fid = full_id(t, tid)
    regenerate()
    print(f"{fid} 工作空间：{note}", flush=True)
    return 0


def cmd_limit(args):
    kv, _f, _p = parse_kv(args)
    v = kv.get("工作树") or kv.get("同仓库")
    if v is None:
        fail("用法：task.py limit 工作树=3（同一仓库开着的工作树任务含待合并的上限，1～10；旧写法 同仓库=3 也认）")
    if not re.fullmatch(r"\d+", v) or not (1 <= int(v) <= 10):
        fail(f"工作树上限要填 1～10 的整数，你写的是“{v}”。")
    with ledger_rw() as ledger:
        ledger["工作树上限"] = int(v)
        ledger.pop("同仓库上限", None)        # 旧字段名并过来
    regenerate()
    print(f"同一仓库开着的工作树任务（含待合并）上限改成 {int(v)}。", flush=True)
    return 0


def _version_stage(vdir):
    rd = vdir / "README.md"
    if not rd.exists():
        return ""
    for l in rd.read_text(encoding="utf-8").splitlines()[:15]:
        m = re.match(r"\|\s*状态\s*\|(.*)\|\s*$", l)
        if m:
            txt = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m.group(1)).replace("**", "").strip()
            return re.split(r"[（(·•\s]", txt)[0].strip()
    return ""


def _progress_plan_dirs(proj=None):
    dirs = []
    for p in _registry().get("projects", []):
        if p.get("flow") != "v2" or (proj and p["name"] != proj):
            continue
        ws = ROOT / "projects" / p["name"]
        if not ws.is_dir():
            continue
        base = ws / "开发计划"
        for f in ("待执行", "待检验"):
            if (base / f).is_dir():
                dirs.append(base / f)
        for vdir in sorted(x for x in ws.iterdir() if x.is_dir() and re.match(r"v\d", x.name)):
            if _version_stage(vdir) in ("开发", "开发计划"):
                for f in ("待执行", "待检验"):
                    d = vdir / "04-开发计划" / f
                    if d.is_dir():
                        dirs.append(d)
    return dirs


def cmd_check(args):
    proj = _load("set-status").find_project(args[0]) if args else None
    ledger = read_ledger()
    unlogged, missing_file, no_plan = [], [], []
    for d in _progress_plan_dirs(proj):
        for f in sorted(d.rglob("*.md")):
            head = f.read_text(encoding="utf-8").split("\n")[:25]
            if not any(re.match(r">?\s*任务[：:]", l) for l in head):
                unlogged.append(str(f))
    for tid, t in sorted(ledger.get("任务", {}).items()):
        if t["状态"] in CLOSED or (proj and t["项目"] != proj):
            continue
        fid = full_id(t, tid)
        plans = [t["计划"].get("执行"), t["计划"].get("检测")]
        for rel in plans:
            if rel and not _abs(rel).exists():
                missing_file.append((fid, rel))
        if rank(t["状态"]) >= ORDER.index("等待审核") and not any(plans):
            no_plan.append(fid)
    # “等”的任务号台账里没有；互相等（成环）
    bad_wait, graph = [], {}
    for tid, t in sorted(ledger.get("任务", {}).items()):
        if proj and t["项目"] != proj:
            continue
        fid = full_id(t, tid)
        targets = []
        for w in t.get("等") or []:
            wt = parse_task_id(w.get("任务", ""))
            if not wt or wt not in ledger["任务"]:
                bad_wait.append((fid, w.get("任务", "")))
            else:
                targets.append(wt)
        if targets:
            graph[tid] = targets
    cycles = find_wait_cycles(ledger, graph)
    # 项目代号（2.1）：不是 2～3 个大写字母、或两个项目代号相同
    bad_code, dup_code = [], []
    try:
        seen = {}
        for p in _registry().get("projects", []):
            c = p.get("code")
            if not c:
                continue
            if not re.fullmatch(r"[A-Z]{2,3}", c):
                bad_code.append((p["name"], c))
            seen.setdefault(c, []).append(p["name"])
        dup_code = [(c, names) for c, names in seen.items() if len(names) > 1]
    except Exception:
        pass
    out = []
    if unlogged:
        out.append(f"没登记任务的计划（{len(unlogged)} 份）——让 Claude 补登 `task.py new … 执行计划=<全路径> 旧文件=是`：")
        out += [f"  {p}" for p in unlogged]
    if missing_file:
        out.append(f"计划文件找不到（{len(missing_file)} 处）——`task.py plan <任务号> 执行计划=<新路径>`：")
        out += [f"  {fid}：{rel}" for fid, rel in missing_file]
    if no_plan:
        out.append(f"没登记计划的任务（{len(no_plan)} 个，状态已过规划中）——`task.py plan <任务号> 执行计划=<全路径>`：")
        out += [f"  {fid}" for fid in no_plan]
    if bad_wait:
        out.append(f"“等”的任务号台账里没有（{len(bad_wait)} 处）——`task.py wait <任务号> …` 改成对的：")
        out += [f"  {fid} 等 {name}" for fid, name in bad_wait]
    if cycles:
        out.append(f"互相等、绕成了圈（{len(cycles)} 个）——`task.py wait <任务号> …` 解开：")
        out += [f"  {' → '.join(c)}" for c in cycles]
    if bad_code:
        out.append(f"项目代号格式不对（要 2～3 个大写字母）（{len(bad_code)} 个）——改 workspace-registry.json 的 code：")
        out += [f"  {name}：{c}" for name, c in bad_code]
    if dup_code:
        out.append(f"项目代号重复（{len(dup_code)} 组）——改 workspace-registry.json 的 code：")
        out += [f"  {c}：{'、'.join(names)}" for c, names in dup_code]
    if not out:
        print("没有漏登。" + (f"（项目：{proj}）" if proj else ""))
        return 0
    print("\n".join(out), flush=True)
    return 1


COMMANDS = {"new": cmd_new, "set": cmd_set, "plan": cmd_plan, "wait": cmd_wait, "name": cmd_name, "show": cmd_show,
            "timeout": cmd_timeout, "list": cmd_list, "check": cmd_check, "ws": cmd_ws, "limit": cmd_limit}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        print(__doc__)
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Rejected as e:
        print("没有改。" + str(e))
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
