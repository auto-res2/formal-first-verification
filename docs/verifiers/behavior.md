# 振る舞いの検証（実行前）

役目: 実験コードを実行せずに構文木を読み、実験の信頼性を損なう書き方が無いかを見る。実験コードは仕様そのもので、処理のつながりの仕様は無いので、どの実験にも共通の規則で見る。

元のコード: `verifiers/behavior.py`。

## 入力

関数 `check_behavior(declaration, sources)` で呼ぶ。まだ問い合わせではない。宣言を `claims.json` や `execution.json` から読む部分は無く、宣言は手で書いた辞書で渡す。

- `sources`: 実験コード。モジュールの名前 → ソースの文字。
- `declaration` の欄。

| 欄 | 中身 |
|---|---|
| `entry_point` | エントリーポイント。`"モジュール:関数"`。モジュールの一番上の段なら `"モジュール"` |
| `stages` | 工程の関数（`"モジュール.関数"`）ごとの欄。どれも省いてよい |
| `stages[].learning` | 学習やモデル選択の工程か |
| `stages[].final_evaluation` | 最終評価の工程か |
| `stages[].test_outputs` | 返す組のうち、テストデータの位置 |
| `stages[].reads`、`stages[].writes` | 読む・書くファイルのパスを受け取る、引数の名前 |
| `stages[].mutates` | 書き換えてよい引数の名前（メソッドなら `self` も） |
| `repeat_over` | エントリーポイントで、繰り返しの対象にしてよい名前（入力の要素、構成で宣言した値の並び） |

```python
from formal_first_verification.verifiers.behavior import check_behavior

declaration = {
    "entry_point": "experiment:main",
    "stages": {
        "pipeline.load_dataset": {"reads": ["path"], "test_outputs": [2, 3]},
        "pipeline.train_model": {"learning": True, "mutates": ["model"]},
        "pipeline.compute_accuracy": {"final_evaluation": True, "writes": ["output_path"]},
    },
    "repeat_over": ["seeds"],
}
violations = check_behavior(declaration, {"pipeline": pipeline_source, "experiment": main_source})
```

## 出力

`BehaviorViolation` の並び（場所の順）。`rule`（項目の名前）、`location`（`モジュール:行 処理単位`）、`detail`（何が見つかったか）。空なら、見つからなかった。

例: 「共通の仕組み」の名前解決の例のコードに、エントリーポイント `experiment:main`（`pipeline.preprocess_images` を呼ぶだけ）と、工程 `pipeline.preprocess_images` を宣言して回した結果。

| `rule` | `location` | `detail` |
|---|---|---|
| 入力経路の限定 | `pipeline:10 pipeline.preprocess_images` | モジュールの変数 LIMIT を読んでいる |
| 検証処理の迂回の禁止 | `pipeline:11 pipeline.preprocess_images` | sys.exit で、途中で終了している |
| 入力経路の限定 | `pipeline:14 pipeline.preprocess_images` | モジュールの変数 settings.TOP を読んでいる |

`from settings import SCALE` の `SCALE` を読むことは、見つからない（2 の「見ないもの」）。

## 共通の仕組み

- 構文木: `ast.parse` だけ。型解析はしない。実験コードは実行しない。
  - たとえば `optimizer = torch.optim.SGD(model.parameters(), lr=learning_rate)` は、次の木になる（`ast.dump` の出力から、一部を省いたもの）。

    ```
    Assign(
      targets=[Name(id='optimizer')],
      value=Call(
        func=Attribute(value=Attribute(value=Name(id='torch'), attr='optim'), attr='SGD'),
        args=[Call(func=Attribute(value=Name(id='model'), attr='parameters'), args=[])],
        keywords=[keyword(arg='lr', value=Name(id='learning_rate'))]))
    ```

  - 木から分かるのは、形だけ（`torch` の `optim` の `SGD` を呼び、`lr` に `learning_rate` という名前を渡す）。名前が何を指すかは、次の名前解決で決める。
