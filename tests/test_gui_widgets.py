# -*- coding: utf-8 -*-
"""
キーワードタブと手入力送信タブが本物のコードのまま組み立つかを確かめる。
（2026-12-10 手入力送信はキーワード設定タブから別のタブへ。キーワード自動返信のスイッチはメインタブへ移し、
 手入力送信タブにも同じスイッチを置いた。メインタブのスイッチは test_gui_daily_task.py で見る）

⚠️ ウィジェットを書き写して組み立ててはいけない。それでは本体を変えても
   テストが通り続ける。App の実装をそのまま借りて呼ぶこと。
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


def descendants(widget):
    out = []
    for child in widget.winfo_children():
        out.append(child)
        out.extend(descendants(child))
    return out


class Harness(ctk.CTk):
    """UIの組み立てだけを見るための器。検証したいメソッドは本物を借りる"""

    # ここが本体。書き写さず、Appの実装をそのまま使う
    build_keywords_tab = A.App.build_keywords_tab
    build_manual_tab = A.App.build_manual_tab
    _build_auto_reply_switch = A.App._build_auto_reply_switch
    _refresh_auto_reply_hint = A.App._refresh_auto_reply_hint
    on_auto_reply_toggle = A.App.on_auto_reply_toggle
    _fit_textbox_height = A.App._fit_textbox_height
    _fit_manual_box = A.App._fit_manual_box
    _fit_reply_box = A.App._fit_reply_box
    _get_reply_text = A.App._get_reply_text
    _set_reply_text = A.App._set_reply_text
    _set_manual_send_enabled = A.App._set_manual_send_enabled

    MANUAL_OVER_COLOR = A.App.MANUAL_OVER_COLOR
    MANUAL_NORMAL_BORDER = A.App.MANUAL_NORMAL_BORDER
    get_manual_box_count = A.App.get_manual_box_count
    get_manual_char_limit = A.App.get_manual_char_limit
    save_manual_char_limit = A.App.save_manual_char_limit
    _create_manual_send_box = A.App._create_manual_send_box
    add_manual_send_box = A.App.add_manual_send_box
    remove_manual_send_box = A.App.remove_manual_send_box
    _renumber_manual_boxes = A.App._renumber_manual_boxes
    _refresh_manual_counts = A.App._refresh_manual_counts
    _manual_boxes_over_limit = A.App._manual_boxes_over_limit
    send_manual_box = A.App.send_manual_box
    send_manual_all = A.App.send_manual_all
    _send_manual_entries = A.App._send_manual_entries

    def __init__(self, db, worker):
        super().__init__()
        self.geometry("1000x800")
        self.db = db
        self.worker = worker
        self.logs = []
        # キーワードタブは組み立てるだけで並べない（本物でも、手入力送信タブを見ているあいだは隠れている）。
        # ⚠️ 両方を縦に並べると、手入力送信の欄が窓の外へ押し出されて Ctrl+Enter が届かない
        self.tab_keywords = ctk.CTkFrame(self)
        self.tab_manual = ctk.CTkFrame(self)
        self.tab_manual.pack(fill="both", expand=True)

    def append_log(self, m):
        self.logs.append(m)

    def __getattr__(self, name):
        # 今回の検証に関係しないコールバックは「何もしない関数」で足りる
        # 明示的にクラス属性へ置いた本物のメソッドは、ここへ来る前に見つかる。
        # 到達するのは今回の検証に関係しないコールバックだけ。
        if name.startswith(("on_", "add_", "create_", "rename_", "delete_", "toggle_",
                            "refresh_", "_entry_menu_", "_show_entry_")):
            return lambda *a, **k: None
        raise AttributeError(name)


def fill(entry, text):
    entry["box"].delete("1.0", "end")
    entry["box"].insert("1.0", text)


db = A.DatabaseManager(os.path.join(tempfile.mkdtemp(), "t.db"))
worker = A.AutoReplyWorker(db, lambda m: None)
worker.is_running = True
worker.thread = type("T", (), {"is_alive": staticmethod(lambda: True)})()

app = Harness(db, worker)
app.build_keywords_tab()
app.build_manual_tab()
app.update()

kids = descendants(app.tab_manual)
labels = [w.cget("text") for w in kids if isinstance(w, ctk.CTkLabel)]
keyword_kids = descendants(app.tab_keywords)

print("\n[1] 手入力送信タブの構成")
check("キーワード自動返信のスイッチがある", isinstance(app.manual_auto_reply_switch, ctk.CTkSwitch))
check("スイッチは手入力送信タブの中にある（手で送るあいだ自動返信を止めやすいように）",
      app.manual_auto_reply_switch in kids)
check("キーワードタブにはスイッチも手入力送信も無い（2026-12-10 本人の指定で分けた）",
      not any(isinstance(w, ctk.CTkSwitch) for w in keyword_kids)
      and not any(isinstance(w, ctk.CTkLabel) and w.cget("text") == "手入力送信" for w in keyword_kids))
check("見出しは「手入力送信」", "手入力送信" in labels, labels)
check("まとめて送信ボタンがある",
      app.manual_send_all_btn.cget("text") == "📨 まとめて送信",
      app.manual_send_all_btn.cget("text"))
check("上限の入力欄がある", isinstance(app.manual_limit_entry, ctk.CTkEntry))
check("上限の既定は250", app.manual_limit_entry.get() == "250", app.manual_limit_entry.get())

print("\n[2] 入力欄が複数ある")
check("既定で3つ", len(app.manual_boxes) == 3, len(app.manual_boxes))
check("送られる順に番号が振られる",
      [e["index"].cget("text") for e in app.manual_boxes] == ["1", "2", "3"],
      [e["index"].cget("text") for e in app.manual_boxes])
check("全て手入力送信タブの中にある", all(e["box"] in kids for e in app.manual_boxes))

# ⚠️ テキスト欄はexpandするので、右側の部品を後からpackすると押し出されて
#    幅がほぼ0になる。「部品は存在するのに書けない」状態は構造の検証では
#    捕まらないため、実際の幅を見る。
app.update()
widths = [e["box"].winfo_width() for e in app.manual_boxes]
check("入力欄が潰れていない", all(w > 200 for w in widths), widths)
counts_visible = [e["count"].winfo_width() for e in app.manual_boxes]
check("文字数表示が潰れていない", all(w > 10 for w in counts_visible), counts_visible)

print("\n[3] 欄の追加と削除")
app.add_manual_send_box()
app.update()
check("追加できる", len(app.manual_boxes) == 4, len(app.manual_boxes))
check("番号が振り直される",
      [e["index"].cget("text") for e in app.manual_boxes] == ["1", "2", "3", "4"])
check("欄の数が保存される",
      db.get_setting(A.MANUAL_SEND_BOX_COUNT_SETTING) == "4",
      db.get_setting(A.MANUAL_SEND_BOX_COUNT_SETTING))

app.remove_manual_send_box(app.manual_boxes[-1])
app.update()
check("削除できる", len(app.manual_boxes) == 3, len(app.manual_boxes))

while len(app.manual_boxes) > 1:
    app.remove_manual_send_box(app.manual_boxes[-1])
app.remove_manual_send_box(app.manual_boxes[0])
check("最後の1つは消せない", len(app.manual_boxes) == 1, len(app.manual_boxes))
check("消せない理由を伝える", any("1つ以上必要" in m for m in app.logs), app.logs[-1:])

while len(app.manual_boxes) < 3:
    app.add_manual_send_box()
app.update()

print("\n[4] 文字数の表示と上限の超過")
fill(app.manual_boxes[0], "あ" * 100)
app._refresh_manual_counts()
check("文字数を出す", app.manual_boxes[0]["count"].cget("text") == "100 / 250",
      app.manual_boxes[0]["count"].cget("text"))
check("上限内は灰色", app.manual_boxes[0]["count"].cget("text_color") == "gray")

fill(app.manual_boxes[0], "あ" * 251)
app._refresh_manual_counts()
check("超えたら赤くする",
      app.manual_boxes[0]["count"].cget("text_color") == A.App.MANUAL_OVER_COLOR)
check("欄の枠も赤くする",
      app.manual_boxes[0]["box"].cget("border_color") == A.App.MANUAL_OVER_COLOR)
check("超えている欄の番号を返す", app._manual_boxes_over_limit() == [1],
      app._manual_boxes_over_limit())

print("\n[5] 上限を超えたままでは送らない")
worker._manual_queue.clear()
app.logs.clear()
app.send_manual_all()
check("1件も積まない", worker._manual_queue == [], worker._manual_queue)
check("欄の中身を消さない", len(app.manual_boxes[0]["box"].get("1.0", "end-1c")) == 251)
check("どの欄が超えているか伝える",
      any("1番目の欄が上限" in m for m in app.logs), app.logs)

print("\n[6] まとめて送信は上から順に1通ずつ積む")
worker._manual_queue.clear()
app.logs.clear()
fill(app.manual_boxes[0], "1通目の本文")
fill(app.manual_boxes[1], "   ")          # 空の欄は飛ばされる
fill(app.manual_boxes[2], "3通目の本文")
app.send_manual_all()
check("空の欄を飛ばして順に積む",
      worker._manual_queue == ["1通目の本文", "3通目の本文"], worker._manual_queue)
check("送った欄は空になる",
      app.manual_boxes[0]["box"].get("1.0", "end-1c") == "",
      repr(app.manual_boxes[0]["box"].get("1.0", "end-1c")))
check("文字数表示も戻る", app.manual_boxes[0]["count"].cget("text") == "0 / 250",
      app.manual_boxes[0]["count"].cget("text"))

print("\n[7] Ctrl+Enterはその欄だけ送る")
worker._manual_queue.clear()
fill(app.manual_boxes[1], "この欄だけ")
# ⚠️ キーの出来事は、OSのフォーカスがこの窓にあるときだけ欄に届く。ほかの窓が前面だと focus_set では届かないことがある
#    （2026-10-17、全部のテストを流しているときに2回落ちた。別の窓に前面を取らせると 1/3 しか届かず、focus_force なら 3/3）
app.manual_boxes[1]["box"].focus_force()
app.update()
app.manual_boxes[1]["box"].event_generate("<Control-Return>")
app.update()
check("その欄だけ積まれる", worker._manual_queue == ["この欄だけ"], worker._manual_queue)

print("\n[8] 上限の設定")
app.manual_limit_entry.delete(0, "end")
app.manual_limit_entry.insert(0, "１００")     # 全角でも受け付ける
app.save_manual_char_limit()
check("全角の数字を受け付ける", app.get_manual_char_limit() == 100, app.get_manual_char_limit())
app.manual_limit_entry.delete(0, "end")
app.manual_limit_entry.insert(0, "あいう")
app.save_manual_char_limit()
check("数字でなければ元に戻す", app.get_manual_char_limit() == 100, app.get_manual_char_limit())
check("戻したことを伝える", any("数字で入力" in m for m in app.logs), app.logs[-1:])
app.manual_limit_entry.delete(0, "end")
app.manual_limit_entry.insert(0, "250")
app.save_manual_char_limit()

print("\n[9] スイッチの保存（説明文はメインタブにあるので test_gui_daily_task.py で見る）")
check("手入力送信タブのスイッチは、メインタブと同じ変数につながる",
      str(app.manual_auto_reply_switch.cget("variable")) == str(app.auto_reply_var))
app.auto_reply_var.set(False); app.on_auto_reply_toggle()
check("OFFにすると有効キーワードが空になる", db.get_active_keywords() == {})
app.auto_reply_var.set(True); app.on_auto_reply_toggle()
check("ONに戻すと有効キーワードが戻る", db.get_active_keywords() != {})

print("\n[10] 送信欄の有効・無効")
app._set_manual_send_enabled(False)
check("停止中は押せない", app.manual_send_all_btn.cget("state") == "disabled")
check("停止中は案内が出る", "監視を開始" in app.manual_send_hint.cget("text"))
app._set_manual_send_enabled(True)
check("監視中は押せる", app.manual_send_all_btn.cget("state") == "normal")
check("監視中は案内を消す", app.manual_send_hint.cget("text") == "")

print("\n[11] 欄の高さは中身の行数に合わせる（2026-12-10 本人「入力欄の1行分しか見えてない…1〜7と表示されている場合」）")


def shows_all(box):
    first, last = box._textbox.yview()
    return first <= 0.0 and last >= 1.0


def fit(entry):
    app.update()
    app._fit_manual_box(entry["box"])
    app.update()


box_entry = app.manual_boxes[0]
fill(box_entry, "\n".join(str(i) for i in range(1, 8)))
fit(box_entry)
check("7行入れたら7行とも見える（欄の中でスクロールしなくてよい）", shows_all(box_entry["box"]),
      box_entry["box"]._textbox.yview())
tall = box_entry["box"].winfo_height()
fill(box_entry, "")
fit(box_entry)
check("空にしたら元の低さに戻る", box_entry["box"].winfo_height() < tall / 2, (box_entry["box"].winfo_height(), tall))
fill(box_entry, "\n".join(str(i) for i in range(1, 41)))
fit(box_entry)
check("とても長いときは、上限の行数で止めて欄の中でスクロールする",
      not shows_all(box_entry["box"]) and box_entry["box"].winfo_height() < app.winfo_height(),
      (box_entry["box"]._textbox.yview(), box_entry["box"].winfo_height()))
fill(box_entry, "")
fit(box_entry)

print("\n[12] タブの見出しは押しやすい幅にする（2026-12-10 本人「AIの表記の狭さだとクリックしづらい」）")
import inspect
names = ["メイン", "キーワード", "手入力送信", "タイマー", "読み上げ", "AI", "設定"]
top = ctk.CTkToplevel(app)
top.geometry("650x200")
tabview = ctk.CTkTabview(top)
tabview.pack(fill="both", expand=True, padx=10, pady=10)
for n in names:
    tabview.add(n)
top.update()
buttons = tabview._segmented_button._buttons_dict
natural = {n: buttons[n].winfo_width() for n in names}
A.widen_tab_buttons(tabview)
top.update()
widened = {n: buttons[n].winfo_width() for n in names}
scale = buttons["AI"].winfo_width() / max(1, float(buttons["AI"].cget("width")))
check("「AI」は最低の幅まで広がる（前は文字の幅ぴったりで、ほかの3分の1ほどだった）",
      widened["AI"] >= A.TAB_BUTTON_MIN_WIDTH * scale - 1 and widened["AI"] > natural["AI"] * 2, (natural, widened))
check("文字の方が長い見出しは切れない（広がる前より狭くならない）",
      all(widened[n] >= natural[n] for n in names), (natural, widened))
check("どの見出しも、いちばん短いものの1.5倍以内に揃う", max(widened.values()) <= min(widened.values()) * 1.5, widened)
check("本物の画面でも、タブを作り終えたところで広げている",
      "widen_tab_buttons(self.tabview)" in inspect.getsource(A.App.build_ui))
top.destroy()

app.destroy()
print("\n" + "=" * 50)
if FAILS:
    print(f"FAILED {len(FAILS)}件: {FAILS}")
    sys.exit(1)
print("すべて通りました")
