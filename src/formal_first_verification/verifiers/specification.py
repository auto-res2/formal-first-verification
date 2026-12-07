"""仕様 S の検査。対象 X の仕様 S が、テンプレートの欄を、すべて定義しているかを見る。

検査 1: 仕様が、テンプレートの型の定義として、Lean を通る
検査 2: 仕様が頼る、中身の無い宣言は、Library の下のものだけである
検査 3: Library の下の名前は、実験の環境の、宣言したライブラリにある（実験の実行のときに調べて、artifact に記録したものを読む）
"""
import functools
import json
import re
import secrets
import subprocess

from ..schema import claims
from ..schema.claims import LEAN, SCHEMA
from . import github

LIBRARY_NAMES_PATH = "library_names.json"
NAMESPACE = "Specifications."
LIBRARY_PREFIX = NAMESPACE + "Library."


def read_checks(lean_output: str, password: str) -> dict[str, dict]:
    """Lean の出力から、検査の行を読む。合言葉の付いた行だけを読む。"""
    checks = {}
    for name, built, rest in re.findall(rf"SPECIFICATION_CHECK {password} ([\w.]+) built=(true|false)(.*)", lean_output):
        lists = dict(re.findall(r"(outside|library)=\[([^\]]*)\]", rest))
        names = lambda key: [item for item in lists.get(key, "").split(",") if item]
        checks[name.removeprefix(NAMESPACE)] = {"built": built == "true", "outside": names("outside"),
                        "library": [item.removeprefix(LIBRARY_PREFIX) for item in names("library")]}
    return checks


@functools.cache
def _checks() -> dict[str, dict]:
    """宣言の中の仕様 S を、Lean に通して、検査 1 と検査 2 の結果を取る。"""
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    password = secrets.token_hex(16)
    names = [specification["name"] for specification in record["specifications"]]
    path = claims.write_specifications(record, [f'#check_specification "{password}" {NAMESPACE}{name}' for name in names])
    # エラーのある仕様があっても、Lean は、ほかの仕様の検査を続ける
    output = subprocess.run(["lake", "env", "lean", path.name], cwd=LEAN, capture_output=True, text=True).stdout
    claims.write_specifications(record)
    checks = read_checks(output, password)
    missing = [name for name in names if name not in checks]
    if missing:
        raise ValueError(f"検査の結果が出ていない仕様がある: {missing}\n{output[-2000:]}")
    return checks


def read_interfaces(lean_output: str, password: str) -> dict[str, dict]:
    """Lean の出力から、仕様ごとの入力と出力の型（JSON）を読む。合言葉の付いた行だけを読む。"""
    return {name.removeprefix(NAMESPACE): json.loads(value)
            for name, value in re.findall(rf"SPECIFICATION_INTERFACE {password} ([\w.]+) (\{{.*\}})$", lean_output, re.M)}


@functools.cache
def interfaces() -> dict[str, dict]:
    """宣言の中の仕様 S の、入力と出力の型。Lean が、別名をほどいて出す。"""
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    password = secrets.token_hex(16)
    names = [specification["name"] for specification in record["specifications"]]
    path = claims.write_specifications(record, [f'#print_interface "{password}" {NAMESPACE}{name}' for name in names])
    output = subprocess.run(["lake", "env", "lean", path.name], cwd=LEAN, capture_output=True, text=True).stdout
    claims.write_specifications(record)
    found = read_interfaces(output, password)
    missing = [name for name in names if name not in found]
    if missing:
        raise ValueError(f"入力と出力の型が出ていない仕様がある: {missing}\n{output[-2000:]}")
    return found


def read_ranges(lean_output: str, password: str) -> dict[str, dict]:
    """Lean の出力から、仕様ごとの範囲の条件（JSON）を読む。Lean が読めなかった仕様は、{"error": 理由}。合言葉の付いた行だけを読む。"""
    return {name.removeprefix(NAMESPACE): json.loads(rest) if rest.startswith("{") else {"error": rest.removeprefix("error").strip()}
            for name, rest in re.findall(rf"SPECIFICATION_RANGES {password} ([\w.]+) (.*)$", lean_output, re.M)}


