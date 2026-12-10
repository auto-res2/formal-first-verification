"""ターゲット主張を、スキーマの主張に足す所、文の照合、論文を組む所の確かめ。Lean の出力と、LLM の返答は、作り物。"""
import json
import subprocess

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
    record = with_target_claims(schema(), [target], {})
    added = record["claims"][-1]
    # 引数は、スキーマの変数の順。点の後ろの名前（count）と、頼る主張が使わない値（missing）は、引数にしない
    assert added["proposition"] == 'abbrev T1 (other : String) (check : Check) : Prop :=\n  C1 check ∧\n  (check.count = 3 ∧ other = "check")'
    assert record["lean_order"] == ["R1", "C1", "T1"]
    # ターゲット主張の定理だけを書き、C1 の定理は、本番の検証のもの（Theorems.lean）を引く
    assert lean_judge.target_candidates(record, {"other", "check"}, {"T1"}) == [
        "theorem T1_holds : T1 other check := ⟨C1_holds, by decide +kernel⟩",
        "theorem T1_fails : ¬ (T1 other check) := fun h => by first | exact (proved% C1_fails) h.1 | exact absurd h.2 (by decide +kernel)",
        "#print axioms T1_holds", "#print axioms T1_fails"]


def test_a_target_claim_over_a_value_the_schema_lacks_is_unverified():
    target = {"id": "T1", "premises": ["C1"], "content_proposition": "missing = 1", "explanation": ""}
    record = with_target_claims(schema(), [target], {})
    assert "theorem T1_holds" not in "\n".join(lean_judge.candidates(record, {"other", "check"}))
    results = lean_judge.judge(record, {"R1_holds": [], "C1_holds": []}, {"missing": "スキーマに、検証済みの値が無い"}, {})
    assert results["C1"]["verdict"] == "真"
    assert results["T1"] == {"status": "unverified", "reason": "値が取れない: missing（スキーマに、検証済みの値が無い）"}


@pytest.mark.parametrize("target", [{"id": "C1", "premises": ["R1"]}, {"id": "T1", "premises": ["C9"]}, {"id": "T1"}])
def test_a_target_claim_must_have_a_new_number_and_rely_on_claims_of_the_schema(target):
    with pytest.raises(ValueError):
        with_target_claims(schema(), [target | {"explanation": ""}], {})


def judged_schema():
    """値と判定の入ったスキーマ（判定は、検証の出力の形）。"""
    record = schema()
    record |= {"preamble": "structure Check where\n  count : ℕ", "declarations": [{"id": "C1", "lean": "def C1.value : Check := { count := 3 }"}],
               "variables": record["variables"] | {"check": {"type": "Check", "meaning": "数えた結果", "verified": {"value": {"count": 3}}}}}
    record["claims"][0] |= {"explanation": "数えた数は、宣言のとおり。", "result": {"status": "verified", "verdict": "真", "axioms": []},
                            "proposition": "abbrev R1 (declared : Check) (check : Check) : Prop := declared = check"}
    record["claims"][1] |= {"explanation": "数える工程。\n- R1 が成り立つ", "result": {"status": "verified", "verdict": "真", "axioms": []},
                            "proposition": "abbrev C1 (check : Check) : Prop :=\n  R1 C1.value check"}
    return record


