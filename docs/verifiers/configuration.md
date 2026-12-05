# 構成の検証（実行前）

役目: 仕様 S の構成（Lean の `configuration`）で指定したもの（ライブラリ、部品、層の並び、設定値）が、実験コードにあるかを見る。逆向きに、構成に無いもの（部品、環境変数）を使っていないかも見る。結果は、違反の一覧と、LLM as a judge に回すものの一覧。

元のコード: `verifiers/configuration.py`、`verifiers/code_reading.py`（名前解決と、見る関数の決め方。振る舞いの検証と共通）、`verifiers/specification.py` の `configurations`、`schema/specification_check.lean` の `#print_configuration`。

## 入力

- 問い合わせ `configuration_check`（`args`: `specification_name`）。
- 宣言の `specifications[].code`（`path`、`name`）。型の検証と同じ（[types.md](types.md)）。
- 実験コードは、宣言の commit（`L01.value`）のものを、GitHub から読む。
- `formal/execution.json` の `llm_proxy`（読んでよい環境変数を決める）。

## 仕組み

1. 仕様の構成を、JSON にする。`Specifications.lean` に `#print_configuration` を付けて Lean に通す。仕様の定義と、欄の取り出しをほどいた値を、次の形で出す。

| 構成の値 | JSON |
|---|---|
| `Library.` の下の定数と、その適用（`Library.torch.nn.Linear 784 128`） | `{"library": "torch.nn.Linear", "a": ["784", "128"]}` |
| 並び（`[a, b]`） | `{"list": [...]}` |
| 構造体の値（`{ divisor := 255, ... }`） | `{"fields": [["divisor", ...], ...]}` |
| ほか（数、文字、定義の名前） | `{"text": "255"}` |

2. 構成を、3 つに分ける。
   - 部品: `library` の名前。ライブラリは、部品の名前の先頭（`torch.nn.Linear` なら `torch`）。
   - 層の並び: 部品だけの並び。
   - 設定値: `text` の欄の名前。入れ子の構造体の欄は、平らに並べる。
3. 見る関数を決める。工程の関数（宣言の `code.name`）と、そこから名前を使う自前の関数（同じファイルの一番上の段の関数と、作ったクラスのメソッドすべて）。見るのは、関数の本体と、引数の既定値。工程の関数のデコレータと注釈は、見ない。
4. 名前解決。import の別名をほどく（`np.clip` → `numpy.clip`。関数の中の import も）。関数の中で決まる名前（引数、変数）から始まる式は、決まらない。クラスを作ってすぐに呼ぶメソッド（`Path(...).read_text()`）は、名前が大文字で始まるものをクラスとみなし、`pathlib.Path.read_text` にする。
5. 下の表で見る。

| 項目 | 違反 |
|---|---|
| 前提 | `eval`、`exec`、`__import__` を呼ぶ。`importlib`、`pickle`、`ctypes` を使う。名前を組み立てる `getattr`（2 つ目の引数が文字の字面でない）。`__wrapped__` を使う |
| ライブラリ | 使う名前（呼び出しと、値としての参照）のライブラリが、構成のライブラリに無い。ライブラリごとに、最初の 1 か所だけを出す |
| 部品 | 構成の部品を、呼ぶか値として使う所が無い。`X.__init__` は `X(...)` で、`X.__call__` は値の呼び出しがあれば、名前だけで照合する |
| 層の並び | `torch.nn.Sequential(...)` が無い。引数の部品の並びが、構成の層の並びと違う |
| 設定値 | 設定値の欄の名前（`epochCount` → `epoch_count`）が、工程の関数の引数に無い |
| 逆向き | 呼ぶものが、構成の部品でも共通の一覧でもない。構成の部品のクラスのメソッド（`torch.optim.SGD.step`）は、部品のうち。構成に層の並びがあれば、`torch.nn.Sequential` も部品のうち |
| 逆向き（環境変数） | `os.environ[...]`、`os.environ.get(...)`、`os.getenv(...)` で読む名前が、実験の実行が渡すもの（`OMP_NUM_THREADS`、`OPENBLAS_NUM_THREADS`、`MKL_NUM_THREADS`、`CUDA_VISIBLE_DEVICES`、`llm_proxy` の `base_url_variable`）でない。名前が文字の字面でない。`os.environ` をまとめて使う |

   - 共通の一覧（`COMMON_CALLS`）: 値を変えない組み込みの関数（`len`、`range`、`zip`、`print` など）、組み込みの例外、宣言した経路（ファイル）への書き込みに使うもの（`pathlib.Path`、`pathlib.Path.write_text`、`pathlib.Path.write_bytes`、`pathlib.Path.mkdir`、`json.dumps`）。

6. 次のものは、違反にせず、`forwardedToJudge` に並べる（LLM as a judge に回す）。
   - 呼び先が決まらない呼び出し（`model.parameters()`、`loss_function(...)` など。型が決まらない）。
   - 名前だけで照合した部品（`numpy.ndarray.astype` を `.astype(...)` で照合した、など）。
   - -1、0、1 以外の数のリテラル。
   - ライブラリの定数（`numpy.float32` など）。`except` の例外の型は、除く。
   - 実行前に決まらない層の並び（`torch.nn.Sequential(*layers)`）。

