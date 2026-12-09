# 宣言の生成器

研究ごとの宣言（`formal/claims.json`。MNIST の ver2 と SciGym は `formal/execution.json` も）を書き出した道具を、使ったときの形のまま置いたもの。JSON に Lean を手で書かないために、研究ごとに 1 本ずつ書いた。検証機構のパッケージには入らない。

| 生成器 | 研究（リポジトリ） | 再現できた宣言の commit |
|---|---|---|
| `build_claims_v8.py` | 線形回帰（`auto-res2/formal-first-diabetes-regression-8`） | `9afd24a` |
| `build_claims_v10.py` | MNIST の全結合のニューラルネットワーク（`auto-res2/formal-first-mnist-mlp`） | `d0502ad` |
| `build_claims_v11.py` | MNIST の ver2（`auto-res2/formal-first-mnist-mlp-2`。非公開） | `dcab5b2` |
| `build_claims_scigym.py` | SciGym を、外の言語モデルの API で（`auto-res2/formal-first-scigym`。非公開） | `ed9b199` |
| `build_claims_scigym_v2.py` | SciGym を小さな言語モデルで（`auto-res2/formal-first-scigym-2`） | `b15390d` |
| `build_claims_scigym_v3.py` | SciGym の手法提案。上の研究を引用する（`auto-res2/formal-first-scigym-3`） | `d7a4db7` |

「再現できた宣言の commit」は、ここに置いた生成器の出力が、その commit の `formal/claims.json` と 1 バイトも違わないことを確かめたもの。`inputs/scigym_v1/environment.json` は、残っていなかったので、宣言に書かれた値から書き戻した。

## 動かし方

標準ライブラリだけで動く。書き出す先のフォルダに、`formal/claims.json` を書く。

```sh
# 線形回帰、MNIST。計算環境は declared_environment_v6.json から読む
python3 build_claims_v8.py <書き出すフォルダ> <実行する commit の番号>
python3 build_claims_v10.py <書き出すフォルダ> <実行する commit の番号>

# MNIST の ver2
python3 build_claims_v11.py <書き出すフォルダ> <実行する commit の番号> declared_environment_ver2.json

# SciGym。計算環境とコードの JSON は、試運転の run-output/ の environment.json と code.json
python3 build_claims_scigym.py <書き出すフォルダ> <実行する commit の番号> inputs/scigym_v1/environment.json inputs/scigym_v1/code.json
python3 build_claims_scigym_v2.py <書き出すフォルダ> <実行する commit の番号> inputs/scigym_v2/environment.json inputs/scigym_v2/code.json
python3 build_claims_scigym_v3.py <書き出すフォルダ> <実行する commit の番号> inputs/scigym_v3/environment.json inputs/scigym_v3/code.json
```

- 線形回帰と MNIST の生成器は、書き出すフォルダに `formal/` が既にあることを前提にしている。
- `build_claims_scigym.py` は、書き出すフォルダの `src/scigym_once.py`（研究の実験コード）を読む。
- SciGym の仕様 S は、`scigym_specifications.py`、`scigym_specifications_v2.py`、`scigym_specifications_v3.py` にある（後のものが、前のものを読む）。chat template は、`scigym_v2_chat_template.jinja`。
- 書き出すフォルダに `provisional/` があれば、SciGym の生成器は、検証の前の試しに使う仮の値も書く。

## 今の形の限界

- 研究ごとに、前の生成器を写して直してきた。共通の部品に分けていないので、重なりが多い。
- 行（信頼性条件）は、その時点の「ML研究の信頼性条件」の表から、手で起こした。表そのものは、ここには無い。
- 新しい研究では、いちばん近い生成器を写して、工程、宣言の値、条件を直す。
