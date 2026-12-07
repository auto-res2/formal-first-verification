# 仕様 S の検査

役目: 対象 X の仕様 S が、テンプレートの欄を、すべて定義しているかを見る。

元のコード: `verifiers/specification.py`、`schema/specification_check.lean`（`#check_specification`）、`schema/specification_template.lean`。

## 入力

- 問い合わせ `specification_check`（`args`: `name` = 仕様の名前）。
- 宣言の `specifications`（`lean`）と `specification_preamble`。
- artifact の `library_names.json`（`run` が、実験の環境で調べたもの。[../observation/run.md](../observation/run.md)）。

## 仕組み

1. `Specifications.lean` を書き、仕様ごとに `#check_specification "<合言葉>" Specifications.<name>` を後ろに付けて、`lake env lean` で通す。
   - 合言葉は、毎回、16 バイトの乱数で決める。仕様の中の文字が、検査の行のふりをしないため。
   - 終わったら、検査の命令を除いて、書き直す。
2. 検査 1: 名前が、テンプレートの型（`Specification`）の定義として通っている。エラーのある定義は、Lean が穴（`sorry`）で埋めて残すので、`sorryAx` に頼る仕様は、通っていないとする。
3. 検査 2: 仕様が頼る公理のうち、Lean の標準の 3 つと、`Specifications.Library.` の下のもの以外を、並べる。
4. 検査 3: `Library.` の下の名前のうち、`library_names.json` で見つからなかったものを、並べる。

## 出力

| 欄 | 中身 |
|---|---|
| `built` | 検査 1 |
| `declarationsOutsideLibrary` | 検査 2 |
| `namesMissingFromLibrary` | 検査 3 |

真偽は、宣言の命題で、Lean が判定する。

## 見つけられないもの

- 欄が埋まっているかだけを見る。中身が意図どおりか（構成が足りているか、範囲が正しいか）は、見ない。
- `Library.` の下の名前は、実在するかだけを見る。使い方（引数の型、意味）は、見ない。
- 振る舞いは、`file` と `function` が文字であることだけを見る。そのファイルと関数が、宣言の commit にあるかは、コードの場所の検査が見る（[code_location.md](code_location.md)）。

## テスト

- `tests/test_specification.py`: 合言葉の付いた行だけを読む（検査の行と、振る舞いの行）。Lean が読めなかった振る舞いは、理由を読む。
- Lean を動かす部分は、CI では動かさない。実験リポジトリの検証の workflow で動く。
