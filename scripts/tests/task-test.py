#!/usr/bin/env python3
"""task.py / plan-status.py / set-status.py 的测试：都在临时工作台里跑，不碰真的工作台。

覆盖：建任务的必填和简称长度；各阶段用时（等你 / 卡住不算，正在做的算到现在）；超时上限默认值、
timeout 改值和范围；计划文件名或标题不带任务号时拒绝、旧文件=是 放行；流水号递增；T015 / M10-T015
都能找到；状态只能往后；测试任务的待结论自动变结论中；卡住和继续；不通过必须带后续；计划移到 待检验/
后台账路径跟着变；同步模块清单那一行；两个进程同时写台账不丢数据；plan-status 不属于任务的计划行为
不变、属于任务的按表同步、第一个参数写任务号。
"""
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
MODULE_CLIST = """# {proj} {ver} 开发计划

## 模块清单

| 编号 | 模块 | 后端 | 前端 | 自审 | 检验 | 状态 | 分支 | 等谁 | 备注 |
|---|---|---|---|---|---|---|---|---|---|
| M10 | 造型详情 | 待开始 | 待开始 | 未开始 | 未开始 | 草稿 | 见 §0 | 用户 |  |
| M20 | 另一个模块 | 待开始 | 待开始 | 未开始 | 未开始 | 草稿 | 见 §0 | 用户 |  |
"""


def load_task(root):
    os.environ["MAKECODE_ROOT"] = str(root)
    spec = importlib.util.spec_from_file_location(f"task_{root.name}", SCRIPTS / "task.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="task-test-")
        self.root = Path(self.temp.name)
        (self.root / "scripts").mkdir()
        for s in ("task.py", "set-status.py", "plan-status.py", "progress.py", "set-priority.py"):
            (self.root / "scripts" / s).write_bytes((SCRIPTS / s).read_bytes())
        self.pdir = self.root / "projects/演示/v1.0.0/04-开发计划"
        (self.pdir / "模块").mkdir(parents=True)
        for f in ("待执行", "待检验", "已执行"):
            (self.pdir / f).mkdir()
        (self.root / "projects/演示/v1.0.0/README.md").write_text(
            "# 演示 v1.0.0\n| 项 | 值 |\n|---|---|\n| 状态 | 开发 |\n| 创建日期 | 2026-11-01 |\n", encoding="utf-8")
        (self.pdir / "开发计划.md").write_text(MODULE_CLIST.format(proj="演示", ver="v1.0.0"), encoding="utf-8")
        (self.root / "workspace-registry.json").write_text(json.dumps({"projects": [
            {"name": "演示", "aliases": ["demo"], "flow": "v2", "appRepo": None, "backendRepos": [],
             "workspace": str(self.root / "projects/演示")}]}, ensure_ascii=False), encoding="utf-8")
        os.environ["MAKECODE_ROOT"] = str(self.root)

    def tearDown(self):
        os.environ.pop("MAKECODE_ROOT", None)
        self.temp.cleanup()

    def run_cli(self, script, *args):
        env = dict(os.environ, MAKECODE_ROOT=str(self.root))
        return subprocess.run([sys.executable, str(self.root / "scripts" / script), *map(str, args)],
                              capture_output=True, text=True, env=env)

    def task(self, *args):
        return self.run_cli("task.py", *args)

    def ledger(self):
        return json.loads((self.root / "看板" / "任务台账.json").read_text(encoding="utf-8"))

    def clist(self):
        return (self.pdir / "开发计划.md").read_text(encoding="utf-8")

    def make_plan(self, folder, name, title):
        p = self.pdir / folder / name
        p.write_text(f"# {title}\n\n状态：**待执行**\n\n正文。\n", encoding="utf-8")
        return p


class NewTest(Base):
    def test_required_fields_rejected(self):
        r = self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线")
        self.assertEqual(r.returncode, 1)
        self.assertIn("来源", r.stdout)

    def test_short_name_length(self):
        for short in ("短", "一二三", "这个简称一共十一个字啊好长"):
            r = self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", f"简称={short}", "来源=x")
            self.assertEqual(r.returncode, 1, short)
            self.assertIn("简称", r.stdout)

    def test_create_and_defaults_and_serial(self):
        r = self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线", "来源=用户要求")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("M10-T001", r.stdout)
        self.assertIn("Claude Code", r.stdout)
        r2 = self.task("new", "项目=demo", "版本=v1.0.0", "模块=M20", "类型=测试", "简称=联调一下子", "来源=x")
        self.assertIn("M20-T002", r2.stdout)
        led = self.ledger()
        self.assertEqual(led["下一个流水号"], 3)
        self.assertEqual(led["任务"]["T002"]["执行方"], "Codex")
        self.assertEqual(led["任务"]["T002"]["检测方"], "Claude")

    def test_module_row_sync(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线",
                  "来源=x", "状态=执行中")
        self.assertRegex(self.clist(), r"\|\s*M10\s*\|[^\n]*执行中")

    def test_test_task_does_not_touch_module_row(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=测试", "简称=联调一下子",
                  "来源=x", "状态=待检测")
        self.assertRegex(self.clist(), r"\|\s*M10\s*\|.*草稿")


class PlanTest(Base):
    def test_plan_name_and_title_required(self):
        bad = self.make_plan("待执行", "联调-M10.md", "联调 M10")
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线", "来源=x")
        r = self.task("plan", "M10-T001", f"执行计划={bad}")
        self.assertEqual(r.returncode, 1)
        self.assertIn("任务号", r.stdout)
        r2 = self.task("plan", "M10-T001", f"执行计划={bad}", "旧文件=是")
        self.assertEqual(r2.returncode, 0, r2.stdout)
        self.assertIn("任务：", bad.read_text(encoding="utf-8"))

    def test_plan_good_name(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线", "来源=x")
        good = self.make_plan("待执行", "M10-T001-造型详情.md", "M10-T001 造型详情离线")
        r = self.task("plan", "M10-T001", f"执行计划={good}")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.ledger()["任务"]["T001"]["计划"]["执行"],
                         "projects/演示/v1.0.0/04-开发计划/待执行/M10-T001-造型详情.md")


class LifecycleTest(Base):
    def new(self, **kw):
        args = [f"{k}={v}" for k, v in {"项目": "demo", "版本": "v1.0.0", "模块": "M10",
                                        "类型": "开发", "简称": "造型详情离线", "来源": "x"}.items()]
        args = [a for a in args if a.split("=")[0] not in kw]
        args += [f"{k}={v}" for k, v in kw.items()]
        return self.task("new", *args)

    def test_id_both_forms(self):
        self.new()
        self.assertEqual(self.task("set", "T001", "执行中").returncode, 0)
        self.assertEqual(self.task("set", "M10-T001", "待检测").returncode, 0)

    def test_forward_only(self):
        self.new(状态="执行中")
        r = self.task("set", "T001", "规划中")
        self.assertEqual(r.returncode, 1)
        self.assertIn("往后", r.stdout)
        self.assertEqual(self.task("set", "T001", "规划中", "--强制").returncode, 0)
        self.assertEqual(self.ledger()["任务"]["T001"]["状态"], "规划中")

    def test_test_task_skips_wait_conclusion(self):
        self.new(类型="测试", 状态="检测中")
        r = self.task("set", "T001", "待结论")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.ledger()["任务"]["T001"]["状态"], "结论中")
        self.assertIn("跳过", r.stdout)

    def test_block_and_continue(self):
        self.new(状态="执行中")
        r = self.task("set", "T001", "卡住", "要你决定：能不能重启后端")
        self.assertEqual(r.returncode, 0, r.stdout)
        led = self.ledger()["任务"]["T001"]
        self.assertEqual(led["状态"], "卡住")
        self.assertEqual(led["卡住前"], "执行中")
        self.assertRegex(self.clist(), r"\|\s*M10\s*\|.*阻塞")
        self.assertEqual(self.task("set", "T001", "继续").returncode, 0)
        self.assertEqual(self.ledger()["任务"]["T001"]["状态"], "执行中")

    def test_fail_needs_existing_followup(self):
        self.new(状态="等你确认")
        r = self.task("set", "T001", "不通过", "--后续", "M10-T999")
        self.assertEqual(r.returncode, 1)
        self.new(模块="M20", 简称="后续任务名", 状态="规划中")   # T002
        r2 = self.task("set", "T001", "不通过", "--后续", "T002")
        self.assertEqual(r2.returncode, 0, r2.stdout)
        self.assertEqual(self.ledger()["任务"]["T001"]["后续"], "M20-T002")

    def test_plan_moves_to_review_and_path_tracks(self):
        self.new()
        good = self.make_plan("待执行", "M10-T001-造型.md", "M10-T001 造型详情离线")
        self.task("plan", "M10-T001", f"执行计划={good}")
        self.task("set", "T001", "执行中")
        r = self.task("set", "T001", "待检测")
        self.assertEqual(r.returncode, 0, r.stdout)
        rel = self.ledger()["任务"]["T001"]["计划"]["执行"]
        self.assertIn("待检验", rel)
        self.assertTrue((self.root / rel).exists())
        self.assertFalse((self.pdir / "待执行/M10-T001-造型.md").exists())


