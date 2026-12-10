"""キーワードタブ・手入力送信の欄・タブの見出しが、利用者から見て十分な大きさかを、画面に出ている部品の高さと幅で測る。

2026-12-10 本人の頼み:
- 「検知ワードの入力欄の上の隙間が気になる」 → ペアの一覧の、最後のペアより下に空いている行
- 「入力欄の1行分しか見えてない…1〜7と表示されている場合、ちゃんとそれらも表示されるように」
  → 返信ワードの欄・手入力送信の欄に7行入れたとき、7行とも見えるか
- 「AIの表記の狭さだとクリックしづらい」 → タブの見出し「AI」の幅

⚠️ どの版のコードでも同じように測れるように書いている（直す前のコードで、症状そのもので落ちることを確かめるため）:
  - 本物の App を継承し、関係の無いタブの組み立てだけを空にする（関数の名前を写さない。版ごとに名前が違うため）
  - 返信ワードの欄は「返信ワード:」のラベルの右隣、手入力送信の欄は manual_boxes から取る（どちらの版にもある）
  - 手入力送信の欄は、どのタブにあっても、そのタブを開いてから測る
本人の窓と同じ大きさ（650x820）で組み立てる。画面が一瞬出る。
"""
import os
import sys
import tempfile
import tkinter as tk

sys.stdout.reconfigure(encoding="utf-8")
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "files"))

import customtkinter as ctk  # noqa: E402
import auto_reply_app as A  # noqa: E402

fails = []


def check(label, cond, detail=""):
    print(("  ok   " if cond else "  FAIL ") + label + (f"  {detail}" if detail and not cond else ""))
    if not cond:
        fails.append(label)


# 7行の文（本人の返信ワードは8〜11行。数字だけにして、折り返しで行が増えないようにする）
SEVEN_LINES = "\n".join(str(i) for i in range(1, 8))
TRIGGER = "が音声ルームに参加しました"


class Harness(A.App):
    """本物の App。ただし起動の重い部分（音声・更新・スマホ連携など）は作らず、関係の無いタブは組み立てない"""

    def __init__(self, db):
        ctk.CTk.__init__(self)
        self.db = db
        self.worker = A.AutoReplyWorker(db, lambda m: None)
        self.last_coords = None
        self.geometry("650x820+40+0")
        self.build_ui()

    def append_log(self, message):
        pass

    # 関係の無いタブ（キーワード・手入力送信だけを本物で組み立てる）
    def build_main_tab(self):
        pass

    def build_timer_tab(self):
        pass

    def build_speech_tab(self):
        pass

    def build_agent_tab(self):
        pass

    def build_settings_tab(self):
        pass

    def __getattr__(self, name):
        # 起動の処理で作るはずの部品を、ボタンの処理などが探したとき（このテストでは押さない）
        if name.startswith(("on_", "add_", "create_", "rename_", "delete_", "toggle_", "send_", "remove_", "save_",
                            "_entry_menu_", "_show_entry_")):
            return lambda *a, **k: None
        raise AttributeError(name)


def settle(app, rounds=5):
    for _ in range(rounds):
        app.update_idletasks()
        app.update()


def find_label(widget, text):
    for child in widget.winfo_children():
        if isinstance(child, ctk.CTkLabel) and child.cget("text") == text:
            return child
        hit = find_label(child, text)
        if hit is not None:
            return hit
    return None


def inner_of(widget):
    return getattr(widget, "_textbox", None) or getattr(widget, "_entry", None)


def text_of(widget):
    inner = inner_of(widget)
    return inner.get("1.0", "end-1c") if isinstance(inner, tk.Text) else inner.get()


def lines_shown(widget, n):
    """1〜n 行目のうち、欄の中に下の端まで見えている行の数"""
    inner = inner_of(widget)
    if not isinstance(inner, tk.Text):
        return 1   # 1行の欄(Entry)は、改行を含む文も1行に詰めて見せる（2行目から先は行として見えない）
    bottom = inner.winfo_height() - sum(int(float(inner.cget(k))) for k in ("borderwidth", "highlightthickness", "pady"))
    shown = 0
    for i in range(1, n + 1):
        info = inner.dlineinfo(f"{i}.0")   # 見えていない行は None
        if info and info[1] >= 0 and info[1] + info[3] <= bottom + 1:
            shown += 1
    return shown