def test_the_sentence_conditions_are_added_to_the_target_claim_in_the_second_stage():
    target = {"id": "T1", "premises": ["C1"], "sentence": "数は \\schema{value:check.count} 個で、宣言は \\schema{declared:C1.count} 個である。",
              "sentence_check": {"verdict": "same", "reason": ""}}
    condition = target_claims.sentence_values(judged_schema(), target)
    # 埋め込みは、変数の名前と、宣言の番号。C1 とその下の行が使うものだけを、埋め込んでよい
    assert condition == {"writtenNumbers": [], "propositionNumbers": [], "embeddedValues": ["check", "C1"], "targetValues": ["C1", "check"],
                         "sentenceCount": 1, "fidelity": "same"}
    record = with_target_claims(judged_schema(), [target], {"T1": condition})
    assert record["claims"][-1]["proposition"] == (
        "abbrev T1 (check : Check) (sentenceT1 : SentenceCheck) : Prop :=\n  C1 check ∧\n  ((∀ n ∈ sentenceT1.writtenNumbers, n ∈ sentenceT1.propositionNumbers) ∧ "
        "(∀ v ∈ sentenceT1.embeddedValues, v ∈ sentenceT1.targetValues) ∧ sentenceT1.sentenceCount = 1 ∧ sentenceT1.fidelity = \"same\")")
    assert record["variables"]["sentenceT1"]["verified"] == {"value": condition}
    assert "theorem T1_holds : T1 check sentenceT1 := ⟨C1_holds, by decide +kernel⟩" in lean_judge.target_candidates(record, {"check", "sentenceT1"}, {"T1"})
    # 文の条件の型と値は、スキーマ（Spec.lean）に足さず、ターゲット主張のファイル（Targets.lean）に置く
    assert target_claims.sentence_definitions({"T1": condition})[1] == (
        'def sentenceT1 : SentenceCheck := { writtenNumbers := [], propositionNumbers := [], embeddedValues := ["check", "C1"], '
        'targetValues := ["C1", "check"], sentenceCount := 1, fidelity := "same" }')


@pytest.mark.parametrize("written", [{"id": "T1", "premises": ["C02"], "covers": "C02"}, {"id": "T1", "premises": ["C02"], "content_proposition": "count = 3"},
                                     {"id": "T1", "negates": "TC02"}, {"id": "T1", "premises": ["L01"], "predicted": "C01"}, {"id": "T1", "premises": ["R1"]},
                                     {"id": "T1", "unverifiable": "研究の動機"}, {"id": "T1", "premises": []}])
def test_a_target_claim_the_agent_writes_is_only_a_list_of_declared_claims(written):
    """C の無いターゲット主張（検証不能の文だけのものを含む）は、作れない。"""
    with pytest.raises(ValueError):
        target_claims.merged([written | {"sentence": "a"}], [{"id": "TC02", "covers": "C02", "premises": ["C02"], "explanation": "e"}])


def declared_schema():
    """記録の条件の行（R1）、宣言と比べる行（R2）、値の取れない行（R3）、それらに頼る工程（C02、C03）と、値を比べるメインの主張（C01）。"""
    artifact, count, log = ({"name": name, "type": kind} for name, kind in (("artifact", "Artifact"), ("count", "ℕ"), ("log", "String")))
    return {"main_claim": "C01",
            "claims": [{"id": "R1", "kind": "", "condition": "artifact への記録条件", "arguments": [artifact]},
                       {"id": "R2", "kind": "", "condition": "宣言一致の条件", "arguments": [{"name": "declared", "type": "ℕ"}, count],
                        "declared": {"declared": "C02.value"}},
                       {"id": "R3", "kind": "", "condition": "コードの条件", "arguments": [log]},
                       {"id": "C02", "kind": "derived", "premises": ["R1", "R2"], "arguments": [artifact, count], "explanation": "数える工程。\n- R1、R2"},
                       {"id": "C03", "kind": "derived", "premises": ["R3"], "arguments": [log], "explanation": "ログを見る工程。"},
                       {"id": "C01", "kind": "derived", "premises": ["C02", "C03"], "comparison": True, "arguments": [artifact, count, log],
                        "explanation": "メイン。", "proposition": "abbrev C01 (artifact : Artifact) (count : ℕ) (log : String) : Prop :=\n"
                                                                "  C02 artifact\n    count ∧\n  C03 log ∧\n  count < 5"},
                       {"id": "L01", "kind": "derived", "premises": ["R1"], "arguments": [artifact], "explanation": "宣言。"},
                       {"id": "P01", "kind": "derived", "premises": ["C01"], "arguments": [], "explanation": "論文。"}]}


