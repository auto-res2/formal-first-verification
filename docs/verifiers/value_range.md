# 値の範囲の検証（入出力）

役目: 仕様 S の入力と出力の範囲（`inputRange`、`outputRange`）と、実験コードの関数の `@validate_call` と、注釈の `Annotated` の `Field` を、突き合わせる。判定は、`pass` か `fail`。

`@validate_call` と `Annotated` を付けるのは、実験コードを書く側（Skill の手順）。検証器は、付けない。付いているか、範囲が仕様 S と同じかを、実行せずに見る。付いていれば、実験を実行したときに、pydantic が、呼び出しのたびに範囲を確かめる。

元のコード: `verifiers/value_range.py`、`verifiers/specification.py` の `ranges`、`schema/specification_check.lean` の `#print_ranges`。

## 入力

- 問い合わせ `range_check`（`args`: `specification_name`）。
- 実験コードの場所（仕様の `behavior`）と、宣言の `specifications[].inputs`。型の検証と同じ（[types.md](types.md)）。
- 実験コードは、宣言の commit（`L01.value`）のものを、GitHub から読む。

## 仕組み

1. 仕様の範囲を、条件に分ける。`Specifications.lean` に `#print_ranges` を付けて Lean に通す。
   - 仕様の入力を `inputs` の数に分け、引数と同じ名前の変数を作る。返り値の変数は `result`。
   - `inputRange configuration (a, b, …)` と `outputRange configuration result` の、仕様の定義と、組の分解（`fun _ (a, b) => …`）をほどき、`∧` で分ける。`True` は除く。
   - 分けた条件ごとに、含む変数の名前と、表示の文字を出す。下の表の形なら、`Field` の欄と境界も出す。
2. 条件を、比べるものと、見ないものに分ける。

| 仕様（Lean）の条件 | 比べる `Field` の欄 |
|---|---|
| `l ≤ x`、`x ≤ u`、`l < x`、`x < u`（`≥`、`>` も） | `ge=l`、`le=u`、`gt=l`、`lt=u` |
| `x ∈ Set.Icc l u`（`Ico`、`Ioc`、`Ioo`、`Ici`、`Iic`、`Ioi`、`Iio` も） | 上の組み合わせ |
| `x ≠ ""`、`x ≠ []`（左右が逆でも） | `min_length=1` |

   - 境界は、数（`0`、`0.5`、`1 / 2`、`-1`）のときだけ比べる。分数で、ちょうど同じかを見る。
3. 関数を読む。実験コードを、実行せずに構文木にする。import の別名は、ほどく（`from pydantic import validate_call as checked`、`import pydantic as p` など）。
   - デコレータに、`pydantic.validate_call` が、`validate_return=True` 付きで無ければ、`fail`。ほかの引数（`config` など）は、見ない。
   - 引数と返り値ごとに、`Annotated[T, …]` の中の `pydantic.Field` の、`ge`、`gt`、`le`、`lt`、`min_length` を読む。
4. 引数と返り値ごとに、仕様の欄と境界の集まりと、コードの集まりが、同じかを見る。違えば `fail`。
   - コードに、範囲を狭める欄のうち比べないもの（`max_length`、`multiple_of`、`pattern`、`strict`、`allow_inf_nan`、`max_digits`、`decimal_places`）があれば、`fail`。欄の値が数の字面でないとき（`ge=LOWER`）も、`fail`。
   - `Field` の、範囲でない欄（`description` など）は、見ない。

## 出力

`{verdict, reason, notChecked}`。`verdict` は `pass` か `fail`。`reason` は、`fail` のときの理由。`notChecked` は、見なかった仕様の条件と、その訳。

## 例

論文 4 の仕様 `metricSpec`（宣言の `inputs` は `["predicted", "actual"]`）。

```lean
inputRange := fun _ (predicted, actual) => predicted.length = actual.length ∧ predicted ≠ []
outputRange := fun _ accuracy => accuracy ∈ Set.Icc 0 1
```

`#print_ranges` が出す行（実際の出力）。

```
SPECIFICATION_RANGES <合言葉> Specifications.metricSpec {"input":[{"arguments":["predicted","actual"],"text":"predicted.length = actual.length"},{"arguments":["predicted"],"bounds":[{"bound":"1","kind":"min_length"}],"text":"predicted ≠ []"}],"output":[{"arguments":["result"],"bounds":[{"bound":"0","kind":"ge"},{"bound":"1","kind":"le"}],"text":"result ∈ Set.Icc 0 1"}]}
```

