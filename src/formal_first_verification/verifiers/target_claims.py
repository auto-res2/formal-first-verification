"""ターゲット主張。スキーマにある検証済みの値と、検証済みの主張に頼って言う主張。検証器には問い合わせない。

論文は、ターゲット主張から組む。ターゲット主張ごとに、agent が、内容の式を直した文（sentence）を書く。
文が、内容の式の言うことだけを言っているかは、LLM が照らす（形式化の忠実性検証）。Lean で真になり、文の照合が same のものだけが、論文に出る。
"""
import hashlib
import json
import re
from pathlib import Path

from ..schema.claims import SCHEMA, TARGET_CLAIMS
from . import llm_judge, paper
from .lean_judge import _needed, _statement

SENTENCE_INSTRUCTION = """You check the sentences of a research paper against the Lean 4 propositions that they translate.
Each sentence translates the content proposition of one target claim. A proposition is about verified values of a study.
For each value, its type, its meaning and the verified value are given. The common definitions give the types.

For each target claim, judge whether the sentence states what the proposition states, and nothing more:
no fact, cause, comparison, scope or interpretation that the proposition does not state. The sentence may leave out part of the proposition.
The words that name a value may follow the meaning of the value. Values written in the sentence were inserted from the record.

Answer with one JSON object and nothing else. It has one entry for each target claim, keyed by its id:
{"T01": {"verdict": "...", "reason": "..."}, "T02": {...}}
Each verdict is "same", "different", or "inconclusive".
- same: the sentence states nothing beyond the proposition, and does not contradict it. Leave the reason empty.
- different: the sentence states something that the proposition does not, or contradicts it. The reason names it in one short sentence.
- inconclusive: what is shown is not enough to decide. The reason says what is missing."""
# 文の中の TeX の逃がし。LLM には、元の字で見せる
UNESCAPED = re.compile(r"\\([_%&#$])")
# pLaTeX で組めない字
PLATEX_REPLACEMENTS = {"⁻": "^-", "⁹": "9"}


def with_target_claims(record: dict, targets: list[dict]) -> dict:
    """スキーマに、ターゲット主張を、導く主張として足したもの。命題は、頼る主張の「かつ」の最後に、内容の式が付く。"""
    claims = {claim["id"]: claim for claim in record["claims"]}
    added = []
    for target in targets:
        name, premises, content = target["id"], target.get("premises", []), target.get("content_proposition")
        unknown = [premise for premise in premises if premise not in claims]
        if name in claims or unknown or not (premises or content):
            raise ValueError(f"{name}: 番号がスキーマの主張と重なる、頼る主張がスキーマに無い（{unknown}）、または、頼る主張も内容の式も無い")
        # 内容の式が使う値。点の後ろの名前は、項目の名前なので、数えない
        used = set(re.findall(r"(?<![\w.])\w+", content or "")) & set(record["variables"])
        needed = used.union(*(_needed(claims[premise]) for premise in premises))
        arguments = [{"name": variable, "type": record["variables"][variable]["type"]} for variable in record["variables"] if variable in needed]
        binders = "".join(f" ({argument['name']} : {argument['type']})" for argument in arguments)
        parts = [_statement(claims[premise]) for premise in premises] + ([f"({content})"] if content else [])
        added.append({"id": name, "kind": "derived", "premises": premises, "comparison": bool(content), "arguments": arguments,
                      "explanation": target["explanation"], "proposition": f"abbrev {name}{binders} : Prop :=\n  " + " ∧\n  ".join(parts)})
    return record | {"claims": record["claims"] + added, "lean_order": record["lean_order"] + [claim["id"] for claim in added]}


def _filled(schema_text: str, sentence: str) -> str:
    """文の埋め込みを、スキーマの値の字にしたもの。"""
    text = paper.USE.sub(lambda use: " ".join(shown for shown, _ in paper.embedding(schema_text, use.group(1))[0]), sentence)
    return UNESCAPED.sub(r"\1", text)


def sentence_question(record: dict, schema_text: str, targets: list[dict]) -> str:
    """LLM に見せるもの。共通の記号と、ターゲット主張ごとの、内容の式、使う値（型、意味、値）、参照する宣言、文（埋め込みを値にしたもの）。"""
    declarations = {entry["id"]: entry["lean"] for entry in record["declarations"]}
    parts = ["Common definitions (Lean 4):\n\n" + record["preamble"]]
    for target in targets:
        content = target["content_proposition"]
        used = [name for name in record["variables"] if re.search(rf"(?<![\w.]){re.escape(name)}(?!\w)", content)]
        referred = sorted(set(re.findall(r"(?<![\w.])([A-Z]\d\d)\.value\b", content)))
        lines = [f"Target claim {target['id']}", f"Proposition (Lean 4): {content}", "Values (name : type, meaning, value):"]
        lines += [f"- {name} : {record['variables'][name]['type']}, {record['variables'][name]['meaning']}, "
                  + json.dumps(record["variables"][name].get("verified", {}).get("value"), ensure_ascii=False)[:llm_judge.SHOWN_VALUE_LENGTH]
                  for name in used]
        lines += [f"Declaration {identifier} (Lean 4):\n{declarations[identifier]}" for identifier in referred]
        lines.append(f"Sentence: {_filled(schema_text, target['sentence'])}")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


