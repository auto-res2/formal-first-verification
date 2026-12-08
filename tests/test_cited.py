"""引用する研究との照合の確かめ。引用する研究と、この研究は、手元に作った git のリポジトリ。"""
import json
import subprocess
from fractions import Fraction

import pytest

from formal_first_verification.verifiers import cited

PREAMBLE = "/-- 並列数。 -/\nstructure Parallelism where\n  threadCount : ℕ"
SPECIFICATION_PREAMBLE = ("/-- ひな形。 -/\ndef TEMPLATE : String := {template}\n\n/-- 構成。 -/\nstructure PromptConfiguration where\n  template : String\n\n"
                          "/-- 構成。 -/\nstructure MeanConfiguration where\n  key : String")
STEPS = '''import statistics


def create_prompt(instance, template):
    return template.replace("{x}", instance)


def mean_error(values):
    return statistics.fmean(values)
'''
ENTRY = '''import steps

FOLDER = "{folder}"
TEMPLATE = """{template}"""
for instance in ("a", "b"):
    steps.create_prompt(instance, template=TEMPLATE)
steps.mean_error([{value}])
'''


def specification(identifier, name, configuration, function):
    return {"id": identifier, "name": name, "lean": f"def {name} : Specification :=\n  {{ Configuration := {configuration}\n"
            f'    behavior := {{ file := "src/steps.py", function := "{function}" }} }}'}


def study(folder, template, prompt_id, mean_id, value="1.0", data_folder="data"):
    """研究のリポジトリを作る。実験コードの commit と、その後の、スキーマの commit。スキーマの commit を返す。"""
    git = lambda *arguments: subprocess.run(["git", "-C", str(folder), *arguments], check=True, capture_output=True, text=True).stdout.strip()
    (folder / "src").mkdir(parents=True)
    (folder / "formal").mkdir()
    subprocess.run(["git", "init", "--quiet", str(folder)], check=True)
    git("remote", "add", "origin", f"git@github.com:owner/{folder.name}.git")
    (folder / "src/steps.py").write_text(STEPS)
    (folder / "src/entry.py").write_text(ENTRY.replace("{template}", template).replace("{value}", value).replace("{folder}", data_folder))
    (folder / "formal/execution.json").write_text(json.dumps({"code_paths": ["src"]}))
    git("add", "."), git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "--quiet", "-m", "code")
    record = {"preamble": PREAMBLE,
              "declarations": [{"id": "L01", "lean": f'def L01.value : String := "{git("rev-parse", "HEAD")}"'},
                               {"id": prompt_id, "lean": f"def {prompt_id}.value : Parallelism :=\n  {{ threadCount := 1 }}"},
                               {"id": mean_id, "lean": f"def {mean_id}.value : ℕ := 2"}],
              "specification_preamble": SPECIFICATION_PREAMBLE.replace("{template}", json.dumps(template)),
              "specifications": [specification(prompt_id, "createPromptSpec", "PromptConfiguration\n    configuration := { template := TEMPLATE }",
                                               "create_prompt"),
                                 specification(mean_id, "meanSpec", "MeanConfiguration", "mean_error")],
              "variables": {"meanError": {"meaning": "平均", "verified": {"value": "1/2", "mode": "full"}}},
              "claims": [{"id": mean_id, "result": {"status": "verified", "verdict": "真"}}]}
    (folder / "formal/claims.json").write_text(json.dumps(record, ensure_ascii=False, indent=2))
    git("add", "."), git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "--quiet", "-m", "schema")
    return git("rev-parse", "HEAD")


@pytest.fixture
def studies(tmp_path, monkeypatch):
    """引用する研究（cited/owner/base）と、この研究（今のフォルダ）。この研究は、ひな形に 1 行を足し、宣言の番号が 1 つずれている。"""
    def make(own_template="line one\nline two\n{x}", **own):
        commit = study(tmp_path / "cited/owner/base", "line one\n{x}", "C08", "C11")
        study(tmp_path / "own", own_template, "C08", "C12", **own)
        monkeypatch.chdir(tmp_path / "own")
        monkeypatch.setattr(cited, "CITED", tmp_path / "cited")
        return commit
    return make


