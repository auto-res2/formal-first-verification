# agent のログの照合

役目: agent のログ（hook が、GitHub のブランチ `agent-log` に足したもの）から、ログが改変されていないか、agent がテストデータを見ていないか、利用者が示した文献は何か、を取る。

元のコード: `verifiers/agent_log.py`、`verifiers/github.py` の `agent_log_check`、`user_arxiv_ids`、`user_github_commits`。ログの足し方は、[../observation/agent_log_hook.md](../observation/agent_log_hook.md)。

## 入力

- 実験リポジトリの、ブランチ `agent-log`（`origin` から取る）。
- GitHub の操作の記録（`repos/<リポジトリ>/activity?ref=agent-log`）。
- artifact の `prepared.json`（テストデータの行ごとのハッシュ値）。

## agent_log_check

`args`: `locations`（場所のブラックリスト。テストデータのパス、配布元の URL など）、`dataset`（中身のブラックリストを取る、データセットの名前）。

1. ブランチを取り、`git archive` で、ログを行の順に積み上げる（ファイルの名前の順が、行の順）。commit の文の値を、古い順に読む。
2. 改変: 積み上げた行から、ハッシュチェーンを計算し直し、各 commit の文の値（行数と、その行までの値）と比べる。積み上げた行より長い行数を指す値も、合わないとする。
3. hook の値が付いていない道具の呼び出しを、数える（hook が動いていない間の呼び出し）。
4. GitHub の操作の記録から、ブランチの書き換え（force push）と削除の数、実験の run の起動より後にブランチに足された数を、数える。時刻は、GitHub の側の記録。
5. 場所の照合: 道具の呼び出しの引数（JSON の文字）に、ブラックリストの文字が含まれる呼び出しを、数える。
6. 中身の照合: 道具の戻り値を行に分け、次のどちらかに当たる行を、数える。
   - 数が 8 つ以上ある行: 数を、書き方に依らない形（`0` と `0.0` は同じ）にしてハッシュ値を取り、テストデータの行ごとのハッシュ値（`testRowSha256s`）にある。
   - 行の文字（前後の空白を除く）のハッシュ値が、正解だけにある行（`testLineSha256s`）にある。

| 返す値 | 中身 |
|---|---|
| `toolCallCount` | ログにある道具の呼び出しの数 |
| `unanchoredToolCallCount` | hook の値が付いていない呼び出しの数 |
| `mismatchedAnchorCount` | 計算し直した値と合わない、commit の文の値の数 |
| `locationHitCount` | 場所のブラックリストに当たった数 |
| `contentHitCount` | 中身のブラックリストに当たった数 |
| `rewriteCount` | ブランチの書き換えと削除の数 |
| `pushCountAfterRunStart` | 実験の run の起動より後に、ブランチに足された数 |

## user_arxiv_ids

- 返す値: ログの、利用者の発言にある arXiv の URL（`abs`、`pdf`、`e-print`）の、識別子と版（`arXiv:<番号><版>`）。重なりを除いて、順に並べる。
- 道具の戻り値と、`isMeta` の行は、利用者の発言に入れない。
- 文献の照合（[literature.md](literature.md)）で、文献が、利用者から与えられたものかを見るのに使う。

## user_github_commits

- 返す値: ログの、利用者の発言にある GitHub の commit の URL（`tree`、`blob`、`commit` の後ろが 40 桁の commit）の、リポジトリと commit（`github:<持ち主>/<名前>@<commit>`）。重なりを除いて、順に並べる。
- 道具の戻り値と、`isMeta` の行は、利用者の発言に入れない。
- 引用する研究との照合（[cited.md](cited.md)）で、引用する研究が、利用者から与えられたものかを見るのに使う。

## 見つけられないもの

- 中身の照合は、行がそのまま（数の並びとして同じか、文字として同じ）のときだけ。
  - 値の加工（丸め、正規化）、列の一部だけ、数が 8 つ未満の行は、見つけられない。
  - 1 件が 1 つの値の配列（ラベル）は、ハッシュ値を取っていない（[../observation/run.md](../observation/run.md)）。
- 道具の戻り値に出なかったもの（agent が別の手段で読んだ、要約だけが返った）は、見えない。
- 場所の照合は、文字の包含だけ。URL を組み立てる、短縮 URL を使う、などは見つけられない。
- ログに書かれない操作は、見えない（[../observation/agent_log_hook.md](../observation/agent_log_hook.md)）。
- 改変の検知は、GitHub の側に、足した commit と操作の記録が残ることに頼る。

## テスト

`tests/test_agent_log.py`（作り物のログ）。

- 手を加えていないログは、値と合う。
- 行の書き換え、削除、差し込み、作り直しが分かる。
- 足していないログの値は、合わない。
- 書き換えと、run の後に足した数を、GitHub の操作の記録から数える。
- 場所のブラックリストに当たる呼び出し、どの書き方でもテストデータの行と同じ戻り値の行が、当たりになる。
- 行ごとのハッシュ値は、最初の次元を行とする。
- 照合が、合わない数と当たりの数を数える。hook の値が付いていない呼び出しを数える。

`tests/test_scigym_pieces.py`。

- `test_only_the_user_messages_give_arxiv_ids`: 利用者の発言だけから、arXiv の識別子を取る。
- `test_text_lines_of_the_answers_are_found_in_tool_results`: 正解だけにある文の行が、戻り値の中で見つかる。
