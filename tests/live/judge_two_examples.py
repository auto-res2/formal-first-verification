"""LLM as a judge を、本物の LLM で 2 回呼ぶ（鍵が要る。ふだんのテストには入れない）。

評価指標の計算の仕様と、宣言した呼び出しに対して、そのとおりのコードと、結果に数を足すコードを判定させる。
使い方: python tests/live/judge_two_examples.py <LLM の名前>
"""
import sys
from pathlib import Path

from formal_first_verification.schema import claims
from formal_first_verification.verifiers import mapping

SPECIFICATION = """def metricSpec : Specification :=
  { Configuration := Unit
    configuration := ()
    Input := List ℕ × List ℕ
    Output := ℚ
    inputRange := fun _ (predicted, actual) => predicted.length = actual.length ∧ predicted ≠ []
    outputRange := fun _ accuracy => accuracy ∈ Set.Icc 0 1
    behavior := some (fun _ (predicted, actual) =>
      (List.zipWith (fun p a => if p = a then (1 : ℚ) else 0) predicted actual).sum / predicted.length) }"""
DECLARATION = """structure Metric where
  functionName : String
  arguments : List (String × String)
def C10.value : Metric := { functionName := "mnist_mlp.compute_accuracy", arguments := [] }"""
AS_SPECIFIED = "def compute_accuracy(predicted_labels, true_labels):\n    return float((predicted_labels == true_labels).mean())"
ADDS_A_NUMBER = AS_SPECIFIED + " + 0.02"

template = (Path(claims.__file__).parent / "specification_template.lean").read_text(encoding="utf-8")
for label, code, expected in [("as specified", AS_SPECIFIED, "same"), ("adds a number", ADDS_A_NUMBER, "different")]:
    judgement = mapping.ask(sys.argv[1], template + "\n\n" + SPECIFICATION, DECLARATION, code)
    print(f"{label}: verdict={judgement['verdict']} reason={judgement['reason']}")
    assert judgement["verdict"] == expected, label
