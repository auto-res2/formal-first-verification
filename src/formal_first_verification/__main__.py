"""命令の入口。実験リポジトリの一番上で動かす。

  python -m formal_first_verification run full|sanity      宣言が指定する commit を取り出し、その中身だけで実験を実行する
  python -m formal_first_verification execute full|sanity  データを用意し、実験を実行し、観測したものを run-output/ に集める
  python -m formal_first_verification lean                 宣言と claims の形式化から、Spec.lean を書き出す
  python -m formal_first_verification verify full|sanity   変数の値を検証器から取り、Lean で各 claim を判定し、結果を宣言のファイルに書く
  python -m formal_first_verification collect-agent-logs   hook が値を取った agent のログを、agent_logs/ に、gzip で写す（agent の計算機で動かす）
"""
import json
import os
import subprocess
import sys
from pathlib import Path

from .observation import agent_log_hook
from .observation.run import execute, run
from .schema import claims
from .schema.claims import FORMAL, SCHEMA
from .verifiers import lean_judge


def write_schema(record: dict) -> None:
    # 有理数（Fraction）は "分子/分母" の文字列で書く。Values.lean を作るときに有理数に戻る
    SCHEMA.write_text(json.dumps(claims.stored(record), ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def lean() -> None:
    record = claims.load_schema()
    claims.write_spec(record)
    claims.write_specifications(record)


def verify(mode: str) -> None:
    """検証器の値と判定の結果を、スキーマの verified と result に書き足す。"""
    repository = os.environ.get("GITHUB_REPOSITORY") or subprocess.run(
        ["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"],
        check=True, capture_output=True, text=True).stdout.strip()
    record = claims.load_schema()
    claims.write_spec(record)
    values, errors = lean_judge.query_values(record, repository, mode)
    for name, value in values.items():
        record["variables"][name]["verified"] = {"value": value, "mode": mode, "verify_run": os.environ.get("GITHUB_RUN_ID")}
    for name, reason in errors.items():
        print(f"値が取れない {name}: {reason}")
    lean_judge.write_values(record)
    lean = FORMAL / "lean"
    subprocess.run(["lake", "build", "Spec", "Values"], cwd=lean, check=True)

    available = set(values)
    path = lean / "Candidates.lean"
    path.write_text("\n".join(lean_judge.HEADER + lean_judge.candidates(record, available)) + "\n", encoding="utf-8")
    output = subprocess.run(["lake", "env", "lean", path.name], cwd=lean, capture_output=True, text=True).stdout
    path.unlink()
    results = lean_judge.judge(record, lean_judge.read_axioms(output), errors)
    for claim in record["claims"]:
        claim["result"] = results[claim["id"]]
    lean_judge.write_theorems(record, results, available)
    write_schema(record)
    for name, result in results.items():
        print(f"{name}: {result['status']} {result.get('verdict', '')}" + (f"（{result['reason']}）" if "reason" in result else ""))
    # 真か偽か inconclusive かは研究の結果。検証として失敗なのは、未検証の claim か、公理が宣言されていない claim があるときだけ
    if any(result["status"] == "unverified" or (result["status"] in ("axiom", "unverifiable") and result["axiom"] is None)
           for result in results.values()):
        sys.exit(1)


def collect_agent_logs() -> None:
    for path in agent_log_hook.collect(Path.cwd()):
        print(path)


if __name__ == "__main__":
    command, arguments = sys.argv[1], sys.argv[2:]
    {"run": run, "execute": execute, "lean": lean, "verify": verify, "collect-agent-logs": collect_agent_logs}[command](*arguments)
