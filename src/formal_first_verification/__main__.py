"""命令の入口。実験リポジトリの一番上で動かす。

  python -m formal_first_verification run full|sanity      宣言が指定する commit を取り出し、その中身だけで実験を実行する
  python -m formal_first_verification execute full|sanity  データを用意し、実験を実行し、観測したものを run-output/ に集める
  python -m formal_first_verification lean                 宣言と claims の形式化から、Spec.lean を書き出す
  python -m formal_first_verification verify full|sanity <主張の番号>
                                                           その主張と、その下の主張について、変数の値を検証器から取り、Lean で判定し、結果を宣言のファイルに書く
  python -m formal_first_verification paper_values <論文のファイル> <書き出すファイル>
                                                           論文が使う埋め込みの定義を、今のスキーマから作る
  python -m formal_first_verification paper_review_view <論文のファイル> <書き出すファイル>
                                                           論文から、開発用の版（文の番号と、埋め込みの無い文の色分け）を作る
"""
import json
import os
import subprocess
import sys

from .observation.run import execute, run
from .schema import claims
from .schema.claims import FORMAL, SCHEMA
from .verifiers import lean_judge, paper


def write_schema(record: dict) -> None:
    # 有理数（Fraction）は "分子/分母" の文字列で書く。Values.lean を作るときに有理数に戻る
    SCHEMA.write_text(json.dumps(claims.stored(record), ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def lean() -> None:
    record = claims.load_schema()
    claims.write_spec(record)
    claims.write_specifications(record)


def verify(mode: str, root: str) -> None:
    """root と、その下の主張について、検証器の値と判定の結果を、スキーマの verified と result に書き足す。ほかの主張の、前の値と結果は、そのまま残す。"""
    repository = os.environ.get("GITHUB_REPOSITORY") or subprocess.run(
        ["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"],
        check=True, capture_output=True, text=True).stdout.strip()
    previous = json.loads(SCHEMA.read_text(encoding="utf-8"))
    record = claims.load_schema()
    claims.write_spec(record)
    selected = {claim["id"] for claim in paper.under(record, root)}
    names = lean_judge.needed_variables(record, selected)
    for name, variable in previous["variables"].items():
        if name not in names and "verified" in variable:
            record["variables"][name]["verified"] = variable["verified"]
    kept = {claim["id"]: claim["result"] for claim in previous["claims"] if claim["id"] not in selected and "result" in claim}
    values, errors = lean_judge.query_values(record, repository, mode, names)
    for name, value in values.items():
        record["variables"][name]["verified"] = {"value": value, "mode": mode, "verify_run": os.environ.get("GITHUB_RUN_ID")}
    for name, reason in errors.items():
        print(f"値が取れない {name}: {reason}")
    lean_judge.write_values(record)
    lean = FORMAL / "lean"
    subprocess.run(["lake", "build", "Spec", "Values"], cwd=lean, check=True)

    available = {name for name, variable in record["variables"].items() if "verified" in variable}
    path = lean / "Candidates.lean"
    candidates = "\n".join(lean_judge.HEADER + lean_judge.candidates(record, available)) + "\n"
    path.write_text(candidates, encoding="utf-8")
    # Lean は、エラーが 100 個（maxErrors の既定）で止まる。claim ごとに、通らない側の定理がエラーになるので、上限を上げる
    output = subprocess.run(["lake", "env", "lean", "-DmaxErrors=100000", path.name], cwd=lean, capture_output=True, text=True).stdout
    path.unlink()
    judged = lean_judge.judge(record, lean_judge.read_axioms(output), errors, lean_judge.read_errors(output, candidates))
    results = {name: result for name, result in judged.items() if name in selected}
    for claim in record["claims"]:
        if claim["id"] in results | kept:
            claim["result"] = (results | kept)[claim["id"]]
    lean_judge.write_theorems(record, results | kept, available)
    write_schema(record)
    for name, result in results.items():
        print(f"{name}: {result['status']} {result.get('verdict', '')}" + (f"（{result['reason']}）" if "reason" in result else ""))
    # 真か偽か inconclusive かは研究の結果。検証として失敗なのは、未検証の claim か、公理が宣言されていない claim があるときだけ
    if any(result["status"] == "unverified" or (result["status"] in ("axiom", "unverifiable") and result["axiom"] is None)
           for result in results.values()):
        sys.exit(1)


if __name__ == "__main__":
    command, arguments = sys.argv[1], sys.argv[2:]
    {"run": run, "execute": execute, "lean": lean, "verify": verify, "paper_values": paper.write_values,
     "paper_review_view": paper.write_review_view}[command](*arguments)
