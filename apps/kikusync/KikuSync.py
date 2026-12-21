import base64, json, os, sys, threading, time, queue
from pathlib import Path
from urllib.parse import urlsplit
import tkinter as tk
from tkinter import ttk
import httpx, keyring

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from common import digest, fingerprint, references


def chunks(items, size=100):
    for start in range(0, len(items), size):
        yield items[start : start + size]


class Client:
    def __init__(self, url, token, log):
        self.log = log
        self.url = url.rstrip("/")
        self.token = token
        self.http = httpx.Client(timeout=120, trust_env=False)

    def post(self, url, body, headers=None):
        for attempt in range(4):
            try:
                r = self.http.post(url, json=body, headers=headers)
                if r.status_code == 429 or r.status_code >= 500:
                    if attempt < 3:
                        time.sleep(60 if r.status_code == 429 else 2**attempt)
                        continue
                if r.status_code != 200:
                    raise ValueError("HTTP " + str(r.status_code))
                return r.json()
            except httpx.TransportError:
                if attempt == 3:
                    raise ValueError("Network error") from None
                time.sleep(2**attempt)

    def server(self, action, **kwargs):
        u = urlsplit(self.url)
        if (
            u.scheme != "https"
            or not u.hostname
            or u.username
            or u.query
            or u.fragment
            or u.path
        ):
            raise ValueError("Use https://hostname")
        headers = {"Authorization": "Bearer " + self.token}
        for key in ("CF-Access-Client-Id", "CF-Access-Client-Secret"):
            if value := os.getenv(key.upper().replace("-", "_")):
                headers[key] = value
        return self.post(self.url + "/api/sync/" + action, kwargs, headers)

    def anki(self, action, **params):
        data = self.post(
            "http://127.0.0.1:8765", dict(action=action, version=6, params=params)
        )
        if data.get("error") or data.get("result") is None:
            raise ValueError("AnkiConnect: " + action)
        return data["result"]

    def decks(self):
        if self.anki("version") < 6:
            raise ValueError("AnkiConnect v6 required")
        return self.anki("deckNamesAndIds")

    def scan(self, selected):
        decks = self.decks()
        scope = {
            name: i
            for name, i in decks.items()
            if any(name == d or name.startswith(d + "::") for d in selected)
        }
        if not selected or not set(selected) <= scope.keys():
            raise ValueError("Select decks again")
        ids = set()
        for name in selected:
            escaped = name.replace("\\", "\\\\").replace('"', '\\"')
            ids.update(self.anki("findCards", query='deck:"' + escaped + '"'))
        return scope, sorted(ids)

    def sync(self, selected, full):
        scope, ids = self.scan(selected)
        index = self.server("manifest")
        models = self.anki("modelNamesAndIds")
        hashes = index["notes"]
        inactive = set(index["inactive"])
        media = index["media"]
        known = set(media.values())
        notes, files, groups = {}, {}, {}
        self.log("Cards: " + str(len(ids)))
        for batch in chunks(ids):
            rows = self.anki("cardsInfo", cards=batch)
            if sorted(r["cardId"] for r in rows) != batch:
                raise ValueError("Incomplete cards")
            for r in rows:
                name = r["deckName"]
                groups.setdefault(r["note"], []).append(
                    [r["cardId"], scope[name], name, r["ord"]]
                )
        counts = dict(new=0, updated=0, skipped=0, audio=0, images=0)
        for batch in chunks(sorted(groups)):
            rows = self.anki("notesInfo", notes=batch)
            if sorted(r["noteId"] for r in rows) != batch:
                raise ValueError("Incomplete notes")
            changes = []
            for r in rows:
                i = r["noteId"]
                values = {k: v["value"] for k, v in r["fields"].items()}
                n = dict(
                    id=i,
                    mid=models[r["modelName"]],
                    model=r["modelName"],
                    mod=r["mod"],
                    tags=r["tags"],
                    fields=values,
                    cards=groups[i],
                )
                sha = notes[str(i)] = fingerprint(n)
                old = hashes.get(str(i))
                status = (
                    "new"
                    if not old
                    else "updated"
                    if sha != old or i in inactive
                    else "skipped"
                )
                counts[status] += 1
                if status != "skipped":
                    changes.append(n)
                for name in references(values) - files.keys():
                    encoded = self.anki("retrieveMediaFile", filename=name)
                    if not encoded:
                        raise ValueError("Missing media: " + name)
                    h = files[name] = digest(base64.b64decode(encoded, validate=True))
                    counts[
                        "images"
                        if name.lower().endswith(
                            (".jpg", ".jpeg", ".png", ".gif", ".webp")
                        )
                        else "audio"
                    ] += 1
                    if media.get(name) != h:
                        if h in known:
                            result = self.server("link", name=name, sha=h)
                        else:
                            result = self.server("media", name=name, data=encoded)
                        if result != h:
                            raise ValueError("Media mismatch")
                        known.add(h)
                if len(notes) % 10 == 0:
                    self.log(str(counts), 100 * len(notes) / len(groups))
            if changes:
                self.server("batch", notes=changes)
        if full and self.scan(selected) != (scope, ids):
            raise ValueError("Deck changed. Retry.")
        self.server(
            "finish",
            notes=notes,
            media=files,
            cards=ids,
            decks=list(scope.values()),
            full=full,
        )
        self.log("OK " + str(counts), 100)


