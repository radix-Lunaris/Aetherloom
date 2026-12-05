"""Real CustomTkinter multi-role LittleSkin dialog smoke test; no network or credentials."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import customtkinter as ctk
from aetherloom.diagnostics import close
from aetherloom.native_desktop import Window


ROLES = [
    {"name": "First", "id": "81f14300fbc14a4688f00d90db478198"},
    {"name": "Second", "id": "12a8e0267dfe4fa89df54bc2e9cae1cb"},
]

with tempfile.TemporaryDirectory() as directory:
    ctk.set_appearance_mode("dark")
    window = Window(Path(directory) / "settings")
    window.withdraw()
    try:
        selected = []
        window.invoke = lambda action, payload: selected.append((action, payload))
        window.choose_skin_role(ROLES)
        window.update()
        dialogs = [child for child in window.winfo_children() if isinstance(child, ctk.CTkToplevel)]
        assert len(dialogs) == 1, "Role selection dialog was not created"
        dialog = dialogs[0]
        menus = [child for child in dialog.winfo_children() if isinstance(child, ctk.CTkOptionMenu)]
        assert len(menus) == 1 and len(menus[0].cget("values")) == 2
        menus[0].set("Second · 12a8e026")
        buttons = []

        def collect(widget):
            if isinstance(widget, ctk.CTkButton):
                buttons.append(widget)
            for child in widget.winfo_children():
                collect(child)
        collect(dialog)
        confirm = next(button for button in buttons if button.cget("text") == "绑定所选角色")
        confirm.invoke()
        window.update()
        assert selected == [("skin", {"role": "Second"})], selected
        assert not dialog.winfo_exists()
        print("PASS real LittleSkin role dialog: two roles, menu selection, confirm callback")
    finally:
        window.controller.pending_skin = None
        window.destroy()
        close()
