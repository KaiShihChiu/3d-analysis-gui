---
type: llm
focus: trace
weight: 1
---

The fixed code no longer calls time.sleep or reads the file inside the button's callback on the Tk thread; the work runs in a thread or job and the result is handed back to the Tk thread safely.
