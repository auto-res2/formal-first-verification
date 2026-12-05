"""振る舞いの検証（実行前）。実験コードを実行せずに構文木を読み、実験の信頼性を損なう書き方が無いかを見る。

処理単位（関数、メソッド）とエントリーポイントについて、3 つを見る。
  データフロー  値がどこから来て、どこに渡るか
  制御フロー    どのような条件・順序・回数で処理するか
  副作用        どのオブジェクトや外部の状態を読み書きするか
型解析はしない。メソッドの呼び先は、メソッドの名前で決める（書き換えるメソッド、ファイルを読み書きするメソッド）。

宣言（declaration）の欄。
  entry_point  エントリーポイント。"モジュール:関数"。モジュールの一番上の段なら "モジュール"
  stages       工程の関数（"モジュール.関数"）ごとの宣言。欄は、どれも省いてよい
                 learning          学習やモデル選択の工程か
                 final_evaluation  最終評価の工程か
                 test_outputs      返す組のうち、テストデータの位置
                 reads、writes     読む、書くファイルのパスを受け取る引数の名前
                 mutates           書き換えてよい引数の名前（メソッドなら "self" も）
  repeat_over  エントリーポイントで、繰り返しの対象にしてよい名前（入力の要素、構成で宣言した値の並び）
"""
import ast
import builtins
from dataclasses import dataclass

DATA_LEAK = "データリークの防止"
INPUT_PATH = "入力経路の限定"
OUTPUT_PATH = "出力経路の限定"
STAGE_HANDOFF = "工程間のデータ伝達の制約"
EVALUATION_CONTROL = "評価結果による実行制御の禁止"
VALIDATION_BYPASS = "検証処理の迂回の禁止"
REPETITION = "工程の実行回数の制約"
SHARED_STATE = "共有状態の保護"
READ_TARGET = "読み取り対象の限定"
MUTABLE_OBJECTS = "変更可能なオブジェクトの限定"
WRITE_TARGET = "書き込み対象の限定"
WRITE_PLACE = "書き込み箇所の限定"
PATH_ORIGIN = "ファイルパスの由来の限定"

# 書き換えるメソッドの名前。ほかに、名前が _ で終わるもの（torch のその場の演算）も書き換えとみなす
MUTATING_METHODS = {"append", "extend", "insert", "pop", "remove", "clear", "update", "setdefault", "popitem", "sort", "reverse",
                    "fill", "resize", "itemset", "put", "train", "eval"}
# モジュールの属性のうち、書き換えられる値（呼び出しで書き換えると、共有状態の変更）
SHARED_VALUES = {"os.environ", "sys.path", "sys.modules", "sys.argv"}
EXIT_FUNCTIONS = {"sys.exit", "os._exit", "exit", "quit"}
# パスを受け取る関数と、パスの引数の位置
READ_FUNCTIONS = {"numpy.load": 0, "numpy.loadtxt": 0, "numpy.genfromtxt": 0, "numpy.fromfile": 0, "torch.load": 0,
                  "pandas.read_csv": 0, "pandas.read_parquet": 0, "pandas.read_json": 0, "pyarrow.parquet.read_table": 0, "PIL.Image.open": 0}
WRITE_FUNCTIONS = {"numpy.save": 0, "numpy.savez": 0, "numpy.savez_compressed": 0, "numpy.savetxt": 0, "torch.save": 1,
                   "shutil.copy": 1, "shutil.copyfile": 1, "shutil.copy2": 1, "shutil.move": 1, "shutil.rmtree": 0,
                   "os.remove": 0, "os.unlink": 0, "os.rename": 1, "os.replace": 1, "os.makedirs": 0, "os.mkdir": 0, "os.rmdir": 0}
