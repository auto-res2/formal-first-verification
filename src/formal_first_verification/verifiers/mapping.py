"""写像の検証。対象 X の実験コードが、仕様 S のとおりに書かれているかを見る。

入出力の検証（機械的）: 決めた入力で、仕様 S の振る舞いを Lean で動かし、実験コードの出力（実験の実行のときに記録したもの）と比べる。
LLM as a judge（意味）: 仕様 S と、宣言した呼び出し（関数の名前と引数）と、実験コードのソースを、LLM に渡して、同じことをしているかを判定させる。
判定は、same（仕様 S のとおり）、different（食い違いがある）、inconclusive（決められない）の 3 つ。same 以外は、理由が付く。
判定は、機械的検証とは別の枠で残す。宣言した引数が、実際に渡されたかは、ここでは見ない（宣言と、観測した呼び出しを比べる行が、別にある）。
LLM は、Vercel の AI Gateway（鍵は VERCEL_AI_GATEWAY_API_KEY）か、RIKYU（名前を「rikyu/<名前>」と書く。鍵は RIKYU_API_KEY）で呼ぶ。
"""
import ast
import hashlib
import json
import os
import random
import re
import secrets
import subprocess
import urllib.request
from fractions import Fraction
from pathlib import Path

from ..schema import claims
from ..schema.claims import LEAN, SCHEMA
from . import github

MAPPING_OUTPUTS_PATH = "mapping_outputs.json"
GATEWAY = "https://ai-gateway.vercel.sh/v1/chat/completions"
GATEWAY_KEY = "VERCEL_AI_GATEWAY_API_KEY"
# LLM の名前の頭で、呼ぶ先を決める。「rikyu/<名前>」は RIKYU、それ以外は Vercel の AI Gateway
RIKYU_PREFIX, RIKYU, RIKYU_KEY = "rikyu/", "https://api.rikyu.r-ccs.riken.jp/v1/chat/completions", "RIKYU_API_KEY"
INSTRUCTION = """You are checking whether experiment code is written as its formal specification says.

The specification is written in Lean 4. It has a configuration (library parts and setting values), an input, an output, ranges, and a behavior.
Declarations under `Library.` are parts of third-party libraries, named by their name in the library. Trust them; do not check their internals.
The behavior says what is computed. Things the specification does not mention are not done.

The declared call is also written in Lean 4. It gives the function the experiment calls and the arguments it passes (setting values).
Read the code as called with those arguments. A value that the specification holds in its configuration may reach the code as one of
those arguments; when the declared argument has that value, this is not a difference. Do not question whether the experiment really
passes those arguments: that is verified separately.

Judge whether the code does exactly what the behavior says, using the configuration as the behavior says.
Report as a difference: anything the code computes that changes the result and is not in the specification, anything in the specification
that the code does not do, a different library part, a different setting value, a different order where order changes the result.
Do not report: conversions between container or number representations that do not change values, and differences in how the same computation is written.

Answer with one JSON object and nothing else: {"verdict": "same" or "different" or "inconclusive", "reason": "..."}
- same: the code does exactly what the behavior says. Leave the reason empty.
- different: there is a difference. The reason states each difference in one short sentence.
- inconclusive: what is shown is not enough to decide, for example the code relies on a function that is not shown. The reason says what is missing."""
VERDICTS = ("same", "different", "inconclusive")


def generate_cases(check: dict) -> list[list[list[int]]]:
    """入出力の検証の入力。件数、長さの範囲、引数ごとの値の範囲と、乱数のシードから、決まる。"""
    generator = random.Random(check["seed"])
    cases = []
    for _ in range(check["count"]):
        length = generator.randint(*check["length"])
        cases.append([[generator.randint(argument["minimum"], argument["maximum"]) for _ in range(length)] for argument in check["arguments"]])
    return cases


def read_outputs(lean_output: str, password: str) -> list[str]:
    return re.findall(rf"MAPPING_OUTPUT {password} (\S+)", lean_output)


