# -*- coding: utf-8 -*-
"""
GRAVITYのタスク・ルーレットの画面部品（メインタブのボタン、設定タブの区画）が、
本物のコードのまま組み立って動くかを確かめる。実機は使わない（画面が一瞬出る）。

⚠️ ウィジェットを書き写して組み立ててはいけない（test_gui_widgets.py と同じ理由）。
   App の実装をそのまま借りて呼ぶこと。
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


class FakeWorker:
    """is_running / is_alive / start_job / stop だけを持つ、実機につながない代役"""

    def __init__(self, running=False):
        self.is_running = running
        self.alive = running
        self.started = []
        self.stopped = False
        self.forgotten = 0
        self.return_to_room = None      # 最後に始めた仕事で「終わったらルームに戻る」か
        self.outcome = None
        self.returned_to_room = False

    def is_alive(self):
        return self.alive

    def start_job(self, job, return_to_room=False):
        self.started.append(job)
        self.return_to_room = return_to_room
        self.is_running = self.alive = True
        return True

    def stop(self):
        self.stopped = True
        self.is_running = False

    def start(self, *coords):
        # 監視の開始（範囲の座標。範囲を選ばずに開始したときは全部 None）
        self.started.append(("monitor",) + coords)
        self.is_running = self.alive = True
        return True

    def forget_today(self):
        self.forgotten += 1


class Harness(ctk.CTk):
    """UIの組み立てだけを見るための器。検証したいメソッドは本物を借りる"""

    build_main_tab = A.App.build_main_tab
    _build_auto_reply_switch = A.App._build_auto_reply_switch
    _refresh_auto_reply_hint = A.App._refresh_auto_reply_hint
    on_auto_reply_toggle = A.App.on_auto_reply_toggle
    save_emulator_scroll_settings = A.App.save_emulator_scroll_settings
    on_scroll_swipe_selected = A.App.on_scroll_swipe_selected
    build_daily_task_section = A.App.build_daily_task_section
    save_daily_task_friend = A.App.save_daily_task_friend
    save_daily_task_text = A.App.save_daily_task_text
    on_daily_task_notify_toggle = A.App.on_daily_task_notify_toggle
    forget_daily_task_today = A.App.forget_daily_task_today
    start_gravity_job = A.App.start_gravity_job
    stop_gravity_job = A.App.stop_gravity_job
    _set_gravity_job_buttons = A.App._set_gravity_job_buttons
    _watch_gravity_job = A.App._watch_gravity_job
    start_monitoring = A.App.start_monitoring
    _begin_monitoring = A.App._begin_monitoring
    stop_monitoring = A.App.stop_monitoring
    _agent_tasks_ready = A.App._agent_tasks_ready
    _agent_run_tasks = A.App._agent_run_tasks
    _start_tasks_from_chat = A.App._start_tasks_from_chat
    _tasks_after_monitor_stopped = A.App._tasks_after_monitor_stopped
    _finish_tasks_from_chat = A.App._finish_tasks_from_chat
    _announce_tasks_result = A.App._announce_tasks_result
    CHAT_TASKS_STOP_WAIT_MS = A.App.CHAT_TASKS_STOP_WAIT_MS
    _chat_tasks = A.App._chat_tasks

    def __init__(self, db):
        super().__init__()
        self.geometry("900x700")
        self.db = db
        self.logs = []
        self.notices = []
        self.agent_runtime = None
        self.last_coords = None
        self.worker = FakeWorker()
        self.task_worker = FakeWorker()
        self.tab_main = ctk.CTkFrame(self)
        self.tab_main.pack(fill="both", expand=True)
        self.settings = ctk.CTkFrame(self)
        self.settings.pack(fill="both", expand=True)

    def append_log(self, m):
        self.logs.append(m)

    def _post_to_ui(self, callback):
        callback()

    def _show_gravity_notice(self, title, message):
        self.notices.append((title, message))

    # build_main_tab が組み立て時に参照するだけのもの。今回の検証には関係しない
    def copy_all_log(self): pass
    def copy_log_selection(self): pass
    def select_all_log(self): pass
    def clear_log_display(self): pass
    def on_log_filter_changed(self, value=None): pass
    def _show_log_context_menu(self, event): pass
    def _show_entry_context_menu(self, event): pass
    def on_emulator_auto_scroll_toggle(self): pass
    # start_monitoring が範囲選択に進んだら呼ばれる。ここまで来たら「止められなかった」
    def withdraw(self): self.logs.append("WITHDRAW")
    # _begin_monitoring が開始後に呼ぶもの。今回の検証には関係しない
    def _set_manual_send_enabled(self, enabled): pass
    def _watch_worker_state(self): pass


def state(button):
    return button.cget("state")


db = A.DatabaseManager(os.path.join(tempfile.mkdtemp(), "t.db"))
db.save_setting("daily_task_friend_name", "テストの相手さんです")
h = Harness(db)
h.build_main_tab()
h.build_daily_task_section(h.settings)
h.update()

print("■ メインタブのボタン")
check("「タスクをこなす」", h.daily_task_btn.cget("text") == "📋 タスクをこなす")
check("「ルーレットを回す」は別のボタン", h.roulette_btn.cget("text") == "🎡 ルーレットを回す（無料の1回）")
check("中止は最初は押せない", state(h.gravity_job_stop_btn) == "disabled")

print("■ キーワード自動返信のスイッチはメインタブにある（2026-12-10 本人「オンオフをメインでできるように」）")


def descendants(widget):
    out = []
    for child in widget.winfo_children():
        out.append(child)
        out.extend(descendants(child))
    return out


check("スイッチがメインタブの中にある", isinstance(h.auto_reply_switch, ctk.CTkSwitch)
      and h.auto_reply_switch in descendants(h.tab_main))
check("スイッチの文字は「キーワード自動返信」", h.auto_reply_switch.cget("text") == "キーワード自動返信")
check("保存されている状態（既定はON）で始まる", h.auto_reply_var.get() is True)
on_text = h.auto_reply_hint.cget("text")
h.auto_reply_var.set(False)
h.on_auto_reply_toggle()
off_text = h.auto_reply_hint.cget("text")
check("ONとOFFで説明が変わる", on_text != off_text and "キーワードタブ" in on_text, (on_text, off_text))
check("OFFのとき、キーワードタブの☑は保たれると伝える", "保たれ" in off_text, off_text)
check("OFFを保存し、有効なキーワードを空にする（監視は止めない）",
      db.get_setting(A.KEYWORD_AUTO_REPLY_SETTING) == "0" and db.get_active_keywords() == {})
check("OFFにしたことをログに出す", any("OFF にしました" in m for m in h.logs), h.logs[-1:])
h.auto_reply_var.set(True)
h.on_auto_reply_toggle()
check("ONに戻すと有効なキーワードが戻る", db.get_setting(A.KEYWORD_AUTO_REPLY_SETTING) == "1" and db.get_active_keywords() != {})

print("■ 監視中はタスクを始めない（同じ画面を操作して混ざるため）")
h.worker.is_running = True
h.start_gravity_job(A.GravityTaskWorker.JOB_TASKS)
check("始めていない", h.task_worker.started == [], h.task_worker.started)
check("理由をログに出す", any("監視中は実行できません" in m for m in h.logs), h.logs[-1:])
h.worker.is_running = False

print("■ タスクを始めると、終わるまでボタンが押せない")
h.start_gravity_job(A.GravityTaskWorker.JOB_TASKS)
check("タスクとして始めた", h.task_worker.started == [A.GravityTaskWorker.JOB_TASKS], h.task_worker.started)
check("タスクのボタンは押せない", state(h.daily_task_btn) == "disabled")
check("ルーレットのボタンも押せない", state(h.roulette_btn) == "disabled")
check("中止は押せる", state(h.gravity_job_stop_btn) == "normal")

print("■ タスクの実行中は監視を始めない")
h.start_monitoring()
check("範囲選択に進まない", "WITHDRAW" not in h.logs)
check("理由をログに出す", any("監視を始められません" in m for m in h.logs), h.logs[-1:])

print("■ 中止 → スレッドが終わったらボタンが戻る")
h.stop_gravity_job()
check("中止を伝えた", h.task_worker.stopped)
check("中止は二度押せない", state(h.gravity_job_stop_btn) == "disabled")
h.task_worker.alive = True
h._watch_gravity_job()
check("後片付け中はまだ戻さない", state(h.daily_task_btn) == "disabled")
h.task_worker.alive = False
h._watch_gravity_job()
check("終わったら戻る", state(h.daily_task_btn) == "normal" and state(h.roulette_btn) == "normal")

print("■ ルーレットは別の仕事として始まる")
h.task_worker = FakeWorker()
h.start_gravity_job(A.GravityTaskWorker.JOB_ROULETTE)
check("ルーレットとして始めた", h.task_worker.started == [A.GravityTaskWorker.JOB_ROULETTE], h.task_worker.started)
h.task_worker.is_running = h.task_worker.alive = False
h._watch_gravity_job()

print("■ 「チャット欄で自動開始」は範囲を選ばずに監視を始める（2026-10-15）")
check("ボタンがある", h.start_auto_btn.cget("text") == "▶ チャット欄で自動開始")
h.worker = FakeWorker()
h.logs.clear()
h.start_monitoring(auto=True)
check("範囲の座標なし（全部 None）で始める", h.worker.started == [("monitor", None, None, None, None)], h.worker.started)
check("範囲選択の画面に進まない", "WITHDRAW" not in h.logs, h.logs)
check("開始のボタンは押せなくなる", state(h.start_auto_btn) == "disabled" and state(h.start_btn) == "disabled")
h.worker = FakeWorker()

print("■ オーナーにチャットで「タスクして」と頼まれたとき（2026-10-24）")


class FakeRuntime:
    running = True

    def __init__(self):
        self.results = []

    def announce_tasks_result(self, kind):
        self.results.append(kind)


def pump_for(condition, seconds=3.0):
    import time as _t
    end = _t.time() + seconds
    while _t.time() < end and not condition():
        h.update()
        _t.sleep(0.05)
    return condition()


h.agent_runtime = FakeRuntime()
h.task_worker = FakeWorker()
h.worker = FakeWorker()
check("チャット欄を見ていなければ始めない（わけを返す）", h._agent_tasks_ready() == "チャット欄を見ていないから")
h.worker = FakeWorker(running=True)
db.save_setting("mumu_target_package", "anonymous.sns.community.gravity")
check("監視していれば始められる", h._agent_tasks_ready() is None, h._agent_tasks_ready())
h.task_worker = FakeWorker(running=True)
check("タスクの途中なら始めない", h._agent_tasks_ready() == "もうタスクをこなしている途中だよ")
h.task_worker = FakeWorker()
h.logs.clear()
h._agent_run_tasks()
check("監視を止める", h.worker.stopped, h.logs[-2:])
check("監視が止まりきるまでは、タスクを始めない（同じ画面を操作して混ざるため）", h.task_worker.started == [])
check("頼まれている間は、もう一度頼まれても始めない", h._agent_tasks_ready() == "もうタスクをこなしている途中だよ")
h.worker.alive = False
check("監視が止まったら、終わったらルームに戻るタスクとして始める",
      pump_for(lambda: h.task_worker.started == [A.GravityTaskWorker.JOB_TASKS]) and h.task_worker.return_to_room is True,
      (h.task_worker.started, h.task_worker.return_to_room))
h.task_worker.outcome, h.task_worker.returned_to_room = "done", True
h.task_worker.is_running = h.task_worker.alive = False
h._watch_gravity_job()
check("ルームに戻れたら、チャット欄で自動開始で監視を再開する", h.worker.started[-1:] == [("monitor", None, None, None, None)],
      h.worker.started)
check("AI が結果を言う（終わった）", h.agent_runtime.results == ["done"], h.agent_runtime.results)
check("ボタンは戻る", state(h.daily_task_btn) == "normal")

h.worker = FakeWorker(running=True)
h.task_worker = FakeWorker()
h._agent_run_tasks()
h.worker.alive = False
pump_for(lambda: h.task_worker.started != [])
h.task_worker.outcome, h.task_worker.returned_to_room = "stopped", False
h.task_worker.is_running = h.task_worker.alive = False
h._watch_gravity_job()
check("ルームに戻れなかったら、監視は再開しない（PCで知らせる）", h.worker.started == [] and h.notices
      and "ルームに戻れませんでした" in h.notices[-1][0], (h.worker.started, h.notices[-1:]))
check("AI も言わない（チャットに送れない）", h.agent_runtime.results == ["done"], h.agent_runtime.results)
check("次は頼まれたら始められる", h._agent_tasks_ready() == "チャット欄を見ていないから")

h.worker = FakeWorker(running=True)
h.task_worker = FakeWorker()
h.task_worker.start_job = lambda job, return_to_room=False: False
h._agent_run_tasks()
h.worker.alive = False
check("タスクを始められなかったら、監視に戻ってそう言う", pump_for(lambda: h.agent_runtime.results[-1:] == ["not_started"])
      and h.worker.started[-1:] == [("monitor", None, None, None, None)], (h.agent_runtime.results, h.worker.started))
h.task_worker = FakeWorker()
h.worker = FakeWorker()
h._watch_gravity_job()

print("■ 設定タブの区画")
check("送り先は保存した値が入っている", h.daily_task_friend_entry.get() == "テストの相手さんです")
check("文面の既定は「タスク」", h.daily_task_text_entry.get() == A.DEFAULT_DAILY_TASK_TEXT == "タスク")
check("お知らせの音は既定でON", h.daily_task_notify_var.get() is True)

h.daily_task_friend_entry.delete(0, "end")
h.daily_task_friend_entry.insert(0, "  別の人  ")
h.save_daily_task_friend()
check("送り先を保存（前後の空白は除く）", db.get_setting("daily_task_friend_name") == "別の人")

warnings = []
A.messagebox.showwarning = lambda *a, **k: warnings.append(a)
h.daily_task_text_entry.delete(0, "end")
h.save_daily_task_text()
check("空の文面は保存しない", db.get_setting("daily_task_text", "未保存") == "未保存" and warnings, warnings)
h.daily_task_text_entry.insert(0, "おはよう")
h.save_daily_task_text()
check("文面を保存", db.get_setting("daily_task_text") == "おはよう")

h.daily_task_notify_var.set(False)
h.on_daily_task_notify_toggle()
check("お知らせの音をOFFにできる", db.get_setting("daily_task_notify_sound") == "0")

print("■ エミュレータの自動スクロールの速さ（2026-11-12 本人「速度を指定設定保存できるように」→ 間隔となぞる速さの両方。"
      "2026-11-14 なぞる速さは選ぶ形・今より速く）")
check("最初は今まで通り（3秒ごと・なぞる速さ「ふつう（今まで）」）",
      (h.scroll_interval_entry.get(), h.scroll_swipe_menu.get()) == ("3", "ふつう（今まで）"),
      (h.scroll_interval_entry.get(), h.scroll_swipe_menu.get()))
check("なぞる速さは5つから選ぶ（速い順）", h.scroll_swipe_menu.cget("values")
      == ["とても速い", "速い", "ふつう（今まで）", "ゆっくり", "とてもゆっくり"], h.scroll_swipe_menu.cget("values"))
check("保存が無ければ、監視も今まで通りの速さ", A.load_scroll_settings(db) == (3.0, 0.2))
h.scroll_interval_entry.delete(0, "end")
h.scroll_interval_entry.insert(0, "１０")
h.scroll_swipe_menu.set("ゆっくり")
h.save_emulator_scroll_settings()
check("保存する（全角の数字も読む。ゆっくり＝0.5秒）",
      (db.get_setting(A.SCROLL_INTERVAL_SETTING), db.get_setting(A.SCROLL_SWIPE_SETTING)) == ("10", "0.5"),
      (db.get_setting(A.SCROLL_INTERVAL_SETTING), db.get_setting(A.SCROLL_SWIPE_SETTING)))
check("入力欄も保存した形に揃える", h.scroll_interval_entry.get() == "10", h.scroll_interval_entry.get())
check("監視が読む値も変わる", A.load_scroll_settings(db) == (10.0, 0.5))
check("保存したとログに出す", "10秒ごとに・なぞる速さ「ゆっくり」に設定しました" in h.logs[-1], h.logs[-1:])
# 今より速く（2026-11-14 本人「今以上に早くできるようにしてほしい」）: 0.2秒ごと・とても速い（0.05秒）まで
h.scroll_interval_entry.delete(0, "end")
h.scroll_interval_entry.insert(0, "0.2")
h.scroll_swipe_menu.set("とても速い")
h.scroll_swipe_menu._command("とても速い")          # 選んだときと同じく、選んだだけで保存する
check("選んだだけで保存する（0.2秒ごと・とても速い＝0.05秒）",
      (db.get_setting(A.SCROLL_INTERVAL_SETTING), db.get_setting(A.SCROLL_SWIPE_SETTING)) == ("0.2", "0.05"),
      (db.get_setting(A.SCROLL_INTERVAL_SETTING), db.get_setting(A.SCROLL_SWIPE_SETTING)))
check("0.5秒より短くすると MuMu の負担が増えると知らせる", "MuMu の負担が増えます" in h.logs[-1], h.logs[-1:])
warnings.clear()
for bad_interval in ("0.1", "0", "601", "はやく", ""):
    h.scroll_interval_entry.delete(0, "end")
    h.scroll_interval_entry.insert(0, bad_interval)
    h.save_emulator_scroll_settings()
check("間隔が範囲の外・数字でないものは保存せず知らせる",
      len(warnings) == 5 and A.load_scroll_settings(db) == (0.2, 0.05), (len(warnings), A.load_scroll_settings(db)))
# 間隔の欄が範囲の外・書きかけのまま、なぞる速さを選んだとき（2026-11-14 見直し: 何も保存せず、メニューは選んだ名前のままだった）
for typed, choice, seconds in (("0.1", "速い", "0.1"), ("", "ゆっくり", "0.5")):
    warnings.clear()
    h.scroll_interval_entry.delete(0, "end")
    h.scroll_interval_entry.insert(0, typed)
    h.scroll_swipe_menu._dropdown_callback(choice)     # 画面でメニューの項目を押したときと同じ
    check(f"間隔「{typed}」のまま「{choice}」を選ぶ: なぞる速さは保存し、間隔は保存済みのまま",
          (db.get_setting(A.SCROLL_INTERVAL_SETTING), db.get_setting(A.SCROLL_SWIPE_SETTING)) == ("0.2", seconds),
          (db.get_setting(A.SCROLL_INTERVAL_SETTING), db.get_setting(A.SCROLL_SWIPE_SETTING)))
    check(f"間隔「{typed}」のまま「{choice}」を選ぶ: 欄は保存済みの間隔に戻し、窓の警告は出さずにログで知らせる",
          h.scroll_interval_entry.get() == "0.2" and warnings == []
          and any(f"間隔「{typed}」は" in m for m in h.logs[-2:]) and f"なぞる速さ「{choice}」" in h.logs[-1],
          (h.scroll_interval_entry.get(), warnings, h.logs[-2:]))
h.scroll_swipe_menu.set("とても速い")
h.on_scroll_swipe_selected("とても速い")
db.save_setting(A.SCROLL_INTERVAL_SETTING, "壊れた値")
check("保存した間隔が壊れていたら、今まで通りの間隔", A.load_scroll_settings(db) == (3.0, 0.05))
# 前に「2秒かけてなぞる」（いちばん遅い。なぞる2秒のあいだ監視も止まる）を保存していた場合（2026-11-14 本人の設定）
db.save_setting(A.SCROLL_INTERVAL_SETTING, "0.5")
db.save_setting(A.SCROLL_SWIPE_SETTING, "2")
check("前に保存した「2秒かけて」は使わず、今まで通りの速さ（0.2秒）でなぞる", A.load_scroll_settings(db) == (0.5, 0.2))
# 画面は、読んだ秒をこれで名前にして出す（上の「最初は今まで通り」で、窓に出ることも確かめている）。
# ⚠️ 窓をもう1つ作って確かめない（CustomTkinter は、閉じた窓の後で動く処理が「invalid command name」と出る）
check("画面には「ふつう（今まで）」と出る", A.scroll_swipe_label(A.load_scroll_settings(db)[1]) == "ふつう（今まで）")

print("■ 今日の「済み」の記録を消すボタン")
check("ボタンがある", h.daily_task_forget_btn.cget("text") == "🔄 今日の「済み」の記録を消す")
h.task_worker = FakeWorker(running=True)
h.forget_daily_task_today()
check("実行中は消さない", h.task_worker.forgotten == 0 and any("実行中は" in m for m in h.logs), h.logs[-1:])
h.task_worker = FakeWorker()
h.forget_daily_task_today()
check("止まっているときは消す", h.task_worker.forgotten == 1 and any("記録を消しました" in m for m in h.logs),
      h.logs[-1:])

print("■ アプリのアイコン（窓・ダイアログ）")
icon = A.find_app_icon()
check("アイコンのファイルが見つかる", icon is not None and icon.endswith(A.APP_ICON_FILE), icon)
# ⚠️ CustomTkinterのダイアログは、作った0.2秒後に目印を見ずに既定のアイコンで上書きする（5.2.2）。
# Windowsでは .ico で付けたアイコンを wm_iconbitmap() で読み返せない（None になる）ので、
# iconbitmap が呼ばれた順を記録し、上書きの時間を過ぎた後で「最後に付いたもの」を見る。
import time


class RecordedToplevel(ctk.CTkToplevel):
    """
    iconbitmap が呼ばれた順を、窓を作った瞬間から記録するダイアログ。
    ⚠️ 作った後でメソッドを差し替えてはいけない。CTkToplevel は作る途中（タイトルバーの色を変えるところ）で
       自分で update() を呼ぶので、作るのに0.2秒以上かかると、0.2秒後の上書きが作る途中で先に走ってしまう。
       後から差し替えた記録には何も残らず、ときどき失敗していた（2026-10-15。記録が [] のまま）
    """

    def __init__(self, *args, **kwargs):
        self.icon_calls = []
        super().__init__(*args, **kwargs)

    def iconbitmap(self, bitmap=None, default=None):
        self.icon_calls.append(bitmap)
        return super().iconbitmap(bitmap, default)

def pump_until(condition, timeout=5.0):
    """
    条件がそろうまで画面の処理を回す。
    ⚠️ 決まった秒数だけ回すと、1回の update() が長引いたときに0.2秒後の上書きより先に終わり、
    たまたま失敗する（実際に1度起きた）。上書きと付け直しが起きたのを見てから止める。
    """
    end = time.time() + timeout
    while time.time() < end and not condition():
        h.update()
        time.sleep(0.02)

plain = RecordedToplevel(h)
plain_calls = plain.icon_calls
dialog = RecordedToplevel(h)
dialog_calls = dialog.icon_calls
A.App._apply_window_icon(dialog)
# 対策したダイアログは「付ける → 既定のアイコンに上書きされる → 付け直す」の3回呼ばれるはず
# （作るのが遅いと「上書き → 付ける → 付け直す」の順になる。どちらでも、最後はアプリのアイコン）
pump_until(lambda: plain_calls and len(dialog_calls) >= 3)
# 付け直した後に、さらに上書きされないことも見る
settle = time.time() + 0.5
pump_until(lambda: time.time() >= settle)
check("何もしないダイアログは、既定のアイコンに上書きされる（この対策が要る理由）",
      bool(plain_calls) and "CustomTkinter" in str(plain_calls[-1]), plain_calls)
check("アイコンを付けたダイアログは、上書きの後もアプリのアイコンのまま",
      bool(dialog_calls) and dialog_calls[-1] == icon, dialog_calls)
plain.destroy()
dialog.destroy()

h.destroy()
print()
if FAILS:
    print(f"失敗 {len(FAILS)} 件: {FAILS}")
    sys.exit(1)
print("すべて成功")
