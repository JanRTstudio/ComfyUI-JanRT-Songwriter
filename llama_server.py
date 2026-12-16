"""Start llama.cpp's llama-server for one request, stream the answer, stop it again.

Safety: the program path never comes from a workflow. It is read from the JANRT_LLAMA_SERVER environment
variable, this pack's config.json, or the PATH, and its file name must be llama-server. The server listens on
127.0.0.1 only, on a free port, and is stopped after every run so ACE Music gets the VRAM back.
"""
import atexit
import collections
import json
import os
import shutil
import socket
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "config.json")
NAMES = ("llama-server.exe", "llama-server") if os.name == "nt" else ("llama-server",)
SETUP_HINT = ("Install llama.cpp (https://github.com/ggml-org/llama.cpp/releases) and tell this pack where llama-server is: "
              "copy config.example.json to config.json in custom_nodes/ComfyUI-JanRT-Songwriter and put the full path in it, "
              "or set the JANRT_LLAMA_SERVER environment variable, or put llama-server on your PATH. Then restart ComfyUI.")


# GGUF value types with a fixed size (struct formats); 8 = string, 9 = array.
GGUF_FIXED = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}


def gguf_expert_count(path):
    """Experts per layer from the model's GGUF header (<arch>.expert_count): 0 for a dense model, None if the header
    can't be read. Reads only the metadata at the start of the file; part 1 of a split model holds it."""
    try:
        with open(path, "rb") as f:
            def num(fmt):
                return struct.unpack(fmt, f.read(struct.calcsize(fmt)))[0]

            def skip(t):
                if t in GGUF_FIXED:
                    f.seek(struct.calcsize(GGUF_FIXED[t]), 1)
                elif t == 8:
                    f.seek(num("<Q"), 1)
                elif t == 9:
                    item, n = num("<I"), num("<Q")
                    if item in GGUF_FIXED:
                        f.seek(struct.calcsize(GGUF_FIXED[item]) * n, 1)
                    else:
                        for _ in range(n):
                            skip(item)
                else:
                    raise ValueError("unknown GGUF value type %d" % t)

            if f.read(4) != b"GGUF" or num("<I") < 2:
                return None
            num("<Q")  # tensor count
            arch, counts = None, {}
            for _ in range(num("<Q")):
                key = f.read(num("<Q")).decode("utf-8", "replace")
                t = num("<I")
                if key == "general.architecture" and t == 8:
                    arch = f.read(num("<Q")).decode("utf-8", "replace")
                elif key.endswith(".expert_count") and t in GGUF_FIXED:
                    counts[key] = num(GGUF_FIXED[t])
                else:
                    skip(t)
            return int(counts.get(arch + ".expert_count", 0)) if arch else None
    except (OSError, ValueError, struct.error):
        return None


def find_server():
    """Return the llama-server path, or raise with setup steps."""
    candidates = [os.environ.get("JANRT_LLAMA_SERVER", "")]
    try:
        with open(CONFIG, "r", encoding="utf-8") as f:
            candidates.append(str(json.load(f).get("llama_server", "")))
    except FileNotFoundError:
        pass
    except (ValueError, OSError) as e:
        raise RuntimeError("config.json could not be read (%s). %s" % (e, SETUP_HINT))
    candidates += [shutil.which(n) or "" for n in NAMES]
    for c in candidates:
        c = c.strip().strip('"')
        if not c:
            continue
        if os.path.isdir(c):  # a folder is fine: look for the program inside it
            c = next((os.path.join(c, n) for n in NAMES if os.path.isfile(os.path.join(c, n))), c)
        if os.path.basename(c).lower() not in NAMES:
            raise RuntimeError("Refusing to start '%s': the program must be llama-server. %s" % (c, SETUP_HINT))
        if os.path.isfile(c):
            return os.path.abspath(c)
        raise RuntimeError("llama-server not found at '%s'. %s" % (c, SETUP_HINT))
    raise RuntimeError("llama-server is not set up. " + SETUP_HINT)


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Server:
    """One llama-server process. get_server() reuses it while the model and settings stay the same."""

    def __init__(self, model_path, context=16384, moe_cache_mib=0):
        self.key = (model_path, int(context), int(moe_cache_mib))
        self.exe = find_server()
        self.port = _free_port()
        self.cmd = [self.exe, "-m", model_path, "--host", "127.0.0.1", "--port", str(self.port),
                    "-c", str(int(context)), "-np", "1", "--jinja", "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0"]
        # No -ngl: llama.cpp then fits the model to free VRAM itself and keeps MoE experts in system RAM.
        # Setting -ngl turns that off; on Windows the overflow spills into shared memory (6 vs 65 tok/s, Qwen4 on 16 GB).
        # The MoE cache is for mixture-of-experts models only: llama.cpp stops on a dense model ("MoE cache requires a
        # MoE model"), e.g. the example workflow's 2048 with Qwen3.8-27B picked. Left out when the header shows no experts.
        if moe_cache_mib > 0:
            if gguf_expert_count(model_path) == 0:
                print("[JanRT Songwriter] %s is not a MoE model: moe_cache_mib ignored." % os.path.basename(model_path))
            else:
                self.cmd += ["--moe-cache-mib", str(int(moe_cache_mib))]
        self.proc = None
        self.log = collections.deque(maxlen=40)

    def log_tail(self, n=15):
        return "\n".join(list(self.log)[-n:])

    def _drain(self):
        for line in iter(self.proc.stdout.readline, ""):
            self.log.append(line.rstrip())

    def start(self, timeout, interrupted):
        self.proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                     encoding="utf-8", errors="replace", bufsize=1, cwd=os.path.dirname(self.exe),
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        _running.add(self)
        threading.Thread(target=self._drain, daemon=True).start()
        deadline = time.time() + timeout
        while time.time() < deadline:
            interrupted()
            if self.proc.poll() is not None:
                raise RuntimeError("llama-server stopped while loading the model:\n" + self.log_tail())
            try:
                with urllib.request.urlopen("http://127.0.0.1:%d/health" % self.port, timeout=2) as r:
                    if r.status == 200:
                        return
            except (urllib.error.URLError, OSError):
                pass
            time.sleep(0.5)
        raise RuntimeError("llama-server did not finish loading in %ds:\n%s" % (timeout, self.log_tail()))

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        _running.discard(self)

    def chat(self, body, interrupted, on_token):
        """POST a streamed chat request. Returns (answer, finish_reason)."""
        body = dict(body, stream=True)
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % self.port,
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        answer, finish = [], None
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                for raw in r:
                    interrupted()
                    line = raw.decode("utf-8", "replace").strip()
                    if not line.startswith("data:") or line == "data: [DONE]":
                        continue
                    choice = (json.loads(line[5:]).get("choices") or [{}])[0]
                    delta = choice.get("delta") or {}
                    if delta.get("content"):
                        answer.append(delta["content"])
                    if delta.get("content") or delta.get("reasoning_content") or delta.get("reasoning"):
                        on_token()
                    finish = choice.get("finish_reason") or finish
        except urllib.error.HTTPError as e:
            raise RuntimeError("llama-server refused the request (%s): %s" % (e.code, e.read()[:500].decode("utf-8", "replace")))
        return "".join(answer), finish

_running = set()


def get_server(model_path, context, moe_cache_mib):
    """The server kept from the last run if it has the same model and settings, else a new (not started) one."""
    key = (model_path, int(context), int(moe_cache_mib))
    for s in list(_running):
        if s.key == key and s.alive():
            return s
        s.stop()
    return Server(model_path, context, moe_cache_mib)
atexit.register(lambda: [s.stop() for s in list(_running)])
