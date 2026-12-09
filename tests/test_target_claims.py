"""ターゲット主張を、スキーマの主張に足す所の確かめ。Lean の出力は、作り物。"""
import pytest

from formal_first_verification.verifiers import lean_judge
from formal_first_verification.verifiers.target_claims import with_target_claims


def schema():
    """値を比べる行（R1）、R1 から導く工程の主張（C1。宣言の値 C1.value を受け取る）、どの主張も使わない値（other）。"""
    return {"axioms": [], "lean_order": ["R1", "C1"],
            "variables": {"other": {"type": "String", "verified": {"value": "x"}},
                          "check": {"type": "Check", "verified": {"value": {"count": 3}}},
                          "missing": {"type": "ℕ"}},
            "claims": [{"id": "R1", "kind": "", "arguments": [{"name": "declared", "type": "Check"}, {"name": "check", "type": "Check"}],
                        "declared": {"declared": "C1.value"}},
                       {"id": "C1", "kind": "derived", "arguments": [{"name": "check", "type": "Check"}], "premises": ["R1"]}]}


def test_a_target_claim_is_its_premises_and_its_content_over_the_values_they_use():
    target = {"id": "T1", "premises": ["C1"], "content_proposition": "check.count = 3 ∧ other = \"check\"", "explanation": "C1 が成り立つ。"}
    record = with_target_claims(schema(), [target])
    added = record["claims"][-1]
    # 引数は、スキーマの変数の順。点の後ろの名前（count）と、頼る主張が使わない値（missing）は、引数にしない
    assert added["proposition"] == 'abbrev T1 (other : String) (check : Check) : Prop :=\n  C1 check ∧\n  (check.count = 3 ∧ other = "check")'
    assert record["lean_order"] == ["R1", "C1", "T1"]
    lines = lean_judge.candidates(record, {"other", "check"})
    assert "theorem T1_holds : T1 other check := ⟨C1_holds, by decide +kernel⟩" in lines
    assert "theorem T1_fails : ¬ (T1 other check) := fun h => by first | exact (proved% C1_fails) h.1 | exact absurd h.2 (by decide +kernel)" in lines


def test_a_target_claim_over_a_value_the_schema_lacks_is_unverified():
    target = {"id": "T1", "premises": ["C1"], "content_proposition": "missing = 1", "explanation": ""}
    record = with_target_claims(schema(), [target])
    assert "theorem T1_holds" not in "\n".join(lean_judge.candidates(record, {"other", "check"}))
    results = lean_judge.judge(record, {"R1_holds": [], "C1_holds": []}, {"missing": "スキーマに、検証済みの値が無い"}, {})
    assert results["C1"]["verdict"] == "真"
    assert results["T1"] == {"status": "unverified", "reason": "値が取れない: missing（スキーマに、検証済みの値が無い）"}


@pytest.mark.parametrize("target", [{"id": "C1", "premises": ["R1"]}, {"id": "T1", "premises": ["C9"]}, {"id": "T1"}])
def test_a_target_claim_must_have_a_new_number_and_rely_on_claims_of_the_schema(target):
    with pytest.raises(ValueError):
        with_target_claims(schema(), [target | {"explanation": ""}])
