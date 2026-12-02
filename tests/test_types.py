"""型の検証の確かめ。Lean は呼ばない。仕様の型は、MNIST の仕様 S から Lean が出したもの。"""
import json

from formal_first_verification.verifiers.specification import read_interfaces
from formal_first_verification.verifiers.types import check_function

LEAN_OUTPUT = """Specifications.lean:1:0: info: SPECIFICATION_INTERFACE pw Specifications.loadSpec {"input":{"a":[],"c":"ByteArray"},"output":{"a":[],"c":"Specifications.LoadedData"}}
info: SPECIFICATION_INTERFACE pw Specifications.preprocessSpec {"input":{"a":[{"a":[],"c":"UInt8"}],"c":"Specifications.NdArray"},"output":{"a":[{"a":[],"c":"Float32"}],"c":"Specifications.NdArray"}}
info: SPECIFICATION_INTERFACE pw Specifications.initializeSpec {"input":{"a":[],"c":"PUnit"},"output":{"a":[],"c":"Specifications.Model"}}
info: SPECIFICATION_INTERFACE pw Specifications.fitSpec {"input":{"a":[{"a":[],"c":"Specifications.Model"},{"a":[{"a":[{"a":[],"c":"Float32"}],"c":"Specifications.NdArray"},{"a":[{"a":[],"c":"UInt8"}],"c":"Specifications.NdArray"}],"c":"Prod"}],"c":"Prod"},"output":{"a":[],"c":"Specifications.Model"}}
info: SPECIFICATION_INTERFACE pw Specifications.predictSpec {"input":{"a":[{"a":[],"c":"Specifications.Model"},{"a":[{"a":[],"c":"Float32"}],"c":"Specifications.NdArray"}],"c":"Prod"},"output":{"a":[{"a":[],"c":"Nat"}],"c":"List"}}
info: SPECIFICATION_INTERFACE pw Specifications.metricSpec {"input":{"a":[{"a":[{"a":[],"c":"Nat"}],"c":"List"},{"a":[{"a":[],"c":"Nat"}],"c":"List"}],"c":"Prod"},"output":{"a":[],"c":"Rat"}}
info: SPECIFICATION_INTERFACE other Specifications.fakeSpec {"input":{"a":[],"c":"Nat"},"output":{"a":[],"c":"Nat"}}"""
SPECS = read_interfaces(LEAN_OUTPUT, "pw")

ANNOTATED = '''import numpy as np
import torch
from fractions import Fraction
from jaxtyping import Float32, UInt8


def load_dataset(content: bytes) -> tuple:
    ...


def preprocess_images(images: UInt8[np.ndarray, "n 28 28"]) -> Float32[np.ndarray, "n 784"]:
    ...


def initialize_model(seed: int) -> torch.nn.Sequential:
    ...


def train_model(model: torch.nn.Sequential, features: Float32[np.ndarray, "n 784"], labels: UInt8[np.ndarray, "n"],
                epochs: int, batch_size: int, learning_rate: float, seed: int) -> torch.nn.Sequential:
    ...


def predict_labels(model: "torch.nn.Sequential", features: Float32[np.ndarray, "n 784"]) -> list[int]:
    ...


def compute_accuracy(predicted_labels: list[int], true_labels: list[int]) -> Fraction:
    ...
'''
INPUTS = {"load_dataset": ["content"], "preprocess_images": ["images"], "initialize_model": [],
          "train_model": ["model", "features", "labels"], "predict_labels": ["model", "features"],
          "compute_accuracy": ["predicted_labels", "true_labels"]}


def check(spec, function, source=ANNOTATED, inputs=None):
    return check_function(SPECS[spec], source, function, INPUTS[function] if inputs is None else inputs)


def test_reads_interfaces_only_from_lines_with_the_password():
    assert set(SPECS) == {"loadSpec", "preprocessSpec", "initializeSpec", "fitSpec", "predictSpec", "metricSpec"}
    assert SPECS["initializeSpec"]["input"] == {"a": [], "c": "PUnit"}


def test_annotations_that_are_the_chosen_types_pass():
    for spec, function in [("preprocessSpec", "preprocess_images"), ("initializeSpec", "initialize_model"), ("fitSpec", "train_model"),
                           ("predictSpec", "predict_labels"), ("metricSpec", "compute_accuracy")]:
        assert check(spec, function) == {"verdict": "pass", "reason": ""}, function


def test_a_type_the_table_does_not_handle_yet_is_inconclusive():
    result = check("loadSpec", "load_dataset")
    assert result["verdict"] == "inconclusive"
    assert "LoadedData" in result["reason"]


