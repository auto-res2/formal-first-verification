"""Lean の検証器。検証される値を検証器から取り、Lean の値と定理のファイルを書き、Lean の出力から判定を読む。"""
import re
import time

from ..schema.claims import LEAN, _given, lean_literal
from . import behavior, cited, code_location, configuration, github, literature, llm_judge, paper, specification, types, value_range

QUERIES = (github.QUERIES | specification.QUERIES | code_location.QUERIES | types.QUERIES | value_range.QUERIES | configuration.QUERIES
           | behavior.QUERIES | llm_judge.QUERIES | literature.QUERIES | cited.QUERIES | paper.QUERIES)
STANDARD_AXIOMS = ["propext", "Classical.choice", "Quot.sound"]
# proved% は、証明が通った定理だけを参照する。通らなかった定理は Lean が sorry で埋めて残すので、名前があるだけでは使えない
HEADER = ["import Spec", "import Values", "open Spec Values",
          "open Lean Elab Term in",
          "elab \"proved% \" theoremName:ident : term => do",
          "  let name ← realizeGlobalConstNoOverloadWithInfo theoremName",
          "  if (← collectAxioms name).contains ``sorryAx then throwError \"{name} は証明されていない\"",
          "  return mkConst name"]
# ターゲット主張の定理のファイル。C の定理は、Theorems.lean（本番の検証の判定）のものを引く。proved% も、Theorems.lean のもの
TARGETS_HEADER = ["import Spec", "import Values", "import Theorems", "open Spec Values"]


def _query(repository: str, mode: str, name: str, variable: dict):
    return QUERIES[variable["verifier"]][variable["query"]](repository, mode, name, **variable.get("args", {}))


def needed_variables(record: dict, selected: set[str]) -> set[str]:
    """selected の主張が使う、検証される値の名前。"""
    return set().union(*(_needed(claim) for claim in record["claims"] if claim["id"] in selected))


def query_values(record: dict, repository: str, mode: str, names: set[str]) -> tuple[dict, dict[str, str]]:
    """names の変数を、検証器に問い合わせる。(JSON の値, 取れなかった理由) を返す。"""
    values, errors = {}, {}
    for name, variable in record["variables"].items():
        if name not in names:
            continue
        started = time.monotonic()
        try:
            values[name] = _query(repository, mode, name, variable)
        except Exception as error:  # 取れなかった値を使う claim だけを、未検証にする
            errors[name] = str(error)
        if time.monotonic() - started >= 5:  # 時間のかかった問い合わせを、run のログに残す
            print(f"{name}: 問い合わせに {time.monotonic() - started:.0f} 秒", flush=True)
    return values, errors


def write_values(record: dict) -> None:
    """検証される値から、Values.lean を書く。"""
    lines = ["import Spec", "/-! 検証される値。parse_claims.py が生成する。手で編集しない。 -/", "namespace Values", "open Spec"]
    for name, variable in record["variables"].items():
        if "unanswered" in variable.get("verified", {}):
            # LLM が答えなかった値は、値の代わりに、値の公理を置く
            lines.append(f"axiom {name} : {variable['type']}")
        elif "verified" in variable:
            lines.append(f"def {name} : {variable['type']} := {lean_literal(variable['type'], variable['verified']['value'])}")
    (LEAN / "Values.lean").write_text("\n".join(lines + ["end Values", ""]), encoding="utf-8")


def _needed(claim: dict) -> set[str]:
    """claim が使う、検証される値の名前。"""
    return {a["name"] for a in claim["arguments"]} - set(_given(claim)) | set(claim.get("received", {}).values())


def _statement(claim: dict) -> str:
    given = _given(claim)
    return " ".join([claim["id"]] + [given.get(argument["name"], argument["name"]) for argument in claim["arguments"]])


def _missing(record: dict, claim: dict, available: set[str]) -> list[str]:
    """claim が使う値のうち、無いもの。変数の順。"""
    return [name for name in record["variables"] if name in _needed(claim) - available]


def _binders(record: dict, names: list[str]) -> str:
    return " ".join(f"({name} : {record['variables'][name]['type']})" for name in names)


def _proof(record: dict, claim: dict) -> str:
    return f"{claim['id']}_axiom" if claim["kind"] == "axiom" or _unanswered(record, claim) else f"{claim['id']}_holds"


