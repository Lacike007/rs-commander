"""rscc – dvojpanelové rozhranie v termináli (Textual). Spúšťa ho `rscc ui [ĽAVÝ [PRAVÝ]]` (rscc.py → run()).

Prenosy robí to isté jadro ako okno appky a príkazy rscc (`--headless … --json --control`), priečinky na serveri
vypisuje jadro (`--list-json`), nový priečinok, premenovanie a mazanie na serveri idú cez ssh tak ako v okne.
Obľúbené, porty a kľúče k serverom sa berú z appky (moduly rscc).

Bezpečnosť: názvy súborov a texty zo servera alebo z jadra sa zobrazujú ako čistý text (rich.text.Text, nikdy
ako markup Textualu/Rich) a s riadiacimi znakmi ako \\xNN – názov „[bold]…“ či „[link=…]“ nič nespraví.
Heslo pre ssh (SSH_ASKPASS = rscc --askpass) sa pýta tu v okne: askpass sa pripojí na 127.0.0.1 k tomuto
procesu s náhodným tokenom z prostredia; heslo nejde na disk ani priamo do terminálu.
"""
from __future__ import annotations

import json
import os
import posixpath
import secrets as tokens
import shlex
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from rich.text import Text
from textual import events, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.theme import Theme
from textual.widgets import Button, Checkbox, DataTable, Input, OptionList, ProgressBar, Static, TextArea
from textual.widgets.option_list import Option

core = None  # modul rscc (nastaví run)

EN = {
    "Názov": "Name",
    "Veľkosť": "Size",
    "Zmenené": "Modified",
    "Pomoc": "Help",
    "Obľúb.": "Favs",
    "Zobraz": "View",
    "Uprav": "Edit",
    "Kopír.": "Copy",
    "Presuň": "Move",
    "NovýPr": "MkDir",
    "Zmaž": "Delete",
    "Ponuka": "Menu",
    "Koniec": "Quit",
    "Načítava sa…": "Loading…",
    "%d položiek": "%d items",
    "vybraté: %d · %s": "selected: %d · %s",
    "vybraté: %d": "selected: %d",
    "voľné: %s": "free: %s",
    "Kopírovať %s do:": "Copy %s to:",
    "Presunúť %s do:": "Move %s to:",
    "%d položiek": "%d items",
    "Kopírovať": "Copy",
    "Presunúť": "Move",
    "Zrušiť": "Cancel",
    "Áno": "Yes",
    "Nie": "No",
    "OK": "OK",
    "Nový priečinok": "New folder",
    "Názov nového priečinka:": "Name of the new folder:",
    "Vytvoriť": "Create",
    "Premenovať": "Rename",
    "Nový názov:": "New name:",
    "Zmazať": "Delete",
    "Zmazať %s? Nedá sa to vrátiť.": "Delete %s? This cannot be undone.",
    "Obľúbené": "Favorites",
    "Žiadne obľúbené – pridáte ich v okne appky.": "No favorites – add them in the app window.",
    "Ponuka": "Menu",
    "Zrkadliť do druhého panela…": "Mirror to the other pane…",
    "Overiť voči druhému panelu": "Verify against the other pane",
    "Porovnať panely": "Compare panes",
    "Vymeniť panely": "Swap panes",
    "Rovnaký priečinok v druhom paneli": "Same folder in the other pane",
    "Skryté súbory: zobraziť / skryť": "Hidden files: show / hide",
    "Téma…": "Theme…",
    "Téma": "Theme",
    "Moderná tmavá": "Modern dark",
    "Klasická modrá (Norton / Volkov Commander)": "Classic blue (Norton / Volkov Commander)",
    "Zelený terminál": "Green terminal",
    "Jantárový terminál": "Amber terminal",
    "Obnoviť": "Refresh",
    "Spúšťať panely samotným rscc": "Open the panes with plain rscc",
    "Samotné rscc odteraz otvorí panely. Vypnúť: F9 → Spúšťať panely samotným rscc, alebo rscc ui --no-default.":
        "Plain rscc opens the panes from now on. To turn it off: F9 → Open the panes with plain rscc, or rscc ui --no-default.",
    "Samotné rscc teraz otvorí dva panely.": "Plain rscc now opens the two panes.",
    "Samotné rscc teraz vypíše prehľad príkazov (dva panely: rscc ui).":
        "Plain rscc now prints the overview of commands (two panes: rscc ui).",
    "Zrušiť prenos": "Cancel the transfer",
    "Ísť na cestu…": "Go to path…",
    "Cesta (aj server:/cesta alebo +obľúbená):": "Path (also server:/path or +favorite):",
    "Zrkadliť „%s“ do „%s“?": "Mirror “%s” to “%s”?",
    "Cieľ bude presnou kópiou zdroja: čo v cieli je a v zdroji nie, sa ZMAŽE.":
        "The destination becomes an exact copy: what is there and not in the source is DELETED.",
    "Zrkadliť": "Mirror",
    "Prenos už beží – počkajte, kým skončí, alebo ho zrušte (F9).":
        "A transfer is already running – wait for it or cancel it (F9).",
    "Nič nie je vybraté.": "Nothing is selected.",
    "Prenos": "Transfer",
    "Prenos sa ruší…": "Cancelling the transfer…",
    "Zrušené.": "Cancelled.",
    "Rozdiely (%d):": "Differences (%d):",
    "Žiadne rozdiely.": "No differences.",
    "Porovnanie": "Comparison",
    "Porovnáva sa…": "Comparing…",
    "Súbor je binárny – ukážka prvých bajtov:": "Binary file – the first bytes:",
    "Zobrazených je len prvých %s.": "Only the first %s are shown.",
    "Upraviť sa dá len súbor na tomto počítači.": "Only files on this computer can be edited.",
    "Chýba editor – nastavte premennú EDITOR (napr. nano).": "No editor found – set EDITOR (e.g. nano).",
    "Heslo": "Password",
    "Uložiť heslo do peňaženky systému": "Save the password in the system wallet",
    "Uložené heslo server neprijal.": "The server rejected the saved password.",
    "Neznámy server": "Unknown server",
    "Dôverovať": "Trust",
    "Nedôverovať": "Do not trust",
    "Neplatný názov servera": "Invalid server name",
    "Server neodpovedal včas.": "The server did not answer in time.",
    "Priečinok sa nedá otvoriť: %s": "Cannot open the folder: %s",
    "Názov nesmie obsahovať lomku.": "The name must not contain a slash.",
    "Pomocník": "Help",
    "Zavrieť": "Close",
    "Hotovo": "Done",
}

HELP_SK = """Rsync Commander v termináli – dva panely

  Tab            prepnúť panel              Enter          otvoriť priečinok
  Backspace      o úroveň vyššie            Insert, Medzera  vybrať / zrušiť výber
  Shift+↑ ↓      označovať ďalej hore/dole   Shift+klik     označiť rozsah
  +  -  *        vybrať všetko, nič, obrátiť výber
  F2             obľúbené                   Shift+F6       premenovať
  F3             zobraziť súbor             F4             upraviť ($EDITOR)
  F5             kopírovať                  F6             presunúť
  F7             nový priečinok             F8 / Delete    zmazať
  F9             ponuka (zrkadlenie, overenie, porovnanie, téma…)
  F10, Ctrl+Q    koniec                     Ctrl+R         obnoviť
  Ctrl+U         vymeniť panely             Ctrl+H         skryté súbory
  Ctrl+G         ísť na cestu (aj server:/cesta, +obľúbená)
  Esc a číslica  namiesto F1–F10 (Esc 5 = F5), keď terminál F-klávesy neposiela

Kopíruje a presúva sa do priečinka v druhom paneli; obsah sa po prenose overí kontrolnými súčtami.
Myšou: klik vyberie riadok, dvojklik otvorí, klik na lištu dole spustí funkciu."""

