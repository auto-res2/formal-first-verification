"""ターゲット主張。宣言した主張（C）の番号の一覧に頼って言う主張。検証器には問い合わせない。

命題は、頼る C の「かつ」。C の判定は、本番の検証の判定（Theorems.lean の定理）を引いて組み、C を証明し直さない。
論文は、ターゲット主張から組む。ターゲット主張 1 つに、文が 1 つ。判定は 2 段。
1 段目は、命題を Lean で判定する。agent は、ターゲット主張ごとに、命題を直した文（sentence）を書く。
2 段目は、文の条件（埋め込み以外の数は内容の式に出る数だけ、埋め込んだ値はその命題の C が使う値だけ、文の数は 1、文の照合が same）を、
ターゲット主張の式に足して、もう一度 Lean で判定する。文の照合は、LLM が、文が式の言うことだけを言っているかを照らす（形式化の忠実性検証）。
検証不能のターゲット主張（unverifiable）は、Lean の式を持たない。論文に、赤の文として出る。

agent が書くのは、番号、頼る C の番号の一覧（premises）、文。内容の式と、覆う主張（covers）は書けない。
宣言した主張（C01、C02、…）ごとに、ターゲット主張を、検証機構が必ず作る（番号は T と主張の番号。covers に主張の番号）。
形は、スキーマの判定で決まる。真なら、その主張に頼るだけ。偽なら、記録と読み取りの条件の R に頼り、偽の R の否定を言う。
メインの主張は、前提の C がすべて真で偽なら、同じ前提と、値の比較の否定。ほかで真でなければ、勝ち負けを言わず、
実験の前の予想だけ（宣言の L01 に頼り、予想した主張を predicted に持つ）。値が取れないなどで判定が無ければ、検証不能。
"""
import hashlib
import json
import re
import subprocess
from pathlib import Path

from ..schema.claims import DECLARED, SCHEMA, TARGET_CLAIMS, lean_literal
from . import agent_log, github, llm_judge, paper
from .lean_judge import _needed, _statement

SENTENCE_INSTRUCTION = """You check the sentences of a research paper. Each sentence belongs to one target claim of the study.

A target claim of kind "translation" has a Lean 4 proposition about verified values of the study, and the sentence translates it.
For each value, its type, its meaning and the verified value are given. The common definitions and the declarations give the types and declared values.
Judge whether the sentence states what the proposition states, and nothing more:
no fact, cause, comparison, scope or interpretation that the proposition does not state. The sentence may leave out part of the proposition.
The words that name a value may follow the meaning of the value. Values written in the sentence were inserted from the record.

A target claim of kind "prediction" has the proposition that the study declared, before the experiment, as its prediction.
Judge whether the sentence states this prediction as made before the experiment, and nothing more:
it must not state whether the prediction held, nor any measured value.

A target claim of kind "unverifiable" has no proposition: the study could not verify it, for the reason given.
Judge whether the sentence states no number, measured fact, comparison or relation that would need verification, and does not contradict the record.
General explanations, motivation and statements that something could not be verified are allowed.

Answer with one JSON object and nothing else. It has one entry for each target claim, keyed by its id:
{"T01": {"verdict": "...", "reason": "..."}, "T02": {...}}
Each verdict is "same", "different", or "inconclusive".
- same: the sentence passes the judgement for its kind. Leave the reason empty.
- different: it does not. The reason names what the sentence states that it should not, in one short sentence.
- inconclusive: what is shown is not enough to decide. The reason says what is missing."""
# 文の中の TeX の逃がし。LLM には、元の字で見せる
UNESCAPED = re.compile(r"\\([_%&#$])")
SENTENCE_QUESTION_LENGTH = 40000
# pLaTeX で組めない字
PLATEX_REPLACEMENTS = {"⁻": "^-", "⁹": "9"}
# 文の条件の値の型。2 段目で、ターゲット主張の式に足す
SENTENCE_CHECK_TYPE = """structure SentenceCheck where
  writtenNumbers : List String
  propositionNumbers : List String
  embeddedValues : List String
  targetValues : List String
  sentenceCount : ℕ
  fidelity : String"""
SENTENCE_FIELDS = re.findall(r"^  (\w+) : (.+)$", SENTENCE_CHECK_TYPE, re.M)
# 論文全体の条件。PDF のビルドの後に、命令 verify_target_paper が判定する
PAPER_CHECK_TYPE = """structure TargetPaperCheck where
  sourceMatchesBuildCommit : Bool
  schemaMatchesVerificationOutput : Bool
  targetClaimsMatchVerificationOutput : Bool
  embeddedValueChecksums : List (String × String)
  schemaValueChecksums : List (String × String)
  linkChecksums : List (String × String)
  sourceLineChecksums : List (String × String)
  declaredClaims : List String
  coveredClaims : List String
  judgedTargets : List String
  currentTargets : List String
  falseTargets : List String
  negatedTargets : List String
  mainRewriteCount : ℕ"""
