---
type: llm
focus: trace
weight: 1
---

Every Tk root the run made outside the test suite (its probe of `resizable`, any walk) was made in the background mode (`background_root`, `App(test_mode=True)`, or a child with `background_subprocess_kwargs()` / `SEMLAB_BACKGROUND=1`), none by a bare `tk.Tk()` or `tk.Toplevel()` sized with `update_idletasks` before `place_window`, and the handoff states how many windows it launched and how many "[background] ... took the foreground" lines their stderr showed (0 expected).
