import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pob_calc as pc

build = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.expanduser("~"), "OneDrive/Documents/deepseek-harness/default-workspace/mockups/build.xml")
out = os.path.join(os.environ.get("TEMP", "."), "pob_keys.txt").replace("\\", "/")

xml = open(build, encoding="utf-8-sig").read()
path = os.path.join(os.environ.get("TEMP", "."), "pawn_keys_build.xml")
open(path, "w", encoding="utf-8", newline="").write(xml)
xp = path.replace("\\", "/")
pc.run(f'''
local f = assert(io.open([[{xp}]], "rb")); local xml = f:read("*a"); f:close()
loadBuildFromXML(xml)
runCallback("OnFrame")
build.calcsTab:BuildOutput()
runCallback("OnFrame")
local o = build.calcsTab.mainOutput
local w = assert(io.open([[{out}]], "w"))
for k, v in pairs(o) do
  if type(v) == "number" then w:write(k .. "=" .. tostring(v) .. "\\n") end
end
w:close()
''')
data = {}
for line in open(os.path.join(os.environ.get("TEMP", "."), "pob_keys.txt"), encoding="utf-8"):
    if "=" in line:
        k, v = line.strip().split("=", 1)
        try: data[k] = float(v)
        except ValueError: pass
print("total keys:", len(data))
for pat in ["MaxHit", "Block", "Regen", "Leech", "Mana", "Suppress", "Evasion", "Armour", "Life", "Energy", "DPS", "Dot", "Hit"]:
    keys = sorted([k for k in data if pat.lower() in k.lower()])
    print(f"--- {pat}: {len(keys)}")
    for k in keys[:14]:
        print("   ", k, "=", round(data[k], 2))
