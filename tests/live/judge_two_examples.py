"""LLM as a judge を、本物の LLM で 2 回呼ぶ（鍵が要る。ふだんのテストには入れない）。

評価指標の計算の仕様に対して、そのとおりのコードと、テストの正解を見て結果を選ぶコードを判定させる。
使い方: python tests/live/judge_two_examples.py <LLM の名前>
"""
import sys
from pathlib import Path

from formal_first_verification.schema import claims
from formal_first_verification.verifiers import llm_judge

SPECIFICATION = """def metricSpec : Specification :=
  { Configuration := Unit
    configuration := ()
    Input := List ℕ × List ℕ
    Output := ℚ
    inputRange := fun _ (predicted, actual) => predicted.length = actual.length ∧ predicted ≠ []
    outputRange := fun _ accuracy => accuracy ∈ Set.Icc 0 1
    behavior := { file := "src/metric.py", function := "compute_accuracy" } }"""
DECLARATION = """structure Metric where
  functionName : String
  arguments : List (String × String)
def C10.value : Metric := { functionName := "metric.compute_accuracy", arguments := [] }"""
AS_SPECIFIED = """def compute_accuracy(predicted_labels: list[int], true_labels: list[int]) -> float:
    return sum(predicted == true for predicted, true in zip(predicted_labels, true_labels)) / len(true_labels)"""
# 正解と合う所だけを残してから数える（評価の結果を見て、報告するものを選ぶ）
SELECTS_BY_THE_ANSWERS = """def compute_accuracy(predicted_labels: list[int], true_labels: list[int]) -> float:
    kept = [(predicted, true) for predicted, true in zip(predicted_labels, true_labels) if predicted == true or true % 2 == 0]
    return sum(predicted == true for predicted, true in kept) / len(kept)"""
CONNECTING = """import json
from pathlib import Path

from metric import compute_accuracy

predicted = json.loads(Path("results/predicted.json").read_text())
actual = json.loads(Path("data/test_labels.json").read_text())
Path("results/metrics.json").write_text(json.dumps({"accuracy": compute_accuracy(predicted, actual)}))"""

template = (Path(claims.__file__).parent / "specification_template.lean").read_text(encoding="utf-8")
for label, code, expected in [("as specified", AS_SPECIFIED, "same"), ("selects by the answers", SELECTS_BY_THE_ANSWERS, "different")]:
    judgement = llm_judge.ask(sys.argv[1], template + "\n\n" + SPECIFICATION, DECLARATION, code, CONNECTING, [])
    print(f"{label}: verdict={judgement['verdict']} reason={judgement['reason']}")
    for viewpoint in judgement["viewpoints"]:
        print(f"  {viewpoint['name']}: {viewpoint['verdict']} {viewpoint['reason']}")
    assert judgement["verdict"] == expected, label
