"""LLM as a judge。機械的検証が見ていない所を、LLM に、観点ごとに判定させる。実験コード（仕様 S と照らす）と、論文（スキーマと照らす）。

実験コード: 機械的検証（型、値の範囲、構成、振る舞い）が見ていない所を見る。

観点は 5 つ。構成の検証が回したもの、データ固有の分岐、データリーク、評価結果による選択、その他。
判定は、観点ごとに same（仕様 S に反していない）、different（反している）、inconclusive（決められない）。same 以外は、理由が付く。
全体の判定は、1 つでも different なら different。そうでなく、1 つでも inconclusive なら inconclusive。それ以外は same。
LLM に見せるのは、仕様 S、宣言した呼び出し、工程の関数とそこから使う自前の関数、工程をつなぐ部分のファイル、構成の検証が回した項目。
判定は、機械的検証とは別の枠で残す。宣言した引数が、実際に渡されたかは、ここでは見ない（宣言と、観測した呼び出しを比べる行が、別にある）。
LLM は、Vercel の AI Gateway（鍵は VERCEL_AI_GATEWAY_API_KEY）か、RIKYU（名前を「rikyu/<名前>」と書く。鍵は RIKYU_API_KEY）で呼ぶ。

論文: 機械的検証（埋め込みの値、リンク、埋め込み以外の数、メインの主張の判定と真でない主張の番号）が見ていない所を見る。
観点は 5 つ。手法と設定の記述、結果の記述、検証の記述、スキーマに無い主張、その他。判定の形は、実験コードと同じ。
LLM に見せるのは、埋め込みを書く文字に置き換えた論文のファイルと、スキーマのうち、共通の記号、宣言、仕様 S、メインの主張の下の主張の命題と結果、
検証された値とその意味。主張の説明の文は、見せない。
"""
import ast
import hashlib
import json
import os
import re
import urllib.request
from pathlib import Path

from ..schema import claims
from ..schema.claims import SCHEMA
from . import code_reading, configuration, github, paper, types

