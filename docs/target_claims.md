# ターゲット主張

役目: 宣言した主張（C）から作る主張（ターゲット主張）を、Lean に判定させる。C の無いターゲット主張は無い。命題は、頼る C の「かつ」。C が真でも、偽でも、判定が決まらなくても、ターゲット主張は成り立ち、文を持つ。C の判定は、本番の検証の判定（`Theorems.lean` の定理）を引いて組み、C を証明し直さない。論文は、ターゲット主張から組む。ターゲット主張 1 つに、文が 1 つ。論文の文の条件は、ターゲット主張の式の中にある。論文全体の条件は、PDF のビルドの後に、別に判定する。

元のコード: `verifiers/target_claims.py`、`__main__.py` の `verify_target_claims`、`target_paper`、`verify_target_paper`。

## 入力

- ターゲット主張のファイル（`formal/target_claims.json`）。宣言のファイル（`formal/claims.json`）とは別に置く。宣言のファイルに足すと、宣言のチェックサムが変わり、宣言を実験の後に変えたことになる（[verifiers/github.md](verifiers/github.md)）。
- 宣言のファイル（本番の検証の結果が入ったもの）。値（`variables.<名前>.verified`）と、判定（`claims[].result`）を読む。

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
| `premises` | agent | 頼る主張の番号の一覧。1 つ以上。agent が書けるのは、宣言した主張（`C` と数字）だけ |
| `sentence` | agent | 論文の文（LaTeX。値は `\schema{…}` で埋め込む）。命題から作る。1 段目が偽のものは、命題が成り立たなかったと言う。1 文（「。」が 1 つ）。頼る主張は、文には書かない（証明のツリーに出る） |
| `covers` | 検証機構 | 宣言した主張ごとのターゲット主張の、覆う主張の番号 |
| `content_proposition` | 検証機構 | 内容の式（Lean）。宣言した主張ごとのターゲット主張で、偽の行の否定と、値の比較の否定だけ |
| `explanation` | 検証機構 | 宣言した主張ごとのターゲット主張の、式が言うこと |
| `proposition` | 検証機構 | 命題の全体（Lean）。文の条件を足したら、足した後のもの |
| `content_result` | 検証機構 | 1 段目（命題）の判定。欄は、スキーマの主張の `result` と同じ（[verifiers/lean_judge.md](verifiers/lean_judge.md)） |
| `sentence_check` | 検証機構 | 文の照合の判定（`verdict` は same、different、inconclusive）と理由 |
| `sentence_condition` | 検証機構 | 文の条件の値（下の `SentenceCheck`）。1 段目が真でないものも、値だけを書く |
| `result` | 検証機構 | 2 段目（文の条件を足した式）の判定。文の条件を足さなかったもの（1 段目が真でないもの、文の無いもの）は、1 段目と同じ |

- agent の書いたターゲット主張に、`covers`、`content_proposition`、`predicted`、`negates`、`unverifiable` があるか、`premises` が無いか、`premises` に宣言した主張でない番号があれば、止める。T に C 以外の中身を入れさせず、宣言した主張を覆ったことにさせず、C の無い T（文だけのもの）を作らせない。

## 宣言した主張ごとのターゲット主張

宣言した主張（`C01`、`C02`、…）は、すべて論文に書く。そのために、主張ごとに、ターゲット主張（番号は `T` と主張の番号、`covers` に主張の番号）を、検証機構が、スキーマの判定から作る。agent は、文（`sentence`）だけを書く。作るたびに、検証機構の欄（`covers`、`premises`、`content_proposition`、`explanation`）は作り直し、agent の書いた欄は残す。

| 主張の判定 | ターゲット主張 |
|---|---|
| 真、値が取れない、検証不能、決められない | その主張に頼る（`premises: [Ck]`）。内容の式は無い。判定が決まらなければ、論文では赤の文 |
| 偽（工程の C） | 偽の工程（導く主張）を、前提をたどって下り、偽の行の否定を「かつ」でつなぐ（偽の前提の無い工程は、最後の値の比較の否定）。頼るのは、主張の、真の工程と、たどった所の、真の「artifact への記録条件」と「artifact からの読み取り条件」の行。偽の行も比較も見つからなければ、その主張に頼る（偽のターゲット主張） |
| 偽（メインの主張）で、前提の C がすべて真 | 同じ前提と、値の比較の否定（`¬ (比較)`） |
| 偽（メインの主張）で、前提に真でない C がある | その主張に頼る（偽のターゲット主張。文は、成り立たなかったと言う） |