HELP_EN = """Rsync Commander in the terminal – two panes

  Tab            switch pane                Enter          open folder
  Backspace      one level up               Insert, Space  select / unselect
  Shift+↑ ↓      keep selecting up/down     Shift+click    select a range
  +  -  *        select all, none, invert
  F2             favorites                  Shift+F6       rename
  F3             view file                  F4             edit ($EDITOR)
  F5             copy                       F6             move
  F7             new folder                 F8 / Delete    delete
  F9             menu (mirror, verify, compare, theme…)
  F10, Ctrl+Q    quit                       Ctrl+R         refresh
  Ctrl+U         swap panes                 Ctrl+H         hidden files
  Ctrl+G         go to path (also server:/path, +favorite)
  Esc and a digit  instead of F1–F10 (Esc 5 = F5) when the terminal does not send F keys

Copy and move go to the folder in the other pane; the contents are verified with checksums afterwards.
Mouse: click selects a row, double click opens, click on the bar at the bottom runs the function."""


def T(text: str) -> str:
    if core.LANG_CODE == "sk":
        return text
    if core.LANG_CODE != "en":
        translated = core._OTHER.get(text)
        if translated:
            return translated
    return EN.get(text, text)


def shown(text) -> Text:
    """Text zo súborového systému, servera alebo jadra: čistý text bez markupu, riadiace znaky ako \\xNN."""
    return Text(core.safe(text))


def human(size) -> str:
    return core.human_size(size) if size is not None else ""


# MARK: - Cesty ------------------------------------------------------------------------------------

def is_remote(path: str) -> bool:
    return core.is_remote(path)


def split_remote(path: str) -> tuple[str, str]:
    colon = path.find(":")
    return path[:colon], path[colon + 1:]


def join(base: str, name: str) -> str:
    if is_remote(base):
        host, inner = split_remote(base)
        if not inner:
            return f"{host}:{name}"
        return f"{host}:{posixpath.join(inner, name)}"
    return os.path.join(base, name)


def parent(path: str) -> str:
    if is_remote(path):
        host, inner = split_remote(path)
        stripped = inner.rstrip("/")
        if inner.startswith("/"):
            return f"{host}:{posixpath.dirname(stripped) or '/'}"
        head = posixpath.dirname(stripped)
        return f"{host}:{head}"
    return os.path.dirname(os.path.abspath(path).rstrip("\\/")) or os.path.abspath(path)


def display_path(path: str) -> str:
    if not is_remote(path):
        home = str(Path.home())
        if path == home or path.startswith(home + os.sep):
            return "~" + path[len(home):]
    elif path.endswith(":"):
        return path + "~"
    return path


# MARK: - Výpis priečinka --------------------------------------------------------------------------

def list_local(path: str, hidden: bool) -> list[dict]:
    entries = []
    with os.scandir(path) as items:
        for item in items:
            if not hidden and item.name.startswith("."):
                continue
            try:
                info = item.stat()
                folder = stat.S_ISDIR(info.st_mode)
                size, mtime = (None if folder else info.st_size), info.st_mtime
            except OSError:
                folder, size, mtime = False, None, None
            if not hidden and core.ON_WINDOWS:
                try:
                    if item.stat(follow_symlinks=False).st_file_attributes & 2:  # FILE_ATTRIBUTE_HIDDEN
                        continue
                except (OSError, AttributeError):
                    pass
            entries.append({"name": item.name, "dir": folder, "size": size, "mtime": mtime})
    return entries


def list_remote(path: str, hidden: bool, env: dict) -> list[dict]:
    command = [core.engine_or_exit(), "-language", core.LANG_CODE, "--list-json", path]
    if hidden:
        command.append("--hidden")
    done = subprocess.run(command, capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL,
                          encoding="utf-8", errors="replace", **NO_WINDOW)
    try:
        data = json.loads(done.stdout.strip().splitlines()[-1]) if done.stdout.strip() else {}
    except ValueError:
        data = {}
    if "entries" not in data:
        raise OSError(data.get("error") or done.stderr.strip() or f"exit {done.returncode}")
    return [{"name": e.get("name", ""), "dir": bool(e.get("dir")), "size": e.get("size"), "mtime": e.get("mtime")}
            for e in data["entries"] if e.get("name") not in ("", ".", "..")]


# MARK: - Príkazy na serveri (ssh) -----------------------------------------------------------------

NO_WINDOW: dict = {"creationflags": 0x08000000} if sys.platform == "win32" else {}


def ssh_tool() -> str:
    if core.ON_WINDOWS:
        engine = core.find_engine()
        folder = os.environ.get("RSC_TOOLS_DIR") or (str(Path(engine).parent / "tools" / "usr" / "bin") if engine else "")
        bundled = os.path.join(folder, "ssh.exe")
        if folder and os.path.isfile(bundled):
            return bundled
    return "ssh"


def ssh_options(host: str) -> list[str]:
    ports = core.Settings.json_value("sshPorts", {}) if not core.ON_MAC else (core.Settings.value("sshPorts") or {})
    keys = core.Settings.json_value("sshKeys", {}) if not core.ON_MAC else (core.Settings.value("sshKeys") or {})
    options = []
    port = ports.get(host) if isinstance(ports, dict) else None
    if isinstance(port, int) and 1 <= port <= 65535 and port != 22:
        options += ["-p", str(port)]
    key = keys.get(host) if isinstance(keys, dict) else None
    # Rovnaké pravidlo ako appka: cesta ku kľúču bez úvodzoviek, spätných lomiek a riadiacich znakov.
    if isinstance(key, str) and key and not key.startswith("-") and len(key) <= 1024 \
            and not any(c in key for c in "\"'\\") and all(ord(c) >= 0x20 and ord(c) != 0x7f for c in key):
        options += ["-i", os.path.expanduser(key)]
    return options


def exact_command(arguments: list[str]) -> tuple[list[str], str | None]:
    """Windows: program z MSYS2 by úvodzovky v príkazovom riadku prečítal inak – príkaz ide cez skript pre
    pribalený sh, ktorý sa sám zmaže (ako v okne appky)."""
    if not core.ON_WINDOWS or not os.path.isabs(arguments[0]):
        return arguments, None
    shell = os.path.join(os.path.dirname(arguments[0]), "sh.exe")
    if not os.path.isfile(shell):
        return arguments, None
    drive, rest = os.path.splitdrive(os.path.abspath(arguments[0]))
    tool = ("/" + drive[0].lower() if len(drive) == 2 else drive.replace("\\", "/")) + rest.replace("\\", "/")
    line = " ".join("'" + text.replace("'", "'\\''") + "'" for text in [tool, *arguments[1:]])
    folder = tempfile.gettempdir()
    name = f"rsc-run-{tokens.token_hex(8)}.sh"
    try:
        with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as script:
            script.write('/usr/bin/rm -f -- "$0"\nexec ' + line + "\n")
    except OSError:
        return arguments, None
    return [shell, name], folder


def remote_arg(path: str) -> str:
    # Relatívna cesta (v domovskom priečinku) dostane „./“, aby ju príkaz nevzal ako prepínač.
    return shlex.quote(path if path.startswith("/") else "./" + path)