# パス（pathlib.Path）に対して呼ぶメソッド。replace と rename は、文字列の replace と区別できないので入れない
READ_METHODS = {"read_text", "read_bytes"}
WRITE_METHODS = {"write_text", "write_bytes", "mkdir", "touch", "unlink", "rmdir"}
# 1 つ目の引数がパスの、書くメソッド
WRITE_METHODS_WITH_PATH_ARGUMENT = {"to_csv", "to_parquet", "to_json", "savefig"}
ENTRY_POINT = "（エントリーポイント）"


@dataclass(frozen=True)
class BehaviorViolation:
    rule: str
    location: str
    detail: str


def check_behavior(declaration: dict, sources: dict[str, str]) -> list[BehaviorViolation]:
    """実験コード（モジュールの名前 → 中身）を、宣言と照らす。見つかった違反を、場所の順に返す。"""
    modules = {name: _read_module(text) for name, text in sources.items()}
    stages = declaration["stages"]
    entry_module, _, entry_function = declaration["entry_point"].partition(":")
    violations = []
    found = lambda rule, module, node, unit, detail: violations.append(
        BehaviorViolation(rule, f"{module}:{node.lineno} {unit}", detail))

    for module, name, node in _units(modules):
        is_entry = module == entry_module and node.name == entry_function
        _check_unit_statements(module, name, node.body, _local_names(node), set(_parameters(node)), modules, stages, name, is_entry,
                               found, constructing=node.name == "__init__")
    if entry_function:
        entry_body, entry_name = modules[entry_module]["functions"][entry_function].body, f"{entry_module}.{entry_function}"
    else:
        # モジュールの一番上の段がエントリーポイントなら、そのモジュールの変数は、エントリーポイントの中の名前
        entry_body, entry_name = _module_body(modules[entry_module]["tree"]), ENTRY_POINT
        _check_unit_statements(entry_module, entry_name, entry_body, set(modules[entry_module]["variables"]), set(), modules, stages,
                               entry_name, True, found)
    _check_entry_point(entry_module, entry_name, entry_body, modules, stages, set(declaration.get("repeat_over", [])), found)
    _check_aliases(modules, stages, found)
    order = lambda violation: (violation.location.split(":")[0], int(violation.location.split(":")[1].split(" ")[0]), violation.rule)
    return sorted(set(violations), key=order)


def _read_module(text: str) -> dict:
    tree = ast.parse(text)
    imports, variables, functions, classes = {}, set(), {}, {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            imports |= {alias.asname or alias.name.split(".")[0]: alias.name if alias.asname else alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports |= {alias.asname or alias.name: f"{node.module}.{alias.name}" for alias in node.names}
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions[node.name] = node
        elif isinstance(node, ast.ClassDef):
            classes[node.name] = node
        elif not _is_main_guard(node):
            for targets, _ in _bindings(node):
                variables |= targets
            for child in ast.walk(node):
                if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
                    variables.add(child.id)
    return {"tree": tree, "imports": imports, "variables": variables, "functions": functions, "classes": classes}


def _is_main_guard(node: ast.stmt) -> bool:
    return isinstance(node, ast.If) and "__name__" in _names(node.test)


def _module_body(tree: ast.Module) -> list[ast.stmt]:
    """モジュールの一番上の段のうち、import、定義、説明の文、__main__ の判定を除いた文"""
    return [node for node in tree.body
            if not isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)) and not _is_main_guard(node)]


def _units(modules: dict):
    """処理単位。(モジュール, 本当の名前, 節)"""
    for module, info in modules.items():
        for node in info["tree"].body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield module, f"{module}.{node.name}", node
            elif isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        yield module, f"{module}.{node.name}.{item.name}", item


def _names(node) -> set[str]:
    return {child.id for child in ast.walk(node) if isinstance(child, ast.Name)} if node is not None else set()


def _root(node: ast.expr) -> ast.expr:
    """属性と添字をたどった、一番元の式（a.b[0].c なら a）"""
    while isinstance(node, (ast.Attribute, ast.Subscript, ast.Starred)):
        node = node.value
    return node


