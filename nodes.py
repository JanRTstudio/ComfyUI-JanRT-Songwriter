"""Songwriter: a song idea in, a caption and lyrics for ACE Music out, written by a local LLM through llama.cpp."""
import os
import re

import comfy.model_management
import comfy.utils
import folder_paths

from .llama_server import get_server

folder_paths.add_model_folder_path("llm", os.path.join(folder_paths.models_dir, "llm"))
PROMPT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prompts", "ace_song.txt")
SPLIT = re.compile(r"-(\d{5})-of-\d{5}\.gguf$", re.IGNORECASE)
NONE = "<put .gguf models in ComfyUI/models/llm>"
with open(PROMPT_FILE, "r", encoding="utf-8") as _f:
    BUILTIN = _f.read().strip()
# Added to a custom prompt that does not ask for CAPTION / LYRICS: the format the parser needs, and what ACE Music needs in
# each part (2026-12-15: a lullaby prompt with the format line alone got a song title as its caption and no section tags).
FORMAT = """ACE Music sings your answer. The caption describes the sound, not the story: genre, vocal (male or female, its texture), 3-5 instruments, mood. The lyrics have section tags with names only, like [Verse 1] and [Chorus], each on its own line.

Answer in exactly this format and nothing else:
CAPTION: <caption>
LYRICS:
<lyrics>"""


def build_prompt(mode, text):
    """The system prompt for a run: ours, or the user's own with our answer format added if it does not name it."""
    text = (text or "").strip()
    if mode != "custom" or not text:
        return BUILTIN
    if not (re.search(r"caption\s*:", text, re.IGNORECASE) and re.search(r"lyrics\s*:", text, re.IGNORECASE)):
        text += "\n\n" + FORMAT
    return text


def list_models():
    """GGUF models under models/llm. Split models show only part 1 (llama.cpp finds the rest); vision projectors are hidden."""
    found = set()
    for base in folder_paths.get_folder_paths("llm"):
        for root, _dirs, files in os.walk(base, followlinks=True):
            for name in files:
                low = name.lower()
                part = SPLIT.search(name)
                if not low.endswith(".gguf") or "mmproj" in low or (part and int(part.group(1)) != 1):
                    continue
                rel = os.path.relpath(os.path.join(root, name), base).replace(os.sep, "/")
                # Main models sit in the folder or one below it; deeper files are a model's own parts (audio, vision,
                # encoders). Part 1 of a split model may sit two down (Model-GGUF/UD-IQ4_XS/...-00001-of-00002.gguf).
                if rel.count("/") <= (2 if part else 1):
                    found.add(rel)
    return sorted(found) or [NONE]


def model_path(name):
    """Full path of a listed model, only inside the llm folders."""
    for base in folder_paths.get_folder_paths("llm"):
        base = os.path.realpath(base)
        full = os.path.realpath(os.path.join(base, *name.split("/")))
        if full.startswith(base + os.sep) and os.path.isfile(full):
            return full
    raise RuntimeError("Model '%s' was not found in ComfyUI/models/llm. Put the .gguf file there and press R to refresh." % name)


def split_song(text):
    """'CAPTION: ... LYRICS: ...' -> (caption, lyrics). Raises when the model did not follow the format."""
    m = re.search(r"\**caption\**\s*:\**\s*(.*?)\s*\**lyrics\**\s*:\**\s*(.*)", text, re.IGNORECASE | re.DOTALL)
    if not m or not m.group(1).strip() or not m.group(2).strip():
        raise RuntimeError("The model did not answer as 'CAPTION: ... LYRICS: ...', so there is nothing safe to sing. "
                           "Try another seed. Its answer began:\n" + text[:400])
    lyrics = m.group(2).strip().strip("`").strip()
    return m.group(1).strip(), lyrics