def test_a_target_claim_is_made_for_each_declared_claim_from_its_verdict():
    true, false = {"status": "verified", "verdict": "真"}, {"status": "verified", "verdict": "偽"}
    results = {"R1": true, "R2": false, "R3": {"status": "unverified", "reason": "値が取れない: log（ブランチが無い）"},
               "C02": false, "C03": {"status": "unverified", "reason": "値が取れない: log（ブランチが無い）"}, "C01": false}
    made = target_claims.declared_targets(declared_schema(), results)
    # 偽の工程は、記録の条件に頼って、偽の行の否定を言う。判定の決まらない工程も、その工程だけに頼る（C の無い T は作らない）。
    # メインの主張は、前提に真でない C があれば、その主張だけに頼る（偽の T）
    assert made == [{"id": "TC02", "covers": "C02", "premises": ["R1"], "content_proposition": "¬ (R2 C02.value count)", "explanation": "C02 の宣言と違った所"},
                    {"id": "TC03", "covers": "C03", "premises": ["C03"], "explanation": "ログを見る工程。"},
                    {"id": "TC01", "covers": "C01", "premises": ["C01"], "explanation": "メイン。"}]
    # 前提が決まらないだけでも、同じ（決まらない C を外して、比較の否定を言わない）
    made = target_claims.declared_targets(declared_schema(), {"R1": true, "R2": true, "C02": true, "C03": results["C03"], "C01": false})
    assert made[2] == {"id": "TC01", "covers": "C01", "premises": ["C01"], "explanation": "メイン。"}
    # 工程がすべて真で、値の比較が偽なら、同じ前提と、比較の否定。真の工程は、その工程に頼るだけ
    made = target_claims.declared_targets(declared_schema(), {"R1": true, "R2": true, "R3": true, "C02": true, "C03": true, "C01": false})
    assert made[0] == {"id": "TC02", "covers": "C02", "premises": ["C02"], "explanation": "数える工程。"}
    assert made[2] == {"id": "TC01", "covers": "C01", "premises": ["C02", "C03"], "content_proposition": "¬ (count < 5)",
                       "explanation": "C01 の値の比較が成り立たない"}
    made = target_claims.declared_targets(declared_schema(), {"R1": true, "R2": true, "R3": true, "C02": true, "C03": true, "C01": true})
    assert made[2] == {"id": "TC01", "covers": "C01", "premises": ["C01"], "explanation": "メイン。"}


def test_a_sentence_may_embed_only_the_values_and_declarations_of_its_claims():
    record = declared_schema() | {"variables": {"artifact": {"type": "Artifact"}, "count": {"type": "ℕ"}, "log": {"type": "String"}}}
    record["claims"][5]["proposition"] = record["claims"][5]["proposition"].replace("count < 5", "count < C02.value")
    sentence = {"sentence": "数は \\schema{value:count} で、上限は \\schema{declared:C02.limit} だった。", "sentence_check": {"verdict": "same", "reason": ""}}
    over_c02 = target_claims.sentence_values(record, {"id": "T1", "premises": ["C02"]} | sentence)
    assert over_c02["embeddedValues"] == ["count", "C02"] and over_c02["targetValues"] == ["C02", "artifact", "count"]
    assert target_claims.passes(over_c02)
    # 頼らない主張の値は書けない
    over_c03 = target_claims.sentence_values(record, {"id": "T2", "premises": ["C03"]} | sentence)
    assert over_c03["targetValues"] == ["log"] and not target_claims.passes(over_c03)
    # 文は 1 つだけ
    assert not target_claims.passes(over_c02 | {"sentenceCount": 2})


def test_the_made_target_claims_keep_the_sentences_the_agent_wrote():
    written = [{"id": "T1", "premises": ["C02"], "explanation": "", "sentence": "a"},
               {"id": "TC02", "content_proposition": "前の式", "sentence": "b", "result": {}}]
    made = [{"id": "TC02", "covers": "C02", "premises": ["C02"], "explanation": "e"}, {"id": "TC03", "covers": "C03", "premises": ["C03"], "explanation": "r"}]
    assert target_claims.merged(written, made) == [written[0], {"id": "TC02", "sentence": "b", "result": {}, "covers": "C02", "premises": ["C02"],
                                                                "explanation": "e"}, made[1]]


