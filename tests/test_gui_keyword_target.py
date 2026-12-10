# -*- coding: utf-8 -*-
"""
キーワードタブの「対象」の欄が、本物のコードのまま組み立って動くかを確かめる（画面が一瞬出る）。

⚠️ ウィジェットを書き写して組み立ててはいけない（test_gui_widgets.py と同じ理由）。App の実装をそのまま借りる。
"""
import os, sys, tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "files"))
import customtkinter as ctk
import auto_reply_app as A

FAILS = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if not cond else ""))
    if not cond:
        FAILS.append(name)


class Harness(ctk.CTk):
    """キーワードタブの組み立てと、ペアの保存・選択だけを見る器"""

    build_keywords_tab = A.App.build_keywords_tab
    _refresh_auto_reply_hint = A.App._refresh_auto_reply_hint
    get_manual_box_count = A.App.get_manual_box_count
    get_manual_char_limit = A.App.get_manual_char_limit
    _create_manual_send_box = A.App._create_manual_send_box
    _renumber_manual_boxes = A.App._renumber_manual_boxes
    _refresh_manual_counts = A.App._refresh_manual_counts
    _manual_boxes_over_limit = A.App._manual_boxes_over_limit
    _set_manual_send_enabled = A.App._set_manual_send_enabled
    MANUAL_OVER_COLOR = A.App.MANUAL_OVER_COLOR
    MANUAL_NORMAL_BORDER = A.App.MANUAL_NORMAL_BORDER
    # 検証したいもの
    refresh_keyword_listbox = A.App.refresh_keyword_listbox
    _selected_keyword_row = A.App._selected_keyword_row
    on_keyword_select = A.App.on_keyword_select
    _selected_keyword_target = A.App._selected_keyword_target
    _set_trigger_entry = A.App._set_trigger_entry
    on_keyword_target_selected = A.App.on_keyword_target_selected
    add_or_update_keyword = A.App.add_or_update_keyword
    on_keyword_set_enabled_toggle = A.App.on_keyword_set_enabled_toggle
    _get_reply_text = A.App._get_reply_text
    _set_reply_text = A.App._set_reply_text
    _fit_reply_box = A.App._fit_reply_box
    _fit_textbox_height = A.App._fit_textbox_height

    def __init__(self, db):
        super().__init__()
        self.geometry("1000x800")
        self.db = db
        self.worker = A.AutoReplyWorker(db, lambda m: None)
        self.logs = []
        self.tab_keywords = ctk.CTkFrame(self)
        self.tab_keywords.pack(fill="both", expand=True)

    def append_log(self, m):
        self.logs.append(m)

    def __getattr__(self, name):
        # 今回の検証に関係しないコールバックは「何もしない関数」で足りる
        if name.startswith(("on_", "add_", "create_", "rename_", "delete_", "toggle_", "refresh_",
                            "send_", "remove_", "save_", "_entry_menu_", "_show_entry_")):
            return lambda *a, **k: None
        raise AttributeError(name)


db = A.DatabaseManager(os.path.join(tempfile.mkdtemp(), "t.db"))
h = Harness(db)
h.build_keywords_tab()
h.current_keyword_set_id = db.get_keyword_sets()[0]["id"]
h.keyword_set_var.set("デフォルト")
h.refresh_keyword_listbox()
h.update()

print("■ 「対象」の欄")
check("既定は「すべての文字（今まで通り）」", h.keyword_target_var.get() == "すべての文字（今まで通り）")
check("選べるもの", h.keyword_target_menu.cget("values") == list(A.KEYWORD_TARGET_LABELS.values()),
      h.keyword_target_menu.cget("values"))

print("■ お知らせの種類を選ぶと、検知ワードの欄に見出しが入って打てなくなる")
h.keyword_target_var.set("［参加したとき］")
h.on_keyword_target_selected("［参加したとき］")
check("見出しが入る", h.trigger_entry.get() == "［参加したとき］", h.trigger_entry.get())
check("打てない", h.trigger_entry.cget("state") == "disabled")
h._set_reply_text("{名前}さん、いらっしゃい！")
h.add_or_update_keyword()
rows = {r["trigger"]: r for r in db.get_keywords_in_set(h.current_keyword_set_id)}
check("［参加したとき］として保存", rows.get("［参加したとき］", {}).get("target") == "join", rows)
check("保存したら欄を戻す（打てる・今まで通り）", h.trigger_entry.get() == "" and h.trigger_entry.cget("state") == "normal"
      and h.keyword_target_var.get() == "すべての文字（今まで通り）")

