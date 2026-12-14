"""配布zipの exe に入っている本体（auto_reply_app のコンパイル済みコード）を相手に、tests/ のテストを1本流す。リリースのときに使う。

usage: python tests/release_run_test_on_exe.py <auto_reply_app.zip> <tests/test_xxx.py> <作業フォルダ>

- 「exe に今回の名前が入っている」（release_verify_dist.py）だけでなく、配布物の本体で直した場面が本当に直っているかを見るため
  （2026-12-15 v1.13.1 で足した。v1.13.0 の zip では test_room_return の足した13項目が、ソースのときと同じ症状で落ちる）
- PyInstaller の入った、exe と同じ版の Python（CIと同じ 3.11）で動かす（marshal の形は Python の版ごとに違う）
- 本体のコードを sys.modules["auto_reply_app"] に入れてからテストを動かす。テストの `import auto_reply_app as A` は、
  ソースの files/auto_reply_app.py ではなくこれを使う（__file__ は作業フォルダに向けるので、ソースの files/ のファイルも使わない）
- agent パッケージは、テストが sys.path に足す files/ から読む（exe の中の agent ではない）。agent を変えた版では、
  リリースしたコミットを取り出したフォルダ（git worktree add）のテストを渡す
- 画面は出ない（テストがにせの MuMu で動かすものに限る）
"""
import hashlib
import marshal
import os
import runpy
import sys
import types
import zipfile

sys.stdout.reconfigure(encoding="utf-8")
if len(sys.argv) != 4:
    sys.exit(__doc__)
zip_path, test_path, work = sys.argv[1:4]
os.makedirs(work, exist_ok=True)
exe_path = os.path.join(work, "自動送信ボット.exe")
with zipfile.ZipFile(zip_path) as z:
    with open(exe_path, "wb") as f:
        f.write(z.read("自動送信ボット.exe"))

from PyInstaller.archive.readers import CArchiveReader  # noqa: E402

# 本体は読み込み時に agent パッケージを読む。テストが足すのと同じ files/ を先に足す（auto_reply_app は sys.modules の方が先に使われる）
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(test_path))), "files"))
raw = CArchiveReader(exe_path).extract("auto_reply_app")
code = marshal.loads(raw)
mod = types.ModuleType("auto_reply_app")
mod.__file__ = os.path.join(work, "module", "auto_reply_app.py")
os.makedirs(os.path.dirname(mod.__file__), exist_ok=True)
sys.modules["auto_reply_app"] = mod
exec(code, mod.__dict__)
print(f"[exe の本体] sha256(marshal)={hashlib.sha256(raw).hexdigest()[:16]}  APP_VERSION={mod.APP_VERSION}")

sys.argv = [test_path]
try:
    runpy.run_path(test_path, run_name="__main__")
finally:
    print(f"[exe の本体] テストが使ったのは exe の本体か: {sys.modules.get('auto_reply_app') is mod}")
