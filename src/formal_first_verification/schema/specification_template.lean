/-- 仕様のテンプレート。構成、インターフェース（入力、出力、その範囲）、振る舞いを持つ。
構成は、何を使うか。振る舞いは、構成をどう使うか、どう計算するか。振る舞いが無い対象（データ構造）は、none と明示する。 -/
structure Specification where
  Configuration : Type
  configuration : Configuration
  Input : Type
  Output : Type
  inputRange : Configuration → Input → Prop
  outputRange : Configuration → Output → Prop
  behavior : Option (Configuration → Input → Output)