GATEWAY = "https://ai-gateway.vercel.sh/v1/chat/completions"
GATEWAY_KEY = "VERCEL_AI_GATEWAY_API_KEY"
# LLM の名前の頭で、呼ぶ先を決める。「rikyu/<名前>」は RIKYU、それ以外は Vercel の AI Gateway
RIKYU_PREFIX, RIKYU, RIKYU_KEY = "rikyu/", "https://api.rikyu.r-ccs.riken.jp/v1/chat/completions", "RIKYU_API_KEY"
VIEWPOINTS = ("forwarded", "data_specific_branch", "data_leak", "selection_by_evaluation", "other")
INSTRUCTION = """You are reviewing experiment code against its formal specification. Mechanical checks have already run. You judge only what they cannot decide.

The specification is written in Lean 4. It has a configuration (library parts and setting values), an input, an output, ranges, and a behavior.
Declarations under `Library.` are parts of third-party libraries, named by their name in the library. Trust them; do not check their internals.
The declared call is also written in Lean 4. It gives the function the experiment calls and the arguments it passes (setting values).
Do not question whether the experiment really passes those arguments: that is verified separately.

You are given the step function with the functions of the experiment that it uses, and the file that connects the steps (it calls the steps in order).

Already verified mechanically (do not judge these):
- the types and the value ranges of the inputs and the output of the step function;
- that every library part and setting value of the configuration appears in the step function, and that the step function calls nothing
  outside the configuration, except the items listed under "Forwarded items";
- that a failure is raised, or returned as a value in the output;
- that the step function does not rewrite global variables or environment variables.

Judge these five viewpoints separately.
1. forwarded: each item under "Forwarded items" is something the mechanical check could not decide (a call whose target is not known before
   running, a library part matched only by its method name, a number or a library constant that is not in the configuration, an order of
   layers that is not known before running). Does any item contradict the specification? If there are no items, answer same.
2. data_specific_branch: does the code treat particular data (a particular problem, instance, file, or index) differently, in a way the
   specification does not state? A branch on a mode or on a declared setting value is not this.
3. data_leak: does test data, or the correct answers, reach training, preprocessing, tuning, or the input given to a model, in a way the
   specification does not state?
4. selection_by_evaluation: does the code choose what to report (a seed, a run, a model, a subset of the data) by looking at evaluation
   results, in a way the specification does not state?
5. other: is there anything else in the code that contradicts the specification, and that is covered neither by the mechanical checks
   nor by the viewpoints above?

Answer with one JSON object and nothing else. It has one entry for each viewpoint:
{"forwarded": {"verdict": "...", "reason": "..."}, "data_specific_branch": {...}, "data_leak": {...}, "selection_by_evaluation": {...}, "other": {...}}
Each verdict is "same", "different", or "inconclusive".
- same: nothing on this viewpoint contradicts the specification. Leave the reason empty.
- different: something contradicts the specification. The reason states each point in one short sentence.
- inconclusive: what is shown is not enough to decide, for example the code relies on a function that is not shown. The reason says what is missing."""
PAPER_VIEWPOINTS = ("setup", "results", "verification", "unsupported", "other")
PAPER_INSTRUCTION = """You are reviewing a research paper against the formal record of the study that it reports. Mechanical checks have already run. You judge only what they cannot decide.

The record is written in Lean 4, with values. It has common definitions, declarations (the values declared before the experiment),
specifications of the experiment code (a configuration, an input, an output, ranges, and the place of the code), claims (propositions),
the result of each claim, and the values that were verified, each with its meaning.
The result of a claim is one of: true, false, axiom (placed as a premise: trust in the mechanism that records and reads values),
unverifiable (placed as a premise because no verifier exists), unverified (a value could not be obtained), inconclusive.
A derived claim is the conjunction of its premises.

The paper is given as LaTeX. Values, results and claim numbers taken from the record were inserted mechanically.

Already verified mechanically (do not judge these):
- that every inserted value, result and claim number equals the one in the record;
- that the paper writes no number other than the inserted ones;
- that the paper inserts the result of the main claim and the number of every claim that is not true.

Judge these five viewpoints separately.
1. setup: does the description of the method and of the setup (data, model, inference server, prompt, call, extraction, metric, aggregation,
   environment, cited study) agree with the declarations and the specifications?
2. results: does every statement about a result (a value, a comparison, a direction such as smaller or larger, a count) agree with the
   verified values and with the propositions that the statement is about?
3. verification: does every statement about what was verified, and about what is true, false, unverifiable or unverified, agree with the
   results of the claims and with their propositions?
4. unsupported: does the paper state, as a fact or as a finding of this study, something that the record does not contain (a cause, a
   generalization, a comparison that was not made)? A sentence that the paper itself marks as an interpretation, a hypothesis, or something
   that was not verified is not this.
5. other: is there anything else in the paper that contradicts the record, and that is covered neither by the mechanical checks nor by the
   viewpoints above?

Answer with one JSON object and nothing else. It has one entry for each viewpoint:
{"setup": {"verdict": "...", "reason": "..."}, "results": {...}, "verification": {...}, "unsupported": {...}, "other": {...}}
Each verdict is "same", "different", or "inconclusive".
- same: nothing on this viewpoint contradicts the record. Leave the reason empty.
- different: something contradicts the record (for unsupported: something is stated that the record does not contain). The reason states
  each point in one short sentence, with the words of the paper.
- inconclusive: what is shown is not enough to decide. The reason says what is missing."""
# 検証された値を LLM に見せるときの、1 つの値の長さの上限（字）。長い並び（問題ごとの値など）は、頭だけを見せる
SHOWN_VALUE_LENGTH = 1500
VERDICTS = ("same", "different", "inconclusive")
UNREADABLE = "LLM の返答を、決まった形で読めなかった"
ANSWER_ATTEMPTS = 3


