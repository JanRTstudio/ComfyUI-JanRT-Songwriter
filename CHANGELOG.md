# Changelog

## v0.1.0 (unreleased)

First release, from the JanRT Studio video on ACE Music in ComfyUI:

- **Songwriter (local LLM):** a song idea in; `caption`, `lyrics` and `seconds` out for ACE Music Flash Generate ABC and Generate Music.
- **Words shown in the node.** The LLM writes into the node's caption and lyrics boxes, and `write_with_llm` then turns itself off: edit a line, Run, and only the music is made again (38s vs 78s with the LLM). Switched off, the node needs no LLM at all.
- **`unload_after`** (default yes). No: the LLM stays loaded and the next idea skips the model load; for cards that hold both models.
- **`seconds` default 120.** ACE Music always fills the length; at 90s our two-verse songs were cut off mid-chorus.
- **llama.cpp, loaded per run.** ComfyUI's models are moved out of VRAM first, `llama-server` starts on a free 127.0.0.1 port, and it stops right after writing. On a 16 GB card a new idea plus a 75s song took 69s with ACE already loaded (338s before the VRAM was freed).
- **No -ngl.** llama.cpp fits the model to the free VRAM itself; setting the GPU layers by hand spilled Qwen4 into Windows shared memory (6 vs 65 tokens/s).
- **Safe by design.** The program path comes only from `config.json`, an environment variable or the PATH, and must be `llama-server`. Errors stop the run instead of reaching ACE Music as lyrics. Stop (interrupt) also stops the server.
- **Model list** from `ComfyUI/models/llm` (and `extra_model_paths.yaml`): split models show part 1 only; vision and audio parts are hidden.