- 名前解決: `a.b.c` の先頭の名前を、import の表で本当の名前にほどく。
  - `import pipeline` なら `pipeline.train_model`、`import numpy as np` なら `np.load` は `numpy.load`。
  - 同じモジュールの関数は `モジュール.関数`、組み込みの関数は、そのままの名前。
  - ローカルの変数から始まる呼び出し（`model.parameters()`）は、型が分からないので、決めない。
  - 例（モジュール `pipeline` の関数 `preprocess_images` の中で、実際にほどいた結果）。

    ```python
    import numpy as np
    import settings
    from sys import exit as stop
    from settings import SCALE

    LIMIT = 3

    def preprocess_images(images, divisor):
        scaled = images / divisor * SCALE
        if scaled.max() > LIMIT:
            stop(1)
        model = make()
        model.parameters()
        return np.clip(scaled, 0, settings.TOP)

    def make():
        ...
    ```

    | 名前 | ほどいた名前 | たどったもの |
    |---|---|---|
    | `np.clip` | `numpy.clip` | `import numpy as np` |
    | `stop` | `sys.exit` | `from sys import exit as stop` |
    | `settings.TOP` | `settings.TOP` | `import settings` |
    | `SCALE` | `settings.SCALE` | `from settings import SCALE` |
    | `make` | `pipeline.make` | 同じモジュールの関数 |
    | `len` | `len` | 組み込みの関数 |
    | `model.parameters` | 決めない | `model` は関数の中の変数 |
    | `LIMIT` | 決めない（呼び先ではない） | モジュールの変数。読むことは、2 で見る |

  - ほどいた名前を、項目ごとの一覧と照合する。`stop(1)` は、`sys.exit` だと分かるので、6 の途中の終了になる。
- 工程の判定: 呼び出しを名前解決して、`stages` にあれば、工程の呼び出し。
- 書き換えるメソッドは、名前の一覧で決める（`append`、`extend`、`insert`、`pop`、`remove`、`clear`、`update`、`setdefault`、`popitem`、`sort`、`reverse`、`fill`、`resize`、`itemset`、`put`、`train`、`eval`、と `_` で終わる名前）。
- 値の流れ（エントリーポイントだけ）: 文を上から順に 2 回たどり（繰り返しのため）、印を広げる。
  - 印の付いた値から代入した名前。
  - 印の付いた値で分岐する `if`・`while` の中で代入した名前。
  - `scores.append(印の付いた値)` の `scores`（値のメソッドだけ。`pipeline.f(印の付いた値)` の `pipeline` には付けない）。
- 見る範囲は 3 つ。
  - 処理単位ごと（すべてのモジュールの、一番上の関数とクラスのメソッド）: 2、3、8〜13 と、6 の一部。
  - エントリーポイントだけ: 1、4、5、7 と、6 の一部。
  - モジュール全体: 6 の別名。

## 項目ごとの検証

### データフロー解析

**1. データリークの防止**（エントリーポイントだけ）

- 宣言: `test_outputs`、`learning`。
- 印の付け始め: テストデータを返す工程の呼び出し（`a, b, c, d = load_dataset(...)`）の、`test_outputs` の位置の名前（`c`、`d`）。
- 印は、工程の呼び出しも通って広がる（`test_features = preprocess_images(test_images, ...)` の `test_features`）。
- 違反: `learning` の工程の引数に、印の付いた名前がある。
- 見ないもの: 工程の中の流れ、`self` の属性、ファイルやモジュールの変数を経由した伝達。

**2. 入力経路の限定**（処理単位ごと）

- 違反: モジュールの変数（一番上の段で代入した名前）を読む。自前の別のモジュールの変数（`config.LR`）も。
- 「許可された呼び出しの戻り値」の側（`os.environ.get`、`time.time()` などを使っていないか）は、構成の検証の逆向きの担当で、まだ無い。
- 見ないもの: `from settings import SCALE` で import した、ほかのモジュールの変数（`settings.SCALE` と書けば見つかる）、クラスの属性の定数（`self.FACTOR`）。どちらも試して確かめた。

**3. 出力経路の限定**（処理単位ごと）

- 違反: `global` 文。
- ほかの出口は、別の項目の名前で出る。モジュールの変数への書き込みは 8、引数や `self` の書き換えは 10。
- 見ないもの: 標準出力やログへの書き出し。

**4. 工程間のデータ伝達の制約**（エントリーポイントだけ）

- 違反 1: 代入の右辺が、工程の呼び出し、名前、定数、名前と定数だけの組、のどれでもない（`scaled = train_features * 2`、`x = result[0]`、内包表記）。
- 違反 2: 工程の引数が、名前か定数でない（`train_model(model, scaled * 1, ...)`）。
- 見ないもの: `return` の式の中の加工（`return accuracy * 100`。試して確かめた）、代入しない式（`scores.append(...)`）の中、ファイルで渡す形。

### 制御フロー解析

**5. 評価結果による実行制御の禁止**（エントリーポイントだけ）

- 宣言: `final_evaluation`。
- 印の付け始め: 最終評価の工程の呼び出しを含む式。
- 違反の形。
  - `if`・`while` の条件に、印の付いた値がある。シードを回して、評価が一番良いモデルを選ぶ手順は、ここで見つかる。
  - 条件式（`a if 条件 else b`）や、内包表記の `if` の条件に、印の付いた値がある。
  - 印の付いた値を添字にして、印の付いていない並びから選ぶ（`seeds[np.argmax(scores)]`）。
  - 最終評価の工程を、呼ばずに値として渡す（`pool.map(evaluate, ...)`）。
  - 工程でない呼び出しに、印の付いた値と、ほかの値を一緒に渡す（`max(models, key=lambda m: evaluate(m))`、`zip(scores, models)`）。選択の疑いとして出す。
  - 最終評価でない工程に、印の付いた値を渡す（スコアを見て、学習し直す）。
