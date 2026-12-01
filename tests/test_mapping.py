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
        answer = 'Here it is: {"verdict": "different", "reason": "The code rounds the result."}'
        return io.BytesIO(json.dumps({"choices": [{"message": {"content": answer}}]}).encode())

    monkeypatch.setenv(mapping.GATEWAY_KEY, "test-key")
    monkeypatch.setattr(mapping.urllib.request, "urlopen", fake)
    judgement = mapping.ask("anthropic/some-model", "def s : Specification := ...", "def C10.value : Metric := ...", "def f(x):\n    return round(x)")
    assert sent["url"] == mapping.GATEWAY and sent["authorization"] == "Bearer test-key" and sent["body"]["model"] == "anthropic/some-model"
    assert "def f(x)" in sent["body"]["messages"][1]["content"]
    assert judgement["verdict"] == "different" and judgement["reason"] == "The code rounds the result." and judgement["model"] == "anthropic/some-model"
    assert len(judgement["instructionSha256"]) == 64 and "rounds" in judgement["response"]


def test_an_answer_that_cannot_be_read_is_inconclusive():
    assert mapping.read_answer('{"verdict": "same", "reason": ""}') == {"verdict": "same", "reason": ""}
    assert mapping.read_answer("I think it is fine.")["verdict"] == "inconclusive"
    assert mapping.read_answer('{"verdict": "maybe", "reason": "x"}')["verdict"] == "inconclusive"
    assert mapping.read_answer('{"verdict": "inconclusive", "reason": "helper() is not shown"}') == {"verdict": "inconclusive", "reason": "helper() is not shown"}


def llm_record(verdict, reason=""):
    """LLM の判定の行（R1）、値を比べる行（R2）、その 2 つから導く C1、C1 から導く C0。"""
    return {"axioms": [], "lean_order": ["R1", "R2", "C1", "C0"],
            "variables": {"judgement": {"type": "MappingJudgement", "verified": {"value": {"verdict": verdict, "reason": reason}}},
                          "value": {"type": "ℕ", "verified": {"value": 1}}},
            "claims": [{"id": "R1", "kind": "llm", "arguments": [{"name": "judgement", "type": "MappingJudgement"}]},
                       {"id": "R2", "kind": "", "arguments": [{"name": "value", "type": "ℕ"}]},
                       {"id": "C1", "kind": "derived", "arguments": [{"name": "judgement", "type": "MappingJudgement"}, {"name": "value", "type": "ℕ"}],
                        "premises": ["R1", "R2"]},
                       {"id": "C0", "kind": "derived", "arguments": [{"name": "judgement", "type": "MappingJudgement"}, {"name": "value", "type": "ℕ"}],
                        "premises": ["C1"]}]}


def test_an_llm_judgement_is_kept_apart_and_marks_what_relies_on_it():
    axioms = {f"{name}_holds": [] for name in ("R1", "R2", "C1", "C0")}
    results = lean_judge.judge(llm_record("same"), axioms, {})
    assert results["R1"]["status"] == "judged" and results["R1"]["verdict"] == "真" and "reason" not in results["R1"]
    assert results["R2"]["status"] == "verified" and "reliesOnLlmJudgement" not in results["R2"]
    assert results["C1"]["reliesOnLlmJudgement"] == ["R1"] and results["C0"]["reliesOnLlmJudgement"] == ["R1"]


def test_a_different_judgement_is_false_with_the_reason_of_the_llm():
    axioms = {"R1_fails": [], "R2_holds": [], "C1_fails": [], "C0_fails": []}
    results = lean_judge.judge(llm_record("different", "The code adds 0.02."), axioms, {})
    assert results["R1"] == {"status": "judged", "verdict": "偽", "axioms": [], "reason": "The code adds 0.02."}
    assert results["C1"]["verdict"] == "偽"


def test_an_inconclusive_judgement_has_no_theorem_and_makes_what_relies_on_it_inconclusive():
    record = llm_record("inconclusive", "helper() is not shown")
    lines = "\n".join(lean_judge.candidates(record, {"judgement", "value"}))
    assert "R1_holds" not in lines.replace("⟨R1_holds", "") and "theorem R1_fails" not in lines and "theorem R2_holds" in lines
    # Lean は、R1 の定理が無いので、C1 と C0 の、真の定理も、偽の定理も、通せない
    results = lean_judge.judge(record, {"R2_holds": [], "C1_holds": ["sorryAx"], "C1_fails": ["sorryAx"], "C0_holds": ["sorryAx"], "C0_fails": ["sorryAx"]}, {})
    assert results["R1"] == {"status": "inconclusive", "reason": "helper() is not shown"}
    assert results["C1"]["status"] == "inconclusive" and results["C1"]["reason"] == "成り立たなかった前提: R1"
    assert results["C0"]["status"] == "inconclusive"