def _unanswered_reasons(record: dict, claim: dict) -> list[str]:
    """LLM の判定の行が使う値のうち、LLM が答えなかったものの理由。"""
    return [record["variables"][argument["name"]]["verified"]["unanswered"] for argument in claim["arguments"]
            if "unanswered" in record["variables"][argument["name"]].get("verified", {})] if claim["kind"] == "llm" else []


def _unanswered(record: dict, claim: dict) -> bool:
    """LLM が答えなかった行。検証不能の公理に置く。"""
    return bool(_unanswered_reasons(record, claim))


def _llm_judgement(record: dict, claim: dict) -> dict | None:
    """LLM の判定の行が使う、LLM の判定（verdict と reason）。値が取れていなければ None。"""
    for argument in claim["arguments"]:
        value = record["variables"][argument["name"]].get("verified", {}).get("value")
        if isinstance(value, dict) and "verdict" in value:
            return value
    return None


def _llm_could_not_decide(record: dict, claim: dict) -> bool:
    judgement = _llm_judgement(record, claim) if claim["kind"] == "llm" else None
    return judgement is not None and judgement["verdict"] == "inconclusive"


def candidates(record: dict, available: set[str]) -> list[str]:
    """各 claim の、真である定理と偽である（否定の）定理。通ったほうが判定になる。値が揃った claim だけを書く。"""
    claims = {claim["id"]: claim for claim in record["claims"]}
    axioms, leaves, derived = [], [], {}
    for claim in record["claims"]:
        name, statement = claim["id"], _statement(claim)
        missing = _missing(record, claim, available)
        # 値の無い導く claim も、値のある部分（前提か、値の比較）が偽なら、偽（A かつ B は、B が偽なら偽）。無い値は ∀ で受ける
        if missing and claim["kind"] == "derived":
            premises, compared = claim["premises"], claim.get("comparison", False)
            count = len(premises) + compared
            part = lambda n: "h" + ".2" * n + (".1" if n < count - 1 else "")
            refutations = [f"| exact (proved% {i}_fails) {' '.join(_missing(record, claims[i], available) + [part(n)])}" for n, i in enumerate(premises)]
            if compared:
                refutations.append(f"| exact absurd {part(count - 1)} (by decide +kernel)")
            derived[name] = [f"theorem {name}_fails : ∀ {_binders(record, missing)}, ¬ ({statement}) := fun {' '.join(missing)} h => by first "
                             + " ".join(refutations), f"#print axioms {name}_fails"]
            continue
        if missing:
            continue
        # LLM が決められなかった行は、真の定理も、偽の定理も書かない。その行に頼る claim は、ほかの前提が偽のときだけ、偽になる
        if _llm_could_not_decide(record, claim):
            continue
        if claim["kind"] == "axiom" or _unanswered(record, claim):
            # 公理は、検証される値に対してだけ宣言する
            axioms.append(f"axiom {name}_axiom : {statement}")
            leaves.append(f"#print axioms {name}_axiom")
        elif claim["kind"] == "derived":
            # 命題は、前提の「かつ」（comparison があれば、最後に値の比較が 1 つ付く）。真は、前提の証明を並べる。偽は、偽の前提が 1 つあれば足りる
            premises, compared = claim["premises"], claim.get("comparison", False)
            count = len(premises) + compared
            part = lambda n: "h" + ".2" * n + (".1" if n < count - 1 else "")
            proofs = [_proof(record, claims[i]) for i in premises] + ["by decide +kernel"] * compared
            refutations = [f"| exact (proved% {i}_fails) {' '.join(_missing(record, claims[i], available) + [part(n)])}" for n, i in enumerate(premises)]
            if compared:
                refutations.append(f"| exact absurd {part(count - 1)} (by decide +kernel)")
            derived[name] = [f"theorem {name}_holds : {statement} := " + (proofs[0] if count == 1 else "⟨" + ", ".join(proofs) + "⟩"),
                             f"theorem {name}_fails : ¬ ({statement}) := fun h => by first " + " ".join(refutations),
                             f"#print axioms {name}_holds", f"#print axioms {name}_fails"]
        else:
            leaves += [f"theorem {name}_holds : {statement} := by decide +kernel",
                       f"theorem {name}_fails : ¬ ({statement}) := by decide +kernel",
                       f"#print axioms {name}_holds", f"#print axioms {name}_fails"]
    # 導く claims は、lean_order の順（前提が先）に置く
    return axioms + leaves + [line for name in record["lean_order"] if name in derived for line in derived[name]]