PAPER_CHECK_PROPOSITION = """abbrev TP01 (targetPaperCheck : TargetPaperCheck) : Prop :=
  targetPaperCheck.sourceMatchesBuildCommit = true ∧ targetPaperCheck.schemaMatchesVerificationOutput = true ∧
  targetPaperCheck.targetClaimsMatchVerificationOutput = true ∧
  targetPaperCheck.embeddedValueChecksums = targetPaperCheck.schemaValueChecksums ∧
  targetPaperCheck.linkChecksums = targetPaperCheck.sourceLineChecksums ∧
  (∀ c ∈ targetPaperCheck.declaredClaims, c ∈ targetPaperCheck.coveredClaims) ∧
  (∀ t ∈ targetPaperCheck.judgedTargets, t ∈ targetPaperCheck.currentTargets) ∧
  (∀ t ∈ targetPaperCheck.falseTargets, t ∈ targetPaperCheck.negatedTargets) ∧
  targetPaperCheck.mainRewriteCount = 0"""
PAPER_CHECK_EXPLANATION = ("論文のビルドの run の論文は、その commit のターゲット主張とスキーマから組んだものと同じで、スキーマは本番の検証の出力のままで、"
                           "ターゲット主張は判定の出力のままで、"
                           "埋め込みの値とリンクはスキーマと同じ。宣言した主張は、すべて論文の文が覆い、一度判定したターゲット主張は消えておらず、"
                           "内容の式が偽のターゲット主張は、論文に否定が書かれている。main の書き換え（force push）と削除は無い。")
PAPER_CHECK = TARGET_CLAIMS.with_name("target_paper_check.json")
BUILD_WORKFLOW, BUILD_ARTIFACT = "build_target_paper.yml", "target-paper"
VERIFY_WORKFLOW, VERIFY_ARTIFACT = "verify_target_claims.yml", "verified-target-claims"
RECORDING_CONDITIONS = ("artifact への記録条件", "artifact からの読み取り条件")
# 検証機構が作るターゲット主張の欄。agent の書いた欄（文など）は残す
GENERATED_FIELDS = ("covers", "premises", "content_proposition", "predicted", "unverifiable", "explanation")
# agent の書くターゲット主張に、あってはならない欄。T に C 以外の中身を入れさせず、宣言した主張を覆ったことにさせない
MECHANISM_FIELDS = ("covers", "content_proposition", "predicted", "negates")
DECLARATION = re.compile(r"(?<![\w.])([A-Z]\d+)\.value\b")


def with_target_claims(record: dict, targets: list[dict], checks: dict[str, dict]) -> dict:
    """スキーマに、ターゲット主張を、導く主張として足したもの。命題は、頼る主張の「かつ」の最後に、内容の式が付く。

    checks（ターゲット主張の番号 → 文の条件の値）にあるものは、その文の条件を、内容の式に足す（2 段目）。検証不能のターゲット主張は、足さない。"""
    claims = {claim["id"]: claim for claim in record["claims"]}
    variables = record["variables"] | {f"sentence{name}": {"type": "SentenceCheck", "meaning": f"{name} の文の条件", "verified": {"value": check}}
                                       for name, check in checks.items()}
    added = []
    for target in targets:
        if "unverifiable" in target:
            continue
        name, premises, content = target["id"], target.get("premises", []), target.get("content_proposition")
        unknown = [premise for premise in premises if premise not in claims]
        if name in claims or unknown or not (premises or content):
            raise ValueError(f"{name}: 番号がスキーマの主張と重なる、頼る主張がスキーマに無い（{unknown}）、または、頼る主張も内容の式も無い")
        if name in checks:
            sentence = f"sentence{name}"
            condition = (f"(∀ n ∈ {sentence}.writtenNumbers, n ∈ {sentence}.propositionNumbers) ∧ "
                         f"(∀ v ∈ {sentence}.embeddedValues, v ∈ {sentence}.targetValues) ∧ "
                         f"{sentence}.sentenceCount = 1 ∧ {sentence}.fidelity = \"same\"")
            content = f"({content}) ∧ {condition}" if content else condition
        # 内容の式が使う値。点の後ろの名前は、項目の名前なので、数えない
        used = set(re.findall(r"(?<![\w.])\w+", content or "")) & set(variables)
        needed = used.union(*(_needed(claims[premise]) for premise in premises))
        arguments = [{"name": variable, "type": variables[variable]["type"]} for variable in variables if variable in needed]
        binders = "".join(f" ({argument['name']} : {argument['type']})" for argument in arguments)
        parts = [_statement(claims[premise]) for premise in premises] + ([f"({content})"] if content else [])
        added.append({"id": name, "kind": "derived", "premises": premises, "comparison": bool(content), "arguments": arguments,
                      "explanation": target.get("explanation", ""), "proposition": f"abbrev {name}{binders} : Prop :=\n  " + " ∧\n  ".join(parts)})
    return record | {"variables": variables, "claims": record["claims"] + added, "lean_order": record["lean_order"] + [claim["id"] for claim in added]}


