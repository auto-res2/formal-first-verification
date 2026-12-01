"""写像の検証の確かめ。Lean と LLM は、呼ばない。"""
import io
import json

from formal_first_verification.verifiers import lean_judge, mapping

CHECK = {"specification": "metricSpec", "function": "mnist_mlp.compute_accuracy", "count": 5, "seed": 0, "length": [1, 4],
         "arguments": [{"minimum": 0, "maximum": 9, "numpy_type": "int64"}, {"minimum": 0, "maximum": 9, "numpy_type": "uint8"}]}


def test_cases_are_fixed_by_the_declaration():
    cases = mapping.generate_cases(CHECK)
    assert cases == mapping.generate_cases(CHECK)
    assert len(cases) == 5
    assert all(len(case) == 2 and 1 <= len(case[0]) == len(case[1]) <= 4 for case in cases)
    assert mapping.generate_cases(CHECK | {"seed": 1}) != cases


def test_outputs_are_read_only_from_lines_with_the_password():
    assert mapping.read_outputs("info: MAPPING_OUTPUT abc 3/4\nMAPPING_OUTPUT other 1/1\nMAPPING_OUTPUT abc 0/1", "abc") == ["3/4", "0/1"]


def test_code_source_takes_the_named_function():
    text = "import numpy\n\ndef first(x):\n    return x\n\ndef second(y):\n    return y + 1\n"
    assert mapping.code_source(text, "second") == "def second(y):\n    return y + 1"


def test_the_judgement_keeps_the_model_the_instruction_and_the_answer(monkeypatch):
    sent = {}

    def fake(request, timeout):
        sent["url"], sent["body"], sent["authorization"] = request.full_url, json.loads(request.data), request.get_header("Authorization")
        answer = 'Here it is: {"same": false, "differences": ["The code rounds the result."]}'
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": answer}}]}).encode())

    monkeypatch.setenv(mapping.GATEWAY_KEY, "test-key")
    monkeypatch.setattr(mapping.urllib.request, "urlopen", fake)
    judgement = mapping.ask("anthropic/some-model", "def s : Specification := ...", "def C10.value : Metric := ...", "def f(x):\n    return round(x)")
    assert sent["url"] == mapping.GATEWAY and sent["authorization"] == "Bearer test-key" and sent["body"]["model"] == "anthropic/some-model"
    assert "def f(x)" in sent["body"]["messages"][1]["content"]
    assert judgement["same"] is False and judgement["differences"] == ["The code rounds the result."] and judgement["model"] == "anthropic/some-model"
    assert len(judgement["instructionSha256"]) == 64 and "rounds" in judgement["response"]


def test_an_llm_judgement_is_kept_apart_and_marks_what_relies_on_it():
    record = {"axioms": [], "lean_order": ["R1", "R2", "C1", "C0"], "claims": [
        {"id": "R1", "kind": "llm", "arguments": [{"name": "judgement"}]},
        {"id": "R2", "kind": "", "arguments": [{"name": "value"}]},
        {"id": "C1", "kind": "derived", "arguments": [], "premises": ["R1", "R2"]},
        {"id": "C0", "kind": "derived", "arguments": [], "premises": ["C1"]}]}
    axioms = {f"{name}_holds": [] for name in ("R1", "R2", "C1", "C0")}
    results = lean_judge.judge(record, axioms, {})
    assert results["R1"]["status"] == "judged" and results["R1"]["verdict"] == "真"
    assert results["R2"]["status"] == "verified" and "reliesOnLlmJudgement" not in results["R2"]
    assert results["C1"]["reliesOnLlmJudgement"] == ["R1"] and results["C0"]["reliesOnLlmJudgement"] == ["R1"]
