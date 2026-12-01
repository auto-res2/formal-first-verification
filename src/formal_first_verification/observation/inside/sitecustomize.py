"""実験のプロセスの中で、指定された関数の呼び出しを記録する。実験コードは、これを呼ばない。

実験を起動する側（observation/run.py）が、PYTHONPATH にこのディレクトリを入れ、
OBSERVED_FUNCTIONS（関数の名前の JSON の並び）、OBSERVED_CALLS_PATH（記録の書き出し先）、
OBSERVED_CODE_PATHS（実験コードの場所の JSON の並び）を渡す。
"""
import atexit
import functools
import hashlib
import importlib
import inspect
import json
import os
import sys
from pathlib import Path

CALLS: list[dict] = []
MONITORING_TOOL = 3  # sys.monitoring の、用途の決まっていない番号
# 乱数生成器のメソッドと、シードを設定する関数は、実験コードが呼んだ所だけを見る。ライブラリの内部の呼び出しは、記録しない
CODE_PATHS = tuple(json.loads(os.environ.get("OBSERVED_CODE_PATHS", "[]")))
_inside_observed_call = False


def _array(array) -> dict:
    """配列の形、型、値のチェックサム。チェックサムは、値を行の順に並べたバイト列の SHA-256。2 次元以上の配列は、行ごとにも取る。"""
    import numpy
    array = numpy.ascontiguousarray(array)
    record = {"shape": list(array.shape), "dtype": str(array.dtype), "sha256": hashlib.sha256(array.tobytes()).hexdigest()}
    if array.ndim >= 2:
        record["rowSha256s"] = [hashlib.sha256(row.tobytes()).hexdigest() for row in array]
    return record


def _as_array(value):
    """numpy の配列か、PyTorch のテンソルなら、numpy の配列。それ以外は None。"""
    import numpy
    torch = sys.modules.get("torch")
    if isinstance(value, numpy.ndarray):
        return value
    if torch is not None and isinstance(value, torch.Tensor):
        return value.detach().cpu().numpy()
    return None


def _is_model(value) -> bool:
    torch = sys.modules.get("torch")
    return torch is not None and isinstance(value, torch.nn.Module)


def _model(model) -> dict:
    """モデルの型の名前、層の並び、パラメータのチェックサム、学習モードかどうか。"""
    state = hashlib.sha256()
    for name, tensor in model.state_dict().items():
        state.update(name.encode())
        state.update(tensor.detach().cpu().numpy().tobytes())
    layers = [[name, repr(layer)] for name, layer in model.named_children()] or [["", repr(model)]]
    return {"name": f"{type(model).__module__}.{type(model).__qualname__}", "layers": layers, "stateSha256": state.hexdigest(),
            "training": model.training}


def _returned(result):
    import numpy
    if (array := _as_array(result)) is not None:
        return [_array(array)]
    if isinstance(result, (list, tuple)) and result and all(_as_array(item) is not None for item in result):
        return [_array(_as_array(item)) for item in result]
    if isinstance(result, (float, numpy.floating)):
        return {"value": repr(float(result))}
    if _is_model(result):
        return {"model": _model(result)}
    return None


def _random_generator_name(called, first_argument) -> str | None:
    """呼ばれたものが、乱数生成器のメソッドなら、その生成器の型の名前。"""
    import random

    import numpy
    generator_types = (numpy.random.RandomState, numpy.random.Generator, random.Random)
    owner = getattr(called, "__self__", None)
    # メソッドの呼び出しは、束縛されたメソッドとしても、型の関数と最初の引数（生成器）の組としても届く
    if not isinstance(owner, generator_types):
        owner = first_argument
        if not isinstance(owner, generator_types) or getattr(type(owner), getattr(called, "__name__", ""), None) is not called:
            return None
    return f"{type(owner).__module__}.{type(owner).__qualname__}"


