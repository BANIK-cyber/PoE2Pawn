import ctypes, os, sys, json, time, tempfile, uuid, threading, functools

_LUA_LOCK = threading.RLock()
import xml.etree.ElementTree as ET

POB = os.environ.get("PAWN_POB") or os.path.expandvars(r"%LOCALAPPDATA%\Programs\PathOfBuilding-PoE2")
if not os.path.exists(os.path.join(POB, "lua51.dll")):
    # запасной поиск, если путь не передан
    for _cand in (
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\PathOfBuilding-PoE2"),
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\PathOfBuilding"),
        os.path.expandvars(r"%PROGRAMFILES%\PathOfBuilding-PoE2"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%\PathOfBuilding-PoE2"),
        r"C:\PathOfBuilding-PoE2",
    ):
        if os.path.exists(os.path.join(_cand, "lua51.dll")):
            POB = _cand
            break
DLL = os.path.join(POB, "lua51.dll")

def _tmpdir():
    """Каталог для временных файлов: PAWN_TMP (его выбирает ядро) или cwd."""
    d = os.environ.get("PAWN_TMP")
    if d:
        try:
            os.makedirs(d, exist_ok=True)
            return d
        except Exception:
            pass
    return os.getcwd()


lua = ctypes.CDLL(DLL)
lua.luaL_newstate.restype = ctypes.c_void_p
lua.luaL_openlibs.argtypes = [ctypes.c_void_p]; lua.luaL_openlibs.restype = None
lua.luaL_loadfile.argtypes = [ctypes.c_void_p, ctypes.c_char_p]; lua.luaL_loadfile.restype = ctypes.c_int
lua.luaL_loadstring.argtypes = [ctypes.c_void_p, ctypes.c_char_p]; lua.luaL_loadstring.restype = ctypes.c_int
lua.lua_pcall.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]; lua.lua_pcall.restype = ctypes.c_int
lua.lua_tolstring.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_size_t)]; lua.lua_tolstring.restype = ctypes.c_char_p

L = lua.luaL_newstate()
lua.luaL_openlibs(L)

def lua_error():
    n = ctypes.c_size_t()
    p = lua.lua_tolstring(L, -1, ctypes.byref(n))
    return (p or b"?").decode("utf-8", "replace")

def run(src, label=""):
    rc = lua.luaL_loadstring(L, src.encode("utf-8"))
    if rc != 0:
        raise RuntimeError(f"{label} load: {lua_error()}")
    rc = lua.lua_pcall(L, 0, 0, 0)
    if rc != 0:
        raise RuntimeError(f"{label} run: {lua_error()}")

def run_file(path, label=""):
    rc = lua.luaL_loadfile(L, path.encode())
    if rc != 0:
        raise RuntimeError(f"{label} load: {lua_error()}")
    rc = lua.lua_pcall(L, 0, 0, 0)
    if rc != 0:
        raise RuntimeError(f"{label} run: {lua_error()}")

os.chdir(POB)
os.environ["PATH"] = POB + os.pathsep + os.environ.get("PATH", "")
P = POB.replace("\\", "/")
run(f'package.path = [[{P}/?.lua;{P}/lua/?.lua;{P}/lua/?/init.lua;]] .. package.path', "path")
# абсолютный путь к dll: иначе внутри .exe Lua ищет lua-utf8.dll относительно cwd
run(f'package.cpath = [[{P}/?.dll;{P}/lua/?.dll;]] .. package.cpath', "cpath")
run('arg = { [0] = "pob" }', "arg")

# тихий старт: подменяем print у движка
run('local _p = print; __pob_print = _p', "print")
run_file(os.path.join(POB, "HeadlessWrapper.lua"), "wrapper")

