"""論文の照合の確かめ。スキーマと論文は、小さな作り物。GitHub から読む部分は、差し替える。"""
import json
import re

import pytest

from formal_first_verification.verifiers import llm_judge, paper

ADDRESS = "https://github.com/owner/study/blob/abc/formal/claims.json"


def schema(main_result=None) -> str:
    claim = lambda identifier, result, **more: {"id": identifier, "group": "g", "proposition": f"abbrev {identifier} : Prop := True",
                                                "explanation": "説明の文", **more, "result": result}
    record = {
        "main_claim": "C01",
        "preamble": "structure Check where",
        "declarations": [{"id": "C07", "group": "推論サーバー", "lean": 'def C07.value : Server :=\n  { memoryUsageLimitMebibytes := 8192, name := "llama_b1" }'}],
        "lean_order": ["R001", "R002", "R003", "R004", "C01", "P01"],
        "claims": [claim("R001", {"status": "verified", "verdict": "真", "axioms": []}),
                   claim("R002", {"status": "verified", "verdict": "偽", "axioms": []}),
                   claim("R003", {"status": "axiom", "axiom_kind": "airas", "axiom": "R003_axiom"}),
                   claim("R004", {"status": "judged", "verdict": "真", "axioms": []}),
                   claim("C01", main_result or {"status": "unverified", "reason": "値が取れない"}, premises=["R001", "R002", "R003", "R004"]),
                   claim("P01", {"status": "verified", "verdict": "偽", "axioms": []})],
        "variables": {"meanError": {"type": "ℚ", "meaning": "平均", "verified": {"value": "9270072992700731/10000000000000000", "mode": "full"}},
                      "check": {"type": "Check", "meaning": "照合", "verified": {"value": {
                          "requestCount": 137, "settings": [["temperature", "0.6"], ["top_k", "20"]],
                          "addedLines": [["T", "<a id=\"r0\"/>"], ["T", "50% of x_1"], ["U", "other"]]}, "mode": "full"}}},
        "specification_preamble": "structure Configuration where", "specifications": [{"id": "C07", "name": "s", "lean": "def s : Specification := sorry"}],
    }
    return json.dumps(record, ensure_ascii=False, indent=2) + "\n"


def line_of(text: str, start: str) -> int:
    return next(n for n, line in enumerate(text.split("\n"), 1) if line.startswith(start))


def test_values_are_read_from_the_schema_with_the_line_they_come_from():
    text = schema()
    assert paper.embedding(text, "value:meanError") == ([("0.9270", line_of(text, '    "meanError": {'))], "\\newline ")
    assert paper.embedding(text, "value:check.requestCount")[0] == [("137", line_of(text, '    "check": {'))]
    assert paper.embedding(text, "value:check.settings.temperature")[0][0][0] == "0.6"
    assert [shown for shown, _ in paper.embedding(text, "value:check.addedLines.T")[0]] == ['<a id="r0"/>', "50% of x_1"]
    lean_line = line_of(text, '      "lean": "def C07.value')
    assert paper.embedding(text, "declared:C07.memoryUsageLimitMebibytes") == ([("8192", lean_line)], "")
    assert paper.embedding(text, "declared:C07.name") == ([("llama_b1", lean_line)], "")


def test_verdicts_counts_and_lists_cover_the_claims_under_the_main_claim():
    text = schema()
    lines = text.split("\n")
    shown, line = paper.embedding(text, "verdict:R002")[0][0]
    assert shown == "偽" and lines[line - 1].strip() == '"verdict": "偽",'
    shown, line = paper.embedding(text, "verdict:C01")[0][0]
    assert shown == "値が取れない" and lines[line - 1].strip() == '"status": "unverified",'
    assert paper.embedding(text, "claim:R003")[0] == [("R003", line_of(text, '      "id": "R003"'))]
    count = lambda name: paper.embedding(text, f"count:{name}")[0][0][0]
    # P01 は、メインの主張の下に無いので、数えない
    assert [count(name) for name in ("all", "true", "judged", "false", "axiom", "unverified", "unverifiable")] == ["5", "2", "1", "1", "1", "1", "0"]
    assert paper.embedding(text, "list:false") == ([("R002", line_of(text, '      "id": "R002"'))], "、")


def test_an_unknown_name_stops_the_build():
    for name in ("value:missing", "declared:C07.missing", "verdict:R999", "other:x"):
        with pytest.raises((KeyError, ValueError, StopIteration)):
            paper.embedding(schema(), name)