def _seed_functions() -> list[tuple[object, str]]:
    """シードを設定する関数（最初の引数がシード）。読み込まれているライブラリのものだけ。"""
    functions = []
    if "torch" in sys.modules:
        functions.append((sys.modules["torch"].manual_seed, "torch.manual_seed"))
    if "numpy" in sys.modules:
        functions.append((sys.modules["numpy"].random.seed, "numpy.random.seed"))
    return functions


class _TorchWatch:
    """PyTorch の、呼び出しの間の動き。モデルに渡された行の数、最適化手法の更新の回数、モデルの外で呼ばれた部品、既定の乱数生成器の使用。"""

    def __init__(self, models: dict):
        self.torch = sys.modules.get("torch")
        self.models = models
        self.forward = {label: {"callCount": 0, "rowCount": 0, "trainingModes": set(), "gradientModes": set(), "inputRowSha256s": []}
                        for label in models}
        self.optimizers: dict[int, dict] = {}
        self.other_modules: dict[str, int] = {}
        self.handles = []

    def __enter__(self):
        torch = self.torch
        if torch is None:
            return self
        self.generator_state = torch.get_rng_state()
        for label, model in self.models.items():
            def before_forward(module, inputs, entry=self.forward[label]):
                entry["callCount"] += 1
                entry["rowCount"] += len(inputs[0]) if inputs and hasattr(inputs[0], "__len__") else 0
                # モデルに渡された行を、渡された順に、行ごとのチェックサムで残す（学習に、どの行が使われたかを見るため）
                if inputs and (rows := _as_array(inputs[0])) is not None and rows.ndim >= 2:
                    entry["inputRowSha256s"] += _array(rows)["rowSha256s"]
                entry["trainingModes"].add(module.training)
                entry["gradientModes"].add(torch.is_grad_enabled())
            self.handles.append(model.register_forward_pre_hook(before_forward))
        inside_models = {id(module) for model in self.models.values() for module in model.modules()}

        def after_step(optimizer, arguments, keywords):
            entry = self.optimizers.setdefault(id(optimizer), {
                "name": f"{type(optimizer).__module__}.{type(optimizer).__qualname__}",
                "settings": [[key, repr(value)] for key, value in sorted(optimizer.defaults.items())], "stepCount": 0})
            entry["stepCount"] += 1

        def after_forward(module, inputs, output):
            if id(module) not in inside_models:
                name = f"{type(module).__module__}.{type(module).__qualname__}"
                self.other_modules[name] = self.other_modules.get(name, 0) + 1

        # torch.optim は、optimizer のモジュールを属性として持たないので、名前で取り込む
        self.handles.append(importlib.import_module("torch.optim.optimizer").register_optimizer_step_post_hook(after_step))
        self.handles.append(importlib.import_module("torch.nn.modules.module").register_module_forward_hook(after_forward))
        return self

    def __exit__(self, *error):
        for handle in self.handles:
            handle.remove()

    def default_generator_used(self, seeds: list) -> bool:
        """既定の乱数生成器から、乱数が引かれたか。シードが設定された場合は、最後のシードを設定した直後の状態と比べる。"""
        torch = self.torch
        if torch is None:
            return False
        state = torch.get_rng_state()
        if seeds and isinstance(seeds[-1], int):
            fresh = torch.Generator()
            fresh.manual_seed(seeds[-1])
            return not torch.equal(fresh.get_state(), state)
        return not torch.equal(self.generator_state, state)

    def record(self) -> dict:
        return {"forward": {label: {"callCount": entry["callCount"], "rowCount": entry["rowCount"],
                                    "trainingModes": sorted(entry["trainingModes"]), "gradientModes": sorted(entry["gradientModes"]),
                                    "inputRowSha256s": entry["inputRowSha256s"]}
                            for label, entry in self.forward.items()},
                "optimizers": list(self.optimizers.values()),
                "otherModules": [[name, count] for name, count in sorted(self.other_modules.items())]}


