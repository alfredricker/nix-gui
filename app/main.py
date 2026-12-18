import platform
import shutil
import socket
import threading
from pathlib import Path

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib, Gdk, Pango

import core
import publish

PAGES = {
    "Overview": "user-home-symbolic",
    "Discover": "system-search-symbolic",
    "My Apps": "view-grid-symbolic",
    "Updates": "software-update-available-symbolic",
}
PICKS = {
    "vlc": ("VLC", "Play music and videos", "video-x-generic-symbolic"),
    "krita": ("Krita", "Paint and sketch", "applications-graphics-symbolic"),
    "blender": ("Blender", "Create 3D art", "package-x-generic-symbolic"),
    "obs-studio": ("OBS Studio", "Record and stream", "camera-video-symbolic"),
    "inkscape": ("Inkscape", "Draw vector graphics", "edit-cut-symbolic"),
    "libreoffice-fresh": ("LibreOffice", "Write documents and spreadsheets", "x-office-document-symbolic"),
}


def box(vertical=False, gap=10, style=""):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                   spacing=gap, css_classes=style.split())


def label(text, style="", expand=False):
    return Gtk.Label(label=text, xalign=0, hexpand=expand, css_classes=style.split(),
                     ellipsize=Pango.EllipsizeMode.END)


def button(title, callback, style="", icon=None):
    b = Gtk.Button(css_classes=style.split(), valign=Gtk.Align.CENTER)
    if icon:
        line = box()
        line.append(Gtk.Image.new_from_icon_name(icon))
        line.append(label(title))
        b.set_child(line)
    else:
        b.set_label(title)
    b.connect("clicked", lambda _: callback())
    return b


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Nix GUI", default_width=840, default_height=592)
        self.cfg = core.settings()
        self.busy = False
        self.matches = None
        self.query = ""
        self.log = ""
        self.css = Gtk.CssProvider()
        css = Path(__file__).with_name("style.css").read_text()
        self.css.load_from_data(css.replace("ACCENT", self.cfg["accent"]).encode())
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.css, 700)
        self.add_css_class("nix-gui")
        self.set_titlebar(Gtk.Box(visible=False))
        self.connect("close-request", self.closing)
        root = box(gap=0, style="shell")
        self.set_child(root)
        self.side = box(True, 2, "sidebar")
        root.append(self.side)
        self.side.set_size_request(210, -1)
        controls = box(gap=8, style="controls")
        for title, cb in [("Close", self.close), ("Minimize", self.minimize),
                          ("Maximize", lambda: self.unmaximize() if self.is_maximized() else self.maximize())]:
            dot = button("", cb, "dot " + title.lower())
            dot.set_tooltip_text(title)
            controls.append(dot)
        self.side.append(Gtk.WindowHandle(child=controls))
        identity = box(style="identity")
        identity.append(Gtk.Label(label=self.cfg["displayName"][:1].upper() or "N", css_classes=["avatar"]))
        info = box(True, 2)
        info.append(label(self.cfg["displayName"], "bold"))
        info.append(label(socket.gethostname(), "small"))
        identity.append(info)
        self.side.append(identity)
        self.nav = {}
        for page, icon in PAGES.items():
            self.nav[page] = button(page, lambda p=page: self.show_page(p), "nav", icon)
            self.side.append(self.nav[page])
        self.side.append(Gtk.Box(vexpand=True))
        if self.cfg["powerActions"]:
            self.side.append(label("Power", "section"))
        for action in self.cfg["powerActions"]:
            name, icon, desc = core.POWER[action]
            self.side.append(button(name, lambda a=action, n=name, d=desc: self.confirm(a, n, d), "nav", icon))
        main = box(True, 0)
        root.append(main)
        self.title = label("", "title")
        main.append(Gtk.WindowHandle(child=self.title))
        self.scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True, min_content_width=440,
                                        hscrollbar_policy=Gtk.PolicyType.NEVER)
        main.append(self.scroll)
        footer = box(style="footer")
        main.append(footer)
        self.spinner = Gtk.Spinner()
        self.status = label("", "small", True)
        footer.append(self.spinner)
        footer.append(self.status)
        self.details = button("Details", self.show_log, "link")
        self.details.set_visible(False)
        footer.append(self.details)
        self.show_page("Overview")

    def closing(self, *_):
        if self.busy and self.busy != "search":
            self.status.set_text("Please wait for the current operation to finish.")
            return True
        return False

    def show_page(self, page):
        self.page = page
        self.title.set_text(page)
        for name, nav in self.nav.items():
            nav.set_css_classes(["nav", "selected"] if page == name else ["nav"])
        self.content = box(True, 8, "content")
        self.scroll.set_child(self.content)
        self.scroll.get_vadjustment().set_value(0)
        try:
            apps = core.installed()
        except (OSError, ValueError, KeyError) as err:
            self.content.append(label(f"Could not read apps • {err}"))
            return
        if page == "Overview":
            self.overview(apps)
        elif page == "Updates":
            self.updates(apps)
        else:
            self.packages(apps)

    def row(self, name, desc, icon, title, callback, style=""):
        line = box(gap=14, style="glass")
        image = Gtk.Image.new_from_icon_name(icon)
        image.set_pixel_size(18)
        image.add_css_class("tile")
        line.append(image)
        copy = box(True, 2)
        copy.append(label(name, "bold", True))
        detail = label(desc, "small")
        detail.set_tooltip_text(desc)
        copy.append(detail)
        line.append(copy)
        action = button(title, callback, style)
        line.append(action)
        self.content.append(line)
        return action

    def overview(self, apps):
        hero = box(True, 3, "hero")
        logo = Gtk.Image.new_from_file(str(Path(__file__).with_name("icon.svg")))
        logo.set_pixel_size(100)
        hero.append(logo)
        release = platform.freedesktop_os_release()
        for text, style in [(release.get("NAME", "Linux"), "system-name"),
                            (release.get("VERSION", platform.release()), "small")]:
            heading = label(text, style)
            heading.set_xalign(0.5)
            hero.append(heading)
        self.content.append(hero)

        disk = shutil.disk_usage("/")
        storage = box(True, 10, "glass")
        line = box()
        line.append(label("Storage", "bold", True))
        line.append(label(f"{disk.free / 2**30:.1f} GiB free of {disk.total / 2**30:.1f} GiB", "small"))
        storage.append(line)
        storage.append(Gtk.ProgressBar(fraction=disk.used / disk.total))
        self.content.append(storage)

        self.content.append(label("Software", "section"))
        group = box(True, 0, "group")
        self.content.append(group)
        count = len(apps)
        for page, title, detail in [
            ("Discover", "Find apps", ""),
            ("My Apps", "My Apps", f"{count} installed"),
            ("Updates", "Software updates", ""),
        ]:
            row = button(title, lambda p=page: self.show_page(p), "shortcut", PAGES[page])
            line = row.get_child()
            line.get_first_child().add_css_class(page.split()[0].lower())
            value = label(detail, "small", True)
            value.set_xalign(1)
            line.append(value)
            arrow = Gtk.Image.new_from_icon_name("go-next-symbolic")
            arrow.add_css_class("arrow")
            line.append(arrow)
            group.append(row)

    def packages(self, apps):
        if self.page == "Discover":
            line = box()
            entry = Gtk.SearchEntry(hexpand=True, placeholder_text="Search packages")
            entry.set_text(self.query)

            def search(*_):
                if entry.get_text().strip():
                    self.run("search", "Searching the catalog…", entry.get_text())
                else:
                    self.matches, self.query = None, ""
                    self.show_page("Discover")

            entry.connect("activate", search)
            entry.connect("search-changed", lambda e: search() if not e.get_text() and self.query else None)
            line.append(entry)
            line.append(button("Search", search, "primary"))
            self.content.append(line)
            entry.grab_focus()
            if self.matches is None:
                self.content.append(label("Suggested for you", "section"))
                items = [(name, name) for name in self.cfg["favorites"]]
            else:
                self.content.append(label(f"{len(self.matches)} results  ·  Showing up to 60", "section"))
                items = self.matches[:60]
        else:
            self.content.append(label("Installed with Nix GUI", "section"))
            items = [(name, name) for name in sorted(apps)]
            if not items:
                self.row("No apps yet", "Find your first app in Discover", PAGES["Discover"],
                         "Explore", lambda: self.show_page("Discover"), "primary")
        for name, desc in items:
            title, desc, icon = PICKS.get(name, (name, desc, "application-x-executable-symbolic"))
            if name in apps:
                self.row(title, desc, icon, "Remove", lambda n=name: self.confirm(
                    "remove", "Remove", f"Remove {n} from your personal apps?", apps[n]))
            else:
                self.row(title, desc, icon, "Get", lambda n=name: self.confirm(
                    "add", "Install", f"Add {n} to your personal apps?", n), "primary")

    def updates(self, apps):
        self.content.append(label("Personal apps", "section"))
        self.row("Update all apps", f"{len(apps)} installed with Nix GUI", PAGES["My Apps"],
                 "Update", lambda: self.confirm("upgrade", "Update", "Update all personal apps?"),
                 "primary").set_sensitive(bool(apps))
        self.content.append(label("Operating system", "section"))
        if not self.cfg["systemHelper"]:
            self.content.append(label("System updates are managed by your administrator.", "small"))
            return
        repo = self.cfg.get("publish")
        target = f"{repo['remote']} ({repo['branch']})" if repo else ""
        pending = repo and publish.PENDING.exists()
        if pending:
            self.row("Publication pending", target, "go-up-symbolic", "Retry",
                     lambda: self.confirm("push", "Publish", f"Push the saved lock file to {target}?"))
        note = "Update the configured inputs and apply the new system?"
        if repo:
            note += f" After success, commit and push flake.lock to {target}."
        self.row("Update NixOS", "Download updates and rebuild", PAGES["Updates"], "Update",
                 lambda: self.confirm("update", "Update", note), "primary").set_sensitive(not pending)
        self.row("Rebuild system", "Reapply the current configuration", "view-refresh-symbolic",
                 "Rebuild", lambda: self.confirm("rebuild", "Rebuild", "Apply the deployed configuration again?"))
        self.content.append(label("System changes require administrator approval.", "small"))

    def confirm(self, action, title, message, value=""):
        if self.busy:
            return
        current = core.settings()
        if current != self.cfg:
            self.cfg = current
            self.show_page(self.page)
            self.status.set_text("Settings changed. Review the action and try again.")
            return
        dialog = Gtk.AlertDialog(message=title + "?", detail=message, buttons=["Cancel", title],
                                 cancel_button=0, default_button=0)

        def respond(dialog, result):
            if dialog.choose_finish(result) == 1:
                self.run(action, title + "…", value)
        dialog.choose(self, None, respond)

    def show_log(self):
        dialog = Gtk.Window(transient_for=self, modal=True, title="Activity details",
                            default_width=560, default_height=310)
        view = Gtk.TextView(editable=False, monospace=True, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                            left_margin=16, right_margin=16, top_margin=16)
        view.get_buffer().set_text(self.log)
        dialog.set_child(Gtk.ScrolledWindow(child=view))
        dialog.present()

    def run(self, action, message, value):
        if self.busy:
            return
        self.busy = action
        self.spinner.start()
        self.status.set_text(message)
        self.details.set_visible(False)
        self.side.set_sensitive(False)
        self.scroll.set_sensitive(False)

        def worker():
            try:
                data = core.execute(self.cfg, action, value)
                GLib.idle_add(self.finish, action, value, data, None)
            except Exception as err:
                GLib.idle_add(self.finish, action, value, "", str(err))
        threading.Thread(target=worker, daemon=True).start()

    def finish(self, action, value, data, error):
        self.busy = False
        self.spinner.stop()
        self.side.set_sensitive(True)
        self.scroll.set_sensitive(True)
        if action in ("update", "rebuild"):
            self.cfg = core.settings()
        if not error and action == "search":
            self.matches, self.query = data, value
            self.log = ""
            self.status.set_text("Search complete")
        else:
            self.log = error or data
            self.status.set_text(error.splitlines()[0] if error else "Done")
        self.details.set_visible(bool(self.log))
        if not error or action in ("update", "push"):
            self.show_page(self.page)
        if error:
            self.show_log()


def activate(app):
    (app.get_active_window() or Window(app)).present()


if __name__ == "__main__":
    app = Gtk.Application(application_id="io.github.alfredricker.NixGui")
    app.connect("activate", activate)
    app.run()
