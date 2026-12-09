# ターゲット主張

役目: スキーマにある検証済みの値と、検証済みの主張に頼って言う主張（ターゲット主張）を、Lean に判定させる。論文の文は、ターゲット主張から書く。

元のコード: `verifiers/target_claims.py`、`__main__.py` の `verify_target_claims`。

## 入力

- ターゲット主張のファイル（`formal/target_claims.json`）。宣言のファイル（`formal/claims.json`）とは別に置く。宣言のファイルに足すと、宣言のチェックサムが変わり、宣言を実験の後に変えたことになる（[verifiers/github.md](verifiers/github.md)）。
- 宣言のファイル（検証の結果が入ったもの）。値（`variables.<名前>.verified`）と、判定（`claims[].result`）を読む。

一番上の欄は `target_claims`（ターゲット主張の並び）。ターゲット主張ごとの欄。

| 欄 | 書く人 | 中身 |
|---|---|---|
| `id` | agent | 番号。スキーマの主張の番号と重ならないもの |
| `premises` | agent | 頼る主張の番号（スキーマの主張） |
| `content_proposition` | agent | 内容の式（Lean）。スキーマの変数の名前と、宣言の値（`C14.value` など）で書く |
| `explanation` | agent | 式が言うことを、自然言語で言い直したもの。式が言わないことは書かない |
| `proposition` | 検証機構 | 命題の全体（Lean） |
| `result` | 検証機構 | 判定。欄は、スキーマの主張の `result` と同じ（[verifiers/lean_judge.md](verifiers/lean_judge.md)） |

## 仕組み（verify_target_claims）

検証器には、問い合わせない。値は、スキーマにあるものだけを使う。

1. ターゲット主張ごとに、命題を作る。頼る主張の「かつ」の最後に、内容の式が付く（スキーマの、導く主張と同じ形）。
   - 引数は、頼る主張が使う変数と、内容の式に出る変数。スキーマの変数の順に並べる。
   - `abbrev T01 (引数) : Prop := C02 引数 ∧ (内容の式)`
2. スキーマの主張の後ろに、ターゲット主張を足して、`Spec.lean` を書く。スキーマの値から `Values.lean` を書く。
3. スキーマの主張と、ターゲット主張の、定理の候補を、Lean に通す（[verifiers/lean_judge.md](verifiers/lean_judge.md) の 4〜6 と同じ）。
   - スキーマの主張の判定は、スキーマに書いてあるものを使わず、スキーマの値から出し直す。
   - 出し直した判定が、スキーマに書いてある判定と違えば、止める（何も書かない）。
4. ターゲット主張ごとに、命題と判定を、ターゲット主張のファイルに書く。`Theorems.lean` を書く。

| ターゲット主張の `status` | 条件 |
|---|---|
| `verified`（`verdict` は真か偽） | 真は、頼る主張がすべて真（または公理）で、内容の式が成り立つ。偽は、頼る主張のどれかが偽か、内容の式が成り立たない |
| `unverified` | 頼る主張か、内容の式が使う変数の値が、スキーマに無い |
| `inconclusive` | 真の定理も、偽の定理も、通らなかった |

- 終了の状態は、`unverified` のターゲット主張があれば 1。

## 出力

- `formal/target_claims.json`（`proposition` と `result` を書き足したもの）。
- `formal/lean/` の `Spec.lean`、`Values.lean`、`Theorems.lean`。

## 見つけられないもの

- スキーマの値が、検証の workflow の出力のままか。この命令は、値と判定の食い違いだけを見る。値と判定を、合うように両方書き換えたものは、見つけない。
- `explanation` が、式の言うことだけを言っているか。
- 言わなかったこと。偽の主張に当たるターゲット主張を、書かずにおくことは、止めない。

## 論文

論文の文は、`\target{<番号>}{<文>}` で、ターゲット主張に当てる。開発用の版で、ターゲット主張が真の文は黒、ほかの文は赤になる（[verifiers/paper.md](verifiers/paper.md)）。

## テスト

`tests/test_target_claims.py`（Lean の出力は、作り物）。

- 命題が、頼る主張と、内容の式の「かつ」になり、引数が、それらの使う変数になる。
- スキーマに値の無い変数を使うターゲット主張は、`unverified` になる。
- 番号がスキーマの主張と重なるもの、頼る主張がスキーマに無いもの、頼る主張も内容の式も無いものは、止める。