def test_the_sentences_are_shown_to_the_judge_with_their_propositions_and_values(monkeypatch):
    record = judged_schema()
    true, false, unverified = {"verdict": "真"}, {"verdict": "偽"}, {"status": "unverified", "reason": "値が取れない: log"}
    targets = [{"id": "T1", "content_proposition": "check.count = 3", "sentence": "数は \\schema{value:check.count} 個で、x\\_1 である。", "content_result": true},
               {"id": "TC1", "premises": ["C1"], "sentence": "数は、宣言のとおり \\schema{value:check.count} 個だった。", "content_result": true},
               {"id": "TC2", "premises": ["C1"], "sentence": "数は、宣言のとおりではなかった。", "content_result": false},
               {"id": "TC3", "premises": ["C1"], "sentence": "数は、事前に決めたとおりだった。", "content_result": unverified}]
    asked = {}

    def answer(model, instruction, question):
        asked.update(model=model, question=question)
        return json.dumps({name: {"verdict": "same", "reason": ""} for name in ("T1", "TC1", "TC2", "TC3")})

    monkeypatch.setattr(target_claims.llm_judge, "_answer", answer)
    check = target_claims.check_sentences(record, json.dumps(record, ensure_ascii=False, indent=2), targets, "rikyu/model")
    question = asked["question"]
    assert "Proposition (Lean 4):\ncheck.count = 3" in question and "- check : Check, 数えた結果, {\"count\": 3}" in question
    # 埋め込みは値に、TeX の逃がしは元の字にして見せる
    assert "Sentence: 数は 3 個で、x_1 である。" in question and "structure Check where" in question
    # 内容の式の無いものは、頼る主張の命題と、その下の行の命題と、参照する宣言と、文に埋め込んだ値
    shown = question[question.index("Target claim TC1"):question.index("Target claim TC2")]
    assert "abbrev C1 (check : Check)" in shown and "abbrev R1 (declared" in shown and "Declaration C1 (Lean 4):\ndef C1.value" in shown
    assert "- check : Check, 数えた結果" in shown
    assert check["verdicts"]["TC2"] == {"verdict": "same", "reason": ""} and len(check["instructionSha256"]) == 64
    # 偽のものは、命題の否定として照らす。判定の決まらないものは、真のものと同じく、命題を直した文として照らす
    negated = question[question.index("Target claim TC2"):question.index("Target claim TC3")]
    assert negated.startswith("Target claim TC2 (negation)\nProposition (Lean 4):\n") and "abbrev C1 (check : Check)" in negated
    assert 'A target claim of kind "negation"' in target_claims.SENTENCE_INSTRUCTION
    undetermined = question[question.index("Target claim TC3"):]
    assert undetermined.startswith("Target claim TC3 (translation)") and "abbrev C1 (check : Check)" in undetermined and "Declaration C1" in undetermined


def test_the_sentences_are_asked_in_groups_short_enough_for_the_judge(monkeypatch):
    record = judged_schema()
    targets = [{"id": f"T{n}", "content_proposition": "check.count = 3", "sentence": "数は 3 個である。", "content_result": {"verdict": "真"}} for n in range(3)]
    asked = []

    def answer(model, instruction, question):
        asked.append(question)
        names = [target["id"] for target in targets if f"Target claim {target['id']} " in question]
        return json.dumps({name: {"verdict": "same", "reason": ""} for name in names})

    monkeypatch.setattr(target_claims.llm_judge, "_answer", answer)
    one = len(target_claims.sentence_question(record, json.dumps(record), targets[:1]))
    monkeypatch.setattr(target_claims, "SENTENCE_QUESTION_LENGTH", one + 10)
    check = target_claims.check_sentences(record, json.dumps(record), targets, "rikyu/model")
    assert len(asked) == 3 and len(check["responses"]) == 3 and set(check["verdicts"]) == {"T0", "T1", "T2"}


