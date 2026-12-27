# tests/cd-rip-test.py: ripping a CD, with and without correcting reading
# errors. cdparanoia and ffmpeg are stand-ins, so it needs no CD and no
# drive, only Python:
#
#     python3 tests/cd-rip-test.py
#
# With "window" after it, it also looks at the CD category's window. That
# needs GTK, a display nobody uses (Xvfb) and a D-Bus session of its own,
# never the person's.

import atexit
import importlib.machinery
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time

top = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
scratch = tempfile.mkdtemp(prefix="cd-rip-test-")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
os.environ["HOME"] = scratch
os.environ["XDG_CONFIG_HOME"] = os.path.join(scratch, "config")
os.environ["XDG_CACHE_HOME"] = os.path.join(scratch, "cache")
os.environ["XDG_MUSIC_DIR"] = os.path.join(scratch, "Music")
bin_dir = os.path.join(scratch, "bin")
os.makedirs(bin_dir)
ran = os.path.join(scratch, "ran")
for name in ("cdparanoia", "ffmpeg", "spd-say"):
    path = os.path.join(bin_dir, name)
    with open(path, "w") as f:
        # The last word is the file to make.
        f.write(f'#!/bin/sh\necho "{name} $*" >> "{ran}"\nfor last; do :; done\n'
                + ('echo sound > "$last"\n' if name != "spd-say" else ""))
    os.chmod(path, 0o755)
os.environ["PATH"] = bin_dir + ":" + os.environ["PATH"]

loader = importlib.machinery.SourceFileLoader("media_center", os.path.join(top, "sona-media-center"))
spec = importlib.util.spec_from_loader("media_center", loader)
mc = importlib.util.module_from_spec(spec)
loader.exec_module(mc)
mc.music_dirs = lambda: [os.path.join(scratch, "Music")]

failed = []


def check(what, ok, more=""):
    print(("ok    " if ok else "FAIL  ") + what + (f": {more}" if more and not ok else ""))
    if not ok:
        failed.append(what)


def cdparanoia_ran():
    with open(ran) as f:
        line = [ln.split() for ln in f if ln.startswith("cdparanoia")][-1]
    os.remove(ran)
    return line


cd = {"id": "abcdef123", "device": "/dev/sr9", "artist": "Someone", "album": "Something", "year": "",
      "tracks": [{"number": 1, "title": "One", "artist": "", "length": 60},
                 {"number": 2, "title": "Two", "artist": "", "length": 60}]}
out = mc.rip_track("/dev/sr9", cd, cd["tracks"][0], "flac", lambda: False)
line = cdparanoia_ran()
check("a track is ripped and saved with its name",
      out.endswith("Someone/Something/01 One.flac") and os.path.exists(out), out)
check("reading errors are corrected unless that is switched off", "-Z" not in line, line)
check("the right track of the right drive", line[line.index("-d") + 1] == "/dev/sr9"
      and line[line.index("-w") + 1] == "1", line)
out = mc.rip_track("/dev/sr9", cd, cd["tracks"][1], "flac", lambda: False, correct=False)
line = cdparanoia_ran()
check("switched off, cdparanoia reads everything once (-Z)", "-Z" in line, line)
check("and the track is saved the same way",
      out.endswith("Someone/Something/02 Two.flac") and os.path.exists(out), out)



def look():
    """In place of Gtk.main: the CD category of the window that was made."""
    from gi.repository import Gtk

    def wait(until, seconds=15):
        end = time.time() + seconds
        while not until() and time.time() < end:
            while Gtk.events_pending():
                Gtk.main_iteration()
            time.sleep(0.05)
        return until()

    win = next(w for w in Gtk.Window.list_toplevels() if hasattr(w, "cd_correct"))
    box, said = win.cd_correct, []
    win.say = lambda text, *a, **k: said.append(text)
    win.confirm = lambda *a, **k: True
    check("the switch is on to begin with", box.get_active())
    check("it says what it does", "Correct reading errors" in box.get_label(), box.get_label())
    win.cd = cd
    for on in (False, True):
        box.set_active(on)
        with open(mc.PREFS) as f:
            check(f"switched {'on' if on else 'off'}, it is remembered", json.load(f)["rip_correct"] is on)
        said.clear()
        win.cd_rip(True)
        check("the CD is ripped", wait(lambda: any("Finished ripping" in t for t in said)), said)
        check("corrected" if on else "without correcting, and that is said",
              ("-Z" in cdparanoia_ran()) is not on
              and any("without correcting" in t for t in said) is not on, said)


if sys.argv[1:] == ["window"]:
    # An error in something GTK calls would only be printed.
    sys.excepthook = lambda kind, e, tb: check("no error in the window", False, f"{kind.__name__}: {e}")
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    Gtk.main = look
    mc.run_gui()

if failed:
    print(f"\n{len(failed)} CD check(s) FAILED.")
    sys.exit(1)
print("\nAll the CD checks passed.")
