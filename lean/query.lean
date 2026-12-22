/-
Status of the declarations of a Lean library, for tools/build.py (do not run by hand).

The build writes a copy of this file with the line `-- IMPORTS` replaced by the imports of the
library and `-- ROOTS` by the names of its root modules, then runs it with `lake env lean`. For
each declaration of the library it prints one line `OCOTS-LEAN <json>`: its name, kind, module,
the lines of its source, the place where its value starts (`value`: the line and column of the
`:=` of a theorem, which ends its statement), and the axioms it depends on (`sorryAx` when it uses
a `sorry`).

The place of the value is read by Lean's own parser, not searched in the text: a `:=` may be in
the statement (a default value, a `let`). The file is parsed again, and only the commands that
change how the next ones are read (namespaces, `open`, local notations) are elaborated.
-/
import Lean
-- IMPORTS

open Lean Elab Command

/-- The first node of one of these kinds in a syntax tree. -/
partial def firstOf (kinds : List SyntaxNodeKind) (stx : Syntax) : Option Syntax :=
  if kinds.contains stx.getKind then some stx else stx.getArgs.findSome? (firstOf kinds)

/-- The commands that change how the following ones are parsed. -/
def isScoping (stx : Syntax) : Bool :=
  [``Parser.Command.namespace, ``Parser.Command.section, ``Parser.Command.end,
    ``Parser.Command.open].contains stx.getKind
  || ([``Parser.Command.notation, ``Parser.Command.mixfix].contains stx.getKind
      && (firstOf [``Parser.Term.local] stx).isSome)

/-- For each declaration of a file, the place where it starts and the one where its value does. -/
def valuePlaces (path : System.FilePath) : CommandElabM (Array (Position × Position)) := do
  let ictx := Parser.mkInputContext (← IO.FS.readFile path) path.toString
  let saved ← get
  let (_, state, _) ← Parser.parseHeader ictx
  let mut state := state
  let mut places := #[]
  repeat
    let scope := (← get).scopes.head!
    let (stx, next, _) := Parser.parseCommand ictx
      { env := ← getEnv, options := scope.opts, currNamespace := scope.currNamespace,
        openDecls := scope.openDecls } state .empty
    state := next
    if Parser.isTerminalCommand stx then break
    if let some decl := firstOf [``Parser.Command.declaration] stx then
      let value := firstOf [``Parser.Command.declValSimple, ``Parser.Command.declValEqns,
        ``Parser.Command.whereStructInst] decl
      if let (some first, some start) := (decl.getPos?, value.bind (·.getPos?)) then
        places := places.push (ictx.fileMap.toPosition first, ictx.fileMap.toPosition start)
    if isScoping stx then elabCommand stx
  set saved
  return places

#eval show CommandElabM Unit from do
  let roots : List Name := [
    -- ROOTS
  ]
  let env ← getEnv
  let inLibrary (m : Name) := roots.any fun r => r.isPrefixOf m
  let names := env.constants.map₁.fold (init := #[]) fun acc n info =>
    match env.getModuleIdxFor? n with
    | some i =>
      let m := env.header.moduleNames[i.toNat]!
      if inLibrary m && !n.isInternalDetail && !isAuxRecursor env n && !isNoConfusion env n
          && !info.isCtor && !(info matches .recInfo _) then acc.push (n, m) else acc
    | none => acc
  let mut places : NameMap (Array (Position × Position)) := {}
  for (_, m) in names do
    unless places.contains m do
      places := places.insert m (← valuePlaces (modToFilePath "." m "lean"))
  for (n, m) in names.qsort (fun a b => a.1.toString < b.1.toString) do
    let some info := env.find? n | continue
    let kind := match info with
      | .thmInfo _ => "theorem" | .defnInfo _ => "def" | .axiomInfo _ => "axiom"
      | .opaqueInfo _ => "opaque" | .inductInfo _ => "inductive" | _ => "other"
    let axioms ← liftCoreM <| collectAxioms n
    let ranges ← findDeclarationRanges? n
    let (first, last) := match ranges with
      | some r => (r.range.pos.line, r.range.endPos.line)
      | none => (0, 0)
    let value : Option (List Nat) := do
      let r ← ranges
      let found ← places.find? m
      let (_, start) ← found.find? fun p => p.1 == r.range.pos
      return [start.line, start.column]
    let json := Json.mkObj [("name", toJson n.toString), ("kind", toJson kind),
      ("module", toJson m.toString), ("first", toJson first), ("last", toJson last),
      ("value", toJson value),
      ("axioms", toJson (axioms.toList.map Name.toString))]
    IO.println s!"OCOTS-LEAN {json.compress}"
