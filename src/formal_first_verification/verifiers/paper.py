"""論文の照合。論文（LaTeX）には、スキーマ（formal/claims.json）の値を、じかに書かず、埋め込み（\\schema{名前}）として書く。

埋め込みの中身（書く文字と、スキーマの元の行へのリンク）は、ビルドのときに、その commit のスキーマから作る（命令 paper_values）。名前は、次のどれか。
  value:<変数>[.<たどり方>]    検証された値。たどり方は、欄の名前、並びの番号。組の並びは、残りの文字を、組の最初の値として探す
  declared:<宣言の番号>.<欄>   宣言の値（宣言の Lean の文の「欄 := 値」。数と文字列だけ）
  verdict:<主張の番号>         主張の判定（真、偽、公理、検証不能、値が取れない、決められない）
  claim:<主張の番号>           主張の番号
  count:<判定の種類>           メインの主張の下の主張のうち、その種類のものの数
  list:<判定の種類>            その種類の主張の番号の並び
判定の種類は、true、judged（true のうち、LLM as a judge の行）、false、axiom、unverifiable、unverified、inconclusive、all。
小数は、小数第 4 位に丸めて書く。

ターゲット主張に当たる文は、\\target{ターゲット主張の番号}{文} と書く。論文では、文をそのまま出す。開発用の版で、文の色を決める。

検証は、論文のビルドの workflow の run の artifact（論文のファイル、埋め込みの定義、PDF）を、その run の commit のスキーマと照らす。
"""
import hashlib
import json
import os
import re
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from ..schema.claims import SCHEMA, TARGET_CLAIMS
from . import github

BUILD_WORKFLOW, BUILD_ARTIFACT, VALUES_FILE = "build_paper.yml", "paper", "values.tex"
VERIFICATION_WORKFLOW, VERIFICATION_ARTIFACT = "verify_claims.yml", "verified-values"
MACRO = "schema"
USE = re.compile(r"\\schema\{([^{}]+)\}")
TARGET = re.compile(r"\\target\{(\w+)\}")
DEFINED = re.compile(r"^\\expandafter\\def\\csname schema@(.+?)\\endcsname\{(.*)\}$", re.M)
LINK = re.compile(r"(?:\\allowbreak )?\\mbox\{\\href\{([^{}]*)\}\{((?:\\.|\{\}|[^{}\\])*)\}\}")
WORDS = {"true": "真", "false": "偽", "axiom": "公理", "unverifiable": "検証不能", "unverified": "値が取れない", "inconclusive": "決められない"}
NOT_TRUE = ("false", "unverifiable", "unverified", "inconclusive")
ESCAPES = {"\\": "\\textbackslash{}", "{": "\\{", "}": "\\}", "$": "\\$", "&": "\\&", "#": "\\#", "_": "\\_", "%": "\\%",
           "^": "\\textasciicircum{}", "~": "\\textasciitilde{}", "<": "\\textless{}", ">": "\\textgreater{}", "|": "\\textbar{}"}
# 本文として数えない所。著者の欄と、文献の一覧
EXCLUDED_COMMANDS, EXCLUDED_ENVIRONMENT = ("author", "affiliate", "jaddress"), "thebibliography"
# 引数が、本文の文字でない命令（ファイルや環境の名前、参照の名前、長さ）
STRUCTURAL_COMMANDS = ("documentclass", "usepackage", "input", "label", "ref", "cite", "begin", "end", "bibliographystyle", "bibliography",
                       "vspace", "hspace", MACRO)
NUMBER = re.compile(r"[0-9０-９]+(?:[.,][0-9０-９]+)*")
# 開発用の版で、文を数える所（要旨と本文）と、その中で数えない所（図、表、文献の一覧）
REVIEW_REGIONS, REVIEW_SKIPPED = ("abstract", "document"), ("figure", "table", EXCLUDED_ENVIRONMENT)
# 文の一部でない行（コメント、環境の始めと終わり、題の出力、節の見出し、箇条書きの項目）
REVIEW_STRUCTURAL = re.compile(r"\s*(%|\\(begin|end|maketitle|(sub)*section|paragraph|item)(?![A-Za-z@]))")
# 色の指定は、ビルドの workflow と同じ dvipdfmx に合わせる
REVIEW_PREAMBLE = """\\usepackage[dvipdfmx]{color}
\\definecolor{unbackedsentence}{rgb}{0.54,0.01,0.01}
\\newcounter{sentence}
\\newcommand{\\sentencenumber}{\\nobreak\\stepcounter{sentence}\\textsuperscript{\\thesentence}}
\\newcommand{\\backedsentence}[1]{#1\\sentencenumber}
\\newcommand{\\unbackedsentence}[1]{\\textcolor{unbackedsentence}{#1\\sentencenumber}}"""


