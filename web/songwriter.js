// Songwriter: after the LLM writes, put its caption and lyrics into the node's own boxes and switch write_with_llm
// off, so the words stay, can be edited, and the next Run does not call the LLM again.
import { app } from "../../scripts/app.js";

app.registerExtension({
  name: "JanRT.Songwriter",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData.name !== "JanRTSongwriter") return;
    const executed = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (msg) {
      executed?.apply(this, arguments);
      const out = msg?.songwriter?.[0];
      if (!out) return;
      const w = name => this.widgets?.find(x => x.name === name);
      const set = (name, value) => { const x = w(name); if (x) { x.value = value; x.callback?.(value); } };
      set("caption", out.caption);
      set("lyrics", out.lyrics);
      set("write_with_llm", false);
      this.setDirtyCanvas(true, true);
    };
  },
});
