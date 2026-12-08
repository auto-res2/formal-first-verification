# 引用する研究との照合

役目: 引用する研究（形式化ファーストの研究のリポジトリ）のスキーマと実験コードを、宣言した commit で読み、この研究の宣言と実験コードを、宣言の番号ごとに比べる。

元のコード: `verifiers/cited.py`。

## 入力

- 引用する研究のリポジトリ。検証の workflow が、履歴ごと、`cited/<持ち主>/<名前>` に取り出しておく。
- この研究のリポジトリ。検証の workflow が、履歴ごと取り出しておく（実験コードを、宣言の commit で読むため）。
- 問い合わせの `args`（下の各節）。どの問い合わせも、`cited_repository`（`<持ち主>/<名前>`）と `cited_commit`（40 桁）を受ける。

読むのは、宣言した commit の中身だけ（`git show <commit>:<パス>`）。取り出した作業フォルダの中身は、読まない。

## cited_study_check

`args`: `value_variable`（引用する値の、スキーマの変数の名前）、`claim`（その値を持つ主張の番号）。

| 返す値 | 中身 |
|---|---|
| `source` | `github:<持ち主>/<名前>@<commit>`。持ち主と名前は、取り出したリポジトリの取得元（`origin` の URL）から読む |
| `checksum` | その commit のスキーマ（`formal/claims.json`）の SHA-256 |
| `valueVariable`、`claim` | 渡されたものを、そのまま返す（宣言と同じかは、Lean が比べる） |
| `value` | 変数 `value_variable` の、検証された値（有理数） |
| `meaning` | その変数の、意味の文 |
| `valueMode` | その値の元の run の mode（`full` か `sanity`） |
| `claimVerdict` | `claim` の判定（`真`、`偽`）。判定が無ければ、結果の種類（`unverified` など） |

## cited_declaration_check

`args`: `correspondence`（この研究の宣言の番号と、引用する研究の宣言の番号の組の並び）。

仕組み。

1. どちらのスキーマも、Lean の文を、名前の付いた定義（`def`、`structure`、`axiom`、`abbrev`、`opaque`、`inductive`）ごとに分ける。定義の前の説明（`/-- … -/`）は、その定義に付ける。
2. 宣言の番号ごとに、定義を集める。
   - その番号の宣言（`declarations` の `lean`）にある定義と、そこから名前でたどれる、`preamble` とほかの宣言の定義。
   - その番号の仕様 S（`specifications` の `lean`）にある定義と、そこから名前でたどれる、`specification_preamble` の定義。名前の頭に `Specifications.` を付ける。
3. 対応する番号どうしで、定義の名前ごとに、文を比べる。宣言の番号だけが違うもの（`C10.value` と `C09.value`）は、同じとみなす。

| 返す値 | 中身 |
|---|---|
| `correspondence` | 渡されたものを、そのまま返す（宣言と同じかは、Lean が比べる） |
| `differingItems` | 定義が 1 つでも違う番号と、対応が無い番号（この研究の番号） |
| `citedItemsWithoutCounterpart` | 引用する研究の番号のうち、対応が無いもの |
| `changedDefinitions` | 両方にあって、文が違う定義 |
| `addedDefinitions`、`removedDefinitions` | この研究にだけある定義、引用する研究にだけある定義 |
| `addedLines`、`removedLines` | `changedDefinitions` の、片方にだけある行（定義の名前、行）。文字列の中の改行（`\n`）と引用符（`\"`）は、そのままの字に直してから、行で比べる |

## cited_code_check

`args`: `correspondence`。

仕組み。

1. どちらも、宣言の commit（`L01.value`）の、実験コードの置き場（`formal/execution.json` の `code_paths`）のファイルを読む。
2. 同じパスのファイルを、行で比べる（`difflib`）。片方にだけあるファイルは、そのまま違いにする。
3. 違う行を、宣言の番号に割り当てる。割り当てるのは、次の行。実行せずに、構文木で見る。
   - 工程の関数（仕様 S の振る舞いが指す関数）の定義。その仕様の番号。
   - 工程の関数だけを呼ぶ文。呼ぶ関数の仕様の番号。
   - 一番上の段の、定数の代入のうち、その定数を読む行が、すべて、上の 2 つに割り当たっているもの。読む行の番号。
4. 引用する研究の側の行は、引用する研究の番号に割り当ててから、`correspondence` で、この研究の番号に直す。
5. どの番号にも割り当たらない行は、場所（`<ファイル>:<行>`）のまま返す。

| 返す値 | 中身 |
|---|---|
| `correspondence` | 渡されたものを、そのまま返す |
| `comparedFileCount` | 比べたファイルの数（片方にだけあるものも数える） |
| `differingItems` | 違う行が割り当たる、この研究の宣言の番号。割り当たらない行は、場所のまま入る |

## 見つけられないもの

- 主張（`claims`）の命題と、変数の取り方（`variables`）は、比べない。比べるのは、宣言（値の定義）、仕様 S、そこから名前でたどれる定義だけ。
- 定義から定義へは、名前の字面でたどる。説明の文の中に、たまたま同じ名前の語があると、たどらなくてよい定義も集める（違いは、増える側に倒れる）。
- 宣言の説明の文（`explanation`）は、比べない。
- 実験コードの置き場の外のファイル（依存の固定のファイル、実行の設定）は、比べない。依存と実行の値は、宣言（値の定義）の側で比べる。
- 工程の関数は、名前だけで見分ける（ファイルは見ない）。同じ名前の関数が、別のファイルにあると、同じ工程として扱う。
- 行の割り当ては、文の単位。工程の関数を呼ぶ文に、別の計算が混ざっていても（引数の中の式など）、その工程の違いとして数える。
- 違う行が、意味として何を変えたかは、見ない。

## テスト

`tests/test_cited.py`（引用する研究と、この研究は、手元に作った git のリポジトリ）。

- `test_the_cited_study_is_read_at_the_declared_commit`: 取得元、チェックサム、値、判定。
- `test_lean_text_is_split_into_named_definitions`: 定義ごとの分け方。
- `test_declarations_differ_only_in_the_changed_item`、`test_an_item_without_a_counterpart_differs`: 宣言の比べ方。
- `test_lines_are_assigned_to_the_steps_they_belong_to`: 行の割り当て。
- `test_code_differs_only_in_the_changed_item`、`test_a_changed_call_of_another_step_is_assigned_to_that_step`、`test_a_changed_line_outside_the_steps_is_reported_by_its_place`: 実験コードの比べ方。