def check_sentences(record: dict, schema_text: str, targets: list[dict], model: str) -> dict:
    """文の照合。ターゲット主張ごとの判定と理由（verdicts）と、LLM の名前、指示の文のハッシュ値、返答そのもの。"""
    answer = llm_judge._answer(model, SENTENCE_INSTRUCTION, sentence_question(record, schema_text, targets))
    judgement = llm_judge.read_answer(answer, tuple(target["id"] for target in targets))
    return {"model": model, "instructionSha256": hashlib.sha256(SENTENCE_INSTRUCTION.encode()).hexdigest(), "response": answer,
            "verdicts": {viewpoint["name"]: {"verdict": viewpoint["verdict"], "reason": viewpoint["reason"]} for viewpoint in judgement["viewpoints"]}}


def in_paper(target: dict) -> bool:
    """論文に出すか。Lean で真になり、文の照合が same のもの。"""
    return target.get("result", {}).get("verdict") == "真" and target.get("sentence_check", {}).get("verdict") == "same"


def _tex(text: str) -> str:
    for letter, replacement in PLATEX_REPLACEMENTS.items():
        text = text.replace(letter, replacement)
    return "".join(paper.ESCAPES.get(letter, letter) for letter in text)


def _word(result: dict) -> str:
    """判定の言葉。LLM as a judge の真は、そう書く。"""
    return paper.WORDS[paper.kind(result)] + ("（LLM as a judge）" if result.get("status") == "judged" else "")


def _excluded_because(target: dict) -> str:
    result, check = target.get("result", {}), target.get("sentence_check", {})
    if result.get("verdict") != "真":
        return "Lean: " + (_word(result) if result else "未判定") + (f"（{result['reason'].removeprefix('値が取れない: ')}）" if result.get("reason") else "")
    return f"文の照合: {check.get('verdict', '未判定')}" + (f"（{check['reason']}）" if check.get("reason") else "")


def _tree(claims: dict, target: dict) -> list[str]:
    """ターゲット主張の、証明のツリー。根は内容の式、その下に、頼る主張を、前提をたどって並べる。行ごとに、判定と、説明の 1 行目。"""
    def line(depth: int, tex: str) -> str:
        return f"\\par\\noindent\\hangindent={(depth + 1) * 1.5}em\\hspace*{{{depth * 1.5}em}}{tex}"

    def walk(name: str, depth: int) -> list[str]:
        claim = claims[name]
        return ([line(depth, f"{name} {_tex(_word(claim['result']))}: {_tex(claim['explanation'].split(chr(10))[0])}")]
                + [row for premise in claim.get("premises", []) for row in walk(premise, depth + 1)])

    content = _tex(target["content_proposition"]).replace("/", "/\\allowbreak{}")
    return ([line(0, f"{target['id']} {_tex(_word(target['result']))}: 内容の式 \\texttt{{{content}}}")]
            + [row for premise in target["premises"] for row in walk(premise, 1)])


def paper_sources(record: dict, stored: dict) -> tuple[str, str]:
    """論文と、開発用の版の、LaTeX。論文には、論文に出すターゲット主張の文だけを、並びの順に置く。

    開発用の版には、並びのすべての文を置き、文の終わりに番号を付ける。論文に出す文は、番号から証明のツリー（付録）に飛ぶ。ほかの文は、暗い赤にして、理由を付ける。"""
    targets, claims = {target["id"]: target for target in stored["target_claims"]}, {claim["id"]: claim for claim in record["claims"]}
    head = ["\\documentclass[twocolumn]{jarticle}", "\\usepackage{jsaiac}", "\\usepackage[dvipdfmx,hidelinks]{hyperref}", "\\input{values}",
            f"\\title{{\\jtitle{{{_tex(stored['paper']['title'])}}}}}", "\\author{}", "\\affiliate{}"]
    review_head = head[:3] + ["\\usepackage[dvipdfmx]{color}", "\\definecolor{unbackedsentence}{rgb}{0.54,0.01,0.01}"] + head[3:]
    main, review, trees, number = [], [], [], 0
    for section in stored["paper"]["sections"]:
        shown = [identifier for identifier in section["targets"] if in_paper(targets[identifier])]
        if shown:
            main += [f"\\section{{{_tex(section['heading'])}}}"] + [targets[identifier]["sentence"] for identifier in shown]
        review.append(f"\\section{{{_tex(section['heading'])}}}")
        for identifier in section["targets"]:
            number += 1
            target = targets[identifier]
            if in_paper(target):
                review.append(f"{target['sentence']}\\textsuperscript{{\\hyperlink{{tree-{identifier}}}{{{number}}}}}")
                trees += [f"\\hypertarget{{tree-{identifier}}}{{}}\\subsection*{{文 {number}（{identifier}）}}"] + _tree(claims, target)
            else:
                review.append(f"\\textcolor{{unbackedsentence}}{{{target['sentence']}\\textsuperscript{{{number}}}"
                              f"（{identifier}。{_tex(_excluded_because(target))}）}}")
    document = lambda preamble, body: "\n".join(preamble + ["\\begin{document}", "\\maketitle", ""] + body + ["", "\\end{document}", ""])
    appendix = ["", "\\clearpage", "\\onecolumn", "\\section*{証明のツリー}", "{\\footnotesize"] + trees + ["\\par}"] if trees else []
    return document(head, main), document(review_head, review + appendix)


def write_paper(main_path: str, review_path: str) -> None:
    """命令 target_paper。ターゲット主張のファイルと、スキーマから、論文と、開発用の版の LaTeX を書く。"""
    main, review = paper_sources(json.loads(SCHEMA.read_text(encoding="utf-8")), json.loads(TARGET_CLAIMS.read_text(encoding="utf-8")))
    Path(main_path).write_text(main, encoding="utf-8")
    Path(review_path).write_text(review, encoding="utf-8")
