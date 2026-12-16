"""ComfyUI-JanRT-Songwriter: a song idea in, a caption and lyrics for ACE Music out, written by a local LLM that
llama.cpp runs, shown in the node to edit. A small node by JanRT Studio: no downloads, no extra Python packages,
no network except 127.0.0.1."""
from .nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

WEB_DIRECTORY = "./web"
__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