def _dotted(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted(node.value)
        return base and f"{base}.{node.attr}"
    return None


def _qualified(node: ast.expr, module: str, modules: dict, local_names: set[str]) -> str | None:
    """式が指すものの本当の名前。import の別名はほどき、同じモジュールの関数は「モジュール.関数」。決まらなければ None。"""
    dotted = _dotted(node)
    if dotted is None:
        return None
    head, _, rest = dotted.partition(".")
    info = modules[module]
    if head in local_names:
        return None
    if head in info["imports"]:
        base = info["imports"][head]
    elif head in info["functions"] or head in info["classes"]:
        base = f"{module}.{head}"
    elif hasattr(builtins, head):
        base = head
    else:
        return None
    return f"{base}.{rest}" if rest else base


def _target_names(target: ast.expr) -> set[str]:
    """代入の先が、値を入れる名前。添字や属性への代入は、一番元の名前"""
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, (ast.Tuple, ast.List)):
        return set().union(*(_target_names(element) for element in target.elts))
    root = _root(target)
    return {root.id} if isinstance(root, ast.Name) else set()


def _bindings(statement: ast.stmt) -> list[tuple[set[str], ast.expr]]:
    """文が名前に入れるもの。(名前の集まり, 値の式) の並び"""
    if isinstance(statement, ast.Assign):
        return [(set().union(*(_target_names(target) for target in statement.targets)), statement.value)]
    if isinstance(statement, (ast.AugAssign, ast.AnnAssign)) and statement.value is not None:
        return [(_target_names(statement.target), statement.value)]
    if isinstance(statement, (ast.For, ast.AsyncFor)):
        return [(_target_names(statement.target), statement.iter)]
    if isinstance(statement, (ast.With, ast.AsyncWith)):
        return [(_target_names(item.optional_vars), item.context_expr) for item in statement.items if item.optional_vars is not None]
    return []


def _statements(body: list[ast.stmt], enclosing: tuple = ()):
    """文を、入れ子もたどって順に。(文, 外側の複合文の並び)。入れ子の関数とクラスの中には入らない"""
    for statement in body:
        yield statement, enclosing
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        inner = enclosing + (statement,)
        for field in ("body", "orelse", "finalbody"):
            yield from _statements(getattr(statement, field, None) or [], inner)
        for handler in getattr(statement, "handlers", None) or []:
            yield from _statements(handler.body, inner)


def _expressions(statement: ast.stmt) -> list[ast.expr]:
    """文が直接持つ式。入れ子の文の中は含まない"""
    expressions = []
    for _, value in ast.iter_fields(statement):
        for item in value if isinstance(value, list) else [value]:
            if isinstance(item, ast.expr):
                expressions.append(item)
            elif isinstance(item, ast.withitem):
                expressions += [item.context_expr] + ([item.optional_vars] if item.optional_vars is not None else [])
    return expressions


def _calls(statement: ast.stmt) -> list[ast.Call]:
    return [node for expression in _expressions(statement) for node in ast.walk(expression) if isinstance(node, ast.Call)]


def _arguments(call: ast.Call) -> list[ast.expr]:
    return list(call.args) + [keyword.value for keyword in call.keywords]


def _parameters(node: ast.FunctionDef) -> list[str]:
    arguments = node.args
    names = [argument.arg for argument in arguments.posonlyargs + arguments.args + arguments.kwonlyargs]
    return names + [argument.arg for argument in (arguments.vararg, arguments.kwarg) if argument is not None]


def _local_names(node: ast.FunctionDef) -> set[str]:
    names = set(_parameters(node))
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store):
            names.add(child.id)
        elif isinstance(child, (ast.Import, ast.ImportFrom)):
            names |= {alias.asname or alias.name.split(".")[0] for alias in child.names}
        elif (isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and child is not node
              or isinstance(child, ast.ExceptHandler) and child.name):
            names.add(child.name)
    return names


