"""Постоянный процесс headless-PoB: принимает JSON-запросы построчно."""
import sys, os, json, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# всё, что python пишет в stderr (включая трейсбеки), уходит в data/poe.log
LOG_PATH = os.path.abspath(os.path.join(HERE, "..", "data", "poe.log"))
try:
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    sys.stderr = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
except Exception:
    pass


def log(msg):
    try:
        sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), msg))
    except Exception:
        pass

t0 = time.time()
import pob_calc as pc  # при импорте поднимается движок PoB
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def out(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


print(json.dumps({"ready": True, "init_ms": int((time.time() - t0) * 1000)}), flush=True)
log("worker ready, init %d ms" % int((time.time() - t0) * 1000))

cache = {}


def get_base(path):
    st = os.stat(path)
    key = (path, st.st_mtime, st.st_size)
    if key not in cache:
        with open(path, encoding="utf-8-sig") as f:
            xml = f.read()
        cache.clear()
        # покомпонентный DPS нужен только для базового расчёта
        cache[key] = (xml, pc.calc_and_capture(xml, want_groups=True))
    return cache[key]


for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    started = time.time()
    try:
        req = json.loads(line)
        if req.get("cmd") == "quit":
            break
        path = req["build"]
        slots = req.get("slots") or []
        if req.get("tree"):
            with open(path, encoding="utf-8-sig") as f:
                xml = f.read()
            for a in (req.get("applied") or []):
                xml = pc.equip(xml, a["item"], a["slot"])
            rows = pc.calc_tree(xml, depth=int(req.get("depth", 2)), limit=int(req.get("limit", 40)))
            out({"ok": True, "tree": rows, "ms": int((time.time() - started) * 1000)})
            continue
        xml, base = get_base(path)
        applied = req.get("applied") or []
        if applied:
            for a in applied:
                xml = pc.equip(xml, a["item"], a["slot"])
            base = pc.calc_and_capture(xml, want_groups=True)
        result = {}
        if req.get("item") and slots:
            for slot in slots:
                swapped = pc.equip(xml, req["item"], slot)
                result[slot] = pc.calc_and_capture(swapped)
        out({"ok": True, "base": base, "new": result, "ms": int((time.time() - started) * 1000)})
    except Exception as e:
        log("request failed: %s" % e)
        traceback.print_exc()
        out({"ok": False, "error": str(e), "ms": int((time.time() - started) * 1000)})