def mapping_input_output_check(repository: str, mode: str, variable: str, specification: str) -> dict:
    """入出力の検証の結果。試した件数と、仕様 S の出力と、実験コードの出力が、食い違った件数。

    仕様 S の出力は分数。実験コードの出力は小数。分数を小数に直して、等しいかで比べる。"""
    recorded = next(entry for entry in json.loads(github._read(repository, mode, MAPPING_OUTPUTS_PATH)) if entry["specification"] == specification)
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    password = secrets.token_hex(16)
    name = f"Specifications.{specification}"
    inputs = ", ".join("(" + ", ".join(str(values) for values in case) + ")" for case in recorded["cases"])
    input_type = " × ".join("List ℕ" for _ in recorded["arguments"])
    lines = [f"#eval IO.println (\"\\n\".intercalate (([{inputs}] : List ({input_type})).map fun input =>",
             f"  match {name}.behavior with",
             f"  | some behavior => let output : ℚ := behavior {name}.configuration input; s!\"MAPPING_OUTPUT {password} {{output.num}}/{{output.den}}\"",
             f"  | none => \"MAPPING_OUTPUT {password} none\"))"]
    path = claims.write_specifications(record, lines)
    output = subprocess.run(["lake", "env", "lean", path.name], cwd=LEAN, capture_output=True, text=True).stdout
    claims.write_specifications(record)
    expected = read_outputs(output, password)
    if len(expected) != len(recorded["cases"]):
        raise ValueError(f"仕様 S の出力が、{len(expected)} 件しか出ていない（入力は {len(recorded['cases'])} 件）\n{output[-1500:]}")
    mismatches = sum(value == "none" or float(Fraction(value)) != float(observed) for value, observed in zip(expected, recorded["outputs"]))
    return {"testedCount": len(expected), "mismatchCount": mismatches}


def code_source(text: str, name: str) -> str:
    """ソースのうち、その名前の関数かクラスの部分。"""
    for node in ast.parse(text).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == name:
            return ast.get_source_segment(text, node)
    raise ValueError(f"ソースに、{name} が無い")


def read_answer(answer: str) -> dict:
    """LLM の返答から、判定と理由を読む。決まった形で読めなければ、inconclusive にする。"""
    try:
        judgement = json.loads(re.search(r"\{.*\}", answer, re.S).group(0))
        verdict, reason = judgement["verdict"], str(judgement.get("reason", ""))
    except (AttributeError, ValueError, KeyError, TypeError):
        verdict, reason = None, ""
    if verdict not in VERDICTS:
        return {"verdict": "inconclusive", "reason": "LLM の返答を、決まった形で読めなかった"}
    # 理由は、Lean の文字列としても渡す。制御文字は、空白にする
    return {"verdict": verdict, "reason": re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", reason)}


def ask(model: str, specification_text: str, declaration_text: str, code_text: str) -> dict:
    """LLM に、仕様 S と、宣言した呼び出しと、実験コードを渡して、判定を取る。"""
    question = (f"Specification (Lean 4):\n\n{specification_text}\n\nDeclared call (Lean 4):\n\n{declaration_text}\n\n"
                f"Experiment code (Python):\n\n{code_text}")
    address, key, name = (RIKYU, RIKYU_KEY, model.removeprefix(RIKYU_PREFIX)) if model.startswith(RIKYU_PREFIX) else (GATEWAY, GATEWAY_KEY, model)
    request = urllib.request.Request(address, method="POST", headers={
        "Authorization": f"Bearer {os.environ[key]}", "Content-Type": "application/json"}, data=json.dumps({
            "model": name, "messages": [{"role": "system", "content": INSTRUCTION}, {"role": "user", "content": question}]}).encode())
    with urllib.request.urlopen(request, timeout=600) as response:
        answer = json.load(response)["choices"][0]["message"]["content"]
    return read_answer(answer) | {"model": model, "instructionSha256": hashlib.sha256(INSTRUCTION.encode()).hexdigest(), "response": answer}


def mapping_llm_judgement(repository: str, mode: str, variable: str, specification: str, model: str) -> dict:
    """LLM の判定。verdict は、same、different、inconclusive のどれか。reason は、same 以外のときの理由。

    実験コードは、宣言した commit のものを読む。宣言した呼び出しは、仕様と同じ番号の宣言（値の定義）。LLM の名前、指示の文のハッシュ値、返答そのものも残す。"""
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    declared = next(entry for entry in record["specifications"] if entry["name"] == specification)
    commit = re.search(r'def L01\.value : String := "([0-9a-f]{40})"', "\n".join(entry["lean"] for entry in record["declarations"])).group(1)
    source = github._gh("api", "-H", "Accept: application/vnd.github.raw", f"repos/{repository}/contents/{declared['code']['path']}?ref={commit}")
    template = (Path(claims.__file__).parent / "specification_template.lean").read_text(encoding="utf-8")
    declaration = next(entry for entry in record["declarations"] if entry["id"] == declared["id"])
    return ask(model, "\n\n".join([template.strip(), record["specification_preamble"].strip(), declared["lean"].strip()]),
               declaration["lean"].strip(), code_source(source, declared["code"]["name"]))


QUERIES = {"写像の検証": {"mapping_input_output_check": mapping_input_output_check, "mapping_llm_judgement": mapping_llm_judgement}}