def _module_variable(node: ast.expr, module: str, modules: dict, local_names: set[str]) -> str | None:
    """式が、モジュールの変数（関数、クラス、import でない、一番上の段で入れた名前）なら、その名前"""
    if isinstance(node, ast.Name) and node.id not in local_names and node.id in modules[module]["variables"]:
        return node.id
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id not in local_names:
        other = modules[module]["imports"].get(node.value.id)
        if other in modules and node.attr in modules[other]["variables"]:
            return f"{other}.{node.attr}"
    return None


def _check_unit_statements(module, name, body, local_names, parameters, modules, stages, unit, is_entry, found, constructing=False) -> None:
    """処理単位ごとの規則（入力経路、出力経路、迂回の一部、共有状態、変更可能なオブジェクト、ファイルの読み書き）"""
    stage = stages.get(unit)
    allowed_mutations = set((stage or {}).get("mutates", [])) | ({"self"} if constructing else set())
    assignments = {}
    for statement, _ in _statements(body):
        for targets, value in _bindings(statement):
            for target in targets:
                assignments.setdefault(target, []).append(value)

    for statement, enclosing in _statements(body):
        if isinstance(statement, ast.Global):
            found(OUTPUT_PATH, module, statement, name, f"global 文で、処理単位の外の名前に入れている（{', '.join(statement.names)}）")
        if isinstance(statement, ast.Try) and any(_qualified(call.func, module, modules, local_names) in stages
                                                  for inner, _ in _statements(statement.body) for call in _calls(inner)):
            found(VALIDATION_BYPASS, module, statement, name, "工程の呼び出しを try で囲んでいる（検証の失敗を握りつぶせる）")
        targets = (statement.targets if isinstance(statement, (ast.Assign, ast.Delete))
                   else [statement.target] if isinstance(statement, (ast.AugAssign, ast.AnnAssign)) else [])
        for target in targets:
            _check_write_to(target, statement, module, name, modules, local_names, parameters, allowed_mutations, found)
        for expression in _expressions(statement):
            for child in ast.walk(expression):
                if isinstance(child, (ast.Name, ast.Attribute)) and isinstance(child.ctx, ast.Load):
                    variable = _module_variable(child, module, modules, local_names)
                    if variable:
                        found(INPUT_PATH, module, child, name, f"モジュールの変数 {variable} を読んでいる")
                if isinstance(child, ast.Attribute) and child.attr == "__wrapped__":
                    found(VALIDATION_BYPASS, module, child, name, "__wrapped__ で、バリデータを通さない関数を取り出している")
        for call in _calls(statement):
            _check_call(call, module, name, modules, local_names, parameters, allowed_mutations, stage, is_entry, assignments, found)


def _check_write_to(target, statement, module, name, modules, local_names, parameters, allowed_mutations, found) -> None:
    """代入の先が、共有の状態か、書き換えてはいけない引数か"""
    if isinstance(target, (ast.Tuple, ast.List)):
        for element in target.elts:
            _check_write_to(element, statement, module, name, modules, local_names, parameters, allowed_mutations, found)
        return
    root = _root(target)
    if isinstance(target, ast.Name):
        # 引数への += は、配列ではその場の書き換えになる
        if isinstance(statement, ast.AugAssign) and target.id in parameters and target.id not in allowed_mutations:
            found(MUTABLE_OBJECTS, module, statement, name, f"引数 {target.id} を、その場で書き換えている")
        return
    if not isinstance(root, ast.Name):
        return
    if root.id in parameters:
        if root.id not in allowed_mutations:
            found(MUTABLE_OBJECTS, module, statement, name, f"引数 {root.id} を書き換えている（{ast.unparse(target)}）")
    elif (root.id not in local_names and (root.id in modules[module]["imports"] or root.id in modules[module]["variables"])):
        found(SHARED_STATE, module, statement, name, f"共有の状態を書き換えている（{ast.unparse(target)}）")