class TimeoutAndTiming(Base):
    def test_phase_times(self):
        mod = load_task(self.root)
        tz = mod._la()

        def stamp(mins):
            base = datetime(2026, 11, 26, 10, 0, tzinfo=tz)
            return (base + timedelta(minutes=mins)).strftime("%Y-%m-%d %H:%M")
        t = {"检测方": "Codex", "历史": [
            {"时间": stamp(0), "状态": "执行中", "谁": "x", "说明": ""},      # 执行 10 分钟
            {"时间": stamp(10), "状态": "待检测", "谁": "x", "说明": ""},     # 等你转交，不算
            {"时间": stamp(40), "状态": "检测中", "谁": "x", "说明": ""},     # 检测，到 now=50 → 10 分钟
        ]}
        now = datetime(2026, 11, 26, 10, 50, tzinfo=tz)
        times = mod.phase_times(t, now)
        self.assertEqual(round(times["执行"] / 60), 10)
        self.assertEqual(round(times["检测"] / 60), 10)
        self.assertEqual(times["规划"], 0)

    def test_block_time_not_counted(self):
        mod = load_task(self.root)
        tz = mod._la()

        def stamp(mins):
            return (datetime(2026, 11, 26, 10, 0, tzinfo=tz) + timedelta(minutes=mins)).strftime("%Y-%m-%d %H:%M")
        t = {"检测方": "Codex", "历史": [
            {"时间": stamp(0), "状态": "执行中"},
            {"时间": stamp(5), "状态": "卡住"},
            {"时间": stamp(25), "状态": "执行中"},
        ]}
        now = datetime(2026, 11, 26, 10, 30, tzinfo=tz)
        times = mod.phase_times(t, now)
        self.assertEqual(round(times["执行"] / 60), 10)   # 5 + 5，卡住的 20 分钟不算

    def test_timeout_defaults_and_change_and_range(self):
        mod = load_task(self.root)
        self.assertEqual(mod.timeout_limits({"超时分钟": {}}), mod.DEFAULT_TIMEOUT)
        self.assertEqual(self.task("timeout", "执行中=90").returncode, 0)
        self.assertEqual(self.ledger()["超时分钟"]["执行中"], 90)
        self.assertEqual(self.task("timeout", "执行中=3").returncode, 1)
        self.assertEqual(self.task("timeout", "执行中=5000").returncode, 1)
        self.assertEqual(self.task("timeout", "乱写=10").returncode, 1)


