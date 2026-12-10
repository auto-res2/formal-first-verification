"""スキーマ。宣言のファイル（formal/claims.json）を読み、Lean のファイル（Spec.lean）に直す。"""
import json
import re
from fractions import Fraction
from pathlib import Path

# 実験リポジトリの formal/。命令は、リポジトリの一番上で動かす
FORMAL = Path("formal")
LEAN = FORMAL / "lean"
SCHEMA = FORMAL / "claims.json"
# ターゲット主張は、宣言のファイルとは別に置く。宣言のファイルに足すと、宣言のチェックサム（HARKing の条件）が変わる
TARGET_CLAIMS = FORMAL / "target_claims.json"
# 宣言した主張（工程の C と、メインの主張）の番号
DECLARED = re.compile(r"C\d+")
LITERAL = {
    "String": lambda value: json.dumps(value, ensure_ascii=False),
    "Bool": lambda value: str(bool(value)).lower(),
    "ℕ": lambda value: str(int(value)),
    "ℚ": lambda value: f"(({Fraction(value).numerator} : ℚ) / {Fraction(value).denominator})",
    "String × String": lambda value: f"({json.dumps(value[0], ensure_ascii=False)}, {json.dumps(value[1], ensure_ascii=False)})",
    "String × ℕ": lambda value: f"({json.dumps(value[0], ensure_ascii=False)}, {int(value[1])})",
}


def _structures() -> dict[str, list[tuple[str, str]]]:
    """Spec.lean にある構造体の、(項目の名前, 型) の並び。"""
    spec = (LEAN / "Spec.lean").read_text(encoding="utf-8")
    return {name: re.findall(r"^  (\w+) : (.+)$", body, re.M)
            for name, body in re.findall(r"^structure (\w+) where\n((?:  .*\n)+)", spec, re.M)}


def lean_literal(lean_type: str, value) -> str:
    if lean_type.startswith("List "):
        item_type = lean_type.removeprefix("List ").strip("()")
        return "[" + ", ".join(lean_literal(item_type, item) for item in value) + "]"
    if lean_type in LITERAL:
        return LITERAL[lean_type](value)
    # 構造体の値は、項目ごとの値をまとめたもの
    return "{ " + ", ".join(f"{field} := {lean_literal(field_type, value[field])}" for field, field_type in _structures()[lean_type]) + " }"


def _binders(signature: str) -> list[tuple[str, str]]:
    """明示の引数 (a b : T) を、(名前, 型) の組にする。"""
    return [(name, binder_type.strip()) for names, binder_type in re.findall(r"\(([^():]+):((?:[^()]|\([^()]*\))+)\)", signature)
            for name in names.split()]


def write_spec(record: dict) -> None:
    """スキーマから Spec.lean を書き出す。共通の記号、宣言（値の定義）、claims（lean_order の順）の順に並べる。"""
    claims = {claim["id"]: claim for claim in record["claims"]}
    blocks = [record["preamble"]] + [f"/-! {declaration['id']}（{declaration['group']}）の宣言: {declaration['explanation']} -/\n{declaration['lean']}"
                                     for declaration in record["declarations"]]
    blocks += ["\n".join(filter(None, [claims[i].get("definitions"), f"/-- {claims[i]['explanation']} -/", claims[i]["proposition"]]))
               for i in record["lean_order"]]
    (LEAN / "Spec.lean").write_text("import Mathlib\n/-! claims.json から生成する。手で編集しない。 -/\n\nnamespace Spec\n\n"
                                    + "\n\n".join(blocks) + "\n\nend Spec\n", encoding="utf-8")


def library_names(record: dict) -> list[str]:
    """仕様 S が、名前で指しているライブラリの部品（`axiom Library.<ライブラリでの名前>`）。"""
    text = "\n".join([record["specification_preamble"]] + [specification["lean"] for specification in record["specifications"]])
    return sorted(set(re.findall(r"^axiom Library\.([\w.]+)", text, re.M)))


