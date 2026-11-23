"""Інтеграція з Vapor Forge: lua-скрипти, apps.inject, ін'єкція, перезапуск Steam."""
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

HOME = Path.home()
VF_LIBS = HOME / ".local" / "share" / "vapor-forge"
VF_CONFIG = HOME / ".config" / "vapor-forge" / "config.toml"

STEAM_ROOTS = [
    HOME / ".steam" / "steam",
    HOME / ".local" / "share" / "Steam",
    HOME / ".steam" / "root",
]

LUA_RE = re.compile(r"^(\d+)(?:_([A-Za-z0-9]+))?\.lua$")


# ------------------------------------------------------------------ steam
def steam_root():
    for p in STEAM_ROOTS:
        if not p.exists():
            continue
        try:
            rp = p.resolve()
        except OSError:
            continue
        if (rp / "config").is_dir() or (rp / "steamapps").is_dir():
            return rp
    return None


def lua_dir():
    r = steam_root()
    return (r / "config" / "lua") if r else None


def library_dirs():
    r = steam_root()
    if not r:
        return []
    out = []
    lf = r / "steamapps" / "libraryfolders.vdf"
    if lf.is_file():
        txt = lf.read_text(errors="replace")
        for m in re.finditer(r'"path"\s*"([^"]+)"', txt):
            p = Path(m.group(1).replace("\\\\", "\\"))
            if (p / "steamapps").is_dir():
                out.append(p / "steamapps")
    if (r / "steamapps").is_dir() and r / "steamapps" not in out:
        out.insert(0, r / "steamapps")
    return out


def _dir_mb(path):
    try:
        out = subprocess.run(["du", "-sm", str(path)], capture_output=True,
                             text=True, timeout=6).stdout.split()
        return int(out[0]) if out else 0
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return 0


def app_state(appid):
    """-> (стан, відсоток, байти_всього) : installed/downloading/missing"""
    appid = str(appid)
    for sa in library_dirs():
        acf = sa / ("appmanifest_%s.acf" % appid)
        if not acf.is_file():
            continue
        txt = acf.read_text(errors="replace")

        def num(key):
            m = re.search(r'"%s"\s*"(\d+)"' % key, txt)
            return int(m.group(1)) if m else 0

        done, total, flags = num("BytesDownloaded"), num("BytesToDownload"), num("StateFlags")
        dl_dir = sa / "downloading" / appid
        if flags & 4 and total and done >= total:
            return "installed", 100, total
        if dl_dir.is_dir() or (flags & 1024) or (flags & 1048576):
            mb = _dir_mb(dl_dir)
            if not done and mb:
                done = mb * 1024 * 1024
            pct = int(done * 100 / total) if total else 0
            return "downloading", min(pct, 99), total
        if total and done >= total:
            return "installed", 100, total
        return "installed", 100, total
    return "missing", 0, 0


# ---------------------------------------------------------------- lua files
def installed_lua():
    """-> {appid: {'path': Path, 'branch': str}}"""
    d = lua_dir()
    out = {}
    if not d or not d.is_dir():
        return out
    for f in d.iterdir():
        m = LUA_RE.match(f.name)
        if m:
            out[m.group(1)] = {"path": f, "branch": m.group(2)}
    return out


def install_lua(appid, text, branch="public"):
    d = lua_dir()
    if not d:
        raise RuntimeError("Steam не знайдено")
    d.mkdir(parents=True, exist_ok=True)
    dest = d / ("%s_%s.lua" % (appid, branch))
    dest.write_text(text, encoding="utf-8")
    return dest


def remove_lua(appid):
    removed = []
    for appid_key, info in installed_lua().items():
        if appid_key == str(appid):
            try:
                info["path"].unlink()
                removed.append(info["path"].name)
            except OSError:
                pass
    return removed


# ------------------------------------------------------------- config.toml
def _inject_blocks(lines):
    """-> [(start, end, appid)] для кожного [[apps.inject]]."""
    out = []
    i = 0
    while i < len(lines):
        if lines[i].strip() == "[[apps.inject]]":
            start = i
            appid = None
            j = i + 1
            while j < len(lines) and not lines[j].lstrip().startswith("["):
                m = re.match(r"\s*id\s*=\s*(\d+)", lines[j])
                if m and appid is None:
                    appid = m.group(1)
                j += 1
            out.append((start, j, appid))
            i = j
        else:
            i += 1
    return out


def injected_ids():
    if not VF_CONFIG.is_file():
        return []
    lines = VF_CONFIG.read_text(errors="replace").splitlines()
    return [a for (_s, _e, a) in _inject_blocks(lines) if a]


def set_inject(appid, enabled):
    """Додає або прибирає блок [[apps.inject]] для appid. Повертає True, якщо щось змінилось."""
    if not VF_CONFIG.is_file():
        raise RuntimeError("конфіг Vapor Forge не знайдено")
    appid = str(appid)
    lines = VF_CONFIG.read_text(errors="replace").splitlines()
    changed = False
    for start, end, aid in reversed(_inject_blocks(lines)):
        if aid == appid:
            del lines[start:end]
            changed = True
    if enabled:
        while lines and not lines[-1].strip():
            lines.pop()
        lines += ["", "[[apps.inject]]", "id = %s" % appid,
                  'ticket = "forge"', "purchase_time = 0", ""]
        changed = True
    if changed:
        backup = VF_CONFIG.with_suffix(".toml.bak")
        try:
            shutil.copyfile(VF_CONFIG, backup)
        except OSError:
            pass
        VF_CONFIG.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return changed


# ------------------------------------------------------------- injection
def vf_installed():
    return (VF_LIBS / "x86_64" / "libvapor_forge.so").is_file()


def ld_audit_value():
    return ":".join(str(VF_LIBS / a / "libvapor_forge.so") for a in ("i686", "x86_64"))


def steam_running():
    try:
        return subprocess.call(["pgrep", "-x", "steam"],
                               stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL) == 0
    except OSError:
        return False


def injection_active():
    """Чи завантажена бібліотека Vapor Forge у живий процес Steam."""
    if not steam_running():
        return False
    try:
        pids = subprocess.run(["pgrep", "-f", "steamrt64/steam"],
                              capture_output=True, text=True, timeout=8).stdout.split()
    except (OSError, subprocess.TimeoutExpired):
        return False
    for pid in pids[:6]:
        try:
            with open("/proc/%s/maps" % pid, "rb") as f:
                if b"libvapor_forge" in f.read():
                    return True
        except OSError:
            continue
    return False


def stop_steam(timeout=60, log=print):
    if not steam_running():
        return True
    log("закриваю Steam")
    try:
        subprocess.run(["steam", "-shutdown"], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=25)
    except (OSError, subprocess.TimeoutExpired):
        pass
    t0 = time.time()
    while time.time() - t0 < timeout:
        if not steam_running():
            time.sleep(1.0)
            return True
        time.sleep(0.4)
    subprocess.call(["pkill", "-TERM", "-x", "steam"])
    time.sleep(3)
    return not steam_running()


def start_steam(log=print):
    env = dict(os.environ)
    if vf_installed():
        env["LD_AUDIT"] = ld_audit_value()
    log("запускаю Steam" + (" з ін'єкцією" if vf_installed() else " БЕЗ ін'єкції"))
    subprocess.Popen(["steam"], env=env, cwd=str(HOME),
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)


def restart_steam(log=print):
    if not stop_steam(log=log):
        return False
    start_steam(log=log)
    return True
