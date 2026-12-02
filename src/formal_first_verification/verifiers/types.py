"""型の検証。仕様 S の入力と出力の型と、実験コードの型注釈が、型の対応表で対応するかを見る。

仕様 S の型は、Lean が別名をほどいて出したもの（specification.interfaces）。実験コードは、実行せずに、AST で注釈を読む。
規則は、型の対応表の「選んだ型」。選んだ型なら pass、表で扱っている型で選んだ型でなければ fail、
注釈が無い、Any、表でまだ扱っていない型、要素の型が決まらない注釈は、inconclusive。
"""
import ast
import json
import re

from ..schema.claims import SCHEMA
from . import github, specification

PASS, FAIL, INCONCLUSIVE = "pass", "fail", "inconclusive"
PREFIX = "Specifications."

# 型の対応表の「選んだ型」（引数の無い型）。Lean の名前 → Python の注釈の名前
CHOSEN = {
    "Bool": {"bool"}, "Nat": {"int"}, "Int": {"int"}, "Fin": {"int"}, "Rat": {"fractions.Fraction"}, "Float": {"float"},
    "String": {"str"}, "ByteArray": {"bytes"}, "PUnit": {"None"}, "Empty": {"typing.Never", "typing.NoReturn"},
    "Specifications.Model": {"torch.nn.Sequential"},
    "Specifications.Library.torch.Generator": {"torch.Generator"},
    "Specifications.Library.numpy.random.Generator": {"numpy.random.Generator"},
}
# 配列の要素の型。Lean の名前 → jaxtyping の名前、numpy の名前
ELEMENTS = {"Bool": ("Bool", "bool_"), "Float32": ("Float32", "float32"), "Float": ("Float64", "float64")}
ELEMENTS |= {f"{sign}Int{bits}": (f"{sign}Int{bits}", f"{sign.lower()}int{bits}") for sign in ("", "U") for bits in (8, 16, 32, 64)}
# 1 つの dtype に決まらない、jaxtyping の群
DTYPE_GROUPS = {"Float", "Int", "UInt", "Integer", "Num", "Real", "Inexact", "Complex", "Shaped"}
# 配列の入れ物。Lean の名前 → jaxtyping の注釈の、入れ物の名前
CONTAINERS = {"Specifications.NdArray": "numpy.ndarray", "Specifications.Tensor": "torch.Tensor", "Specifications.ArrayData": "typing.Any"}
# 表で扱っている Python の注釈。これ以外は、inconclusive にする
KNOWN = {"bool", "int", "float", "str", "bytes", "None", "list", "tuple", "set", "frozenset", "dict", "object",
         "fractions.Fraction", "decimal.Decimal", "typing.Union", "typing.Callable", "typing.Never", "typing.NoReturn",
         "numpy.ndarray", "numpy.typing.NDArray", "torch.Tensor", "torch.nn.Module", "torch.nn.Sequential",
         "torch.Generator", "numpy.random.Generator", "numpy.random.RandomState"} | {f"numpy.{name}" for _, name in ELEMENTS.values()}
# 古い別名と、同じ意味の名前
ALIASES = {"typing.List": "list", "typing.Tuple": "tuple", "typing.Dict": "dict", "typing.Set": "set", "typing.FrozenSet": "frozenset",
           "collections.abc.Callable": "typing.Callable"}


