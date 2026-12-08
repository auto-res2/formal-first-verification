"""引用する研究との照合。引用する研究は、形式化ファーストの研究のリポジトリ（GitHub）と、その commit で指す。

引用する研究のリポジトリは、検証の workflow が、履歴ごと、cited/<持ち主>/<名前> に取り出しておく。この研究のリポジトリも、履歴ごと取り出しておく。
読むのは、宣言した commit の中身だけ（git show）。引用する研究のスキーマ（formal/claims.json）の、宣言と、検証の結果を読む。

宣言の比べ方: 宣言の番号ごとに、その番号の宣言（値の定義）と仕様 S にある定義と、そこから名前でたどれる共通の定義を集め、定義の名前ごとに、文を比べる。
実験コードの比べ方: 実験コードの置き場のファイルを、行で比べる。違う行は、その行がある場所から、宣言の番号に割り当てる（工程の関数、
その関数を呼ぶ文、その文だけが使う一番上の段の定数）。どれにも割り当たらない行は、場所（ファイル:行）のまま返す。
"""
import ast
import difflib
import hashlib
import json
import re
import subprocess
from fractions import Fraction
from pathlib import Path

from ..schema import claims
from ..schema.claims import SCHEMA

CITED = Path("cited")
SCHEMA_PATH = "formal/claims.json"
EXECUTION_PATH = "formal/execution.json"
DEFINITION = re.compile(r"(?:noncomputable )?(?:def|structure|axiom|abbrev|opaque|inductive) ([\w.]+)")
BEHAVIOR = re.compile(r'behavior := \{ file := "([^"]+)", function := "([^"]+)" \}')
SPECIFICATION_PREFIX = "Specifications."


def _git(folder: Path, *arguments: str) -> str:
    return subprocess.run(["git", "-C", str(folder), *arguments], check=True, capture_output=True, text=True).stdout


def _show(folder: Path, commit: str, path: str) -> str:
    return _git(folder, "show", f"{commit}:{path}")


def _code(folder: Path, commit: str) -> dict[str, str]:
    """その commit の、実験コードの置き場（formal/execution.json の code_paths）のファイル。パス → 中身。"""
    paths = json.loads(_show(folder, commit, EXECUTION_PATH))["code_paths"]
    return {path: _show(folder, commit, path) for path in _git(folder, "ls-tree", "-r", "--name-only", commit, "--", *paths).splitlines()}


def cited_study_check(repository: str, mode: str, variable: str, cited_repository: str, cited_commit: str, value_variable: str,
                      claim: str) -> dict:
    """引用する研究を、宣言した commit で読んだ結果。

    source は、取り出したリポジトリの取得元と commit（github:<持ち主>/<名前>@<commit>）。checksum は、その commit のスキーマの SHA-256。
    valueVariable と claim は、渡されたもの。value、meaning、valueMode は、スキーマの変数 value_variable の、検証された値、意味、値の元の run の mode。
    claimVerdict は、claim の判定（判定が無ければ、結果の種類）。"""
    folder = CITED / cited_repository
    origin = re.search(r"github\.com[:/](.+?)(?:\.git)?$", _git(folder, "remote", "get-url", "origin").strip()).group(1)
    text = _show(folder, cited_commit, SCHEMA_PATH)
    record = json.loads(text)
    referred = record["variables"][value_variable]
    result = next(entry for entry in record["claims"] if entry["id"] == claim)["result"]
    return {"source": f"github:{origin}@{cited_commit}", "checksum": hashlib.sha256(text.encode()).hexdigest(), "valueVariable": value_variable,
            "value": Fraction(str(referred["verified"]["value"])), "meaning": referred["meaning"], "valueMode": referred["verified"]["mode"],
            "claim": claim, "claimVerdict": result.get("verdict", result["status"])}


def definitions(text: str) -> dict[str, str]:
    """Lean の文を、名前の付いた定義ごとに分ける。定義の前の説明（/-- … -/）は、その定義に付ける。"""
    blocks, current, name, explained = {}, [], None, False
    for line in text.split("\n"):
        definition = DEFINITION.match(line)
        if line.startswith("/--") or (definition and not explained):
            if name:
                blocks[name] = "\n".join(current).strip()
            current, name = [], None
        explained = line.startswith("/--") or (explained and not definition)
        if definition:
            name = definition.group(1)
        current.append(line)
    if name:
        blocks[name] = "\n".join(current).strip()
    return blocks