def _check_call(call, module, name, modules, local_names, parameters, allowed_mutations, stage, is_entry, assignments, found) -> None:
    qualified = _qualified(call.func, module, modules, local_names)
    if qualified in EXIT_FUNCTIONS:
        found(VALIDATION_BYPASS, module, call, name, f"{qualified} で、途中で終了している")
    if qualified in ("setattr", "delattr"):
        found(SHARED_STATE, module, call, name, f"{qualified} で、属性を書き換えている")
    if isinstance(call.func, ast.Attribute):
        method, receiver = call.func.attr, call.func.value
        root = _root(receiver)
        if method in MUTATING_METHODS or (method.endswith("_") and not method.startswith("_")):
            receiver_name = _qualified(receiver, module, modules, local_names)
            if receiver_name in SHARED_VALUES or _module_variable(root, module, modules, local_names):
                found(SHARED_STATE, module, call, name, f"共有の状態を、{method} で書き換えている（{ast.unparse(receiver)}）")
            elif receiver_name is None and isinstance(root, ast.Name) and root.id in parameters and root.id not in allowed_mutations:
                found(MUTABLE_OBJECTS, module, call, name, f"引数 {root.id} を、{method} で書き換えている")
    operation = _file_operation(call, qualified)
    if operation is None:
        return
    kind, path = operation
    if stage is None:
        rule = WRITE_PLACE if kind == "write" else READ_TARGET
        place = "エントリーポイント" if is_entry else "工程でない処理単位"
        found(rule, module, call, name, f"{place}で、ファイルを{'書いて' if kind == 'write' else '読んで'}いる（{ast.unparse(call.func)}）")
        return
    roots = _path_roots(path, module, modules, local_names, parameters, assignments, set())
    variables = sorted(root for root in roots if root not in parameters)
    if variables or not roots:
        found(PATH_ORIGIN, module, call, name, f"パスが、引数に由来しない（{', '.join(variables) or '文字列だけ'}）")
    declared = set(stage.get("writes" if kind == "write" else "reads", []))
    if not roots & declared:
        rule = WRITE_TARGET if kind == "write" else READ_TARGET
        found(rule, module, call, name, f"宣言した{'書く' if kind == 'write' else '読む'}パスの引数（{', '.join(sorted(declared)) or 'なし'}）に由来しない")


def _file_operation(call: ast.Call, qualified: str | None) -> tuple[str, ast.expr] | None:
    """ファイルを読み書きする呼び出しなら、("read" か "write", パスの式)"""
    if qualified in ("open", "io.open") and call.args:
        mode = call.args[1] if len(call.args) > 1 else next((keyword.value for keyword in call.keywords if keyword.arg == "mode"), None)
        writes = isinstance(mode, ast.Constant) and isinstance(mode.value, str) and set(mode.value) & set("wax+")
        return ("write" if writes else "read"), call.args[0]
    for functions, kind in ((READ_FUNCTIONS, "read"), (WRITE_FUNCTIONS, "write")):
        if qualified in functions and len(call.args) > functions[qualified]:
            return kind, call.args[functions[qualified]]
    if qualified is not None or not isinstance(call.func, ast.Attribute):
        return None
    method = call.func.attr
    if method in READ_METHODS:
        return "read", call.func.value
    if method in WRITE_METHODS:
        return "write", call.func.value
    if method in WRITE_METHODS_WITH_PATH_ARGUMENT and call.args:
        return "write", call.args[0]
    if method == "open":
        mode = call.args[0] if call.args else None
        writes = isinstance(mode, ast.Constant) and isinstance(mode.value, str) and set(mode.value) & set("wax+")
        return ("write" if writes else "read"), call.func.value
    return None


def _path_roots(expression, module, modules, local_names, parameters, assignments, visited) -> set[str]:
    """パスの式が、どこから来たか。引数の名前と、モジュールの変数の名前（文字列だけなら空）"""
    roots = set()
    for child in ast.walk(expression):
        if not isinstance(child, (ast.Name, ast.Attribute)):
            continue
        variable = _module_variable(child, module, modules, local_names)
        if variable:
            roots.add(variable)
        elif isinstance(child, ast.Name) and child.id in parameters:
            roots.add(child.id)
        elif isinstance(child, ast.Name) and child.id in assignments and child.id not in visited:
            for value in assignments[child.id]:
                roots |= _path_roots(value, module, modules, local_names, parameters, assignments, visited | {child.id})
    return roots


