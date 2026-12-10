"""宣言のファイルの読み込みの確かめ。"""
import json

import pytest

from formal_first_verification.schema import claims


def write_schema(tmp_path, main_premises):
    """工程の C02、C03 と、メインの主張 C01。"""
    proposition = lambda name, body: f"abbrev {name} (x : ℕ) : Prop :=\n  {body}"
    record = {"preamble": "", "declarations": [], "axioms": [], "main_claim": "C01", "lean_order": ["R1", "C02", "C03", "C01"],
              "variables": {"x": {"type": "ℕ"}},
              "claims": [{"id": "R1", "kind": "", "proposition": proposition("R1", "x = 1")},
                         {"id": "C02", "kind": "derived", "premises": ["R1"], "proposition": proposition("C02", "R1 x")},
                         {"id": "C03", "kind": "derived", "premises": ["R1"], "proposition": proposition("C03", "R1 x")},
                         {"id": "C01", "kind": "derived", "premises": main_premises, "proposition": proposition("C01", "C02 x")}]}
    (tmp_path / "formal").mkdir()
    (tmp_path / "formal" / "claims.json").write_text(json.dumps(record), encoding="utf-8")


def test_the_main_claim_relies_on_every_other_declared_claim(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write_schema(tmp_path, ["C02", "C03"])
    assert claims.load_schema()["claims"][-1]["arguments"] == [{"name": "x", "type": "ℕ"}]


@pytest.mark.parametrize("premises", [["C02"], ["C02", "C03", "R1"]])
def test_a_main_claim_that_leaves_out_a_declared_claim_or_adds_another_row_is_refused(tmp_path, monkeypatch, premises):
    monkeypatch.chdir(tmp_path)
    write_schema(tmp_path, premises)
    with pytest.raises(ValueError, match="メインの主張 C01"):
        claims.load_schema()
