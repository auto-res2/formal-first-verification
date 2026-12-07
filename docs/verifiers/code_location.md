# コードの場所の検査

役目: 仕様 S の振る舞いが指すファイルと関数が、宣言した commit にあるかを見る。

元のコード: `verifiers/code_location.py`、`verifiers/specification.py` の `behaviors`、`schema/specification_check.lean` の `#print_behavior`、`verifiers/code_reading.py`。

## 入力

- 問い合わせ `code_location_check`（`args`: `specification_name`）。
- 実験コードの場所: 仕様の `behavior`（`file`、`function`）。読み方は、型の検証と同じ（[types.md](types.md)）。
- 実験コードは、宣言の commit（`L01.value`）のものを、GitHub から読む。commit が実験コードの commit と同じかは、別の行が見る。

## 仕組み

1. 仕様の `behavior` を、Lean から読む。
2. `file` を、宣言の commit から読む。
3. 実行せずに構文木にし、ファイルの一番上の段に、`function` の名前の関数があるかを見る。

## 出力

`Bool`。次のどれかなら `false`。

| 場合 | 例 |
|---|---|
| 振る舞いを、Lean で読めない | `file := "src/" ++ "x.py"`（文字の字面でない） |
| ファイルが、宣言の commit に無い | GitHub が 404 を返す |
| ファイルを、Python として読めない | 構文のエラー |
| 関数が、ファイルの一番上の段に無い | クラスの中のメソッド、名前の違い、同じ名前のクラス |

GitHub に届かないとき（通信、権限）は、`false` にせず、値を取れないままにする（その値を使う claim は、未検証になる）。

## 見つけられないもの

- 関数があるかだけを見る。中身が、仕様 S のとおりかは、見ない（型、値の範囲、構成、振る舞いの検証と、LLM as a judge が見る）。
- 実験が、実際にその関数を呼んだかは、見ない（OS の観測の、関数の呼び出しの記録が見る）。
- ファイルが無いとき、ほかの実験コードを読む検証器は、値を取れない。この検査が `false` になるので、訳は分かる。

## テスト

- `tests/test_code_location.py`（Lean と GitHub は呼ばない）。
  - ファイルの一番上の段に関数があれば、`true`。
  - クラスの中にしか無い、ファイルが無い、Python として読めない、振る舞いを Lean で読めない、は `false`。
  - GitHub に届かないときは、値を返さない。
- 404 の返事の文字は、実物で確かめた（無いファイル、無い commit）。