def _ensure_ready_unlocked():
    """Проверяет, что обёртка PoB загрузилась, и при необходимости грузит её снова."""
    try:
        run("if type(loadBuildFromXML) ~= 'function' then error('нет loadBuildFromXML') end", "ready")
        return True
    except Exception as first:
        os.chdir(POB)
        run_file(os.path.join(POB, "HeadlessWrapper.lua"), "wrapper-retry")
        try:
            run("if type(loadBuildFromXML) ~= 'function' then error('повторно нет loadBuildFromXML') end", "ready2")
            return True
        except Exception:
            raise RuntimeError(f"PoB-обёртка не загрузилась: {first}")


def _calc_and_capture_unlocked(xml_text, want_groups=False):
    """То же, но перехватывает PAWN| строки из stdout через файл."""
    path = os.path.join(_tmpdir(), f"pawn_build_{uuid.uuid4().hex}.xml")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(xml_text)
    xp = path.replace("\\", "/")
    outp = os.path.join(_tmpdir(), f"pawn_out_{uuid.uuid4().hex}.txt").replace("\\", "/")
    groups_lua = '''
        local groups = {}
        local orig = build.mainSocketGroup
        for i, g in ipairs(build.skillsTab.socketGroupList) do
            if g.enabled then
                build.mainSocketGroup = i
                build.calcsTab:BuildOutput()
                runCallback("OnFrame")
                local o2 = build.calcsTab.mainOutput
                local d = (o2.TotalDPS or 0) + (o2.TotalDot or 0)
                if d > 1 then
                    local sd = build.calcsTab.mainEnv.player.mainSkill
                    local cd = 0
                    if sd and sd.skillData and sd.skillData.cooldown then cd = sd.skillData.cooldown end
                    groups[#groups + 1] = (g.displayLabel or "?") .. "|" .. tostring(math.floor(d))
                        .. "|" .. tostring(math.floor(o2.AverageHit or 0))
                        .. "|" .. tostring(o2.Speed or 0)
                        .. "|" .. tostring(cd)
                end
            end
        end
        build.mainSocketGroup = orig
        res.groups = table.concat(groups, ";")
''' if want_groups else '        res.groups = ""\n'
    run(f'''
        local f = assert(io.open([[{xp}]], "rb")); local xml = f:read("*a"); f:close()
        loadBuildFromXML(xml)
        runCallback("OnFrame")
        build.calcsTab:BuildOutput()
        runCallback("OnFrame")
        local o = build.calcsTab.mainOutput
        local totalNodes, critNodes, dotNodes = 0, 0, 0
        for id, node in pairs(build.spec.nodes) do
            if node.alloc then
                totalNodes = totalNodes + 1
                local joined = string.lower(table.concat(node.sd or {{}}, " | "))
                if string.find(joined, "critical") then critNodes = critNodes + 1 end
                if string.find(joined, "damage over time") or string.find(joined, "chaos damage") then
                    dotNodes = dotNodes + 1
                end
            end
        end
        local res = {{
            dps = o.TotalDPS or 0, dot = o.TotalDot or 0, full = o.FullDPS or 0,
            hit = o.AverageHit or 0, life = o.Life or 0, es = o.EnergyShield or 0,
            ehp = o.TotalEHP or 0, mana = o.Mana or 0, spirit = o.Spirit or 0,
            armour = o.Armour or 0, evasion = o.Evasion or 0,
            fire = o.FireResist or 0, cold = o.ColdResist or 0,
            light = o.LightningResist or 0, chaos = o.ChaosResist or 0,
            hitPhys = o.PhysicalMaximumHitTaken or 0,
            hitFire = o.FireMaximumHitTaken or 0,
            hitCold = o.ColdMaximumHitTaken or 0,
            hitLight = o.LightningMaximumHitTaken or 0,
            hitChaos = o.ChaosMaximumHitTaken or 0,
            hitMin = o.SecondMinimalMaximumHitTaken or 0,
            block = o.EffectiveBlockChance or 0,
            suppress = o.EffectiveSpellSuppressionChance or 0,
            lifeRegen = o.LifeRegen or 0,
            esRegen = o.EnergyShieldRegen or 0,
            manaRegen = o.ManaRegen or 0,
            manaCost = o.ManaCost or 0,
            manaPerSec = o.ManaPerSecondCost or 0,
            leech = o.LifeLeechAmountTotal or 0,
            totalNodes = totalNodes,
            critNodes = critNodes,
            dotNodes = dotNodes,
            gemLevel = o.GemLevel or 0,
        }}
{groups_lua}
        local w = assert(io.open([[{outp}]], "w"))
        for k, v in pairs(res) do w:write(k .. "=" .. tostring(v) .. "\\n") end
        w:close()
    ''', "calc")
    try:
        run('collectgarbage("collect")', "gc")
    except Exception:
        pass
    data = {}
    try:
        with open(outp, "r", encoding="utf-8") as f:
            for line in f:
                if "=" in line:
                    k, v = line.strip().split("=", 1)
                    try: data[k] = float(v)
                    except ValueError: data[k] = v
    finally:
        for junk in (path, outp):
            try:
                os.remove(junk)
            except OSError:
                pass
    gs = data.pop("groups", "")
    if isinstance(gs, str) and gs:
        parsed = []
        for part in gs.split(";"):
            if "|" in part:
                bits = part.split("|")
                if len(bits) >= 4:
                    try:
                        cd = float(bits[4]) if len(bits) >= 5 else 0.0
                        parsed.append((bits[0], float(bits[1]), float(bits[2]), float(bits[3]), cd))
                    except ValueError:
                        pass
        data["groups"] = parsed
    return data