def gui():
    root = tk.Tk()
    root.title("KikuSync")
    root.geometry("600x620")
    events = queue.Queue()
    config = Path.home() / ".kikusync.json"
    settings = json.loads(config.read_text()) if config.exists() else {}
    url = tk.StringVar(value=settings.get("url", "https://"))
    token = tk.StringVar()
    auto = tk.BooleanVar()
    busy = False
    for label, var in [("Server HTTPS", url), ("API Token", token)]:
        ttk.Label(root, text=label).pack()
        ttk.Entry(root, textvariable=var, show="*" if var == token else "").pack(
            fill="x", padx=15
        )
    buttons = ttk.Frame(root)
    buttons.pack(pady=6)
    decks = tk.Listbox(root, selectmode="multiple", exportselection=False)
    decks.pack(fill="both", expand=True, padx=15)
    mode = tk.StringVar(value="Incremental")
    for name in ("Incremental", "Full"):
        ttk.Radiobutton(root, text=name + " Sync", variable=mode, value=name).pack()
    bar = ttk.Progressbar(root)
    output = tk.Text(root, height=8)

    def log(msg, percent=None):
        events.put((msg, percent))

    def start(action):
        nonlocal busy
        if busy:
            return
        busy = True
        address = url.get().strip().rstrip("/")
        secret = token.get().strip()
        chosen = [decks.get(i) for i in decks.curselection()]
        full = (
            mode.get() == "Full"
            or time.time() - settings.get("last", 0) > 86400
            or chosen != settings.get("selected")
            or address != settings.get("url")
        )
        bar["value"] = 0

        def work():
            client = Client(address, secret, log)
            try:
                if action == "Anki":
                    log(list(client.decks()))
                else:
                    if client.server("ping") != {"ok": True}:
                        raise ValueError("Server")
                    keyring.set_password("KikuSync", address, secret)
                    if action == "Sync":
                        log("Full" if full else "Incremental")
                        client.sync(chosen, full)
                        settings.update(
                            selected=chosen,
                            last=time.time() if full else settings.get("last", 0),
                        )
                    elif address != settings.get("url"):
                        settings["last"] = 0
                    settings.update(url=address)
                    config.write_text(json.dumps(settings))
                    log("Server OK")
            except Exception as exc:
                log(str(exc) if type(exc) == ValueError else type(exc).__name__)
            finally:
                client.http.close()
                log(None)

        threading.Thread(target=work, daemon=True).start()

    def pump():
        nonlocal busy
        while not events.empty():
            msg, p = events.get()
            if msg is None:
                busy = False
            elif isinstance(msg, list):
                decks.delete(0, "end")
                for i, name in enumerate(msg):
                    decks.insert("end", name)
                    if name in settings.get("selected", []):
                        decks.selection_set(i)
                log("Anki OK")
            else:
                output.insert("end", msg + "\n")
                output.see("end")
                if p is not None:
                    bar["value"] = p
        root.after(120, pump)

    def timer():
        if auto.get() and decks.curselection():
            start("Sync")
        root.after(600000, timer)

    if settings.get("url"):
        try:
            token.set(keyring.get_password("KikuSync", url.get()) or "")
        except Exception:
            log("Credential Manager unavailable")
    url.trace_add("write", lambda *_: token.set(""))
    ttk.Button(buttons, text="Test Anki / Decks", command=lambda: start("Anki")).pack(
        side="left"
    )
    ttk.Button(
        buttons, text="Test Server / Save", command=lambda: start("Server")
    ).pack(side="left")
    ttk.Button(root, text="Sync Now", command=lambda: start("Sync")).pack()
    ttk.Checkbutton(root, text="Auto · 10 min", variable=auto).pack()
    bar.pack(fill="x", padx=15)
    output.pack(fill="both", padx=15, pady=10)
    pump()
    timer()
    root.mainloop()


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        try:
            from keyring.backends.Windows import WinVaultKeyring

            assert WinVaultKeyring.priority > 0 and keyring.get_keyring().priority > 0
            assert references({"Audio": "[sound:a.webm]"}) == {"a.webm"}
            client = Client("https://localhost", "", print)
            client.http.close()
            window = tk.Tk()
            window.withdraw()
            window.destroy()
        except Exception:
            sys.exit(2)
    else:
        gui()