def open_tab_of(app, widget):
    """widget が入っているタブを開く（版によってタブが違うため）"""
    frames = app.tabview._tab_dict
    w = widget
    while w is not None:
        for name, frame in frames.items():
            if w is frame:
                app.tabview.set(name)
                settle(app)
                return name
        w = w.master
    return None


db = A.DatabaseManager(os.path.join(tempfile.mkdtemp(), "t.db"))
set_id = db.get_keyword_sets()[0]["id"]
db.upsert_keyword(set_id, TRIGGER, SEVEN_LINES)
app = Harness(db)
settle(app)

print("\n■ ペアの一覧（本人「検知ワードの入力欄の上の隙間が気になる」。本人のセットは9つともペア1件）")
lb = app.keyword_listbox
open_tab_of(app, lb)
check("一覧にペアが1件ある", lb.size() == 1, lb.size())
if lb.size():
    x, y, w, h = lb.bbox(0)
    inset = int(lb.cget("borderwidth")) + int(lb.cget("highlightthickness"))
    empty_rows = (lb.winfo_height() - inset - (y + h)) / max(1, h)
    check("最後のペアより下に空いているのは2行まで（ペアが1件でも一覧は3行の高さ。それより下は隙間に見える）",
          empty_rows <= 2.5, f"空いている行: {empty_rows:.1f} 行")

print("\n■ 返信ワードの欄（本人「入力欄の1行分しか見えてない…1〜7と表示されている場合、ちゃんとそれらも表示されるように」）")
label = find_label(app.tab_keywords, "返信ワード:")
check("「返信ワード:」の欄がある", label is not None)
if label is not None:
    row = int(label.grid_info()["row"])
    reply = label.master.grid_slaves(row=row, column=1)[0]
    lb.selection_clear(0, "end")
    lb.selection_set(0)
    app.on_keyword_select(None)
    settle(app)
    check("選んだペアの返信ワードが、改行ごと欄に入る", text_of(reply) == SEVEN_LINES, repr(text_of(reply)))
    shown = lines_shown(reply, 7)
    check("7行の返信ワードが7行とも見える（欄の中でスクロールしなくてよい）", shown == 7,
          f"見えている行: {shown} 行（{type(reply).__name__}・高さ {reply.winfo_height()}px）")

print("\n■ 手入力送信の欄（同じ頼み。手で送る文も数行になる）")
box = app.manual_boxes[0]["box"]
tab = open_tab_of(app, box)
check("手入力送信の欄が、どれかのタブの中にある", tab is not None)
box.insert("1.0", SEVEN_LINES)
# 打ち終えたとき（キーを離したとき）と同じ合図。⚠️ キーの合図はフォーカスのある欄にしか届かないので、先に focus_force
# （test_gui_widgets.py の Ctrl+Enter と同じ。別の窓が前にあると届かないことがある）
box._textbox.focus_force()
settle(app)
box._textbox.event_generate("<KeyRelease>", keysym="7")
settle(app)
shown = lines_shown(box, 7)
check("7行入れた手入力送信の欄が、7行とも見える", shown == 7, f"見えている行: {shown} 行（高さ {box.winfo_height()}px）")

print("\n■ タブの見出し（本人「AIの表記の狭さだとクリックしづらい」）")
buttons = app.tabview._segmented_button._buttons_dict
widths = {name: b.winfo_width() for name, b in buttons.items()}
check("「AI」の見出しが、いちばん広い見出しの半分以上の幅", widths["AI"] * 2 >= max(widths.values()), widths)
check("見出しが全部、窓の幅に収まる", app.tabview._segmented_button.winfo_width() <= app.winfo_width(),
      (app.tabview._segmented_button.winfo_width(), app.winfo_width()))

app.destroy()
print("\n" + "=" * 50)
if fails:
    print(f"失敗 {len(fails)} 件")
    for f in fails:
        print("  - " + f)
    sys.exit(1)
print("すべて通りました")