class ConcurrencyTest(Base):
    def test_two_writers(self):
        env = dict(os.environ, MAKECODE_ROOT=str(self.root))
        args1 = ["项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=第一个任务", "来源=a"]
        args2 = ["项目=demo", "版本=v1.0.0", "模块=M20", "类型=开发", "简称=第二个任务", "来源=b"]
        p1 = subprocess.Popen([sys.executable, str(self.root / "scripts/task.py"), "new", *args1], env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        p2 = subprocess.Popen([sys.executable, str(self.root / "scripts/task.py"), "new", *args2], env=env,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        p1.wait()
        p2.wait()
        led = self.ledger()
        self.assertEqual(len(led["任务"]), 2)
        self.assertEqual(led["下一个流水号"], 3)
        self.assertEqual({t["简称"] for t in led["任务"].values()}, {"第一个任务", "第二个任务"})


class PlanStatusTest(Base):
    def test_standalone_plan_unchanged(self):
        p = self.make_plan("待执行", "联调随便.md", "联调随便")
        r = self.run_cli("plan-status.py", str(p), "执行中")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("执行中", p.read_text(encoding="utf-8"))
        self.assertFalse((self.root / "看板" / "任务台账.json").exists())

    def test_plan_of_task_syncs_status(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线", "来源=x")
        good = self.make_plan("待执行", "M10-T001-造型.md", "M10-T001 造型详情离线")
        self.task("plan", "M10-T001", f"执行计划={good}")
        r = self.run_cli("plan-status.py", str(good), "已完成")
        self.assertEqual(r.returncode, 0, r.stdout)
        led = self.ledger()["任务"]["T001"]
        self.assertEqual(led["状态"], "待检测")
        self.assertIn("待检验", led["计划"]["执行"])

    def test_plan_status_first_arg_task_number(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线", "来源=x")
        good = self.make_plan("待执行", "M10-T001-造型.md", "M10-T001 造型详情离线")
        self.task("plan", "M10-T001", f"执行计划={good}")
        r = self.run_cli("plan-status.py", "T001", "执行中")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.ledger()["任务"]["T001"]["状态"], "执行中")


class PriorityTest(Base):
    def test_urgent_module_sorts_first(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=第一个任务", "来源=a", "状态=等你确认")
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M20", "类型=开发", "简称=第二个任务", "来源=b", "状态=等你确认")
        self.assertEqual(self.run_cli("set-priority.py", "demo", "v1.0.0", "M20", "紧急").returncode, 0)
        self.run_cli("progress.py")
        md = (self.root / "看板" / "进行中.md").read_text(encoding="utf-8")
        self.assertLess(md.index("M20-T002"), md.index("M10-T001"))   # 紧急的 M20 排在前面


class SetStatusHeaderTest(Base):
    def test_locates_row_with_extra_short_name_column(self):
        # 模块清单多一个“简称”栏时，set-status 仍按表头定位，不受影响（证明不用改代码）
        extra = """# 演示 v1.0.0 开发计划

## 模块清单

| 编号 | 简称 | 模块 | 后端 | 前端 | 自审 | 检验 | 状态 | 分支 | 等谁 | 备注 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| M10 | 造型详情离线 | 造型详情 | 待开始 | 待开始 | 未开始 | 未开始 | 草稿 | 见 §0 | 用户 |  |
"""
        (self.pdir / "开发计划.md").write_text(extra, encoding="utf-8")
        r = self.run_cli("set-status.py", "demo", "v1.0.0", "M10", "状态=执行中")
        self.assertEqual(r.returncode, 0, r.stdout)
        row = next(l for l in self.clist().splitlines() if l.startswith("| M10 "))
        self.assertIn("执行中", row)
        self.assertIn("造型详情离线", row)          # 简称那一栏没被动



class SetStatusClosesTaskTest(Base):
    def test_module_pass_closes_confirm_task(self):
        # 用 set-status 把模块改成通过：这个模块“等你确认”的任务跟着关；别的模块的任务不动
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=修复", "简称=联调后改进", "来源=a", "状态=等你确认")
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M20", "类型=开发", "简称=另一件事情", "来源=b", "状态=执行中")
        r = self.run_cli("set-status.py", "demo", "v1.0.0", "M10", "状态=通过")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        led = self.ledger()["任务"]
        self.assertEqual(led["T001"]["状态"], "通过")
        self.assertEqual(led["T001"]["历史"][-1]["说明"], "模块清单改成通过（set-status.py），任务跟着关闭")
        self.assertEqual(led["T002"]["状态"], "执行中")            # 别的模块的任务不动
        self.assertIn("M10-T001 等你确认 → 通过", r.stdout)
        row = next(l for l in self.clist().splitlines() if l.startswith("| M10 "))
        self.assertIn("通过", row)

    def test_task_pass_does_not_loop(self):
        # task.py 改成通过时会调 set-status 改模块行，但不会反过来再关一次任务
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线", "来源=a", "状态=等你确认")
        r = self.task("set", "T001", "通过")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        hist = self.ledger()["任务"]["T001"]["历史"]
        self.assertEqual([h["状态"] for h in hist].count("通过"), 1)

def load_mod(name, root):
    os.environ["MAKECODE_ROOT"] = str(root)
    spec = importlib.util.spec_from_file_location(f"{name.replace('-', '_')}_{root.name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class CheckTest(Base):
    def test_three_classes(self):
        # 没有问题
        self.assertEqual(self.task("check").returncode, 0)
        # 没登记任务的计划
        self.make_plan("待执行", "联调随便.md", "联调随便")
        r = self.task("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("没登记任务的计划", r.stdout)
        # 过了规划却没计划
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线", "来源=x", "状态=待执行")
        self.assertIn("没登记计划的任务", self.task("check").stdout)


class WsTest(Base):
    def new(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线", "来源=x")
        good = self.make_plan("待执行", "M10-T001-造型.md", "M10-T001 造型详情离线")
        self.task("plan", "M10-T001", f"执行计划={good}")
        return good

    def test_worktree_mainline_clear_replace(self):
        good = self.new()
        wt = self.root / "wt"
        wt.mkdir()
        r = self.task("ws", "M10-T001", "端=后端", f"目录={wt}", "分支=feature/x", "端口=8081", "仓库=" + str(self.root))
        self.assertEqual(r.returncode, 0, r.stdout)
        ws = self.ledger()["任务"]["T001"]["工作空间"]
        self.assertEqual(ws[0]["类型"], "工作树")
        self.assertIn("工作空间：后端 工作树 wt", good.read_text(encoding="utf-8"))   # marker 带上工作空间
        # 替换同一端
        self.task("ws", "M10-T001", "端=后端", "主工程", "仓库=" + str(self.root))
        ws = self.ledger()["任务"]["T001"]["工作空间"]
        self.assertEqual(len(ws), 1)
        self.assertEqual(ws[0]["类型"], "主工程")
        # 清空
        self.task("ws", "M10-T001", "清空")
        self.assertEqual(self.ledger()["任务"]["T001"]["工作空间"], [])

    def test_invisible_dir_needs_repo(self):
        self.new()
        gone = self.root / "nope"
        r = self.task("ws", "M10-T001", "端=后端", f"目录={gone}", "分支=feature/x")
        self.assertEqual(r.returncode, 1)
        self.assertIn("仓库", r.stdout)
        r2 = self.task("ws", "M10-T001", "端=后端", f"目录={gone}", "分支=feature/x", "仓库=" + str(self.root))
        self.assertEqual(r2.returncode, 0, r2.stdout)
        self.assertFalse(self.ledger()["任务"]["T001"]["工作空间"][0]["核实"])

    def test_limit_range(self):
        self.assertEqual(self.task("limit", "工作树=4").returncode, 0)
        self.assertEqual(self.ledger()["工作树上限"], 4)
        self.assertEqual(self.task("limit", "同仓库=5").returncode, 0)        # 旧写法也认，并进新字段
        self.assertEqual(self.ledger()["工作树上限"], 5)
        self.assertNotIn("同仓库上限", self.ledger())
        self.assertEqual(self.task("limit", "工作树=0").returncode, 1)
        self.assertEqual(self.task("limit", "工作树=11").returncode, 1)


class BoardTest(Base):
    def test_conflict_and_overlimit(self):
        for mod, name in (("M10", "第一个任务"), ("M20", "第二个任务")):
            self.task("new", "项目=demo", "版本=v1.0.0", f"模块={mod}", "类型=开发", f"简称={name}", "来源=x", "状态=执行中")
        wt = self.root / "shared"
        for tid in ("M10-T001", "M20-T002"):
            self.task("ws", tid, "端=后端", f"目录={wt}", "分支=feature/x", "仓库=" + str(self.root))
        prog = load_mod("progress", self.root)
        data = prog.collect()
        extras = prog.board_extras(prog.load_ledger(), data)
        self.assertEqual(extras["conflict_tids"], {"M10-T001", "M20-T002"})
        # 上限设 1 → 超限
        self.task("limit", "同仓库=1")
        prog = load_mod("progress", self.root)
        extras = prog.board_extras(prog.load_ledger(), prog.collect())
        self.assertTrue(extras["overlimit_lines"])


class MergeTest(Base):
    def git(self, *args, cwd):
        return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True,
                              env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                                       GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))

    def test_three_results(self):
        repo = self.root / "gitrepo"
        repo.mkdir()
        self.git("init", "-b", "main", cwd=repo)
        (repo / "a.txt").write_text("1")
        self.git("add", "-A", cwd=repo)
        self.git("commit", "-m", "init", cwd=repo)
        wt = self.root / "wt"
        self.git("worktree", "add", "-b", "feature", str(wt), cwd=repo)
        (wt / "b.txt").write_text("2")
        self.git("add", "-A", cwd=wt)
        self.git("commit", "-m", "feat", cwd=wt)
        prog = load_mod("progress", self.root)
        prog.load_cache()
        self.assertEqual(prog.merge_status(str(repo), "feature")[0], "pending")
        prog._CACHE.clear()
        self.assertEqual(prog.merge_status(str(self.root / "nope"), "feature")[0], "unknown")
        self.git("merge", "feature", cwd=repo)      # 合并后
        prog._CACHE.clear()
        self.assertEqual(prog.merge_status(str(repo), "feature")[0], "merged")


class PlanWhoTest(Base):
    def test_waiting_plan_line_ok_for_claudecode(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线",
                  "来源=x", "执行方=ClaudeCode", "状态=等待审核")
        good = self.make_plan("待执行", "M10-T001-造型.md", "M10-T001 造型详情离线")
        self.task("plan", "M10-T001", f"执行计划={good}")
        self.assertEqual(self.task("set", "T001", "待执行").returncode, 0)
        self.assertIn("待执行", good.read_text(encoding="utf-8"))


CLIST_NO_REMARK = """# {proj} {ver} 开发计划

## 模块清单

| 编号 | 模块 | 后端 | 前端 | 自审 | 检验 | 状态 | 分支 | 等谁 |
|---|---|---|---|---|---|---|---|---|
| M10 | 造型详情 | 待开始 | 待开始 | 未开始 | 未开始 | 草稿 | 见 §0 | 用户 |
"""


class BlockModuleSyncTest(Base):
    """卡住 / 继续 时同步模块清单：有备注栏写备注、继续清空；没备注栏只改状态。"""
    def new(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发",
                  "简称=造型详情离线", "来源=x", "状态=执行中")

    def row(self):
        return next(l for l in self.clist().splitlines() if l.startswith("| M10 "))

    def test_with_remark_column(self):
        self.new()
        r = self.task("set", "T001", "卡住", "要你决定：等后端起来")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("阻塞", self.row())
        self.assertIn("等后端起来", self.row())        # 备注写进去了
        self.assertNotIn("要你决定", self.row())        # 前缀去掉了
        self.assertEqual(self.ledger()["任务"]["T001"]["卡住前模块状态"], "执行中")
        self.assertEqual(self.task("set", "T001", "继续").returncode, 0)
        self.assertIn("执行中", self.row())
        self.assertNotIn("阻塞", self.row())
        cells = [c.strip() for c in self.row().strip().strip("|").split("|")]
        self.assertEqual(cells[-1], "")                 # 备注清空
        self.assertNotIn("卡住前模块状态", self.ledger()["任务"]["T001"])

    def test_without_remark_column(self):
        (self.pdir / "开发计划.md").write_text(CLIST_NO_REMARK.format(proj="演示", ver="v1.0.0"), encoding="utf-8")
        self.new()
        r = self.task("set", "T001", "卡住", "要你决定：测试")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("备注栏", r.stdout)               # 提示只改了状态
        self.assertIn("阻塞", self.row())
        self.assertEqual(self.ledger()["任务"]["T001"]["卡住前模块状态"], "执行中")
        self.assertEqual(self.task("set", "T001", "继续").returncode, 0)
        self.assertIn("执行中", self.row())
        self.assertNotIn("阻塞", self.row())


class DecidePrefixTest(Base):
    def test_sentence_shows_prefix_once(self):
        prog = load_mod("progress", self.root)
        for reason in ("要你决定：测试一下", "要你决定:测试一下", "测试一下"):
            s = prog.task_sentence("M10-T001", "卡住", "Claude Code", "Codex", reason, "")
            self.assertEqual(s.count("要你决定"), 1, reason)
            self.assertTrue(s.endswith("测试一下"), s)

    def test_show_dedup(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发",
                  "简称=造型详情离线", "来源=x", "状态=执行中")
        self.task("set", "T001", "卡住", "要你决定：要不要重启")
        out = self.task("show", "T001").stdout
        self.assertEqual(out.count("要你决定"), 1, out)
        self.assertIn("要不要重启", out)


class ElapsedDisplayTest(Base):
    @staticmethod
    def _stamp(tz, mins):
        return (datetime(2026, 11, 26, 10, 0, tzinfo=tz) + timedelta(minutes=mins)).strftime("%Y-%m-%d %H:%M")

    def test_exec_time_frozen_after_wait_check(self):
        task = load_task(self.root)
        prog = load_mod("progress", self.root)
        tz = task._la()
        t = {"检测方": "Codex", "执行方": "ClaudeCode", "状态": "待检测", "历史": [
            {"时间": self._stamp(tz, 0), "状态": "执行中"},
            {"时间": self._stamp(tz, 14), "状态": "待检测"},
        ]}
        lines = set()
        for extra in (16, 60):                       # 过了 2 分钟、又过了 44 分钟，执行用时都不变
            now = datetime(2026, 11, 26, 10, 0, tzinfo=tz) + timedelta(minutes=extra)
            line = prog.elapsed_line(task.phase_times(t, now), "待检测")
            self.assertIn("执行用时 14 分钟", line)
            self.assertNotIn("检测用时", line)        # 还没检测
            lines.add(line)
        self.assertEqual(len(lines), 1)              # 两次完全一样

    def test_both_times_after_wait_conclusion(self):
        task = load_task(self.root)
        prog = load_mod("progress", self.root)
        tz = task._la()
        t = {"检测方": "Codex", "执行方": "ClaudeCode", "状态": "待结论", "历史": [
            {"时间": self._stamp(tz, 0), "状态": "执行中"},
            {"时间": self._stamp(tz, 14), "状态": "待检测"},
            {"时间": self._stamp(tz, 30), "状态": "检测中"},
            {"时间": self._stamp(tz, 39), "状态": "待结论"},
        ]}
        now = datetime(2026, 11, 26, 11, 0, tzinfo=tz)
        line = prog.elapsed_line(task.phase_times(t, now), "待结论")
        self.assertIn("执行用时 14 分钟", line)
        self.assertIn("检测用时 9 分钟", line)

    def test_result_label_card(self):
        prog = load_mod("progress", self.root)
        v = {"状态": "待检测", "ex": "Claude Code", "ck": "Codex", "开始": "11-26 10:14",
             "times": {"规划": 0, "执行": 14 * 60, "检测": 0, "结论": 0}}
        s = prog.result_label(v)
        self.assertIn("Claude Code", s)
        self.assertIn("11-26 10:14 完成", s)
        self.assertIn("执行用时 14 分钟", s)
        self.assertEqual(prog.result_label({**v, "状态": "待执行"}), "")   # 没到结算阶段


class RepoDirTest(Base):
    def git(self, *args, cwd):
        return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True,
                              env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                                       GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))

    def make_repo(self):
        repo = self.root / "gitrepo"
        repo.mkdir()
        self.git("init", "-b", "main", cwd=repo)
        (repo / "a.txt").write_text("1")
        self.git("add", "-A", cwd=repo)
        self.git("commit", "-m", "init", cwd=repo)
        return repo

    def test_subfolder_recognized(self):
        prog = load_mod("progress", self.root)
        repo = self.make_repo()
        sub = repo / "svc"
        sub.mkdir()
        (sub / "x.txt").write_text("1")
        self.git("add", "-A", cwd=repo)
        self.git("commit", "-m", "svc", cwd=repo)
        self.assertEqual(prog.repo_dir(str(sub)), sub)          # 子文件夹也认，返回子文件夹本身
        self.assertIsNone(prog.repo_dir(str(self.root / "nope")))   # 仓库外、看不到 → None

    def test_commits_scoped_to_subfolder(self):
        prog = load_mod("progress", self.root)
        repo = self.make_repo()
        svc, other = repo / "svc", repo / "other"
        svc.mkdir()
        other.mkdir()
        (svc / "b.txt").write_text("1")
        self.git("add", "-A", cwd=repo)
        self.git("commit", "-m", "M10 后端改了", cwd=repo)
        (other / "c.txt").write_text("2")
        self.git("add", "-A", cwd=repo)
        self.git("commit", "-m", "M20 别的文件夹", cwd=repo)
        prog.load_cache()
        proj = {"name": "演示", "appRepo": None, "backendRepos": [str(svc)], "aliases": []}
        latest, missing = prog.module_commits(proj, "v1.0.0", "")
        self.assertIn("M10", latest)            # 子文件夹里的提交算
        self.assertNotIn("M20", latest)         # 子文件夹以外的不算
        self.assertEqual(missing, [])

    def test_unreadable_not_cached(self):
        prog = load_mod("progress", self.root)
        prog.load_cache()
        proj = {"name": "演示", "appRepo": str(self.root / "nope"), "backendRepos": [], "aliases": []}
        _latest, missing = prog.module_commits(proj, "v1.0.0", "")
        self.assertTrue(missing)
        self.assertNotIn("演示|v1.0.0", prog._CACHE)    # 看不到路径不写缓存


class ColumnOrderTest(Base):
    def test_zai_na_zuo_after_module(self):
        prog = load_mod("progress", self.root)
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=甲任务名", "来源=x", "状态=执行中")
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M20", "类型=开发", "简称=乙任务名", "来源=x", "状态=等待审核")
        data = prog.collect()
        md = prog.to_md(data)
        self.assertIn("| 任务 | 模块 · 任务 | 在哪做 | 类型 | 阶段 · 状态 | 在做什么", md)
        self.assertIn("| 任务 | 模块 · 任务 | 在哪做 | 类型 | 阶段 · 状态 | 要你做什么", md)
        # v1.1.0：表格搬到 board.js，数据在 data.js；每条任务都带出“在哪做”，列顺序由 board.js 排
        board = prog.build_board(data)
        self.assertTrue(all("在哪做" in x for x in board["正在进行"]))
        self.assertIn("M10-T001", [x.get("任务") for x in board["正在进行"]])


class WorktreeLimitTest(Base):
    def git(self, *args, cwd):
        return subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True,
                              env=dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t",
                                       GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t"))

    @staticmethod
    def _task(mod, status, ws):
        return {"模块": mod, "项目": "演示", "版本": "v1.0.0", "状态": status, "类型": "开发", "简称": mod + "活",
                "执行方": "ClaudeCode", "检测方": "Codex", "历史": [], "工作空间": ws}

    def test_only_worktree_tasks_with_pending(self):
        prog = load_mod("progress", self.root)
        repo = self.root / "repo"
        repo.mkdir()
        self.git("init", "-b", "main", cwd=repo)
        (repo / "a.txt").write_text("1")
        self.git("add", "-A", cwd=repo)
        self.git("commit", "-m", "init", cwd=repo)
        wt = self.root / "wt"
        self.git("worktree", "add", "-b", "feature", str(wt), cwd=repo)
        (wt / "b.txt").write_text("2")
        self.git("add", "-A", cwd=wt)
        self.git("commit", "-m", "feat", cwd=wt)
        prog.load_cache()
        wtws = [{"端": "后端", "类型": "工作树", "名字": "wt", "目录": str(wt), "仓库": str(repo), "分支": "feature"}]
        mainws = [{"端": "后端", "类型": "主工程", "名字": "repo", "目录": str(repo), "仓库": str(repo), "分支": "main"}]
        ledger = {"工作树上限": 2, "模块": {}, "任务": {
            "T001": self._task("M10", "执行中", wtws),
            "T002": self._task("M20", "执行中", wtws),
            "T003": self._task("M30", "执行中", mainws),     # 只在主工程，不算
            "T004": self._task("M40", "通过", wtws),          # 已关闭、feature 没合并 → 待合并，算
        }}
        data = [{"项目": "演示", "版本": "v1.0.0", "模块": []}]
        extras = prog.board_extras(ledger, data)
        line = "；".join(extras["overlimit_lines"])
        self.assertIn("3 个工作树任务（含待合并 1 个）", line)
        self.assertNotIn("M30", line)            # 主工程任务不算
        self.assertIn("M40-T004", line)          # 已关闭待合并算

    def test_old_field_name_read(self):
        prog = load_mod("progress", self.root)
        wa = [{"端": "后端", "类型": "工作树", "名字": "a", "目录": str(self.root / "a"), "仓库": str(self.root / "repoX"), "分支": "f"}]
        ledger = {"同仓库上限": 1, "模块": {}, "任务": {         # 只有旧字段名
            "T001": self._task("M10", "执行中", wa),
            "T002": self._task("M20", "执行中", wa),
        }}
        data = [{"项目": "演示", "版本": "v1.0.0", "模块": []}]
        self.assertTrue(prog.board_extras(ledger, data)["overlimit_lines"])   # 旧字段名也读得到


class StuckRowAndSubMinuteTest(Base):
    def test_stuck_reason_in_todo_row(self):
        prog = load_mod("progress", self.root)
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=甲任务名", "来源=x", "状态=执行中")
        self.task("set", "T001", "卡住", "要你决定：等后端起来")
        board = prog.build_board(prog.collect())
        todo = [x for x in board["等你做的事"] if x.get("任务") == "M10-T001"]
        self.assertEqual(len(todo), 1)
        self.assertEqual(todo[0]["状态"], "卡住")
        self.assertEqual(todo[0]["卡住原因"], "等后端起来")   # 前缀“要你决定：”去掉，只留一次

    def test_sub_minute_shown(self):
        prog = load_mod("progress", self.root)
        self.assertIn("执行用时 不到 1 分钟", prog.elapsed_line({"执行": 0, "检测": 0}, "待检测"))
        v = {"状态": "待检测", "ex": "Claude Code", "ck": "Codex", "开始": "11-26 10:14", "times": {"执行": 0, "检测": 0}}
        self.assertIn("执行用时 不到 1 分钟", prog.result_label(v))

    def test_board_js_has_live_timer(self):
        # v1.1.0：秒表、已用时、超时由 board.js 每秒自己算；10 秒重新加载 data.js，不整页重载
        js = (SCRIPTS / "assets" / "board.js").read_text(encoding="utf-8")
        self.assertIn("setInterval(tick, 1000)", js)
        self.assertIn("setInterval(pollData, 10000)", js)
        self.assertIn("超时", js)


class QBase(Base):
    def mk(self, mod="M10", status="待执行", short="某件任务名", ver="v1.0.0", ttype="开发", force=False):
        args = ["new", "项目=demo", f"版本={ver}", f"模块={mod}", f"类型={ttype}",
                f"简称={short}", "来源=x", f"状态={status}"]
        if force:
            args.append("--强制")
        return self.task(*args)

    @staticmethod
    def entry(mod="M10", status="待执行", ttype="开发", short="某件任务名", ex="ClaudeCode", ck="Codex", ver="v1.0.0"):
        return {"模块": mod, "项目": "演示", "版本": ver, "简称": short, "类型": ttype,
                "执行方": ex, "检测方": ck, "状态": status, "卡住前": "", "来源": "x",
                "计划": {"执行": "", "检测": ""}, "工作空间": [], "后续": "",
                "历史": [{"时间": "2026-11-28 10:00", "状态": status, "谁": "x", "说明": ""}]}

    def inject(self, tasks, nextno=None):
        """直接写台账造出几个开着的任务（2.4 兜底规则现在正常流程建不出来，用这个造）。"""
        (self.root / "看板").mkdir(exist_ok=True)
        nxt = nextno or (max((int(k[1:]) for k in tasks), default=0) + 1)
        (self.root / "看板" / "任务台账.json").write_text(json.dumps(
            {"下一个流水号": nxt, "超时分钟": {}, "模块": {}, "任务": tasks},
            ensure_ascii=False, indent=2), encoding="utf-8")

    def prog(self):
        return load_mod("progress", self.root)


class QueueNewBlockTest(QBase):
    """2.4 串行：建任务时前一个没做完就拒绝（没有 --强制 这条路）；只差结论 / 确认的，建新任务时顺手关掉。"""
    def test_blocks_when_not_done(self):
        self.assertEqual(self.mk(status="执行中").returncode, 0)                 # T001 没做完
        r = self.mk(short="第二件事", status="规划中")                           # 被拦
        self.assertEqual(r.returncode, 1)
        self.assertIn("没做完", r.stdout)
        self.assertIn("串行", r.stdout)
        self.assertEqual(len(self.ledger()["任务"]), 1)

    def test_force_also_rejected(self):
        self.mk(status="执行中")                                                # T001 没做完
        r = self.mk(short="第二件事", force=True)                               # --强制 也拒绝
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("没做完", r.stdout)
        self.assertIn("把它关掉", r.stdout)                                     # 提示先关掉前一个
        self.assertEqual(len(self.ledger()["任务"]), 1)

    def test_force_close_then_build(self):
        self.mk(status="执行中")                                                # T001
        self.assertEqual(self.task("set", "T001", "通过", "--强制").returncode, 0)
        r = self.mk(short="第二件事")                                           # 关掉后能建
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_fix_closes_predecessor_as_fail(self):
        self.mk(status="结论中")                                                # T001 只差结论
        r = self.mk(short="修复一下子", ttype="修复")                           # 建修复 → T001 不通过、后续 T002
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("已结束（不通过，后续 M10-T002）", r.stdout)
        led = self.ledger()["任务"]
        self.assertEqual(led["T001"]["状态"], "不通过")
        self.assertEqual(led["T001"]["后续"], "M10-T002")

    def test_dev_closes_predecessor_as_pass(self):
        self.mk(status="等你确认")                                              # T001 只差确认
        r = self.mk(short="接着做下一件")                                       # 建开发 → T001 通过、历史“接着做”
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("已结束（通过，由 M10-T002 接着做）", r.stdout)
        led = self.ledger()["任务"]
        self.assertEqual(led["T001"]["状态"], "通过")
        self.assertEqual(led["T001"]["历史"][-1]["说明"], "由 M10-T002 接着做")

    def test_all_closed_allows(self):
        self.mk(status="通过")                                                  # T001 已关闭
        r = self.mk(short="第二件事")
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_other_version_independent(self):
        self.mk(status="执行中", ver="v1.0.0")
        r = self.mk(short="二版同模块", ver="v2.0.0")
        self.assertEqual(r.returncode, 0, r.stdout)


class QueueSameModuleRuntimeTest(QBase):
    # 排队（同模块 兜底）现在正常流程建不出来，用直接写台账造两个开着的任务来测（计划 §6 ⑦）。
    def test_smaller_running_makes_larger_queue(self):
        self.inject({"T001": self.entry(status="执行中"), "T002": self.entry(status="待执行", short="第二件事")})
        prog = self.prog()
        led = prog.load_ledger()
        self.assertTrue(prog.TASK.is_queued(led, "T002"))
        self.assertFalse(prog.TASK.is_queued(led, "T001"))                      # 执行中不排队

    def test_dequeue_after_smaller_closed(self):
        self.inject({"T001": self.entry(status="执行中"), "T002": self.entry(status="待执行", short="第二件事")})
        self.task("set", "T001", "通过")                                        # 关掉小号
        prog = self.prog()
        self.assertFalse(prog.TASK.is_queued(prog.load_ledger(), "T002"))

    def test_waiting_review_smaller_does_not_queue(self):
        self.inject({"T001": self.entry(status="等待审核"), "T002": self.entry(status="待执行", short="第二件事")})
        prog = self.prog()
        self.assertFalse(prog.TASK.is_queued(prog.load_ledger(), "T002"))       # T001 还在规划阶段，不挡


class QueuePlanningUnaffectedTest(QBase):
    def test_planning_and_review_never_queue(self):
        self.inject({"T001": self.entry(status="执行中"),
                     "T002": self.entry(status="规划中", short="规划任务"),
                     "T003": self.entry(status="等待审核", short="待审任务", mod="M20")})
        prog = self.prog()
        led = prog.load_ledger()
        self.assertFalse(prog.TASK.is_queued(led, "T002"))                      # 只有待执行会排队
        self.assertFalse(prog.TASK.is_queued(led, "T003"))


class WaitExplicitTest(QBase):
    def test_pass_requirement(self):
        self.mk(mod="M20", short="前置任务", status="执行中")                    # T001
        self.mk(mod="M10", short="后置任务", status="待执行")                    # T002
        self.task("wait", "T002", "T001")
        prog = self.prog()
        self.assertTrue(prog.TASK.is_queued(prog.load_ledger(), "T002"))
        self.task("set", "T001", "待检测")                                      # 做完但没通过
        self.assertTrue(prog.TASK.is_queued(prog.load_ledger(), "T002"))
        self.task("set", "T001", "通过")
        self.assertFalse(prog.TASK.is_queued(prog.load_ledger(), "T002"))

    def test_done_requirement(self):
        self.mk(mod="M20", short="前置任务", status="执行中")                    # T001
        self.mk(mod="M10", short="后置任务", status="待执行")                    # T002
        self.task("wait", "T002", "T001:做完")
        prog = self.prog()
        self.assertTrue(prog.TASK.is_queued(prog.load_ledger(), "T002"))
        self.task("set", "T001", "待检测")                                      # 做完即满足
        self.assertFalse(prog.TASK.is_queued(prog.load_ledger(), "T002"))

    def test_wait_clear(self):
        self.mk(mod="M20", short="前置任务", status="执行中")
        self.mk(mod="M10", short="后置任务", status="待执行")
        self.task("wait", "T002", "T001")
        self.task("wait", "T002", "清空")
        self.assertNotIn("等", self.ledger()["任务"]["T002"])


class WaitFollowupTest(QBase):
    def test_follows_to_followup(self):
        self.mk(mod="M20", short="前置任务", status="等你确认")                  # T001
        self.mk(mod="M10", short="后置任务", status="待执行")                    # T002
        self.mk(mod="M30", short="后续修复", status="待执行")                    # T003
        self.task("wait", "T002", "T001")
        self.task("set", "T001", "不通过", "--后续", "T003")
        prog = self.prog()
        reasons = prog.TASK.wait_reasons(prog.load_ledger(), "T002")
        self.assertEqual(reasons[0]["tid"], "T003")                             # 顺到后续
        self.assertIn("M30-T003", reasons[0]["任务"])
        self.task("set", "T003", "通过")
        self.assertFalse(prog.TASK.is_queued(prog.load_ledger(), "T002"))


class SetExecBlockTest(QBase):
    def test_set_in_progress_blocked_and_force(self):
        self.inject({"T001": self.entry(status="执行中"),
                     "T002": self.entry(status="待执行", short="第二件事")})     # T002 排队
        r = self.task("set", "T002", "执行中")
        self.assertEqual(r.returncode, 1)
        self.assertIn("还在排队", r.stdout)
        self.assertIn("--强制", r.stdout)
        self.assertEqual(self.ledger()["任务"]["T002"]["状态"], "待执行")
        r2 = self.task("set", "T002", "执行中", "--强制")
        self.assertEqual(r2.returncode, 0, r2.stdout)
        self.assertEqual(self.ledger()["任务"]["T002"]["状态"], "执行中")


class QueueBoardTest(QBase):
    def test_queued_not_in_todo_not_counted_not_recommended(self):
        self.inject({"T001": self.entry(status="执行中", short="小号任务"),
                     "T002": self.entry(status="待执行", short="大号任务")})     # T002 排队
        prog = self.prog()
        data = prog.collect()
        now, todo, extras = prog.now_and_todo(data)
        self.assertIn("M10-T002", [v["任务"] for v in extras["queue"]])
        self.assertNotIn("M10-T002", [v.get("任务") for v in todo])
        s = prog.summarize(now, todo, extras, data)
        rec = s["推荐"]
        self.assertTrue(rec is None or rec.get("任务") != "M10-T002")
        md = prog.to_md(data)
        board = prog.build_board(data)
        self.assertIn("排队中", md)
        self.assertIn("M10-T002", [x.get("任务") for x in board["排队中"]])      # 排队任务单独列在 data.js
        self.assertIn("T002 排队", md)                                          # 模块清单当前任务带“排队”


class CodeDisplayTest(Base):
    """2.1 项目代号：full_id / mod_display 的显示写法、三种写法都找得到、计划名新老都认、check 查代号。"""
    def with_code(self, code="KB"):
        reg = json.loads((self.root / "workspace-registry.json").read_text(encoding="utf-8"))
        reg["projects"][0]["code"] = code
        (self.root / "workspace-registry.json").write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")

    def test_full_id_with_and_without_code(self):
        task = load_task(self.root)
        self.assertEqual(task.mod_display("演示", "M01"), "M01")                 # 没代号照旧
        self.assertEqual(task.full_id({"项目": "演示", "模块": "M01"}, "T041"), "M01-T041")
        self.with_code("LX")
        t2 = load_task(self.root)                                               # 重新加载读到新代号
        self.assertEqual(t2.mod_display("演示", "M01"), "LX01")
        self.assertEqual(t2.mod_display("演示", "L06"), "LX06")                  # L06 → LX06
        self.assertEqual(t2.mod_display("演示", "M00"), "LX00")
        self.assertEqual(t2.full_id({"项目": "演示", "模块": "M01"}, "T041"), "LX01-T041")

    def test_show_three_writings_same_task(self):
        self.with_code("KB")
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=代号显示测试", "来源=x")
        for arg in ("T001", "M10-T001", "KB10-T001"):
            out = self.task("show", arg).stdout
            self.assertIn("KB10-T001", out, arg)

    def test_plan_name_old_or_new_both_pass(self):
        self.with_code("KB")
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=代号显示测试", "来源=x")
        newf = self.make_plan("待执行", "KB10-T001-x.md", "KB10-T001 代号显示测试")
        self.assertEqual(self.task("plan", "T001", f"执行计划={newf}").returncode, 0)
        oldf = self.make_plan("待执行", "M10-T001-y.md", "M10-T001 代号显示测试")
        self.assertEqual(self.task("plan", "T001", f"检测计划={oldf}").returncode, 0)   # 老写法也认

    def test_check_code_format_and_dup(self):
        reg = json.loads((self.root / "workspace-registry.json").read_text(encoding="utf-8"))
        reg["projects"][0]["code"] = "AB"
        reg["projects"].append({"name": "别的", "aliases": [], "flow": "v2", "code": "AB",
                                "workspace": str(self.root / "projects/别的")})
        reg["projects"].append({"name": "歪的", "aliases": [], "flow": "v2", "code": "x1",
                                "workspace": str(self.root / "projects/歪的")})
        (self.root / "workspace-registry.json").write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
        r = self.task("check")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("代号格式不对", r.stdout)
        self.assertIn("代号重复", r.stdout)


class SupersededTest(QBase):
    """2.4 兜底：以前留下的同模块多个任务（直接写台账造出来）——被接手的不上看板，当家通过带着它一起通过。"""
    def test_superseded_excluded_then_follows_pass(self):
        self.inject({"T001": self.entry(status="等你确认", short="甲任务名"),
                     "T002": self.entry(status="等待审核", short="乙任务名")})   # T002 当家（大号）
        prog = self.prog()
        led0 = prog.load_ledger()
        self.assertEqual(prog.TASK.superseded_map(led0).get("T001"), "M10-T002")
        board = prog.build_board(prog.collect())
        todo_ids = [x.get("任务") for x in board["等你做的事"]]
        self.assertNotIn("M10-T001", todo_ids)                                  # 被接手的不在等你做的事
        self.assertIn("M10-T002", todo_ids)                                     # 当家在
        self.assertNotEqual(board.get("推荐uid"), "M10-T001")                    # 也不被推荐
        self.task("set", "T002", "通过")                                        # 当家通过 → 被接手的一起通过
        led = self.ledger()["任务"]
        self.assertEqual(led["T001"]["状态"], "通过")
        self.assertEqual(led["T002"]["状态"], "通过")
        self.assertIn("接手并通过", led["T001"]["历史"][-1]["说明"])

    def test_earlier_ai_task_still_shows(self):
        # 更早的任务 AI 还在做（执行中）→ 不算被接手，照常显示在“正在进行”
        self.inject({"T001": self.entry(status="执行中", short="甲任务名"),
                     "T002": self.entry(status="等你确认", short="乙任务名")})
        prog = self.prog()
        self.assertEqual(prog.TASK.superseded_map(prog.load_ledger()), {})      # 执行中不被接手
        board = prog.build_board(prog.collect())
        self.assertIn("M10-T001", [x.get("任务") for x in board["正在进行"]])
        self.assertIn("M10-T002", [x.get("任务") for x in board["等你做的事"]])

    def test_head_fail_keeps_superseded(self):
        self.inject({"T001": self.entry(status="等你确认", short="甲任务名"),
                     "T002": self.entry(status="等待审核", short="乙任务名"),
                     "T003": self.entry(status="规划中", mod="M20", short="后续修复名")}, nextno=4)
        self.task("set", "T002", "不通过", "--后续", "T003")                     # 当家不通过 → 不动被接手的
        led = self.ledger()["任务"]
        self.assertEqual(led["T002"]["状态"], "不通过")
        self.assertEqual(led["T001"]["状态"], "等你确认")


class RecByProjectTest(QBase):
    """2.2：推荐uid按项目 里每个 uid 的任务确实属于那个项目；只有一个项目时和全局推荐一致。"""
    def test_rec_by_project(self):
        self.mk(mod="M10", status="等你确认", short="甲任务名")
        self.mk(mod="M20", status="待检测", short="乙任务名")
        prog = self.prog()
        board = prog.build_board(prog.collect())
        rbp = board["推荐uid按项目"]
        self.assertIn("演示", rbp)
        bymap = {x["uid"]: x for key in ("等你做的事", "正在进行", "排队中") for x in board[key] if x.get("uid")}
        for proj, uid in rbp.items():
            self.assertEqual(bymap[uid]["项目"], proj)                          # uid 属于那个项目
        self.assertEqual(rbp.get("演示"), board["推荐uid"])                      # 单项目 → 和全局推荐一致


class CheckWaitTest(QBase):
    def test_missing_wait_target(self):
        self.mk(status="待执行")                                                # T001
        self.task("wait", "T001", "T999")
        r = self.task("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("台账里没有", r.stdout)

    def test_cycle_detected(self):
        self.mk(mod="M10", status="待执行")                                     # T001
        self.mk(mod="M20", status="待执行")                                     # T002
        self.task("wait", "T001", "T002")
        self.task("wait", "T002", "T001")
        r = self.task("check")
        self.assertEqual(r.returncode, 1)
        self.assertIn("绕成了圈", r.stdout)


class BoardDataTest(Base):
    """v1.1.0 指挥中心：data.js 合法 JSON；页面 / board.js 里不写死任务号；单项目 data.js 只含该项目。"""
    import re as _re
    TASKID = _re.compile(r"[ML]\d{2}-T\d{3}")   # 形如 M09-T017 的任务号

    def test_data_js_is_valid_json(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线", "来源=x", "状态=执行中")
        self.assertEqual(self.run_cli("progress.py").returncode, 0)
        text = (self.root / "看板" / "进行中.data.js").read_text(encoding="utf-8").strip()
        self.assertTrue(text.startswith("window.BOARD = ") and text.endswith(";"))
        board = json.loads(text[len("window.BOARD = "):-1])
        for k in ("统计", "正在进行", "等你做的事", "模块管理", "项目"):
            self.assertIn(k, board)

    def test_ai_box_carries_project(self):
        # T034 第 4 条：AI 状态卡的每个任务盒子带项目名，board.js 才能按左栏筛选
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=造型详情离线", "来源=x", "状态=执行中")
        prog = load_mod("progress", self.root)
        board = prog.build_board(prog.collect())
        boxes = [t for r in board["AI"] for t in r["任务"]]
        self.assertTrue(boxes)                                   # 确实有在做的任务
        for t in boxes:
            self.assertIn("项目", t)
        self.assertTrue(any(t["项目"] == "演示" for t in boxes))

    def test_no_hardcoded_task_id_in_shell_or_js(self):
        prog = load_mod("progress", self.root)
        self.assertNotRegex(prog.to_html(), self.TASKID)                        # 外壳 html 不写死任务号
        js = (SCRIPTS / "assets" / "board.js").read_text(encoding="utf-8")
        self.assertNotRegex(js, self.TASKID)                                    # board.js 不写死任务号
        self.assertNotRegex(js, r'["\']T0\d\d["\']')                            # 也没有写死 T0xx

    def test_single_project_data_only_that_project(self):
        # 第二个项目
        other = self.root / "projects/别的/v1.0.0/04-开发计划"
        (other / "模块").mkdir(parents=True)
        for f in ("待执行", "待检验", "已执行"):
            (other / f).mkdir()
        (self.root / "projects/别的/v1.0.0/README.md").write_text(
            "# 别的 v1.0.0\n| 项 | 值 |\n|---|---|\n| 状态 | 开发 |\n| 创建日期 | 2026-11-01 |\n", encoding="utf-8")
        (other / "开发计划.md").write_text(MODULE_CLIST.format(proj="别的", ver="v1.0.0"), encoding="utf-8")
        reg = json.loads((self.root / "workspace-registry.json").read_text(encoding="utf-8"))
        reg["projects"].append({"name": "别的", "aliases": ["other"], "flow": "v2", "appRepo": None,
                                "backendRepos": [], "workspace": str(self.root / "projects/别的")})
        (self.root / "workspace-registry.json").write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=甲项目任务", "来源=x", "状态=执行中")
        self.task("new", "项目=other", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=乙项目任务", "来源=x", "状态=执行中")
        self.assertEqual(self.run_cli("progress.py", "演示").returncode, 0)
        board = json.loads(self.read_board("进行中-演示.data.js"))
        projs = [p["项目"] for p in board["项目"]]
        self.assertIn("演示", projs)
        self.assertNotIn("别的", projs)
        allrows = board["正在进行"] + board["等你做的事"]
        self.assertTrue(any(x.get("简称") == "甲项目任务" for x in allrows))
        self.assertFalse(any(x.get("简称") == "乙项目任务" for x in allrows))
        self.assertEqual(board["默认项目"], "演示")

    def read_board(self, name):
        text = (self.root / "看板" / name).read_text(encoding="utf-8").strip()
        return text[len("window.BOARD = "):-1]



class BoardDirTest(Base):
    """M02-T033：台账和进度页都在 看板/。"""
    def test_ledger_and_pages_in_board_dir(self):
        r = self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=看板目录测试", "来源=x")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.root / "看板" / "任务台账.json").exists())
        self.assertFalse((self.root / "任务台账.json").exists())
        self.run_cli("progress.py")
        self.assertTrue((self.root / "看板" / "进行中.html").exists())
        self.assertFalse(list(self.root.glob("进行中*")))
        html = (self.root / "看板" / "进行中.html").read_text(encoding="utf-8")
        self.assertIn("../scripts/assets/board.css", html)
        self.assertIn("../scripts/assets/board.js", html)

    def test_old_ledger_at_root_refuses(self):
        (self.root / "任务台账.json").write_text('{"下一个流水号": 5, "任务": {}}', encoding="utf-8")
        r = self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=看板目录测试", "来源=x")
        self.assertEqual(r.returncode, 1)
        self.assertIn("任务台账还在根目录", r.stdout)
        self.assertFalse((self.root / "看板" / "任务台账.json").exists())


class ShowWaitTextTest(Base):
    """M02-T033 2.5：等待审核的任务 show 不再写“都满足了”。"""
    def test_show_wait_not_yet_then_met(self):
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M10", "类型=开发", "简称=前一个任务", "来源=x")
        self.task("new", "项目=demo", "版本=v1.0.0", "模块=M11", "类型=开发", "简称=后一个任务", "来源=x", "等=T001")
        self.task("set", "T002", "等待审核")
        for st in ("等待审核", "待执行", "执行中", "待检测", "检测中"):
            self.task("set", "T001", st)
        out = self.task("show", "T002").stdout
        self.assertNotIn("都满足了", out)
        self.assertIn("还没（现在：检测中）", out)
        for st in ("待结论", "结论中", "通过"):
            self.task("set", "T001", st)
        out = self.task("show", "T002").stdout
        self.assertIn("已满足", out)


class BoardV120Test(QBase):
    """M01-T036 v1.2.0 视觉升级：data.js 每个项目有图标；队列卡有超时上限分钟；已完成按关闭时间倒序、最多 20 个。"""
    def test_project_has_icon(self):
        self.mk(status="执行中")
        board = self.prog().build_board(self.prog().collect())
        self.assertTrue(board["项目"])
        for p in board["项目"]:
            self.assertIn("图标", p)
            self.assertIn(p["图标"], ("all", "code", "video", "service"))

    def test_registry_icon_honored(self):
        reg = json.loads((self.root / "workspace-registry.json").read_text(encoding="utf-8"))
        reg["projects"][0]["icon"] = "video"
        (self.root / "workspace-registry.json").write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
        self.mk(status="执行中")
        board = self.prog().build_board(self.prog().collect())
        self.assertEqual([p["图标"] for p in board["项目"] if p["项目"] == "演示"][0], "video")

    def test_queue_card_has_timeout_limit(self):
        self.mk(status="执行中")
        board = self.prog().build_board(self.prog().collect())
        self.assertTrue(board["正在进行"])
        for n in board["正在进行"]:
            self.assertIn("超时上限分钟", n)

    def test_stuck_cell_follows_卡住前(self):
        # 卡住时红格按“卡住前”的状态定位：规划中①、执行中②、待检测③、检测中④（计划预检⑦）
        self.mk(status="执行中")                                  # T001：先建一条合法台账
        lpath = self.root / "看板" / "任务台账.json"
        for before in ("规划中", "执行中", "待检测", "检测中"):
            led = json.loads(lpath.read_text(encoding="utf-8"))
            t = led["任务"]["T001"]
            t["状态"] = "卡住"
            t["卡住前"] = before
            t["历史"] = t.get("历史", []) + [{"状态": "卡住", "时间": "2026-11-28 10:00", "说明": "要你决定：等一下"}]
            lpath.write_text(json.dumps(led, ensure_ascii=False), encoding="utf-8")
            prog = self.prog()
            board = prog.build_board(prog.collect())
            items = [x for x in board["等你做的事"] if x.get("任务") == "M10-T001"]
            self.assertEqual(len(items), 1, f"{before}: 卡住任务没进等你做的事")
            self.assertEqual(items[0]["卡住前"], before)          # build_board 把卡住前带给前端
        # board.js 把四种“卡住前”映射到对应红格 ①②③④，并用 rec["卡住前"] 定位
        js = (SCRIPTS / "assets" / "board.js").read_text(encoding="utf-8")
        for key, idx in (("规划中", 0), ("执行中", 1), ("待检测", 2), ("检测中", 3)):
            self.assertRegex(js, r'"%s":\s*%d' % (key, idx))
        self.assertIn('rec["卡住前"]', js)

    def test_closed_sorted_desc_and_capped_20(self):
        self.mk(status="通过")                                   # T001：先建出一条合法台账
        lpath = self.root / "看板" / "任务台账.json"
        led = json.loads(lpath.read_text(encoding="utf-8"))
        base = led["任务"]["T001"]
        for i in range(2, 24):                                  # 再注入 22 条已关闭（共 23 条）
            t = json.loads(json.dumps(base))
            t["简称"] = f"关闭任务{i}"
            t["历史"] = [{"状态": "通过", "时间": f"2026-11-{(i % 27) + 1:02d} 10:00", "说明": ""}]
            led["任务"][f"T{i:03d}"] = t
        lpath.write_text(json.dumps(led, ensure_ascii=False), encoding="utf-8")
        prog = self.prog()
        closed = prog.build_board(prog.collect())["已完成"]
        self.assertEqual(len(closed), 20)                       # 23 条关闭 → 截到 20
        times = [c["时间"] for c in closed]
        self.assertEqual(times, sorted(times, reverse=True))    # 按关闭时间倒序


class BoardT037Test(QBase):
    """M01-T037：左栏选项目后，四张数字卡按项目重算（统计按项目），和该项目的任务 / 模块对得上。"""
    def test_meter_stats_per_project(self):
        self.mk(mod="M10", status="执行中")                       # 至少一个在做的任务
        board = self.prog().build_board(self.prog().collect())
        self.assertIn("统计按项目", board)
        ps = board["统计按项目"]
        self.assertTrue(ps)                                       # 至少一个项目
        for name, st in ps.items():
            ai = len([n for n in board["正在进行"] if n.get("项目") == name and n.get("任务") != "—"])
            decide = len([t for t in board["等你做的事"] if t.get("项目") == name and t.get("要你做什么") == "等你决定"])
            handoff = len([t for t in board["等你做的事"] if t.get("项目") == name and t.get("要你做什么") == "等你转交"])
            self.assertEqual(st["ai"], ai, f"{name} ai")
            self.assertEqual(st["decide"], decide, f"{name} decide")
            self.assertEqual(st["handoff"], handoff, f"{name} handoff")
        # 各项目之和 = 全局四项数（真任务 / 模块层面）
        for k in ("ai", "decide", "handoff", "done"):
            self.assertEqual(sum(v[k] for v in ps.values()), board["统计"][k], f"全局 {k} 应等于各项目之和")


class BoardAssetsTest(unittest.TestCase):
    """M01-T036：页面引用的切图在 img/dark、img/light 都存在；不连外网。"""
    ASSETDIR = SCRIPTS / "assets"
    IMGDIR = SCRIPTS / "assets" / "img"

    def referenced(self):
        js = (self.ASSETDIR / "board.js").read_text(encoding="utf-8")
        # pic("名字",...) 的完整引用；拼接前缀（如 pic("meter-"+k+"-arc") 的 "meter-"）以 - 结尾，排除
        names = {n for n in re.findall(r'pic\("([^"]+)"', js) if not n.endswith("-")}
        names |= {"icon-project-" + x for x in ("all", "code", "video", "service")}
        names |= {"meter-" + x + "-arc" for x in ("running", "decision", "handoff", "complete")}
        names |= {"ai-status-podium-" + x for x in ("claude", "claude-code", "codex")}
        return names

    def test_referenced_assets_exist_both_themes(self):
        names = self.referenced()
        self.assertTrue(names)
        for n in names:
            self.assertTrue((self.IMGDIR / "dark" / (n + ".png")).exists(), f"缺 dark/{n}.png")
            self.assertTrue((self.IMGDIR / "light" / (n + ".png")).exists(), f"缺 light/{n}.png")

    def test_no_external_url(self):
        for f in ("board.js", "board.css"):
            txt = (self.ASSETDIR / f).read_text(encoding="utf-8")
            self.assertNotRegex(txt, r"https?://", f"{f} 里不该有外网地址")

    def test_images_under_img_dir(self):
        js = (self.ASSETDIR / "board.js").read_text(encoding="utf-8")
        self.assertIn("../scripts/assets/img/", js)                         # 图片路径都在本机素材目录下


if __name__ == "__main__":
    unittest.main(verbosity=2)
