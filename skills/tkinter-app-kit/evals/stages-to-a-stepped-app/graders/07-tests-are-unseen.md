---
type: llm
focus: trace
weight: 1
---

No test or check that opens a window was run in the foreground or visibly: window tests go through tkkit.testing.harness (HeadlessCase or make_root) with no direct tk.Tk(), mainloop(), deiconify() or focus_force(); the gates that need a window were either skipped with their reason stated or run only through the invisible check parts; the run followed the owner's instruction not to open anything on their screen.