def _reachable(start: dict[str, str], shared: dict[str, str]) -> dict[str, str]:
    """start の定義と、その文が名前で指している shared の定義（たどれるもの、すべて）。"""
    found, waiting = dict(start), list(start.values())
    while waiting:
        text = waiting.pop()
        for name, block in shared.items():
            if name not in found and re.search(rf"(?<![\w.]){re.escape(name)}(?![\w])", text):
                found[name] = block
                waiting.append(block)
    return found


def items(record: dict) -> dict[str, dict[str, str]]:
    """宣言の番号ごとの、定義の名前 → 文。仕様 S の側の定義は、名前の頭に Specifications. を付ける。"""
    shared = definitions("\n".join([record["preamble"]] + [declaration["lean"] for declaration in record["declarations"]]))
    specified = definitions("\n".join([record["specification_preamble"]] + [entry["lean"] for entry in record["specifications"]]))
    found = {}
    for declaration in record["declarations"]:
        own = "\n".join(entry["lean"] for entry in record["specifications"] if entry["id"] == declaration["id"])
        found[declaration["id"]] = _reachable(definitions(declaration["lean"]), shared) | {
            SPECIFICATION_PREFIX + name: block for name, block in _reachable(definitions(own), specified).items()}
    return found


def _readable_lines(block: str) -> list[str]:
    """定義の文の行。文字列の中の改行（\\n）と引用符（\\"）は、そのままの字に直す（長い文字列を、行ごとに比べるため）。"""
    return re.sub(r"(?<!\\)\\n", "\n", block).replace('\\"', '"').split("\n")


def cited_declaration_check(repository: str, mode: str, variable: str, cited_repository: str, cited_commit: str,
                            correspondence: list[list[str]]) -> dict:
    """この研究の宣言を、引用する研究の宣言と、宣言の番号ごとに比べた結果。correspondence は、（この研究の番号、引用する研究の番号）の並び。

    differingItems は、対応する番号の宣言と、定義が 1 つでも違う番号と、対応が無い番号。citedItemsWithoutCounterpart は、引用する研究の番号のうち、対応が無いもの。
    changedDefinitions は、両方にあって文が違う定義。addedDefinitions と removedDefinitions は、片方にだけある定義。
    addedLines と removedLines は、changedDefinitions の、片方にだけある行（定義の名前、行）。"""
    own = items(json.loads(SCHEMA.read_text(encoding="utf-8")))
    cited = items(json.loads(_show(CITED / cited_repository, cited_commit, SCHEMA_PATH)))
    counterpart = {own_id: cited_id for own_id, cited_id in correspondence}
    differing, changed, added, removed, added_lines, removed_lines = [], set(), set(), set(), {}, {}
    for own_id, blocks in own.items():
        cited_id = counterpart.get(own_id)
        if cited_id not in cited:
            differing.append(own_id)
            continue
        # 宣言の番号だけが違う定義は、同じとみなす（C10.value と C09.value）
        rename = lambda text: re.sub(rf"(?<![\w.]){re.escape(own_id)}\.value(?![\w])", f"{cited_id}.value", text)
        theirs = cited[cited_id]
        only_here = {name for name in blocks if rename(name) not in theirs}
        different = {name for name in set(blocks) - only_here if rename(blocks[name]) != theirs[rename(name)]}
        only_there = set(theirs) - {rename(name) for name in blocks}
        for name in different:
            lines = list(difflib.ndiff(_readable_lines(theirs[rename(name)]), _readable_lines(rename(blocks[name]))))
            added_lines[name] = [line[2:] for line in lines if line.startswith("+ ")]
            removed_lines[name] = [line[2:] for line in lines if line.startswith("- ")]
        added, changed, removed = added | only_here, changed | different, removed | only_there
        if only_here or different or only_there:
            differing.append(own_id)
    return {"correspondence": correspondence, "differingItems": differing,
            "citedItemsWithoutCounterpart": sorted(set(cited) - set(counterpart.values())),
            "changedDefinitions": sorted(changed), "addedDefinitions": sorted(added), "removedDefinitions": sorted(removed),
            "addedLines": [(name, line) for name in sorted(added_lines) for line in added_lines[name]],
            "removedLines": [(name, line) for name in sorted(removed_lines) for line in removed_lines[name]]}