def kind(result: dict) -> str:
    """主張の結果の、判定の種類。"""
    if "verdict" in result:
        return "true" if result["verdict"] == "真" else "false"
    return result["status"]


def under(record: dict, root: str) -> list[dict]:
    """root と、その下（root から、前提をたどって着くもの）の主張。スキーマの順。"""
    claims = {claim["id"]: claim for claim in record["claims"]}
    found, waiting = {root}, [root]
    while waiting:
        for premise in claims[waiting.pop()].get("premises", []):
            if premise not in found:
                found.add(premise)
                waiting.append(premise)
    return [claim for claim in record["claims"] if claim["id"] in found]


def _line(lines: list[str], section: str, *patterns: str) -> int:
    """スキーマの文の、一番上の欄 section の中で、patterns の行を、順に探した、最後の行の番号（1 から）。"""
    position = lines.index(f'  "{section}": ' + ("{" if section == "variables" else "["))
    for pattern in patterns:
        position = next(n for n in range(position + 1, len(lines)) if lines[n].startswith(pattern) or lines[n].startswith("  \""))
        if not lines[position].startswith(pattern):
            raise ValueError(f"スキーマの {section} に、{pattern.strip()} の行が無い")
    return position + 1


def _shown(value) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(f"埋め込めない値: {value!r}")
    if isinstance(value, str) and re.fullmatch(r"-?\d+/\d+", value):
        fraction = Fraction(value)
        return format((Decimal(fraction.numerator) / Decimal(fraction.denominator)).quantize(Decimal("0.0001")), "f")
    return str(value).replace("\n", " ")


def _walk(value, path: str):
    """検証された値を、たどり方でたどる。"""
    while path:
        step, _, rest = path.partition(".")
        if isinstance(value, dict):
            value, path = value[step], rest
        elif isinstance(value, list) and step.isdigit():
            value, path = value[int(step)], rest
        elif isinstance(value, list):
            found = [item[1] for item in value if isinstance(item, list) and len(item) == 2 and item[0] == path]
            if not found:
                raise ValueError(f"組の並びに、{path} が無い")
            return found[0] if len(found) == 1 else found
        else:
            raise ValueError(f"{step} を、たどれない")
    return value


def embedding(schema_text: str, name: str) -> tuple[list[tuple[str, int]], str]:
    """埋め込みの中身。(書く文字, スキーマの元の行の番号) の並びと、並びを区切る文字（TeX）。"""
    record, lines = json.loads(schema_text), schema_text.split("\n")
    claims = {claim["id"]: claim for claim in record["claims"]}
    form, _, rest = name.partition(":")
    claim_line = lambda identifier: _line(lines, "claims", f'      "id": {json.dumps(identifier)}')
    if form == "value":
        variable, _, path = rest.partition(".")
        value = _walk(record["variables"][variable]["verified"]["value"], path)
        line = _line(lines, "variables", f"    {json.dumps(variable)}: ")
        return [(_shown(item), line) for item in (value if isinstance(value, list) else [value])], "\\newline "
    if form == "declared":
        identifier, _, field = rest.partition(".")
        declaration = next(entry for entry in record["declarations"] if entry["id"] == identifier)
        found = re.findall(rf'(?<![\w.]){re.escape(field)} := ("(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?)(?![\w/])', declaration["lean"])
        if len(found) != 1:
            raise ValueError(f"宣言 {identifier} に、{field} := 値 が {len(found)} 個ある")
        return [(_shown(json.loads(found[0])) if found[0].startswith('"') else found[0],
                 _line(lines, "declarations", f'      "id": {json.dumps(identifier)}', '      "lean": '))], ""
    if form == "claim":
        return [(claims[rest]["id"], claim_line(rest))], ""
    if form == "verdict":
        result = claims[rest]["result"]
        return [(WORDS[kind(result)], _line(lines, "claims", f'      "id": {json.dumps(rest)}', '      "result": ',
                                            '        "verdict": ' if "verdict" in result else '        "status": '))], ""
    selected = [claim for claim in under(record, record["main_claim"])
                if rest == "all" or kind(claim["result"]) == rest or (rest == "judged" and claim["result"]["status"] == "judged")]
    if form == "count":
        return [(str(len(selected)), _line(lines, "claims"))], ""
    if form == "list":
        return [(claim["id"], claim_line(claim["id"])) for claim in selected], "、"
    raise ValueError(f"埋め込みの名前を、読めない: {name}")


