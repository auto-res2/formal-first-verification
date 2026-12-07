"""コードの場所の検査の確かめ。Lean と GitHub は、呼ばない。"""
import json
import subprocess

import pytest

from formal_first_verification.verifiers import code_location, lean_judge, types

SOURCE = "import json\n\n\nclass Reader:\n    def ask_model(self):\n        return None\n\n\ndef create_prompt(instance):\n    return instance\n"


@pytest.fixture
def declared(monkeypatch, tmp_path):
    """宣言と、Lean が出した振る舞い。GitHub の返事は、テストごとに決める。"""
    record = {"specifications": [{"name": name} for name in ("createPromptSpec", "askSpec", "notLiteralSpec")],
              "declarations": [{"lean": f'def L01.value : String := "{"a" * 40}"'}]}
    schema = tmp_path / "claims.json"
    schema.write_text(json.dumps(record), encoding="utf-8")
    monkeypatch.setattr(types, "SCHEMA", schema)
    monkeypatch.setattr(code_location.specification, "behaviors", lambda: {
        "createPromptSpec": {"file": "src/steps.py", "function": "create_prompt"},
        "askSpec": {"file": "src/steps.py", "function": "ask_model"},
        "notLiteralSpec": {"error": "Specifications.CodeLocation.file が、文字の字面でない"}})

    def answer(reply):
        def gh(*arguments):
            if isinstance(reply, str):
                return reply
            raise subprocess.CalledProcessError(1, ["gh", *arguments], stderr=reply["stderr"])
        monkeypatch.setattr(types.github, "_gh", gh)
    return answer


def test_the_function_in_the_file_at_the_declared_commit_is_found(declared):
    declared(SOURCE)
    assert code_location.code_location_check("owner/study", "full", "found", "createPromptSpec") is True


def test_a_function_that_is_not_at_the_top_of_the_file_is_not_found(declared):
    # ask_model は、クラスの中にしか無い
    declared(SOURCE)
    assert code_location.code_location_check("owner/study", "full", "found", "askSpec") is False


def test_a_missing_file_is_not_found(declared):
    declared({"stderr": "gh: Not Found (HTTP 404)\n"})
    assert code_location.code_location_check("owner/study", "full", "found", "createPromptSpec") is False


def test_a_file_that_is_not_python_is_not_found(declared):
    declared("def create_prompt(:\n")
    assert code_location.code_location_check("owner/study", "full", "found", "createPromptSpec") is False


def test_a_behavior_that_lean_cannot_read_is_not_found(declared):
    declared(SOURCE)
    assert code_location.code_location_check("owner/study", "full", "found", "notLiteralSpec") is False


def test_when_github_cannot_be_reached_no_value_is_given(declared):
    declared({"stderr": "gh: Bad credentials (HTTP 401)\n"})
    with pytest.raises(subprocess.CalledProcessError):
        code_location.code_location_check("owner/study", "full", "found", "createPromptSpec")


def test_the_query_is_registered():
    assert lean_judge.QUERIES["コードの場所の検査"]["code_location_check"] is code_location.code_location_check
