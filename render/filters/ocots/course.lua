-- The files of the course, read by a document that includes parts of them (a tutorial, the
-- slides).

local state = require("ocots.state")
local helpers = require("ocots.helpers")

local root = helpers.root

-- A tutorial includes its exercises from the course: ::: {exercise="exo:..."} becomes the
-- exercise, with its answers, read from the file of its chapter. The answers are shown only
-- when this edition gives the solutions of the tutorial (its own setting: the poly may
-- publish them and the tutorial not, during the term): shows_answers.
local course_ast = {}

local function course_blocks(file)
  if not course_ast[file] then
    local f = io.open(root .. "/content/" .. file, "r")
    if not f then error("ocots.lua: cannot read content/" .. file) end
    course_ast[file] = pandoc.read(f:read("a"), "markdown").blocks
    f:close()
  end
  return course_ast[file]
end

local function include_exercises(blocks)
  local out = pandoc.List()
  for _, b in ipairs(blocks) do
    local target = b.t == "Div" and b.attributes["exercise"]
    if target then
      for _, x in ipairs(course_blocks(state.entries[target].file)) do
        -- with its answers: shown only when the tutorial gives its solutions
        if x.t == "Div" and x.identifier == target then out:insert(x) end
      end
    else
      out:insert(b)
    end
  end
  return out
end

return {
  course_blocks = course_blocks,
  include_exercises = include_exercises,
}
