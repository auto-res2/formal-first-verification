"""命令の入口。実験リポジトリの一番上で動かす。

  python -m formal_first_verification run full|sanity      宣言が指定する commit を取り出し、その中身だけで実験を実行する
  python -m formal_first_verification execute full|sanity  データを用意し、実験を実行し、観測したものを run-output/ に集める
  python -m formal_first_verification lean                 宣言と claims の形式化から、Spec.lean を書き出す
  python -m formal_first_verification verify full|sanity <主張の番号>
                                                           その主張と、その下の主張について、変数の値を検証器から取り、Lean で判定し、結果を宣言のファイルに書く
  python -m formal_first_verification verify_target_claims
                                                           宣言した主張ごとのターゲット主張を作り直し、ターゲット主張を、スキーマにある検証済みの値で、
                                                           内容の式、文の条件の 2 段で Lean に判定させ、結果をターゲット主張のファイルに書く
  python -m formal_first_verification target_paper <論文のファイル> <開発用の版のファイル>
                                                           論文に出すターゲット主張（真のものと、検証不能のもの）から、論文と、開発用の版（証明のツリー付き）を書く
  python -m formal_first_verification verify_target_paper
                                                           ターゲット主張の論文のビルドの run を、その commit のファイルと照らし、論文全体の条件を Lean で判定する
  python -m formal_first_verification paper_values <論文のファイル> <書き出すファイル>
                                                           論文が使う埋め込みの定義を、今のスキーマから作る
  python -m formal_first_verification paper_review_view <論文のファイル> <書き出すファイル>
                                                           論文から、開発用の版（文の番号と、真のターゲット主張に当たらない文の色分け）を作る
"""
import json
import os
import subprocess
import sys

from .observation.run import execute, run
from .schema import claims
from .schema.claims import FORMAL, SCHEMA
from .verifiers import lean_judge, paper, target_claims