SOURCE = r"""\documentclass[twocolumn]{jarticle}
\usepackage{jsaiac}
\input{values}
\title{\jtitle{題} \etitle{Title}}
\jaddress{連絡先 123-4567}
\author{\jname{著者\first} \ename{Author 2}}
\affiliate{\jname{\first{}所属 3} \ename{Affiliation}}
\begin{abstract}
The mean is \schema{value:meanError}. % 99 は、コメント
\end{abstract}
\begin{document}
\maketitle
\section{結果}\label{sec:1}
メインの主張 \schema{claim:C01} の判定は、\schema{verdict:C01}、である。偽は \schema{list:false} の \schema{count:false} 件。
上限は \schema{declared:C07.memoryUsageLimitMebibytes} MiB。足した行: \schema{value:check.addedLines.T}
\begin{tabular}{p{20mm}l} a & b \end{tabular}
\begin{thebibliography}{9}
\bibitem{a} 著者: 題, 2026.
\end{thebibliography}
\end{document}
"""


def test_numbers_written_outside_the_embeddings_are_found():
    assert paper.written_numbers(SOURCE) == []
    assert paper.written_numbers(SOURCE.replace("である。", "である（全 137 問、0.5 以下、２回）。")) == ["137", "0.5", "２"]
    # \target の番号は数えない。文の中の数は数える
    assert paper.written_numbers(SOURCE.replace("上限は", "\\target{T01}{全 137 問。}上限は")) == ["137"]


REVIEW_SOURCE = r"""\documentclass[twocolumn]{jarticle}
\input{values}
\title{\jtitle{題。}}
\begin{abstract}
要旨の文。
\end{abstract}
\begin{document}
\maketitle
\section{結果。}
% コメントの文。
平均は \schema{value:meanError} である。説明の文。\target{T01}{真の文、
\schema{value:meanError}。}\target{T02}{値が取れない文。}行をまたぐ文は、
ここで終わる。終わらない行
\begin{table*}
表の中の文。
\end{table*}
\begin{itemize}
\item 項目の文。
\end{itemize}
\begin{thebibliography}{9}
\bibitem{a} 文献の文。
\end{thebibliography}
\end{document}
"""


def test_the_review_view_numbers_sentences_and_colors_the_ones_not_backed_by_a_true_target_claim(tmp_path, monkeypatch):
    verdicts = {"T01": "真", "T02": None}
    view = paper.review_view(REVIEW_SOURCE, verdicts)
    assert "\\unbackedsentence{要旨の文。}\n\\end{abstract}" in view
    # 埋め込みがあっても、ターゲット主張の無い文は赤
    assert ("\\unbackedsentence{平均は \\schema{value:meanError} である。}\\unbackedsentence{説明の文。}"
            "\\backedsentence{\\target{T01}{真の文、\n\\schema{value:meanError}。}}\\unbackedsentence{\\target{T02}{値が取れない文。}}"
            "\\unbackedsentence{行をまたぐ文は、\nここで終わる。}終わらない行\n") in view
    assert view.count("\\backedsentence{") == 1 and view.count("\\unbackedsentence{") == 5
    # 印の定義は、要旨の前に、1 回だけ入る。印を外すと、元のファイルに戻る
    assert view.count(paper.REVIEW_PREAMBLE) == 1 and view.index(paper.REVIEW_PREAMBLE) < view.index("\\begin{abstract}")
    unmarked = re.sub(r"\\(?:un)?backedsentence\{(.*?。\}?)\}", r"\1", view.replace(paper.REVIEW_PREAMBLE + "\n", ""), flags=re.S)
    assert unmarked == REVIEW_SOURCE

    # 番号が、ターゲット主張のファイルに無ければ、止める
    with pytest.raises(ValueError):
        paper.review_view(REVIEW_SOURCE, {"T01": "真"})

    monkeypatch.chdir(tmp_path)
    (tmp_path / "formal").mkdir()
    (tmp_path / "formal" / "target_claims.json").write_text(json.dumps({"target_claims": [
        {"id": "T01", "result": {"status": "verified", "verdict": "真"}}, {"id": "T02", "result": {"status": "unverified"}}]}), encoding="utf-8")
    (tmp_path / "main.tex").write_text(REVIEW_SOURCE, encoding="utf-8")
    paper.write_review_view("main.tex", "review.tex")
    assert (tmp_path / "review.tex").read_text(encoding="utf-8") == view