def _calc_tree_unlocked(xml_text, depth=2, limit=40, pairs_top=6):
    """Перебирает узлы на границе дерева и возвращает прирост DPS от каждого."""
    path = os.path.join(_tmpdir(), f"pawn_tree_run_{uuid.uuid4().hex}.xml")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(xml_text)
    xp = path.replace("\\", "/")
    outp = os.path.join(_tmpdir(), f"pawn_tree_out_{uuid.uuid4().hex}.txt").replace("\\", "/")
    run(f'''
        local f = assert(io.open([[{xp}]], "rb")); local xml = f:read("*a"); f:close()
        loadBuildFromXML(xml); runCallback("OnFrame")
        build.calcsTab:BuildOutput(); runCallback("OnFrame")
        local spec = build.spec
        local tree = spec.tree
        local function dps()
            local o = build.calcsTab.mainOutput
            return (o.TotalDPS or 0) + (o.TotalDot or 0)
        end
        local function ehp() return build.calcsTab.mainOutput.TotalEHP or 0 end
        local base, baseEhp = dps(), ehp()
        -- снимок изначально взятых узлов: после замера убираем всё лишнее
        local before = {{}}
        for id, n in pairs(spec.nodes) do
            if n.alloc then before[id] = true end
        end
        local function cleanup()
            for id, n in pairs(spec.nodes) do
                if n.alloc and not before[id] then
                    pcall(function() spec:DeallocNode(n) end)
                end
            end
        end
        local function neighbours(tn)
            local out = {{}}
            if tn and tn.connections then
                for nid in pairs(tn.connections) do out[#out + 1] = nid end
            end
            if tn and tn.linkedId then
                for _, nid in pairs(tn.linkedId) do out[#out + 1] = nid end
            end
            return out
        end
        local function isAlloc(id)
            local n = spec.nodes[id]
            return n and n.alloc
        end
        -- граница: соседи взятых узлов
        local cand, seen = {{}}, {{}}
        for id, n in pairs(spec.nodes) do
            if n.alloc then
                local tn = tree.nodes[id]
                for _, nid in ipairs(neighbours(tn)) do
                    local tno = tree.nodes[nid]
                    if tno and tno.type ~= "ClassStart" and not isAlloc(nid) then
                        cand[nid] = tno
                        seen[nid] = 1
                    end
                end
            end
        end
        -- углубляем на depth шагов
        local layer = {{}}
        for nid in pairs(cand) do layer[#layer + 1] = nid end
        for step = 2, {depth} do
            local nxt = {{}}
            for _, nid in ipairs(layer) do
                local tn = tree.nodes[nid]
                for _, nn in ipairs(neighbours(tn)) do
                    local tno = tree.nodes[nn]
                    if tno and tno.type ~= "ClassStart" and not isAlloc(nn) and not seen[nn] then
                        seen[nn] = 1
                        cand[nn] = tno
                        nxt[#nxt + 1] = nn
                    end
                end
            end
            layer = nxt
        end
        -- интересные: нотэблы и всё, где в статах есть урон/крит/молния
        -- скоринг: нотэблы и ключевые слова важнее, id — только тай-брейк
        local scored_c = {{}}
        for nid, tno in pairs(cand) do
            local txt = string.lower(table.concat(tno.sd or {{}}, " "))
            local score = 0
            if tno.isNotable then score = score + 4 end
            if tno.type == "Keystone" then score = score + 6 end
            if string.find(txt, "damage") then score = score + 2 end
            if string.find(txt, "critical") then score = score + 2 end
            if string.find(txt, "lightning") then score = score + 3 end
            if string.find(txt, "spell") then score = score + 1 end
            if string.find(txt, "life") or string.find(txt, "energy shield") then score = score + 1 end
            if string.find(txt, "resistance") then score = score + 2 end
            if score > 0 then
                scored_c[#scored_c + 1] = {{ id = nid, score = score }}
            end
        end
        table.sort(scored_c, function(a, b)
            if a.score == b.score then return a.id < b.id end
            return a.score > b.score
        end)
        local list = {{}}
        for i = 1, math.min({limit}, #scored_c) do list[i] = scored_c[i].id end
        local out = {{}}
        local scored = {{}}
        for _, nid in ipairs(list) do
            local node = spec.nodes[nid]
            local tno = tree.nodes[nid]
            if node and tno then
                local ok = pcall(function() spec:AllocNode(node) end)
                if ok then
                    build.calcsTab:BuildOutput(); runCallback("OnFrame")
                    local d2, e2 = dps(), ehp()
                    cleanup()
                    build.calcsTab:BuildOutput(); runCallback("OnFrame")
                    -- проверяем, что состояние вернулось (иначе замер врёт)
                    local restored = math.abs(dps() - base) <= base * 0.0005
                    local dPct = base > 0 and (d2 - base) / base * 100 or 0
                    local ePct = baseEhp > 0 and (e2 - baseEhp) / baseEhp * 100 or 0
                    if restored and (dPct > 0.05 or ePct > 0.05) then
                        out[#out + 1] = string.format("%s\\t%.2f\\t%.2f\\t%s",
                            tostring(tno.dn), dPct, ePct, tostring(tno.type))
                        scored[#scored + 1] = {{ id = nid, name = tostring(tno.dn), dps = dPct, ehp = ePct }}
                    end
                end
            end
        end
        -- комбинации двух лучших узлов
        table.sort(scored, function(a, b) return a.dps > b.dps end)
        local pairsToTry = {{}}
        for i = 1, math.min({pairs_top}, #scored) do
            for j = i + 1, math.min({pairs_top}, #scored) do
                pairsToTry[#pairsToTry + 1] = {{ scored[i], scored[j] }}
            end
        end
        for _, pr in ipairs(pairsToTry) do
            local n1, n2 = spec.nodes[pr[1].id], spec.nodes[pr[2].id]
            if n1 and n2 then
                local ok1 = pcall(function() spec:AllocNode(n1) end)
                local ok2 = false
                if ok1 then ok2 = pcall(function() spec:AllocNode(n2) end) end
                if ok1 and ok2 then
                    build.calcsTab:BuildOutput(); runCallback("OnFrame")
                    local d2, e2 = dps(), ehp()
                    cleanup()
                    build.calcsTab:BuildOutput(); runCallback("OnFrame")
                    local restored = math.abs(dps() - base) <= base * 0.0005
                    if restored then
                        local dPct = base > 0 and (d2 - base) / base * 100 or 0
                        local ePct = baseEhp > 0 and (e2 - baseEhp) / baseEhp * 100 or 0
                        out[#out + 1] = string.format("%s + %s\\t%.2f\\t%.2f\\tпара",
                            pr[1].name, pr[2].name, dPct, ePct)
                    end
                end
            end
        end
        local w = assert(io.open([[{outp}]], "w"))
        w:write(table.concat(out, "\\n"))
        w:close()
    ''', "tree")
    rows = []
    try:
        if os.path.exists(outp):
            with open(outp, encoding="utf-8") as fh:
                for line in fh:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) >= 3:
                        try:
                            rows.append({"name": parts[0], "dps": float(parts[1]),
                                         "ehp": float(parts[2]),
                                         "type": parts[3] if len(parts) > 3 else ""})
                        except ValueError:
                            pass
    finally:
        for junk in (path, outp):
            try:
                os.remove(junk)
            except OSError:
                pass
    rows.sort(key=lambda r: r["dps"], reverse=True)
    return rows