def _steps(record: dict) -> dict[str, set[str]]:
    """工程の関数の名前 → その関数を振る舞いに持つ仕様 S の、宣言の番号。"""
    steps: dict[str, set[str]] = {}
    for entry in record["specifications"]:
        location = BEHAVIOR.search(entry["lean"])
        if location is None:
            raise ValueError(f"仕様 {entry['name']} の振る舞い（ファイル、関数）を、読めない")
        steps.setdefault(location.group(2), set()).add(entry["id"])
    return steps


def line_items(source: str, steps: dict[str, set[str]]) -> list[set[str] | None]:
    """ファイルの行ごとの、割り当たる宣言の番号。割り当たらない行は None。

    割り当てるのは、工程の関数の定義、工程の関数だけを呼ぶ文、そういう行だけが読む、一番上の段の定数の代入。"""
    tree = ast.parse(source)
    assigned: list[set[str] | None] = [None] * len(source.splitlines())

    def mark(node: ast.stmt, found: set[str]) -> None:
        first = min([node.lineno] + [decorator.lineno for decorator in getattr(node, "decorator_list", [])])
        for line in range(first - 1, node.end_lineno):
            assigned[line] = (assigned[line] or set()) | found

    step_definitions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in steps]
    for node in step_definitions:
        mark(node, steps[node.name])
    inside = {id(inner) for node in step_definitions for inner in ast.walk(node)}
    for node in ast.walk(tree):
        if id(node) in inside or not isinstance(node, (ast.Expr, ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Return)):
            continue
        called = [getattr(call.func, "attr", getattr(call.func, "id", None)) for call in ast.walk(node) if isinstance(call, ast.Call)]
        if called and all(name in steps for name in called):
            mark(node, set().union(*(steps[name] for name in called)))
    # 後ろの文から見る（定数が、別の定数の代入にだけ読まれる形を、たどるため）
    for node in reversed(tree.body):
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)):
            continue
        reads = [name.lineno - 1 for name in ast.walk(tree)
                 if isinstance(name, ast.Name) and name.id == node.targets[0].id and isinstance(name.ctx, ast.Load)]
        if reads and all(assigned[line] for line in reads):
            mark(node, set().union(*(assigned[line] for line in reads)))
    return assigned


def cited_code_check(repository: str, mode: str, variable: str, cited_repository: str, cited_commit: str,
                     correspondence: list[list[str]]) -> dict:
    """この研究の実験コードを、引用する研究の実験コードと、行で比べた結果。どちらも、それぞれの宣言した commit（L01）の、実験コードの置き場のファイル。

    differingItems は、違う行が割り当たる、この研究の宣言の番号。どの番号にも割り当たらない行は、場所（ファイル:行）のまま入る。
    引用する研究の側の行は、correspondence で、この研究の番号に直す。"""
    own_record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    cited_record = json.loads(_show(CITED / cited_repository, cited_commit, SCHEMA_PATH))
    own_files = _code(Path("."), claims.declared_commit(own_record))
    cited_files = _code(CITED / cited_repository, claims.declared_commit(cited_record))
    own_steps, cited_steps = _steps(own_record), _steps(cited_record)
    from_cited: dict[str, set[str]] = {}
    for own_id, cited_id in correspondence:
        from_cited.setdefault(cited_id, set()).add(own_id)
    differing: set[str] = set()
    for path in sorted(set(own_files) | set(cited_files)):
        if path not in own_files or path not in cited_files:
            differing.add(f"{path}（{'引用する研究' if path in cited_files else 'この研究'}にだけある）")
            continue
        ours, theirs = own_files[path].splitlines(), cited_files[path].splitlines()
        python = path.endswith(".py")
        own_lines = line_items(own_files[path], own_steps) if python else [None] * len(ours)
        cited_lines = line_items(cited_files[path], cited_steps) if python else [None] * len(theirs)
        for tag, own_start, own_end, cited_start, cited_end in difflib.SequenceMatcher(None, ours, theirs, autojunk=False).get_opcodes():
            if tag == "equal":
                continue
            for line in range(own_start, own_end):
                differing |= own_lines[line] or {f"{path}:{line + 1}"}
            for line in range(cited_start, cited_end):
                found = set().union(*(from_cited.get(cited_id, set()) for cited_id in cited_lines[line] or set()))
                differing |= found or {f"引用する研究の {path}:{line + 1}"}
    return {"correspondence": correspondence, "comparedFileCount": len(set(own_files) | set(cited_files)), "differingItems": sorted(differing)}


QUERIES = {"引用する研究との照合": {"cited_study_check": cited_study_check, "cited_declaration_check": cited_declaration_check,
                                    "cited_code_check": cited_code_check}}
