from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "aetherloom"


class FrontendLayoutContractTests(unittest.TestCase):
    def check_ids_and_assets(self, folder, script_name):
        html = (ASSETS / folder / "index.html").read_text(encoding="utf-8")
        script = (ASSETS / folder / script_name).read_text(encoding="utf-8")
        ids = set(re.findall(r'\bid="([A-Za-z][\w-]*)"', html))
        if folder == "panel":
            script += (ASSETS / folder / "invites.js").read_text(encoding="utf-8")
        used = set(re.findall(r'\bel\("([A-Za-z][\w-]*)"\)', script))
        self.assertEqual(used - ids, set(), f"{folder} has JavaScript references to missing DOM ids")
        for path in re.findall(r'\b(?:src|href)="([^"#]+)"', html):
            if "://" in path or path.startswith("data:") or path in {"./", "/"}:
                continue
            target = (ASSETS / ("desktop_ui" if path in {"i18n.js", "signup.js", "signup.css", "continuum.css", "continuum.js"} else folder) / path.split("?", 1)[0]).resolve()
            self.assertTrue(target.is_file(), f"Missing local asset: {target}")
            self.assertTrue(target.is_relative_to(ASSETS.resolve()))
        return html

    def test_default_entry_uses_redesigned_webview(self):
        source = (ROOT / "desktop.py").read_text(encoding="utf-8")
        self.assertIn('elif "--native-ui" in sys.argv:', source)
        self.assertIn('else:\n        from aetherloom.web_desktop import main', source)
        self.assertIn('from aetherloom.polished_native import main', source)

    def test_desktop_pages_navigation_and_assets(self):
        html = self.check_ids_and_assets("desktop_ui", "desktop.js")
        pages = {"home", "accounts", "instance", "versions", "rooms", "network", "logs", "settings"}
        self.assertEqual(set(re.findall(r'data-page="([a-z]+)"', html)), pages)
        for page in pages:
            self.assertRegex(html, rf'id="{page}"[^>]*class="page')
        primary = re.search(r'<nav class="primary-nav"[\s\S]*?</nav>', html).group()
        self.assertEqual(set(re.findall(r'data-page="([a-z]+)"', primary)), pages - {"logs", "settings"})
        for action in ("offline", "online", "root", "nat", "stop", "export", "java", "java_download"):
            self.assertIn(f'data-action="{action}"', html)

    def test_panel_views_preferences_and_assets(self):
        html = self.check_ids_and_assets("panel", "panel.js")
        views = {"overview", "instances", "streams", "preferences", "settings", "profile", "accounts"}
        for view in views:
            self.assertIn(f'id="view-{view}"', html)
        self.assertIn('id="appearance-slot"', html)
        script = (ASSETS / "panel" / "panel.js").read_text(encoding="utf-8")
        self.assertEqual(html.count('class="theme-rail" role="switch"'), 2)
        self.assertIn('id="theme-mode"', html)
        self.assertIn('localStorage.getItem("appearance") || "dark"', script)
        self.assertNotIn('append(el("appearance"))', script)
        self.assertIn('preferences:t("设置")', script)

    def test_panel_history_preserves_the_entry_url(self):
        script = (ASSETS / "panel" / "panel.js").read_text(encoding="utf-8")
        self.assertIn('window.addEventListener("popstate"', script)
        self.assertIn('history.pushState(state,"")', script)
        self.assertIn('history.replaceState(state,"")', script)
        self.assertIn('showView(savedView(event.state)||"overview","restore")', script)
        self.assertIn('const state={navigationId,panelView:name}', script)

    def test_panel_motion_and_form_geometry(self):
        css = (ASSETS / "panel/panel.css").read_text(encoding="utf-8")
        for rule in re.findall(r"[^{}]*(?:point-field|world-stage)[^{}]*\{([^}]*)\}", css):
            self.assertNotIn("cursor:", rule.replace(" ", ""))
        self.assertNotIn("style.cursor", (ASSETS / "panel/particle-block.js").read_text(encoding="utf-8"))
        self.assertIn("select::picker(select)", css)
        gate = (ASSETS / "desktop_ui/continuum.css").read_text(encoding="utf-8")
        self.assertRegex(gate, r"\.cx-gate input\[role=switch\]\{[^}]*min-height:0")
        source = (ASSETS / "panel/particle-block.js").read_text(encoding="utf-8")
        self.assertNotIn("createRadialGradient(px,py", source)
        for design in ("GRASS BLOCK", "HOST RELAY", "INFINITY", "AETHERLOOM"):
            self.assertIn(design, source)
        self.assertIn("interval*shapes.length", source)
        self.assertIn("ripples.shift()", source)
        self.assertIn("lostpointercapture", source)

    def test_panel_click_and_drag_are_distinct(self):
        source = (ASSETS / "panel/particle-block.js").read_text(encoding="utf-8")
        self.assertIn("canvas.setPointerCapture", source)
        self.assertIn("!orbit.moved)ripple(", source)
        self.assertIn("release(e.type==='pointerup')", source)
        self.assertIn('id="world-next"', (ASSETS / "panel/index.html").read_text(encoding="utf-8"))
        self.assertIn("if(switching())return", source)
        self.assertIn("orbit.tilt", source)
        self.assertIn("orbit.turn", source)

    def test_identity_and_field_controls(self):
        panel = ASSETS / "panel"
        icon = (panel / "mark.ico").read_bytes()
        self.assertEqual(icon[:6], bytes([0, 0, 1, 0, 9, 0]))
        self.assertEqual([icon[6+i*16] or 256 for i in range(9)], [16,20,24,32,40,48,64,128,256])
        png = (panel / "mark.png").read_bytes()
        self.assertEqual(png, (ASSETS / "desktop_ui" / "mark.png").read_bytes())
        self.assertIn(png, icon)
        html = (panel / "index.html").read_text(encoding="utf-8")
        for item in ('href="mark.ico"', 'id="launcher"', 'id="motion"', 'data-world tabindex="0"'):
            self.assertIn(item, html)

    def test_panel_dynamic_controls_remain_present(self):
        html = (ASSETS / "panel" / "index.html").read_text(encoding="utf-8")
        for form in ("login", "create-user", "panel-entry", "personal-form", "password-form"):
            self.assertIn(f'id="{form}"', html)
        for element_id in ("rooms", "streams", "users", "grant-rows", "avatar-options", "open-center", "logout"):
            self.assertIn(f'id="{element_id}"', html)


if __name__ == "__main__":
    unittest.main()