def run_ssh(host: str, command: str, env: dict, timeout: int = 120) -> tuple[int, str]:
    if not core.re.match(r"^(?!-)(?!@)[A-Za-z0-9._@-]+$", host) or "@-" in host:
        return 1, T("Neplatný názov servera")
    shared = [] if core.ON_WINDOWS else ["-o", "ControlMaster=auto", "-o", "ControlPath=~/.ssh/rsc-%C",
                                         "-o", "ControlPersist=600"]
    arguments = [ssh_tool(), *shared, "-o", "ConnectTimeout=15", *ssh_options(host), "--", host, command]
    arguments, folder = exact_command(arguments)
    try:
        done = subprocess.run(arguments, capture_output=True, text=True, env={**env, "RSC_HOST": host},
                              stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace", cwd=folder,
                              timeout=timeout, **NO_WINDOW)
    except subprocess.TimeoutExpired:
        return 124, T("Server neodpovedal včas.")
    except OSError as error:
        return 127, str(error)
    return done.returncode, (done.stderr or done.stdout).strip()


# MARK: - Heslá: askpass sa pýta tohto okna ---------------------------------------------------------

class AskpassServer:
    """Malý server na 127.0.0.1: `rscc --askpass` (SSH_ASKPASS) pošle výzvu, okno ukáže dialóg a vráti odpoveď.
    Bez správneho tokenu (len v prostredí procesov spustených z tohto okna) server nič nevydá."""

    def __init__(self, app: "Commander"):
        self.app = app
        self.token = tokens.token_hex(32)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    @property
    def variable(self) -> str:
        return f"{self.port}:{self.token}"

    def _serve(self) -> None:
        while True:
            try:
                connection, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(connection,), daemon=True).start()

    def _handle(self, connection: socket.socket) -> None:
        with connection:
            connection.settimeout(600)
            try:
                raw = b""
                while not raw.endswith(b"\n") and len(raw) < 65536:
                    chunk = connection.recv(4096)
                    if not chunk:
                        return
                    raw += chunk
                request = json.loads(raw.decode("utf-8"))
            except (OSError, ValueError):
                return
            if not isinstance(request, dict) or not tokens.compare_digest(str(request.get("token", "")), self.token):
                return
            answer: dict = {"answer": None, "save": False}
            done = threading.Event()

            def reply(result) -> None:
                if result is not None:
                    answer.update(result)
                done.set()

            self.app.call_from_thread(self.app.ask_password, request, reply)
            done.wait(600)
            try:
                connection.sendall((json.dumps(answer) + "\n").encode("utf-8"))
            except OSError:
                pass

    def close(self) -> None:
        try:
            self.sock.close()
        except OSError:
            pass


# MARK: - Dialógy ----------------------------------------------------------------------------------

class Dialog(ModalScreen):
    DEFAULT_CSS = """
    Dialog { align: center middle; }
    Dialog > Vertical { width: 72; max-width: 95%; height: auto; max-height: 90%;
                        border: thick $primary; background: $surface; padding: 1 2; }
    Dialog .title { text-style: bold; margin-bottom: 1; }
    Dialog .buttons { height: auto; align-horizontal: right; margin-top: 1; }
    Dialog Button { margin-left: 1; min-width: 10; }
    Dialog .danger { color: $error; }
    """
    BINDINGS = [Binding("escape", "cancel", show=False)]

    def action_cancel(self) -> None:
        self.dismiss(None)


