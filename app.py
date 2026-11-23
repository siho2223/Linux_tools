#!/usr/bin/env python3
"""
Nebula — додавання ігор у Steam через Vapor Forge.
Пошук по каталогу Steam, генерація lua + ключів, ін'єкція ліцензії,
перезапуск Steam. GTK4 + libadwaita.
"""
import json
import sys
import threading
import time
from pathlib import Path

try:
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango
except (ImportError, ValueError) as exc:
    sys.exit("потрібні python-gobject і libadwaita: sudo pacman -S python-gobject libadwaita\n(%s)" % exc)

import stg
import vf

CFG = Path.home() / ".config" / "nebula-games"
GAMES_FILE = CFG / "games.json"
CACHE = Path.home() / ".cache" / "nebula-games"
CFG.mkdir(parents=True, exist_ok=True)
CACHE.mkdir(parents=True, exist_ok=True)

GB = 1024 ** 3


def load_games():
    try:
        return json.loads(GAMES_FILE.read_text())
    except (OSError, ValueError):
        return {}


def save_games(games):
    tmp = GAMES_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(games, indent=2, ensure_ascii=False))
    tmp.replace(GAMES_FILE)


def cover_path(appid):
    return CACHE / ("%s.jpg" % appid)


def human_gb(n):
    return "%.1f ГБ" % (n / GB) if n else ""


