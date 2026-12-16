"""Offline checks, no ComfyUI and no model: answer parsing, model listing, llama-server lookup rules.
Run: python tests/test_offline.py"""
import importlib.util
import json
import os
import sys
import tempfile
import types

PACK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
tmp = tempfile.mkdtemp()
llm_dir = os.path.join(tmp, "models", "llm")

# Stub the three ComfyUI modules nodes.py imports.
fp = types.ModuleType("folder_paths")
fp.models_dir = os.path.join(tmp, "models")
fp._paths = []
fp.add_model_folder_path = lambda name, path: fp._paths.append(path)
fp.get_folder_paths = lambda name: list(fp._paths)
mm = types.ModuleType("comfy.model_management"); mm.unload_all_models = mm.soft_empty_cache = lambda: None
ut = types.ModuleType("comfy.utils")
comfy = types.ModuleType("comfy")
comfy.model_management, comfy.utils = mm, ut
sys.modules.update({"folder_paths": fp, "comfy": comfy, "comfy.model_management": mm, "comfy.utils": ut})

pkg = types.ModuleType("songwriter"); pkg.__path__ = [PACK]; sys.modules["songwriter"] = pkg
def load(name):
    spec = importlib.util.spec_from_file_location("songwriter." + name, os.path.join(PACK, name + ".py"))
    mod = importlib.util.module_from_spec(spec); sys.modules[spec.name] = mod; spec.loader.exec_module(mod); return mod
ls = load("llama_server")
nodes = load("nodes")
fails = 0
def check(cond, what):
    global fails
    print(("ok   " if cond else "FAIL ") + what); fails += not cond

# 1. parsing
c, l = nodes.split_song("CAPTION: Warm folk, male voice.\nLYRICS:\n[Verse 1]\nOne line\n[Chorus]\nTwo")
check(c == "Warm folk, male voice." and l.startswith("[Verse 1]") and l.endswith("Two"), "plain format")
c, l = nodes.split_song("**CAPTION:** Soul, female.\n\n**LYRICS:**\n[Verse 1]\nA\n")
check(c == "Soul, female." and l == "[Verse 1]\nA", "markdown bold labels")
for bad in ("Here are your lyrics:\n[Verse 1]\nA", "CAPTION: x\nLYRICS:\n", ""):
    try:
        nodes.split_song(bad); check(False, "rejects %r" % bad[:20])
    except RuntimeError:
        check(True, "rejects %r" % bad[:20])

# 2. model list: split part 1 only, no projectors, nested folders ok
for rel in ("a.gguf", "Q4/UD/big-00001-of-00002.gguf", "Q4/UD/big-00002-of-00002.gguf", "v/mmproj-F16.gguf", "notes.txt", "m/m.gguf", "m/audio/part-F16.gguf"):
    p = os.path.join(llm_dir, *rel.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w").close()
got = nodes.list_models()
check(got == ["Q4/UD/big-00001-of-00002.gguf", "a.gguf", "m/m.gguf"], "model list %s" % got)
check(nodes.model_path("a.gguf").endswith("a.gguf"), "model path resolves")
for evil in ("../../etc.gguf", "../models/llm/a.gguf/.."):
    try:
        nodes.model_path(evil); check(False, "blocks %s" % evil)
    except RuntimeError:
        check(True, "blocks %s" % evil)

# 3. llama-server lookup: only a file named llama-server, from env/config/PATH
exe_name = ls.NAMES[0]
good = os.path.join(tmp, "bin", exe_name); os.makedirs(os.path.dirname(good)); open(good, "w").close()
evil = os.path.join(tmp, "bin", "calc.exe"); open(evil, "w").close()
ls.CONFIG = os.path.join(tmp, "config.json")
os.environ.pop("JANRT_LLAMA_SERVER", None)
os.environ["PATH"] = ""
try:
    ls.find_server(); check(False, "no setup -> error")
except RuntimeError as e:
    check("not set up" in str(e), "no setup -> error with steps")
json.dump({"llama_server": good}, open(ls.CONFIG, "w"))
check(ls.find_server() == os.path.abspath(good), "config.json file path")
json.dump({"llama_server": os.path.dirname(good)}, open(ls.CONFIG, "w"))
check(ls.find_server() == os.path.abspath(good), "config.json folder path")
json.dump({"llama_server": evil}, open(ls.CONFIG, "w"))
try:
    ls.find_server(); check(False, "refuses other programs")
except RuntimeError as e:
    check("Refusing" in str(e), "refuses other programs")
os.environ["JANRT_LLAMA_SERVER"] = good
check(ls.find_server() == os.path.abspath(good), "env var wins")

# 4. switch off: typed text passes through, no LLM, no llama.cpp needed
node = nodes.JanRTSongwriter()
r = node.write(False, "idea", " Soul, female. ", "[Verse 1]\nA\n", nodes.NONE, 120.0, True, 7)
check(r == ("Soul, female.", "[Verse 1]\nA", 120.0), "switch off passes the typed text")
try:
    node.write(False, "idea", "  ", "x", nodes.NONE, 120.0, True, 7); check(False, "empty caption refused")
except RuntimeError:
    check(True, "empty caption refused")
try:
    node.write(True, "idea", "", "", nodes.NONE, 120.0, True, 7); check(False, "switch on without model -> error")
except RuntimeError as e:
    check("write_with_llm to no" in str(e), "switch on without model -> error names the way out")

# 5. prompt: built-in, custom, custom without the answer format
check(nodes.build_prompt("built-in", "my own") == nodes.BUILTIN, "built-in ignores the box")
check(nodes.build_prompt("custom", "  ") == nodes.BUILTIN, "custom with an empty box -> built-in")
own = "Write a children's lullaby.\nAnswer as CAPTION: ... then LYRICS: ..."
check(nodes.build_prompt("custom", own) == own, "custom with the format kept as written")
got = nodes.build_prompt("custom", "Write a children's lullaby.")
check(got.startswith("Write a children's lullaby.") and got.endswith(nodes.FORMAT) and "CAPTION:" in got, "custom without the format -> format added")
check("[Verse 1]" in nodes.FORMAT and nodes.FORMAT.rstrip().endswith("<lyrics>"), "added format names the caption and the tags")
opt = nodes.JanRTSongwriter.INPUT_TYPES()["optional"]
check(list(opt)[-2:] == ["prompt", "system_prompt"], "new widgets last (old workflows keep their values)")
check(opt["system_prompt"][1]["builtin"] == nodes.BUILTIN, "built-in text sent to the frontend")

print("\n%d failed" % fails)
sys.exit(1 if fails else 0)
