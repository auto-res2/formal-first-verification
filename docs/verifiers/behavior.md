# 振る舞いの検証（実行前）

役目: 工程の関数と、そこから呼ぶ自前の関数に、「出力 = 振る舞い(入力, 構成)」の外に出る書き方が無いかを、実行せずに見る。結果は、違反の一覧。

- 工程の振る舞いは、宣言した実行環境（例: ライブラリの版、計算環境、渡した環境変数）の下で、入力と構成だけで決まる。入力と、構成の設定値は、引数で渡す。
- 工程の結果は、失敗も含めて、戻り値（出力）で返す。失敗は、`raise` するか、例外の値（種類とメッセージ）を出力に入れる。
- 副作用は、宣言した経路（例: 宣言したファイルへの書き込み）だけにする。
- 宣言していない入力（環境変数など）は、構成の検証の逆向きで見る（[configuration.md](configuration.md)）。

元のコード: `verifiers/behavior.py`、`verifiers/code_reading.py`（名前解決と、見る関数の決め方。構成の検証と共通）。

## 入力

- 問い合わせ `behavior_check`（`args`: `specification_name`）。
- 宣言の `specifications[].code`（`path`、`name`）。型の検証と同じ（[types.md](types.md)）。
- 実験コードは、宣言の commit（`L01.value`）のものを、GitHub から読む。

## 仕組み

1. 見る関数と、名前解決は、構成の検証と同じ（[configuration.md](configuration.md) の仕組みの 3、4）。工程の関数の中の、入れ子の関数も見る。
2. 前提（構成の検証と同じ）: `eval`、`exec`、`__import__`、`importlib`、`pickle`、`ctypes`、名前を組み立てる `getattr`、`__wrapped__`。
3. 下の表で見る。

| 項目 | 違反 | 見方 |
|---|---|---|
| `try` … `except` | `except` の中の道のどれかが、`raise` を通らず、例外の値を出力に入れることも通らない | 道は、`if` で両方に分かれる。繰り返しと `with` は、中を 1 回通るとみなす。`raise`、`return`、`continue`、`break` で終わる。例外の値を入れる所（代入の先、`a.append(x)` の `a`）から、値の流れをたどり、関数の戻り値に届けば、出力に入れたとする |
| 結果を見てから失敗にする | `raise`、`assert`、失敗として出力に入れる文の条件（外側の `if`、`while` の条件と、`assert` の条件）に、工程の結果から来た値が入る | 工程の結果は、値を変えない組み込みの関数（`len` など）のほかの、呼び出しの値と、それから作った値（関数の中の値の流れでたどる）。失敗として出力に入れる文は、例外を作る文（組み込みの例外、名前が `Error` か `Exception` で終わるもの）と、`except` の中で例外の値を使う文 |
| `finally` | `finally` の中の `return`。`finally` の中の繰り返しの外の `break`、`continue` | 構文木 |
| `with suppress` の類 | `contextlib.suppress` を呼ぶ。`__exit__`（`__aexit__`）が、`None` と `False` のほかの値を返す自前のクラスを、`with` で使う | 名前解決 |
| 途中で終わる関数 | `sys.exit`、`os._exit`、`exit`、`quit`、`os.abort` を呼ぶ | 名前解決（`from sys import exit as stop` の `stop` も） |
| 警告を消す関数 | `warnings.filterwarnings("ignore")`、`warnings.simplefilter("ignore")`（`action=` も）、`numpy.seterr`、`numpy.errstate` に `"ignore"` を渡す | 名前解決と、引数の字面 |
| グローバル変数 | `global` 文。モジュールの変数（一番上の段で入れた名前）を、属性や要素への代入、複合代入、`del` で変える | 構文木と、標準ライブラリの `symtable`（その関数の中で、名前がモジュールの変数を指すか） |
| 環境変数 | `os.environ[...] = ...`、`del os.environ[...]`、`os.environ` への代入と複合代入、`os.putenv`、`os.unsetenv`、`os.environ` の `update`、`setdefault`、`pop`、`popitem`、`clear` | 名前解決（`from os import environ` の `environ` も） |

