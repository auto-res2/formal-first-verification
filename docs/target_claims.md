# ターゲット主張

役目: スキーマにある検証済みの値と、検証済みの主張に頼って言う主張（ターゲット主張）を、Lean に判定させる。論文は、ターゲット主張から組む。論文の文の条件は、ターゲット主張の式の中にある。論文全体の条件は、PDF のビルドの後に、別に判定する。

元のコード: `verifiers/target_claims.py`、`__main__.py` の `verify_target_claims`、`target_paper`、`verify_target_paper`。

## 入力

- ターゲット主張のファイル（`formal/target_claims.json`）。宣言のファイル（`formal/claims.json`）とは別に置く。宣言のファイルに足すと、宣言のチェックサムが変わり、宣言を実験の後に変えたことになる（[verifiers/github.md](verifiers/github.md)）。
- 宣言のファイル（検証の結果が入ったもの）。値（`variables.<名前>.verified`）と、判定（`claims[].result`）を読む。

一番上の欄。

| 欄 | 書く人 | 中身 |
|---|---|---|
| `target_claims` | agent と検証機構 | ターゲット主張の並び |
| `paper` | agent | 論文の並び。`title`（題）、`abstract`（要旨に置くターゲット主張の番号の並び。本文と重なってよい）、`sections`（節ごとの `heading` と、ターゲット主張の番号の並び `targets`）、`references`（参考文献の LaTeX の並び。値は `\schema{…}` で埋め込む） |
| `sentence_check_model` | agent | 文の照合に使う LLM の名前（LLM as a judge と同じ書き方） |
| `sentence_check` | 検証機構 | 文の照合の、LLM の名前、指示の文のハッシュ値、返答そのもの（組ごと） |

ターゲット主張ごとの欄。

| 欄 | 書く人 | 中身 |
|---|---|---|
| `id` | agent | 番号。スキーマの主張の番号と重ならないもの |
| `premises` | agent | 頼る主張の番号（スキーマの主張） |
| `content_proposition` | agent | 内容の式（Lean）。スキーマの変数の名前と、宣言の値（`C14.value` など）で書く |
| `negates` | agent | 否定するターゲット主張の番号。内容の式は、その内容の式の否定。頼る主張は、同じもの |
| `unverifiable` | agent | 検証不能のターゲット主張の、理由。Lean の式を持たない |
| `explanation` | agent | 式が言うことを、自然言語で言い直したもの。式が言わないことは書かない |
| `sentence` | agent | 論文の文（LaTeX。値は `\schema{…}` で埋め込む）。頼る主張は、文には書かない（証明のツリーに出る） |
| `covers` | 検証機構 | 宣言した主張ごとのターゲット主張の、覆う主張の番号 |
| `proposition` | 検証機構 | 命題の全体（Lean）。文の条件を足したら、足した後のもの |
| `content_result` | 検証機構 | 1 段目（内容の式）の判定。欄は、スキーマの主張の `result` と同じ（[verifiers/lean_judge.md](verifiers/lean_judge.md)） |
| `sentence_check` | 検証機構 | 文の照合の判定（`verdict` は same、different、inconclusive）と理由 |
| `sentence_condition` | 検証機構 | 文の条件の値（`writtenNumbers`、`propositionNumbers`、`fidelity`） |
| `result` | 検証機構 | 2 段目（文の条件を足した式）の判定。文の条件を足さなかったものは、1 段目と同じ |

## 宣言した主張ごとのターゲット主張

宣言した主張（`C01`、`C02`、…）は、すべて論文に書く。そのために、主張ごとに、ターゲット主張（番号は `T` と主張の番号、`covers` に主張の番号）を、検証機構が、スキーマの判定から作る。agent は、文（`sentence`）だけを書く。作るたびに、検証機構の欄（`covers`、`premises`、`content_proposition`、`unverifiable`、`explanation`）は作り直し、agent の書いた欄は残す。

| 主張の判定 | ターゲット主張 |
|---|---|
| 真 | その主張に頼る（`premises: [Ck]`）。内容の式は無い |
| 偽 | 偽の工程（導く主張）を、前提をたどって下り、偽の行の否定を「かつ」でつなぐ（偽の前提の無い工程は、最後の値の比較の否定）。頼るのは、主張の、真の工程と、たどった所の、真の「artifact への記録条件」と「artifact からの読み取り条件」の行 |
| ほか（値が取れない、検証不能、決められない） | 検証不能。理由は、判定と、値の取れない変数の名前 |

## 仕組み（verify_target_claims）

検証器には、問い合わせない。値は、スキーマにあるものだけを使う。

