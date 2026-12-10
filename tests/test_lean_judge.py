"""Lean の検証器が、LLM の判定の行をどう扱うかの確かめ。Lean の出力は、作り物。"""
from formal_first_verification.verifiers import lean_judge


def llm_record(verdict, reason=""):
    """LLM の判定の行（R1）、値を比べる行（R2）、その 2 つから導く C1、C1 から導く C0。"""
    return {"axioms": [], "lean_order": ["R1", "R2", "C1", "C0"],
            "variables": {"judgement": {"type": "LlmJudgement", "verified": {"value": {"verdict": verdict, "reason": reason}}},
                          "value": {"type": "ℕ", "verified": {"value": 1}}},
            "claims": [{"id": "R1", "kind": "llm", "arguments": [{"name": "judgement", "type": "LlmJudgement"}]},
                       {"id": "R2", "kind": "", "arguments": [{"name": "value", "type": "ℕ"}]},
                       {"id": "C1", "kind": "derived", "arguments": [{"name": "judgement", "type": "LlmJudgement"}, {"name": "value", "type": "ℕ"}],
                        "premises": ["R1", "R2"]},
                       {"id": "C0", "kind": "derived", "arguments": [{"name": "judgement", "type": "LlmJudgement"}, {"name": "value", "type": "ℕ"}],
                        "premises": ["C1"]}]}


def test_an_llm_judgement_is_kept_apart_and_marks_what_relies_on_it():
    axioms = {f"{name}_holds": [] for name in ("R1", "R2", "C1", "C0")}
    results = lean_judge.judge(llm_record("same"), axioms, {}, {})
    assert results["R1"]["status"] == "judged" and results["R1"]["verdict"] == "真" and "reason" not in results["R1"]
    assert results["R2"]["status"] == "verified" and "reliesOnLlmJudgement" not in results["R2"]
    assert results["C1"]["reliesOnLlmJudgement"] == ["R1"] and results["C0"]["reliesOnLlmJudgement"] == ["R1"]


def test_a_different_judgement_is_false_with_the_reason_of_the_llm():
    axioms = {"R1_fails": [], "R2_holds": [], "C1_fails": [], "C0_fails": []}
    results = lean_judge.judge(llm_record("different", "data_leak: The test labels are read."), axioms, {}, {})
    assert results["R1"] == {"status": "judged", "verdict": "偽", "axioms": [], "reason": "data_leak: The test labels are read."}
    assert results["C1"]["verdict"] == "偽"


def test_an_inconclusive_judgement_has_no_theorem_and_makes_what_relies_on_it_inconclusive():
    record = llm_record("inconclusive", "other: helper() is not shown")
    lines = "\n".join(lean_judge.candidates(record, {"judgement", "value"}))
    assert "R1_holds" not in lines.replace("⟨R1_holds", "") and "theorem R1_fails" not in lines and "theorem R2_holds" in lines
    # Lean は、R1 の定理が無いので、C1 と C0 の、真の定理も、偽の定理も、通せない
    results = lean_judge.judge(record, {"R2_holds": [], "C1_holds": ["sorryAx"], "C1_fails": ["sorryAx"], "C0_holds": ["sorryAx"], "C0_fails": ["sorryAx"]}, {}, {})
    assert results["R1"] == {"status": "inconclusive", "reason": "other: helper() is not shown"}
    assert results["C1"]["status"] == "inconclusive" and results["C1"]["reason"] == "成り立たなかった前提: R1"
    assert results["C0"]["status"] == "inconclusive"


def test_a_row_the_llm_did_not_answer_is_an_unverifiable_axiom_on_an_axiom_for_the_value(tmp_path, monkeypatch):
    record = llm_record("same")
    record["variables"]["judgement"]["verified"] = {"unanswered": "The read operation timed out", "mode": "full", "verify_run": "1"}
    monkeypatch.setattr(lean_judge, "LEAN", tmp_path)
    lean_judge.write_values(record)
    assert "axiom judgement : LlmJudgement" in (tmp_path / "Values.lean").read_text(encoding="utf-8")
    lines = lean_judge.candidates(record, {"judgement", "value"})
    assert "axiom R1_axiom : R1 judgement" in lines and "theorem R1_holds" not in "\n".join(lines)
    assert any(line.startswith("theorem C1_holds : C1 judgement value := ⟨R1_axiom, R2_holds⟩") for line in lines)
    # 値の公理は、C1 の依存する公理に出るが、並べない。Lean は、Values. を付けずに出すこともある
    axioms = {"R1_axiom": ["R1_axiom"], "R2_holds": [], "C1_holds": ["R1_axiom", "Values.judgement"], "C0_holds": ["R1_axiom", "judgement"]}
    results = lean_judge.judge(record, axioms, {}, {})
    assert results["R1"] == {"status": "unverifiable", "axiom_kind": "unverifiable", "axiom": "R1_axiom",
                             "reason": "LLM の判定が取れない: The read operation timed out"}
    assert results["C1"] == {"status": "verified", "verdict": "真", "axioms": ["R1_axiom"]} and results["C0"]["verdict"] == "真"