- 見ないもの: `max(scores)` のように、一番良い値だけを返す形（試して確かめた）、工程の中での選択。

**6. 検証処理の迂回の禁止**

- 処理単位ごとの違反。
  - 工程の呼び出しを `try` で囲む（検証の失敗を握りつぶせる）。
  - `__wrapped__` を参照する。
  - `sys.exit`、`os._exit`、`exit`、`quit` を呼ぶ。
- エントリーポイントだけの違反: 工程でない、自前の関数やクラスを呼ぶ。
- モジュール全体の違反: 工程の関数を、別の名前に代入する（`fit = pipeline.train_model`）。
- 守る対象の `@validate_call` を、工程の関数に付ける処理は、まだ無い。今は、迂回する書き方を探すだけ。
- 見ないもの: 名前を組み立てる `getattr` で、`__wrapped__` を取り出す形。

**7. 工程の実行回数の制約**（エントリーポイントだけ）

- 宣言: `repeat_over`。
- 工程の呼び出しごとに、外側の繰り返しを見る。違反は次の 4 つ。
  - `while` の中で呼ぶ。
  - `for` の並びが、`repeat_over` にある名前そのものでない（`[1, 2]`、`range(n)`、`zip(...)`）。
  - 一番内側の同じ繰り返しの中で、同じ工程を 2 回呼ぶ。
  - 同じ工程を、構文木として同じ引数で、2 回呼ぶ。
- 見ないもの: `map`・`pool.map` に工程を渡す形、内包表記の中の繰り返し（4 の加工としてだけ出る。試して確かめた）、工程の中の繰り返し。
- `repeat_over` の名前が、本当に構成の値の並びかは、名前でしか結び付けていない。

### 副作用の解析

**8. 共有状態の保護**（処理単位ごと）

- 違反。
  - import したモジュールやモジュールの変数の、属性や添字への代入と削除（`torch.backends.cudnn.deterministic = True`、`os.environ["X"] = ...`、`CONFIG["lr"] = ...`）。
  - 共有の値（`os.environ`、`sys.path`、`sys.modules`、`sys.argv`、モジュールの変数）を、書き換えるメソッドで変える（`os.environ.update(...)`、`SEEN.append(...)`）。
  - `setattr`、`delattr`。
- 見ないもの: ライブラリの関数で全体の設定を変える形（`torch.set_num_threads`、`torch.use_deterministic_algorithms`。試して確かめた）、クラスの属性への代入。観測記録や、ほかの工程の出力ファイルは、11・12 で見る。

**9. 読み取り対象の限定**（処理単位ごと）

- 読む操作の見つけ方: `open`（モードに `w`・`a`・`x`・`+` が無い）、読む関数の一覧（`numpy.load`、`numpy.loadtxt`、`numpy.genfromtxt`、`numpy.fromfile`、`torch.load`、`pandas.read_csv`、`pandas.read_parquet`、`pandas.read_json`、`pyarrow.parquet.read_table`、`PIL.Image.open`）、`read_text`、`read_bytes`、`.open()`。
- 違反: 工程の外（エントリーポイントや、工程でない関数）で読む。
- 違反: 工程の中で、パスの式を、関数の中の代入をさかのぼって引数までたどり、宣言の `reads` の引数が無い。
- 見ないもの: エントリーポイントが、`reads` の引数に何のパスを渡すか（`load_dataset("logs/observation.json")` も通る。試して確かめた）、ライブラリの中の読み取り、一覧に無い関数、`os.listdir`、`glob`。「先行工程の出力ファイル」かどうかも、別には見ない。

**10. 変更可能なオブジェクトの限定**（処理単位ごと）

- 宣言: `mutates`。`__init__` では、`self` を書き換えてよい。
- 宣言していない引数に、次のことをすると違反。
  - 属性や添字への代入と削除（`images[0] = 0`、`__init__` 以外での `self.x = ...`）。
  - 引数そのものへの `+=` など（配列では、その場の書き換えになる）。
  - 書き換えるメソッドの呼び出し（`model.eval()`、`labels.sort()`、`weight.add_(...)`）。
- 見ないもの: 別名を通した書き換え（`view = images` の後の `view[0] = 0`。試して確かめた）、引数を書き換えるライブラリの関数（`random.shuffle(images)`、`torch.nn.init.zeros_(model.weight)`。試して確かめた）、一覧に無い名前のメソッド。

**11. 書き込み対象の限定**（工程の中）