- 例外の値を出力に入れる書き方として認めるのは、例外そのもの（`results.append(error)`）、`repr(error)`、`f"{error!r}"`、`type(error).__name__` と `str(error)` の両方。`str(error)`（`f"{error}"`）だけでは、種類が抜けるので、認めない。
- どれも、標準の Python の書き方。検証機構の独自のクラスや関数は、使わせない。

## 出力

`{violations}`。文字の並び。違反の文は、項目、中身、場所（`関数:行`）。

## 例

論文 5（SciGym）の実験コードの `evaluate_model` の結果。

```json
{"violations": [
  "前提: ctypes.CDLL（evaluate_model:79）",
  "前提: ctypes.RTLD_GLOBAL（evaluate_model:79）",
  "try … except: except の道が、raise も、例外の値を出力に入れることも通らない（evaluate_model:92）",
  "結果を見てから失敗にする: 失敗にする条件に、工程の結果から来た値が入る（evaluate_model:90）"]}
```

- 92 行: 無効な提出の例外を捨てて、partial のモデルで採点し直す。例外の値は、出力に入らない。
- 90 行: 読んだ提出（`read_text` の値）が空なら、`raise` する。

認める書き方と、違反になる書き方。

```python
def kept(problems):
    results, failures = [], {}
    for problem in problems:
        try:
            results.append(evaluate(problem))
        except ValueError as error:
            failures[problem] = repr(error)   # 例外の値が、戻り値に届く
            continue
    return results, failures


def logged(problems):
    results = []
    for problem in problems:
        try:
            results.append(evaluate(problem))
        except ValueError as error:
            logging.warning(error)            # ログにだけ出す。違反
            continue
    return results
```

## 見つけられないもの

- 値の流れは、関数の中だけを、順番を見ずにたどる。別の関数に渡した値が、そこで戻り値に入るかは、見ない。自前の関数の中の `except` は、その関数の戻り値に届くかで見る。
- `except` の中の道で、繰り返しは中を 1 回通るとみなす。0 回の道は、見ない。`except` の中の繰り返しの `continue` と `break` も、道の終わりとみなす。
- 「工程の結果から来た値」は広くとる。読んだファイルの値で、入力を確かめて止める（`if not text: raise`）ことも、違反になる。
- モジュールの一番上の段（関数の外）の文と、`main()` は、見ない（工程の関数から呼ぶ場合を除く）。一番上の段の `warnings.filterwarnings("ignore")` や、`os.environ` への書き込みは、見つからない。
- 型解析はしない。名前で決まらない呼び出し（変数に入れた `sys.exit` を呼ぶ、など）は、見つからない。`raise SystemExit` は、途中で終わる関数として見ない。
- ライブラリが持つ状態（乱数の種、`torch.backends` の設定など）を変えることと、引数を書き換えることは、見ない（コードが決める仕様）。
- 見るのは、同じファイルの自前の関数とクラスだけ。

## Lean の側の結果の型

研究の `claims.json` の preamble に、次の構造を置く。claim は、`violations = []` を言う。

```lean
structure BehaviorCheck where
  violations : List String
  deriving DecidableEq
```

## テスト

`tests/test_behavior.py`。

- `except` が `raise` する、例外の値（`repr`、`type(error).__name__` と `str(error)` の両方）を戻り値に入れる、`return repr(error)` は、違反にしない。
- `pass`、別の値に置き換える、ログにだけ出す、`str(error)` だけ、片方の道だけ `raise`、は違反。
- 結果から来た値の条件の `raise`、`assert`、失敗の記録は違反。引数と `len` だけの条件は、違反にしない。
- `finally` の中の `return`、`continue`（繰り返しの中の `break` は、違反にしない）。
- `contextlib.suppress`（別名も）、`__exit__` が `True` を返すクラス（`False` は、違反にしない）。
- 途中で終わる関数（別名も）、警告を消す関数（`"error"` は、違反にしない）。
- `global` 文、モジュールの変数の要素と属性への代入、`del`、複合代入。入れ子の関数の中で同じ名前を入れたものは、違反にしない。
- 環境変数への書き込み（`from os import environ` も）。読むだけは、違反にしない。
- 工程の関数から呼ぶ自前の関数とクラスのメソッドは見る。呼ばない関数は、見ない。関数が無いと、違反。