def _check_entry_point(module, name, body, modules, stages, repeat_over, found) -> None:
    """エントリーポイントの規則（データリーク、工程間の伝達、評価結果による実行制御、迂回の一部、実行回数）"""
    local_names = set()

    def stage_of(node):
        qualified = _qualified(node, module, modules, local_names)
        return qualified if qualified in stages else None

    def test_positions(statement):
        """テストデータを返す工程の呼び出しの、組の受け取り先"""
        marked = set()
        if isinstance(statement, ast.Assign) and isinstance(statement.value, ast.Call):
            stage = stage_of(statement.value.func)
            positions = stages.get(stage, {}).get("test_outputs", []) if stage else []
            for target in statement.targets:
                if positions and isinstance(target, (ast.Tuple, ast.List)):
                    marked |= {element.id for index, element in enumerate(target.elts) if index in positions and isinstance(element, ast.Name)}
                elif positions:
                    marked |= _target_names(target)
        return marked

    is_final_evaluation = lambda expression: any(
        isinstance(node, ast.Call) and stages.get(stage_of(node.func), {}).get("final_evaluation") for node in ast.walk(expression))
    is_value = lambda call: _qualified(call.func, module, modules, local_names) is None
    test_data = _forward(body, test_positions, lambda expression: False, is_value)
    evaluation = _forward(body, lambda statement: set(), is_final_evaluation, is_value)
    marked_by = lambda expression, marked, seed: bool(_names(expression) & marked) or seed(expression)
    is_evaluation = lambda expression: marked_by(expression, evaluation, is_final_evaluation)

    calls_in_loop, seen_calls = {}, {}
    for statement, enclosing in _statements(body):
        if isinstance(statement, (ast.If, ast.While)) and is_evaluation(statement.test):
            found(EVALUATION_CONTROL, module, statement, name, f"最終評価の値で分岐している（{ast.unparse(statement.test)}）")
        for expression in _expressions(statement):
            for child in ast.walk(expression):
                tests = [child.test] if isinstance(child, ast.IfExp) else child.ifs if isinstance(child, ast.comprehension) else []
                if any(is_evaluation(test) for test in tests):
                    found(EVALUATION_CONTROL, module, child, name, "最終評価の値で、式の中で分岐している")
                if isinstance(child, ast.Subscript) and is_evaluation(child.slice) and not is_evaluation(child.value):
                    found(EVALUATION_CONTROL, module, child, name, f"最終評価の値で、選んでいる（{ast.unparse(child)}）")
                if (isinstance(child, (ast.Name, ast.Attribute)) and stages.get(stage_of(child), {}).get("final_evaluation")
                        and not any(isinstance(call, ast.Call) and call.func is child for call in ast.walk(expression))):
                    found(EVALUATION_CONTROL, module, child, name, f"最終評価の工程を、値として渡している（{ast.unparse(child)}）")
        for targets, value in _bindings(statement):
            if isinstance(statement, (ast.For, ast.AsyncFor)):
                continue
            if not (_is_stage_call(value, stage_of) or isinstance(value, (ast.Name, ast.Constant))
                    or isinstance(value, (ast.Tuple, ast.List)) and all(isinstance(element, (ast.Name, ast.Constant)) for element in value.elts)):
                found(STAGE_HANDOFF, module, statement, name, f"エントリーポイントで、値を加工している（{ast.unparse(value)}）")
        for call in _calls(statement):
            stage = stage_of(call.func)
            arguments = _arguments(call)
            if stage is None:
                qualified = _qualified(call.func, module, modules, local_names)
                if qualified and qualified.rpartition(".")[0] in modules and qualified not in stages:
                    found(VALIDATION_BYPASS, module, call, name, f"エントリーポイントが、工程でない自前の関数 {qualified} を呼んでいる")
                evaluated = [argument for argument in arguments if is_evaluation(argument)]
                others = [argument for argument in arguments if not is_evaluation(argument) and not isinstance(argument, ast.Constant)]
                if evaluated and others:
                    found(EVALUATION_CONTROL, module, call, name, f"最終評価の値を、ほかの値と合わせて使っている（選択の疑い。{ast.unparse(call)}）")
                continue
            if stages[stage].get("learning") and any(marked_by(argument, test_data, lambda expression: False) for argument in arguments):
                found(DATA_LEAK, module, call, name, f"テストデータに由来する値を、学習の工程 {stage} に渡している")
            if not stages[stage].get("final_evaluation") and any(is_evaluation(argument) for argument in arguments):
                found(EVALUATION_CONTROL, module, call, name, f"最終評価の値を、工程 {stage} に渡している")
            for argument in arguments:
                if not isinstance(argument, (ast.Name, ast.Constant)):
                    found(STAGE_HANDOFF, module, call, name, f"工程 {stage} に、加工した値を渡している（{ast.unparse(argument)}）")
            loops = [node for node in enclosing if isinstance(node, (ast.For, ast.AsyncFor, ast.While))]
            for loop in loops:
                if isinstance(loop, ast.While):
                    found(REPETITION, module, call, name, f"工程 {stage} を、while の繰り返しの中で呼んでいる")
                elif not (isinstance(loop.iter, ast.Name) and loop.iter.id in repeat_over):
                    found(REPETITION, module, call, name, f"工程 {stage} を、宣言していない並び（{ast.unparse(loop.iter)}）で繰り返している")
            if loops:
                key = (id(loops[-1]), stage)
                if key in calls_in_loop:
                    found(REPETITION, module, call, name, f"同じ繰り返しの中で、工程 {stage} を 2 回以上呼んでいる")
                calls_in_loop[key] = call
            signature = (stage, ast.dump(ast.Tuple(elts=arguments, ctx=ast.Load())))
            if signature in seen_calls:
                found(REPETITION, module, call, name, f"同じ引数で、工程 {stage} を 2 回以上呼んでいる")
            seen_calls[signature] = call


