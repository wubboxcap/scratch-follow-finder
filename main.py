import json
import fnmatch
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, ttk

import scratchattach as sa

from scratchCookies import get_scratch_session


def system_is_dark() -> bool:
    """Read the current OS appearance without adding a theme dependency."""
    try:
        if sys.platform == "darwin":
            result = subprocess.run(
                ["defaults", "read", "-g", "AppleInterfaceStyle"],
                capture_output=True, text=True, timeout=1,
            )
            return result.stdout.strip().lower() == "dark"
        if sys.platform == "win32":
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
            )
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        result = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
            capture_output=True, text=True, timeout=1,
        )
        return "dark" in result.stdout.lower()
    except Exception:
        return False


def excluded(username: str, rules: list[tuple[str, str]]) -> bool:
    for kind, value in rules:
        if kind == "regex":
            if re.search(value, username, re.IGNORECASE):
                return True
        elif kind == "glob":
            if fnmatch.fnmatchcase(username.lower(), value.lower()):
                return True
        elif value.lower() in username.lower():
            return True
    return False


def find_followers(session, username: str, max_layers: int, rules, report, stop_event, resume_event):
    results: dict[int, list[str]] = {}
    seen = {username.lower()}

    def checkpoint():
        while not resume_event.is_set():
            if stop_event.wait(0.1):
                return False
        return not stop_event.is_set()

    def visit(name: str, layer: int):
        if layer > max_layers or not checkpoint():
            return
        if stop_event.wait(0.15) or not checkpoint():
            return
        user = session.connect_user(name)
        count = user.follower_count()
        report("checking", name, count)
        if not count:
            return
        if stop_event.wait(0.12) or not checkpoint():
            return
        for offset in range(0, count, 40):
            if not checkpoint():
                return
            followers = user.followers(limit=min(40, count - offset), offset=offset)
            for follower in followers:
                if not checkpoint():
                    return
                candidate = follower.username
                key = candidate.lower()
                if key in seen or excluded(candidate, rules):
                    continue
                seen.add(key)
                results.setdefault(layer, []).append(candidate)
                report("found", layer, candidate)
                if layer < max_layers:
                    visit(candidate, layer + 1)
            if offset + 40 < count and (stop_event.wait(0.12) or not checkpoint()):
                return

    visit(username, 1)
    return results