def target_candidates(record: dict, available: set[str], names: set[str]) -> list[str]:
    """names の主張（ターゲット主張）の、真の定理と偽の定理の候補。前提の主張は、証明し直さず、Theorems.lean の定理を引く。"""
    pattern = re.compile(r"(?:theorem|#print axioms) (\w+)_(?:holds|fails)\b")
    return [line for line in candidates(record, available) if (match := pattern.match(line)) and match.group(1) in names]


def cited_names() -> list[str]:
    """Theorems.lean の、定理と公理の名前。ターゲット主張の定理と並べて公理を出させ、前提の判定を読む。"""
    return re.findall(r"^(?:theorem|axiom) ([\w.]+)", (LEAN / "Theorems.lean").read_text(encoding="utf-8"), re.M)


def read_axioms(lean_output: str) -> dict[str, list[str] | None]:
    """定理ごとの、依存する公理。証明が通らなかった定理は sorryAx に依存する。出力に無い定理は None。"""
    flat = re.sub(r"\s+", " ", lean_output)
    short = lambda name: name.removeprefix("Spec.")
    axioms = {short(name): [] for name in re.findall(r"'([\w.]+)' does not depend on any axioms", flat)}
    axioms |= {short(name): [short(axiom) for axiom in listed.split(", ")]
               for name, listed in re.findall(r"'([\w.]+)' depends on axioms: \[([^\]]*)\]", flat)}
    return axioms


def read_errors(lean_output: str, lean_file: str) -> dict[str, str]:
    """定理ごとの、Lean のエラーの文。lean_file は、Lean に渡したファイルの中身（エラーの行から、定理の名前を引く）。"""
    lines = lean_file.split("\n")
    errors: dict[str, str] = {}
    for number, message in re.findall(r"^[^\n:]+:(\d+):\d+: error: (.*?)(?=^[^\n:]+:\d+:\d+: |^'[\w.]+' (?:depends on axioms|does not depend on any axioms)|\Z)",
                                      lean_output, re.M | re.S):
        theorem = re.match(r"theorem ([\w.]+)", lines[int(number) - 1])
        if theorem:
            errors.setdefault(theorem.group(1), " ".join(message.split())[:300])
    return errors


