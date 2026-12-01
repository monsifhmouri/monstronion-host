#!/usr/bin/env python3
"""
MONSTRONION HOST
Publish a website as a Tor onion service straight from your terminal.

Author : Monsif Hmouri
License: MIT
"""
import argparse
import functools
import json
import os
import platform
import re
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

VERSION = "1.0.0"
AUTHOR = "Monsif Hmouri"
HOME = Path(os.environ.get("MONSTRONION_HOME", Path.home() / ".monstronion"))
SITES = HOME / "sites"
SCRIPT = Path(__file__).resolve()
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")

# ----------------------------------------------------------------- styling
USE_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def c(text, code):
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else str(text)


def green(t): return c(t, "92")
def red(t): return c(t, "91")
def yellow(t): return c(t, "93")
def cyan(t): return c(t, "96")
def dim(t): return c(t, "90")
def bold(t): return c(t, "1")


def ok(msg): print(f" {green('[+]')} {msg}")
def info(msg): print(f" {cyan('[*]')} {msg}")
def warn(msg): print(f" {yellow('[!]')} {msg}")
def err(msg): print(f" {red('[x]')} {msg}")


BANNER = r"""
  __  __  ___  _   _ ____ _____ ____   ___  _   _ ___ ___  _   _
 |  \/  |/ _ \| \ | / ___|_   _|  _ \ / _ \| \ | |_ _/ _ \| \ | |
 | |\/| | | | |  \| \___ \ | | | |_) | | | |  \| || | | | |  \| |
 | |  | | |_| | |\  |___) || | |  _ <| |_| | |\  || | |_| | |\  |
 |_|  |_|\___/|_| \_|____/ |_| |_| \_\\___/|_| \_|___\___/|_| \_|
                        H  O  S  T
"""


def banner():
    print(cyan(BANNER))
    print(f"   {bold('Onion hosting from your terminal')}  {dim('v' + VERSION + ' by ' + AUTHOR)}\n")


# ----------------------------------------------------------------- helpers
def alive(pid):
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError):
        return False


def kill(pid):
    if not alive(pid) or pid == os.getpid():
        return
    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(30):
            if not alive(pid):
                return
            time.sleep(0.1)
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def parse_duration(text):
    m = re.fullmatch(r"(\d+)\s*([smhd]?)", text.strip().lower())
    if not m:
        raise ValueError("use a number plus s/m/h/d, e.g. 30m, 2h, 1d")
    return int(m.group(1)) * {"": 60, "s": 1, "m": 60, "h": 3600, "d": 86400}[m.group(2)]


def human(secs):
    secs = int(secs)
    d, r = divmod(secs, 86400)
    h, r = divmod(r, 3600)
    m, s = divmod(r, 60)
    return " ".join(p for p in (f"{d}d" if d else "", f"{h}h" if h else "", f"{m}m" if m else "", f"{s}s" if not (d or h or m) else "") if p)


