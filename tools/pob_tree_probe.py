import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pob_calc as pc

build = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.expanduser("~"), "OneDrive/Documents/deepseek-harness/default-workspace/mockups/build.xml")
out = os.path.join(os.environ.get("TEMP", "."), "pob_tree.txt").replace("\\", "/")
path = os.path.join(os.environ.get("TEMP", "."), "pawn_tree_build.xml")
open(path, "w", encoding="utf-8", newline="").write(open(build, encoding="utf-8-sig").read())
xp = path.replace("\\", "/")

pc.run(f'''
local f = assert(io.open([[{xp}]], "rb")); local xml = f:read("*a"); f:close()
loadBuildFromXML(xml)
runCallback("OnFrame")
build.calcsTab:BuildOutput()
runCallback("OnFrame")
local w = assert(io.open([[{out}]], "w"))
local n = 0
for id, node in pairs(build.spec.nodes) do
  if node.alloc then
    n = n + 1
    if n <= 12 then
      w:write("NODE " .. tostring(id) .. " name=" .. tostring(node.dn) .. " type=" .. tostring(node.type) .. "\\n")
      if node.modList then
        for _, m in ipairs(node.modList) do
          local line = m[1] or m.line or "?"
          w:write("   MOD " .. tostring(type(m)) .. " :: " .. tostring(line) .. "\\n")
        end
      end
      if node.sd then
        for _, s in ipairs(node.sd) do w:write("   SD " .. tostring(s) .. "\\n") end
      end
    end
  end
end
w:write("ALLOCATED " .. tostring(n) .. "\\n")
w:close()
''')
print(open(os.path.join(os.environ.get("TEMP", "."), "pob_tree.txt"), encoding="utf-8").read()[:3000])