class Win(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Nebula")
        self.set_default_size(1120, 760)
        self.games = load_games()
        self._busy = False
        self._dirty = False
        self._rows = {}
        self._build()
        self._refresh_library()
        self._status_tick()
        GLib.timeout_add_seconds(5, self._status_tick)

    # ------------------------------------------------------------- розмітка
    def _build(self):
        tv = Adw.ToolbarView()
        header = Adw.HeaderBar()
        switcher = Adw.ViewSwitcherTitle(title="Nebula")
        header.set_title_widget(switcher)
        tv.add_top_bar(header)

        btn_restart = Gtk.Button(label="Перезапустити Steam")
        btn_restart.add_css_class("suggested-action")
        btn_restart.connect("clicked", lambda *_: self._restart())
        header.pack_end(btn_restart)

        menu = Gio.Menu()
        menu.append("Тека lua-скриптів", "win.lua")
        menu.append("Конфіг Vapor Forge", "win.vf")
        menu.append("Оновити бібліотеку", "win.refresh")
        mb = Gtk.MenuButton(icon_name="open-menu-symbolic", menu_model=menu)
        header.pack_end(mb)
        for name, cb in (("lua", lambda *_: self._open(vf.lua_dir())),
                         ("vf", lambda *_: self._open(vf.VF_CONFIG)),
                         ("refresh", lambda *_: self._refresh_library())):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", cb)
            self.add_action(act)

        self.stack = Adw.ViewStack()
        switcher.set_stack(self.stack)

        # ---- каталог
        self.search = Gtk.SearchEntry(placeholder_text="Назва гри або AppID…")
        self.search.set_margin_top(18)
        self.search.set_margin_bottom(6)
        self.search.set_margin_start(18)
        self.search.set_margin_end(18)
        self.search.connect("activate", lambda *_: self._do_search())

        self.spinner = Gtk.Spinner()
        self.spinner.set_visible(False)
        self.hint = Gtk.Label(label="Введи назву гри і натисни Enter")
        self.hint.add_css_class("dim-label")
        self.hint.set_margin_start(20)
        self.hint.set_margin_bottom(12)
        self.hint.set_xalign(0)
        self.hint.set_hexpand(True)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        top.set_margin_end(18)
        top.append(self.hint)
        top.append(self.spinner)

        self.results_group = Adw.PreferencesGroup(title="Результати пошуку")
        self.results_page = Adw.PreferencesPage()
        self.results_page.add(self.results_group)

        cat = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        cat.append(self.search)
        cat.append(top)
        sw = Gtk.ScrolledWindow()
        sw.set_child(self.results_page)
        sw.set_vexpand(True)
        cat.append(sw)
        self.stack.add_titled(cat, "catalog", "Каталог")
        self.stack.get_page(self.stack.get_child_by_name("catalog")).set_icon_name("system-search-symbolic")

        # ---- бібліотека
        self.lib_group = Adw.PreferencesGroup()
        self.lib_group.set_title("Додані ігри")
        self.lib_page = Adw.PreferencesPage()
        self.lib_page.add(self.lib_group)
        lib_sw = Gtk.ScrolledWindow()
        lib_sw.set_child(self.lib_page)
        lib_sw.set_vexpand(True)
        lb = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        lb.append(lib_sw)
        self.stack.add_titled(lb, "library", "Бібліотека")
        self.stack.get_page(self.stack.get_child_by_name("library")).set_icon_name("applications-games-symbolic")

        # ---- смуга стану
        self.dot = Gtk.Label(label="●")
        self.status = Gtk.Label(label="…")
        self.status.set_xalign(0)
        self.status.set_hexpand(True)
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        bar.set_margin_start(16)
        bar.set_margin_end(16)
        bar.set_margin_top(8)
        bar.set_margin_bottom(8)
        bar.append(self.dot)
        bar.append(self.status)
        bar.add_css_class("toolbar")

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        root.append(self.stack)
        root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        root.append(bar)

        self.toaster = Adw.ToastOverlay()
        self.toaster.set_child(root)
        tv.set_content(self.toaster)
        self.set_content(tv)

    # --------------------------------------------------------------- утиліти
    def _toast(self, text):
        self.toaster.add_toast(Adw.Toast.new(text))

    def _open(self, path):
        if not path:
            return
        p = Path(path)
        target = p if p.is_dir() else p.parent
        if target.exists():
            Gio.AppInfo.launch_default_for_uri(target.as_uri(), None)

    def _run(self, work, on_done=None):
        if self._busy:
            self._toast("Зачекай, триває операція")
            return
        self._busy = True
        self.spinner.set_visible(True)
        self.spinner.start()

        def runner():
            err = None
            try:
                work()
            except Exception as exc:
                err = exc
            def finish():
                self._busy = False
                self.spinner.stop()
                self.spinner.set_visible(False)
                if err is not None:
                    self._toast("Помилка: %s" % err)
                elif on_done:
                    on_done()
            GLib.idle_add(finish)
        threading.Thread(target=runner, daemon=True).start()

    def _clear(self, group):
        if group is self.results_group:
            self.results_page.remove(self.results_group)
            self.results_group = Adw.PreferencesGroup(title="Результати пошуку")
            self.results_page.add(self.results_group)
        elif group is self.lib_group:
            self.lib_page.remove(self.lib_group)
            self.lib_group = Adw.PreferencesGroup()
            self.lib_group.set_title("Додані ігри")
            self.lib_page.add(self.lib_group)

    def _cover_widget(self, appid, url=None, w=132, h=50):
        path = cover_path(appid)
        if not path.exists() and url:
            def dl():
                stg.fetch_capsule(url, path)
                GLib.idle_add(self._refresh_library)
            threading.Thread(target=dl, daemon=True).start()
        if path.exists():
            pic = Gtk.Picture.new_for_filename(str(path))
        else:
            pic = Gtk.Picture()
            pic.set_size_request(w, h)
        pic.set_content_fit(Gtk.ContentFit.COVER)
        pic.set_size_request(w, h)
        pic.add_css_class("cover")
        return pic

    # ---------------------------------------------------------------- статус
    def _status_tick(self):
        if not vf.vf_installed():
            self.dot.remove_css_class("success")
            self.dot.add_css_class("warning")
            self.status.set_text("Vapor Forge не встановлено — ін'єкція недоступна")
            return True
        if not vf.steam_running():
            self.dot.remove_css_class("success")
            self.dot.add_css_class("dim-label")
            self.status.set_text("Steam не запущено")
            return True
        if vf.injection_active():
            self.dot.remove_css_class("warning")
            self.dot.add_css_class("success")
            self.status.set_text("Steam з ін'єкцією — ігри в бібліотеці можна ставити й запускати")
        else:
            self.dot.remove_css_class("success")
            self.dot.add_css_class("warning")
            self.status.set_text("Steam без ін'єкції — натисни «Перезапустити Steam»")
        return True

    # --------------------------------------------------------------- пошук
    def _do_search(self):
        q = self.search.get_text().strip()
        if not q:
            return
        self._clear(self.results_group)
        self.hint.set_text("Шукаю «%s»…" % q)

        def work():
            res = stg.search(q)
            def show():
                self._clear(self.results_group)
                if not res:
                    self.hint.set_text("Нічого не знайдено")
                    return
                self.hint.set_text("Знайдено: %d" % len(res))
                for item in res[:12]:
                    self.results_group.add(self._result_row(item))
            GLib.idle_add(show)

        self._run(work)

    def _result_row(self, item):
        appid = str(item.get("id", ""))
        name = item.get("name") or ("AppID %s" % appid)
        row = Adw.ActionRow(title=name, subtitle="AppID %s" % appid)
        row.add_prefix(self._cover_widget(appid, item.get("image")))
        have = appid in vf.installed_lua()
        btn = Gtk.Button(label="Додано" if have else "Додати")
        btn.set_valign(Gtk.Align.CENTER)
        if have:
            btn.set_sensitive(False)
        else:
            btn.add_css_class("suggested-action")
            btn.connect("clicked", lambda b, a=appid, n=name, i=item.get("image"), r=row:
                        self._add(a, n, i, b))
        btn.set_size_request(96, -1)
        row.add_suffix(btn)
        return row

    def _add(self, appid, name, image_url, button):
        button.set_sensitive(False)
        button.set_label("…")

        def work():
            meta = stg.generate(appid)
            lua = stg.fetch_lua(appid)
            vf.install_lua(appid, lua, meta.get("branch") or "public")
            vf.set_inject(appid, True)
            self.games[appid] = {
                "appid": appid,
                "name": meta.get("gameName") or name,
                "image": image_url or meta.get("gameImage") or "",
                "branch": meta.get("branch") or "public",
                "added": int(time.time()),
            }
            save_games(self.games)
            if image_url:
                stg.fetch_capsule(image_url, cover_path(appid))

        def done():
            self._dirty = True
            self._refresh_library()
            self.stack.set_visible_child_name("library")
            self._toast("«%s» додано. Натисни «Перезапустити Steam»" % name)

        self._run(work, done)

    # ------------------------------------------------------------ бібліотека
    def _refresh_library(self):
        self._clear(self.lib_group)
        lua = vf.installed_lua()
        ids = sorted(set(lua) | set(self.games), key=lambda a: self.games.get(a, {}).get("name", a).lower())
        if not ids:
            self.lib_group.add(Adw.ActionRow(
                title="Порожньо",
                subtitle="Знайди гру в каталозі та натисни «Додати»"))
            return
        for appid in ids:
            meta = self.games.get(appid, {})
            name = meta.get("name") or ("AppID %s" % appid)
            state, pct, total = vf.app_state(appid)
            parts = ["AppID %s" % appid]
            if state == "installed":
                parts.append("встановлено")
            elif state == "downloading":
                parts.append("завантажується %d%%" % pct)
                if total:
                    parts.append(human_gb(total))
            else:
                parts.append("не встановлено")
            if appid not in lua:
                parts.append("lua відсутній")
            row = Adw.ActionRow(title=name, subtitle=" · ".join(parts))
            row.add_prefix(self._cover_widget(appid, meta.get("image")))
            btn = Gtk.Button(icon_name="user-trash-symbolic")
            btn.set_valign(Gtk.Align.CENTER)
            btn.add_css_class("flat")
            btn.set_tooltip_text("Прибрати з бібліотеки")
            btn.connect("clicked", lambda b, a=appid, n=name: self._remove(a, n))
            row.add_suffix(btn)
            self.lib_group.add(row)

    def _remove(self, appid, name):
        def work():
            vf.remove_lua(appid)
            vf.set_inject(appid, False)
            self.games.pop(appid, None)
            save_games(self.games)

        def done():
            self._dirty = True
            self._refresh_library()
            self._toast("«%s» прибрано. Перезапусти Steam" % name)

        self._run(work, done)

    # ------------------------------------------------------------- рестарт
    def _restart(self):
        if self._busy:
            self._toast("Зачекай")
            return
        if not vf.vf_installed():
            self._toast("Спершу встанови Vapor Forge")
            return
        downloading = [a for a in vf.installed_lua() if vf.app_state(a)[0] == "downloading"]
        if downloading:
            self._toast("Steam зараз качає — рестарт поставить завантаження на паузу")

        def work():
            vf.restart_steam(log=lambda m: None)
            time.sleep(8)

        def done():
            self._dirty = False
            self._status_tick()
            self._toast("Steam перезапущено з ін'єкцією")

        self._run(work, done)


class NebulaApp(Adw.Application):
    def __init__(self):
        super().__init__(application_id="io.github.nebula.games",
                         flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.win = None

    def do_activate(self):
        if self.win is None:
            self.win = Win(self)
        self.win.present()


def main():
    Adw.init()
    css = """
    .cover { border-radius: 6px; background: alpha(currentColor, .08); }
    label.success { color: #33d17a; }
    label.warning { color: #f5c211; }
    """
    try:
        p = Gtk.CssProvider()
        p.load_from_data(css.encode())
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), p, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    except Exception:
        pass
    return NebulaApp().run(sys.argv)


if __name__ == "__main__":
    sys.exit(main() or 0)