class Confirm(Dialog):
    def __init__(self, title: str, message, yes: str, no: str | None = None, danger: bool = False):
        super().__init__()
        self.title_text, self.message, self.yes, self.no, self.danger = title, message, yes, no or T("Zrušiť"), danger

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(Text(self.title_text), classes="title")
            yield Static(self.message if isinstance(self.message, Text) else Text(self.message),
                         classes="danger" if self.danger else "")
            with Horizontal(classes="buttons"):
                yield Button(self.no, id="no")
                yield Button(self.yes, id="yes", variant="error" if self.danger else "primary")

    def on_mount(self) -> None:
        self.query_one("#no" if self.danger else "#yes", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")


class Ask(Dialog):
    """Jeden riadok textu (cieľ prenosu, názov priečinka…); Enter potvrdí."""

    def __init__(self, title: str, label, value: str, ok: str, password: bool = False, save_label: str | None = None):
        super().__init__()
        self.title_text, self.label, self.value, self.ok = title, label, value, ok
        self.password, self.save_label = password, save_label

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(Text(self.title_text), classes="title")
            yield Static(self.label if isinstance(self.label, Text) else Text(self.label))
            yield Input(value=self.value, password=self.password, id="value")
            if self.save_label:
                yield Checkbox(self.save_label, id="save")
            with Horizontal(classes="buttons"):
                yield Button(T("Zrušiť"), id="no")
                yield Button(self.ok, id="yes", variant="primary")

    def on_mount(self) -> None:
        self.query_one(Input).focus()

    def _finish(self) -> None:
        value = self.query_one(Input).value
        if self.save_label:
            self.dismiss({"answer": value, "save": self.query_one(Checkbox).value})
        else:
            self.dismiss(value)

    def on_input_submitted(self, _event: Input.Submitted) -> None:
        self._finish()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "yes":
            self._finish()
        else:
            self.dismiss(None)


class Choose(Dialog):
    """Zoznam možností (obľúbené, ponuka F9)."""

    def __init__(self, title: str, options: list[tuple[str, Text | str]], empty: str = ""):
        super().__init__()
        self.title_text, self.options, self.empty = title, options, empty

    def compose(self) -> ComposeResult:
        with Vertical():
            yield Static(Text(self.title_text), classes="title")
            if self.options:
                yield OptionList(*[Option(label if isinstance(label, Text) else Text(label), id=key)
                                   for key, label in self.options])
            else:
                yield Static(Text(self.empty))

    def on_mount(self) -> None:
        if self.options:
            self.query_one(OptionList).focus()

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(event.option.id)


class Viewer(ModalScreen):
    """F3: obsah súboru len na čítanie (prvý 1 MB); binárny súbor ako hex."""
    DEFAULT_CSS = """
    Viewer { background: $background; }
    Viewer .title { dock: top; height: 1; background: $primary; color: $text; padding: 0 1; }
    Viewer TextArea { height: 1fr; }
    """
    BINDINGS = [Binding("escape,f3,f10,q", "close", show=False)]
    LIMIT = 1024 * 1024

    def __init__(self, title: str, data: bytes, truncated: bool):
        super().__init__()
        self.title_text, self.data, self.truncated = title, data, truncated

    def compose(self) -> ComposeResult:
        note = ("  · " + T("Zobrazených je len prvých %s.") % human(self.LIMIT)) if self.truncated else ""
        yield Static(Text(self.title_text + note), classes="title")
        if b"\0" in self.data[:8192]:
            sample = self.data[:4096]
            lines = [T("Súbor je binárny – ukážka prvých bajtov:"), ""]
            for offset in range(0, len(sample), 16):
                chunk = sample[offset:offset + 16]
                printable = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
                lines.append(f"{offset:08x}  {chunk.hex(' '):<47}  {printable}")
            text = "\n".join(lines)
        else:
            text = self.data.decode("utf-8", errors="replace")
        yield TextArea(core.safe(text).replace("\\x0a", "\n").replace("\\x09", "\t"), read_only=True,
                       show_line_numbers=True, soft_wrap=False)

    def action_close(self) -> None:
        self.dismiss(None)


class HelpScreen(Viewer):
    def __init__(self):
        text = HELP_SK if core.LANG_CODE == "sk" else HELP_EN
        super().__init__(T("Pomocník"), text.encode("utf-8"), False)


# MARK: - Panel ------------------------------------------------------------------------------------

class Pane(Vertical):
    DEFAULT_CSS = """
    Pane { width: 1fr; border: round $panel-lighten-2; }
    Pane .path { height: 1; padding: 0 1; color: $text-muted; }
    Pane.active .path { background: $block-cursor-background; color: $block-cursor-foreground; text-style: bold; }
    Pane DataTable { height: 1fr; scrollbar-size-vertical: 1; }
    Pane .info { height: 1; padding: 0 1; color: $text-muted; }
    """

    def __init__(self, path: str, side: str):
        super().__init__(id=side)
        self.path = path
        self.entries: list[dict] = []
        self.selected: set[str] = set()
        self.loading = False
        self.error = ""
        self.free = ""
        self.anchor: int | None = None

    def compose(self) -> ComposeResult:
        yield Static(Text(""), classes="path")
        table = DataTable(cursor_type="row", zebra_stripes=False, show_cursor=False)
        table.add_column(T("Názov"), key="name")
        table.add_column(Text(T("Veľkosť"), justify="right"), key="size", width=9)
        table.add_column(T("Zmenené"), key="mtime", width=16)
        yield table
        yield Static(Text(""), classes="info")

    @property
    def table(self) -> DataTable:
        return self.query_one(DataTable)

    @property
    def app_(self) -> "Commander":
        return self.app  # type: ignore[return-value]

    def on_resize(self, _event: events.Resize) -> None:
        self.populate(keep=True)

    def load(self, path: str | None = None, focus_name: str | None = None) -> None:
        if path is not None and path != self.path:
            self.selected.clear()
            self.path = path
        self.loading = True
        self.error = ""
        self.query_one(".path", Static).update(shown(display_path(self.path)))
        self.query_one(".info", Static).update(Text(T("Načítava sa…")))
        self._load(self.path, focus_name)

    @work(thread=True, exclusive=True, group="list")
    def _load(self, path: str, focus_name: str | None) -> None:
        hidden = self.app_.show_hidden
        try:
            if is_remote(path):
                entries, free = list_remote(path, hidden, self.app_.env), ""
            else:
                entries = list_local(path, hidden)
                try:
                    free = human(shutil.disk_usage(path).free)
                except OSError:
                    free = ""
            error = ""
        except OSError as problem:
            entries, free, error = [], "", str(problem.strerror or problem)
        self.app.call_from_thread(self._loaded, path, entries, free, error, focus_name)

    def _loaded(self, path: str, entries: list[dict], free: str, error: str, focus_name: str | None) -> None:
        if path != self.path:
            return
        self.loading = False
        self.entries = sorted(entries, key=lambda e: (not e["dir"], e["name"].casefold()))
        names = {e["name"] for e in self.entries}
        self.selected &= names
        self.free = free
        self.error = error
        if error:
            self.app_.notify(core.safe(T("Priečinok sa nedá otvoriť: %s") % error), severity="error", markup=False)
        self.populate(focus_name=focus_name)

    def populate(self, keep: bool = False, focus_name: str | None = None) -> None:
        table = self.table
        current = self.current_name() if keep else None
        # Šírka ešte nemusí byť známa (prvé naplnenie pred rozložením okna): vtedy sa nič neskracuje,
        # skutočnú šírku dorovná on_resize.
        width = max(10, table.size.width - 9 - 16 - 6) if table.size.width else 10_000
        if table.size.width:
            table.columns[next(iter(table.columns))].width = width
            table.columns[next(iter(table.columns))].auto_width = False
        table.clear()
        colors = self.app_.colors
        if parent(self.path) != self.path:
            table.add_row(Text("..", style=colors["dir"]), Text(""), Text(""), key="..")
        for entry in self.entries:
            name = core.safe(entry["name"])
            label = name + ("/" if entry["dir"] else "")
            style = colors["selected"] if entry["name"] in self.selected else (colors["dir"] if entry["dir"] else "")
            if len(label) > width:
                label = label[:max(1, width - 1)] + "…"
            when = time.strftime("%Y-%m-%d %H:%M", time.localtime(entry["mtime"])) if entry.get("mtime") else ""
            size = Text(human(entry.get("size")) if not entry["dir"] else "", justify="right", style=style)
            table.add_row(Text(label, style=style), size, Text(when, style=style), key=entry["name"])
        wanted = focus_name or current
        if wanted is not None:
            for index, row in enumerate(table.ordered_rows):
                if row.key.value == wanted:
                    table.move_cursor(row=index, animate=False)
                    break
        self.update_info()

    def update_info(self) -> None:
        if self.selected:
            total = sum(e.get("size") or 0 for e in self.entries if e["name"] in self.selected and not e["dir"])
            text = T("vybraté: %d · %s") % (len(self.selected), human(total)) if total \
                else T("vybraté: %d") % len(self.selected)
        else:
            text = T("%d položiek") % len(self.entries)
            if self.free:
                text += " · " + T("voľné: %s") % self.free
        self.query_one(".info", Static).update(Text(text))

    def current_name(self) -> str | None:
        table = self.table
        if not table.row_count:
            return None
        try:
            return table.coordinate_to_cell_key((table.cursor_row, 0)).row_key.value
        except Exception:  # noqa: BLE001 – prázdna tabuľka počas prekreslenia
            return None

    def current_entry(self) -> dict | None:
        name = self.current_name()
        return next((e for e in self.entries if e["name"] == name), None)

    def chosen(self) -> list[dict]:
        """Vybraté položky; bez výberu tá pod kurzorom (nie „..“)."""
        if self.selected:
            return [e for e in self.entries if e["name"] in self.selected]
        entry = self.current_entry()
        return [entry] if entry else []

    def set_active(self, active: bool) -> None:
        self.set_class(active, "active")
        self.table.show_cursor = active
        if active:
            self.table.focus()

    def open_current(self) -> None:
        name = self.current_name()
        if name == "..":
            self.go_up()
        elif name is not None:
            entry = self.current_entry()
            if entry and entry["dir"]:
                self.load(join(self.path, name))
            elif entry:
                self.app_.action_view()

    def go_up(self) -> None:
        up = parent(self.path)
        if up != self.path:
            if is_remote(self.path):
                old = split_remote(self.path)[1].rstrip("/")
                name = posixpath.basename(old)
            else:
                name = os.path.basename(self.path.rstrip("\\/"))
            self.load(up, focus_name=name)

    def toggle(self, name: str | None = None, advance: bool = True, step: int = 1) -> None:
        """Insert/Medzera (step 1), Shift+šípka (step ±1): prepne výber položky pod kurzorom a posunie sa."""
        name = name or self.current_name()
        row = self.table.cursor_row
        self.anchor = row
        if name is not None and name != "..":
            self.selected ^= {name}
            self.populate(keep=True)
        if advance:
            self.table.move_cursor(row=max(0, min(row + step, self.table.row_count - 1)), animate=False)
        self.update_info()

    def select_range(self, start: int, end: int) -> None:
        """Shift+klik: označí všetko od posledného označeného riadka po kliknutý."""
        low, high = sorted((start, end))
        for row in self.table.ordered_rows[low:high + 1]:
            if row.key.value != "..":
                self.selected.add(row.key.value)
        self.populate(keep=True)

    def on_click(self, event: events.Click) -> None:
        # Klik už posunul kurzor v tabuľke; so Shiftom sa označí rozsah od kotvy (niektoré terminály Shift+klik
        # nechávajú pre vlastné označovanie textu a do appky ho nepošlú).
        if event.shift and self.anchor is not None:
            self.select_range(self.anchor, self.table.cursor_row)
        else:
            self.anchor = self.table.cursor_row

    def select_all(self, mode: str) -> None:
        names = {e["name"] for e in self.entries}
        self.selected = names if mode == "all" else set() if mode == "none" else names - self.selected
        self.populate(keep=True)

    def on_data_table_row_selected(self, _event: DataTable.RowSelected) -> None:
        self.open_current()

    def on_descendant_focus(self, _event) -> None:
        if self.app_.active is not self:
            self.app_.activate(self)


# MARK: - Spodná lišta s F-klávesami ---------------------------------------------------------------

class FKey(Static):
    """Jedno pole lišty ako v mc: číslo a za ním súvislé farebné pole cez celú šírku bunky."""
    DEFAULT_CSS = """
    FKey { width: 1fr; height: 1; }
    """

    def __init__(self, number: int, label: str, action: str):
        super().__init__()
        self.number, self.label, self.action = number, label, action
        self.hovered = False

    def render(self) -> Text:
        colors = self.app.colors  # type: ignore[attr-defined]
        number = str(self.number)
        width = max(len(number) + 1, self.size.width)
        label = (self.label + " " * width)[:width - len(number) - 1]
        return Text.assemble((number, colors["key_number"]),
                             (label, colors["key_hover"] if self.hovered else colors["key_label"]), (" ", ""))

    def on_enter(self, _event: events.Enter) -> None:
        self.hovered = True
        self.refresh()

    def on_leave(self, _event: events.Leave) -> None:
        self.hovered = False
        self.refresh()

    def on_click(self) -> None:
        self.app.call_later(self.app.run_action, self.action)


# MARK: - Aplikácia --------------------------------------------------------------------------------

THEMES = {
    "modern": {"theme": "rscc-modern", "dir": "bold #61afef", "selected": "bold #e5c07b",
               "key_number": "#7f848e", "key_label": "#c8ccd4 on #343a46", "key_hover": "#ffffff on #44506a"},
    "classic": {"theme": "rscc-classic", "dir": "bold white", "selected": "bold yellow",
                "key_number": "#ffffff on #000000", "key_label": "#000000 on #00aaaa", "key_hover": "#000000 on #55ffff"},
    # Ako „Zelený terminál“ a „Jantárový terminál“ v okne appky (Theme.swift).
    "green": {"theme": "rscc-green", "dir": "bold #aaffbb", "selected": "bold #ffff55",
              "key_number": "#22aa44", "key_label": "#000000 on #22aa44", "key_hover": "#000000 on #33ff66"},
    "amber": {"theme": "rscc-amber", "dir": "bold #ffd060", "selected": "bold #ffffff",
              "key_number": "#b37b00", "key_label": "#1a1000 on #b37b00", "key_hover": "#1a1000 on #ffb000"},
}


class Commander(App):
    TITLE = "Rsync Commander"
    CSS = """
    Screen { layout: vertical; }
    #panes { height: 1fr; }
    #progress { height: auto; display: none; padding: 0 1; }
    #progress.running { display: block; }
    #progress ProgressBar { width: 1fr; }
    #progress Bar { width: 1fr; }
    #status { height: 1; padding: 0 1; color: $text-muted; }
    #keys { height: 1; }
    """
    BINDINGS = [
        Binding("tab", "switch", show=False, priority=True),
        Binding("f1", "help", show=False, priority=True),
        Binding("f2", "favorites", show=False, priority=True),
        Binding("f3", "view", show=False, priority=True),
        Binding("f4", "edit", show=False, priority=True),
        Binding("f5", "copy", show=False, priority=True),
        Binding("f6", "move", show=False, priority=True),
        Binding("shift+f6", "rename", show=False, priority=True),
        Binding("f7", "mkdir", show=False, priority=True),
        Binding("f8,delete", "delete", show=False, priority=True),
        Binding("f9", "menu", show=False, priority=True),
        Binding("f10,ctrl+q", "quit", show=False, priority=True),
        Binding("ctrl+r", "refresh", show=False),
        Binding("ctrl+u", "swap", show=False),
        Binding("ctrl+h", "hidden", show=False),
        Binding("ctrl+g", "goto", show=False),
        Binding("backspace", "up", show=False),
        Binding("insert,space", "toggle", show=False),
        Binding("shift+down", "toggle_step(1)", show=False),
        Binding("shift+up", "toggle_step(-1)", show=False),
        Binding("plus", "select('all')", show=False),
        Binding("minus", "select('none')", show=False),
        Binding("asterisk", "select('invert')", show=False),
    ]

    def __init__(self, left: str, right: str):
        super().__init__()
        self.settings = self.load_settings()
        self.show_hidden = bool(self.settings.get("hidden", False))
        self.theme_key = self.settings.get("theme") if self.settings.get("theme") in THEMES else "modern"
        self.start = (left, right)
        self.escape_at = 0.0
        self.transfer: subprocess.Popen | None = None
        self.askpass = AskpassServer(self)
        self.env = core.engine_env()
        self.env["RSCC_TUI_ASKPASS"] = self.askpass.variable
        # Vlastné ssh volania rozhrania (nový priečinok, mazanie, zobrazenie na serveri) sa na heslo pýtajú
        # cez askpass aj na macOS – inak by ssh písal výzvu priamo do terminálu, ktorý patrí rozhraniu.
        self.ssh_env = dict(self.env)
        own = core.askpass_script()
        if own:
            self.ssh_env.update({"SSH_ASKPASS": own, "SSH_ASKPASS_REQUIRE": "force"})
            self.ssh_env.setdefault("DISPLAY", ":0")
        self.active: Pane | None = None

    # Nastavenia rozhrania (téma, skryté súbory, posledné priečinky) – vlastný malý súbor, nie nastavenia okna.
    @staticmethod
    def settings_file() -> Path:
        return core.data_dir() / "rscc-tui.json"

    def load_settings(self) -> dict:
        try:
            data = json.loads(self.settings_file().read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def save_settings(self) -> None:
        left, right = self.query_one("#left", Pane), self.query_one("#right", Pane)
        data = {"theme": self.theme_key, "hidden": self.show_hidden, "left": left.path, "right": right.path,
                "default": core.panes_by_default()}
        try:
            self.settings_file().parent.mkdir(parents=True, exist_ok=True)
            self.settings_file().write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    @property
    def colors(self) -> dict:
        return THEMES[self.theme_key]

    def compose(self) -> ComposeResult:
        left, right = self.start
        with Horizontal(id="panes"):
            yield Pane(left, "left")
            yield Pane(right, "right")
        with Horizontal(id="progress"):
            yield Static(Text(""), id="progress-text")
            yield ProgressBar(total=100, show_eta=False, id="bar")
        yield Static(Text(""), id="status")
        labels = [(1, T("Pomoc"), "help"), (2, T("Obľúb."), "favorites"), (3, T("Zobraz"), "view"),
                  (4, T("Uprav"), "edit"), (5, T("Kopír."), "copy"), (6, T("Presuň"), "move"),
                  (7, T("NovýPr"), "mkdir"), (8, T("Zmaž"), "delete"), (9, T("Ponuka"), "menu"),
                  (10, T("Koniec"), "quit")]
        with Horizontal(id="keys"):
            for number, label, action in labels:
                yield FKey(number, label, action)

    def on_mount(self) -> None:
        self.register_theme(Theme(name="rscc-modern", primary="#3b82f6", secondary="#61afef", accent="#e5c07b",
                                  background="#1e2127", surface="#262a32", panel="#2f343e", error="#e06c75",
                                  warning="#e5c07b", success="#98c379", dark=True))
        self.register_theme(Theme(name="rscc-classic", primary="#00aaaa", secondary="#55ffff", accent="#ffff55",
                                  background="#0000aa", surface="#0000aa", panel="#0000aa", foreground="#55ffff",
                                  error="#ff5555", warning="#ffff55", success="#55ff55", dark=True))
        self.register_theme(Theme(name="rscc-green", primary="#33ff66", secondary="#22aa44", accent="#aaffbb",
                                  background="#000000", surface="#000000", panel="#0a1f0f", foreground="#33ff66",
                                  error="#ff5555", warning="#aaffbb", success="#33ff66", dark=True,
                                  variables={"block-cursor-background": "#33ff66", "block-cursor-foreground": "#000000",
                                             "text-muted": "#22aa44", "input-selection-background": "#22aa44"}))
        self.register_theme(Theme(name="rscc-amber", primary="#ffb000", secondary="#b37b00", accent="#ffd060",
                                  background="#1a1000", surface="#1a1000", panel="#2a1c00", foreground="#ffb000",
                                  error="#ff6040", warning="#ffd060", success="#ffb000", dark=True,
                                  variables={"block-cursor-background": "#ffb000", "block-cursor-foreground": "#1a1000",
                                             "text-muted": "#b37b00", "input-selection-background": "#b37b00"}))
        self.theme = self.colors["theme"]
        left, right = self.query_one("#left", Pane), self.query_one("#right", Pane)
        left.load()
        right.load()
        self.activate(left)
        if getattr(core, "PANES_JUST_ENABLED", False):
            self.notify(T("Samotné rscc odteraz otvorí panely. Vypnúť: F9 → Spúšťať panely samotným rscc, alebo rscc ui --no-default."),
                        timeout=12, markup=False)

    def activate(self, pane: Pane) -> None:
        self.active = pane
        for other in self.query(Pane):
            other.set_active(other is pane)

    @property
    def other(self) -> Pane:
        return self.query_one("#right" if self.active.id == "left" else "#left", Pane)

    def status(self, text: str) -> None:
        self.query_one("#status", Static).update(shown(text))

    # Esc a číslica = F1–F10 (terminály, ktoré F-klávesy neposielajú, napr. niektoré cez ssh).
    def on_key(self, event: events.Key) -> None:
        if event.key == "escape" and len(self.screen_stack) == 1:
            self.escape_at = time.monotonic()
            event.stop()
            return
        if self.escape_at and time.monotonic() - self.escape_at < 1.5 and event.character and event.character.isdigit():
            self.escape_at = 0.0
            number = int(event.character) or 10
            action = {1: "help", 2: "favorites", 3: "view", 4: "edit", 5: "copy", 6: "move", 7: "mkdir",
                      8: "delete", 9: "menu", 10: "quit"}[number]
            event.stop()
            self.call_later(self.run_action, action)
            return
        self.escape_at = 0.0

    # --- navigácia ---
    def action_switch(self) -> None:
        if len(self.screen_stack) == 1:
            self.activate(self.other)
        else:
            self.screen.focus_next()

    def check_action(self, action: str, parameters: tuple) -> bool | None:
        # Kým je otvorený dialóg, F-klávesy a Delete patria jemu (Delete maže znak v poli), nie panelom.
        if len(self.screen_stack) > 1 and action not in ("switch",):
            return False
        return True

    def action_up(self) -> None:
        self.active.go_up()

    def action_toggle(self) -> None:
        self.active.toggle()

    def action_toggle_step(self, step: int) -> None:
        self.active.toggle(step=step)

    def action_select(self, mode: str) -> None:
        self.active.select_all(mode)

    def action_refresh(self) -> None:
        for pane in self.query(Pane):
            pane.load(focus_name=pane.current_name())

    def action_swap(self) -> None:
        left, right = self.query_one("#left", Pane), self.query_one("#right", Pane)
        lp, rp = left.path, right.path
        left.load(rp)
        right.load(lp)

    def action_hidden(self) -> None:
        self.show_hidden = not self.show_hidden
        self.action_refresh()

    def action_theme(self) -> None:
        options = [("modern", T("Moderná tmavá")), ("classic", T("Klasická modrá (Norton / Volkov Commander)")),
                   ("green", T("Zelený terminál")), ("amber", T("Jantárový terminál"))]
        options = [(key, ("✓ " if key == self.theme_key else "  ") + label) for key, label in options]
        self.push_screen(Choose(T("Téma"), options), self.set_theme_key)

    def set_theme_key(self, key) -> None:
        if key not in THEMES:
            return
        self.theme_key = key
        self.theme = self.colors["theme"]
        for pane in self.query(Pane):
            pane.populate(keep=True)
        for key in self.query(FKey):
            key.refresh()

    def action_help(self) -> None:
        self.push_screen(HelpScreen())

    def action_goto(self) -> None:
        def go(value) -> None:
            if not value:
                return
            try:
                target = core.Favorites.resolve(value.strip())
            except core.UsageError as problem:
                self.notify(str(problem), severity="error", markup=False)
                return
            if not is_remote(target):
                target = os.path.abspath(os.path.expanduser(target))
            self.active.load(target)
        self.push_screen(Ask(T("Ísť na cestu…"), T("Cesta (aj server:/cesta alebo +obľúbená):"), self.active.path, "OK"), go)

    def action_favorites(self) -> None:
        items = core.Favorites.load()
        options = [(str(i), Text.assemble(core.safe(core.Favorites.title(item)), ("  " + core.safe(item["path"]), "dim")))
                   for i, item in enumerate(items)]

        def picked(key) -> None:
            if key is None:
                return
            path = items[int(key)]["path"]
            self.active.load(path if is_remote(path) else os.path.expanduser(path))
        self.push_screen(Choose(T("Obľúbené"), options, T("Žiadne obľúbené – pridáte ich v okne appky.")), picked)

    def action_menu(self) -> None:
        options = [("mirror", T("Zrkadliť do druhého panela…")), ("verify", T("Overiť voči druhému panelu")),
                   ("compare", T("Porovnať panely")), ("same", T("Rovnaký priečinok v druhom paneli")),
                   ("swap", T("Vymeniť panely")), ("goto", T("Ísť na cestu…")),
                   ("hidden", T("Skryté súbory: zobraziť / skryť")), ("theme", T("Téma…")),
                   ("default", ("✓ " if core.panes_by_default() else "  ") + T("Spúšťať panely samotným rscc")),
                   ("refresh", T("Obnoviť"))]
        if self.transfer is not None:
            options.insert(0, ("cancel", T("Zrušiť prenos")))

        def picked(key) -> None:
            if key == "same":
                self.other.load(self.active.path)
            elif key == "cancel":
                self.cancel_transfer()
            elif key == "default":
                enabled = not core.panes_by_default()
                try:
                    core.set_panes_by_default(enabled)
                except OSError as problem:
                    self.notify(core.safe(str(problem)), severity="error", markup=False)
                    return
                self.notify(T("Samotné rscc teraz otvorí dva panely.") if enabled
                            else T("Samotné rscc teraz vypíše prehľad príkazov (dva panely: rscc ui)."), markup=False)
            elif key:
                self.call_later(self.run_action, key)
        self.push_screen(Choose(T("Ponuka"), options), picked)

    # --- súbory ---
    def action_view(self) -> None:
        entry = self.active.current_entry()
        if not entry or entry["dir"]:
            return
        path = join(self.active.path, entry["name"])
        self._view(path)

    @work(thread=True)
    def _view(self, path: str) -> None:
        limit = Viewer.LIMIT
        try:
            if is_remote(path):
                host, inner = split_remote(path)
                arguments = [ssh_tool(), "-o", "ConnectTimeout=15", *ssh_options(host), "--", host,
                             f"head -c {limit + 1} -- {remote_arg(inner)}"]
                arguments, folder = exact_command(arguments)
                done = subprocess.run(arguments, capture_output=True, env={**self.ssh_env, "RSC_HOST": host},
                                      stdin=subprocess.DEVNULL, cwd=folder, timeout=120, **NO_WINDOW)
                if done.returncode != 0:
                    raise OSError(done.stderr.decode("utf-8", "replace").strip() or f"exit {done.returncode}")
                data = done.stdout
            else:
                with open(path, "rb") as handle:
                    data = handle.read(limit + 1)
        except (OSError, subprocess.SubprocessError) as problem:
            self.call_from_thread(self.notify, core.safe(str(problem)), severity="error", markup=False)
            return
        self.call_from_thread(self.push_screen, Viewer(display_path(path), data[:limit], len(data) > limit))

    def action_edit(self) -> None:
        entry = self.active.current_entry()
        if not entry or entry["dir"]:
            return
        if is_remote(self.active.path):
            self.notify(T("Upraviť sa dá len súbor na tomto počítači."), severity="warning", markup=False)
            return
        editor = os.environ.get("VISUAL") or os.environ.get("EDITOR") or next(
            (e for e in (["notepad"] if core.ON_WINDOWS else ["nano", "vim", "vi"]) if shutil.which(e)), None)
        if not editor:
            self.notify(T("Chýba editor – nastavte premennú EDITOR (napr. nano)."), severity="warning", markup=False)
            return
        with self.suspend():
            subprocess.call([*shlex.split(editor, posix=not core.ON_WINDOWS), join(self.active.path, entry["name"])])
        self.active.load(focus_name=entry["name"])

    def action_mkdir(self) -> None:
        pane = self.active

        def create(name) -> None:
            if not name:
                return
            if "/" in name or (core.ON_WINDOWS and "\\" in name):
                self.notify(T("Názov nesmie obsahovať lomku."), severity="error", markup=False)
                return
            self._fs_op(pane, "mkdir", [join(pane.path, name)], focus=name)
        self.push_screen(Ask(T("Nový priečinok"), T("Názov nového priečinka:"), "", T("Vytvoriť")), create)

    def action_rename(self) -> None:
        pane = self.active
        entry = pane.current_entry()
        if not entry:
            return

        def rename(name) -> None:
            if not name or name == entry["name"]:
                return
            if "/" in name or (core.ON_WINDOWS and "\\" in name):
                self.notify(T("Názov nesmie obsahovať lomku."), severity="error", markup=False)
                return
            self._fs_op(pane, "rename", [join(pane.path, entry["name"]), join(pane.path, name)], focus=name)
        self.push_screen(Ask(T("Premenovať"), T("Nový názov:"), entry["name"], T("Premenovať")), rename)

    def action_delete(self) -> None:
        pane = self.active
        items = pane.chosen()
        if not items:
            return
        what = core.safe(items[0]["name"]) if len(items) == 1 else T("%d položiek") % len(items)

        def confirmed(yes) -> None:
            if yes:
                pane.selected.clear()
                self._fs_op(pane, "delete", [join(pane.path, e["name"]) for e in items])
        self.push_screen(Confirm(T("Zmazať"), T("Zmazať %s? Nedá sa to vrátiť.") % what, T("Zmazať"), danger=True),
                         confirmed)

    @work(thread=True)
    def _fs_op(self, pane: Pane, operation: str, paths: list[str], focus: str | None = None) -> None:
        error = ""
        try:
            if is_remote(paths[0]):
                host = split_remote(paths[0])[0]
                inner = [split_remote(p)[1] for p in paths]
                if operation == "mkdir":
                    command = "mkdir -- " + remote_arg(inner[0])
                elif operation == "rename":
                    command = f"if [ -e {remote_arg(inner[1])} ]; then echo 'exists' >&2; exit 1; fi; " \
                              f"mv -- {remote_arg(inner[0])} {remote_arg(inner[1])}"
                    command = "sh -c " + shlex.quote(command)
                else:
                    command = "rm -rf -- " + " ".join(remote_arg(p) for p in inner)
                code, output = run_ssh(host, command, self.ssh_env)
                if code != 0:
                    error = output or f"exit {code}"
            elif operation == "mkdir":
                os.mkdir(paths[0])
            elif operation == "rename":
                if os.path.lexists(paths[1]):
                    raise FileExistsError(17, os.strerror(17), paths[1])
                os.rename(paths[0], paths[1])
            else:
                for path in paths:
                    if os.path.isdir(path) and not os.path.islink(path):
                        shutil.rmtree(path)
                    else:
                        os.remove(path)
        except OSError as problem:
            error = str(problem)
        if error:
            self.call_from_thread(self.notify, core.safe(error), severity="error", markup=False)
        self.call_from_thread(self._reload_after, pane, focus)

    def _reload_after(self, pane: Pane, focus: str | None) -> None:
        pane.load(focus_name=focus or pane.current_name())
        if self.other.path == pane.path:
            self.other.load(focus_name=self.other.current_name())

    # --- prenosy (jadro) ---
    def action_copy(self) -> None:
        self._ask_transfer("copy")

    def action_move(self) -> None:
        self._ask_transfer("move")

    def _ask_transfer(self, mode: str) -> None:
        if self.transfer is not None:
            self.notify(T("Prenos už beží – počkajte, kým skončí, alebo ho zrušte (F9)."), severity="warning", markup=False)
            return
        source = self.active
        items = source.chosen()
        if not items:
            self.notify(T("Nič nie je vybraté."), severity="warning", markup=False)
            return
        what = f"„{core.safe(items[0]['name'])}“" if len(items) == 1 else T("%d položiek") % len(items)
        title = T("Kopírovať") if mode == "copy" else T("Presunúť")
        label = (T("Kopírovať %s do:") if mode == "copy" else T("Presunúť %s do:")) % what

        def go(destination) -> None:
            if not destination:
                return
            try:
                destination = core.Favorites.resolve(destination.strip())
            except core.UsageError as problem:
                self.notify(str(problem), severity="error", markup=False)
                return
            sources = [join(source.path, e["name"]) for e in items]
            source.selected.clear()
            source.populate(keep=True)
            self.run_transfer(mode, sources, destination)
        self.push_screen(Ask(title, label, self.other.path, title), go)

    def action_mirror(self) -> None:
        if self.transfer is not None:
            self.notify(T("Prenos už beží – počkajte, kým skončí, alebo ho zrušte (F9)."), severity="warning", markup=False)
            return
        source, target = self.active.path, self.other.path
        message = Text(T("Zrkadliť „%s“ do „%s“?") % (core.safe(display_path(source)), core.safe(display_path(target)))
                       + "\n\n" + T("Cieľ bude presnou kópiou zdroja: čo v cieli je a v zdroji nie, sa ZMAŽE."))

        def go(yes) -> None:
            if yes:
                self.run_transfer("mirror", [source], target, contents=True)
        self.push_screen(Confirm(T("Zrkadliť"), message, T("Zrkadliť"), danger=True), go)

    def action_verify(self) -> None:
        if self.transfer is not None:
            self.notify(T("Prenos už beží – počkajte, kým skončí, alebo ho zrušte (F9)."), severity="warning", markup=False)
            return
        self.run_transfer("verify", [self.active.path], self.other.path, contents=True)

    def action_compare(self) -> None:
        self._compare(self.active.path, self.other.path)

    @work(thread=True)
    def _compare(self, left: str, right: str) -> None:
        self.call_from_thread(self.status, T("Porovnáva sa…"))
        command = [core.engine_or_exit(), "-language", core.LANG_CODE, "--compare", left, right, "--json"]
        done = subprocess.run(command, capture_output=True, text=True, env=self.env, stdin=subprocess.DEVNULL,
                              encoding="utf-8", errors="replace", **NO_WINDOW)
        try:
            data = json.loads(done.stdout.strip().splitlines()[-1]) if done.stdout.strip() else {}
        except ValueError:
            data = {}
        lines = []
        for key, value in data.items():
            if isinstance(value, list):
                lines.append(f"{key}: {len(value)}")
                lines += ["  " + (v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)) for v in value[:500]]
        text = "\n".join(lines) or (data.get("error") or done.stderr.strip() or T("Žiadne rozdiely."))
        self.call_from_thread(self.status, "")
        self.call_from_thread(self.push_screen, Viewer(T("Porovnanie") + f": {display_path(left)} ↔ {display_path(right)}",
                                                       text.encode("utf-8"), False))

    def run_transfer(self, mode: str, sources: list[str], destination: str, contents: bool = False) -> None:
        arguments = ["--headless", mode, destination, *sources]
        if contents:
            arguments.append("--contents")
        progress = self.query_one("#progress")
        progress.add_class("running")
        self.query_one("#bar", ProgressBar).update(progress=0)
        self.query_one("#progress-text", Static).update(Text(T("Prenos")))
        self._transfer(mode, arguments, destination)

    @work(thread=True, exclusive=True, group="transfer")
    def _transfer(self, mode: str, arguments: list[str], destination: str) -> None:
        command = [core.engine_or_exit(), "-language", core.LANG_CODE, *arguments, "--json", "--control"]
        host = core.remote_host(destination) if is_remote(destination) else next(
            (core.remote_host(a) for a in arguments[3:] if is_remote(a)), "")
        env = {**self.env, "RSC_HOST": host} if host else self.env
        try:
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env, bufsize=0,
                                       **NO_WINDOW)
        except OSError as problem:
            self.call_from_thread(self._transfer_done, {"ok": False, "text": str(problem)}, mode)
            return
        self.transfer = process
        result: dict = {}
        for raw in process.stdout:
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            if "output" in event:
                continue
            if event.get("done"):
                result = event
                continue
            if event.get("state") in ("running", "paused"):
                self.call_from_thread(self._transfer_progress, event)
        process.wait()
        self.transfer = None
        self.call_from_thread(self._transfer_done, result or {"ok": False, "text": f"exit {process.returncode}"}, mode)

    def _transfer_progress(self, event: dict) -> None:
        text = core.safe(event.get("text", ""))
        file = event.get("file") or ""
        if file and event.get("phase") == "transfer" and not core.STATS_LINE.match(file):
            text += "  " + core.safe(file)
        style = "bold cyan" if event.get("phase") == "verify" else ""
        self.query_one("#progress-text", Static).update(Text(("🛡 " if event.get("phase") == "verify" else "") + text,
                                                             style=style))
        if isinstance(event.get("percent"), (int, float)):
            self.query_one("#bar", ProgressBar).update(progress=event["percent"])

    def _transfer_done(self, result: dict, mode: str) -> None:
        self.query_one("#progress").remove_class("running")
        text = core.safe(result.get("text", ""))
        differences = result.get("differences") or []
        ok = bool(result.get("ok"))
        severity = "information" if ok and not differences else ("warning" if ok else "error")
        if result.get("missingRsync"):
            text += "\n" + core.T("Server nemá rsync. Skúste --via-ssh (prenos cez ssh a tar, bez overenia) alebo nainštalujte rsync na server.")
        elif result.get("rsyncStatus") in core.CONNECTION_STATUSES:
            text += "\n" + core.T("Spojenie so serverom alebo prihlásenie zlyhalo. Skontrolujte adresu, sieť a heslo alebo kľúč (heslo sa dá uložiť v appke).")
        self.notify(text, severity=severity, markup=False, timeout=8 if ok else 15)
        self.status(text.splitlines()[0] if text else "")
        if differences:
            body = (T("Rozdiely (%d):") % len(differences)) + "\n\n" + "\n".join(differences[:2000])
            self.push_screen(Viewer(T("Porovnanie"), body.encode("utf-8"), False))
        self.action_refresh()

    def cancel_transfer(self) -> None:
        process = self.transfer
        if process is None:
            return
        self.status(T("Prenos sa ruší…"))
        try:
            process.stdin.write(b"cancel\n")
            process.stdin.flush()
        except (OSError, ValueError):
            pass

    # --- heslá (volá AskpassServer z vlákna cez call_from_thread) ---
    def ask_password(self, request: dict, reply) -> None:
        prompt = core.safe(str(request.get("prompt", "")).strip())
        if request.get("kind") == "hostkey":
            message = Text(prompt)
            self.push_screen(Confirm(T("Neznámy server"), message, T("Dôverovať"), T("Nedôverovať")),
                             lambda yes: reply({"answer": "yes" if yes else "no"}))
            return
        label = prompt
        if request.get("rejected"):
            label = T("Uložené heslo server neprijal.") + "\n" + label
        save = T("Uložiť heslo do peňaženky systému") if request.get("can_save") else None

        def answered(value) -> None:
            if value is None:
                reply(None)
            else:
                reply(value if isinstance(value, dict) else {"answer": value, "save": False})
        self.push_screen(Ask(T("Heslo"), label, "", "OK", password=True, save_label=save), answered)

    def action_quit(self) -> None:
        self.cancel_transfer()
        self.save_settings()
        self.askpass.close()
        self.exit()


def run(paths: list[str], module) -> int:
    global core
    core = module
    saved: dict = {}
    try:
        saved = json.loads((core.data_dir() / "rscc-tui.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass

    def resolve(value: str | None, fallback: str) -> str:
        if not value:
            return fallback
        try:
            value = core.Favorites.resolve(value)
        except core.UsageError as problem:
            core.fail(str(problem))
            raise SystemExit(core.EXIT_USAGE) from None
        return value if is_remote(value) else os.path.abspath(os.path.expanduser(value))

    def usable(value) -> str | None:
        return value if isinstance(value, str) and (is_remote(value) or os.path.isdir(value)) else None

    left = resolve(paths[0] if paths else None, usable(saved.get("left")) or os.getcwd())
    right = resolve(paths[1] if len(paths) > 1 else None, usable(saved.get("right")) or str(Path.home()))
    Commander(left, right).run()
    return core.EXIT_OK
