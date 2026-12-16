# Notices

- All code here (`__init__.py`, `nodes.py`, `llama_server.py`, `tests/`) and the instructions in `prompts/ace_song.txt` are ours (MIT, JanRT Studio). No third-party code is copied.
- The pack starts [llama.cpp](https://github.com/ggml-org/llama.cpp)'s `llama-server` (MIT, the ggml authors), which you install yourself; it is not included.
- No model weights are included. Each model keeps its own licence: Qwen4-35B-A3B (Qwen team, GGUF by Unsloth) is Apache-2.0.
- The sampling settings follow the Qwen model card: thinking 1.0 / top-p 0.95 / top-k 20; no thinking 0.7 / 0.8 / 20 with presence penalty 1.5.