def condition(written=(), proposition=(), fidelity="same", count=1):
    """文の条件の値。埋め込みは無い。"""
    return {"writtenNumbers": list(written), "propositionNumbers": list(proposition), "embeddedValues": [], "targetValues": [], "sentenceCount": count,
            "fidelity": fidelity}


def test_the_paper_has_true_false_and_undetermined_sentences_and_the_review_view_links_them_to_their_trees():
    record = judged_schema()
    true, false, same = ({"status": "verified", "verdict": "真", "axioms": []}, {"status": "verified", "verdict": "偽", "axioms": []},
                         {"verdict": "same", "reason": ""})
    unverified = {"status": "unverified", "reason": "値が取れない: log（ブランチが無い）"}
    stored = {"paper": {"title": "題", "sections": [{"heading": "設定", "targets": ["T1", "T2", "T3", "T4"]}, {"heading": "結果", "targets": ["T5", "T7"]}]},
              "target_claims": [
                  {"id": "T1", "premises": ["C1"], "content_proposition": "check.count = 3", "sentence": "数は 3 個である。", "content_result": true,
                   "result": true, "sentence_check": same, "sentence_condition": condition(["3"], ["3"])},
                  {"id": "T2", "premises": ["C1"], "content_proposition": "check.count = 3", "sentence": "数は 3 個で、増えた。", "content_result": true,
                   "result": false, "sentence_check": {"verdict": "different", "reason": "増えたとは言っていない"},
                   "sentence_condition": condition(["3"], ["3"], "different")},
                  {"id": "T3", "premises": ["C1"], "sentence": "ログは確かめられない。", "content_result": unverified, "result": unverified,
                   "sentence_check": same, "sentence_condition": condition()},
                  {"id": "T4", "premises": ["C1"], "sentence": "5 回試した。", "content_result": unverified, "result": unverified, "sentence_check": same,
                   "sentence_condition": condition(["5"])},
                  {"id": "T5", "premises": ["C1"], "content_proposition": "check.count = 4", "sentence": "数は 4 個ではなかった。", "content_result": false,
                   "result": false, "sentence_check": same, "sentence_condition": condition(["4"], ["4"])},
                  {"id": "T6", "premises": ["C1"], "explanation": "", "content_result": true, "result": true},
                  {"id": "T7", "premises": ["C1"], "content_result": true, "result": true}]}
    main, review = target_claims.paper_sources(record, stored)
    # 論文: 文の条件を満たす文は、判定によらず出す。色も、判定も書かない
    assert "\\section{設定}\n数は 3 個である。\nログは確かめられない。\n\\section{結果}\n数は 4 個ではなかった。\n\n\\end{document}" in main
    assert "\\jtitle{題}" in main and "\\input{values}" in main and "color" not in main
    # 開発用の版: どの文も、番号からツリーへ。判定の決まらない文は赤、偽の文は青で、判定付き
    assert "数は 3 個である。\\textsuperscript{\\hyperlink{tree-T1}{1}}" in review
    assert "\\textcolor{unbackedsentence}{ログは確かめられない。\\textsuperscript{\\hyperlink{tree-T3}{2}}（T3。値が取れない: log（ブランチが無い））}" in review
    assert "\\textcolor{falsesentence}{数は 4 個ではなかった。\\textsuperscript{\\hyperlink{tree-T5}{3}}（T5。偽）}" in review
    assert "T3 値が取れない: 頼る主張の判定が決まらない" in review and "T5 偽: 内容の式 \\texttt{check.count = 4}" in review
    tree = review[review.index("\\hypertarget{tree-T1}"):review.index("\\hypertarget{tree-T3}")]
    assert tree.index("内容の式 \\texttt{check.count = 3}") < tree.index(
        "文の条件: 埋め込み以外の数 3（内容の式に出る数だけ）、埋め込み なし（命題の C の値だけ）、文の数 1、文の照合 same") < tree.index(
        "C1 真: 数える工程。") < tree.index("R1 真: 数えた数は")
    assert "\\hangindent=3.0em\\hspace*{1.5em}C1 真" in tree
    excluded = review[review.index("論文に出さなかった"):]
    assert "T2: 文の条件が通らない。埋め込み以外の数: 3。命題の C の値でない埋め込み: なし。文の数: 1。文の照合: different（増えたとは言っていない）" in excluded
    assert "T4: 文の条件が通らない。埋め込み以外の数: 5。命題の C の値でない埋め込み: なし。文の数: 1。文の照合: same" in excluded
    assert "T7: 文が無い" in excluded and "T6: 論文の並びに無い" in excluded