def _linked(text: str, target: str) -> str:
    """書く文字を、空白、>、/ の後ろと、16 字ごとに分けて、分けたものごとに、折り返さない箱に入れたリンクにする。

    リンクが行やページをまたぐと、図や表の前後で、dvipdfmx がリンクを作れない。長い URL やチェックサムは、分けないと段からはみ出す。"""
    pieces = re.findall(r" +|[^ >/]{0,16}[>/]|[^ >/]{1,16}", text)
    return "".join(piece if piece.isspace() else
                   ("\\allowbreak " if index and not pieces[index - 1].isspace() else "")
                   + f"\\mbox{{\\href{{{target}}}{{{''.join(ESCAPES.get(letter, letter) for letter in piece)}}}}}"
                   for index, piece in enumerate(pieces))


def _body(schema_text: str, name: str, address: str) -> str:
    parts, separator = embedding(schema_text, name)
    return separator.join(_linked(text, f"{address}\\#L{line}") for text, line in parts)


def _without_comments(source: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", source)


def used_names(source: str) -> list[str]:
    """論文のファイルにある、埋め込みの名前。出てくる順。重なりを除く。"""
    return list(dict.fromkeys(USE.findall(_without_comments(source))))


def embedded_names(source: str) -> list[str]:
    """論文のファイルに埋め込んだものの、元の名前。value: は変数の名前、declared: は宣言の番号。ほか（判定、数など）は、埋め込みの名前のまま。"""
    return [name.split(":", 1)[1].split(".")[0] if name.split(":", 1)[0] in ("value", "declared") else name for name in used_names(source)]


def definitions(schema_text: str, source: str, address: str) -> str:
    """論文のファイルが使う埋め込みの、定義のファイルの中身。address は、スキーマのファイルの URL（行の番号を除く）。"""
    lines = [f"\\providecommand{{\\{MACRO}}}[1]{{\\csname {MACRO}@#1\\endcsname}}", "\\providecommand{\\target}[2]{#2}"]
    lines += [f"\\expandafter\\def\\csname {MACRO}@{name}\\endcsname{{{_body(schema_text, name, address)}}}" for name in used_names(source)]
    return "\n".join(lines) + "\n"


def schema_address(repository: str, commit: str) -> str:
    return f"https://github.com/{repository}/blob/{commit}/{SCHEMA.as_posix()}"


def write_values(source_path: str, output_path: str) -> None:
    """命令 paper_values。論文のファイルが使う埋め込みの定義を、今のスキーマから作って、書く。リンクの先は、今の commit のスキーマ。"""
    address = schema_address(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"])
    Path(output_path).write_text(definitions(SCHEMA.read_text(encoding="utf-8"), Path(source_path).read_text(encoding="utf-8"), address),
                                 encoding="utf-8")


def _marked_sentences(text: str, verdicts: dict[str, str | None]) -> str:
    """続いた本文の行を、「。」の後ろで分け、「。」で終わるものを、文の命令で包む。\\target の文は、「。}」の後ろで分ける。

    ターゲット主張が真の文は \\backedsentence、ほかの文（偽、値が取れないなど、\\target の無い文）は \\unbackedsentence。"""
    marked = []
    for piece in re.split(r"(?<=。)(?!\})|(?<=。\})", text):
        sentence = piece.strip()
        if not re.search(r"。\}?$", sentence):
            marked.append(piece)
            continue
        target = TARGET.match(sentence)
        if target and target.group(1) not in verdicts:
            raise ValueError(f"ターゲット主張のファイルに、{target.group(1)} が無い")
        command = "backedsentence" if target and verdicts[target.group(1)] == "真" else "unbackedsentence"
        lead, trail = piece[:len(piece) - len(piece.lstrip())], piece[len(piece.rstrip()):]
        marked.append(f"{lead}\\{command}{{{sentence}}}{trail}")
    return "".join(marked)


def review_view(source: str, verdicts: dict[str, str | None]) -> str:
    """開発用の版。要旨と本文の文の終わりに、通し番号を付け、ターゲット主張が真の文のほかを、暗い赤にする。論文のファイルそのものには、印を入れない。

    verdicts は、ターゲット主張の番号ごとの判定（真、偽。判定が無ければ None）。

    文は、「。」で終わるものだけ。図、表、文献の一覧の中、節の見出し、箇条書きの項目は、そのままにする。"""
    lines, text, regions, skipped, defined = [], [], 0, None, False

    def flush():
        if text:
            lines.append(_marked_sentences("\n".join(text), verdicts))
            text.clear()

    for line in source.split("\n"):
        edge = re.match(r"\s*\\(begin|end)\{(\w+)\*?\}", line)
        side, name = edge.groups() if edge else (None, None)
        if skipped is not None:
            lines.append(line)
            if side == "end" and name == skipped:
                skipped = None
            continue
        if regions and line.strip() and not REVIEW_STRUCTURAL.match(line):
            text.append(line)
            continue
        flush()
        if name in REVIEW_REGIONS:
            regions += 1 if side == "begin" else -1
            if not defined:
                # 要旨は、本文の始まりより前で組まれるので、印の定義は、要旨と本文のうち、先に始まるほうの前に置く
                lines.append(REVIEW_PREAMBLE)
                defined = True
        elif side == "begin" and name in REVIEW_SKIPPED:
            skipped = name
        lines.append(line)
    return "\n".join(lines)


def write_review_view(source_path: str, output_path: str) -> None:
    """命令 paper_review_view。論文のファイルと、ターゲット主張の判定（ファイルが無ければ、どの文も赤）から、開発用の版を作って、書く。"""
    stored = json.loads(TARGET_CLAIMS.read_text(encoding="utf-8")) if TARGET_CLAIMS.exists() else {"target_claims": []}
    verdicts = {target["id"]: target.get("result", {}).get("verdict") for target in stored["target_claims"]}
    Path(output_path).write_text(review_view(Path(source_path).read_text(encoding="utf-8"), verdicts), encoding="utf-8")


def _drop(text: str, start: int) -> int:
    """start から続く、命令の引数（[…] と {…}。{…} は、入れ子も）の終わりの位置。"""
    position = start
    while position < len(text) and text[position] in "[{":
        if text[position] == "[":
            position = text.index("]", position) + 1
            continue
        depth = 0
        for position in range(position, len(text)):
            depth += (text[position] == "{") - (text[position] == "}")
            if depth == 0:
                break
        position += 1
    return position


def written_numbers(source: str) -> list[str]:
    """論文の本文（著者の欄と文献の一覧を除く）に、埋め込み以外で書かれた数（半角と全角の数字の並び）。

    コメント、著者の欄（\\author、\\affiliate、\\jaddress）、文献の一覧（thebibliography）、引数が本文の文字でない命令の引数は、見ない。"""
    # \target の番号は、本文の数ではない
    text = TARGET.sub("", _without_comments(source))
    text = re.sub(rf"\\begin\{{{EXCLUDED_ENVIRONMENT}\}}.*?\\end\{{{EXCLUDED_ENVIRONMENT}\}}", "", text, flags=re.S)
    kept, position = [], 0
    for command in re.finditer(r"\\(" + "|".join(EXCLUDED_COMMANDS + STRUCTURAL_COMMANDS) + r")(?![A-Za-z@])", text):
        if command.start() < position:
            continue
        kept.append(text[position:command.start()])
        position = _drop(text, command.end())
    return NUMBER.findall("".join(kept) + text[position:])


def _parts(body: str) -> tuple[str, str]:
    """埋め込みの定義の中身の、書く文字（リンクを外したもの）と、リンクの先（空白で区切る）。"""
    return LINK.sub(lambda link: link.group(2), body), " ".join(link.group(1) for link in LINK.finditer(body))


def _checksums(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(name, hashlib.sha256(text.encode()).hexdigest()) for name, text in pairs]


def _build(repository: str, mode: str) -> tuple[dict, dict[str, str]]:
    """論文のビルドの、その mode の、成功した最新の run と、その artifact のファイル（名前 → 中身。PDF を除く）。"""
    succeeded = [run for run in github._runs(repository, mode, BUILD_WORKFLOW) if run["conclusion"] == "success"]
    if not succeeded:
        raise ValueError(f"成功した、論文のビルドの {mode} の run が無い")
    archive = github._artifact(repository, succeeded[0]["id"], BUILD_ARTIFACT)
    return succeeded[0], {name: archive.read(name).decode() for name in archive.namelist() if name.endswith(".tex")}


def _committed(repository: str, commit: str, path: str) -> str:
    return github._gh("api", "-H", "Accept: application/vnd.github.raw", f"repos/{repository}/contents/{path}?ref={commit}")


def _verification_output(repository: str, mode: str) -> str:
    """検証の workflow の、その mode の、終わった最新の run が出力した、スキーマ。"""
    finished = [run for run in github._runs(repository, mode, VERIFICATION_WORKFLOW) if run["status"] == "completed"]
    if not finished:
        raise ValueError(f"終わった、検証の {mode} の run が無い")
    archive = github._artifact(repository, finished[0]["id"], VERIFICATION_ARTIFACT)
    return archive.read(next(name for name in archive.namelist() if name.endswith(SCHEMA.name))).decode()


def paper_check(repository: str, mode: str, variable: str, source: str, main_claim: str) -> dict:
    """論文のビルドの run の artifact を、その run の commit（buildCommit。GitHub の記録）のスキーマと照らした結果。source は、論文のファイルのパス。

    sourceMatchesBuildCommit は、ビルドに使った論文のファイルが、その commit のものと同じか。
    schemaMatchesVerificationOutput は、その commit のスキーマが、検証の workflow が出力したスキーマと同じか。
    embeddedValues と links は、論文が使う埋め込みごとの、ビルドに使った定義の、書く文字と、リンクの先。
    schemaValues と sourceLines は、同じ名前について、その commit のスキーマから作り直した、書く文字と、元の行の URL。
    embeddedValueChecksums、schemaValueChecksums、linkChecksums、sourceLineChecksums は、それぞれの、名前ごとの SHA-256。
    Lean が比べるのは、こちら（Lean の中で長い文字列を比べると、メモリが足りなくなる）。
    writtenNumbers は、本文に、埋め込み以外で書かれた数。embeddedVerdicts と embeddedClaims は、判定と番号を埋め込んだ主張。
    nonTrueClaims は、main_claim の下の主張のうち、判定が真でないもの（偽、検証不能、値が取れない、決められない）。"""
    build, files = _build(repository, mode)
    commit = build["head_sha"]
    built_source = files[Path(source).name]
    schema_text = _committed(repository, commit, SCHEMA.as_posix())
    record = json.loads(schema_text)
    names = used_names(built_source)
    defined = dict(DEFINED.findall(files[VALUES_FILE]))
    built = {name: _parts(defined[name]) if name in defined else ("（定義が無い）", "") for name in names}
    expected = {}
    for name in names:
        try:
            expected[name] = _parts(_body(schema_text, name, schema_address(repository, commit)))
        except (KeyError, ValueError, StopIteration):
            expected[name] = ("（スキーマに無い）", "")
    kinds = {claim["id"]: kind(claim["result"]) for claim in under(record, main_claim)}
    listed = {name.partition(":")[2] for name in names if name.startswith("list:")}
    texts = {"embeddedValues": [(name, built[name][0]) for name in names], "schemaValues": [(name, expected[name][0]) for name in names],
             "links": [(name, built[name][1]) for name in names], "sourceLines": [(name, expected[name][1]) for name in names]}
    return {"source": source, "mainClaim": main_claim, "buildCommit": commit,
            "sourceMatchesBuildCommit": built_source == _committed(repository, commit, source),
            "schemaMatchesVerificationOutput": schema_text == _verification_output(repository, mode),
            **texts, "embeddedValueChecksums": _checksums(texts["embeddedValues"]), "schemaValueChecksums": _checksums(texts["schemaValues"]),
            "linkChecksums": _checksums(texts["links"]), "sourceLineChecksums": _checksums(texts["sourceLines"]),
            "writtenNumbers": written_numbers(built_source),
            "embeddedVerdicts": [name.partition(":")[2] for name in names if name.startswith("verdict:")],
            "embeddedClaims": sorted({name.partition(":")[2] for name in names if name.startswith("claim:")}
                                     | {identifier for identifier, found in kinds.items() if found in listed}),
            "nonTrueClaims": [identifier for identifier, found in kinds.items() if found in NOT_TRUE]}


def filled(source: str, values: str) -> str:
    """論文のファイルの埋め込みを、定義の、書く文字に置き換えたもの（LLM as a judge に見せる）。"""
    defined = dict(DEFINED.findall(values))
    return USE.sub(lambda use: _parts(defined[use.group(1)])[0] if use.group(1) in defined else use.group(0), _without_comments(source))


QUERIES = {"論文の照合": {"paper_check": paper_check}}