`pass` になる関数。

```python
from typing import Annotated

from pydantic import Field, validate_call


@validate_call(validate_return=True)
def compute_accuracy(predicted: Annotated[list[int], Field(min_length=1)], actual: list[int]) -> Annotated[float, Field(ge=0, le=1)]:
    ...
```

```json
{"verdict": "pass", "reason": "", "notChecked": ["predicted.length = actual.length（引数どうしの関係）"]}
```

`fail` になる書き方と、理由。

| 書き方 | `reason` |
|---|---|
| 返り値を `Field(ge=0)` にする | `返り値: 仕様は ge=0, le=1、コードは ge=0` |
| `predicted` を `list[int]` にする | `predicted: 仕様は min_length=1、コードは なし` |
| `Field(min_length=1, max_length=5)` にする | `predicted: 比べない Field の欄 max_length=5` |
| `@validate_call` にする（`validate_return` が無い） | `@validate_call(validate_return=True) が付いていない` |

カスタムバリデータが要る条件だけの仕様（論文 4 の `preprocessSpec`）では、`@validate_call(validate_return=True)` が付いていれば `pass` になり、条件はすべて `notChecked` に並ぶ。

```json
{"verdict": "pass", "reason": "", "notChecked": [
  "∃ count, images.shape = [count, 28, 28]（カスタムバリデータが要る）",
  "∃ count, result.shape = [count, 784]（カスタムバリデータが要る）",
  "∀ value ∈ result.values, 0 ≤ value ∧ value ≤ 1（カスタムバリデータが要る）"]}
```

## 見つけられないもの

- カスタムバリデータが要る条件は、見ない。`notChecked` に並べる。たとえば、配列の形（`∃ count, images.shape = [count, 28, 28]`）、配列の要素（`∀ value ∈ features.values, 0 ≤ value ∧ value ≤ 1`）、自前の述語（`DatasetRange …`）、`let` を使う条件、`0 < items.length`。
- 引数どうしの関係（`predicted.length = actual.length`）は、引数ごとの `Annotated` では書けないので、見ない。`notChecked` に並べる。
- 構成で決まる境界（`x ≤ c.maximum`）は、数でないので、見ない。`notChecked` に並べる。
- コードの `Field` 以外の付け足し（`AfterValidator`、`annotated_types.Ge` など）は、見ない。コードの範囲を狭めていても、気づかない。`annotated_types.Ge(1)` だけで書くと、仕様の `ge=1` が、コードに無いとして `fail` になる。
- 見るのは、宣言した 1 つの関数（ファイルの一番上の段の定義）だけ。
- 付いているかだけを見る。実行のときに、本当に範囲が確かめられたか（`validate_call` を迂回する呼び出しが無いか）は、見ない。

## Lean の側の結果の型

研究の `claims.json` の preamble に、次の構造を置く。claim は、`verdict = "pass"` を言う。

```lean
structure RangeCheck where
  verdict : String
  reason : String
  notChecked : List String
  deriving DecidableEq
```

## テスト

`tests/test_value_range.py`（Lean は呼ばない。範囲の行は、論文 4 の `metricSpec` と、試しの仕様から、`#print_ranges` が出したもの）。

- 合言葉の付いた行だけを読む。Lean が読めなかった仕様は、理由を読む。
- 同じ範囲は `pass`。引数どうしの関係は、`notChecked` に出る。
- `@validate_call(validate_return=True)` が無いと、`fail`（`validate_return` が無い、`False` も）。
- import の別名と、引用符で書いた注釈を読む。
- 境界が違う、足りない、余計にあると、`fail`。
- 比べない欄、数の字面でない値は、`fail`。
- `Field` の外の付け足しと、`description` は、見ない。
- 数は、分数で、ちょうど比べる（`1 / 2` と `0.5`）。
- カスタムバリデータが要る条件と、数でない境界は、`notChecked` に出る。
- 関数が無い、引数が無い、Lean が読めないと、`fail`。
- 型の検証は、`Annotated[T, …]` の `T` を読む。

`#print_ranges` は、論文 4（MNIST）と論文 5（SciGym）の仕様と、試しの仕様（各形、構成で決まる境界、引数の数が合わない場合）に、手元の Lean で通して確かめた。