print("■ 文字で反応する対象に戻すと、見出しを消して打てるようにする")
h.keyword_target_var.set("［参加したとき］")
h.on_keyword_target_selected("［参加したとき］")
h.keyword_target_var.set("人の発言の本文だけ")
h.on_keyword_target_selected("人の発言の本文だけ")
check("見出しが消える", h.trigger_entry.get() == "")
check("打てる", h.trigger_entry.cget("state") == "normal")
h.trigger_entry.insert(0, "かわいい")
h._set_reply_text("ありがとう")
h.add_or_update_keyword()
rows = {r["trigger"]: r for r in db.get_keywords_in_set(h.current_keyword_set_id)}
check("「人の発言の本文だけ」で保存", rows.get("かわいい", {}).get("target") == "message", rows)

print("■ 一覧の表示と、選んだときの欄")
items = list(h.keyword_listbox.get(0, "end"))
check("発言のペアに〔発言〕の印", any("〔発言〕かわいい" in t for t in items), items)
check("今まで通りのペアには印を付けない", any(t.startswith("☑ が音声ルームに参加しました") for t in items), items)
index = next(i for i, t in enumerate(items) if "［参加したとき］" in t)
h.keyword_listbox.selection_clear(0, "end")
h.keyword_listbox.selection_set(index)
h.on_keyword_select(None)
check("選ぶと対象も戻る", h.keyword_target_var.get() == "［参加したとき］")
check("お知らせの種類のペアは、検知ワードを打てない", h.trigger_entry.cget("state") == "disabled")
check("返信ワードも戻る", h._get_reply_text() == "{名前}さん、いらっしゃい！", repr(h._get_reply_text()))

print("■ 見出しを、文字で反応する対象の検知ワードとしては保存しない")
warned = []
A.messagebox.showwarning = lambda *a, **k: warned.append(a)
h.keyword_target_var.set("すべての文字（今まで通り）")
h._set_trigger_entry("［マイクをもらったとき］", editable=True)
h._set_reply_text("x")
h.add_or_update_keyword()
check("知らせて保存しない", warned and "［マイクをもらったとき］" not in
      {r["trigger"] for r in db.get_keywords_in_set(h.current_keyword_set_id)}, warned)

print("■ 一覧の高さはペアの数に合わせる（2026-12-10 本人「検知ワードの入力欄の上の隙間が気になる」）")
# ⚠️ 高さを決めないと Tk の既定の10行になり、ペアが1件でも空いた行が検知ワードの欄の上の隙間に見えていた
_, _, small_id = db.create_keyword_set("見本・少し")
db.upsert_keyword(small_id, "見本1", "返信1")
h.current_keyword_set_id = small_id
h.refresh_keyword_listbox()
h.update()
check("ペア1件なら、いちばん低い3行", int(h.keyword_listbox.cget("height")) == A.KEYWORD_LIST_MIN_ROWS == 3,
      h.keyword_listbox.cget("height"))
check("収まっているあいだは、スクロールバーを出さない", not h.keyword_list_scroll.winfo_ismapped())
check("一覧の背景はタブの地（#2b2b2b）と違う色（空いた行が隙間に見えない）",
      h.keyword_listbox.cget("bg").lower() not in ("#2b2b2b", "gray17"), h.keyword_listbox.cget("bg"))
for i in range(2, 13):
    db.upsert_keyword(small_id, f"見本{i}", f"返信{i}")
h.refresh_keyword_listbox()
h.update()
check("ペア12件なら、いちばん高い8行で止める", int(h.keyword_listbox.cget("height")) == A.KEYWORD_LIST_MAX_ROWS == 8,
      h.keyword_listbox.cget("height"))
