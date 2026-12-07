# 型の検証（入出力）

役目: 仕様 S の入力と出力の型と、実験コードの関数の型注釈が、型の対応表で対応するかを見る。判定は、`pass` か `fail`。

元のコード: `verifiers/types.py`、`verifiers/specification.py` の `interfaces` と `behaviors`、`schema/specification_check.lean` の `#print_interface` と `#print_behavior`。

## 入力

- 問い合わせ `type_check`（`args`: `specification_name`）。
- 実験コードの場所: 仕様の `behavior`（`file` = 実験コードのファイル、`function` = 関数の名前）。
  - `Specifications.lean` に `#print_behavior` を付けて Lean に通し、文字の字面を出させる（`verifiers/specification.py` の `behaviors`）。
  - 字面でない書き方（`"src/" ++ "x.py"` など）は、読まない。値が取れず、その値を使う claim は、未検証になる。
- 宣言の `specifications[].inputs`: 仕様の入力に当たる引数の名前を、順に並べたもの。設定値の引数は、入れない。
- 実験コードは、宣言の commit（`L01.value`）のものを、GitHub から読む。ファイルが無いときも、値が取れない（ファイルと関数があるかは、コードの場所の検査が見る。[code_location.md](code_location.md)）。

## 仕組み

1. 仕様の型を取る。`Specifications.lean` に `#print_interface` を付けて Lean に通し、仕様ごとの `Input` と `Output` を、別名をほどいた形（JSON）で出させる。
2. 注釈を読む。実験コードを、実行せずに構文木にし、関数の引数と返り値の注釈を読む。
   - import の別名をほどく（`np` → `numpy`）。
   - ファイルの一番上の段の型の別名（`X = 注釈`、`X: TypeAlias = 注釈`、`type X = 注釈`）は、中身に置き換える。
   - 引用符で書いた注釈は、中身を読む。
   - `Annotated[T, …]` は、`T` を読む。範囲（`Field` など）は、値の範囲の検証が見る（[value_range.md](value_range.md)）。
   - `Optional[X]`、`Union[...]`、`X | Y` は、まとめて Union にする。
   - `typing.List` などの古い名前は、`list` などに直す。
   - 例（実際に読んだ結果）。

     ```python
     import numpy as np
     from typing import Annotated
     from jaxtyping import Float32, UInt8
     from pydantic import Field

     Images = UInt8[np.ndarray, "n 28 28"]

     def preprocess_images(images: Images, divisor: Annotated[int, Field(ge=1)]) -> Float32[np.ndarray, "n 784"]:
         ...
     ```

     | 注釈 | 読んだ形 |
     |---|---|
     | `images: Images` | `jaxtyping.UInt8[numpy.ndarray, "n 28 28"]`（別名 `Images` を中身に置き換え、`np` を `numpy` にほどく） |
     | `divisor: Annotated[int, Field(ge=1)]` | `int` |
     | 返り値 | `jaxtyping.Float32[numpy.ndarray, "n 784"]` |
3. 仕様の入力（右に入れ子の組 `A × B × C`）を、`inputs` の数に分ける。分けられなければ `fail`。入力の引数が無いときは、仕様の入力が `PUnit` なら `pass`。
4. 型の対応表の「選んだ型」で、突き合わせる。

| 仕様（Lean） | 注釈（Python） |
|---|---|
| `Bool` | `bool` |
| `Nat`、`Int`、`Fin` | `int` |
| `Rat` | `fractions.Fraction` |
| `Float` | `float` |
| `String` | `str` |
| `ByteArray` | `bytes` |
| `PUnit` | `None` |
| `Empty` | `typing.Never`、`typing.NoReturn` |
| `Specifications.Model` | `torch.nn.Sequential` |
| `Library.torch.Generator`、`Library.numpy.random.Generator` | `torch.Generator`、`numpy.random.Generator` |
| `NdArray E`、`Tensor E`、`ArrayData E` | jaxtyping の `E[入れ物, "形"]`（入れ物は `numpy.ndarray`、`torch.Tensor`、`typing.Any`）。`NdArray` は、`numpy.typing.NDArray[numpy.<要素の型>]` も |
| `List A` | `list[A]`、`tuple[A, ...]` |
| `A × B` | `tuple[A, B]`（数が合うこと） |
| `Option A` | `A \| None` |
| `Sum A B` | `A \| B` |
| `Finset A` | `set[A]`、`frozenset[A]` |
| `A → B` | `Callable[[A], B]` |
| 仕様で定義した型（structure、列挙） | 同じファイルで定義した、同じ名前の class |

   - 配列の要素の型は、`Bool`、`Float32`、`Float`（jaxtyping の `Float64`）、`Int8`〜`Int64`、`UInt8`〜`UInt64`。
5. 1 つでも `fail` なら `fail`。理由は、`fail` の部分を、すべて並べる。

## 出力

`{verdict, reason}`。`verdict` は `pass` か `fail`。`reason` は、`fail` のときの理由。

例: 仕様 `preprocessSpec`（入力 `NdArray UInt8`、出力 `NdArray Float32`）と、宣言の `inputs` が `["images"]` のとき（`divisor` は設定値の引数なので、入れない）。

| 関数 | 結果 |
|---|---|
| 「仕組み」の例の `preprocess_images` | `{"verdict": "pass", "reason": ""}` |
| `images: torch.Tensor` にしたもの | `{"verdict": "fail", "reason": "images: 仕様は NdArray UInt8、注釈は torch.Tensor（表で選んだ型ではない）"}` |

## 見つけられないもの

- 表と検証器の外に出るものは、すべて `fail` になる。注釈が無い、`Any`、表に無い型、要素の型が決まらない注釈、検証器が読めない仕様の型（依存する関数の型など）。
- 配列の形（`"n 784"`）は、比べない。入れ物と、要素の型だけ。
- 仕様で定義した型は、名前だけを比べる。欄は、見ない。
- 注釈だけを見る。実行のときに、注釈どおりの値が来るかは、見ない。
- 見るのは、宣言した 1 つの関数（ファイルの一番上の段の定義）だけ。メソッドと、入れ子の関数は、見ない。
- 型の別名は、同じファイルの一番上の段のものだけをほどく。別のファイルから import した別名は、ほどけず、表の外として `fail` になる。

## テスト

`tests/test_types.py`（Lean は呼ばない。仕様の型は、MNIST の仕様 S から Lean が出したもの）。

- 合言葉の付いた行だけを読む。
- 選んだ型の注釈は、`pass`。
- 仕様で定義した型は、同じ名前の class が要る。
- 選んだ型でない注釈は、`fail`。
- 表の外のものは、すべて `fail`。
- `fail` の部分が、すべて理由に出る。
- 型の別名は、中身で比べる。
- 仕様の入力が、宣言した引数の数に分かれないと、`fail`。
- 選んだ型の、ほかの書き方（`int | None`・`Optional[int]`・`None | int`、`NDArray[numpy.float32]`、`Callable[[int], bool]`、`tuple[int, list[str]]`）。
- 理由に、型が読める形で出る。
