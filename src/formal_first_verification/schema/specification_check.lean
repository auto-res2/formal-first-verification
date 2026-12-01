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