- 書く操作の見つけ方: `open`（モードに `w`・`a`・`x`・`+` がある）、書く関数の一覧（`numpy.save`、`numpy.savez`、`numpy.savez_compressed`、`numpy.savetxt`、`torch.save`、`shutil.copy`、`shutil.copyfile`、`shutil.copy2`、`shutil.move`、`shutil.rmtree`、`os.remove`、`os.unlink`、`os.rename`、`os.replace`、`os.makedirs`、`os.mkdir`、`os.rmdir`）、`write_text`、`write_bytes`、`mkdir`、`touch`、`unlink`、`rmdir`、パスを 1 つ目の引数に取る `to_csv`、`to_parquet`、`to_json`、`savefig`、`.open("w")`。
- 違反: パスをさかのぼった引数の中に、宣言の `writes` の引数が無い。
- 宣言した引数の下に、決まった名前で書くのは通る（`Path(output_path) / "metrics.json"`。試して確かめた）。
- 見ないもの: エントリーポイントが、`writes` の引数に何のパスを渡すか、ライブラリの中の書き込み（`model.save_pretrained(dir)`、`logging` のファイル出力）、`Path.replace`・`Path.rename`（文字列の `replace` と区別できないので外した）、`subprocess` を通した書き込み。

**12. 書き込み箇所の限定**（処理単位ごと）

- 違反: 11 と同じ方法で見つけた書く操作が、工程でない処理単位（エントリーポイントを含む）にある。
- 11 と合わせると、「工程は、その工程で宣言した出力にだけ書く」になる。ファイルの側から、どの工程が出力するファイルかを見ることは、していない。

**13. ファイルパスの由来の限定**（工程の中）

- 違反: 読み書きのパスをさかのぼると、モジュールの変数が出てくる。または、引数が 1 つも出てこない（文字列だけ、`os.environ[...]`、`tempfile.mkdtemp()`）。
- 引数と文字列を組み合わせたパスは、通る。
- 見ないもの: 9・11 の方法で、読み書きと見つけられなかった操作。

## 見つけられないもの（全体）

- 関数の中で定義した関数の中身は、どの項目でも見ない（試して確かめた）。
- エントリーポイントでないモジュールの一番上の段の文は、別名の検査でしか見ない。
- 呼び先を決められなくする書き方（`eval`、`exec`、`importlib`、名前を組み立てる `getattr`、`pickle`、`ctypes`）の検査は、入っていない（`__wrapped__` だけは 6 で見る）。
- 型解析をしないので、メソッドの呼び先は、メソッドの名前で決める。
  - 型が違っても、名前が一覧にあれば、書き換えるメソッドとして扱う。たとえば、引数の `table.sort_values("x")` は、新しい表を返すが、一覧に無い名前なので通る。引数の `values.sort()` は、`list` でも、ほかの型でも、`sort` が一覧にあるので違反になる（試して確かめた）。
  - 型解析をするなら、注釈とライブラリの型の情報から変数の型を決め、そこからメソッドの呼び先を決める。そのためには、検証の runner に実験のライブラリを入れる必要がある（[../README.md](../README.md) の「Actions の runner で動くもの」）。

## 実際のコードで回した結果（2026-12-05）

宣言は手で書いた。どちらも、この規則ができる前の書き方。

| 対象 | 件数 | 中身 |
|---|---|---|
| 論文 4（MNIST、`auto-res2/formal-first-mnist-mlp-2`） | 6 件 | `predict_labels` が `model.eval()` で受け取ったモデルを書き換える。`main` がモジュールの変数を読み、工程の外で結果を書く |
| 論文 5（SciGym、`auto-res2/formal-first-scigym` の `f9dff85`） | 42 件 | ほとんどが、パスを引数でなくモジュールの変数から作る書き方。ほかに、モジュールの変数の読み取り、エントリーポイントでの加工、`zip(...)` の繰り返しの中での工程の呼び出し |

## テスト

`tests/test_behavior.py`（実験コードは実行しない）。

- 宣言の形で書いたパイプラインは、何も見つからない。
- シードを回して、評価が一番良いモデルを選ぶ手順が、見つかる。`argmax` で選ぶ手順も、見つかる。
- シードごとの評価を平均するだけなら、通る。
- テストデータを学習に渡すと、データリーク。
- バリデータを迂回する 5 つの書き方（別名、`try`、途中の終了、`__wrapped__`、工程でない自前の関数）。
- 宣言していない繰り返し 4 つ（`while`、宣言していない並び、同じ繰り返しの中で 2 回、同じ引数で 2 回）。
- エントリーポイントでの加工。
- 共有状態、`global`、モジュールの変数。
- 宣言していない引数の書き換え（`model.eval()`、`images /= divisor`）。
- 宣言の外のファイルの読み書き。
