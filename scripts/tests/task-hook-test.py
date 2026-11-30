#!/usr/bin/env python3
"""task-hook.py 的测试：都在临时工作台里跑，往标准输入喂 JSON、再读台账，不碰真的工作台。

覆盖 workflow/05-开发.md 第 13 节「状态自动跟进」和计划 §5 的九条：
开工自动“执行中”；同会话答复后自动“继续”；没记过的会话不动；两个任务号不认；Codex 的不动；
卡住前是规划中不动；已经执行中不动；标准输入不是 JSON 不报错；空消息不动。
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
CLIST = """# 演示 v1.0.0 开发计划

## 模块清单

| 编号 | 模块 | 后端 | 前端 | 自审 | 检验 | 状态 | 分支 | 等谁 | 备注 |
|---|---|---|---|---|---|---|---|---|---|
| M10 | 甲模块 | 待开始 | 待开始 | 未开始 | 未开始 | 草稿 | 见 §0 | 用户 |  |
| M20 | 乙模块 | 待开始 | 待开始 | 未开始 | 未开始 | 草稿 | 见 §0 | 用户 |  |
"""


def task_entry(模块="M10", 状态="待执行", 执行方="ClaudeCode", 检测方="Codex", 卡住前=""):
    return {"模块": 模块, "项目": "演示", "版本": "v1.0.0", "类型": "开发",
            "简称": "练手任务", "来源": "测试", "执行方": 执行方, "检测方": 检测方,
            "状态": 状态, "卡住前": 卡住前, "后续": "", "历史": [],
            "计划": {"执行": "", "检测": ""}}


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="task-hook-test-")
        self.root = Path(self.temp.name)
        (self.root / "scripts").mkdir()
        for s in ("task.py", "task-hook.py", "set-status.py", "plan-status.py", "progress.py", "set-priority.py"):
            (self.root / "scripts" / s).write_bytes((SCRIPTS / s).read_bytes())
        self.pdir = self.root / "projects/演示/v1.0.0/04-开发计划"
        self.pdir.mkdir(parents=True)
        (self.root / "projects/演示/v1.0.0/README.md").write_text(
            "# 演示 v1.0.0\n| 项 | 值 |\n|---|---|\n| 状态 | 开发 |\n", encoding="utf-8")
        (self.pdir / "开发计划.md").write_text(CLIST, encoding="utf-8")
        os.environ["MAKECODE_ROOT"] = str(self.root)

    def tearDown(self):
        os.environ.pop("MAKECODE_ROOT", None)
        self.temp.cleanup()

    def ledger(self, tasks):
        (self.root / "看板").mkdir(exist_ok=True)
        (self.root / "看板" / "任务台账.json").write_text(json.dumps(
            {"下一个流水号": 99, "超时分钟": {}, "模块": {}, "任务": tasks},
            ensure_ascii=False, indent=2), encoding="utf-8")

    def sessions(self, items):
        (self.root / ".task-sessions.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")

    def read_sessions(self):
        p = self.root / ".task-sessions.json"
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []

    def status(self, tid):
        return self.ledger_read()["任务"][tid]["状态"]

    def ledger_read(self):
        return json.loads((self.root / "看板" / "任务台账.json").read_text(encoding="utf-8"))

    def hook(self, payload, session="sess-1"):
        if isinstance(payload, dict):
            payload = json.dumps(payload, ensure_ascii=False)
        r = subprocess.run([sys.executable, str(self.root / "scripts" / "task-hook.py")],
                           input=payload, capture_output=True, text=True,
                           env=dict(os.environ, MAKECODE_ROOT=str(self.root)))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()


class HookTest(Base):
    def test_1_startup_sets_in_progress(self):
        self.ledger({"T001": task_entry(状态="待执行", 执行方="ClaudeCode")})
        out = self.hook({"session_id": "s1", "prompt": "请交给 Claude Code 执行：/x/M10-T001-练手.md"})
        self.assertEqual(self.status("T001"), "执行中")
        self.assertIn("已自动从“待执行”改成“执行中”", out)
        self.assertEqual(self.read_sessions()[-1], {"session": "s1", "task": "M10-T001"})

    def test_2_resume_without_task_number(self):
        self.ledger({"T001": task_entry(状态="卡住", 执行方="ClaudeCode", 卡住前="执行中")})
        self.sessions([{"session": "s1", "task": "M10-T001"}])
        out = self.hook({"session_id": "s1", "prompt": "就按第一个方案做"})
        self.assertEqual(self.status("T001"), "执行中")
        self.assertIn("已自动从“卡住”回到“执行中”", out)

    def test_3_unknown_session_no_task_number(self):
        self.ledger({"T001": task_entry(状态="卡住", 执行方="ClaudeCode", 卡住前="执行中")})
        out = self.hook({"session_id": "other", "prompt": "继续干活"})
        self.assertEqual(self.status("T001"), "卡住")
        self.assertEqual(out, "")

    def test_4_two_task_numbers_ignored(self):
        self.ledger({"T001": task_entry(模块="M10", 状态="待执行"),
                     "T002": task_entry(模块="M20", 状态="待执行")})
        out = self.hook({"session_id": "s1", "prompt": "M10-T001 和 M20-T002 哪个先做"})
        self.assertEqual(self.status("T001"), "待执行")
        self.assertEqual(self.status("T002"), "待执行")
        self.assertEqual(out, "")
        self.assertEqual(self.read_sessions(), [])

    def test_5_codex_executor_not_touched(self):
        self.ledger({"T001": task_entry(状态="待执行", 执行方="Codex")})
        out = self.hook({"session_id": "s1", "prompt": "开始做 M10-T001"})
        self.assertEqual(self.status("T001"), "待执行")
        self.assertEqual(out, "")

    def test_6_stuck_before_planning_not_resumed(self):
        self.ledger({"T001": task_entry(状态="卡住", 执行方="ClaudeCode", 卡住前="规划中")})
        out = self.hook({"session_id": "s1", "prompt": "想好了，做 M10-T001"})
        self.assertEqual(self.status("T001"), "卡住")
        self.assertEqual(out, "")

    def test_7_already_in_progress_not_touched(self):
        self.ledger({"T001": task_entry(状态="执行中", 执行方="ClaudeCode")})
        out = self.hook({"session_id": "s1", "prompt": "接着做 M10-T001"})
        self.assertEqual(self.status("T001"), "执行中")
        self.assertEqual(out, "")

    def test_8_bad_stdin_is_safe(self):
        self.ledger({"T001": task_entry(状态="待执行", 执行方="ClaudeCode")})
        self.assertEqual(self.hook("这不是 JSON"), "")
        self.assertEqual(self.hook('{"cwd": "/x"}'), "")  # 缺 session_id / prompt
        self.assertEqual(self.status("T001"), "待执行")

    def test_9_empty_message_not_touched(self):
        self.ledger({"T001": task_entry(状态="待执行", 执行方="ClaudeCode")})
        self.sessions([{"session": "s1", "task": "M10-T001"}])
        out = self.hook({"session_id": "s1", "prompt": ""})
        self.assertEqual(self.status("T001"), "待执行")
        self.assertEqual(out, "")

    def test_10_resume_detection_side(self):
        # 卡住前是检测中、检测方是 Claude Code 也该继续（计划 §2.3 第二种）
        self.ledger({"T001": task_entry(状态="卡住", 执行方="Codex", 检测方="ClaudeCode", 卡住前="检测中")})
        self.sessions([{"session": "s1", "task": "M10-T001"}])
        out = self.hook({"session_id": "s1", "prompt": "检测继续"})
        self.assertEqual(self.status("T001"), "检测中")
        self.assertIn("回到“检测中”", out)

    def test_11_two_task_numbers_with_remembered_ignored(self):
        # 会话记着卡住的 A，消息里写了 A 和 B 两个有效任务号：A、B 都不变，会话记录不变，没有输出。
        self.ledger({"T001": task_entry(模块="M10", 状态="卡住", 执行方="ClaudeCode", 卡住前="执行中"),
                     "T002": task_entry(模块="M20", 状态="待执行", 执行方="ClaudeCode")})
        self.sessions([{"session": "s1", "task": "M10-T001"}])
        out = self.hook({"session_id": "s1", "prompt": "M10-T001 和 M20-T002 一起看看"})
        self.assertEqual(self.status("T001"), "卡住")
        self.assertEqual(self.status("T002"), "待执行")
        self.assertEqual(out, "")
        self.assertEqual(self.read_sessions(), [{"session": "s1", "task": "M10-T001"}])

    def test_12_one_valid_one_unregistered_no_startup(self):
        # 一个有效任务号 + 一个台账里没有的任务号：数出两个 → 不开工、不记会话。
        self.ledger({"T001": task_entry(模块="M10", 状态="待执行", 执行方="ClaudeCode")})
        out = self.hook({"session_id": "s1", "prompt": "做 M10-T001，参考 M30-T099"})
        self.assertEqual(self.status("T001"), "待执行")
        self.assertEqual(out, "")
        self.assertEqual(self.read_sessions(), [])

    def test_13_single_unregistered_does_not_resume(self):
        # 只写一个台账里没有的任务号，会话记着卡住的 A：不回退到 A，A 不变。
        self.ledger({"T001": task_entry(模块="M10", 状态="卡住", 执行方="ClaudeCode", 卡住前="执行中")})
        self.sessions([{"session": "s1", "task": "M10-T001"}])
        out = self.hook({"session_id": "s1", "prompt": "看下 M30-T099"})
        self.assertEqual(self.status("T001"), "卡住")
        self.assertEqual(out, "")

    def test_14_nonobject_and_bad_types_safe(self):
        # [] / 123 / "abc" / 空串 / 非 JSON / prompt 非字符串 / session_id 非字符串：都退出 0、没有输出。
        self.ledger({"T001": task_entry(状态="待执行", 执行方="ClaudeCode")})
        for payload in ("[]", "123", '"abc"', "", "这不是 JSON",
                        '{"session_id": "s1", "prompt": 5}',
                        '{"session_id": 7, "prompt": "做 M10-T001"}'):
            self.assertEqual(self.hook(payload), "", payload)
        self.assertEqual(self.status("T001"), "待执行")


    def test_16_new_writing_task_id_recognized(self):
        # C3：消息里写新写法 KB01-T001（给项目加代号后）也能认出任务并开工
        reg = json.loads((self.root / "workspace-registry.json").read_text(encoding="utf-8")) \
            if (self.root / "workspace-registry.json").exists() else {"projects": []}
        reg.setdefault("projects", [])
        reg["projects"] = [{"name": "演示", "aliases": ["demo"], "flow": "v2", "code": "KB",
                            "workspace": str(self.root / "projects/演示")}]
        (self.root / "workspace-registry.json").write_text(json.dumps(reg, ensure_ascii=False), encoding="utf-8")
        self.ledger({"T001": task_entry(状态="待执行", 执行方="ClaudeCode")})     # 模块 M10 → 显示 KB10
        out = self.hook({"session_id": "s1", "prompt": "请执行 KB10-T001：/x/KB10-T001-练手.md"})
        self.assertEqual(self.status("T001"), "执行中")
        self.assertIn("执行中", out)

    def test_15_queued_task_not_auto_started(self):
        # 同模块小号在执行中，大号待执行（排队中）：钩子不开工，只输出一句说明（计划 §2.4）。
        self.ledger({"T001": task_entry(模块="M10", 状态="执行中", 执行方="ClaudeCode"),
                     "T002": task_entry(模块="M10", 状态="待执行", 执行方="ClaudeCode")})
        out = self.hook({"session_id": "s1", "prompt": "开始做 M10-T002"})
        self.assertEqual(self.status("T002"), "待执行")
        self.assertIn("还在排队", out)
        self.assertIn("没有自动改成执行中", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