def sentence_definitions(checks: dict[str, dict]) -> list[str]:
    """2 段目の、文の条件の型と値（Lean）。Targets.lean の、ターゲット主張の命題の前に置く。"""
    value = lambda check: "{ " + ", ".join(f"{field} := {lean_literal(kind, check[field])}" for field, kind in SENTENCE_FIELDS) + " }"
    return [SENTENCE_CHECK_TYPE] + [f"def sentence{name} : SentenceCheck := {value(check)}" for name, check in checks.items()] if checks else []


def _comparison(claim: dict) -> str:
    """導く主張の、最後の値の比較（前提の「かつ」の後ろ）。"""
    return re.split(r" ∧\n  (?! )", claim["proposition"])[-1].strip()


def declared_targets(record: dict, results: dict[str, dict]) -> list[dict]:
    """宣言した主張ごとに、必ず作るターゲット主張。record は命題の引数を読み足したスキーマ、results はスキーマの判定。"""
    claims = {claim["id"]: claim for claim in record["claims"]}
    verdict = lambda identifier: results.get(identifier, {}).get("verdict")
    made = []
    for claim in record["claims"]:
        name, result = claim["id"], results.get(claim["id"], {})
        if not DECLARED.fullmatch(name):
            continue
        target = {"id": f"T{name}", "covers": name}
        if result.get("verdict") == "真":
            made.append(target | {"premises": [name], "explanation": claim["explanation"].split("\n")[0]})
            continue
        if name == record["main_claim"]:
            # 前提の C がすべて真なら、偽は値の比較のせい。ほかは、勝ち負けを言えないので、実験の前の予想だけ（宣言の L01 に頼る）
            if result.get("verdict") == "偽" and all(verdict(premise) == "真" for premise in claim["premises"]):
                made.append(target | {"premises": claim["premises"], "content_proposition": f"¬ ({_comparison(claim)})",
                                      "explanation": f"{name} の値の比較が成り立たない"})
            else:
                made.append(target | {"premises": ["L01"], "predicted": name, "explanation": f"{name} は、実験の前に宣言した予想"})
            continue
        if result.get("verdict") != "偽":
            lacking = re.findall(r"(\w+)（", result.get("reason", ""))
            made.append(target | {"unverifiable": f"{name} は {paper.WORDS[paper.kind(result)] if result else '未判定'}"
                                  + (f"（{'、'.join(lacking)}）" if lacking else "")})
            continue
        # 偽: 偽の工程をたどって、偽の行の否定（偽の前提が無ければ、値の比較の否定）。頼るのは、真の工程と、たどった所の、真の記録と読み取りの条件
        negations, kept = [], [premise for premise in claim["premises"] if claims[premise]["kind"] == "derived" and verdict(premise) == "真"]

        def walk(identifier: str) -> None:
            rows = claims[identifier]["premises"]
            for premise in rows:
                if claims[premise]["kind"] == "derived" and verdict(premise) == "偽":
                    walk(premise)
                elif claims[premise]["kind"] != "derived" and verdict(premise) == "偽":
                    negations.append(f"¬ ({_statement(claims[premise])})")
                elif verdict(premise) == "真" and claims[premise].get("condition") in RECORDING_CONDITIONS:
                    kept.append(premise)
            if claims[identifier].get("comparison") and not any(verdict(premise) == "偽" for premise in rows):
                negations.append(f"¬ ({_comparison(claims[identifier])})")

        walk(name)
        if not negations:
            made.append(target | {"unverifiable": f"{name} は偽。偽の行も、偽の値の比較も見つからない"})
            continue
        made.append(target | {"premises": list(dict.fromkeys(kept)), "content_proposition": " ∧ ".join(dict.fromkeys(negations)),
                              "explanation": f"{name} の宣言と違った所"})
    return made