def equip(xml_text, item_text, slot_name):
    root = ET.fromstring(xml_text)
    items = root.find("Items")
    ids = [int(i.get("id")) for i in items.findall("Item") if i.get("id", "").isdigit()]
    new_id = str(max(ids) + 1 if ids else 1)
    el = ET.Element("Item", {"id": new_id})
    el.text = "\n" + item_text.strip() + "\n"
    # вставляем ДО <ItemSet>, иначе PoB может не увидеть предмет
    idx = 0
    for i, child in enumerate(list(items)):
        if child.tag == "ItemSet":
            idx = i
            break
    items.insert(idx, el)
    changed = False
    # активный набор определяется атрибутом Items/@activeItemSet
    active_id = items.get("activeItemSet")
    sets = items.findall("ItemSet")
    active = None
    for itemset in sets:
        if active_id and itemset.get("id") == active_id:
            active = itemset
            break
    if active is None and sets:
        active = sets[0]
    if active is not None:
        for slot in active.findall("Slot"):
            if slot.get("name") == slot_name:
                slot.set("itemId", new_id)
                changed = True
    if not changed and active is not None:
        # слот пустой — создаём его в активном наборе
        ET.SubElement(active, "Slot", {"name": slot_name, "itemId": new_id, "itemPbURL": ""})
        changed = True
    if not changed:
        raise RuntimeError(f"slot {slot_name} not found")
    return ET.tostring(root, encoding="unicode")


