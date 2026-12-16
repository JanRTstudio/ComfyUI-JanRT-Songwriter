# Changelog

## v0.2.1

- **`moe_cache_mib` no longer stops dense models.** llama.cpp refuses the MoE cache for a model without experts ("MoE cache requires a MoE model") and quit while loading. The example workflow sets 2048 for Qwen4-35B-A3B, so picking a dense model there (Qwen3.8-27B) failed. The node now reads the expert count from the model file's header and leaves the cache out for dense models; MoE models get it as before.

## v0.2.0

- **Your own instructions, beside ours.** New `prompt` switch: **built-in** (ours, `prompts/ace_song.txt`) or **custom**. On custom, the node's new `system_prompt` box is used; switching to custom with the box empty puts a copy of ours there to edit.
- **The answer format is kept.** If your instructions don't ask for `CAPTION: ... LYRICS: ...`, the node adds a short block: that format, a caption that describes the sound, and section tags in the lyrics. Without it, a lullaby prompt got a song title as its caption and no tags.
- **Old workflows load unchanged.** The two new widgets come last, so v0.1.0 workflows keep their values and open on **built-in**. `system_prompt` used to be a wire-only input; a wire into it still works, but now only with `prompt` on **custom**.

## v0.1.0

First release, from the JanRT Studio video on ACE Music in ComfyUI:

- **Songwriter (local LLM):** a song idea in; `caption`, `lyrics` and `seconds` out for ACE Music Flash Generate ABC and Generate Music.
- **Words shown in the node.** The LLM writes into the node's caption and lyrics boxes, and `write_with_llm` then turns itself off: edit a line, Run, and only the music is made again (38s vs 78s with the LLM). Switched off, the node needs no LLM at all.
- **`unload_after`** (default yes). No: the LLM stays loaded and the next idea skips the model load; for cards that hold both models.
- **`seconds` default 120.** ACE Music always fills the length; at 90s our two-verse songs were cut off mid-chorus.
- **llama.cpp, loaded per run.** ComfyUI's models are moved out of VRAM first, `llama-server` starts on a free 127.0.0.1 port, and it stops right after writing. On a 16 GB card a new idea plus a 75s song took 69s with ACE already loaded (338s before the VRAM was freed).
- **No -ngl.** llama.cpp fits the model to the free VRAM itself; setting the GPU layers by hand spilled Qwen4 into Windows shared memory (6 vs 65 tokens/s).
- **Safe by design.** The program path comes only from `config.json`, an environment variable or the PATH, and must be `llama-server`. Errors stop the run instead of reaching ACE Music as lyrics. Stop (interrupt) also stops the server.
- **Model list** from `ComfyUI/models/llm` (and `extra_model_paths.yaml`): split models show part 1 only; vision and audio parts are hidden.
