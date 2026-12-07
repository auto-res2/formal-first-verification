"""LLM as a judge。機械的検証（型、値の範囲、構成、振る舞い）が見ていない所を、LLM に、観点ごとに判定させる。

観点は 5 つ。構成の検証が回したもの、データ固有の分岐、データリーク、評価結果による選択、その他。
判定は、観点ごとに same（仕様 S に反していない）、different（反している）、inconclusive（決められない）。same 以外は、理由が付く。
全体の判定は、1 つでも different なら different。そうでなく、1 つでも inconclusive なら inconclusive。それ以外は same。
LLM に見せるのは、仕様 S、宣言した呼び出し、工程の関数とそこから使う自前の関数、工程をつなぐ部分のファイル、構成の検証が回した項目。
判定は、機械的検証とは別の枠で残す。宣言した引数が、実際に渡されたかは、ここでは見ない（宣言と、観測した呼び出しを比べる行が、別にある）。
LLM は、Vercel の AI Gateway（鍵は VERCEL_AI_GATEWAY_API_KEY）か、RIKYU（名前を「rikyu/<名前>」と書く。鍵は RIKYU_API_KEY）で呼ぶ。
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
from . import code_reading, configuration, github, types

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


def read_answer(answer: str) -> dict:
    """LLM の返答から、観点ごとの判定と理由、全体の判定を読む。決まった形で読めない観点は、inconclusive にする。"""
    try:
        judgement = json.loads(re.search(r"\{.*\}", answer, re.S).group(0))
    except (AttributeError, ValueError):
        judgement = {}
    viewpoints = []
    for name in VIEWPOINTS:
        entry = judgement.get(name) if isinstance(judgement, dict) else None
        verdict = entry.get("verdict") if isinstance(entry, dict) else None
        # 理由は、Lean の文字列としても渡す。制御文字は、空白にする
        reason = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", str(entry.get("reason", ""))) if verdict in VERDICTS else UNREADABLE
        viewpoints.append({"name": name, "verdict": verdict if verdict in VERDICTS else "inconclusive", "reason": reason})
    verdicts = {viewpoint["verdict"] for viewpoint in viewpoints}
    overall = "different" if "different" in verdicts else "inconclusive" if "inconclusive" in verdicts else "same"
    reason = " / ".join(f"{viewpoint['name']}: {viewpoint['reason']}" for viewpoint in viewpoints if viewpoint["verdict"] != "same")
    return {"verdict": overall, "reason": reason, "viewpoints": viewpoints}


def ask(model: str, specification_text: str, declaration_text: str, step_text: str, connecting_text: str, forwarded: list[str]) -> dict:
    """LLM に、仕様 S、宣言した呼び出し、工程の関数、工程をつなぐ部分、構成の検証が回した項目を渡して、観点ごとの判定を取る。"""
    items = "\n".join(f"- {item}" for item in forwarded) or "(none)"
    question = (f"Specification (Lean 4):\n\n{specification_text}\n\nDeclared call (Lean 4):\n\n{declaration_text}\n\n"
                f"Step function and the functions it uses (Python):\n\n{step_text}\n\nFile that connects the steps (Python):\n\n{connecting_text}\n\n"
                f"Forwarded items:\n\n{items}")
    rikyu = model.startswith(RIKYU_PREFIX)
    address, key, name = (RIKYU, RIKYU_KEY, model.removeprefix(RIKYU_PREFIX)) if rikyu else (GATEWAY, GATEWAY_KEY, model)
    request = urllib.request.Request(address, method="POST", headers={
        "Authorization": f"Bearer {os.environ[key]}", "Content-Type": "application/json"}, data=json.dumps({
            "model": name, "messages": [{"role": "system", "content": INSTRUCTION}, {"role": "user", "content": question}]}).encode())
    # 推論が長い LLM は、本文が無い返答（content が null）を返すことがある。判定が 1 つも無いので、聞き直す
    for _ in range(ANSWER_ATTEMPTS):
        with urllib.request.urlopen(request, timeout=600) as response:
            answer = json.load(response)["choices"][0]["message"]["content"]
        if answer:
            break
    else:
        raise ValueError(f"LLM が、{ANSWER_ATTEMPTS} 回とも、本文の無い返答を返した")
    return read_answer(answer) | {"forwardedItems": forwarded, "model": model,
                                  "instructionSha256": hashlib.sha256(INSTRUCTION.encode()).hexdigest(), "response": answer}


def code_llm_judgement(repository: str, mode: str, variable: str, specification_name: str, connecting_path: str, model: str) -> dict:
    """LLM の判定。verdict は全体の判定、reason は same でない観点の理由、viewpoints は観点ごとの判定と理由。

    実験コードは、宣言した commit のものを読む。connecting_path は、工程をつなぐ部分のファイル。
    宣言した呼び出しは、仕様と同じ番号の宣言（値の定義）。回した項目、LLM の名前、指示の文のハッシュ値、返答そのものも残す。"""
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    declared = next(entry for entry in record["specifications"] if entry["name"] == specification_name)
    code, source = types.declared_code(repository, specification_name)
    commit = re.search(r'def L01\.value : String := "([0-9a-f]{40})"', "\n".join(entry["lean"] for entry in record["declarations"])).group(1)
    connecting = github._gh("api", "-H", "Accept: application/vnd.github.raw", f"repos/{repository}/contents/{connecting_path}?ref={commit}")
    forwarded = configuration.configuration_check(repository, mode, variable, specification_name)["forwardedToJudge"]
    template = (Path(claims.__file__).parent / "specification_template.lean").read_text(encoding="utf-8")
    declaration = next(entry for entry in record["declarations"] if entry["id"] == declared["id"])
    return ask(model, "\n\n".join([template.strip(), record["specification_preamble"].strip(), declared["lean"].strip()]),
               declaration["lean"].strip(), step_source(source, code["path"], code["name"]), connecting, forwarded)


QUERIES = {"LLM as a judge": {"code_llm_judgement": code_llm_judgement}}