1. 宣言した主張ごとのターゲット主張を、作り直す。前の判定（`proposition`、`content_result`、`result`、`sentence_check`、`sentence_condition`）は、消す。
2. 1 段目。検証不能でないターゲット主張ごとに、命題を作る。頼る主張の「かつ」の最後に、内容の式が付く（スキーマの、導く主張と同じ形）。
   - 引数は、頼る主張が使う変数と、内容の式に出る変数。スキーマの変数の順に並べる。
   - `abbrev T01 (引数) : Prop := C02 引数 ∧ (内容の式)`
3. スキーマの主張の後ろに、ターゲット主張を足して、`Spec.lean` と `Values.lean` を書き、定理の候補を Lean に通す（[verifiers/lean_judge.md](verifiers/lean_judge.md) の 4〜6 と同じ）。判定を `content_result` に書く。
   - スキーマの主張の判定は、スキーマに書いてあるものを使わず、スキーマの値から出し直す。スキーマに書いてある判定と違えば、止める（何も書かない）。
4. 文の照合（形式化の忠実性検証）。`sentence_check_model` があれば、文のあるもののうち、1 段目で真のものと、検証不能のものを、まとめて LLM に見せ、ターゲット主張ごとに判定させる。
   - 1 段目で真のもの: 文が、式の言うことだけを言っているか。見せるもの: 共通の記号、式（内容の式。無ければ、頼る主張の命題と、その下の行の命題）、内容の式に出る変数の型・意味・値、参照する宣言、文（埋め込みを値にしたもの）。式の一部を言わないのは、よい。式に無いこと（事実、原因、比較、範囲、解釈）を言えば different。
   - 宣言した主張ごとの検証不能のもの（`covers` があるもの）: 1 段目で真のものと同じく、文が、覆う主張の式の言うことだけを言っているか。論文では赤になる。
   - ほかの検証不能のもの: 文が、検証の要る数・事実・比較・関係を言わず、記録と食い違わないか。見せるもの: 理由と文。
   - 問いが 40000 字までになるよう、ターゲット主張を組に分けて聞く（長い問いには、LLM が時間内に答えない）。
   - LLM の判定が取れなければ、1 段目の判定は書き、2 段目はしない。
5. 2 段目。照らした文ごとに、文の条件の値を作り、内容の式に足して、もう一度 Lean に通す。判定を `result` に書く。`Theorems.lean` を書く。

```lean
structure SentenceCheck where
  writtenNumbers : List String      -- 文に、埋め込み以外で書いた数
  propositionNumbers : List String  -- 内容の式に出る数
  fidelity : String                 -- 文の照合の判定

abbrev T01 (引数) (sentenceT01 : SentenceCheck) : Prop :=
  C02 引数 ∧
  ((内容の式) ∧ (∀ n ∈ sentenceT01.writtenNumbers, n ∈ sentenceT01.propositionNumbers) ∧ sentenceT01.fidelity = "same")
```

| ターゲット主張の `status` | 条件 |
|---|---|
| `verified`（`verdict` は真か偽） | 真は、頼る主張がすべて真（または公理）で、式が成り立つ。偽は、頼る主張のどれかが偽か、式が成り立たない |
| `unverified` | 頼る主張か、内容の式が使う変数の値が、スキーマに無い |
| `inconclusive` | 真の定理も、偽の定理も、通らなかった |

- 終了の状態は、`unverified` のターゲット主張があるか、文の照合が取れなかったとき 1。

## 出力

- `formal/target_claims.json`（検証機構の欄を書いたもの）。
- `formal/lean/` の `Spec.lean`、`Values.lean`、`Theorems.lean`。

## 論文（target_paper <論文のファイル> <開発用の版のファイル>）

ターゲット主張のファイルと、スキーマから、論文と、開発用の版の LaTeX を書く。値の埋め込みの定義は、開発用の版から `paper_values` で作る。

- 論文に出すもの: 2 段目で真のものの文と、検証不能のもので、照合が same で、埋め込み以外の数の無いものの文。偽のものは出さない。
- 論文: `paper` の並びの順に、出す文を置く。色も、判定も書かない。出す文の無い節は、見出しも置かない。要旨は `\maketitle` の前（jsaiac.sty が箱に組む）、参考文献は本文の後。題と参考文献は、ターゲット主張ではない（照らさない）。
- 開発用の版: 出す文に、通し番号を付ける。
  - 真の文は、番号から、付録の証明のツリーに飛ぶ。
  - 検証不能の文は、暗い赤にし、番号と理由を付ける。
  - 出さなかったターゲット主張は、付録の最後に、理由（1 段目の判定、文が無い、埋め込み以外の数、文の照合、並びに無い）と並べる。