## 仕組み（verify_target_claims）

検証器には、問い合わせない。値と判定は、スキーマにあるものだけを使う。

1. スキーマから、`Spec.lean`、`Values.lean`、`Theorems.lean`（判定の付いた定理。[verifiers/lean_judge.md](verifiers/lean_judge.md) の 7 と同じ）を書き、`lake build Spec Values Theorems` で組む。ターゲット主張は、`Spec.lean` に書かない。
2. 宣言した主張ごとのターゲット主張を、作り直す。前の判定（`proposition`、`content_result`、`result`、`sentence_check`、`sentence_condition`）は、消す。
3. 1 段目。ターゲット主張ごとに、命題を作る。頼る主張の「かつ」の最後に、内容の式が付く（スキーマの、導く主張と同じ形）。
   - 引数は、頼る主張が使う変数と、内容の式に出る変数。スキーマの変数の順に並べる。
   - `abbrev T01 (引数) : Prop := C04 引数 ∧ C05 引数`
4. 命題と、定理の候補を、`TargetCandidates.lean`（`Spec`、`Values`、`Theorems` を import する）に書き、`lake env lean` で 1 回通す。
   - 定理の候補は、スキーマの導く主張と同じ形（[verifiers/lean_judge.md](verifiers/lean_judge.md) の 4）。前提の証明は、`Theorems.lean` の C の定理を引く。C がすべて真なら真（`⟨C04_holds, C05_holds⟩`）、どれかの C が偽なら偽（その C の `_fails`）。どちらでもなければ、定理は通らず、判定は、値が取れないか、決められない。
   - 引く定理の公理も `#print axioms` で出させ、前提の判定（LLM as a judge に頼るか、成り立たなかった前提）を読む。C は証明し直さない。
   - 判定を `content_result` に書く。
5. 文の照合（形式化の忠実性検証）。`sentence_check_model` があれば、文のあるものを、まとめて LLM に見せ、ターゲット主張ごとに判定させる。
   - 1 段目が真のものと、判定が決まらないもの: 文が、式の言うことだけを言っているか。見せるもの: 共通の記号、式（内容の式。無ければ、頼る主張の命題と、その下の行の命題）、内容の式に出る変数と、文に埋め込んだ変数の型・意味・値、参照する宣言、文（埋め込みを値にしたもの）。式の一部を言わないのは、よい。式に無いこと（事実、原因、比較、範囲、解釈）を言えば different。
   - 1 段目が偽のもの: 文が、式が成り立たなかったことだけを言っているか（どこが偽か、原因、解釈を、否定の式が言う以上に言わないか）。見せるものは同じ。
   - 問いが 40000 字までになるよう、ターゲット主張を組に分けて聞く（長い問いには、LLM が時間内に答えない）。
   - LLM の判定が取れなければ、1 段目の判定は書き、2 段目はしない。
6. 2 段目。照らした文ごとに、文の条件の値を作る。1 段目が真でないもの（偽、決まらない）は、足しても式が真にならないので、値を `sentence_condition` に書くだけ。1 段目が真のものは、内容の式に足して、もう一度 4 と同じく Lean に通す。文の条件の型と値は、`TargetCandidates.lean` の、命題の前に置く。判定を `result` に書く。
7. `Targets.lean` に、命題と、通った定理を書く。

```lean
structure SentenceCheck where
  writtenNumbers : List String      -- 文に、埋め込み以外で書いた数
  propositionNumbers : List String  -- 内容の式に出る数
  embeddedValues : List String      -- 文に埋め込んだものの元の名前（値は変数の名前、宣言の値は宣言の番号、ほかは埋め込みの名前）
  targetValues : List String        -- 埋め込んでよい名前（下）
  sentenceCount : ℕ                 -- 文の数（「。」の数）
  fidelity : String                 -- 文の照合の判定

abbrev T01 (引数) (sentenceT01 : SentenceCheck) : Prop :=
  C04 引数 ∧ C05 引数 ∧
  ((∀ n ∈ sentenceT01.writtenNumbers, n ∈ sentenceT01.propositionNumbers) ∧
   (∀ v ∈ sentenceT01.embeddedValues, v ∈ sentenceT01.targetValues) ∧
   sentenceT01.sentenceCount = 1 ∧ sentenceT01.fidelity = "same")
```