CORRESPONDENCE = [["L01", "L01"], ["C08", "C08"], ["C12", "C11"]]


def test_the_cited_study_is_read_at_the_declared_commit(studies):
    commit = studies()
    check = cited.cited_study_check("owner/own", "full", "v", "owner/base", commit, "meanError", "C11")
    assert check["source"] == f"github:owner/base@{commit}" and len(check["checksum"]) == 64
    assert (check["value"], check["meaning"], check["valueMode"], check["claimVerdict"]) == (Fraction(1, 2), "平均", "full", "真")
    assert (check["valueVariable"], check["claim"]) == ("meanError", "C11")


def test_lean_text_is_split_into_named_definitions():
    blocks = cited.definitions("-- 頭の行\n/-- 説明\n続き -/\nstructure A where\n  x : ℕ\ndef B.value : A :=\n  { x := 1 }\n/-- 説明 -/\naxiom Library.f : ℕ")
    assert list(blocks) == ["A", "B.value", "Library.f"]
    assert blocks["A"] == "/-- 説明\n続き -/\nstructure A where\n  x : ℕ" and blocks["B.value"] == "def B.value : A :=\n  { x := 1 }"


def test_declarations_differ_only_in_the_changed_item(studies):
    commit = studies()
    check = cited.cited_declaration_check("owner/own", "full", "v", "owner/base", commit, CORRESPONDENCE)
    # L01 は commit が違う。C08 は、仕様 S が指すひな形が違う。C12 は、番号だけが違うので、同じ
    assert check["differingItems"] == ["L01", "C08"] and check["citedItemsWithoutCounterpart"] == []
    assert check["changedDefinitions"] == ["L01.value", "Specifications.TEMPLATE"] and check["addedDefinitions"] == check["removedDefinitions"] == []
    assert ("Specifications.TEMPLATE", "line two") in check["addedLines"]
    assert [line for name, line in check["removedLines"] if name == "Specifications.TEMPLATE"] == []


def test_an_item_without_a_counterpart_differs(studies):
    commit = studies()
    check = cited.cited_declaration_check("owner/own", "full", "v", "owner/base", commit, [["L01", "L01"], ["C08", "C08"]])
    assert check["differingItems"] == ["L01", "C08", "C12"] and check["citedItemsWithoutCounterpart"] == ["C11"]


def test_lines_are_assigned_to_the_steps_they_belong_to():
    source = ENTRY.replace("{template}", "one\ntwo").replace("{value}", "1.0").replace("{folder}", "data")
    assigned = cited.line_items(source, {"create_prompt": {"C08"}, "mean_error": {"C12"}})
    lines = source.splitlines()
    by_line = {lines[n]: found for n, found in enumerate(assigned)}
    assert by_line['TEMPLATE = """one'] == {"C08"} and by_line['two"""'] == {"C08"}
    assert by_line["    steps.create_prompt(instance, template=TEMPLATE)"] == {"C08"} and by_line["steps.mean_error([1.0])"] == {"C12"}
    # ほかの文も読む定数、工程の関数を呼ばない文は、割り当たらない
    assert by_line['FOLDER = "data"'] is None and by_line['for instance in ("a", "b"):'] is None and by_line["import steps"] is None


def test_code_differs_only_in_the_changed_item(studies):
    commit = studies()
    check = cited.cited_code_check("owner/own", "full", "v", "owner/base", commit, CORRESPONDENCE)
    assert check == {"correspondence": CORRESPONDENCE, "comparedFileCount": 2, "differingItems": ["C08"]}


def test_a_changed_call_of_another_step_is_assigned_to_that_step(studies):
    commit = studies(value="2.0")
    assert cited.cited_code_check("owner/own", "full", "v", "owner/base", commit, CORRESPONDENCE)["differingItems"] == ["C08", "C12"]


def test_a_changed_line_outside_the_steps_is_reported_by_its_place(studies):
    commit = studies(data_folder="other")
    check = cited.cited_code_check("owner/own", "full", "v", "owner/base", commit, CORRESPONDENCE)
    assert check["differingItems"] == ["C08", "src/entry.py:3", "引用する研究の src/entry.py:3"]