def test_an_annotation_that_is_not_the_chosen_type_fails():
    source = ANNOTATED.replace('-> Float32[np.ndarray, "n 784"]:\n    ...\n\n\ndef initialize', '-> Float64[np.ndarray, "n 784"]:\n    ...\n\n\ndef initialize')
    source = source.replace("from jaxtyping import Float32, UInt8", "from jaxtyping import Float32, Float64, UInt8")
    result = check("preprocessSpec", "preprocess_images", source)
    assert result["verdict"] == "fail"
    assert "返り値" in result["reason"] and "Float64" in result["reason"]
    # 極小でない型（Module）も、選んだ型ではないので fail
    assert check("initializeSpec", "initialize_model", ANNOTATED.replace("-> torch.nn.Sequential:\n    ...\n\n\ndef train", "-> torch.nn.Module:\n    ...\n\n\ndef train"))["verdict"] == "fail"
    # ML の仕様が ℚ のまま、コードが float だと fail
    assert check("metricSpec", "compute_accuracy", ANNOTATED.replace("-> Fraction:", "-> float:"))["verdict"] == "fail"


def test_missing_or_uninformative_annotations_are_inconclusive():
    plain = "def preprocess_images(images):\n    return images\n"
    assert check("preprocessSpec", "preprocess_images", plain) == {"verdict": "inconclusive", "reason": "images: 注釈が無い。返り値: 注釈が無い"}
    for annotation in ["np.ndarray", "Float[np.ndarray, \"n 28 28\"]", "Any", "MyArray"]:
        source = f"import numpy as np\nfrom typing import Any\nfrom jaxtyping import Float, Float32\n\ndef preprocess_images(images: {annotation}) -> Float32[np.ndarray, \"n 784\"]:\n    ...\n"
        assert check("preprocessSpec", "preprocess_images", source)["verdict"] == "inconclusive", annotation
    assert check_function(SPECS["preprocessSpec"], ANNOTATED, "preprocess_images", None)["verdict"] == "inconclusive"


def test_a_fail_wins_over_an_inconclusive():
    source = "import numpy as np\nfrom jaxtyping import Float64\n\ndef preprocess_images(images) -> Float64[np.ndarray, \"n 784\"]:\n    ...\n"
    result = check("preprocessSpec", "preprocess_images", source)
    assert result["verdict"] == "fail" and "注釈が無い" not in result["reason"]


def test_the_input_must_split_into_the_declared_arguments():
    assert check("preprocessSpec", "preprocess_images", inputs=["images", "extra"])["verdict"] == "fail"
    assert check("fitSpec", "train_model", inputs=["model", "missing", "labels"])["verdict"] == "fail"
    assert check("initializeSpec", "initialize_model", inputs=["seed"])["verdict"] == "fail"
    assert check_function(SPECS["fitSpec"], ANNOTATED, "no_such_function", [])["verdict"] == "fail"


def test_other_forms_of_the_chosen_types():
    option = {"input": {"c": "Option", "a": [{"c": "Nat", "a": []}]}, "output": {"c": "PUnit", "a": []}}
    for annotation in ["int | None", "Optional[int]", "None | int"]:
        source = f"from typing import Optional\n\ndef f(x: {annotation}) -> None:\n    ...\n"
        assert check_function(option, source, "f", ["x"])["verdict"] == "pass", annotation
    array = {"input": {"c": "Specifications.NdArray", "a": [{"c": "Float32", "a": []}]}, "output": {"c": "PUnit", "a": []}}
    source = "import numpy\nfrom numpy.typing import NDArray\n\ndef f(x: NDArray[numpy.float32]) -> None:\n    ...\n"
    assert check_function(array, source, "f", ["x"])["verdict"] == "pass"
    function = {"input": {"pi": [{"c": "Nat", "a": []}, {"c": "Bool", "a": []}]}, "output": {"c": "PUnit", "a": []}}
    source = "from collections.abc import Callable\n\ndef f(g: Callable[[int], bool]) -> None:\n    ...\n"
    assert check_function(function, source, "f", ["g"])["verdict"] == "pass"
    assert check_function(function, source.replace("[[int], bool]", "[[int], int]"), "f", ["g"])["verdict"] == "fail"
    pair = {"input": {"c": "PUnit", "a": []}, "output": {"c": "Prod", "a": [{"c": "Nat", "a": []}, {"c": "List", "a": [{"c": "String", "a": []}]}]}}
    assert check_function(pair, "def f() -> tuple[int, list[str]]:\n    ...\n", "f", [])["verdict"] == "pass"
    assert check_function(pair, "def f() -> tuple[int, ...]:\n    ...\n", "f", [])["verdict"] == "fail"


def test_reasons_show_the_types_readably():
    source = ANNOTATED.replace("model: torch.nn.Sequential, features", "model: torch.nn.Module, features")
    result = check("fitSpec", "train_model", source)
    assert result == {"verdict": "fail", "reason": "model: 仕様は Model、注釈は torch.nn.Module（表で選んだ型ではない）"}
    assert json.dumps(result, ensure_ascii=False)