- 埋め込んでよい名前（`targetValues`）: 頼る主張と、その下の行が使う変数と、行が受け取る宣言の番号。内容の式に出る変数と宣言の番号。判定や数の埋め込み（`verdict:`、`count:` など）は、どれにも入らない。
- 1 段目が真でないものは、同じ条件を Python で見る（論文に出すかを決めるだけで、判定ではない）。

| ターゲット主張の `status` | 条件 |
|---|---|
| `verified`（`verdict` は真か偽） | 真は、頼る主張がすべて真（または公理）で、式が成り立つ。偽は、頼る主張のどれかが偽か、式が成り立たない |
| `unverified` | 頼る主張か、内容の式が使う変数の値が、スキーマに無い（前提に、値の取れない C があるもの） |
| `inconclusive` | 真の定理も、偽の定理も、通らなかった（前提に、決められない C があるものなど） |

- 終了の状態は、文の照合が取れなかったとき 1。判定の付かないターゲット主張は、検証の失敗ではない（文を持ち、論文では赤）。

## 出力

- `formal/target_claims.json`（検証機構の欄を書いたもの）。
- `formal/lean/` の `Spec.lean`、`Values.lean`、`Theorems.lean`（スキーマから書いたもの）、`Targets.lean`（ターゲット主張の命題と、通った定理）。

## 論文（target_paper <論文のファイル> <開発用の版のファイル>）

ターゲット主張のファイルと、スキーマから、論文と、開発用の版の LaTeX を書く。値の埋め込みの定義は、開発用の版から `paper_values` で作る。

- 論文に出すもの: 文の条件（照合が same、埋め込み以外の数は内容の式の数だけ、埋め込みは頼る主張の値だけ、1 文）を満たすものの文。1 段目の判定（真、偽、決まらない）によらない。1 段目が真のものは、2 段目で真のとき。
- 論文: `paper` の並びの順に、出す文を置く。色も、判定も書かない。出す文の無い節は、見出しも置かない。要旨は `\maketitle` の前（jsaiac.sty が箱に組む）、参考文献は本文の後。題と参考文献は、ターゲット主張ではない（照らさない）。
- 開発用の版: 出す文に、通し番号を付ける。
  - どの文も、番号から、付録の証明のツリーに飛ぶ。
  - 判定の決まらない文は暗い赤、偽の文は暗い青にし、判定（と理由）を付ける。
  - 出さなかったターゲット主張は、付録の最後に、理由（1 段目の判定、文が無い、文の条件の値、文の照合、並びに無い）と並べる。
- 証明のツリー: 根は内容の式（無ければ、頼る主張が成り立つ、成り立たない、判定が決まらない）。その下に文の条件、頼る主張を、前提をたどって、字下げして並べる。行ごとに、番号、判定、スキーマの説明の 1 行目。要旨と本文の両方に出る文は、ツリーを 1 つだけ置く。

## 論文全体の条件（verify_target_paper <本番の検証の run のあるリポジトリ>）

PDF のビルド（`build_target_paper.yml`）の後に動かす。ビルドの、成功した最新の run の artifact（`target-paper`）を、その run の commit のファイルと照らし、`TP01` を Lean に判定させる。許す公理は、スキーマの `axioms`（propext など）。git の履歴を読むので、checkout は履歴ごと取る。

- 本番の検証の run は、引数のリポジトリのものを見る。ふつうは、この研究のリポジトリ。ほかの研究の本番の検証の出力から、ターゲット主張と論文を作り直すときは、その研究のリポジトリ。

```lean
structure TargetPaperCheck where
  sourceMatchesBuildCommit : Bool                 -- ビルドの論文は、その commit のファイルから組んだものと同じ
  schemaMatchesVerificationOutput : Bool          -- その commit のスキーマは、引数のリポジトリの verify_claims.yml の、終わった最新の本番の run の出力と同じ
  targetClaimsMatchVerificationOutput : Bool      -- その commit のターゲット主張は、verify_target_claims.yml の最新の run の出力と同じ
  embeddedValueChecksums : List (String × String) -- ビルドの、埋め込みの値
  schemaValueChecksums : List (String × String)   -- その commit のスキーマから作り直した値
  linkChecksums : List (String × String)          -- ビルドの、埋め込みのリンク
  sourceLineChecksums : List (String × String)    -- スキーマの元の行の URL
  declaredClaims : List String                    -- 宣言した主張
  coveredClaims : List String                     -- 論文に出すターゲット主張が覆う主張
  judgedTargets : List String                     -- git の履歴で、一度でも判定が付いたターゲット主張
  currentTargets : List String                    -- 今のターゲット主張
  tiedTargets : List String                       -- 宣言した主張に紐づくターゲット主張（頼る主張に C があるか、覆う主張がある）
  falseTargets : List String                      -- git の履歴で、内容の式を持ち、一度でも 1 段目が偽だったもの
  negatedTargets : List String                    -- 論文に出す文の内容の式が、その内容の式の否定 ¬ (…) であるもの
  mainRewriteCount : ℕ                            -- main の書き換え（force push）と削除の数。GitHub の操作の記録から取る

abbrev TP01 (targetPaperCheck : TargetPaperCheck) : Prop :=
  sourceMatchesBuildCommit = true ∧ schemaMatchesVerificationOutput = true ∧ targetClaimsMatchVerificationOutput = true ∧
  embeddedValueChecksums = schemaValueChecksums ∧ linkChecksums = sourceLineChecksums ∧
  (∀ c ∈ declaredClaims, c ∈ coveredClaims) ∧ (∀ t ∈ currentTargets, t ∈ tiedTargets) ∧
  (∀ t ∈ judgedTargets, t ∈ currentTargets) ∧ (∀ t ∈ falseTargets, t ∈ negatedTargets) ∧
  mainRewriteCount = 0
```

