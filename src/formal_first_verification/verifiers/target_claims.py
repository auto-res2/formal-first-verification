"""ターゲット主張。スキーマにある検証済みの値と、検証済みの主張に頼って言う主張。検証器には問い合わせない。"""
import re

from ..schema.claims import FORMAL
from .lean_judge import _needed, _statement

# 宣言のファイルとは別に置く。宣言のファイルに足すと、宣言のチェックサム（HARKing の条件）が変わる
TARGET_CLAIMS = FORMAL / "target_claims.json"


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
