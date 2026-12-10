# -*- coding: utf-8 -*-
"""
同じ検知ワードが複数の有効なセットにあるとき、後から有効にしたセットのペアを使う
（2026-12-10 本人「セットを有効にしている時に他のセットを有効にした場合、後から有効にした方を優先で有効にするようにしてほしい」）。

本人のセットは9つともペア1件で、うち8つが同じ検知ワード（参加したとき）。前は並び順を決めておらず、
どのセットの返信が使われるかは表の並び次第だった（後から有効にしても、前のセットの返信が使われることがあった）。

画面は出さない。DB だけで確かめる。
"""
import os, sqlite3, sys, tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "files"))
import auto_reply_app as A

FAILS = []
JOIN = "が音声ルームに参加しました"


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if not cond else ""))
    if not cond:
        FAILS.append(name)


def new_db():
    db = A.DatabaseManager(os.path.join(tempfile.mkdtemp(), "t.db"))
    # 初めて開いたときの「デフォルト」セットにも、同じ検知ワード（参加したとき）のペアがある。数がずれないよう無効にしておく
    for s in db.get_keyword_sets():
        db.set_keyword_set_enabled(s["id"], False)
    return db


def new_set(db, name, reply, target=None, enabled=True):
    ok, err, sid = db.create_keyword_set(name)
    assert ok, err
    db.upsert_keyword(sid, JOIN, reply, target=target)
    if not enabled:
        db.set_keyword_set_enabled(sid, False)
    return sid


print("■ 後から有効にしたセットの返信を使う")
db = new_db()
a = new_set(db, "見本A", "Aの返信")
b = new_set(db, "見本B", "Bの返信", enabled=False)
c = new_set(db, "見本C", "Cの返信", enabled=False)
check("（Aだけ有効なら Aの返信）", db.get_active_keywords().get(JOIN) == "Aの返信", db.get_active_keywords())
db.set_keyword_set_enabled(b, True)
check("Aが有効なままBを有効にしたら、Bの返信", db.get_active_keywords().get(JOIN) == "Bの返信", db.get_active_keywords())
db.set_keyword_set_enabled(a, False)
db.set_keyword_set_enabled(a, True)
check("Aを有効にし直したら、Aの返信（一覧の並びは関係ない）", db.get_active_keywords().get(JOIN) == "Aの返信",
      db.get_active_keywords())
db.set_keyword_set_enabled(c, True)
check("一覧で下にあるCを有効にしたら、Cの返信", db.get_active_keywords().get(JOIN) == "Cの返信", db.get_active_keywords())
db.set_keyword_set_enabled(c, False)
check("Cを無効にしたら、残りのうち後から有効にしたAの返信", db.get_active_keywords().get(JOIN) == "Aの返信",
      db.get_active_keywords())

print("■ 後から有効にしたセットでも、そのペアが無効(☐)なら、前のセットのペアを使う")
db.set_keyword_set_enabled(b, False)
db.set_keyword_set_enabled(b, True)
db.set_keyword_enabled(b, JOIN, False)
check("Bのペアが☐なら Aの返信", db.get_active_keywords().get(JOIN) == "Aの返信", db.get_active_keywords())
db.set_keyword_enabled(b, JOIN, True)
check("Bのペアを☑に戻せば Bの返信（セットを有効にした順番は覚えている）", db.get_active_keywords().get(JOIN) == "Bの返信",
      db.get_active_keywords())

print("■ 返信と「対象」は、同じセットのペアから取る")
db = new_db()
a = new_set(db, "見本A", "Aの返信", target=A.KEYWORD_TARGET_NOTICE)
b = new_set(db, "見本B", "Bの返信", target=A.KEYWORD_TARGET_ANY, enabled=False)
db.set_keyword_set_enabled(b, True)
check("Bの返信のとき、対象もBのもの（すべての文字）",
      db.get_active_keywords().get(JOIN) == "Bの返信"
      and db.get_active_keyword_targets().get(JOIN) == A.KEYWORD_TARGET_ANY,
      (db.get_active_keywords(), db.get_active_keyword_targets()))
db.set_keyword_set_enabled(a, False)
db.set_keyword_set_enabled(a, True)
check("Aを有効にし直したら、対象もAのもの（お知らせの行だけ）",
      db.get_active_keywords().get(JOIN) == "Aの返信"
      and db.get_active_keyword_targets().get(JOIN) == A.KEYWORD_TARGET_NOTICE,
      (db.get_active_keywords(), db.get_active_keyword_targets()))

print("■ 何を上書きしたかを知らせるための一覧（get_keyword_overrides）")
db = new_db()
a = new_set(db, "見本A", "Aの返信")
b = new_set(db, "見本B", "Bの返信", enabled=False)
check("Bが無効なら、何も上書きしていない", db.get_keyword_overrides(b) == [], db.get_keyword_overrides(b))
db.set_keyword_set_enabled(b, True)
check("Bを有効にしたら、Aの同じペアを上書きした", db.get_keyword_overrides(b) == [("見本A", JOIN)], db.get_keyword_overrides(b))
check("先に有効にしたAは、何も上書きしていない", db.get_keyword_overrides(a) == [], db.get_keyword_overrides(a))
db.upsert_keyword(b, "別の言葉", "別の返信")
check("同じ検知ワードでないペアは数えない", db.get_keyword_overrides(b) == [("見本A", JOIN)], db.get_keyword_overrides(b))

print("■ 前の版の DB（有効にした順番の列が無い）を開いても、今までの返信が変わらない")
path = os.path.join(tempfile.mkdtemp(), "old.db")
with sqlite3.connect(path) as conn:
    conn.execute("CREATE TABLE keyword_sets (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, "
                 "enabled INTEGER DEFAULT 1, sort_order INTEGER DEFAULT 0)")
    conn.execute("CREATE TABLE keywords (set_id INTEGER, trigger_word TEXT, reply_message TEXT, enabled INTEGER DEFAULT 1, "
                 "target TEXT DEFAULT 'any', PRIMARY KEY (set_id, trigger_word))")
    conn.execute("INSERT INTO keyword_sets (id, name, enabled, sort_order) VALUES (1, '見本1', 1, 0), (2, '見本2', 0, 1)")
    conn.execute(f"INSERT INTO keywords (set_id, trigger_word, reply_message) VALUES (1, '{JOIN}', '1の返信'), "
                 f"(2, '{JOIN}', '2の返信')")
db = A.DatabaseManager(path)
with sqlite3.connect(path) as conn:
    cols = [r[1] for r in conn.execute("PRAGMA table_info(keyword_sets)")]
    values = conn.execute("SELECT enabled_at FROM keyword_sets").fetchall()
check("列を足す（中身は全部0）", "enabled_at" in cols and values == [(0,), (0,)], (cols, values))
check("今までの返信のまま", db.get_active_keywords().get(JOIN) == "1の返信", db.get_active_keywords())
db.set_keyword_set_enabled(2, True)
check("あとから見本2を有効にしたら、見本2の返信", db.get_active_keywords().get(JOIN) == "2の返信", db.get_active_keywords())
A.DatabaseManager(path)
check("2回開いても順番は変わらない", db.get_active_keywords().get(JOIN) == "2の返信", db.get_active_keywords())

print()
if FAILS:
    print(f"失敗 {len(FAILS)} 件")
    sys.exit(1)
print("すべて成功")