class JanRTSongwriter:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "write_with_llm": ("BOOLEAN", {"default": True, "label_on": "yes: write new words from the idea", "label_off": "no: use the text below",
                                               "tooltip": "Yes: the LLM writes the caption and lyrics from your idea and puts them in the boxes below; "
                                                          "then this switches itself to no, so your words stay and you can edit them. "
                                                          "No: the boxes below go straight to ACE Music; no LLM or llama.cpp needed."}),
                "idea": ("STRING", {"multiline": True, "default": "A folk song about my dad's old pickup truck, the summer before I left home.",
                                    "tooltip": "What the song is about, in your own words. Names, places and small details help."}),
                "caption": ("STRING", {"multiline": True, "default": "",
                                       "tooltip": "The sound: genre, voice, instruments, mood. Written here by the LLM, or type your own."}),
                "lyrics": ("STRING", {"multiline": True, "default": "",
                                      "tooltip": "Lyrics with [Verse] / [Chorus] tags on their own lines. Written here by the LLM, or type your own. Empty = instrumental."}),
                "model": (list_models(), {"tooltip": "A .gguf model in ComfyUI/models/llm. We tested Qwen4-35B-A3B; for a split model pick part 1."}),
                "seconds": ("FLOAT", {"default": 120.0, "min": 10.0, "max": 600.0, "step": 1.0,
                                      "tooltip": "Song length. ACE Music always fills it, so leave room: two verses and two choruses need about 120s "
                                                 "(at 90s ours were cut off mid-chorus). It goes on to Generate Music's duration."}),
                "thinking": ("BOOLEAN", {"default": True, "tooltip": "Let the model plan before it writes. Better lyrics in our tests, about 40-60s per song."}),
                "seed": ("INT", {"default": 7, "min": 0, "max": 0xffffffffffffffff, "control_after_generate": True}),
            },
            "optional": {
                "unload_after": ("BOOLEAN", {"default": True, "advanced": True,
                                             "tooltip": "Yes: stop the LLM after it writes, so ACE Music gets the VRAM. No: keep it loaded for the next idea; "
                                                        "only if your card holds both (on 16 GB, Qwen4 and ACE Music do not)."}),
                "max_tokens": ("INT", {"default": 8192, "min": 512, "max": 32768, "step": 256, "advanced": True,
                                       "tooltip": "Stops a run that thinks too long. Our songs used 2000-4000 tokens."}),
                "context": ("INT", {"default": 16384, "min": 4096, "max": 131072, "step": 1024, "advanced": True}),
                "moe_cache_mib": ("INT", {"default": 0, "min": 0, "max": 16384, "step": 256, "advanced": True,
                                          "tooltip": "0 = off. For MoE models bigger than your VRAM: keeps the most used experts on the GPU. "
                                                     "2048 made Qwen4-35B-A3B 15% faster on a 16 GB card. Ignored for dense models. Needs a recent llama.cpp."}),
                "load_timeout": ("INT", {"default": 600, "min": 30, "max": 3600, "advanced": True,
                                         "tooltip": "Seconds to wait for the model to load. A 30 GB model from a hard disk can take minutes."}),
                "prompt": (["built-in", "custom"], {"default": "built-in",
                                                    "tooltip": "built-in: our songwriting instructions (prompts/ace_song.txt). custom: your own, "
                                                               "from the system_prompt box below; switching to custom puts a copy of ours there to edit."}),
                "system_prompt": ("STRING", {"multiline": True, "default": "", "builtin": BUILTIN,
                                             "placeholder": "Used when prompt is custom. Switch prompt to custom to start from a copy of the built-in instructions.",
                                             "tooltip": "Your own instructions for the LLM, used when prompt is custom. If they don't ask for "
                                                        "'CAPTION: ... LYRICS: ...', the node adds that format line, so the answer can still be read."}),
            },
        }

    RETURN_TYPES = ("STRING", "STRING", "FLOAT")
    RETURN_NAMES = ("caption", "lyrics", "seconds")
    OUTPUT_TOOLTIPS = ("The sound of the song: genre, voice, instruments, mood. Connect to caption.",
                       "The lyrics with [Verse] and [Chorus] tags. Connect to lyrics.",
                       "The song length you set. Connect to duration.")
    FUNCTION = "write"
    CATEGORY = "JanRT/audio"
    DESCRIPTION = ("Writes a caption and lyrics for ACE Music from your song idea, with a local LLM run by llama.cpp, and shows them "
                   "in the node to edit. Switch write_with_llm off to use your own words without any LLM. The model is unloaded "
                   "after it writes, so the music model gets the VRAM back.")

    def write(self, write_with_llm, idea, caption, lyrics, model, seconds, thinking, seed, unload_after=True, max_tokens=8192,
              context=16384, moe_cache_mib=0, load_timeout=600, prompt="built-in", system_prompt=""):
        if not write_with_llm:
            if not caption.strip():
                raise RuntimeError("The caption is empty. Type one, or switch write_with_llm to yes to have the LLM write it.")
            return (caption.strip(), lyrics.strip(), float(seconds))
        if model == NONE:
            raise RuntimeError("No model found. Put a .gguf model in ComfyUI/models/llm and press R, "
                               "or switch write_with_llm to no and type your own caption and lyrics.")
        if not idea.strip():
            raise RuntimeError("Write a song idea first.")
        system_prompt = build_prompt(prompt, system_prompt)
        # Sampling from the Qwen model card: thinking 1.0 / 0.95 / 20; no thinking 0.7 / 0.8 / 20 + presence 1.5.
        sampling = (dict(temperature=1.0, top_p=0.95, top_k=20, min_p=0.0) if thinking else
                    dict(temperature=0.7, top_p=0.8, top_k=20, min_p=0.0, presence_penalty=1.5))
        body = dict(messages=[{"role": "system", "content": system_prompt.strip()},
                              {"role": "user", "content": "%s (about %d seconds)" % (idea.strip(), round(seconds))}],
                    seed=seed % 2**32, max_tokens=max_tokens, chat_template_kwargs={"enable_thinking": bool(thinking)}, **sampling)

        interrupted = comfy.model_management.throw_exception_if_processing_interrupted
        bar = comfy.utils.ProgressBar(max_tokens)
        count = [0]

        def on_token():
            count[0] += 1
            if count[0] % 16 == 0:
                bar.update_absolute(count[0])

        server = get_server(model_path(model), context, moe_cache_mib)
        try:
            if not server.alive():
                # llama.cpp fits the model to the VRAM that is free when it starts. A music model still loaded from the
                # last song took that room: Qwen4 then ran 338s instead of 88s on 16 GB (2026-12-14). Free it first.
                comfy.model_management.unload_all_models()
                comfy.model_management.soft_empty_cache()
                server.start(load_timeout, interrupted)
            text, finish = server.chat(body, interrupted, on_token)
        except BaseException:
            server.stop()
            raise
        if unload_after:
            server.stop()
        if finish == "length":
            raise RuntimeError("The model used all %d max_tokens before it finished. Raise max_tokens, or turn thinking off." % max_tokens)
        caption, lyrics = split_song(text)
        # The node's script puts the words into the caption / lyrics boxes and turns write_with_llm off.
        return {"ui": {"songwriter": [{"caption": caption, "lyrics": lyrics}]}, "result": (caption, lyrics, float(seconds))}


NODE_CLASS_MAPPINGS = {"JanRTSongwriter": JanRTSongwriter}
NODE_DISPLAY_NAME_MAPPINGS = {"JanRTSongwriter": "Songwriter (local LLM)"}