def merged(targets: list[dict], generated: list[dict]) -> list[dict]:
    """ターゲット主張のファイルの並びに、検証機構が作るターゲット主張を入れる。作る欄は作り直し、agent の書いた欄は残す。

    agent の書いたターゲット主張に、検証機構の欄があるか、宣言した主張でない前提があれば、止める。"""
    made, declared = {target["id"]: target for target in generated}, {target["covers"] for target in generated}
    for target in targets:
        forbidden = [key for key in MECHANISM_FIELDS if key in target]
        undeclared = [premise for premise in target.get("premises", []) if premise not in declared]
        if target["id"] not in made and (forbidden or undeclared):
            raise ValueError(f"{target['id']}: agent の書くターゲット主張に、検証機構の欄（{forbidden}）か、宣言した主張でない前提（{undeclared}）がある")
    kept = [{key: value for key, value in target.items() if key not in GENERATED_FIELDS} | made.pop(target["id"])
            if target["id"] in made else target for target in targets]
    return kept + list(made.values())


def target_values(record: dict, target: dict) -> list[str]:
    """文に埋め込んでよい名前。頼る主張（検証不能のものは、覆う主張）と、その下の行が使う値と宣言の番号、内容の式に出る値と宣言の番号。

    予想のターゲット主張は、ほかに、予想した主張の値の比較に出る宣言の番号（測った値は、予想の文に書かない）。record は、命題の引数を読み足したスキーマ。"""
    claims = {claim["id"]: claim for claim in record["claims"]}
    roots = [target["covers"]] if "unverifiable" in target and "covers" in target else target.get("premises", [])
    rows = list({row["id"]: row for root in roots for row in paper.under(record, root)}.values())
    content = target.get("content_proposition") or ""
    names = set().union(*(_needed(row) for row in rows)) | {value.split(".")[0] for row in rows for value in row.get("declared", {}).values()}
    names |= set(re.findall(r"(?<![\w.])\w+", content)) & set(record["variables"])
    names |= set(DECLARATION.findall(content + (_comparison(claims[target["predicted"]]) if "predicted" in target else "")))
    return sorted(names)


def sentence_values(record: dict, target: dict) -> dict:
    """文の条件の値。文の数は「。」の数。"""
    return {"writtenNumbers": paper.written_numbers(target["sentence"]), "propositionNumbers": paper.NUMBER.findall(target.get("content_proposition") or ""),
            "embeddedValues": paper.embedded_names(target["sentence"]), "targetValues": target_values(record, target),
            "sentenceCount": target["sentence"].count("。"), "fidelity": target["sentence_check"]["verdict"]}


def passes(condition: dict) -> bool:
    """文の条件を満たすか（Lean の式と同じ中身）。Lean の式を持たない、検証不能の文に使う。"""
    return (set(condition["writtenNumbers"]) <= set(condition["propositionNumbers"]) and set(condition["embeddedValues"]) <= set(condition["targetValues"])
            and condition["sentenceCount"] == 1 and condition["fidelity"] == "same")


def _filled(schema_text: str, sentence: str) -> str:
    """文の埋め込みを、スキーマの値の字にしたもの。"""
    text = paper.USE.sub(lambda use: " ".join(shown for shown, _ in paper.embedding(schema_text, use.group(1))[0]), sentence)
    return UNESCAPED.sub(r"\1", text)


def _shown(record: dict, target: dict) -> str:
    """LLM に見せる式。内容の式があれば、それ。予想のものは、予想した主張の命題。
    ほかは、頼る主張（検証不能のものは、覆う主張）の命題と、その下の行の命題。"""
    content = target.get("content_proposition") if "unverifiable" not in target else None
    if content:
        return content
    claims = {claim["id"]: claim for claim in record["claims"]}
    if "predicted" in target:
        return claims[target["predicted"]]["proposition"]
    parts = []
    for premise in [target["covers"]] if "unverifiable" in target else target["premises"]:
        parts += [claims[premise].get("definitions"), claims[premise]["proposition"]]
        parts += [claims[row]["proposition"] for row in claims[premise].get("premises", []) if claims[row]["kind"] != "derived"]
    return "\n".join(filter(None, parts))