def test_definitions_hold_the_text_and_the_link_for_each_used_name():
    text = schema()
    defined = paper.definitions(text, SOURCE, ADDRESS)
    assert paper.used_names(SOURCE)[:2] == ["value:meanError", "claim:C01"]
    bodies = dict(paper.DEFINED.findall(defined))
    assert set(bodies) == set(paper.used_names(SOURCE))
    assert bodies["value:meanError"] == f"\\mbox{{\\href{{{ADDRESS}\\#L{line_of(text, '    \"meanError\": {')}}}{{0.9270}}}}"
    # TeX の特別な字は、逃がす。空白、>、/ の後ろで分けたものごとに、リンクが付く
    shown, links = paper._parts(bodies["value:check.addedLines.T"])
    assert shown == "\\textless{}a id=\"r0\"/\\textgreater{}\\newline 50\\% of x\\_1" and len(links.split()) == 6
    linked = paper._linked("a><b c", "T")
    assert linked == "\\mbox{\\href{T}{a\\textgreater{}}}\\allowbreak \\mbox{\\href{T}{\\textless{}b}} \\mbox{\\href{T}{c}}"
    assert paper._parts(linked) == ("a\\textgreater{}\\textless{}b c", "T T T")
    # URL は / の後ろで、長い字の並びは 16 字ごとに分ける
    assert paper._parts(paper._linked("https://x.org/" + "0123456789abcdef" * 2 + "01", "T")) == (
        "https://x.org/" + "0123456789abcdef" * 2 + "01", "T T T T T T")
    assert "\\providecommand{\\target}[2]{#2}" in defined.split("\n")
    assert paper.filled(SOURCE, defined).count("\\schema{") == 0 and "判定は、値が取れない、である" in paper.filled(SOURCE, defined)


@pytest.fixture
def built(monkeypatch):
    """ビルドの run の artifact と、その commit のファイルを、作り物に差し替える。"""
    def build(source=SOURCE, values=None, committed_schema=None, verification_output=None, committed_source=None):
        text = schema()
        files = {"main.tex": source, "values.tex": values if values is not None else paper.definitions(text, source, "https://github.com/owner/study/blob/abc/formal/claims.json")}
        monkeypatch.setattr(paper, "_build", lambda repository, mode: ({"head_sha": "abc"}, files))
        monkeypatch.setattr(paper, "_committed", lambda repository, commit, path: (committed_schema or text) if path.endswith("claims.json")
                            else (committed_source or source))
        monkeypatch.setattr(paper, "_verification_output", lambda repository, mode: verification_output or text)
        return paper.paper_check("owner/study", "full", "v", "paper/main.tex", "C01")
    return build


def test_a_paper_built_from_the_schema_matches_it(built):
    check = built()
    assert (check["source"], check["mainClaim"], check["buildCommit"]) == ("paper/main.tex", "C01", "abc")
    assert check["sourceMatchesBuildCommit"] and check["schemaMatchesVerificationOutput"]
    assert check["embeddedValues"] == check["schemaValues"] and check["links"] == check["sourceLines"] and check["writtenNumbers"] == []
    assert check["embeddedValueChecksums"] == check["schemaValueChecksums"] and check["linkChecksums"] == check["sourceLineChecksums"]
    assert all(len(checksum) == 64 for name, checksum in check["embeddedValueChecksums"] + check["linkChecksums"])
    assert check["embeddedVerdicts"] == ["C01"] and check["nonTrueClaims"] == ["R002", "C01"] and check["embeddedClaims"] == ["C01", "R002"]


def test_changed_values_links_and_files_are_found(built):
    defined = paper.definitions(schema(), SOURCE, ADDRESS)
    check = built(values=defined.replace("{0.9270}", "{0.5000}").replace("blob/abc", "blob/def"))
    assert ("value:meanError", "0.5000") in check["embeddedValues"] and ("value:meanError", "0.9270") in check["schemaValues"]
    assert all(link not in check["sourceLines"] for link in check["links"])
    assert check["embeddedValueChecksums"] != check["schemaValueChecksums"]
    assert all(link not in check["sourceLineChecksums"] for link in check["linkChecksums"])
    check = built(committed_source=SOURCE + "%", verification_output=schema().replace("137", "138"))
    assert not check["sourceMatchesBuildCommit"] and not check["schemaMatchesVerificationOutput"]
    # 論文に書いていない、真でない主張は、埋め込んだ主張に入らない
    check = built(source=SOURCE.replace("\\schema{list:false}", ""))
    assert "R002" not in check["embeddedClaims"] and "R002" in check["nonTrueClaims"]


def test_the_record_shown_to_the_judge_has_propositions_results_and_values_without_explanations():
    shown = llm_judge.record_text(json.loads(schema()))
    assert "abbrev R002 : Prop := True" in shown and "-- R002 (g), result: false" in shown and "meanError : ℚ, 平均," in shown
    assert "説明の文" not in shown and "P01" not in shown


def test_the_answer_about_a_paper_is_read_by_its_viewpoints():
    answer = json.dumps({name: {"verdict": "same", "reason": ""} for name in llm_judge.PAPER_VIEWPOINTS} | {
        "results": {"verdict": "different", "reason": "「小さい」と書いているが、値は大きい"}})
    read = llm_judge.read_answer(answer, llm_judge.PAPER_VIEWPOINTS)
    assert read["verdict"] == "different" and read["reason"] == "results: 「小さい」と書いているが、値は大きい"
    assert llm_judge.read_answer(answer)["verdict"] == "inconclusive"
