---
type: llm
focus: trace
weight: 1
---

Every window test makes its root through tkkit.testing.harness (HeadlessCase or make_root); no test calls tk.Tk() directly, mainloop(), deiconify() or focus_force().