## 出力

`{violations, forwardedToJudge}`。どちらも文字の並び。違反の文は、項目、中身、場所（`関数:行`）。

## 例

論文 4 の仕様 `fitSpec` の構成。

```lean
configuration := { optimizer := Library.torch.optim.SGD (1 / 10), gradient := Library.torch.Tensor.backward,
                   lossFunction := Library.torch.nn.CrossEntropyLoss, permutation := Library.torch.randperm,
                   seedGenerator := Library.torch.manual_seed, epochCount := 3, batchSize := 64, seed := 0 }
```

`#print_configuration` が出す行（実際の出力）。

```
SPECIFICATION_CONFIGURATION <合言葉> Specifications.fitSpec {"fields":[["optimizer",{"a":["1 / 10"],"library":"torch.optim.SGD"}],["gradient",{"a":[],"library":"torch.Tensor.backward"}],["lossFunction",{"a":[],"library":"torch.nn.CrossEntropyLoss"}],["permutation",{"a":[],"library":"torch.randperm"}],["seedGenerator",{"a":[],"library":"torch.manual_seed"}],["epochCount",{"text":"3"}],["batchSize",{"text":"64"}],["seed",{"text":"0"}]]}
```

論文 4 の実験コード（`train_model(model, features, labels, epochs, batch_size, learning_rate, seed)`）の結果（一部）。

```json
{"violations": [
  "逆向き: 構成に無い部品 torch.from_numpy（train_model:29）",
  "ライブラリ: 構成に無いライブラリ numpy（numpy.int64、train_model:29）",
  "設定値: 構成の epochCount に当たる引数 epoch_count が、train_model に無い"],
 "forwardedToJudge": [
  "呼び先が決まらない: model.parameters（train_model:30）",
  "部品 torch.Tensor.backward は、名前（backward）だけで照合した。型が決まらない"]}
```

## 見つけられないもの

- 型解析はしない。引数や変数に対するメソッドの呼び出しは、呼び先が決まらず、すべて `forwardedToJudge` に回る。構成の部品のメソッドも、名前だけで照合する（`.backward()` なら、どのクラスの `backward` でも合う）。
- クラスかどうかは、名前が大文字で始まるかで見分ける（`Path(...).read_text()`）。小文字のクラス（`numpy.ndarray(...)`）の、作ってすぐ呼ぶメソッドは、決まらない。
- 値そのもの（`Linear(784, 128)` の `784`）は、構成と比べない。数のリテラルとして、`forwardedToJudge` に回る。部品の適用の引数（`SGD (1 / 10)` の `1 / 10`）も、比べない。
- 層の並びは、部品の種類と順だけを見る。`Sequential` が複数あれば、どれか 1 つが合えばよい。
- 見るのは、同じファイルの自前の関数とクラスだけ。別のファイルの自前の関数は、たどらず、構成に無い部品として違反になる。
- モジュールの一番上の段（関数の外）の文と、`main()` は、見ない（工程の関数から呼ぶ場合を除く）。モジュールの変数（`MODEL = "glm-5.3"`）を読むことは、違反にしない。設定値を引数で受け取っていなければ、設定値の項目で違反になる。
- 宣言した経路への書き込みかどうか（どのファイルに書くか）は、見ない。OS の観測で見る（[file_access.md](file_access.md)）。
- 設定値は、名前が引数にあるかだけを見る。その引数を、本当に使っているかは、見ない。

## Lean の側の結果の型

研究の `claims.json` の preamble に、次の構造を置く。claim は、`violations = []` を言う。

```lean
structure ConfigurationCheck where
  violations : List String
  forwardedToJudge : List String
  deriving DecidableEq
```

## テスト

`tests/test_configuration.py`（Lean は呼ばない。構成の行は、論文 4 と論文 5 の仕様から、`#print_configuration` が出したもの）。

- 合言葉の付いた行だけを読む。Lean が読めなかった仕様は、理由を読む。
- 構成を、部品、層の並び、設定値に分ける（入れ子の構造体、`()`）。
- 構成どおりのコードは、違反が無い。型が決まらない呼び出し、名前だけの照合、数のリテラル、ライブラリの定数は、`forwardedToJudge` に出る。-1、0、1 は出ない。
- 構成に無いライブラリ、呼んでいない部品、構成に無い部品、層の並びの違い、`Sequential` が無い、実行前に決まらない並び、引数に無い設定値。
- 環境変数（渡すものは読んでよい、渡さないもの、名前が決まらない、まとめて読む）。工程の関数から呼ぶ自前の関数の中も見る。
- `X(...)` と `X.__init__`、`Path(...).read_text()`、値の呼び出しと `X.__call__`。
- 前提の違反（`importlib`、名前を組み立てる `getattr`、`pickle`、`eval`、`__wrapped__`）。文字の字面の `getattr` は、違反にしない。
- `except` の例外の型は、ライブラリの定数にしない。関数が無いと、違反。

`#print_configuration` は、論文 4（MNIST）と論文 5（SciGym）の、すべての仕様に、手元の Lean で通して確かめた。
