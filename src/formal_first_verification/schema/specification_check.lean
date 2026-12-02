open Lean Elab Command in
/-- 仕様 S の検査。名前が、テンプレートの型の定義として通っているか（検査 1）と、
頼っている、中身の無い宣言（検査 2）を、1 行で出す。合言葉は、検証器が、実行のたびに決める。 -/
elab "#check_specification " password:str id:ident : command => do
  let line ← try
      let name ← liftCoreM <| realizeGlobalConstNoOverloadWithInfo id
      let isSpecification := (← getConstInfo name).type.isConstOf ``Specifications.Specification
      if !isSpecification then pure s!"{id.getId} built=false"
      else
        let axioms ← collectAxioms name
        -- エラーのある定義は、Lean が、穴（sorry）で埋めて残す。穴に頼る仕様は、通っていない
        if axioms.contains ``sorryAx then pure s!"{id.getId} built=false" else
        let isLibrary := fun (a : Name) => (`Specifications.Library).isPrefixOf a
        let standard := [``propext, ``Classical.choice, ``Quot.sound]
        let outside := axioms.filter fun a => !standard.contains a && !isLibrary a
        let names := fun (list : Array Name) => ",".intercalate (list.toList.map toString)
        pure s!"{id.getId} built=true outside=[{names outside}] library=[{names (axioms.filter isLibrary)}]"
    catch _ => pure s!"{id.getId} built=false"
  logInfo s!"SPECIFICATION_CHECK {password.getString} {line}"

open Lean Meta in
/-- 型を、別名をほどいて、JSON にする。定数は c（名前）と a（引数）、数は n、関数の型は pi（引数の型と、返り値の型）。
帰納型（structure、列挙など）の定数には、inductive を付ける。ほかの形（依存する関数の型など）は、x に、表示の文字を入れる。 -/
partial def interfaceTerm (e : Expr) : MetaM Json := do
  let e ← whnf e
  match e with
  | .lit (.natVal n) => return Json.mkObj [("n", n)]
  | .forallE _ domain body _ =>
    if body.hasLooseBVars then return Json.mkObj [("x", toString (← ppExpr e))]
    return Json.mkObj [("pi", Json.arr #[← interfaceTerm domain, ← interfaceTerm body])]
  | _ =>
    match e.getAppFn with
    | .const name _ =>
      let isInductive := ((← getEnv).find? name).any (·.isInductive)
      let fields : List (String × Json) := [("c", Json.str (toString name)), ("a", Json.arr (← e.getAppArgs.mapM interfaceTerm))]
      return Json.mkObj (fields ++ if isInductive then [("inductive", Json.bool true)] else [])
    | _ => return Json.mkObj [("x", toString (← ppExpr e))]

open Lean Elab Command Meta in
/-- 仕様の入力と出力の型を、1 行で出す。型の検証が、実験コードの型注釈と突き合わせるのに使う。 -/
elab "#print_interface " password:str id:ident : command => do
  let line ← try
      let name ← liftCoreM <| realizeGlobalConstNoOverloadWithInfo id
      liftTermElabM do
        let specification := mkConst name
        let input ← interfaceTerm (← mkAppM ``Specifications.Specification.Input #[specification])
        let output ← interfaceTerm (← mkAppM ``Specifications.Specification.Output #[specification])
        pure s!"{id.getId} {(Json.mkObj [("input", input), ("output", output)]).compress}"
    catch _ => pure s!"{id.getId} error"
  logInfo s!"SPECIFICATION_INTERFACE {password.getString} {line}"