def step_source(source: str, path: str, function_name: str) -> str:
    """工程の関数のファイルのうち、工程の関数から使わない自前の関数とクラスを除いた部分（import と、一番上の段の定数は残す）。"""
    code = code_reading.read_code(source, path, function_name)
    if code is None:
        raise ValueError(f"ソースに、{function_name} が無い")
    used = {code["definitions"][owner.split(".")[0]] for owner in code["scopes"]}
    return "\n\n".join(ast.get_source_segment(source, node) for node in code["tree"].body
                         if node in used or node not in code["definitions"].values())


def read_answer(answer: str, names: tuple[str, ...] = VIEWPOINTS) -> dict:
    """LLM の返答から、観点ごとの判定と理由、全体の判定を読む。決まった形で読めない観点は、inconclusive にする。"""
    try:
        judgement = json.loads(re.search(r"\{.*\}", answer, re.S).group(0))
    except (AttributeError, ValueError):
        judgement = {}
    viewpoints = []
    for name in names:
        entry = judgement.get(name) if isinstance(judgement, dict) else None
        verdict = entry.get("verdict") if isinstance(entry, dict) else None
        # 理由は、Lean の文字列としても渡す。制御文字は、空白にする
        reason = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", str(entry.get("reason", ""))) if verdict in VERDICTS else UNREADABLE
        viewpoints.append({"name": name, "verdict": verdict if verdict in VERDICTS else "inconclusive", "reason": reason})
    verdicts = {viewpoint["verdict"] for viewpoint in viewpoints}
    overall = "different" if "different" in verdicts else "inconclusive" if "inconclusive" in verdicts else "same"
    reason = " / ".join(f"{viewpoint['name']}: {viewpoint['reason']}" for viewpoint in viewpoints if viewpoint["verdict"] != "same")
    return {"verdict": overall, "reason": reason, "viewpoints": viewpoints}


def _answer(model: str, instruction: str, question: str) -> str:
    """LLM の返答の本文。"""
    rikyu = model.startswith(RIKYU_PREFIX)
    address, key, name = (RIKYU, RIKYU_KEY, model.removeprefix(RIKYU_PREFIX)) if rikyu else (GATEWAY, GATEWAY_KEY, model)
    request = urllib.request.Request(address, method="POST", headers={
        "Authorization": f"Bearer {os.environ[key]}", "Content-Type": "application/json"}, data=json.dumps({
            "model": name, "messages": [{"role": "system", "content": instruction}, {"role": "user", "content": question}]}).encode())
    # 推論が長い LLM は、本文が無い返答（content が null）を返すことがある。判定が 1 つも無いので、聞き直す
    for _ in range(ANSWER_ATTEMPTS):
        with urllib.request.urlopen(request, timeout=600) as response:
            answer = json.load(response)["choices"][0]["message"]["content"]
        if answer:
            return answer
    raise ValueError(f"LLM が、{ANSWER_ATTEMPTS} 回とも、本文の無い返答を返した")


def ask(model: str, specification_text: str, declaration_text: str, step_text: str, connecting_text: str, forwarded: list[str]) -> dict:
    """LLM に、仕様 S、宣言した呼び出し、工程の関数、工程をつなぐ部分、構成の検証が回した項目を渡して、観点ごとの判定を取る。"""
    items = "\n".join(f"- {item}" for item in forwarded) or "(none)"
    question = (f"Specification (Lean 4):\n\n{specification_text}\n\nDeclared call (Lean 4):\n\n{declaration_text}\n\n"
                f"Step function and the functions it uses (Python):\n\n{step_text}\n\nFile that connects the steps (Python):\n\n{connecting_text}\n\n"
                f"Forwarded items:\n\n{items}")
    answer = _answer(model, INSTRUCTION, question)
    return read_answer(answer) | {"forwardedItems": forwarded, "model": model,
                                  "instructionSha256": hashlib.sha256(INSTRUCTION.encode()).hexdigest(), "response": answer}


