"""LLM as a judge（観点ごとの判定）の確かめ。LLM、GitHub、Lean は、呼ばない。"""
import io
import json

import pytest

from formal_first_verification.verifiers import lean_judge, llm_judge

SOURCE = '''import numpy

LIMIT = 3


def helper(values):
    return numpy.asarray(values)


def unused(values):
    return values


class Scaler:
    def scale(self, values):
        return values * LIMIT


def step(values):
    return Scaler().scale(helper(values))
'''


def answer(**verdicts):
    entries = {name: {"verdict": "same", "reason": ""} for name in llm_judge.VIEWPOINTS}
    return json.dumps(entries | {name: {"verdict": verdict, "reason": f"about {name}"} for name, verdict in verdicts.items()})


def test_the_step_is_shown_with_what_it_uses_and_without_the_other_functions():
    shown = llm_judge.step_source(SOURCE, "src/steps.py", "step")
    assert "def helper(values)" in shown and "class Scaler" in shown and "def step(values)" in shown
    # import と、一番上の段の定数は残す。工程の関数から使わない関数は、見せない
    assert "import numpy" in shown and "LIMIT = 3" in shown
    assert "def unused" not in shown
    assert shown.index("import numpy") < shown.index("def helper") < shown.index("class Scaler") < shown.index("def step")


def test_each_viewpoint_gets_a_verdict_and_one_difference_makes_the_whole_different():
    read = llm_judge.read_answer("Here: " + answer(data_leak="different", other="inconclusive"))
    assert [viewpoint["name"] for viewpoint in read["viewpoints"]] == list(llm_judge.VIEWPOINTS)
    assert {viewpoint["name"]: viewpoint["verdict"] for viewpoint in read["viewpoints"]} == {
        "forwarded": "same", "data_specific_branch": "same", "data_leak": "different", "selection_by_evaluation": "same", "other": "inconclusive"}
    assert read["verdict"] == "different"
    assert read["reason"] == "data_leak: about data_leak / other: about other"


def test_all_same_is_same_and_an_undecided_viewpoint_makes_the_whole_inconclusive():
    assert llm_judge.read_answer(answer())["verdict"] == "same"
    assert llm_judge.read_answer(answer())["reason"] == ""
    assert llm_judge.read_answer(answer(forwarded="inconclusive"))["verdict"] == "inconclusive"


def test_a_viewpoint_that_cannot_be_read_is_inconclusive():
    missing = json.loads(answer())
    del missing["other"]
    missing["data_leak"] = {"verdict": "fine"}
    read = llm_judge.read_answer(json.dumps(missing))
    assert read["verdict"] == "inconclusive"
    assert read["reason"] == f"data_leak: {llm_judge.UNREADABLE} / other: {llm_judge.UNREADABLE}"
    assert llm_judge.read_answer("no JSON here")["verdict"] == "inconclusive"


def test_the_judgement_shows_every_part_and_keeps_the_model_the_instruction_and_the_answer(monkeypatch):
    sent = {}

    def fake(request, timeout):
        sent["url"], sent["body"], sent["authorization"] = request.full_url, json.loads(request.data), request.get_header("Authorization")
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": answer(forwarded="different")}}]}).encode())

    monkeypatch.setenv(llm_judge.RIKYU_KEY, "test-key")
    monkeypatch.setattr(llm_judge.urllib.request, "urlopen", fake)
    judgement = llm_judge.ask("rikyu/some-model", "def s : Specification := ...", "def C10.value : Metric := ...", "def step(x):\n    return x * 0.98",
                              "print(step(1))", ["数のリテラル: 0.98（step の 2 行目）"])
    assert sent["url"] == llm_judge.RIKYU and sent["authorization"] == "Bearer test-key" and sent["body"]["model"] == "some-model"
    assert sent["body"]["messages"][0]["content"] == llm_judge.INSTRUCTION
    question = sent["body"]["messages"][1]["content"]
    assert all(part in question for part in ["def s : Specification", "def C10.value", "def step(x)", "print(step(1))", "- 数のリテラル: 0.98"])
    assert judgement["verdict"] == "different" and judgement["reason"] == "forwarded: about forwarded"
    assert judgement["forwardedItems"] == ["数のリテラル: 0.98（step の 2 行目）"] and judgement["model"] == "rikyu/some-model"
    assert len(judgement["instructionSha256"]) == 64 and json.loads(judgement["response"])["forwarded"]["verdict"] == "different"


def test_an_answer_without_text_is_asked_again_and_gives_up_after_the_attempts(monkeypatch):
    contents = [None, "", answer()]

    def fake(request, timeout):
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": contents.pop(0)}}]}).encode())

    monkeypatch.setenv(llm_judge.GATEWAY_KEY, "test-key")
    monkeypatch.setattr(llm_judge.urllib.request, "urlopen", fake)
    assert llm_judge.ask("some/model", "s", "d", "def step(): pass", "step()", [])["verdict"] == "same" and contents == []
    contents.extend([None] * llm_judge.ANSWER_ATTEMPTS)
    with pytest.raises(ValueError, match="本文の無い返答"):
        llm_judge.ask("some/model", "s", "d", "def step(): pass", "step()", [])


def test_no_forwarded_items_are_shown_as_none(monkeypatch):
    sent = {}

    def fake(request, timeout):
        sent["body"] = json.loads(request.data)
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": answer()}}]}).encode())

    monkeypatch.setenv(llm_judge.GATEWAY_KEY, "test-key")
    monkeypatch.setattr(llm_judge.urllib.request, "urlopen", fake)
    llm_judge.ask("some/model", "s", "d", "def step(): pass", "step()", [])
    assert sent["body"]["messages"][1]["content"].endswith("Forwarded items:\n\n(none)")


def test_the_query_is_registered():
    assert lean_judge.QUERIES["LLM as a judge"]["code_llm_judgement"] is llm_judge.code_llm_judgement