class ScratchFollowFinder(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Scratch Follow Finder")
        self.geometry("520x590")
        self.minsize(440, 480)
        self.rules: list[tuple[str, str]] = []
        self.layers: dict[int, list[str]] = {}
        self.events = queue.Queue()
        self.stop_event = threading.Event()
        self.resume_event = threading.Event()
        self.resume_event.set()
        self.paused = False
        self.run_started = 0.0
        self.run_depth = 5
        self.dark = None

        frame = ttk.Frame(self, padding=18)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text="Browser to use scratch account:").grid(row=0, column=0, sticky="w")
        self.browser = ttk.Combobox(frame, values=("Chrome", "Edge", "Firefox"), state="readonly", width=16)
        self.browser.set("Chrome")
        self.browser.grid(row=1, column=0, sticky="w", pady=(3, 12))
        self.cookie_error = ttk.Label(frame, text="", foreground="#c33")
        self.cookie_error.grid(row=2, column=0, sticky="w", pady=(0, 9))

        ttk.Label(frame, text="Scratch username").grid(row=3, column=0, sticky="w")
        self.username = ttk.Entry(frame)
        self.username.grid(row=4, column=0, sticky="ew", pady=(3, 12))

        ttk.Label(frame, text="Exclude usernames containing text, or use re:pattern").grid(
            row=5, column=0, sticky="w"
        )
        exclusion_row = ttk.Frame(frame)
        exclusion_row.grid(row=6, column=0, sticky="ew", pady=(3, 5))
        exclusion_row.columnconfigure(0, weight=1)
        self.exclusion = ttk.Entry(exclusion_row)
        self.exclusion.grid(row=0, column=0, sticky="ew")
        self.exclusion.bind("<Return>", lambda _event: self.add_exclusion())
        ttk.Button(exclusion_row, text="Add", command=self.add_exclusion).grid(row=0, column=1, padx=(6, 0))
        self.rule_label = ttk.Label(frame, text="No exclusions")
        self.rule_label.grid(row=7, column=0, sticky="nw", pady=(0, 10))

        options = ttk.Frame(frame)
        options.grid(row=8, column=0, sticky="ew", pady=(0, 9))
        ttk.Label(options, text="Layers").pack(side="left")
        self.depth = tk.Spinbox(options, from_=1, to=10, width=3)
        self.depth.delete(0, "end")
        self.depth.insert(0, "5")
        self.depth.pack(side="left", padx=(6, 12))
        self.pause_button = ttk.Button(options, text="Pause", command=self.toggle_pause, state="disabled")
        self.pause_button.pack(side="left")
        self.stop_button = ttk.Button(options, text="Force stop", command=self.stop, state="disabled")
        self.stop_button.pack(side="left", padx=(6, 0))
        self.submit = ttk.Button(options, text="Find followers", command=self.start)
        self.submit.pack(side="left")
        self.status = ttk.Label(frame, text="")
        self.status.grid(row=9, column=0, sticky="w", pady=(0, 6))

        ttk.Label(
            frame,
            text="Warning: more layers will add more waiting time.",
            foreground="#888888",
        ).grid(row=10, column=0, sticky="w", pady=(0, 6))
        self.output = tk.Text(frame, height=13, wrap="word", state="disabled", relief="solid", bd=1)
        self.output.grid(row=11, column=0, sticky="nsew")
        frame.rowconfigure(11, weight=1)
        exports = ttk.Frame(frame)
        exports.grid(row=12, column=0, sticky="w", pady=(9, 0))
        self.save_txt = ttk.Button(exports, text="Save .txt", command=lambda: self.save("txt"), state="disabled")
        self.save_txt.pack(side="left")
        self.save_json = ttk.Button(exports, text="Save .json", command=lambda: self.save("json"), state="disabled")
        self.save_json.pack(side="left", padx=(6, 0))

        self.apply_theme()
        self.after(100, self.poll_events)
        self.after(2500, self.watch_theme)

    def apply_theme(self):
        dark = system_is_dark()
        if dark == self.dark:
            return
        self.dark = dark
        try:
            ttk.Style(self).theme_use("clam")
        except tk.TclError:
            pass
        bg, fg, field = ("#202124", "#eeeeee", "#303134") if dark else ("#f7f7f7", "#202124", "#ffffff")
        self.configure(background=bg)
        style = ttk.Style(self)
        style.configure("TFrame", background=bg)
        style.configure("TLabel", background=bg, foreground=fg)
        style.configure("TButton", background=field, foreground=fg)
        style.configure("TEntry", fieldbackground=field, foreground=fg)
        style.configure("TCombobox", fieldbackground=field, foreground=fg)
        self.output.configure(background=field, foreground=fg, insertbackground=fg)
        self.depth.configure(background=field, foreground=fg, insertbackground=fg)

    def watch_theme(self):
        self.apply_theme()
        self.after(2500, self.watch_theme)

    def add_exclusion(self):
        value = self.exclusion.get().strip()
        if not value:
            return
        kind = "regex" if value.lower().startswith("re:") else ("glob" if "*" in value or "?" in value else "text")
        rule = value[3:] if kind == "regex" else value
        if not rule:
            return
        if kind == "regex":
            try:
                re.compile(rule)
            except re.error as error:
                self.cookie_error.configure(text=f"Invalid regex: {error}")
                return
        self.rules.append((kind, rule))
        self.rule_label.configure(text="Exclusions: " + ", ".join(
            ("re:" if item_kind == "regex" else "") + item for item_kind, item in self.rules
        ))
        self.exclusion.delete(0, "end")
        self.cookie_error.configure(text="")

    def start(self):
        username = self.username.get().strip()
        if not username:
            self.status.configure(text="Enter a username")
            return
        self.submit.configure(state="disabled")
        self.save_txt.configure(state="disabled")
        self.save_json.configure(state="disabled")
        self.cookie_error.configure(text="")
        self.status.configure(text="Reading cookies…")
        self.set_output("")
        self.layers = {}
        self.stop_event.clear()
        self.resume_event.set()
        self.paused = False
        self.run_started = time.monotonic()
        self.pause_button.configure(text="Pause", state="normal")
        self.stop_button.configure(state="normal")
        browser = self.browser.get().lower()
        rules = list(self.rules)
        depth = int(self.depth.get())
        self.run_depth = depth

        def worker():
            try:
                session_id, _csrf = get_scratch_session(browser)
                if not session_id:
                    self.events.put(("cookie_error", "error: couldnt extract cookies, make sure you aren't logged in"))
                    return
                self.events.put(("status", "Checking user…"))
                check = sa.get_user(username)
                exists = check.does_exist()
                if exists is False:
                    self.events.put(("error", "Scratch user does not exist"))
                    return
                if exists is None:
                    self.events.put(("error", "Could not check that Scratch user"))
                    return
                session = sa.login_by_id(session_id, username=username)
                find_followers(
                    session, username, depth, rules,
                    lambda *message: self.events.put(("progress", message)),
                    self.stop_event, self.resume_event,
                )
                self.events.put(("done", self.stop_event.is_set(), time.monotonic() - self.run_started))
            except Exception as error:
                self.events.put(("error", f"error: {error}", time.monotonic() - self.run_started))

        threading.Thread(target=worker, daemon=True).start()

    def toggle_pause(self):
        if self.paused:
            self.paused = False
            self.resume_event.set()
            self.pause_button.configure(text="Pause")
            self.status.configure(text="Resuming…")
        else:
            self.paused = True
            self.resume_event.clear()
            self.pause_button.configure(text="Resume")
            self.status.configure(text="Paused")

    def stop(self):
        self.stop_event.set()
        self.resume_event.set()
        self.stop_button.configure(state="disabled")
        self.pause_button.configure(state="disabled")
        self.status.configure(text="Stopping after current request…")

    @staticmethod
    def elapsed_text(seconds):
        hours, remainder = divmod(int(seconds), 3600)
        minutes, seconds = divmod(remainder, 60)
        parts = []
        if hours:
            parts.append(f"{hours}h")
        if minutes or hours:
            parts.append(f"{minutes}m")
        parts.append(f"{seconds}s")
        return " ".join(parts)

    def poll_events(self):
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                value = event[1] if len(event) == 2 else event[1:]
                if kind == "status":
                    self.status.configure(text=value)
                elif kind == "progress":
                    progress_kind, *details = value
                    if progress_kind == "checking":
                        username, count = details
                        found = sum(len(names) for names in self.layers.values())
                        self.status.configure(
                            text=f"Currently checking: {username} ({count} followers) · {found} found"
                        )
                    elif progress_kind == "found":
                        layer, username = details
                        self.layers.setdefault(layer, []).append(username)
                        self.render_results()
                elif kind == "cookie_error":
                    self.cookie_error.configure(text=value)
                    self.status.configure(text="")
                    self.submit.configure(state="normal")
                    self.pause_button.configure(state="disabled")
                    self.stop_button.configure(state="disabled")
                elif kind == "error":
                    message = value if isinstance(value, str) else value[0]
                    self.status.configure(text=message)
                    self.submit.configure(state="normal")
                    self.pause_button.configure(state="disabled")
                    self.stop_button.configure(state="disabled")
                elif kind == "done":
                    stopped, elapsed = value
                    self.render_results()
                    count = sum(len(names) for names in self.layers.values())
                    if stopped:
                        self.status.configure(text=f"Stopped · {count} accounts found")
                    else:
                        self.status.configure(
                            text=f"Done (took {self.elapsed_text(elapsed)}) · {count} accounts found"
                        )
                    self.submit.configure(state="normal")
                    self.pause_button.configure(state="disabled", text="Pause")
                    self.stop_button.configure(state="disabled")
                    self.save_txt.configure(state="normal")
                    self.save_json.configure(state="normal")
        except queue.Empty:
            pass
        self.after(100, self.poll_events)

    def set_output(self, text):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")

    def render_results(self):
        lines = []
        for layer in range(1, self.run_depth + 1):
            names = self.layers.get(layer, [])
            lines.append(f"Layer {layer}:")
            lines.append(", ".join(f"[{name}]" for name in names) if names else "(none)")
            lines.append("")
        self.set_output("\n".join(lines).rstrip())

    def save(self, kind):
        if kind == "txt":
            path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=[("Text", "*.txt")])
            if path:
                with open(path, "w", encoding="utf-8") as file:
                    file.write(self.output.get("1.0", "end-1c"))
        else:
            path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
            if path:
                names = [name for layer in sorted(self.layers) for name in self.layers[layer]]
                with open(path, "w", encoding="utf-8") as file:
                    json.dump(names, file, indent=2)


if __name__ == "__main__":
    ScratchFollowFinder().mainloop()