check("収まらないときは、スクロールバーを出す", h.keyword_list_scroll.winfo_ismapped())
rows_px = h.keyword_listbox.winfo_height()
# ⚠️ CTkScrollbar は既定で高さ200を求めるので、そのままだと一覧がその高さまで引き伸ばされる
check("スクロールバーを出しても、一覧が8行の高さより引き伸ばされない",
      rows_px < h.keyword_listbox.winfo_reqheight() + 20, (rows_px, h.keyword_listbox.winfo_reqheight()))
db.delete_keyword_set(small_id)
h.current_keyword_set_id = db.get_keyword_sets()[0]["id"]
h.refresh_keyword_listbox()
h.update()
check("少ないセットへ戻すと、スクロールバーを隠す", not h.keyword_list_scroll.winfo_ismapped())

print("■ 返信ワードの欄は複数行。中身の行数に合わせて高さを変える（2026-12-10 本人「入力欄の1行分しか見えてない」）")
# ⚠️ 前は1行の欄(CTkEntry)で、本人の8〜11行ある返信ワードも1行目しか見えなかった


def shows_all(box):
    first, last = box._textbox.yview()
    return first <= 0.0 and last >= 1.0


def settle():
    for _ in range(3):
        h.update()


seven = "\n".join(str(i) for i in range(1, 8))
h._set_reply_text(seven)
settle()
check("1〜7の7行を入れたら、7行とも見える", shows_all(h.reply_box), h.reply_box._textbox.yview())
check("欄の文字は改行ごとそのまま", h._get_reply_text() == seven, repr(h._get_reply_text()))
tall = h.reply_box.winfo_height()
h._set_reply_text("")
settle()
check("空にしたら低く戻る", h.reply_box.winfo_height() < tall / 2, (h.reply_box.winfo_height(), tall))
h._set_reply_text("\n".join(str(i) for i in range(1, 41)))
settle()
check("とても長いときは上限の行数で止めて、欄の中でスクロールする",
      not shows_all(h.reply_box) and h.reply_box.winfo_height() < tall * 3,
      (h.reply_box._textbox.yview(), h.reply_box.winfo_height(), tall))
db.upsert_keyword(h.current_keyword_set_id, "見本の検知", seven)
h.refresh_keyword_listbox()
items = list(h.keyword_listbox.get(0, "end"))
h.keyword_listbox.selection_clear(0, "end")
h.keyword_listbox.selection_set(next(i for i, t in enumerate(items) if "見本の検知" in t))
h.on_keyword_select(None)
settle()
check("一覧で7行の返信ワードのペアを選ぶと、7行とも見える", h._get_reply_text() == seven and shows_all(h.reply_box),
      (repr(h._get_reply_text()), h.reply_box._textbox.yview()))
h._set_trigger_entry("見本の検知", editable=True)
h._set_reply_text("1行目\n2行目")
h.add_or_update_keyword()
check("保存すると改行も保たれる", {r["trigger"]: r["reply"] for r in db.get_keywords_in_set(h.current_keyword_set_id)}
      .get("見本の検知") == "1行目\n2行目")

print("■ セットを有効にしたとき、同じ検知ワードのペアを上書きしたら知らせる（後から有効にしたセットを使う）")
first_id = h.current_keyword_set_id
_, _, later_id = db.create_keyword_set("見本・後から")
db.upsert_keyword(later_id, "見本の検知", "後からの返信")
db.set_keyword_set_enabled(later_id, False)
h.current_keyword_set_id = later_id
h.keyword_set_var.set("見本・後から")
h.keyword_set_enabled_var.set(True)
h.logs.clear()
h.on_keyword_set_enabled_toggle()
check("後から有効にしたセットの返信を使う", db.get_active_keywords().get("見本の検知") == "後からの返信",
      db.get_active_keywords().get("見本の検知"))
check("どのセットの同じペアを上書きしたかをログに出す",
      any("デフォルト" in m and "後から有効にした「見本・後から」" in m for m in h.logs), h.logs)
h.current_keyword_set_id = first_id

h.destroy()
print()
if FAILS:
    print(f"失敗 {len(FAILS)} 件: {FAILS}")
    sys.exit(1)
print("すべて成功")