def test_a_row_with_no_verdict_carries_the_error_of_lean_for_both_theorems():
    record = llm_record("same")
    lean_file = "\n".join(lean_judge.HEADER + lean_judge.candidates(record, {"judgement", "value"})) + "\n"
    line = lambda name: lean_file.split("\n").index(next(l for l in lean_file.split("\n") if l.startswith(f"theorem {name} "))) + 1
    output = (f"Candidates.lean:{line('R2_holds')}:40: error: Tactic `decide` failed for proposition\n  R2 value\nbecause its `Decidable` instance\n"
              "  instDecidableAnd\ndid not reduce to `isTrue` or `isFalse`.\n'R2_holds' depends on axioms: [sorryAx]\n"
              f"Candidates.lean:{line('R2_fails')}:44: error: maximum recursion depth has been reached\n"
              "'R2_fails' depends on axioms: [sorryAx]\n'R1_holds' does not depend on any axioms\n")
    lean_errors = lean_judge.read_errors(output, lean_file)
    assert lean_errors == {"R2_holds": "Tactic `decide` failed for proposition R2 value because its `Decidable` instance instDecidableAnd "
                                       "did not reduce to `isTrue` or `isFalse`.",
                           "R2_fails": "maximum recursion depth has been reached"}
    results = lean_judge.judge(record, lean_judge.read_axioms(output), {}, lean_errors)
    assert results["R2"] == {"status": "inconclusive", "reason": "真の定理も偽の定理も通らなかった。真の定理: " + lean_errors["R2_holds"]
                             + "。偽の定理: maximum recursion depth has been reached"}
    # C1 は、前提（R2）が成り立たなかったことを理由にする。C1 の定理は Lean の出力に無いが、それは理由にしない
    assert results["C1"]["reason"] == "成り立たなかった前提: R2"


def test_a_row_lean_did_not_reach_says_so():
    results = lean_judge.judge(llm_record("same"), {"R1_holds": []}, {}, {})
    assert results["R2"]["reason"] == "真の定理も偽の定理も通らなかった。真の定理: Lean の出力に、この定理が無い。偽の定理: Lean の出力に、この定理が無い"


def missing_record():
    """値の取れない行（R1）、値を比べる行（R2）、R1 から導く C1、C1 と R2 に頼り、最後に値を比べる C0。"""
    log, value = {"name": "log", "type": "Log"}, {"name": "value", "type": "ℕ"}
    return {"axioms": [], "lean_order": ["R1", "R2", "C1", "C0"],
            "variables": {"log": {"type": "Log"}, "value": {"type": "ℕ", "verified": {"value": 1}}},
            "claims": [{"id": "R1", "kind": "", "arguments": [log]}, {"id": "R2", "kind": "", "arguments": [value]},
                       {"id": "C1", "kind": "derived", "arguments": [log], "premises": ["R1"]},
                       {"id": "C0", "kind": "derived", "arguments": [log, value], "premises": ["C1", "R2"], "comparison": True}]}


def test_a_claim_with_a_value_missing_is_false_when_a_part_with_values_is_false():
    record = missing_record()
    lines = lean_judge.candidates(record, {"value"})
    # 無い値は ∀ で受ける。前提の偽の定理には、その前提の無い値を渡す
    assert ("theorem C0_fails : ∀ (log : Log), ¬ (C0 log value) := fun log h => by first | exact (proved% C1_fails) log h.1 "
            "| exact (proved% R2_fails) h.2.1 | exact absurd h.2.2 (by decide +kernel)") in lines
    assert not any(line.startswith(("theorem C0_holds", "theorem R1_")) for line in lines)
    errors = {"log": "ブランチが無い"}
    results = lean_judge.judge(record, {"R2_holds": [], "C0_fails": []}, errors, {})
    assert results["C0"] == {"status": "verified", "verdict": "偽", "axioms": [], "lacking": "値が取れない: log（ブランチが無い）"}
    # 偽の定理が通らなければ、前と同じく、値が取れない
    assert results["C1"] == {"status": "unverified", "reason": "値が取れない: log（ブランチが無い）"}


def test_a_target_claim_cites_the_theorems_of_the_verification_instead_of_proving_its_claims_again(tmp_path, monkeypatch):
    monkeypatch.setattr(lean_judge, "LEAN", tmp_path)
    (tmp_path / "Theorems.lean").write_text("import Spec\naxiom R1_axiom : R1 judgement\ntheorem R2_holds : R2 value := by decide +kernel\n"
                                            "theorem C1_holds : C1 judgement value := ⟨R1_axiom, R2_holds⟩\n", encoding="utf-8")
    assert lean_judge.cited_names() == ["R1_axiom", "R2_holds", "C1_holds"]
    record = llm_record("same")
    record["claims"].append({"id": "T1", "kind": "derived", "arguments": record["claims"][2]["arguments"], "premises": ["C1"]})
    record["lean_order"].append("T1")
    assert lean_judge.target_candidates(record, {"judgement", "value"}, {"T1"}) == [
        "theorem T1_holds : T1 judgement value := C1_holds", "theorem T1_fails : ¬ (T1 judgement value) := fun h => by first | exact (proved% C1_fails) h",
        "#print axioms T1_holds", "#print axioms T1_fails"]