def judge(record: dict, axioms: dict, errors: dict[str, str], lean_errors: dict[str, str]) -> dict[str, dict]:
    """claim ごとの結果。真か偽かは、通った定理で決まる。公理に置いた claim は、公理の種類を返す。

    errors は、取れなかった値の理由。lean_errors は、通らなかった定理の、Lean のエラーの文。"""
    declared = {f"{claim['id']}_axiom" for claim in record["claims"] if claim["kind"] == "axiom" or _unanswered(record, claim)}
    # LLM が答えなかった値の公理。その値を使う行の公理（検証不能）に含まれるので、依存する公理には並べない
    # Lean は、open した Values の名前を、Values. を付けずに出すことがある
    value_axioms = {form for name, variable in record["variables"].items() if "unanswered" in variable.get("verified", {})
                    for form in (name, f"Values.{name}")}
    allowed = set(record["axioms"]) | declared | value_axioms
    results = {}

    def passed(name: str) -> list[str] | None:
        used = axioms.get(name)
        return used if used is not None and "sorryAx" not in used and all(a in allowed for a in used) else None

    def why(name: str) -> str:
        used = axioms.get(name)
        if used is None:
            return "Lean の出力に、この定理が無い"
        undeclared = [a for a in used if a not in allowed and a != "sorryAx"]
        return "宣言されていない公理に頼る（" + "、".join(undeclared) + "）" if undeclared else lean_errors.get(name, "Lean のエラーの文が無い")

    for claim in record["claims"]:
        name = claim["id"]
        lacking = sorted(_needed(claim) & set(errors))
        if lacking and (used := passed(f"{name}_fails")) is not None:
            results[name] = {"status": "verified", "verdict": "偽", "axioms": sorted(set(used) - set(record["axioms"]) - value_axioms),
                             "lacking": "値が取れない: " + "、".join(f"{n}（{errors[n]}）" for n in lacking)}
        elif lacking:
            results[name] = {"status": "unverified", "reason": "値が取れない: " + "、".join(f"{n}（{errors[n]}）" for n in lacking)}
        elif _unanswered(record, claim):
            results[name] = {"status": "unverifiable", "axiom_kind": "unverifiable",
                             "axiom": f"{name}_axiom" if axioms.get(f"{name}_axiom") is not None else None,
                             "reason": "LLM の判定が取れない: " + "、".join(_unanswered_reasons(record, claim))}
        elif claim["kind"] == "axiom":
            # 検証器が無くて置いた公理は unverifiable、仕組みへの信頼として置いた公理は axiom
            results[name] = {"status": "unverifiable" if claim["axiom_kind"] == "unverifiable" else "axiom", "axiom_kind": claim["axiom_kind"],
                             "axiom": f"{name}_axiom" if axioms.get(f"{name}_axiom") is not None else None}
        elif (used := passed(f"{name}_holds")) is not None:
            results[name] = {"status": "verified", "verdict": "真", "axioms": sorted(set(used) - set(record["axioms"]) - value_axioms)}
        elif (used := passed(f"{name}_fails")) is not None:
            results[name] = {"status": "verified", "verdict": "偽", "axioms": sorted(set(used) - set(record["axioms"]) - value_axioms)}
        else:
            results[name] = {"status": "inconclusive"}
    # LLM as a judge の行は、機械的検証の真（verified）とは、別の枠（judged）にする。その行に頼る行にも、頼っていることを残す
    claims_by_id = {claim["id"]: claim for claim in record["claims"]}
    for name in record["lean_order"]:
        claim, result = claims_by_id[name], results[name]
        if claim["kind"] == "llm" and result["status"] == "verified":
            result["status"] = "judged"
        # LLM の判定が、same 以外のときは、LLM の理由を残す
        judgement = _llm_judgement(record, claim) if claim["kind"] == "llm" else None
        if judgement is not None and judgement["verdict"] != "same" and result["status"] in ("judged", "inconclusive"):
            result["reason"] = judgement["reason"]
        relied = sorted({i for premise in claim.get("premises", []) for i in ([premise] if results[premise]["status"] == "judged" else [])
                         + results[premise].get("reliesOnLlmJudgement", [])})
        if relied:
            result["reliesOnLlmJudgement"] = relied
    # inconclusive の理由: 成り立たなかった前提
    for claim in record["claims"]:
        result = results[claim["id"]]
        if result["status"] != "inconclusive" or "reason" in result:
            continue
        failed = [i for i in claim.get("premises", []) if not results[i].get("axiom") and results[i].get("verdict") != "真"]
        result["reason"] = ("成り立たなかった前提: " + "、".join(failed)) if failed else (
            f"真の定理も偽の定理も通らなかった。真の定理: {why(claim['id'] + '_holds')}。偽の定理: {why(claim['id'] + '_fails')}")
    return results


def write_theorems(record: dict, results: dict, available: set[str]) -> None:
    """判定が付いた命題を、真なら定理、偽なら否定の定理として Theorems.lean に書く。"""
    keep = {f"{name}_{'holds' if result['verdict'] == '真' else 'fails'}" for name, result in results.items() if "verdict" in result}
    lines = HEADER + ["/-! 各命題の判定。parse_claims.py が生成する。手で編集しない。 -/"]
    for line in candidates(record, available):
        theorem = re.match(r"theorem ([\w.]+)", line)
        if line.startswith("axiom ") or (theorem and theorem.group(1) in keep):
            lines.append(line)
    # 最後に言うこと（メインの claim が成り立つか）に、名前を付ける
    claims = {claim["id"]: claim for claim in record["claims"]}
    main = record["main_claim"]
    if "verdict" in results.get(main, {}):
        holds = results[main]["verdict"] == "真"
        statement, missing = _statement(claims[main]), _missing(record, claims[main], available)
        claimed = statement if holds else (f"∀ {_binders(record, missing)}, ¬ ({statement})" if missing else f"¬ ({statement})")
        lines.append(f"theorem main_claim : {claimed} := {main}_{'holds' if holds else 'fails'}")
    (LEAN / "Theorems.lean").write_text("\n".join(lines) + "\n", encoding="utf-8")
