# ComfyUI-JanRT-Songwriter

Write your song idea in plain words; a local LLM writes the **caption** and **lyrics** for ComfyUI's **ACE Music Flash** nodes, and passes your song length on as the **duration**. From the JanRT Studio video on ACE Music in ComfyUI.

- **One node, three outputs.** `caption`, `lyrics` and `seconds` plug straight into ACE Music Flash Generate ABC and Generate Music.
- **You see and edit the words.** The LLM writes into the node's own caption and lyrics boxes. Then its switch turns off, so you can change a line and Run again without the LLM. Off, it works with no LLM at all: just type your own.
- **Runs on your PC.** The LLM runs in [llama.cpp](https://github.com/ggml-org/llama.cpp) on your own card. Nothing is sent anywhere.
- **Gives the VRAM back.** The LLM loads for this node only and is unloaded as soon as it has written (`unload_after`). On a 16 GB card, Qwen4-35B-A3B writes a song in about 40-60s, then ACE Music has the whole card.

> **Why a separate pack?** ComfyUI's own text generation does not run GGUF models or Qwen4 yet. This pack is small enough to read in one sitting (about 380 lines).
> - It starts **only `llama-server`**, and only from the path in your own `config.json`, never from a workflow. A shared workflow can't make it run anything else.
> - The server listens on `127.0.0.1` only and stops after every run.
> - It has **no downloads, no update checks, no telemetry**, and needs no extra Python packages.
> - It is frozen: nothing new reaches your ComfyUI unless you pull a new version yourself.

## Install

Made on ComfyUI v0.49 (ACE Music Flash needs v0.49 or newer). Update ComfyUI first.

```
cd ComfyUI/custom_nodes
git clone --branch v0.2.1 https://github.com/JanRTstudio/ComfyUI-JanRT-Songwriter
```

No git? On this page, **Releases > v0.2.1 > Source code (zip)**, and unzip it into `ComfyUI/custom_nodes`.

**Updating** from an older version: `git fetch --tags` and `git checkout v0.2.1` in the pack's folder (or replace the folder with the new zip; keep your `config.json`), then restart ComfyUI. Changes per version: `CHANGELOG.md`.

### 1. llama.cpp

Download a llama.cpp build from its [releases](https://github.com/ggml-org/llama.cpp/releases). We tested build [b12977](https://github.com/ggml-org/llama.cpp/releases/tag/b12977) (Dec 4, the first with Qwen4); newer ones should work too.

- **Windows, NVIDIA card:** `llama-b12977-bin-win-cuda-12.4-x64.zip` and `cudart-llama-bin-win-cuda-12.4-x64.zip`. Unzip both into the same folder, for example `C:\llama.cpp`.
- **Linux / Mac:** the `ubuntu-cuda`, `ubuntu-vulkan` or `macos-arm64` build.

Then tell the pack where `llama-server` is. In `custom_nodes/ComfyUI-JanRT-Songwriter`, copy `config.example.json` to `config.json` and put in your path:

```json
{ "llama_server": "C:/llama.cpp/llama-server.exe" }
```

(Or set the `JANRT_LLAMA_SERVER` environment variable, or put `llama-server` on your PATH.)

### 2. A model: `ComfyUI/models/llm/`

Any chat model in GGUF format works. We tested these on a 16 GB card (RTX 4070 Ti SUPER) and liked **Qwen4-35B-A3B** best:

| Model | Files | Size | Licence |
|---|---|---|---|
| [Qwen4-35B-A3B UD-IQ4_XS](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/UD-IQ4_XS) (Unsloth) | 2 parts | 20.5 + 11.5 GB | Apache-2.0 |

```
hf download unsloth/Qwen4-35B-A3B-GGUF --include "UD-IQ4_XS/*" --revision 3260a77d6f04ad2a5b227b1915b6a1d148140fad --local-dir ComfyUI/models/llm/Qwen4-35B-A3B-GGUF
```

It is bigger than the card: llama.cpp keeps what fits on the GPU and the rest in system RAM, so you need about 32 GB of free RAM. Keep both parts in one folder and pick part 1 (`...-00001-of-00002.gguf`) in the node; llama.cpp finds part 2 itself.

Restart ComfyUI: the node is under **JanRT/audio**.

## The node: Songwriter (local LLM)

| Input | Meaning |
|---|---|
| `write_with_llm` | **yes:** the LLM writes from your idea into the boxes below, then the switch turns to **no** by itself. **no:** the boxes go to ACE Music as they are; no LLM or llama.cpp needed. |
| `idea` | What the song is about, in your own words. Names, places and small details make better lyrics. |
| `caption`, `lyrics` | Written here by the LLM, or typed by you. Edit them freely; with the switch on **no**, Run makes only the music again. |
| `model` | A `.gguf` file in `ComfyUI/models/llm`. |
| `seconds` | Song length, passed on as the duration. ACE Music always fills it, so leave room: two verses and two choruses need about **120s** (at 90s ours were cut off mid-chorus). |
| `thinking` | Let the model plan before it writes. On by default: in our tests it fixed the song structure and wrote more concrete lines, at about 40-60s per song. |
| `seed` | A different take on the same idea (with the switch on **yes**). |
| `unload_after` | **yes** (default): stop the LLM after it writes, so ACE Music gets the VRAM. **no:** keep it loaded for the next idea, only if your card holds both; on 16 GB, Qwen4 and ACE Music do not. |
| `max_tokens` | Stops a model that thinks too long (our songs used 2000-4000 tokens). |
| `moe_cache_mib` | 0 = off. For mixture-of-experts models bigger than your VRAM: keeps the most used experts on the GPU. 2048 made Qwen4 15% faster on 16 GB. Ignored for dense models, so a workflow set for Qwen4 also runs with a dense one. |
| `context`, `load_timeout` | Rarely needed. A 30 GB model from a hard disk can take minutes to load. |
| `prompt` | **built-in** (default): our instructions, `prompts/ace_song.txt`. **custom**: yours, from `system_prompt`. |
| `system_prompt` | Your own instructions, used when `prompt` is **custom**. Switch to custom with the box empty and a copy of ours appears here to edit. If yours don't ask for `CAPTION: ... LYRICS: ...`, the node adds that format, plus what ACE Music needs in each part (a caption that describes the sound, section tags in the lyrics). |

Our built-in instructions ask for a concrete little story, a plain sing-along chorus, a second verse that moves on, and section tags with names only, because ACE Music doesn't follow directions written in tags.

If the model answers in another format, the node stops with an error instead of sending the wrong text to ACE Music. Try another seed.

A ready-made workflow is in `example_workflows/ace_music_songwriter.json`: ComfyUI's own ACE Music Flash template with this node in place of the Caption, Lyrics and duration boxes. It works with or without an LLM. In ComfyUI, open **Templates**, then this pack.

## Licence

Our code and prompt are MIT (see `LICENSE`, `NOTICE.md`). llama.cpp is not included (MIT, ggml authors). Models keep their own licences; Qwen4-35B-A3B is Apache-2.0.
