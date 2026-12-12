#!/usr/bin/env python3
"""Skúška dvojpanelového rozhrania rscc (linux/rscc_tui.py) bez terminálu – Textual Pilot (run_test).

Spúšťa scripts/test.sh s RSYNCCOMMANDER_ENGINE na práve zostavené jadro a Textualom z build/tui-vendor
(./scripts/tui-vendor.sh). Overuje: výpis oboch panelov, Tab, Enter/Backspace, výber, F7 nový priečinok,
Shift+F6 premenovanie, F5 kopírovanie cez jadro (s overením), F6 presun, F8 zmazanie, Esc+číslica namiesto F-klávesu,
názov s markupom „[bold]…“ sa zobrazí doslova, prepnutie témy, askpass cez 127.0.0.1 s tokenom.
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
for folder in (HERE / "vendor", HERE.parent / "build" / "tui-vendor"):
    if (folder / "textual").is_dir():
        sys.path.insert(0, str(folder))
        break
sys.path.insert(0, str(HERE))

import rscc  # noqa: E402
import rscc_tui  # noqa: E402

FAILED = []


def check(condition: bool, name: str) -> None:
    print(("ok    " if condition else "FAIL  ") + name)
    if not condition:
        FAILED.append(name)


async def wait_for(pilot, condition, timeout: float = 30.0) -> bool:
    for _ in range(int(timeout / 0.1)):
        if condition():
            return True
        await pilot.pause(0.1)
    return condition()


def names(pane) -> list[str]:
    return [row.key.value for row in pane.table.ordered_rows]


def cell_text(pane, key: str) -> str:
    return str(pane.table.get_row(key)[0])


async def main() -> int:
    rscc.LANG_CODE = "sk"
    rscc_tui.core = rscc
    work = Path(tempfile.mkdtemp(prefix="rscc-tui-"))
    os.environ["XDG_DATA_HOME"] = str(work / "data")  # nastavenia rozhrania nie do domovského priečinka
    left, right = work / "left", work / "right"
    (left / "Photos").mkdir(parents=True)
    right.mkdir()
    (left / "Photos" / "a.jpg").write_bytes(os.urandom(200_000))
    (left / "notes.txt").write_text("hello\n", encoding="utf-8")
    (left / "[bold red]x[link=https:]y").write_text("markup\n", encoding="utf-8")
    try:
        app = rscc_tui.Commander(str(left), str(right))
        app.settings_file = lambda: work / "rscc-tui.json"  # type: ignore[method-assign]
        async with app.run_test(size=(120, 36)) as pilot:
            lp, rp = app.query_one("#left", rscc_tui.Pane), app.query_one("#right", rscc_tui.Pane)
            await wait_for(pilot, lambda: not lp.loading and not rp.loading)
            check(names(lp)[:1] == [".."] and "Photos" in names(lp) and "notes.txt" in names(lp), "ľavý panel vypísaný")
            check(cell_text(lp, "[bold red]x[link=https:]y") == "[bold red]x[link=https:]y", "názov s markupom sa zobrazí doslova")
            check(app.active is lp, "aktívny je ľavý panel")
            await pilot.press("tab")
            check(app.active is rp, "Tab prepne panel")
            await pilot.press("tab")

            # Enter do priečinka, Backspace späť s kurzorom na ňom
            lp.table.move_cursor(row=names(lp).index("Photos"))
            await pilot.press("enter")
            await wait_for(pilot, lambda: lp.path.endswith("Photos") and not lp.loading)
            check("a.jpg" in names(lp), "Enter otvorí priečinok")
            await pilot.press("backspace")
            await wait_for(pilot, lambda: lp.path == str(left) and not lp.loading)
            check(lp.current_name() == "Photos", "Backspace o úroveň vyššie, kurzor na priečinku")

            # F7 nový priečinok
            await pilot.press("f7")
            await pilot.pause()
            for ch in "Docs":
                await pilot.press(ch)
            await pilot.press("enter")
            await wait_for(pilot, lambda: "Docs" in names(lp))
            check((left / "Docs").is_dir(), "F7 vytvorí priečinok")

            # Shift+F6 premenovanie
            lp.table.move_cursor(row=names(lp).index("Docs"))
            await pilot.press("shift+f6")
            await pilot.pause()
            inp = app.screen.query_one(rscc_tui.Input)
            inp.value = "Documents"
            await pilot.press("enter")
            await wait_for(pilot, lambda: "Documents" in names(lp))
            check((left / "Documents").is_dir() and not (left / "Docs").exists(), "Shift+F6 premenuje")

            # výber Insert a F5 kopírovanie do druhého panela (jadro, overenie)
            lp.table.move_cursor(row=names(lp).index("Photos"))
            await pilot.press("insert")
            check(lp.selected == {"Photos"}, "Insert vyberie položku")
            await pilot.press("f5")
            await pilot.pause()
            check(isinstance(app.screen, rscc_tui.Ask) and app.screen.query_one(rscc_tui.Input).value == str(right),
                  "F5 ponúkne cieľ z druhého panela")
            await pilot.press("enter")
            await wait_for(pilot, lambda: (right / "Photos" / "a.jpg").exists() and app.transfer is None, 60)
            await pilot.pause(0.5)
            check((right / "Photos" / "a.jpg").read_bytes() == (left / "Photos" / "a.jpg").read_bytes(),
                  "F5 skopíruje cez jadro")
            await wait_for(pilot, lambda: "Photos" in names(rp))
            check("Photos" in names(rp), "druhý panel sa po prenose obnoví")
            check(not lp.selected, "výber sa po prenose zruší")

            # Esc 6 = F6 presun
            lp.table.move_cursor(row=names(lp).index("notes.txt"))
            await pilot.press("escape", "6")
            await pilot.pause()
            check(isinstance(app.screen, rscc_tui.Ask), "Esc a 6 otvorí presun (F6)")
            await pilot.press("enter")
            await wait_for(pilot, lambda: (right / "notes.txt").exists() and not (left / "notes.txt").exists()
                           and app.transfer is None, 60)
            check((right / "notes.txt").exists() and not (left / "notes.txt").exists(), "F6 presunie")

            # F8 zmazanie s potvrdením
            await wait_for(pilot, lambda: "Documents" in names(lp) and not lp.loading)
            lp.table.move_cursor(row=names(lp).index("Documents"))
            await pilot.press("f8")
            await pilot.pause()
            check(isinstance(app.screen, rscc_tui.Confirm), "F8 sa opýta")
            await pilot.press("f5")  # F-klávesy v dialógu nespúšťajú panelové funkcie
            await pilot.pause()
            check(isinstance(app.screen, rscc_tui.Confirm), "F5 v dialógu nič nespustí")
            app.screen.query_one("#yes", rscc_tui.Button).press()
            await wait_for(pilot, lambda: not (left / "Documents").exists())
            check(not (left / "Documents").exists(), "F8 zmaže")

            # Shift+šípky: označiť dve položky, Shift+↑ jednu vráti, F8 zmaže označené
            (left / "x1.txt").write_text("1", encoding="utf-8")
            (left / "x2.txt").write_text("2", encoding="utf-8")
            (left / "x3.txt").write_text("3", encoding="utf-8")
            await app.run_action("refresh")
            await wait_for(pilot, lambda: "x3.txt" in names(lp) and not lp.loading)
            lp.table.move_cursor(row=names(lp).index("x1.txt"))
            await pilot.press("shift+down", "shift+down", "shift+down")
            check(lp.selected == {"x1.txt", "x2.txt", "x3.txt"}, "Shift+↓ označuje ďalšie položky")
            await pilot.press("shift+up")
            check(lp.selected == {"x1.txt", "x2.txt"}, "Shift+↑ označenie vráti")
            await pilot.press("f8")
            await pilot.pause()
            app.screen.query_one("#yes", rscc_tui.Button).press()
            await wait_for(pilot, lambda: not (left / "x1.txt").exists() and not (left / "x2.txt").exists())
            check(not (left / "x1.txt").exists() and not (left / "x2.txt").exists() and (left / "x3.txt").exists(),
                  "F8 zmaže označené položky, ostatné nechá")

            # téma
            before = app.theme
            await app.run_action("theme")
            await pilot.pause()
            check(isinstance(app.screen, rscc_tui.Choose), "F9 → Téma ponúkne zoznam tém")
            await pilot.press("escape")
            for key in ("green", "amber", "classic"):
                app.set_theme_key(key)
                await pilot.pause()
            check(app.theme != before and app.theme_key == "classic" and app.theme == "rscc-classic", "prepnutie témy")

            # askpass: správny token dostane odpoveď z dialógu, zlý token nič
            def ask(token: str):
                env = {**os.environ, "RSCC_TUI_ASKPASS": f"{app.askpass.port}:{token}", "RSC_HOST": "srv.example"}
                return subprocess.Popen([sys.executable, str(HERE / "rscc.py"), "--askpass", "me@srv.example's password:"],
                                        stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, env=env, text=True)
            process = ask(app.askpass.token)
            await wait_for(pilot, lambda: isinstance(app.screen, rscc_tui.Ask), 15)
            check(isinstance(app.screen, rscc_tui.Ask) and app.screen.password, "askpass otvorí dialóg na heslo")
            app.screen.query_one(rscc_tui.Input).value = "s3cret"
            await pilot.press("enter")
            for _ in range(100):
                if process.poll() is not None:
                    break
                await pilot.pause(0.1)
            check(process.poll() == 0 and process.stdout.read().strip() == "s3cret", "askpass vráti heslo z dialógu")
            bad = ask("0" * 64)
            for _ in range(100):
                if bad.poll() is not None:
                    break
                await pilot.pause(0.1)
            check(bad.poll() == 1 and not isinstance(app.screen, rscc_tui.Ask), "askpass so zlým tokenom nič nedostane")

            await pilot.press("f10")
        check(json.loads((work / "rscc-tui.json").read_text())["theme"] == "classic", "nastavenia sa uložia")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print()
    print("Všetko prešlo." if not FAILED else f"Zlyhalo: {len(FAILED)}")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
