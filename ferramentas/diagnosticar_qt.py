"""Reproducao do ciclo Qt apenas em uma area de ensaio ja existente."""
import gc
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtTest import QTest
from plataforma_admin.theme import PlatformApplication,configure_fonts
from plataforma_admin.paths import Paths
from plataforma_admin.safety import install_guard
from plataforma_admin.shell import Shell

trial=max((ROOT/'ensaios').glob('validacao_*'),key=lambda p:p.stat().st_mtime)
paths=Paths(trial)
install_guard(ROOT)
app=PlatformApplication([])
configure_fonts(app)
window=Shell(paths,restore=False)
window.show()
for key in sys.argv[1:]:
    print('OPEN',key,flush=True)
    handle=window.open_module(key)
    if handle is None:
        raise RuntimeError(key)
    QTest.qWait(80)
    for _ in range(5):
        gc.collect()
for _ in range(10):
    QTest.qWait(10)
    gc.collect()
window.shutdown()
window.close()
app.processEvents()
print('OK',flush=True)
