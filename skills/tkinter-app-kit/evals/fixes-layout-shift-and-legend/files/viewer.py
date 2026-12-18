"""A small results viewer. It works, and three things about it annoy its users."""
import csv
import random
import time
import tkinter as tk
from tkinter import filedialog, ttk


class Viewer(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Results viewer")
        self.geometry("1100x700")
        self.rows = []

        left = ttk.Frame(self, padding=8)
        left.grid(row=0, column=0, sticky="ns")
        ttk.Button(left, text="Open csv...", command=self.open_file).grid(row=0, column=0, sticky="w")
        self.name = ttk.Label(left, text="No file")
        self.name.grid(row=1, column=0, sticky="w", pady=4)
        self.warning = ttk.Label(left, text="", foreground="#b00020", wraplength=260)
        self.count = ttk.Label(left, text="0 rows")
        self.count.grid(row=3, column=0, sticky="w")
        self.table = ttk.Treeview(left, columns=("id", "group", "x", "y"), show="headings", height=18)
        for key in ("id", "group", "x", "y"):
            self.table.heading(key, text=key)
            self.table.column(key, width=70)
        self.table.grid(row=4, column=0, sticky="nsew", pady=8)

        self.canvas = tk.Canvas(self, background="white", highlightthickness=0)
        self.canvas.grid(row=0, column=1, sticky="nsew")
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas.bind("<Configure>", lambda e: self.draw())

    def open_file(self):
        path = filedialog.askopenfilename(filetypes=[("csv", "*.csv")])
        if path:
            self.load(path)

    def load(self, path):
        self.name.config(text=path)
        rows, bad = [], 0
        with open(path, newline="") as fh:
            for rec in csv.DictReader(fh):
                time.sleep(0.0005)                      # the file is on a slow share
                try:
                    rows.append((rec["id"], rec["group"], float(rec["x"]), float(rec["y"])))
                except (KeyError, ValueError):
                    bad += 1
        self.rows = rows
        if bad:
            self.warning.config(text="%d rows could not be read and were left out" % bad)
            self.warning.grid(row=2, column=0, sticky="w", pady=4)
        else:
            self.warning.grid_remove()
        self.count.config(text="%d rows" % len(rows))
        self.table.delete(*self.table.get_children())
        for r in rows:
            self.table.insert("", "end", values=r)
        self.draw()

    def draw(self):
        c = self.canvas
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if not self.rows or w < 50 or h < 50:
            c.create_text(w / 2, h / 2, text="Open a csv file")
            return
        xs = [r[2] for r in self.rows]
        ys = [r[3] for r in self.rows]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        groups = sorted(set(r[1] for r in self.rows))
        colors = {}
        rnd = random.Random(1)
        for g in groups:
            colors[g] = "#%02x%02x%02x" % (rnd.randrange(40, 220), rnd.randrange(40, 220), rnd.randrange(40, 220))
        pad = 40
        for _id, g, x, y in self.rows:
            px = pad + (x - x0) / ((x1 - x0) or 1) * (w - 2 * pad)
            py = h - pad - (y - y0) / ((y1 - y0) or 1) * (h - 2 * pad)
            c.create_oval(px - 3, py - 3, px + 3, py + 3, fill=colors[g], outline="")
        size = max(8, int(w / 90))                      # texts grow with the window
        for i in range(21):
            v = x0 + (x1 - x0) * i / 20
            px = pad + (w - 2 * pad) * i / 20
            c.create_text(px, h - pad + 14, text="%.4f" % v, font=("Arial", size))
        c.create_rectangle(w - 170, pad, w - pad, pad + 18 * len(groups) + 10, fill="white", outline="gray")
        for i, g in enumerate(groups):
            c.create_oval(w - 160, pad + 10 + 18 * i, w - 150, pad + 20 + 18 * i, fill=colors[g], outline="")
            c.create_text(w - 142, pad + 15 + 18 * i, text=g, anchor="w", font=("Arial", size))


if __name__ == "__main__":
    Viewer().mainloop()