def write_schema(record: dict) -> None:
    # 有理数（Fraction）は "分子/分母" の文字列で書く。Values.lean を作るときに有理数に戻る
    SCHEMA.write_text(json.dumps(claims.stored(record), ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def lean() -> None:
    record = claims.load_schema()
    claims.write_spec(record)
    claims.write_specifications(record)


def judge_with_lean(record: dict, errors: dict[str, str]) -> tuple[dict, set[str]]:
    """スキーマの値を Values.lean に書き、値の揃った claim の定理の候補を Lean に通し、claim ごとの結果と、値のある変数の名前を返す。"""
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
    return lean_judge.judge(record, lean_judge.read_axioms(output), errors, lean_judge.read_errors(output, candidates)), available


def _repository() -> str:
    return os.environ.get("GITHUB_REPOSITORY") or subprocess.run(
        ["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"], check=True, capture_output=True, text=True).stdout.strip()


def verify(mode: str, root: str) -> None:
    """root と、その下の主張について、検証器の値と判定の結果を、スキーマの verified と result に書き足す。ほかの主張の、前の値と結果は、そのまま残す。"""
    repository = _repository()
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
    # LLM as a judge が答えなかった値は、値の公理に置き、その値を使う LLM の判定の行を、検証不能の公理にする
    for name in [name for name in errors if record["variables"][name]["verifier"] == "LLM as a judge"]:
        record["variables"][name]["verified"] = {"unanswered": errors.pop(name), "mode": mode, "verify_run": os.environ.get("GITHUB_RUN_ID")}
    judged, available = judge_with_lean(record, errors)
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


def _with_values(previous: dict, targets: list[dict], checks: dict[str, dict] | None = None) -> dict:
    """スキーマに、ターゲット主張を足し、スキーマにある検証済みの値を入れたもの。"""
    record = target_claims.with_target_claims(claims.load_schema(), targets, checks)
    for name, variable in previous["variables"].items():
        if "verified" in variable:
            record["variables"][name]["verified"] = variable["verified"]
    claims.write_spec(record)
    return record


def _report(name: str, result: dict) -> None:
    print(f"{name}: {result['status']} {result.get('verdict', '')}" + (f"（{result['reason']}）" if "reason" in result else ""))


def verify_target_claims() -> None:
    """ターゲット主張を、スキーマにある検証済みの値で、2 段で Lean に判定させ、結果をターゲット主張のファイルに書く。検証器には問い合わせない。

    先に、宣言した主張ごとのターゲット主張を、スキーマの判定から作り直す。1 段目は、内容の式（content_result）。
    1 段目で真のものと、検証不能のもので、文（sentence）のあるものを、LLM に照らさせる（sentence_check。sentence_check_model があるとき）。
    2 段目は、照らした文の条件（sentence_condition）を足した式（result）。文の無いものの result は、1 段目のまま。"""
    previous = json.loads(SCHEMA.read_text(encoding="utf-8"))
    schema_text = SCHEMA.read_text(encoding="utf-8")
    stored = json.loads(claims.TARGET_CLAIMS.read_text(encoding="utf-8"))
    results = {claim["id"]: claim["result"] for claim in previous["claims"] if "result" in claim}
    stored["target_claims"] = target_claims.merged(stored["target_claims"], target_claims.declared_targets(claims.load_schema(), results))
    targets = stored["target_claims"]
    by_id = {target["id"]: target for target in targets}
    for target in targets:
        for key in ("proposition", "content_result", "result", "sentence_check", "sentence_condition"):
            target.pop(key, None)
    record = _with_values(previous, targets)
    errors = {name: "スキーマに、検証済みの値が無い" for name, variable in record["variables"].items() if "verified" not in variable}
    judged, available = judge_with_lean(record, errors)
    # スキーマの主張の判定は、スキーマの値から Lean が出し直す。スキーマに書いてある判定と違えば、スキーマの値か判定が、検証の出力のままでない
    differing = [name for name, result in results.items() if (result["status"], result.get("verdict")) != (judged[name]["status"], judged[name].get("verdict"))]
    if differing:
        sys.exit(f"スキーマにある判定が、スキーマの値から Lean が出す判定と違う: {differing}")
    propositions = {claim["id"]: claim["proposition"] for claim in record["claims"]}
    translated = [target for target in targets if "unverifiable" not in target]
    for target in translated:
        target["proposition"], target["content_result"] = propositions[target["id"]], judged[target["id"]]
        target["result"] = judged[target["id"]]
        _report(target["id"], target["content_result"])
    checked = [target for target in targets if "sentence" in target and ("unverifiable" in target or target["content_result"].get("verdict") == "真")]
    sentences_unchecked = False
    if "sentence_check_model" in stored and checked:
        try:
            check = target_claims.check_sentences(previous, schema_text, checked, by_id, stored["sentence_check_model"])
            stored["sentence_check"] = {key: check[key] for key in ("model", "instructionSha256", "responses")}
            for target in checked:
                target["sentence_check"] = check["verdicts"][target["id"]]
        except Exception as error:  # 文の照合が取れなくても、1 段目の判定は書く
            sentences_unchecked = True
            print(f"文の照合が取れない: {error}")
        for target in checked:
            if "sentence_check" in target:
                print(f"{target['id']} の文: {target['sentence_check']['verdict']} {target['sentence_check']['reason']}")
    conditions = {target["id"]: target_claims.sentence_values(target, by_id) for target in checked
                  if "unverifiable" not in target and "sentence_check" in target}
    if conditions:
        record = _with_values(previous, targets, conditions)
        judged, available = judge_with_lean(record, errors)
        propositions = {claim["id"]: claim["proposition"] for claim in record["claims"]}
        for name, condition in conditions.items():
            by_id[name] |= {"sentence_condition": condition, "proposition": propositions[name], "result": judged[name]}
            _report(f"{name}（文の条件つき）", judged[name])
    lean_judge.write_theorems(record, judged, available)
    claims.TARGET_CLAIMS.write_text(json.dumps(stored, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if sentences_unchecked or any(target["result"]["status"] == "unverified" for target in translated):
        sys.exit(1)


def verify_target_paper() -> None:
    """ターゲット主張の論文のビルドの run を、その commit のファイルと照らし、論文全体の条件（TP01）を Lean に判定させ、結果を書く。"""
    check = target_claims.paper_check(_repository())
    record = target_claims.paper_check_record(check, json.loads(SCHEMA.read_text(encoding="utf-8"))["axioms"])
    claims.write_spec(record)
    judged, _ = judge_with_lean(record, {})
    _report("TP01", judged["TP01"])
    target_claims.PAPER_CHECK.write_text(json.dumps({"check": check, "proposition": target_claims.PAPER_CHECK_PROPOSITION, "result": judged["TP01"]},
                                                    ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if judged["TP01"].get("verdict") != "真":
        sys.exit(1)


if __name__ == "__main__":
    command, arguments = sys.argv[1], sys.argv[2:]
    {"run": run, "execute": execute, "lean": lean, "verify": verify, "verify_target_claims": verify_target_claims,
     "target_paper": target_claims.write_paper, "verify_target_paper": verify_target_paper, "paper_values": paper.write_values,
     "paper_review_view": paper.write_review_view}[command](*arguments)