def import_names(tree: ast.Module) -> dict[str, str]:
    """ファイルの import から、名前と、その本当の名前の対応を作る（`import numpy as np` なら np → numpy）。"""
    names = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            names |= {alias.asname or alias.name.split(".")[0]: alias.name if alias.asname else alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            names |= {alias.asname or alias.name: f"{node.module}.{alias.name}" for alias in node.names}
    return names


def read_annotation(node: ast.expr | None, names: dict[str, str]):
    """引数か返り値の注釈。引用符で書いた注釈（"torch.nn.Sequential"）は、中身を読んでから直す。注釈が無ければ None。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        node = ast.parse(node.value, mode="eval").body
    return None if node is None else annotation(node, names)


def annotation(node: ast.expr, names: dict[str, str]):
    """注釈を、(名前, 引数の並び) の形にする。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        # 注釈の中の文字（jaxtyping の形 "n 784" など）は、型ではなく、文字のまま残す
        return ("<str>", node.value)
    if isinstance(node, ast.Constant) and node.value is None:
        return ("None", [])
    if isinstance(node, ast.Constant) and node.value is Ellipsis:
        return ("...", [])
    if isinstance(node, ast.Name):
        name = names.get(node.id, node.id)
        return (ALIASES.get(name, name), [])
    if isinstance(node, ast.Attribute):
        base = annotation(node.value, names)[0]
        name = f"{base}.{node.attr}"
        return (ALIASES.get(name, name), [])
    if isinstance(node, ast.List):
        return ("<list>", [annotation(item, names) for item in node.elts])
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return ("typing.Union", _union_members(annotation(node.left, names)) + _union_members(annotation(node.right, names)))
    if isinstance(node, ast.Subscript):
        head = annotation(node.value, names)[0]
        items = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
        arguments = [annotation(item, names) for item in items]
        if head == "typing.Optional":
            return ("typing.Union", _union_members(arguments[0]) + [("None", [])])
        if head == "typing.Union":
            return ("typing.Union", [member for argument in arguments for member in _union_members(argument)])
        return (head, arguments)
    return ("<unknown>", ast.unparse(node))


def _union_members(term) -> list:
    return term[1] if term[0] == "typing.Union" else [term]


def show_lean(term: dict) -> str:
    if "n" in term:
        return str(term["n"])
    if "pi" in term:
        return f"{show_lean(term['pi'][0])} → {show_lean(term['pi'][1])}"
    if "x" in term:
        return term["x"]
    name = term["c"].removeprefix(PREFIX)
    if name == "Prod":
        left, right = term["a"]
        return f"{f'({show_lean(left)})' if left.get('c') == 'Prod' or 'pi' in left else show_lean(left)} × {show_lean(right)}"
    return " ".join([name] + [f"({show_lean(a)})" if a.get("a") or "pi" in a else show_lean(a) for a in term["a"]])


def show_python(term) -> str:
    head, arguments = term
    if head == "<str>":
        return json.dumps(arguments)
    if head == "<unknown>":
        return arguments
    if head == "<list>":
        return "[" + ", ".join(map(show_python, arguments)) + "]"
    if head == "typing.Union":
        return " | ".join(map(show_python, arguments))
    return head + (f"[{', '.join(map(show_python, arguments))}]" if arguments else "")


def split(term: dict, count: int) -> list[dict] | None:
    """右に入れ子になった組（A × B × C）を、count 個に分ける。分けられなければ None。"""
    parts = []
    for _ in range(count - 1):
        if term.get("c") != "Prod":
            return None
        parts.append(term["a"][0])
        term = term["a"][1]
    return parts + [term]


def combine(results: list[tuple[str, str]]) -> tuple[str, str]:
    """1 つでも fail なら fail。それ以外で 1 つでも inconclusive なら inconclusive。全部 pass なら pass。"""
    verdicts = [verdict for verdict, _ in results]
    verdict = FAIL if FAIL in verdicts else INCONCLUSIVE if INCONCLUSIVE in verdicts else PASS
    return verdict, "。".join(reason for item_verdict, reason in results if item_verdict == verdict and reason)


def compare(lean: dict, python) -> tuple[str, str]:
    """仕様の型 1 つと、注釈 1 つを、型の対応表で突き合わせる。"""
    if python is None:
        return (INCONCLUSIVE, "注釈が無い")
    head, arguments = python
    wanted = f"仕様は {show_lean(lean)}、注釈は {show_python(python)}"
    if head == "typing.Any":
        return (INCONCLUSIVE, f"{wanted}（Any は、型の情報が無い）")
    if "x" in lean:
        return (INCONCLUSIVE, f"{wanted}（仕様の型を、表で読めない）")
    is_jaxtyping = head.startswith("jaxtyping.")
    if not is_jaxtyping and head not in KNOWN:
        return (INCONCLUSIVE, f"{wanted}（表でまだ扱っていない注釈）")
    not_chosen = (FAIL, f"{wanted}（表で選んだ型ではない）")
    if "pi" in lean:
        return _callable(lean, python, wanted, not_chosen)
    name = lean["c"]
    if name in CHOSEN:
        return (PASS, "") if head in CHOSEN[name] and not arguments else not_chosen
    if name in CONTAINERS:
        return _array(lean, python, wanted, not_chosen)
    if name == "List":
        if head == "list" and len(arguments) == 1:
            return compare(lean["a"][0], arguments[0])
        if head == "tuple" and len(arguments) == 2 and arguments[1][0] == "...":
            return compare(lean["a"][0], arguments[0])
        return not_chosen
    if name == "Prod":
        parts = split(lean, len(arguments)) if head == "tuple" else None
        if parts is None or len(arguments) < 2 or any(argument[0] == "..." for argument in arguments):
            return not_chosen
        return combine([compare(part, argument) for part, argument in zip(parts, arguments)])
    if name == "Option":
        others = [member for member in arguments if member[0] != "None"] if head == "typing.Union" else []
        if head == "typing.Union" and len(others) == len(arguments) - 1 == 1:
            return compare(lean["a"][0], others[0])
        return not_chosen
    if name == "Sum":
        if head == "typing.Union" and len(arguments) == 2:
            return combine([compare(lean["a"][0], arguments[0]), compare(lean["a"][1], arguments[1])])
        return not_chosen
    if name == "Finset":
        return compare(lean["a"][0], arguments[0]) if head in {"set", "frozenset"} and len(arguments) == 1 else not_chosen
    return (INCONCLUSIVE, f"{wanted}（仕様の型を、表でまだ扱っていない）")


def _array(lean: dict, python, wanted: str, not_chosen) -> tuple[str, str]:
    """配列。入れ物と、要素の型（dtype）を見る。形（"n 784"）は、型では比べない。"""
    head, arguments = python
    element = lean["a"][0].get("c")
    if head.startswith("jaxtyping."):
        dtype = head.removeprefix("jaxtyping.")
        if not arguments or arguments[0][0] != CONTAINERS[lean["c"]]:
            return not_chosen
        if dtype in DTYPE_GROUPS:
            return (INCONCLUSIVE, f"{wanted}（dtype の群で、要素の型が決まらない）")
        if element not in ELEMENTS:
            return (INCONCLUSIVE, f"{wanted}（仕様の要素の型を、表でまだ扱っていない）")
        return (PASS, "") if dtype == ELEMENTS[element][0] else not_chosen
    if head == "numpy.typing.NDArray" and lean["c"] == "Specifications.NdArray":
        if element not in ELEMENTS:
            return (INCONCLUSIVE, f"{wanted}（仕様の要素の型を、表でまだ扱っていない）")
        return (PASS, "") if arguments and arguments[0][0] == f"numpy.{ELEMENTS[element][1]}" else not_chosen
    if head in {"numpy.ndarray", "torch.Tensor"} and not arguments:
        return (INCONCLUSIVE, f"{wanted}（dtype が無く、要素の型が決まらない）")
    return not_chosen


def _callable(lean: dict, python, wanted: str, not_chosen) -> tuple[str, str]:
    """関数の型。Lean の A → B → C は、Callable[[A, B], C] に対応させる。"""
    head, arguments = python
    if head != "typing.Callable" or len(arguments) != 2 or arguments[0][0] != "<list>":
        return not_chosen
    parameters, returned = arguments[0][1], arguments[1]
    domains, term = [], lean
    for _ in parameters:
        if "pi" not in term:
            return not_chosen
        domains.append(term["pi"][0])
        term = term["pi"][1]
    return combine([compare(domain, parameter) for domain, parameter in zip(domains, parameters)] + [compare(term, returned)])


def check_function(interface: dict, source: str, function: str, inputs: list[str] | None) -> dict:
    """1 つの関数の、入力の引数と、返り値の型注釈を、仕様の入力と出力の型と突き合わせる。

    inputs は、仕様の入力（の組）に当たる引数の名前を、順に並べたもの。設定値の引数は、入れない。"""
    tree = ast.parse(source)
    names = import_names(tree)
    found = next((node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function), None)
    if found is None:
        return {"verdict": FAIL, "reason": f"関数 {function} が無い"}
    if inputs is None:
        return {"verdict": INCONCLUSIVE, "reason": "仕様の入力に当たる引数が、宣言されていない"}
    parameters = {argument.arg: argument.annotation for argument in found.args.posonlyargs + found.args.args + found.args.kwonlyargs}
    results = []
    if not inputs:
        results.append((PASS, "") if interface["input"].get("c") == "PUnit" else (FAIL, f"仕様の入力は {show_lean(interface['input'])}、関数に入力の引数が無い"))
    else:
        parts = split(interface["input"], len(inputs))
        if parts is None:
            results.append((FAIL, f"仕様の入力 {show_lean(interface['input'])} を、{len(inputs)} 個の引数に分けられない"))
        else:
            for name, part in zip(inputs, parts):
                if name not in parameters:
                    results.append((FAIL, f"関数に、引数 {name} が無い"))
                    continue
                verdict, reason = compare(part, read_annotation(parameters[name], names))
                results.append((verdict, f"{name}: {reason}" if reason else ""))
    verdict, reason = compare(interface["output"], read_annotation(found.returns, names))
    results.append((verdict, f"返り値: {reason}" if reason else ""))
    verdict, reason = combine(results)
    return {"verdict": verdict, "reason": reason}


def type_check(repository: str, mode: str, variable: str, specification_name: str) -> dict:
    """型の検証の結果。verdict は、pass、fail、inconclusive のどれか。reason は、pass 以外のときの理由。

    実験コードは、宣言した commit のものを読む。仕様の入力に当たる引数の名前は、宣言の code.inputs から読む。"""
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    declared = next(entry for entry in record["specifications"] if entry["name"] == specification_name)
    commit = re.search(r'def L01\.value : String := "([0-9a-f]{40})"', "\n".join(entry["lean"] for entry in record["declarations"])).group(1)
    source = github._gh("api", "-H", "Accept: application/vnd.github.raw", f"repos/{repository}/contents/{declared['code']['path']}?ref={commit}")
    return check_function(specification.interfaces()[specification_name], source, declared["code"]["name"], declared["code"].get("inputs"))


QUERIES = {"型の検証": {"type_check": type_check}}