- C の一覧だけのターゲット主張の偽は、`falseTargets` に数えない。偽の C は、その C の、宣言した主張ごとのターゲット主張が言う。
- `Spec.lean`、`Values.lean`、`Theorems.lean` は、ターゲット主張の判定のたびに、スキーマから書き直す。スキーマが本番の検証の出力と同じことは、`schemaMatchesVerificationOutput` が確かめる。
- 出力: `formal/target_paper_check.json`（照らした値、命題、判定）。終了の状態は、`TP01` が真でなければ 1。

## 見つけられないもの

- 文が、数以外の言葉で、式の言うこと以上を言うこと。見るのは、文の照合（LLM の判定で、機械的検証ではない）だけ。
- `explanation` が、式の言うことだけを言っているか（文の照合は、`sentence` だけを見る）。
- 文の数は「。」の数で数える。「。」で終わらない文の区切りは、見ない。
- `Targets.lean` は、`TargetCandidates.lean` の、通った定理を写したもので、別に Lean に通さない。
- ターゲット主張の命題を、判定の後に書き換えること。履歴で見るのは、番号が消えていないことと、内容の式が一度偽になったものの否定が論文にあることだけ。
- main の履歴の書き換えは、GitHub の操作の記録で数える。GitHub がその記録を残さなくなれば、見つけられない。
- 宣言した主張と、一度偽になったもの以外の、言わなかったこと。

## テスト

`tests/test_target_claims.py`、`tests/test_lean_judge.py`、`tests/test_claims.py`（Lean の出力と、LLM の返答は、作り物）。

- 命題が、頼る主張と、内容の式の「かつ」になり、引数が、それらの使う変数になる。定理の候補は、ターゲット主張のものだけで、前提の定理は `Theorems.lean` から引く。2 段目は、文の条件が足され、文の条件の型と値は `Targets.lean` の側に置く。
- スキーマに値の無い変数を使うターゲット主張は、`unverified` になる。
- 番号がスキーマの主張と重なるもの、頼る主張がスキーマに無いもの、頼る主張も内容の式も無いものは、止める。agent の書いたものに、検証機構の欄（検証不能の印を含む）か、宣言した主張でない前提があるか、前提が無ければ、止める。
- 宣言した主張ごとのターゲット主張が、判定（真、偽、値が取れない）から作られ、agent の書いた文は残る。値の取れない工程も、その工程に頼る。メインの主張は、前提に真でない C があればその主張に頼り、前提がすべて真で偽なら比較の否定になる。
- 埋め込んでよい名前が、頼る主張の値と宣言の番号になる。文が 2 つなら、条件を満たさない。
- 文の照合で、LLM に、式、値、宣言、埋め込みを値にした文を見せ、ターゲット主張ごとの判定を読む。偽のものは否定として、判定の決まらないものは命題を直した文として照らす。
- 論文には、文の条件を満たす文が、判定によらず出る。開発用の版では、どの文も証明のツリーに飛び、決まらない文は赤、偽の文は青で判定が付き、出さなかったものは理由と並ぶ。
- 論文全体の条件が、Lean の行になり、どのターゲット主張も宣言した主張に紐づくことを含む。git の履歴から、判定の付いたものと、内容の式が偽だったものを読む。
- メインの主張の前提が、ほかの宣言した主張すべてでなければ、宣言の読み込みで止める。