@functools.cache
def ranges() -> dict[str, dict]:
    """宣言の中の仕様 S の、入力と出力の範囲を、∧ で分けた条件。Lean が出す。

    入力の変数の名前は、宣言の inputs の名前にする。inputs の無い仕様は、出さない。"""
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    password = secrets.token_hex(16)
    inputs = {entry["name"]: entry["inputs"] for entry in record["specifications"] if entry.get("inputs") is not None}
    lines = [f'#print_ranges "{password}" {NAMESPACE}{name} ' + " ".join(f"«{argument}»" for argument in arguments)
             for name, arguments in inputs.items()]
    path = claims.write_specifications(record, lines)
    output = subprocess.run(["lake", "env", "lean", path.name], cwd=LEAN, capture_output=True, text=True).stdout
    claims.write_specifications(record)
    found = read_ranges(output, password)
    missing = [name for name in inputs if name not in found]
    if missing:
        raise ValueError(f"範囲が出ていない仕様がある: {missing}\n{output[-2000:]}")
    return found


def read_configurations(lean_output: str, password: str) -> dict[str, dict]:
    """Lean の出力から、仕様ごとの構成（JSON）を読む。Lean が読めなかった仕様は、{"error": 理由}。合言葉の付いた行だけを読む。"""
    return {name.removeprefix(NAMESPACE): json.loads(rest) if rest.startswith("{") else {"error": rest.removeprefix("error").strip()}
            for name, rest in re.findall(rf"SPECIFICATION_CONFIGURATION {password} ([\w.]+) (.*)$", lean_output, re.M)}


@functools.cache
def configurations() -> dict[str, dict]:
    """宣言の中の仕様 S の、構成の値。ライブラリの部品、並び、構造体の欄、ほかの値（表示の文字）に分けて、Lean が出す。"""
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    password = secrets.token_hex(16)
    names = [specification["name"] for specification in record["specifications"]]
    path = claims.write_specifications(record, [f'#print_configuration "{password}" {NAMESPACE}{name}' for name in names])
    output = subprocess.run(["lake", "env", "lean", path.name], cwd=LEAN, capture_output=True, text=True).stdout
    claims.write_specifications(record)
    found = read_configurations(output, password)
    missing = [name for name in names if name not in found]
    if missing:
        raise ValueError(f"構成が出ていない仕様がある: {missing}\n{output[-2000:]}")
    return found


def read_behaviors(lean_output: str, password: str) -> dict[str, dict]:
    """Lean の出力から、仕様ごとの振る舞い（実験コードの file と function）を読む。Lean が読めなかった仕様は、{"error": 理由}。合言葉の付いた行だけを読む。"""
    return {name.removeprefix(NAMESPACE): json.loads(rest) if rest.startswith("{") else {"error": rest.removeprefix("error").strip()}
            for name, rest in re.findall(rf"SPECIFICATION_BEHAVIOR {password} ([\w.]+) (.*)$", lean_output, re.M)}


@functools.cache
def behaviors() -> dict[str, dict]:
    """宣言の中の仕様 S の、振る舞い（実験コードの場所）。Lean が出す。"""
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    password = secrets.token_hex(16)
    names = [specification["name"] for specification in record["specifications"]]
    path = claims.write_specifications(record, [f'#print_behavior "{password}" {NAMESPACE}{name}' for name in names])
    output = subprocess.run(["lake", "env", "lean", path.name], cwd=LEAN, capture_output=True, text=True).stdout
    claims.write_specifications(record)
    found = read_behaviors(output, password)
    missing = [name for name in names if name not in found]
    if missing:
        raise ValueError(f"振る舞いが出ていない仕様がある: {missing}\n{output[-2000:]}")
    return found


def specification_check(repository: str, mode: str, variable: str, name: str) -> dict:
    """仕様 S の検査の結果。built = 検査 1、declarationsOutsideLibrary = 検査 2、namesMissingFromLibrary = 検査 3。"""
    check = _checks()[name]
    found = {entry["name"]: entry["found"] for entry in json.loads(github._read(repository, mode, LIBRARY_NAMES_PATH))}
    return {"built": check["built"], "declarationsOutsideLibrary": check["outside"],
            "namesMissingFromLibrary": sorted(part for part in check["library"] if not found.get(part, False))}


QUERIES = {"仕様 S の検査": {"specification_check": specification_check}}