def _observed(name: str, function):
    signature = inspect.signature(function)

    @functools.wraps(function)
    def observed(*args, **kwargs):
        global _inside_observed_call
        # 記録する関数が内部で別の記録する関数を呼んでも、外側の呼び出しだけを記録する
        if _inside_observed_call:
            return function(*args, **kwargs)
        record = {"function": name, "settings": [], "arrays": {}, "files": {}, "models": {}}
        models = {}
        for parameter, value in signature.bind(*args, **kwargs).arguments.items():
            named = [(f"{parameter}[{n}]", item) for n, item in enumerate(value)] if isinstance(value, tuple) else [(parameter, value)]
            for label, item in named:
                if (array := _as_array(item)) is not None:
                    record["arrays"][label] = _array(array)
                elif _is_model(item):
                    models[label] = item
                    record["models"][label] = _model(item)
                elif isinstance(item, (str, os.PathLike)) and Path(item).is_file():
                    record["files"][label] = {"path": str(item), "sha256": hashlib.sha256(Path(item).read_bytes()).hexdigest()}
                else:
                    record["settings"].append([label, repr(item)])
        # 呼び出しの間に、Python のコードから呼ばれた、乱数生成器のメソッドと、シードを設定する関数を見る。
        # numpy の乱数生成器のメソッドは、プロファイル（sys.setprofile）には出ないので、sys.monitoring の CALL で拾う
        generators, seed_calls, seeds = set(), [], []
        seed_functions = _seed_functions()

        def watch(code, offset, called, first_argument):
            if not code.co_filename.startswith(CODE_PATHS):
                return
            if generator := _random_generator_name(called, first_argument):
                generators.add(generator)
            for seed_function, label in seed_functions:
                if called is seed_function:
                    seed_calls.append([label, repr(first_argument)])
                    seeds.append(first_argument)

        monitoring = sys.monitoring
        monitoring.use_tool_id(MONITORING_TOOL, "observe")
        monitoring.register_callback(MONITORING_TOOL, monitoring.events.CALL, watch)
        monitoring.set_events(MONITORING_TOOL, monitoring.events.CALL)
        _inside_observed_call = True
        try:
            with _TorchWatch(models) as torch_watch:
                result = function(*args, **kwargs)
        finally:
            _inside_observed_call = False
            monitoring.set_events(MONITORING_TOOL, 0)
            monitoring.register_callback(MONITORING_TOOL, monitoring.events.CALL, None)
            monitoring.free_tool_id(MONITORING_TOOL)
        # PyTorch の既定の乱数生成器は、乱数を引く所が Python から見えないので、状態が変わったかで見る
        if torch_watch.default_generator_used([seed for seed, call in zip(seeds, seed_calls) if call[0] == "torch.manual_seed"]):
            generators.add("torch.default_generator")
        record["randomGenerators"] = sorted(generators)
        record["seedCalls"] = seed_calls
        record |= torch_watch.record()
        record["modelsAfter"] = {label: _model(model) for label, model in models.items()}
        record["returned"] = _returned(result)
        CALLS.append(record)
        return result
    return observed


def _install(name: str) -> None:
    """名前（モジュール.関数、または モジュール.クラス.メソッド）が指すものを、記録する版に差し替える。"""
    parts = name.split(".")
    for split in range(len(parts) - 1, 0, -1):
        try:
            owner = importlib.import_module(".".join(parts[:split]))
        except ImportError:
            continue
        for attribute in parts[split:-1]:
            owner = getattr(owner, attribute)
        setattr(owner, parts[-1], _observed(name, getattr(owner, parts[-1])))
        return
    raise ImportError(f"記録する関数が見つからない: {name}")


if "OBSERVED_FUNCTIONS" in os.environ and "OBSERVED_CALLS_PATH" in os.environ:
    for _name in json.loads(os.environ["OBSERVED_FUNCTIONS"]):
        _install(_name)
    atexit.register(lambda: Path(os.environ["OBSERVED_CALLS_PATH"]).write_text(json.dumps(CALLS, indent=1) + "\n"))