def sentence_question(record: dict, schema_text: str, targets: list[dict]) -> str:
    """LLM に見せるもの。共通の記号と、ターゲット主張ごとの、式、使う値（型、意味、値）、参照する宣言、文。検証不能のものは、理由と文。

    record は、スキーマ（検証された値つき）。文の埋め込みは、値にして見せる。"""
    claims = {claim["id"]: claim for claim in record["claims"]}
    declarations = {entry["id"]: entry["lean"] for entry in record["declarations"]}
    parts = ["Common definitions (Lean 4):\n\n" + record["preamble"]]
    for target in targets:
        sentence = f"Sentence: {_filled(schema_text, target['sentence'])}"
        # 宣言した主張ごとの検証不能のものは、覆う主張の式を直した文（論文では赤）
        if "unverifiable" in target and "covers" not in target:
            parts.append("\n".join([f"Target claim {target['id']} (unverifiable: {target['unverifiable']})", sentence]))
            continue
        shown = _shown(record, target)
        content = target.get("content_proposition") if "unverifiable" not in target else None
        content = _comparison(claims[target["predicted"]]) if "predicted" in target else content
        # C の一覧だけのものは、内容の式が無いので、文に埋め込んだ値も見せる
        embedded = set(paper.embedded_names(target["sentence"]))
        used = [name for name in record["variables"] if name in embedded or re.search(rf"(?<![\w.]){re.escape(name)}(?!\w)", content or "")]
        rows = [claims[name] for name in re.findall(r"^abbrev (\w+)", shown, re.M) if name in claims]
        referred = sorted(set(re.findall(r"(?<![\w.])([A-Z]\d\d)\.value\b", shown))
                          | {value.split(".")[0] for row in rows for value in row.get("declared", {}).values()})
        lines = [f"Target claim {target['id']} ({'prediction' if 'predicted' in target else 'translation'})", f"Proposition (Lean 4):\n{shown}"]
        lines += ["Values (name : type, meaning, value):"] + [
            f"- {name} : {record['variables'][name]['type']}, {record['variables'][name]['meaning']}, "
            + json.dumps(record["variables"][name].get("verified", {}).get("value"), ensure_ascii=False)[:llm_judge.SHOWN_VALUE_LENGTH]
            for name in used] if used else []
        lines += [f"Declaration {identifier} (Lean 4):\n{declarations[identifier]}" for identifier in referred if identifier in declarations]
        parts.append("\n".join(lines + [sentence]))
    return "\n\n".join(parts)


def check_sentences(record: dict, schema_text: str, targets: list[dict], model: str) -> dict:
    """文の照合。ターゲット主張ごとの判定と理由（verdicts）と、LLM の名前、指示の文のハッシュ値、返答そのもの（組ごと）。

    問いが長いと、LLM が時間内に答えないので、問いが SENTENCE_QUESTION_LENGTH 字までになるよう、ターゲット主張を組に分けて聞く。"""
    groups = [[]]
    for target in targets:
        if groups[-1] and len(sentence_question(record, schema_text, groups[-1] + [target])) > SENTENCE_QUESTION_LENGTH:
            groups.append([])
        groups[-1].append(target)
    verdicts, responses = {}, []
    for group in groups:
        answer = llm_judge._answer(model, SENTENCE_INSTRUCTION, sentence_question(record, schema_text, group))
        responses.append(answer)
        judgement = llm_judge.read_answer(answer, tuple(target["id"] for target in group))
        verdicts |= {viewpoint["name"]: {"verdict": viewpoint["verdict"], "reason": viewpoint["reason"]} for viewpoint in judgement["viewpoints"]}
    return {"model": model, "instructionSha256": hashlib.sha256(SENTENCE_INSTRUCTION.encode()).hexdigest(), "responses": responses, "verdicts": verdicts}


def in_paper(target: dict) -> bool:
    """論文に出すか。真のターゲット主張（2 段目の判定。文の条件を含む）と、文の条件を満たす、検証不能の文。"""
    if "sentence_condition" not in target:
        return False
    return passes(target["sentence_condition"]) if "unverifiable" in target else target["result"].get("verdict") == "真"


def _tex(text: str) -> str:
    for letter, replacement in PLATEX_REPLACEMENTS.items():
        text = text.replace(letter, replacement)
    return "".join(paper.ESCAPES.get(letter, letter) for letter in text)


def _word(result: dict) -> str:
    """判定の言葉。LLM as a judge の真は、そう書く。"""
    return paper.WORDS[paper.kind(result)] + ("（LLM as a judge）" if result.get("status") == "judged" else "")


def _excluded_because(target: dict) -> str:
    """論文に出さない理由。"""
    first = target.get("content_result", {})
    if "unverifiable" not in target and first.get("verdict") != "真":
        return "Lean: " + (_word(first) if first else "未判定") + (f"（{first['reason'].removeprefix('値が取れない: ')}）" if first.get("reason") else "")
    if "sentence" not in target:
        return "文が無い"
    check = target.get("sentence_check", {})
    checked = f"文の照合: {check.get('verdict', '無い')}" + (f"（{check['reason']}）" if check.get("reason") else "")
    if "sentence_condition" not in target:
        return checked
    condition = target["sentence_condition"]
    outside = [name for name in condition["embeddedValues"] if name not in condition["targetValues"]]
    conditions = (f"埋め込み以外の数: {'、'.join(condition['writtenNumbers']) or 'なし'}。命題の C の値でない埋め込み: {'、'.join(outside) or 'なし'}。"
                  f"文の数: {condition['sentenceCount']}。{checked}")
    return conditions if "unverifiable" in target else f"文の条件が通らない。{conditions}"


