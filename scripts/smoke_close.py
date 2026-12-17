"""Exercise first-close choices through native FormClosing in isolated settings."""
from pathlib import Path
import sys,tempfile,time,logging
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import webview
from aetherloom.web_desktop import Desktop
from aetherloom import continuum_desktop as cx
mode=sys.argv[1]
assert mode in ("exit","tray")
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
 d=Desktop(Path(td))
 w=webview.create_window("Close regression",str(Path(__file__).resolve().parents[1]/"aetherloom/desktop_ui/index.html"),hidden=True)
 d.window=w
 w.expose(d.snapshot,d.invoke)
 w.events.closing+=lambda:cx.request_close(d)
 passed=[]
 def check():
  try:
   assert w.events.loaded.wait(60)
   cx.tray(d)
   assert d.tray
   w.destroy()
   deadline=time.monotonic()+10
   while not w.evaluate_js("!!document.querySelector('.cx-close[open]')"):
    assert time.monotonic()<deadline
    time.sleep(.1)
   index=0 if mode=="tray" else 1
   w.evaluate_js("document.querySelectorAll('.cx-close .cx-body button')["+str(index)+"].click()")
   deadline=time.monotonic()+10
   while d.data.get("close_mode")!=mode or (mode=="exit" and not d.quitting):
    assert time.monotonic()<deadline
    time.sleep(.1)
   if mode=="tray":
    assert w.evaluate_js("1+1")==2
    w.show()
    w.destroy()
    time.sleep(.2)
    assert w.evaluate_js("2+2")==4
   passed.append(mode)
  finally:
   d.quitting=True
   w.destroy()
 webview.start(check,gui="edgechromium",private_mode=True)
 if d.tray:d.tray.Visible=False;d.tray.Dispose()
 logging.shutdown()
 assert passed
 print("PASS native first close",mode)