def test_the_paper_wide_condition_is_a_lean_row_over_the_check_of_the_built_paper():
    record = target_claims.paper_check_record({"declaredClaims": ["C01"]}, ["propext"])
    assert record["lean_order"] == ["TP01"] and record["axioms"] == ["propext"] and record["preamble"].startswith("structure TargetPaperCheck where")
    lines = lean_judge.candidates(record, {"targetPaperCheck"})
    assert "theorem TP01_holds : TP01 targetPaperCheck := by decide +kernel" in lines
    assert "(∀ t ∈ targetPaperCheck.currentTargets, t ∈ targetPaperCheck.tiedTargets)" in record["claims"][0]["proposition"]


def test_a_target_claim_is_tied_to_a_declared_claim_by_its_premises_or_what_it_covers():
    targets = [{"id": "T1", "premises": ["C02", "C03"]}, {"id": "TC02", "covers": "C02", "premises": ["R1"]}, {"id": "T2", "premises": ["L01"]}, {"id": "T3"}]
    assert target_claims.tied_targets(targets) == ["T1", "TC02"]


def test_the_history_gives_every_target_claim_that_was_judged_and_every_one_whose_content_was_false(tmp_path, monkeypatch):
    """C の一覧だけのもの（T3）の偽は、数えない。"""
    monkeypatch.chdir(tmp_path)
    git = lambda *arguments: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *arguments], check=True, capture_output=True)
    git("init", "-q")
    path = tmp_path / "formal" / "target_claims.json"
    path.parent.mkdir()
    for targets in ([{"id": "T1", "content_proposition": "x = 1", "content_result": {"verdict": "偽"}}, {"id": "T2"}],
                    [{"id": "T2", "content_result": {"verdict": "真"}}, {"id": "T3", "premises": ["C02"], "content_result": {"verdict": "偽"}}]):
        path.write_text(json.dumps({"target_claims": targets}))
        git("add", ".")
        git("commit", "-q", "-m", "x")
    assert target_claims.judged_history("HEAD") == ({"T1", "T2", "T3"}, {"T1"})


def test_the_abstract_repeats_sentences_with_one_tree_and_the_references_follow_the_body():
    record = judged_schema()
    true, same = {"status": "verified", "verdict": "真", "axioms": []}, {"verdict": "same", "reason": ""}
    stored = {"paper": {"title": "題", "abstract": ["T1"], "sections": [{"heading": "設定", "targets": ["T1"]}], "references": ["文献 A"]},
              "target_claims": [{"id": "T1", "premises": ["C1"], "content_proposition": "check.count = 3", "sentence": "数は 3 個である。",
                                 "content_result": true, "result": true, "sentence_check": same, "sentence_condition": condition(["3"], ["3"])}]}
    main, review = target_claims.paper_sources(record, stored)
    assert ("\\begin{document}\n\\begin{abstract}\n数は 3 個である。\n\\end{abstract}\n\\maketitle\n\n\\section{設定}\n数は 3 個である。\n\n"
            "\\begin{thebibliography}{9}\n\\bibitem{r1} 文献 A\n\\end{thebibliography}") in main
    assert "\\hyperlink{tree-T1}{1}" in review and "\\hyperlink{tree-T1}{2}" in review and review.count("\\hypertarget{tree-T1}") == 1
