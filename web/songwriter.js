// Songwriter: after the LLM writes, put its caption and lyrics into the node's own boxes and switch write_with_llm
// off, so the words stay, can be edited, and the next Run does not call the LLM again.
// prompt -> custom with an empty system_prompt box: put a copy of the built-in instructions there to edit.
import { app } from "../../scripts/app.js";

app.registerExtension({
  name: "JanRT.Songwriter",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== "JanRTSongwriter") return;
    const builtin = nodeData.input?.optional?.system_prompt?.[1]?.builtin ?? "";
    const find = (node, name) => node.widgets?.find(x => x.name === name);
    const set = (node, name, value) => { const x = find(node, name); if (x) { x.value = value; x.callback?.(value); } };

    const created = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const r = created?.apply(this, arguments);
      const mode = find(this, "prompt");
      if (mode) {
        const cb = mode.callback;
        mode.callback = (value, ...rest) => {
          const out = cb?.call(mode, value, ...rest);
          const box = find(this, "system_prompt");
          if (value === "custom" && box && !String(box.value ?? "").trim() && builtin) {
            box.value = builtin;
            box.callback?.(builtin);
            this.setDirtyCanvas(true, true);
          }
          return out;
        };
      }
      return r;
    };

    const executed = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (msg) {
      executed?.apply(this, arguments);
      const out = msg?.songwriter?.[0];
      if (!out) return;
      set(this, "caption", out.caption);
      set(this, "lyrics", out.lyrics);
      set(this, "write_with_llm", false);
      this.setDirtyCanvas(true, true);
    };
  },
});
