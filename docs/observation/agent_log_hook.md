# agent のログの hook

役目: agent が道具を使う前と、応答を終えるときに、ログの増えた分と、そこまでのハッシュチェーンの値を、GitHub のブランチ `agent-log` に足す。照合は、[../verifiers/agent_log.md](../verifiers/agent_log.md)。

元のコード: `observation/agent_log_hook.py`。このファイルだけで動く（Python の標準の機能と、git だけを使う）。

## 入力

- agent の実行環境の hook の設定（テンプレートにある）から呼ばれる。
- 入力は、標準入力の JSON（`session_id`、`hook_event_name`、`tool_use_id`、`agent_id`、`transcript_path`）。
- 足す先は、プロジェクト（環境変数 `CLAUDE_PROJECT_DIR`）の、`origin` のリポジトリ。

## 仕組み

1. 足すログを決める。主のログ（`transcript_path`）と、subagent の中の呼び出しなら、その subagent のログ。書き終わった行（改行で終わる行）だけを読む。
2. ハッシュチェーンを取る。行ごとに、前の値と、行のバイト列を合わせて、SHA-256 を取る。
3. 手元の作業の置き場（`~/.cache/formal-first-verification/agent-log/` の下の clone）で、ロックを取って、1 つずつ足す。道具の呼び出しが並んで走ると、hook も並んで走るため。
4. 前回から増えた行を、`logs/<ログの名前>/<最初の行>-<最後の行>.jsonl`（行の番号は 8 桁）に書く。すでに足した行数は、ブランチにあるファイルの名前から分かる。
5. commit を 1 つ足し、push する。増えた分が無くても、commit は足す。
   - commit の文は 1 行の JSON。
   - 欄は `session`、`event`、`toolUseId`、`agentId`、`time`、`anchors`。
   - `anchors` は、ログごとの行数と、最後の行までのハッシュチェーンの値。
6. 伏せる文字: 手元のファイル（`~/.config/formal-first-verification/hidden.txt`。1 行に 1 つ）にある文字は、`[hidden]` に置き換えてから足す。
   - ハッシュチェーンは、伏せる前のログから取る。
   - なので、伏せた行より後ろの値は、足したログと合わなくなり、照合では改変ありになる。
7. 足せなかったときは、道具を止めない（標準エラーに出すだけ）。値が途切れるので、照合の側で分かる。

## 出力

ブランチ `agent-log` の commit（ログの増えた分と、commit の文の値）。

## 見つけられないもの

- hook が動いていない間（設定が無い、別の環境）の道具の呼び出しは、足されない。照合の側で、hook の値が付いていない呼び出しとして数える（`unanchoredToolCallCount`）。
- ブランチの書き換えと削除は、hook では防がない。照合の側で、GitHub の操作の記録で数える。
- ログに書かれない操作（agent の実行環境の外での操作）は、見えない。

## テスト

`tests/test_agent_log.py` の後半（作り物のログと、手元の作り物の origin）。

- 新しい行と、ハッシュチェーンの値を、プロジェクトの origin に足す。
- 足した後で、手元のログを書き換えると、値が合わない。
- 伏せた文字は足されず、それより後ろの値が合わなくなる。
- 同時に動いた hook が、すべて足す。
