#!/usr/bin/env python3
"""Test príkazu rscc bez siete: prenosy cez jadro (RSYNCCOMMANDER_ENGINE), návratové kódy, obľúbené (+meno),
čítanie nastavení okna Qt a kontrolné súčty. Spúšťa ho scripts/test.sh; každý riadok „ok …“ alebo „FAIL …“."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rscc  # noqa: E402

failed = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global failed
    if condition:
        print(f"ok    {name}")
    else:
        failed += 1
        print(f"FAIL  {name}" + (f"\n        {detail}" if detail else ""))


work = Path(tempfile.mkdtemp(prefix="rscc-test-"))
env = dict(os.environ, RSYNCCOMMANDER_LANG="sk", NO_COLOR="1", XDG_CONFIG_HOME=str(work / "config"))


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(HERE / "rscc.py"), *args], capture_output=True, text=True, env=env,
                          stdin=subprocess.DEVNULL, timeout=120)


src = work / "zdroj č. 1"
(src / "pod priečinok").mkdir(parents=True)
(src / "a.txt").write_bytes("ahoj\n".encode())   # bez prevodu konca riadka (Windows by zapísal \r\n)
(src / "pod priečinok" / "b.txt").write_text("svet\n", encoding="utf-8")
dst = work / "cieľ"

# Prenosy a návratové kódy.
r = run("copy", str(src), str(dst))
check("copy: kód 0", r.returncode == 0, r.stdout + r.stderr)
check("copy: súbory sú v cieli/zdroj", (dst / src.name / "pod priečinok" / "b.txt").read_text() == "svet\n")
check("copy: overené", "overené" in r.stdout, r.stdout)
r = run("verify", str(src), str(dst))
check("verify: zhoda = kód 0", r.returncode == 0, r.stdout + r.stderr)
(dst / src.name / "a.txt").write_text("iné\n", encoding="utf-8")
os.utime(dst / src.name / "a.txt", (1_000_000_000, 1_000_000_000))
r = run("verify", str(src), str(dst))
check("verify: rozdiel = kód 2", r.returncode == 2 and "a.txt" in r.stdout, r.stdout + r.stderr)
r = run("compare", str(src), str(dst / src.name))
check("compare: rozdiel = kód 2", r.returncode == 2 and "a.txt" in r.stdout, r.stdout + r.stderr)
r = run("copy", str(src) + "/", str(work / "obsah"))
check("lomka na konci = len obsah", (work / "obsah" / "a.txt").is_file() and not (work / "obsah" / src.name).exists(),
      r.stdout + r.stderr)
r = run("copy", "-n", str(src), str(work / "nanečisto"))
check("--dry-run nič nevytvorí", r.returncode == 0 and not (work / "nanečisto" / src.name).exists(), r.stdout + r.stderr)
r = run("mirror", str(src), str(dst))
check("mirror bez --yes a bez terminálu = kód 3", r.returncode == 3 and "--yes" in r.stderr, r.stdout + r.stderr)
(dst / src.name / "navyše.txt").write_text("x", encoding="utf-8")
r = run("mirror", "--yes", str(src), str(dst))
check("mirror --yes zmaže navyše", r.returncode == 0 and not (dst / src.name / "navyše.txt").exists(), r.stdout + r.stderr)
(work / "presun.txt").write_text("p", encoding="utf-8")
r = run("move", str(work / "presun.txt"), str(work / "presunuté"))
check("move: zdroj zmizol až po prenose", r.returncode == 0 and not (work / "presun.txt").exists()
      and (work / "presunuté" / "presun.txt").is_file(), r.stdout + r.stderr)
r = run("copy", str(work / "neexistuje"), str(dst))
check("chýbajúci zdroj = kód 3", r.returncode == 3, r.stdout + r.stderr)
r = run("copie", "a", "b", "c")
check("neznámy príkaz = kód 3", r.returncode == 3, r.stdout + r.stderr)
r = run("copy", "--nieco", str(src), str(dst))
check("neznáma voľba = kód 3", r.returncode == 3, r.stdout + r.stderr)
r = run("copy", "--json", str(src), str(work / "json"))
lines = [json.loads(line) for line in r.stdout.splitlines() if line.strip()]
check("--json: posledný riadok je výsledok", r.returncode == 0 and lines and lines[-1].get("done") and lines[-1].get("verified"),
      r.stdout[-500:])
check("--json: fáza overovania je v priebehu", any(e.get("phase") == "verify" for e in lines), r.stdout[-500:])
r = run("ls", str(src))
check("ls: priečinky aj súbory", r.returncode == 0 and "pod priečinok/" in r.stdout and "a.txt" in r.stdout, r.stdout + r.stderr)
r = run("ls", str(work / "neexistuje"))
check("ls: chyba = kód 1", r.returncode == 1, r.stdout + r.stderr)

# Kontrolné súčty.
r = run("sum", str(src / "a.txt"))
import hashlib  # noqa: E402
check("sum: sha256", r.stdout.split()[0] == hashlib.sha256(b"ahoj\n").hexdigest(), r.stdout)
(src / "SHA256SUMS").write_text(r.stdout.split()[0] + "  a.txt\n0000000000000000000000000000000000000000000000000000000000000000  pod priečinok/b.txt\n"
                                "1111111111111111111111111111111111111111111111111111111111111111  ../mimo.txt\n", encoding="utf-8")
r = run("sum", "--check", str(src / "SHA256SUMS"))
check("sum --check: nezhoda = kód 2, mimo priečinka sa nečíta", r.returncode == 2 and "1 z 2" in r.stdout, r.stdout + r.stderr)
r = run("sum", "--crc32", str(src / "a.txt"))
check("sum --crc32", r.returncode == 0 and len(r.stdout.split()[0]) == 8, r.stdout)

# Nastavenia okna Qt (Linux): presne to, čo zapísal QSettings v Qt 6.
check("INI: úvodzovky a spätné lomky", rscc.qt_ini_unescape(
    r'"[{\"path\": \"/home/x/Fotky \x10d. 1\", \"name\": \"Z\\\"a\"}]"') == '[{"path": "/home/x/Fotky č. 1", "name": "Z\\"a"}]')
check("INI: diakritika ako UTF-8", rscc.qt_ini_unescape('"ľščť, \\"x\\""') == 'ľščť, "x"')
check("INI: hodnota bez úvodzoviek", rscc.qt_ini_unescape(r'{\"a\": 1}') == '{"a": 1}')
check("INI: @@ na začiatku", rscc.qt_ini_unescape("@@divné") == "@divné")

rscc.LANG_CODE = "sk"
rscc.Settings._cache = {"favorites": json.dumps([
    {"path": str(src), "name": "Zálohy"}, {"path": "user@server:/data/fotky", "name": ""},
    {"path": "/a/rovnaké", "name": ""}, {"path": "/b/rovnaké", "name": ""}]),
    "favoriteNames": {}, "sshPorts": json.dumps({"user@server": 2222, "zlý": "x"})} if not rscc.ON_MAC else {
    "favorites": [str(src), "user@server:/data/fotky", "/a/rovnaké", "/b/rovnaké"], "favoriteNames": {str(src): "Zálohy"}}
check("+meno", rscc.Favorites.resolve("+zálohy") == str(src))
check("+meno/podpriečinok", rscc.Favorites.resolve("+Zálohy/pod priečinok") == str(src) + "/pod priečinok")
check("+server bez názvu podľa priečinka", rscc.Favorites.resolve("+fotky/2026") == "user@server:/data/fotky/2026")
for bad, label in (("+nič", "neexistuje"), ("+rovnaké", "nejednoznačné")):
    try:
        rscc.Favorites.resolve(bad)
        check(f"+meno {label} = chyba", False)
    except rscc.UsageError:
        check(f"+meno {label} = chyba", True)
check("obyčajná cesta ostane", rscc.Favorites.resolve("/x/+y") == "/x/+y")
if not rscc.ON_MAC:
    check("porty serverov pre jadro, zlé hodnoty vynechané",
          json.loads(rscc.Servers.environment()["RSC_SSH_PORTS"]) == {"user@server": 2222})

# Riadiace znaky v názvoch zo servera sa do terminálu nedostanú.
check("ESC v názve je viditeľné \\x1b", rscc.safe("a\x1b]0;x\x07b\x9b") == "a\\x1b]0;x\\x07b\\x9b")
if not rscc.ON_WINDOWS:   # NTFS riadiace znaky v názvoch nedovolí
    (src / "zlý\x1b[31mnázov").write_text("x", encoding="utf-8")
    r = run("ls", str(src))
    check("ls: ESC z názvu súboru sa nevypíše", "\x1b" not in r.stdout and "\\x1b[31m" in r.stdout, repr(r.stdout))

# Cesty: server vs. miestna cesta.
check("server:/cesta je server", rscc.is_remote("user@server:/a") and rscc.is_remote("server:a"))
check("miestna cesta s dvojbodkou nie je server", not rscc.is_remote("./a:b") and not rscc.is_remote("/x/a:b"))

# Heslo sa vydá len na výzvu, ktorú ssh skladá samo.
check("askpass: presná výzva", rscc.askpass_account("user@server", "user@server's password: ") == "user@server")
check("askpass: cudzia výzva nie", rscc.askpass_account("user@server", "Verification code:") is None)
check("askpass: podvrhnutý server nie", rscc.askpass_account("server", "x y@server's password:") is None)

# Uložené heslá: cez ssh, bez plochy, so zákazom správcu alebo premennou sa peňaženka nepoužije.
saved_env = {k: os.environ.pop(k) for k in ("SSH_CONNECTION", "SSH_CLIENT", "SSH_TTY", "RSCC_SAVED_PASSWORDS") if k in os.environ}
policy = work / "policy.conf"
rscc.policy_file = lambda: policy
os.environ["SSH_CONNECTION"] = "10.0.0.1 5000 10.0.0.2 22"
check("heslá: cez ssh sa peňaženka nepoužije", rscc.Secrets.blocked() == "ssh" and not rscc.Secrets.available())
check("heslá: rozhodnutie ide aj do jadra a askpass", rscc.engine_env().get("RSCC_SAVED_PASSWORDS") == "off")
del os.environ["SSH_CONNECTION"]
os.environ["RSCC_SAVED_PASSWORDS"] = "off"
check("heslá: RSCC_SAVED_PASSWORDS=off", rscc.Secrets.blocked() == "env")
del os.environ["RSCC_SAVED_PASSWORDS"]
policy.write_text("# nastavenie správcu\nSaved-Passwords = Off   # žiadne uložené heslá\n", encoding="utf-8")
check("heslá: zákaz správcu v policy.conf", rscc.Secrets.blocked() == "policy" and not rscc.Secrets.available())
policy.write_text("saved-passwords = on\n", encoding="utf-8")
if not rscc.ON_WINDOWS and not rscc.ON_MAC:
    display = {k: os.environ.pop(k) for k in ("DISPLAY", "WAYLAND_DISPLAY") if k in os.environ}
    check("heslá: bez plochy (server) sa peňaženka nepoužije", rscc.Secrets.blocked() == "desktop")
    os.environ.update(display)
os.environ.update(saved_env)

print("Všetko prešlo." if not failed else f"Zlyhalo: {failed}")
sys.exit(1 if failed else 0)