def ask(prompt, default=""):
    try:
        v = input(f" {cyan('>')} {prompt}{(' [' + default + ']') if default else ''}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)
    return v or default


def confirm(prompt):
    return ask(prompt + " (y/N)").lower() in ("y", "yes")


# -------------------------------------------------------------- site model
def sdir(name):
    return SITES / name


def valid_name(name):
    if not NAME_RE.match(name or ""):
        err("Site name: lowercase letters, digits, - or _ (max 32 chars).")
        return False
    return True


def exists(name):
    if not (sdir(name) / "site.json").exists():
        err(f"No such site: {name}")
        return False
    return True


def load(name):
    return json.loads((sdir(name) / "site.json").read_text())


def save(name, meta):
    (sdir(name) / "site.json").write_text(json.dumps(meta, indent=2))


def all_sites():
    if not SITES.exists():
        return []
    return sorted(p.name for p in SITES.iterdir() if (p / "site.json").exists())


def onion(name):
    f = sdir(name) / "hs" / "hostname"
    return f.read_text().strip() if f.exists() else None


def running(name):
    m = load(name)
    return alive(m.get("tor_pid")) and alive(m.get("web_pid"))


# ------------------------------------------------------------ dependencies
def find_tor():
    return shutil.which("tor")


def install_tor():
    sudo = [] if os.geteuid() == 0 else (["sudo"] if shutil.which("sudo") else None)
    if sudo is None:
        err("Not root and sudo is missing. Install 'tor' manually.")
        return False
    managers = [
        ("apt-get", [["apt-get", "update"], ["apt-get", "install", "-y", "tor"]]),
        ("dnf", [["dnf", "install", "-y", "tor"]]),
        ("yum", [["yum", "install", "-y", "tor"]]),
        ("pacman", [["pacman", "-Sy", "--noconfirm", "tor"]]),
        ("apk", [["apk", "add", "tor"]]),
        ("zypper", [["zypper", "--non-interactive", "install", "tor"]]),
    ]
    for exe, steps in managers:
        if shutil.which(exe):
            info(f"Installing Tor with {exe} ...")
            for step in steps:
                if subprocess.call(sudo + step) != 0:
                    err("Installation failed.")
                    return False
            return find_tor() is not None
    err("No supported package manager found (apt, dnf, yum, pacman, apk, zypper).")
    return False


def ensure_tor():
    if find_tor():
        return True
    warn("Tor is not installed.")
    if confirm("Install it automatically now?"):
        if install_tor():
            ok("Tor installed.")
            return True
    return False


# ------------------------------------------------------------- web server
class Handler(SimpleHTTPRequestHandler):
    def version_string(self):
        return "web"

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def list_directory(self, path):  # never expose directory listings
        self.send_error(404)
        return None


def run_web(port, directory):
    handler = functools.partial(Handler, directory=directory)
    ThreadingHTTPServer(("127.0.0.1", int(port)), handler).serve_forever()


# --------------------------------------------------------------- commands
DEFAULT_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{name}</title>
<style>body{{background:#0b0f14;color:#d6e2f0;font-family:system-ui,sans-serif;display:grid;place-items:center;height:100vh;margin:0}}
h1{{font-weight:300;letter-spacing:.2em}}p{{opacity:.6}}</style></head>
<body><div style="text-align:center"><h1>{name}</h1><p>Hosted on Tor with MONSTRONION HOST</p></div></body></html>
"""


def cmd_new(name, src=None):
    if not valid_name(name):
        return
    if (sdir(name) / "site.json").exists():
        err("A site with this name already exists.")
        return
    www = sdir(name) / "www"
    www.mkdir(parents=True)
    hs = sdir(name) / "hs"
    hs.mkdir()
    os.chmod(hs, 0o700)
    if src:
        src = Path(src).expanduser()
        if not src.is_dir():
            err("Source folder not found.")
            shutil.rmtree(sdir(name))
            return
        shutil.copytree(src, www, dirs_exist_ok=True)
        ok(f"Copied files from {src}")
    else:
        (www / "index.html").write_text(DEFAULT_PAGE.format(name=name))
        ok("Created a starter index.html")
    if not (www / "index.html").exists():
        warn("No index.html found in the site folder.")
    save(name, {"name": name, "created": int(time.time()), "web_pid": 0, "tor_pid": 0,
                "reaper_pid": 0, "port": 0, "expires": 0})
    ok(f"Site '{name}' created. Files folder: {www}")


def torrc_for(name, port):
    d = sdir(name)
    rc = d / "torrc"
    rc.write_text(
        f"DataDirectory {d / 'tor-data'}\n"
        f"HiddenServiceDir {d / 'hs'}\n"
        f"HiddenServicePort 80 127.0.0.1:{port}\n"
        "SocksPort 0\n"
        "AvoidDiskWrites 1\n"
        f"Log notice file {d / 'tor.log'}\n"
    )
    (d / "tor-data").mkdir(exist_ok=True)
    os.chmod(d / "tor-data", 0o700)
    return rc


def cmd_start(name, duration=None, quiet=False):
    if not exists(name):
        return False
    if running(name):
        info("Already running.")
        cmd_url(name)
        return True
    if not ensure_tor():
        err("Tor is required.")
        return False
    m = load(name)
    kill(m.get("web_pid"))
    kill(m.get("tor_pid"))
    d = sdir(name)
    (d / "tor.log").write_text("")
    port = free_port()
    rc = torrc_for(name, port)
    dn = subprocess.DEVNULL
    web = subprocess.Popen([sys.executable, str(SCRIPT), "_web", str(port), str(d / "www")],
                           stdin=dn, stdout=dn, stderr=dn, start_new_session=True)
    tor = subprocess.Popen([find_tor(), "-f", str(rc)], stdin=dn, stdout=dn, stderr=dn,
                           start_new_session=True)
    m.update(web_pid=web.pid, tor_pid=tor.pid, port=port, expires=0, reaper_pid=0)
    info("Starting Tor and bootstrapping (this can take up to a minute) ...")
    frames = "|/-\\"
    start = time.time()
    ready = False
    i = 0
    while time.time() - start < 120:
        if tor.poll() is not None:
            break
        log = (d / "tor.log").read_text(errors="ignore")
        pct = re.findall(r"Bootstrapped (\d+)%", log)
        p = pct[-1] if pct else "0"
        if not quiet:
            print(f"\r   {frames[i % 4]} Bootstrapped {p}%   ", end="", flush=True)
        i += 1
        if p == "100" and onion(name):
            ready = True
            break
        time.sleep(0.4)
    if not quiet:
        print()
    if not ready:
        err("Tor failed to start. Last log lines:")
        print(dim("\n".join((d / "tor.log").read_text(errors="ignore").splitlines()[-8:])))
        save(name, m)
        cmd_stop(name, quiet=True)
        return False
    if duration:
        secs = parse_duration(duration)
        m["expires"] = int(time.time()) + secs
        reaper = subprocess.Popen(
            ["sh", "-c", f"sleep {secs}; exec '{sys.executable}' '{SCRIPT}' stop {name}"],
            stdin=dn, stdout=dn, stderr=dn, start_new_session=True)
        m["reaper_pid"] = reaper.pid
    save(name, m)
    ok(f"'{name}' is LIVE" + (f" for {human(parse_duration(duration))}" if duration else " (until you stop it)"))
    print(f"\n   {bold('http://' + onion(name))}\n")
    print(dim("   Open this address in Tor Browser."))
    return True


def cmd_stop(name, quiet=False):
    if not exists(name):
        return
    m = load(name)
    kill(m.get("reaper_pid"))
    kill(m.get("web_pid"))
    kill(m.get("tor_pid"))
    m.update(web_pid=0, tor_pid=0, reaper_pid=0, expires=0)
    save(name, m)
    if not quiet:
        ok(f"'{name}' stopped.")


def cmd_url(name):
    if not exists(name):
        return
    o = onion(name)
    if o:
        print(f"   {bold('http://' + o)}")
    else:
        warn("No address yet. Start the site once to generate it.")


def cmd_list():
    names = all_sites()
    if not names:
        info("No sites yet. Create one with: monstronion new <name>")
        return
    print(f"   {'SITE':<16}{'STATE':<10}{'LEFT':<10}ADDRESS")
    for n in names:
        m = load(n)
        up = running(n)
        left = human(m["expires"] - time.time()) if up and m.get("expires") else ("-" if not up else "forever")
        state = green("online") if up else dim("offline")
        pad = 10 + (len(state) - len("online" if up else "offline"))
        print(f"   {n:<16}{state:<{pad}}{left:<10}{onion(n) or dim('(not generated)')}")


def cmd_logs(name, lines=30):
    if not exists(name):
        return
    f = sdir(name) / "tor.log"
    if f.exists():
        print("\n".join(f.read_text(errors="ignore").splitlines()[-lines:]))


def cmd_backup(name, out=None):
    if not exists(name):
        return
    out = Path(out or f"{name}-keys-{time.strftime('%Y%m%d')}.tar.gz").expanduser()
    with tarfile.open(out, "w:gz") as t:
        t.add(sdir(name) / "hs", arcname="hs")
    os.chmod(out, 0o600)
    ok(f"Keys saved to {out}")
    warn("Anyone with this file can impersonate your onion address. Keep it private.")


def cmd_restore(name, archive):
    if not exists(name):
        return
    if running(name):
        err("Stop the site first.")
        return
    hs = sdir(name) / "hs"
    with tarfile.open(Path(archive).expanduser()) as t:
        for member in t.getmembers():
            target = (sdir(name) / member.name).resolve()
            if not str(target).startswith(str(sdir(name).resolve())) or not member.name.startswith("hs"):
                err("Unsafe archive.")
                return
        t.extractall(sdir(name), filter="data") if sys.version_info >= (3, 12) else t.extractall(sdir(name))
    os.chmod(hs, 0o700)
    ok("Keys restored. Your old address will return on next start.")


def cmd_rotate(name):
    if not exists(name):
        return
    if not confirm("This permanently destroys the current address. Continue?"):
        return
    cmd_stop(name, quiet=True)
    shutil.rmtree(sdir(name) / "hs")
    (sdir(name) / "hs").mkdir()
    os.chmod(sdir(name) / "hs", 0o700)
    ok("Old keys deleted. A new address will be created on next start.")


def cmd_delete(name):
    if not exists(name):
        return
    if confirm(f"Delete '{name}' and its keys forever?"):
        cmd_stop(name, quiet=True)
        shutil.rmtree(sdir(name))
        ok("Deleted.")


def unit_path(name):
    return Path.home() / ".config/systemd/user" / f"monstronion-{name}.service"


def cmd_autostart(name, enable=True):
    if not exists(name):
        return
    if not shutil.which("systemctl"):
        err("systemd not found.")
        return
    u = unit_path(name)
    if enable:
        u.parent.mkdir(parents=True, exist_ok=True)
        u.write_text(
            "[Unit]\nDescription=MONSTRONION HOST - %s\nAfter=network-online.target\n\n"
            "[Service]\nType=oneshot\nRemainAfterExit=yes\n"
            f"ExecStart={sys.executable} {SCRIPT} start {name} --quiet\n"
            f"ExecStop={sys.executable} {SCRIPT} stop {name}\n\n"
            "[Install]\nWantedBy=default.target\n" % name)
        subprocess.call(["systemctl", "--user", "daemon-reload"])
        subprocess.call(["systemctl", "--user", "enable", "--now", u.name])
        ok("Autostart enabled (runs 24/7, survives reboot).")
        info("On a VPS also run once:  sudo loginctl enable-linger $USER")
    else:
        subprocess.call(["systemctl", "--user", "disable", "--now", u.name])
        u.unlink(missing_ok=True)
        ok("Autostart disabled.")


def cmd_doctor():
    t = find_tor()
    ver = subprocess.run([t, "--version"], capture_output=True, text=True).stdout.splitlines()[0] if t else None
    rows = [("Python", platform.python_version(), True),
            ("Tor", ver or "missing", bool(t)),
            ("systemd", "available" if shutil.which("systemctl") else "not found", bool(shutil.which("systemctl"))),
            ("Data folder", str(HOME), True)]
    for k, v, good in rows:
        print(f"   {(green('OK ') if good else red('NO ')) } {k:<12}{v}")
    if not t and confirm("Install Tor now?"):
        install_tor()


# ------------------------------------------------------------- interactive
def pick_site(prompt="Site name"):
    names = all_sites()
    if not names:
        warn("No sites yet.")
        return None
    print(dim("   Sites: " + ", ".join(names)))
    n = ask(prompt, names[0] if len(names) == 1 else "")
    return n if n in names else (err("Unknown site.") or None)


def menu():
    while True:
        os.system("clear" if os.name != "nt" else "cls")
        banner()
        cmd_list()
        print(f"""
   {bold('1')}  Create site            {bold('6')}  Show address
   {bold('2')}  Start site             {bold('7')}  Backup keys
   {bold('3')}  Start for a time       {bold('8')}  Restore keys
   {bold('4')}  Stop site              {bold('9')}  Auto-start 24/7 (systemd)
   {bold('5')}  Logs                   {bold('R')}  New address (rotate)
   {bold('D')}  Delete site            {bold('C')}  Check requirements
   {bold('Q')}  Quit
""")
        ch = ask("Choose").lower()
        print()
        if ch == "q":
            return
        if ch == "1":
            n = ask("Site name")
            src = ask("Folder with your website files (empty = starter page)")
            cmd_new(n, src or None)
        elif ch == "c":
            cmd_doctor()
        else:
            n = pick_site()
            if n:
                if ch == "2": cmd_start(n)
                elif ch == "3": cmd_start(n, ask("For how long (30m, 2h, 1d)", "1h"))
                elif ch == "4": cmd_stop(n)
                elif ch == "5": cmd_logs(n)
                elif ch == "6": cmd_url(n)
                elif ch == "7": cmd_backup(n)
                elif ch == "8": cmd_restore(n, ask("Path to backup .tar.gz"))
                elif ch == "9": cmd_autostart(n, ask("enable or disable", "enable") == "enable")
                elif ch == "r": cmd_rotate(n)
                elif ch == "d": cmd_delete(n)
        ask("Press Enter to continue")


# -------------------------------------------------------------------- main
def main():
    if len(sys.argv) > 1 and sys.argv[1] == "_web":
        run_web(sys.argv[2], sys.argv[3])
        return
    SITES.mkdir(parents=True, exist_ok=True)
    p = argparse.ArgumentParser(prog="monstronion", description="MONSTRONION HOST - Tor onion hosting")
    p.add_argument("-v", "--version", action="version", version=f"MONSTRONION HOST {VERSION} by {AUTHOR}")
    sub = p.add_subparsers(dest="cmd")
    a = sub.add_parser("new", help="create a site"); a.add_argument("name"); a.add_argument("--from", dest="src", help="folder with your files")
    a = sub.add_parser("start", help="start a site"); a.add_argument("name"); a.add_argument("--for", dest="duration", help="auto-stop after e.g. 30m, 2h, 1d"); a.add_argument("--quiet", action="store_true")
    for n, h in (("stop", "stop a site"), ("url", "print onion address"), ("logs", "show tor log"),
                 ("rotate", "generate a brand-new address"), ("delete", "delete a site"),
                 ("enable", "start automatically at boot (24/7)"), ("disable", "remove autostart")):
        sub.add_parser(n, help=h).add_argument("name")
    a = sub.add_parser("backup", help="export onion keys"); a.add_argument("name"); a.add_argument("-o", "--out")
    a = sub.add_parser("restore", help="import onion keys"); a.add_argument("name"); a.add_argument("archive")
    sub.add_parser("list", help="list sites")
    sub.add_parser("doctor", help="check / install requirements")
    sub.add_parser("menu", help="interactive control panel")
    args = p.parse_args()

    if args.cmd in (None, "menu"):
        return menu()
    {
        "new": lambda: cmd_new(args.name, args.src),
        "start": lambda: cmd_start(args.name, args.duration, args.quiet),
        "stop": lambda: cmd_stop(args.name),
        "url": lambda: cmd_url(args.name),
        "logs": lambda: cmd_logs(args.name),
        "rotate": lambda: cmd_rotate(args.name),
        "delete": lambda: cmd_delete(args.name),
        "enable": lambda: cmd_autostart(args.name, True),
        "disable": lambda: cmd_autostart(args.name, False),
        "backup": lambda: cmd_backup(args.name, args.out),
        "restore": lambda: cmd_restore(args.name, args.archive),
        "list": cmd_list,
        "doctor": cmd_doctor,
    }[args.cmd]()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