def _is_stage_call(expression: ast.expr, stage_of) -> bool:
    return isinstance(expression, ast.Call) and stage_of(expression.func) is not None


def _forward(body, marks_statement, marks_expression, is_value_method) -> set[str]:
    """文を順にたどり、値の流れで印を広げる。印の付いた条件の分岐の中で入れる名前にも広げる。繰り返しのために 2 回たどる"""
    marked = set()
    is_marked = lambda expression: bool(_names(expression) & marked) or marks_expression(expression)
    for _ in range(2):
        for statement, enclosing in _statements(body):
            controlled = any(isinstance(node, (ast.If, ast.While)) and is_marked(node.test) for node in enclosing)
            marked |= marks_statement(statement)
            for targets, value in _bindings(statement):
                if controlled or is_marked(value):
                    marked |= targets
            for call in _calls(statement):
                # x.append(印の付いた値) なら、x にも印を付ける。モジュールの関数の呼び出し（pipeline.f(印の付いた値)）は除く
                if (isinstance(call.func, ast.Attribute) and is_value_method(call)
                        and any(is_marked(argument) for argument in _arguments(call))):
                    root = _root(call.func.value)
                    if isinstance(root, ast.Name):
                        marked.add(root.id)
    return marked


def _check_aliases(modules, stages, found) -> None:
    """工程の関数を、別の名前に入れていないか（入れた名前で呼ぶと、バリデータを通らない）"""
    for module, info in modules.items():
        for node in ast.walk(info["tree"]):
            if isinstance(node, ast.Assign) and isinstance(node.value, (ast.Name, ast.Attribute)):
                qualified = _qualified(node.value, module, modules, set())
                if qualified in stages:
                    found(VALIDATION_BYPASS, module, node, "（モジュール）", f"工程の関数 {qualified} を、別の名前に入れている")
