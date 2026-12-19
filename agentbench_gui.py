#!/usr/bin/env python3
"""AgentBench desktop UI (Tkinter, stdlib only). Dark mode, grouped servers."""
import tkinter as tk
from tkinter import messagebox, ttk
import agentbench as ab

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AgentBench"); self.geometry("820x560")
        self.registry = ab.load_registry()
        style = ttk.Style(self)
        try: style.theme_use("clam")
        except tk.TclError: pass
        self.configure(bg="#1e1e1e")
        for name in ("TFrame", "TLabelframe"):
            style.configure(name, background="#1e1e1e")
        style.configure("TLabel", background="#1e1e1e", foreground="#e6e6e6")
        style.configure("TButton", background="#252526", foreground="#e6e6e6")
        style.configure("TLabelframe.Label", background="#1e1e1e", foreground="#e6e6e6")
        style.configure("Horizontal.TProgressbar", troughcolor="#252526", background="#0e639c")
        top = ttk.Frame(self); top.pack(fill="x", padx=8, pady=8)
        ttk.Button(top, text="Test all servers", command=self.test_all).pack(side="left", padx=2)
        ttk.Button(top, text="List local models", command=self.models).pack(side="left", padx=2)
        ttk.Button(top, text="Show run log", command=self.show_log).pack(side="left", padx=2)
        self.body = ttk.Frame(self); self.body.pack(fill="both", expand=True, padx=8)
        bottom = ttk.Frame(self); bottom.pack(fill="x", padx=8, pady=6)
        self.progress = ttk.Progressbar(bottom, mode="determinate", maximum=100)
        self.progress.pack(side="left", fill="x", expand=True)
        self.pct = tk.StringVar(value="0%"); ttk.Label(bottom, textvariable=self.pct, width=6).pack(side="left", padx=4)
        self.status = tk.StringVar(value="Test runs the real MCP handshake over stdio.")
        ttk.Label(self, textvariable=self.status).pack(fill="x", padx=8, pady=(0, 6))
        self.render({})
    def render(self, results):
        for w in self.body.winfo_children(): w.destroy()
        groups = {}
        for s in self.registry: groups.setdefault(s["transport"], []).append(s)
        for transport in sorted(groups):
            outer = ttk.Labelframe(self.body, text=f"Transport: {transport}"); outer.pack(fill="x", pady=4)
            for s in sorted(groups[transport], key=lambda x: x["name"]):
                row = ttk.Frame(outer); row.pack(fill="x", padx=6, pady=2)
                label = f"{s['name']}  -  {s['description']}"
                if s["name"] in results:
                    r = results[s["name"]]
                    label += "  [OK: " + ", ".join(r["tools"]) + "]" if r.get("ok") else "  [FAIL: " + str(r.get("error")) + "]"
                ttk.Label(row, text=label).pack(side="left")
                ttk.Button(row, text="Test", command=lambda s=s: self.test_one(s)).pack(side="right")
    def run_test(self, server):
        try: result = ab.test_server(server)
        except Exception as exc: result = {"server": server["name"], "ok": False, "error": str(exc)}
        ab.log_result(result)
        return result
    def test_one(self, server):
        self.progress["value"] = 50; self.pct.set("50%"); self.update_idletasks()
        result = self.run_test(server)
        self.progress["value"] = 100; self.pct.set("100%")
        self.status.set(f"{server['name']}: {'ok' if result['ok'] else 'failed'}")
        self.render({server["name"]: result})
    def test_all(self):
        results = {}
        total = len(self.registry)
        for i, s in enumerate(self.registry, 1):
            results[s["name"]] = self.run_test(s)
            pct = int(i * 100 / total); self.progress["value"] = pct; self.pct.set(f"{pct}%")
            self.status.set(f"{i}/{total}: {s['name']}"); self.update_idletasks()
        ok = sum(1 for r in results.values() if r["ok"])
        self.status.set(f"Done. {ok}/{total} servers passed.")
        self.render(results)
    def models(self):
        try: models = ab.list_models()
        except Exception as exc:
            messagebox.showinfo("AgentBench", f"Ollama not reachable: {exc}"); return
        self.status.set("Local models: " + (", ".join(models) if models else "none"))
    def show_log(self):
        entries = ab.read_log()
        text = "\n".join(f"{e['utc']}  {e['server']}  {'ok' if e.get('ok') else 'FAIL'}" for e in entries[-30:]) or "No runs yet."
        win = tk.Toplevel(self); win.title("Run log")
        txt = tk.Text(win, width=100, height=24); txt.insert("1.0", text); txt.pack(fill="both", expand=True)

if __name__ == "__main__":
    App().mainloop()