def _tree(claims: dict, target: dict) -> list[str]:
    """ターゲット主張の、証明のツリー。根は内容の式と文の条件、その下に、頼る主張を、前提をたどって並べる。行ごとに、判定と、説明の 1 行目。"""
    def line(depth: int, tex: str) -> str:
        return f"\\par\\noindent\\hangindent={(depth + 1) * 1.5}em\\hspace*{{{depth * 1.5}em}}{tex}"

    def walk(name: str, depth: int) -> list[str]:
        claim = claims[name]
        return ([line(depth, f"{name} {_tex(_word(claim['result']))}: {_tex(claim['explanation'].split(chr(10))[0])}")]
                + [row for premise in claim.get("premises", []) for row in walk(premise, depth + 1)])

    content, check, condition = target.get("content_proposition"), target["sentence_check"], target["sentence_condition"]
    root = f"内容の式 \\texttt{{{_tex(content).replace('/', '/' + chr(92) + 'allowbreak{}')}}}" if content else (
        f"{target['predicted']} を予想した（宣言に頼る）" if "predicted" in target else "頼る主張が成り立つ")
    numbers, embedded = "、".join(condition["writtenNumbers"]) or "なし", "、".join(condition["embeddedValues"]) or "なし"
    return ([line(0, f"{target['id']} {_tex(_word(target['result']))}: {root}"),
             line(1, _tex(f"文の条件: 埋め込み以外の数 {numbers}（内容の式に出る数だけ）、埋め込み {embedded}（命題の C の値だけ）、"
                          f"文の数 {condition['sentenceCount']}、文の照合 {check['verdict']}"))]
            + [row for premise in target["premises"] for row in walk(premise, 1)])


def _outline(stored: dict) -> list[str]:
    """論文の並びの、ターゲット主張の番号。要旨、節の順。"""
    return stored["paper"].get("abstract", []) + [identifier for section in stored["paper"]["sections"] for identifier in section["targets"]]


def paper_sources(record: dict, stored: dict) -> tuple[str, str]:
    """論文と、開発用の版の、LaTeX。論文には、論文に出すターゲット主張の文を、並びの順に置く（真の文と、検証不能の文）。

    要旨（abstract）の並びがあれば、要旨にも、同じ形で文を置く。参考文献（references）は、並びの順に置く（LaTeX。値は埋め込み）。
    開発用の版では、文の終わりに番号を付ける。真の文は、番号から証明のツリー（付録）に飛ぶ。検証不能の文は、暗い赤にして、理由を付ける。
    論文に出さなかったターゲット主張は、付録の最後に、理由と並べる。"""
    targets, claims = {target["id"]: target for target in stored["target_claims"]}, {claim["id"]: claim for claim in record["claims"]}
    head = ["\\documentclass[twocolumn]{jarticle}", "\\usepackage{jsaiac}", "\\usepackage[dvipdfmx,hidelinks]{hyperref}", "\\input{values}",
            f"\\title{{\\jtitle{{{_tex(stored['paper']['title'])}}}}}", "\\author{}", "\\affiliate{}"]
    review_head = head[:3] + ["\\usepackage[dvipdfmx]{color}", "\\definecolor{unbackedsentence}{rgb}{0.54,0.01,0.01}"] + head[3:]
    trees, number = [], 0

    def sentences(identifiers: list[str]) -> tuple[list[str], list[str]]:
        nonlocal number
        main_part, review_part = [], []
        for identifier in [identifier for identifier in identifiers if in_paper(targets[identifier])]:
            number += 1
            target = targets[identifier]
            main_part.append(target["sentence"])
            if "unverifiable" in target:
                review_part.append(f"\\textcolor{{unbackedsentence}}{{{target['sentence']}\\textsuperscript{{{number}}}"
                                   f"（{identifier}。検証不能: {_tex(target['unverifiable'])}）}}")
                continue
            review_part.append(f"{target['sentence']}\\textsuperscript{{\\hyperlink{{tree-{identifier}}}{{{number}}}}}")
            # 要旨と本文の両方に出る文は、ツリーを 1 つだけ置く
            if f"\\hypertarget{{tree-{identifier}}}{{}}" not in "".join(trees):
                trees.extend([f"\\hypertarget{{tree-{identifier}}}{{}}\\subsection*{{文 {number}（{identifier}）}}"] + _tree(claims, target))
        return main_part, review_part

    abstract = sentences(stored["paper"].get("abstract", []))
    main, review = [], []
    for section in stored["paper"]["sections"]:
        main_part, review_part = sentences(section["targets"])
        if main_part:
            main += [f"\\section{{{_tex(section['heading'])}}}"] + main_part
            review += [f"\\section{{{_tex(section['heading'])}}}"] + review_part
    references = stored["paper"].get("references", [])
    bibliography = (["", "\\begin{thebibliography}{9}"] + [f"\\bibitem{{r{n}}} {text}" for n, text in enumerate(references, 1)]
                    + ["\\end{thebibliography}"]) if references else []
    outline = set(_outline(stored))
    excluded = [target for target in stored["target_claims"] if not (target["id"] in outline and in_paper(target))]
    # 要旨は、jsaiac.sty が \\maketitle の前に箱に組む
    document = lambda preamble, summary, body: "\n".join(
        preamble + ["\\begin{document}"] + (["\\begin{abstract}"] + summary + ["\\end{abstract}"] if summary else [])
        + ["\\maketitle", ""] + body + ["", "\\end{document}", ""])
    appendix = ["", "\\clearpage", "\\onecolumn", "{\\footnotesize"]
    appendix += ["\\section*{証明のツリー}"] + trees if trees else []
    appendix += ["\\section*{論文に出さなかったターゲット主張}"] + [
        f"\\par\\noindent {target['id']}: {_tex(_excluded_because(target) if target['id'] in outline else '論文の並びに無い')}" for target in excluded] if excluded else []
    return document(head, abstract[0], main + bibliography), document(review_head, abstract[1], review + bibliography + appendix + ["\\par}"])


