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
        self.assertIn('el("appearance-slot").append(el("appearance"))', script)
        self.assertIn('preferences:t("设置")', script)

    def test_panel_dynamic_controls_remain_present(self):
        html = (ASSETS / "panel" / "index.html").read_text(encoding="utf-8")
        for form in ("login", "create-user", "panel-entry", "personal-form", "password-form"):
            self.assertIn(f'id="{form}"', html)
        for element_id in ("rooms", "streams", "users", "grant-rows", "avatar-options", "open-center", "logout"):
            self.assertIn(f'id="{element_id}"', html)


if __name__ == "__main__":
    unittest.main()