- 証明のツリー: 根は内容の式。その下に文の条件、頼る主張を、前提をたどって、字下げして並べる。行ごとに、番号、判定、スキーマの説明の 1 行目。要旨と本文の両方に出る文は、ツリーを 1 つだけ置く。

## 論文全体の条件（verify_target_paper）

PDF のビルド（`build_target_paper.yml`）の後に動かす。ビルドの、成功した最新の run の artifact（`target-paper`）を、その run の commit のファイルと照らし、`TP01` を Lean に判定させる。許す公理は、スキーマの `axioms`（propext など）。git の履歴を読むので、checkout は履歴ごと取る。

```lean
structure TargetPaperCheck where
  sourceMatchesBuildCommit : Bool                 -- ビルドの論文は、その commit のファイルから組んだものと同じ
  schemaMatchesVerificationOutput : Bool          -- その commit のスキーマは、verify_claims.yml の、終わった最新の本番の run の出力と同じ
  targetClaimsMatchVerificationOutput : Bool      -- その commit のターゲット主張は、verify_target_claims.yml の最新の run の出力と同じ
  embeddedValueChecksums : List (String × String) -- ビルドの、埋め込みの値
  schemaValueChecksums : List (String × String)   -- その commit のスキーマから作り直した値
  linkChecksums : List (String × String)          -- ビルドの、埋め込みのリンク
  sourceLineChecksums : List (String × String)    -- スキーマの元の行の URL
  declaredClaims : List String                    -- 宣言した主張
  coveredClaims : List String                     -- 論文に出すターゲット主張が覆う主張
  judgedTargets : List String                     -- git の履歴で、一度でも判定が付いたターゲット主張
  currentTargets : List String                    -- 今のターゲット主張
  falseTargets : List String                      -- git の履歴で、一度でも内容（1 段目）が偽だったもの
  negatedTargets : List String                    -- 論文に出す文の内容の式が、その内容の式の否定 ¬ (…) であるもの
  mainRewriteCount : ℕ                            -- main の書き換え（force push）と削除の数。GitHub の操作の記録から取る

abbrev TP01 (targetPaperCheck : TargetPaperCheck) : Prop :=
  sourceMatchesBuildCommit = true ∧ schemaMatchesVerificationOutput = true ∧ targetClaimsMatchVerificationOutput = true ∧
  embeddedValueChecksums = schemaValueChecksums ∧ linkChecksums = sourceLineChecksums ∧
  (∀ c ∈ declaredClaims, c ∈ coveredClaims) ∧ (∀ t ∈ judgedTargets, t ∈ currentTargets) ∧ (∀ t ∈ falseTargets, t ∈ negatedTargets) ∧
  mainRewriteCount = 0
```

- 出力: `formal/target_paper_check.json`（照らした値、命題、判定）。終了の状態は、`TP01` が真でなければ 1。

## 見つけられないもの

- `explanation` が、式の言うことだけを言っているか（文の照合は、`sentence` だけを見る）。
- 文の照合は LLM の判定で、機械的検証ではない。
- ターゲット主張の内容の式を、判定の後に書き換えること。履歴で見るのは、番号が消えていないことと、一度偽になったものの否定が論文にあることだけ。
- main の履歴の書き換えは、GitHub の操作の記録で数える。GitHub がその記録を残さなくなれば、見つけられない。
- 宣言した主張と、一度偽になったもの以外の、言わなかったこと。

## テスト

`tests/test_target_claims.py`（Lean の出力と、LLM の返答は、作り物）。

- 命題が、頼る主張と、内容の式の「かつ」になり、引数が、それらの使う変数になる。2 段目は、文の条件が足される。否定のターゲット主張は、否定する主張の頼る主張と、内容の式の否定になる。
- スキーマに値の無い変数を使うターゲット主張は、`unverified` になる。
- 番号がスキーマの主張と重なるもの、頼る主張がスキーマに無いもの、頼る主張も内容の式も無いものは、止める。
- 宣言した主張ごとのターゲット主張が、判定（真、偽、値が取れない）から作られ、agent の書いた文は残る。
- 文の照合で、LLM に、式、値、宣言、埋め込みを値にした文と、検証不能のものの理由を見せ、ターゲット主張ごとの判定を読む。
- 論文には、真の文と、検証不能の文が出る。開発用の版では、真の文は証明のツリーに飛び、検証不能の文は赤で理由が付き、出さなかったものは理由と並ぶ。
- 論文全体の条件が、Lean の行になる。git の履歴から、判定の付いたものと、内容が偽だったものを読む。