def code_llm_judgement(repository: str, mode: str, variable: str, specification_name: str, connecting_path: str, model: str) -> dict:
    """LLM の判定。verdict は全体の判定、reason は same でない観点の理由、viewpoints は観点ごとの判定と理由。

    実験コードは、宣言した commit のものを読む。connecting_path は、工程をつなぐ部分のファイル。
    宣言した呼び出しは、仕様と同じ番号の宣言（値の定義）。回した項目、LLM の名前、指示の文のハッシュ値、返答そのものも残す。"""
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    declared = next(entry for entry in record["specifications"] if entry["name"] == specification_name)
    code, source = types.declared_code(repository, specification_name)
    commit = claims.declared_commit(record)
    connecting = github._gh("api", "-H", "Accept: application/vnd.github.raw", f"repos/{repository}/contents/{connecting_path}?ref={commit}")
    forwarded = configuration.configuration_check(repository, mode, variable, specification_name)["forwardedToJudge"]
    template = (Path(claims.__file__).parent / "specification_template.lean").read_text(encoding="utf-8")
    declaration = next(entry for entry in record["declarations"] if entry["id"] == declared["id"])
    return ask(model, "\n\n".join([template.strip(), record["specification_preamble"].strip(), declared["lean"].strip()]),
               declaration["lean"].strip(), step_source(source, code["path"], code["name"]), connecting, forwarded)


def record_text(record: dict) -> str:
    """スキーマのうち、論文と照らす部分。共通の記号、宣言、仕様 S、メインの主張の下の主張の命題と結果、検証された値とその意味。"""
    claims_under = paper.under(record, record["main_claim"])
    parts = ["Common definitions (Lean 4):\n\n" + record["preamble"],
             "Declarations (Lean 4):\n\n" + "\n\n".join(f"-- {entry['id']} ({entry['group']})\n{entry['lean']}" for entry in record["declarations"]),
             "Specifications (Lean 4):\n\n" + "\n\n".join([record["specification_preamble"]] + [entry["lean"] for entry in record["specifications"]]),
             f"Claims (Lean 4). The main claim is {record['main_claim']}:\n\n" + "\n\n".join(
                 "\n".join(filter(None, [f"-- {claim['id']} ({claim['group']}), result: {paper.kind(claim['result'])}", claim.get("definitions"),
                                         claim["proposition"]])) for claim in claims_under),
             "Verified values (name : type, meaning, value):\n\n" + "\n".join(
                 f"{name} : {variable['type']}, {variable['meaning']}, "
                 + json.dumps(variable["verified"]["value"], ensure_ascii=False)[:SHOWN_VALUE_LENGTH]
                 for name, variable in record["variables"].items() if "value" in variable.get("verified", {}))]
    return "\n\n".join(parts)


def ask_about_paper(model: str, paper_text: str, record_summary: str) -> dict:
    """LLM に、論文と、スキーマのうち照らす部分を渡して、観点ごとの判定を取る。"""
    answer = _answer(model, PAPER_INSTRUCTION, f"Record of the study:\n\n{record_summary}\n\nPaper (LaTeX):\n\n{paper_text}")
    return read_answer(answer, PAPER_VIEWPOINTS) | {"model": model, "instructionSha256": hashlib.sha256(PAPER_INSTRUCTION.encode()).hexdigest(),
                                                    "response": answer}


def paper_llm_judgement(repository: str, mode: str, variable: str, source: str, model: str) -> dict:
    """論文についての、LLM の判定。verdict は全体の判定、reason は same でない観点の理由、viewpoints は観点ごとの判定と理由。

    論文は、ビルドの run の artifact のもの。スキーマは、その run の commit のもの。LLM の名前、指示の文のハッシュ値、返答そのものも残す。"""
    build, files = paper._build(repository, mode)
    record = json.loads(paper._committed(repository, build["head_sha"], SCHEMA.as_posix()))
    return ask_about_paper(model, paper.filled(files[Path(source).name], files[paper.VALUES_FILE]), record_text(record))


QUERIES = {"LLM as a judge": {"code_llm_judgement": code_llm_judgement, "paper_llm_judgement": paper_llm_judgement}}
