"""ターゲット主張を、スキーマの主張に足す所、文の照合、論文を組む所の確かめ。Lean の出力と、LLM の返答は、作り物。"""
import json

import pytest

from formal_first_verification.verifiers import lean_judge, target_claims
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


def judged_schema():
    """値と判定の入ったスキーマ（判定は、検証の出力の形）。"""
    record = schema()
    record |= {"preamble": "structure Check where\n  count : ℕ", "declarations": [],
               "variables": record["variables"] | {"check": {"type": "Check", "meaning": "数えた結果", "verified": {"value": {"count": 3}}}}}
    record["claims"][0] |= {"explanation": "数えた数は、宣言のとおり。", "result": {"status": "verified", "verdict": "真", "axioms": []}}
    record["claims"][1] |= {"explanation": "数える工程。\n- R1 が成り立つ", "result": {"status": "verified", "verdict": "真", "axioms": []}}
    return record


def test_the_sentences_are_shown_to_the_judge_with_their_propositions_and_values(monkeypatch):
    record = judged_schema()
    targets = [{"id": "T1", "content_proposition": "check.count = 3", "sentence": "数は \\schema{value:check.count} 個で、x\\_1 である。"},
               {"id": "T2", "content_proposition": "check.count = 3", "sentence": "数は 3 個で、増えた。"}]
    asked = {}

    def answer(model, instruction, question):
        asked.update(model=model, question=question)
        return '{"T1": {"verdict": "same", "reason": ""}, "T2": {"verdict": "different", "reason": "増えたとは言っていない"}}'

    monkeypatch.setattr(target_claims.llm_judge, "_answer", answer)
    check = target_claims.check_sentences(record, json.dumps(record, ensure_ascii=False, indent=2), targets, "rikyu/model")
    assert "Proposition (Lean 4): check.count = 3" in asked["question"] and "- check : Check, 数えた結果, {\"count\": 3}" in asked["question"]
    # 埋め込みは値に、TeX の逃がしは元の字にして見せる
    assert "Sentence: 数は 3 個で、x_1 である。" in asked["question"] and "structure Check where" in asked["question"]
    assert check["verdicts"] == {"T1": {"verdict": "same", "reason": ""}, "T2": {"verdict": "different", "reason": "増えたとは言っていない"}}
    assert check["model"] == "rikyu/model" and len(check["instructionSha256"]) == 64


def test_the_paper_has_only_true_and_matching_sentences_and_the_review_view_links_them_to_their_trees():
    record = judged_schema()
    true = {"status": "verified", "verdict": "真", "axioms": []}
    stored = {"paper": {"title": "題", "sections": [{"heading": "設定", "targets": ["T1", "T2"]}, {"heading": "結果", "targets": ["T3"]}]},
              "target_claims": [
                  {"id": "T1", "premises": ["C1"], "content_proposition": "check.count = 3", "sentence": "数は 3 個である。",
                   "result": true, "sentence_check": {"verdict": "same", "reason": ""}},
                  {"id": "T2", "premises": ["C1"], "content_proposition": "check.count = 3", "sentence": "数は 3 個で、増えた。",
                   "result": true, "sentence_check": {"verdict": "different", "reason": "増えたとは言っていない"}},
                  {"id": "T3", "premises": ["C1"], "content_proposition": "missing = 1", "sentence": "無い値は 1 である。",
                   "result": {"status": "unverified", "reason": "値が取れない: missing（スキーマに、検証済みの値が無い）"}}]}
    main, review = target_claims.paper_sources(record, stored)
    # 論文: 出す文だけ。出す文の無い節は、見出しも出さない
    assert "\\section{設定}\n数は 3 個である。\n\n\\end{document}" in main and "増えた" not in main and "結果" not in main
    assert "\\jtitle{題}" in main and "\\input{values}" in main
    # 開発用の版: すべての文に番号。出す文は、番号からツリーへ。ほかは赤で、理由付き
    assert "数は 3 個である。\\textsuperscript{\\hyperlink{tree-T1}{1}}" in review
    assert "\\textcolor{unbackedsentence}{数は 3 個で、増えた。\\textsuperscript{2}（T2。文の照合: different（増えたとは言っていない））}" in review
    assert "\\textsuperscript{3}（T3。Lean: 値が取れない（missing（スキーマに、検証済みの値が無い）））}" in review
    tree = review[review.index("\\hypertarget{tree-T1}"):]
    assert "tree-T2" not in tree and tree.index("内容の式 \\texttt{check.count = 3}") < tree.index("C1 真: 数える工程。") < tree.index("R1 真: 数えた数は")
    assert "\\hangindent=3.0em\\hspace*{1.5em}C1 真" in tree
