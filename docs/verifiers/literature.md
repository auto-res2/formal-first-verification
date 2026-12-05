# 文献の照合

役目: 宣言した文献（arXiv の識別子と版）の原稿（e-print）を取得し、宣言した表の行が、宣言した見出しの下にあるかを確かめ、値を取る。

元のコード: `verifiers/literature.py`。

## 入力

問い合わせ `literature_check` の `args`。

| 引数 | 中身 |
|---|---|
| `identifier`、`version` | arXiv の識別子と版 |
| `file` | 原稿の中の、TeX のファイルの名前 |
| `header` | 表の見出しの行（TeX のまま引用） |
| `row` | 表の行（TeX のまま引用） |
| `column` | 見出しの列を探す文字 |

## 仕組み

1. `https://arxiv.org/e-print/<識別子><版>` を取得する（tar.gz）。
2. `file` を行に分け、`header` と `row` に一致する行（前後の空白を除く）を探す。
3. `header` が `row` より前にあり、間に `\end{tabular}` が無いこと（同じ表）。
4. `header` を `&` で区切り、`column` の文字を含む最初のセルの位置を取る。
5. `row` の同じ位置のセルから、TeX の書式（`\textbf{…}` など）を除き、有理数として読む。

## 出力

| 欄 | 中身 |
|---|---|
| `source` | `arXiv:<識別子><版>` |
| `checksum` | 原稿の SHA-256 |
| `quotedLinesFound` | 引用した 2 行が、同じ表の中に、この順に見つかったか |
| `value` | 見出しの列の、行の値 |

## 見つけられないもの

- セルが数だけでないと、値が取れない。`0.6222 $\pm$ 0.01` や `62.2\%` は、例外になり、その変数を使う claim は未検証になる（試して確かめた）。
- 表の 1 行が、TeX のファイルの 1 行に書かれていることが要る。
- 同じ行が複数あれば、最初のものを使う。
- 見出しの列の位置は、`&` で区切った位置。結合したセル（`\multicolumn`）があると、位置がずれる。
- 値が、論文の主張として正しいかは、見ない（書いてあることを取るだけ）。
- 文献を、どうやって見つけたかは、ここでは見ない。利用者が示した文献かは、`user_arxiv_ids`（[agent_log.md](agent_log.md)）で見る。

## テスト

`tests/test_scigym_pieces.py`。

- `test_the_quoted_row_gives_the_value_under_the_header`: 見出しの列の値を取る。
- `test_a_row_of_another_table_is_not_accepted`: 別の表の行は、受け付けない。