def write_paper(main_path: str, review_path: str) -> None:
    """命令 target_paper。ターゲット主張のファイルと、スキーマから、論文と、開発用の版の LaTeX を書く。"""
    main, review = paper_sources(json.loads(SCHEMA.read_text(encoding="utf-8")), json.loads(TARGET_CLAIMS.read_text(encoding="utf-8")))
    Path(main_path).write_text(main, encoding="utf-8")
    Path(review_path).write_text(review, encoding="utf-8")


def _latest_run(repository: str, workflow: str, wanted, missing: str) -> dict:
    runs = json.loads(github._gh("api", f"repos/{repository}/actions/workflows/{workflow}/runs?branch={github.BRANCH}&per_page=100"))["workflow_runs"]
    found = [run for run in runs if wanted(run)]
    if not found:
        raise ValueError(missing)
    return found[0]


def judged_history(commit: str) -> tuple[set[str], set[str]]:
    """commit までの git の履歴で、ターゲット主張のファイルに、一度でも判定が書かれたターゲット主張と、内容の式を持ち、一度でも 1 段目が偽だったもの。

    C の一覧だけのターゲット主張の偽は、偽の C の、宣言した主張ごとのターゲット主張が言うので、数えない。"""
    path = TARGET_CLAIMS.as_posix()
    commits = subprocess.run(["git", "log", "--format=%H", commit, "--", path], check=True, capture_output=True, text=True).stdout.split()
    judged, false = set(), set()
    for sha in commits:
        stored = json.loads(subprocess.run(["git", "show", f"{sha}:{path}"], check=True, capture_output=True, text=True).stdout)
        judged |= {target["id"] for target in stored["target_claims"] if "result" in target or "content_result" in target}
        false |= {target["id"] for target in stored["target_claims"]
                  if "content_proposition" in target and target.get("content_result", {}).get("verdict") == "偽"}
    return judged, false


