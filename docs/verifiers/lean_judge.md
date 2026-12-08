# Lean の検証器

役目: 宣言の値と、検証される値を、Lean で比べ、claim ごとに判定を出す。

元のコード: `verifiers/lean_judge.py`、`__main__.py` の `verify`。

## 入力

- 宣言（`formal/claims.json`）。欄は [../declaration.md](../declaration.md)。
- 各検証器の問い合わせ（[../README.md](../README.md) の「検証器と問い合わせ」）。

## 仕組み（verify <mode> <主張の番号>）

対象は、その主張と、その下の主張（その主張から、前提をたどって着くもの）。ほかの主張の、前の値（`verified`）と結果（`result`）は、そのまま残す。
メインの主張と、論文の主張のように、検証する時が違う主張を、同じ宣言のファイルに置くために、対象を分ける。

1. 宣言を読み、`Spec.lean` を書く。
2. 対象の主張が使う変数ごとに、`verifier` と `query` の問い合わせを呼び（`args` を渡す）、値を取る。
   - 取れなかった変数は、理由を残す。
   - 取れた値は、宣言のファイルの `variables.<名前>.verified` に書く（`value`、`mode`、`verify_run` = `GITHUB_RUN_ID`）。
3. `Values.lean` を書き（取れた値ごとに `def <名前> : <型> := <値>`）、`lake build Spec Values` でビルドする。
4. 値の揃った claim ごとに、定理の候補を書き（`Candidates.lean`）、`lake env lean` で 1 回通す。

| `kind` | 書く定理 |
|---|---|
| 空（値を比べる行） | `<id>_holds : 命題 := by decide +kernel` と、`<id>_fails : ¬ 命題 := by decide +kernel` |
| `derived` | 真は、前提の証明を並べる（`comparison` があれば、最後に `decide`）。偽は、どれか 1 つの前提の `_fails`（証明が通ったものだけを使う）か、比較の否定 |
| `axiom` | `axiom <id>_axiom : 命題`。検証される値に対してだけ宣言する |
| `llm` | 値を比べる行と同じ。ただし、LLM の判定が `inconclusive` なら、どちらの定理も書かない |

   - 命題の引数には、`declared` は宣言の値、`received` は前の工程で検証される値の名前、ほかは変数の名前を入れる。
5. 定理ごとの `#print axioms` を読む。次の定理は、通ったことにしない。
   - `sorryAx` に頼る定理（証明が通らなかった）。
   - 許す公理（`axioms` の欄と、宣言した `<id>_axiom`）以外に頼る定理。
6. 判定する。

| `status` | 条件 |
|---|---|
| `unverified` | claim が使う変数の値が、取れなかった（理由付き） |
| `axiom`、`unverifiable` | 公理に置いた行。`axiom_kind` が `unverifiable` なら `unverifiable` |
| `verified`（真） | `_holds` が通った。頼った公理（標準のもの以外）を残す |
| `verified`（偽） | `_fails` が通った |
| `judged` | `llm` の行が `verified` になったもの。機械的検証とは別の枠 |
| `inconclusive` | どちらも通らなかった。理由は、成り立たなかった前提。前提がすべて成り立つなら、真の定理と偽の定理が通らなかった理由（Lean のエラーの文、宣言されていない公理、Lean の出力に定理が無い） |

   - `llm` の行で、LLM の判定が `same` 以外なら、LLM の理由を残す。
   - `judged` の行に頼る行には、`reliesOnLlmJudgement`（頼った `llm` の行）を付ける。前提をたどって伝える。
7. 結果を `claims[].result` に書く。判定の付いた定理を `Theorems.lean` に書き、メインの claim に `main_claim` の名前を付ける。
8. 終了コード: 未検証の claim か、公理を宣言できなかった公理の行があれば、1。真、偽、`inconclusive` は研究の結果なので、0。

## 出力

- `formal/claims.json` の `variables.<名前>.verified` と `claims[].result`。
- `formal/lean/Values.lean`、`formal/lean/Theorems.lean`。

## 見つけられないもの

- 判定は、命題と値が正しく書かれていることに頼る。命題が、言いたいことを言っているか（形式化の忠実性）は、見ない。
- `decide +kernel` で決められない命題（大きな数の並び、実数）は、どちらの定理も通らず、`inconclusive` になる。行の数が多い比較は、検証器の側で数えてから、数だけを渡す。
- 公理に置いた行は、中身を確かめない（検証される値に対して、宣言するだけ）。

## テスト

- `tests/test_lean_judge.py`（Lean の出力は作り物）。
  - LLM の判定の行が別の枠になり、頼る行に印が付く。
  - `different` は偽になり、LLM の理由が残る。
  - `inconclusive` の行は定理を書かず、それに頼る行が `inconclusive` になる。
- Lean を動かす部分は、CI では動かさない（Lean を入れていない）。実験リポジトリの検証の workflow で動く。
