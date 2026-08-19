#!/usr/bin/env python3
"""回归测试：验证 check_prose.py 对黄金样例不误报、对反例必命中。

用法：python tests/run_regression.py

- 黄金样例（golden-report.md）是一份真实的工作报告，应当零硬失败（exit 0）。
- 反例（model-flavored.md）含黑话与名词化，必须命中硬失败（exit 1），
  且输出里要出现「黑话」和「名词化」字样。
改 checker 的判定或词表后，先跑本脚本确认没有把好句子误杀、也没有漏掉坏句子。
"""

import os
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
CHECKER = SKILL_DIR / "scripts" / "check_prose.py"
FIXTURES = SKILL_DIR / "tests" / "fixtures"

GOLDEN = FIXTURES / "golden-report.md"
NEGATIVE = FIXTURES / "model-flavored.md"
STRUCTURED = FIXTURES / "structured-dense.md"
SPOKEN_MINUTES = FIXTURES / "spoken-minutes.md"
PRESERVE_EVIDENCE = FIXTURES / "preserve-evidence-status.md"


def run_checker(path: Path):
    proc = subprocess.run(
        [sys.executable, str(CHECKER), str(path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    return proc.returncode, proc.stdout


def main() -> int:
    failures = 0

    skill_text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    oral_text = (SKILL_DIR / "references" / "oral-writing.md").read_text(encoding="utf-8")
    written_text = (SKILL_DIR / "references" / "written-writing.md").read_text(encoding="utf-8")
    structural_contract = (
        "重组属于结构性编辑，默认不执行",
        "只有用户明确同意后",
        "执行信息守恒检查",
    )
    missing = [phrase for phrase in structural_contract if phrase not in skill_text]
    if missing:
        failures += 1
        print(f"FAIL 结构性编辑授权规则缺失：{'、'.join(missing)}")
    else:
        print("PASS 结构性编辑须先建议并获得用户明确同意")

    removed_legacy_contract = (
        "### 决策版与底稿版",
        "这是决策版还是底稿版",
        "将底稿改造成决策版",
    )
    present = [phrase for phrase in removed_legacy_contract if phrase in skill_text]
    if present:
        failures += 1
        print(f"FAIL 旧的决策版/底稿版分类仍存在：{'、'.join(present)}")
    else:
        print("PASS 已移除决策版/底稿版旧分类")

    structure_contract = (
        "它是提高阅读效率的写作建议，不是编辑已有稿件时必须执行的重排命令",
        "原稿结论在后面，不代表结构错误",
        "不要擅自把结论移到开头",
    )
    missing = [phrase for phrase in structure_contract if phrase not in written_text]
    if missing:
        failures += 1
        print(f"FAIL 书面稿结构保留规则缺失：{'、'.join(missing)}")
    else:
        print("PASS 结论先行仅作为新稿建议，已有结构默认保留")

    routing_contract = (
        "这是口语稿还是书面稿",
        "references/oral-writing.md",
        "references/written-writing.md",
        "必须读取",
    )
    missing = [phrase for phrase in routing_contract if phrase not in skill_text]
    if missing:
        failures += 1
        print(f"FAIL 稿件分类和细则路由缺失：{'、'.join(missing)}")
    else:
        print("PASS 稿件类型分类和 reference 路由存在")

    speaking_contract = (
        "产品介绍",
        "汇报",
        "讲话",
        "它是什么、如何工作、能解决什么",
        "不要把讲解词压成报告式定义",
        "回顾前文、联系当前问题、引出下一部分",
        "互动感指让听众跟上讲解路径",
        "个人答辩、转正发言和经验分享按讲话处理",
    )
    missing = [phrase for phrase in speaking_contract if phrase not in oral_text]
    if missing:
        failures += 1
        print(f"FAIL 讲解词写作规则缺失：{'、'.join(missing)}")
    else:
        print("PASS 讲解词保留听众理解顺序和自然解释表达")

    code, out = run_checker(GOLDEN)
    if code != 0:
        failures += 1
        print(f"FAIL 黄金样例应零硬失败（exit 0），实际 exit={code}")
        print(out)
    else:
        print("PASS 黄金样例通过，无硬失败")

    code, out = run_checker(NEGATIVE)
    if code != 1:
        failures += 1
        print(f"FAIL 反例应命中硬失败（exit 1），实际 exit={code}")
        print(out)
    elif "黑话" not in out or "名词化" not in out:
        failures += 1
        print("FAIL 反例应命中「黑话」和「名词化」，实际输出：")
        print(out)
    else:
        print("PASS 反例命中硬失败，抓到黑话与名词化")

    code, out = run_checker(STRUCTURED)
    if code != 0:
        failures += 1
        print(f"FAIL 结构化样例应零硬失败（exit 0），实际 exit={code}")
        print(out)
    elif "提示性冒号 0" not in out or "提示性破折号 0" not in out:
        failures += 1
        print("FAIL 结构化样例应 0 提示性冒号/破折号，实际输出：")
        print(out)
    else:
        print("PASS 结构化样例密集冒号/破折号未误报")

    code, out = run_checker(SPOKEN_MINUTES)
    if code != 1:
        failures += 1
        print(f"FAIL 口语化会议纪要应命中硬失败（exit 1），实际 exit={code}")
        print(out)
    elif "推到沟里" not in out:
        failures += 1
        print("FAIL 口语化会议纪要应提示‘推到沟里’，实际输出：")
        print(out)
    else:
        print("PASS 口语化会议纪要命中不当比喻")

    code, out = run_checker(PRESERVE_EVIDENCE)
    if code != 0:
        failures += 1
        print(f"FAIL 已说明边界的调研材料不应因精确数字自动失败（exit 0），实际 exit={code}")
        print(out)
    else:
        print("PASS 已说明边界的调研材料不因精确数字自动改写证据状态")

    print()
    if failures:
        print(f"回归测试失败：{failures} 项未通过。")
        return 1
    print("回归测试全部通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
