/-! Statements whose end is hard to find in the text: for tests/test_lean_project.py. -/

namespace Hard

local notation "three" => (3 : Nat)

/-- A definition: its value is what it says. -/
def double (n : Nat) : Nat := n + n

/-- `:=` in this comment, in a default value and in a `let`, before the one of the proof. -/
theorem default_value (n : Nat := 2) (h : let m := n; m = 1) : n = 1 := by
  exact h

@[simp] theorem local_notation : three = 3 :=
  rfl

theorem by_cases_on : (n : Nat) → 0 ≤ n
  | 0 => Nat.le_refl 0
  | _ + 1 => Nat.zero_le _

section
open Nat in
theorem in_open : succ 0 = 1 := rfl
end

theorem unicodé (𝓧 : Type) (x : 𝓧) : x = x := rfl

end Hard