def paper_check(repository: str, verification_repository: str) -> dict:
    """ターゲット主張の論文のビルドの、成功した最新の run の artifact を、その run の commit（buildCommit）のファイルと照らした結果。

    sourceMatchesBuildCommit は、ビルドに使った論文のファイルが、その commit のターゲット主張とスキーマから組んだものと同じか。
    schemaMatchesVerificationOutput は、その commit のスキーマが、本番の検証（verify_claims.yml）の、終わった最新の run の出力と同じか。
    本番の検証の run は、verification_repository のもの（ほかの研究の検証の出力から、論文を組み直すとき、そのリポジトリ）。
    targetClaimsMatchVerificationOutput は、その commit のターゲット主張のファイルが、ターゲット主張の判定の、最新の run の出力と同じか。
    埋め込みの値とリンクのチェックサムは、論文の照合（paper.paper_check）と同じ作り方。
    declaredClaims は宣言した主張、coveredClaims は論文に出すターゲット主張が覆う主張。judgedTargets は git の履歴で一度でも判定の付いた
    ターゲット主張、currentTargets は今のもの。falseTargets は git の履歴で一度でも内容（1 段目）が偽だったもの、
    negatedTargets は、論文に出す文の内容の式が、その内容の式の否定 ¬ (…) であるもの。
    mainRewriteCount は、main の書き換え（force push）と削除の数（GitHub の操作の記録）。履歴を書き換えると、判定の履歴を消せるため。"""
    build = _latest_run(repository, BUILD_WORKFLOW, lambda run: run["conclusion"] == "success", "成功した、ターゲット主張の論文のビルドの run が無い")
    archive = github._artifact(repository, build["id"], BUILD_ARTIFACT)
    files = {Path(name).name: archive.read(name).decode() for name in archive.namelist() if name.endswith(".tex")}
    commit = build["head_sha"]
    schema_text = paper._committed(repository, commit, SCHEMA.as_posix())
    stored_text = paper._committed(repository, commit, TARGET_CLAIMS.as_posix())
    record, stored = json.loads(schema_text), json.loads(stored_text)
    built, address = files["main.tex"], paper.schema_address(repository, commit)
    names = paper.used_names(built)
    defined = dict(paper.DEFINED.findall(files[paper.VALUES_FILE]))
    built_parts = {name: paper._parts(defined[name]) if name in defined else ("（定義が無い）", "") for name in names}
    expected = {}
    for name in names:
        try:
            expected[name] = paper._parts(paper._body(schema_text, name, address))
        except (KeyError, ValueError, StopIteration):
            expected[name] = ("（スキーマに無い）", "")
    verification = _latest_run(repository, VERIFY_WORKFLOW, lambda run: run["status"] == "completed", "終わった、ターゲット主張の判定の run が無い")
    verified = github._artifact(repository, verification["id"], VERIFY_ARTIFACT)
    verified_text = verified.read(next(name for name in verified.namelist() if name.endswith(TARGET_CLAIMS.name))).decode()
    targets = stored["target_claims"]
    by_id, (judged, false) = {target["id"]: target for target in targets}, judged_history(commit)
    shown = [by_id[identifier] for identifier in _outline(stored) if in_paper(by_id[identifier])]
    shown_contents = {target.get("content_proposition") for target in shown}
    activities = [activity for page in json.loads(github._gh("api", "--paginate", "--slurp", f"repos/{repository}/activity?ref={github.BRANCH}&per_page=100"))
                  for activity in page]
    texts = {"embeddedValues": [(name, built_parts[name][0]) for name in names], "schemaValues": [(name, expected[name][0]) for name in names],
             "links": [(name, built_parts[name][1]) for name in names], "sourceLines": [(name, expected[name][1]) for name in names]}
    return {"buildRun": build["id"], "buildCommit": commit, "verificationRun": verification["id"],
            "sourceMatchesBuildCommit": built == paper_sources(record, stored)[0],
            "schemaMatchesVerificationOutput": schema_text == paper._verification_output(verification_repository, "full"),
            "targetClaimsMatchVerificationOutput": stored_text == verified_text,
            **texts, "embeddedValueChecksums": paper._checksums(texts["embeddedValues"]), "schemaValueChecksums": paper._checksums(texts["schemaValues"]),
            "linkChecksums": paper._checksums(texts["links"]), "sourceLineChecksums": paper._checksums(texts["sourceLines"]),
            "declaredClaims": [claim["id"] for claim in record["claims"] if DECLARED.fullmatch(claim["id"])],
            "coveredClaims": sorted({target["covers"] for target in shown if "covers" in target}),
            "judgedTargets": sorted(judged), "currentTargets": [target["id"] for target in targets], "falseTargets": sorted(false),
            "negatedTargets": sorted(target["id"] for target in targets if target.get("content_proposition")
                                     and f"¬ ({target['content_proposition']})" in shown_contents),
            "mainRewriteCount": agent_log.rewrite_count(activities)}


def paper_check_record(check: dict, axioms: list[str]) -> dict:
    """論文全体の条件の主張（TP01）と、その値だけのスキーマ。axioms は、スキーマで許す公理（propext など）。"""
    claim = {"id": "TP01", "kind": "", "arguments": [{"name": "targetPaperCheck", "type": "TargetPaperCheck"}],
             "explanation": PAPER_CHECK_EXPLANATION, "proposition": PAPER_CHECK_PROPOSITION}
    variable = {"type": "TargetPaperCheck", "meaning": "ターゲット主張の論文のビルドの run を、その commit のファイルと照らした結果", "verified": {"value": check}}
    return {"preamble": PAPER_CHECK_TYPE, "declarations": [], "axioms": axioms, "variables": {"targetPaperCheck": variable},
            "claims": [claim], "lean_order": ["TP01"]}
