#!/usr/bin/env python3
"""改一个模块的等级（紧急 / 日常 / 闲时），存进任务台账，然后重新生成进度页。

用法：
  python3 scripts/set-priority.py <项目> <版本> <模块号> 紧急|日常|闲时
例子：
  python3 /Users/soul/work/MakeCodePlanWord/scripts/set-priority.py 喵喵漫剧网页端 v1.1.0 M10 紧急
  python3 /Users/soul/work/MakeCodePlanWord/scripts/set-priority.py 灵犀万象后端与后台 — L06 闲时

等级决定“等你做的事”和“推荐解决”的排序：紧急 → 日常 → 闲时。
不按版本走的项目，版本写 —。等级只存在台账里，不写进模块清单表。
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("MAKECODE_ROOT") or SCRIPTS.parent).resolve()
LEVELS = ["紧急", "日常", "闲时"]


def _load(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    if len(sys.argv) != 5:
        print(__doc__)
        return 2
    task = _load("task")
    setst = _load("set-status")
    try:
        project = setst.find_project(sys.argv[1])
        version, module, level = sys.argv[2], sys.argv[3].upper(), sys.argv[4].strip()
        if level not in LEVELS:
            task.fail(f"等级只能填：{' / '.join(LEVELS)}，你写的是“{level}”。")
        with task.ledger_rw() as ledger:
            key = f"{project}/{version}/{module}"
            entry = ledger["模块"].setdefault(key, {"简称": module, "等级": "日常"})
            old = entry.get("等级", "日常")
            entry["等级"] = level
    except (task.Rejected, setst.Rejected) as e:
        print("没有改。" + str(e))
        return 1
    print(f"已把 {project} {version} {module} 的等级从 {old} 改成 {level}。", flush=True)
    subprocess.run([sys.executable, str(SCRIPTS / "progress.py")], check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