def write_specifications(record: dict, check_lines: list[str] = ()) -> Path:
    """仕様 S を、Specifications.lean に書き出す。テンプレート、研究ごとの宣言（ライブラリの部品、型）、対象ごとの仕様の順に並べる。

    check_lines があれば、検査の命令と、その呼び出しを、後ろに付ける。"""
    here = Path(__file__).parent
    blocks = [(here / "specification_template.lean").read_text(encoding="utf-8").strip(), record["specification_preamble"].strip()]
    blocks += [f"/-! {specification['id']} の仕様: {specification['explanation']} -/\n{specification['lean'].strip()}" for specification in record["specifications"]]
    text = ("import Mathlib\n/-! claims.json から生成する。手で編集しない。 -/\n\nnamespace Specifications\n\nnoncomputable section\n\n"
            + "\n\n".join(blocks) + "\n\nend\n\nend Specifications\n")
    if check_lines:
        text += "\n" + (here / "specification_check.lean").read_text(encoding="utf-8").strip() + "\n\n" + "\n".join(check_lines) + "\n"
    path = LEAN / "Specifications.lean"
    path.write_text(text, encoding="utf-8")
    return path


def load_schema() -> dict:
    """スキーマの宣言の部分（検証の結果を除いたもの）。命題の引数を読み足す。"""
    record = json.loads(SCHEMA.read_text(encoding="utf-8"))
    claims = {claim["id"]: claim for claim in record["claims"]}
    for claim in record["claims"]:
        claim.pop("result", None)
        signature = re.match(rf"abbrev {claim['id']}\b(.*?) : Prop :=", claim["proposition"], re.S).group(1)
        claim["arguments"] = [{"name": name, "type": binder_type} for name, binder_type in _binders(signature)]
        unknown = [a["name"] for a in claim["arguments"] if a["name"] not in record["variables"] and a["name"] not in _given(claim)]
        if unknown:
            raise ValueError(f"{claim['id']}: 値の取り方が claims.json に無い: {unknown}")
    for variable in record["variables"].values():
        variable.pop("verified", None)
    # 抜けを止める
    if sorted(record["lean_order"]) != sorted(claims):
        raise ValueError("lean_order が、claims と一致しない")
    position = {name: n for n, name in enumerate(record["lean_order"])}
    late = [f"{claim['id']} ← {i}" for claim in record["claims"] for i in claim.get("premises", []) if position[i] >= position[claim["id"]]]
    if late:
        raise ValueError(f"前提が、それを使う claim より後にある: {late}")
    used = " ".join(value for claim in record["claims"] for value in claim.get("declared", {}).values())
    unused = [declaration["id"] for declaration in record["declarations"] if f"{declaration['id']}.value" not in used]
    if unused:
        raise ValueError(f"宣言が、どの claim にも使われていない: {unused}")
    # C の真偽どうしに依存は無いので、メインの主張の前提は、ほかの C すべて（どれを入れるかを選ばせない）
    main = record["main_claim"]
    declared = sorted(name for name in claims if DECLARED.fullmatch(name) and name != main)
    if sorted(claims[main].get("premises", [])) != declared:
        raise ValueError(f"メインの主張 {main} の前提が、ほかの宣言した主張すべて（{declared}）と一致しない")
    return record


def declared_commit(record: dict) -> str:
    """宣言した、実験コードの commit（L01.value）。"""
    return re.search(r'def L01\.value : String := "([0-9a-f]{40})"', "\n".join(entry["lean"] for entry in record["declarations"])).group(1)


def stored(record: dict) -> dict:
    """スキーマに書くもの。読み足したもの（命題の引数）は書かない。"""
    return record | {"claims": [{k: v for k, v in claim.items() if k != "arguments"} for claim in record["claims"]]}


def _given(claim: dict) -> dict:
    """引数に入れるもの。declared は宣言の値（C03.value など）、received は前の工程で検証される値の名前。"""
    return claim.get("declared", {}) | claim.get("received", {})