def calc(xml_text):
    """Оставлено для совместимости: возвращает те же данные, что calc_and_capture."""
    return calc_and_capture(xml_text)



def ensure_ready():
    """Проверка готовности обёртки PoB — строго под замком Lua."""
    with _LUA_LOCK:
        return _ensure_ready_unlocked()


def calc_and_capture(xml_text, want_groups=False):
    """Расчёт билда. Замок держится на всю последовательность вызовов Lua."""
    with _LUA_LOCK:
        return _calc_and_capture_unlocked(xml_text, want_groups=want_groups)


def calc_tree(xml_text, depth=2, limit=40, pairs_top=6):
    """Перебор узлов дерева — под тем же замком."""
    with _LUA_LOCK:
        return _calc_tree_unlocked(xml_text, depth=depth, limit=limit, pairs_top=pairs_top)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", required=True)
    ap.add_argument("--item-file", required=False)
    ap.add_argument("--slot", action="append", default=[])
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    t0 = time.time()
    with open(a.build, encoding="utf-8-sig") as f:
        base_xml = f.read()
    base = calc_and_capture(base_xml)
    result = {"base": base, "new": {}}
    if a.item_file and a.slot:
        with open(a.item_file, encoding="utf-8") as f:
            item_text = f.read()
        for slot in a.slot:
            swapped = equip(base_xml, item_text, slot)
            result["new"][slot] = calc_and_capture(swapped)
    result["ms"] = int((time.time() - t0) * 1000)
    print(json.dumps(result, ensure_ascii=False))
