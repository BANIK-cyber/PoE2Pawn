"""Собирает справочник камней PoB: имя -> идентификаторы для правки XML."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pob_calc as pc

out_json = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "gems.json")
out_txt = os.path.join(os.environ.get("TEMP", "."), "gems_dump.txt").replace("\\", "/")

pc.run(f'''
local w = assert(io.open([[{out_txt}]], "w"))
for key, g in pairs(data.gems or {{}}) do
  local name = g.name or key
  local kind = (g.tags and g.tags.support) and "support" or "skill"
  local gemId = g.id or key
  local skillId = (g.grantedEffect and g.grantedEffect.id) or ""
  local variant = g.variantId or ""
  local tags = {{}}
  if g.tags then
    for t, on in pairs(g.tags) do
      if on == true and t ~= "support" then tags[#tags + 1] = tostring(t) end
    end
  end
  w:write(name .. "\\t" .. kind .. "\\t" .. gemId .. "\\t" .. skillId .. "\\t" .. variant .. "\\t" .. table.concat(tags, ",") .. "\\n")
end
w:close()
''')

rows = {}
with open(os.path.join(os.environ.get("TEMP", "."), "gems_dump.txt"), encoding="utf-8") as f:
    for line in f:
        parts = line.rstrip("\n").split("\t")
        if len(parts) < 5:
            continue
        name, kind, gem_id, skill_id, variant = parts[:5]
        if not name or name in rows:
            continue
        tags = parts[5].split(",") if len(parts) > 5 and parts[5] else []
        rows[name] = {"kind": kind, "gemId": gem_id, "skillId": skill_id, "variant": variant, "tags": tags}

os.makedirs(os.path.dirname(out_json), exist_ok=True)
with open(out_json, "w", encoding="utf-8") as f:
    json.dump(rows, f, ensure_ascii=False, indent=1)
print("камней:", len(rows))
print("саппортов:", sum(1 for v in rows.values() if v["kind"] == "support"))
