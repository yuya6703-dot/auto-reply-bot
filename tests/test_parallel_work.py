# -*- coding: utf-8 -*-
"""
メインモニターで別の作業をしながら、サブモニターの MuMu で「チャット欄で自動開始」を任せる（2026-12-10 本人
「同時並行でできるようにしたい」。困っていたこと: 送られない・止まる／返信が遅い／別の画面が開く）。

本人の記録（12/8〜12/10）で分かったこと:
- MuMu の「フレームレートを動的に調整」が ON（後ろにある窓は1秒5回）。メインモニターで作業していると MuMu の中の画面の
  刻みが 5Hz に落ち（dumpsys display: mActiveRenderFrameRate=5.0）、押してから文字が入るまで 2〜3秒 → 9〜16秒になる時間帯があった
- つなぎ直しのとき、自動開始（範囲を選ばない）でも範囲を選んだときの計算をして必ず落ち、「再接続に失敗」と数えていた（6回）
- ルームの入力欄(etText)が読めなかった回に、下半分の「押せる横長の枠」（チャット欄の名前の行）を押してプロフィールを開いていた
- 送る途中で「当選者」の OK ダイアログが出て入力のシートを隠し、その返信は送れていなかった（3回）

⚠️ 実機には触らない。にせの MuMu で確かめる。
"""
import json, os, re, sys, tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "files"))
import auto_reply_app as A

FAILS = []
GRAVITY = "anonymous.sns.community.gravity"


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if not cond else ""))
    if not cond:
        FAILS.append(name)


A.time.sleep = lambda seconds: None


def new_db():
    db = A.DatabaseManager(os.path.join(tempfile.mkdtemp(), "t.db"))
    db.save_setting("mumu_target_package", GRAVITY)
    return db


def new_worker(db=None):
    logs = []
    w = A.AutoReplyWorker(db or new_db(), logs.append)
    w._target_display = "2"
    w.is_running = True
    w._clipboard_paste_available = False
    w._check_after_action = lambda d, what: None
    w._close_keyboard_if_open = lambda d: None
    w.SEND_BUTTON_WAIT = 0.3        # 本物は3秒。にせの MuMu は待たずに読めるので短くする
    w.ROOM_INPUT_WAIT = 0.2
    return w, logs


def node(rid="", text="", bounds="[0,0][10,10]", cls="android.widget.TextView", clickable=False, focused=False,
         package=GRAVITY, children=""):
    esc = text.replace("&", "&amp;").replace('"', "&quot;").replace("\n", "&#10;")
    rid_attr = f"{package}:id/{rid}" if rid else ""
    head = (f'<node class="{cls}" resource-id="{rid_attr}" text="{esc}" package="{package}" display-id="2" '
            f'bounds="{bounds}" clickable="{str(clickable).lower()}" focused="{str(focused).lower()}"')
    return f"{head}>{children}</node>" if children else f"{head} />"


# ----------------------------------------------------------------------
print("■ MuMu の「フレームレートを動的に調整」を読む（読むだけ。設定は変えない）")
of = A.MuMuController.background_frame_limit_of
check("ON・上限5・ふだん30 なら 5", of({"dynamic_adjust_frame_rate": "true", "dynamic_low_frame_rate_limit": "5",
                                    "max_frame_rate": "30"}) == 5)
check("OFF なら None", of({"dynamic_adjust_frame_rate": "false", "dynamic_low_frame_rate_limit": "5",
                         "max_frame_rate": "30"}) is None)
check("上限がふだんと同じ（下がらない）なら None", of({"dynamic_adjust_frame_rate": "true",
                                             "dynamic_low_frame_rate_limit": "30", "max_frame_rate": "30"}) is None)
check("読めない値なら None", of({"dynamic_adjust_frame_rate": "true", "dynamic_low_frame_rate_limit": "?"}) is None)
check("中身が無ければ None", of(None) is None)

mumu = A.MuMuController()
mumu.resolve_index = lambda index=None, use_cache=True: "1"
calls = []
mumu._run = lambda args, timeout=30: calls.append(list(args)) or json.dumps(
    {"dynamic_adjust_frame_rate": "true", "dynamic_low_frame_rate_limit": "5", "max_frame_rate": "30"})
check("MuMuManager には setting -v 番号 -a で聞く（値を書き込む -val は使わない）",
      mumu.background_frame_limit() == 5 and calls == [["setting", "-v", "1", "-a"]], calls)
mumu._run = lambda args, timeout=30: '{"errcode": -1, "errmsg": "player not running"}'
check("MuMuManager がエラーを返したら None", mumu.background_frame_limit() is None)


class FakeMuMu:
    """_prepare_mumu が使う MuMuController の代わり"""

    def __init__(self, low):
        self.low, self.asked = low, 0

    def is_available(self):
        return True

    def get_info(self, index=None):
        return {"index": "1", "is_android_started": True, "player_state": "start_finished", "adb_port": 16416}

    is_android_ready = staticmethod(A.MuMuController.is_android_ready)
    get_adb_address = staticmethod(A.MuMuController.get_adb_address)

    def background_frame_limit(self, index=None):
        self.asked += 1
        return self.low


w, logs = new_worker()
w.mumu = FakeMuMu(5)
w._prepare_mumu()
w._prepare_mumu()                      # つなぎ直し
hint = [m for m in logs if "フレームレートを動的に調整" in m]
check("ON なら、始めるときに1回だけ知らせる（つなぎ直しのたびには出さない）", len(hint) == 1 and w.mumu.asked == 1, (hint, w.mumu.asked))
check("知らせに、遅くなる速さ（1秒5回）と、OFF にすればよいことが入っている",
      hint and "1秒5回" in hint[0] and "OFF" in hint[0], hint)
w, logs = new_worker()
w.mumu = FakeMuMu(None)
w._prepare_mumu()
check("OFF なら何も出さない", not any("フレームレート" in m for m in logs), logs)


# ----------------------------------------------------------------------
print("■ つなぎ直し: 自動開始（範囲を選ばない）でも、つなぎ直せたら続ける（2026-12-09 の記録: 毎回「再接続に失敗」）")
with open(os.path.join(_HERE, "fixtures", "voiceroom_guest.xml"), encoding="utf-8") as f:
    GUEST = f.read()


class FlakyRoom:
    """本物のルームの画面（伏せ字）を返す。fail_at 回目の読み取りだけ、つながりが切れたことにする。rounds 回で監視を止める"""

    def __init__(self, worker, fail_at=None, rounds=8):
        self.worker, self.fail_at, self.rounds, self.reads = worker, fail_at, rounds, 0

    def dump_hierarchy(self, compressed=True):
        self.reads += 1
        if self.reads == self.fail_at:
            raise RuntimeError("device offline")
        if self.reads > self.rounds:
            self.worker.is_running = False
        return GUEST

    def window_size(self):
        return 540, 960


def run_auto_monitor_with_drop():
    w, logs = new_worker()
    rooms = []

    def connect():
        rooms.append(FlakyRoom(w, fail_at=3 if not rooms else None))
        return rooms[-1]
    w._connect_to_emulator = connect
    w._warn_if_target_app_not_foreground = lambda d: None
    w._perform_initial_scan = lambda d, a, b: None
    w._auto_dismiss_dialog = lambda d, all_nodes, xml_dump: False
    w._watch_foreground_change = lambda d: None
    w._scroll_down = lambda *a, **k: None
    w._execute_reply = lambda *a, **k: (0, True)
    # 範囲を選んだときの計算は、本物のまま（PC の窓は読まない: 窓が見つからない・画面は 1536x864 として計算させる）
    A.gw.getAllWindows = lambda: []
    A.pyautogui.size = lambda: (1536, 864)
    w._run_monitor(None, None, None, None)
    return w, logs, rooms


w, logs, rooms = run_auto_monitor_with_drop()
check("つながりが切れたら、つなぎ直す", len(rooms) == 2, len(rooms))
check("つなぎ直せたら「再接続に成功」として続ける", any("再接続に成功しました" in m for m in logs),
      [m for m in logs if "再接続" in m])
check("「再接続に失敗」と数えない（範囲を選んだときの計算に None を渡して落ちない）",
      not any("再接続に失敗" in m for m in logs), [m for m in logs if "再接続" in m])
check("つなぎ直したあとも読み続ける（自動停止しない）", rooms[-1].reads > 3 and not any("自動停止" in m for m in logs),
      (rooms[-1].reads, logs[-3:]))


# ----------------------------------------------------------------------
print("■ GRAVITY の音声ルームでは、入力欄(etText)だけを押す（2026-12-10 21:11・21:35: 名前の行を押してプロフィールが開いた）")
NAME_ROW = node(rid="shimmerTextView", text="伏せ字7", bounds="[100,700][437,740]", clickable=True)   # 下半分・横長・押せる
BAR = node(rid="etText", text="メッセージを送信", bounds="[21,884][238,931]", cls="android.widget.EditText", clickable=True)


class TapRoom:
    """dump_hierarchy は screens を順に返す（最後を繰り返す）。押した座標を覚える"""

    def __init__(self, screens):
        self.screens, self.reads, self.taps = screens, 0, []

    def dump_hierarchy(self, compressed=True):
        self.reads += 1
        return self.screens[min(self.reads - 1, len(self.screens) - 1)]

    def shell(self, command):
        hit = re.findall(r"tap (\d+) (\d+)", str(command))
        if hit:
            self.taps.append(tuple(map(int, hit[0])))
        return type("R", (), {"output": ""})()

    def window_size(self):
        return 540, 960


def screen(*nodes):
    return '<hierarchy>' + "".join(nodes) + '</hierarchy>'


no_bar = screen(NAME_ROW)
w, logs = new_worker()
room = TapRoom([no_bar])
nodes = w.re_node.findall(no_bar)
check("入力欄が見当たらなければ、何も押さずに「送れなかった」と返す",
      w._find_and_tap_input(room, nodes, 480, all_nodes=nodes) is False and room.taps == [], room.taps)
check("名前の行（押せる横長の枠）は押さない", (268, 720) not in room.taps)
check("押さなかったとログに出す", any("何も押しませんでした" in m for m in logs), logs[-2:])
check("読み直してから決める（読んだ画面が古いことがある）", room.reads >= 1, room.reads)

w, logs = new_worker()
room = TapRoom([no_bar, screen(NAME_ROW, BAR)])
check("読んだ画面が古くて入力欄が無くても、読み直して見つかればそれを押す",
      w._find_and_tap_input(room, nodes, 480, all_nodes=nodes) is True and room.taps == [(129, 907)], room.taps)

w, logs = new_worker()
room = TapRoom([screen(NAME_ROW, BAR)])
with_bar = w.re_node.findall(screen(NAME_ROW, BAR))
check("（ふだん: 入力欄が見えていれば、読み直さずにすぐ押す）",
      w._find_and_tap_input(room, with_bar, 480, all_nodes=with_bar) is True and room.taps == [(129, 907)]
      and room.reads == 0, (room.taps, room.reads))

OTHER = "com.example.chat"
w, logs = new_worker()
w.db.save_setting("mumu_target_package", OTHER)
row = node(text="ここをタップして入力", bounds="[100,700][437,740]", clickable=True, package=OTHER)
other_nodes = w.re_node.findall(screen(row))
room = TapRoom([screen(row)])
check("（GRAVITY でないアプリは今まで通り: 下半分の入力らしい枠を押す）",
      w._find_and_tap_input(room, other_nodes, 480, all_nodes=other_nodes) is True and room.taps == [(268, 720)],
      room.taps)


# ----------------------------------------------------------------------
print("■ 「送る」を待っているあいだに「当選者」の OK ダイアログが出たら、閉じてから送る（2026-12-08・09・10 の記録 3回）")
TEXT = "年齢:\nよろしくお願いします"


class DialogDuringSend:
    """
    文を入れると、入力のシート（etText と「送る」）の上に「当選者」のダイアログ（OK）が出ている。
    OK を押すとダイアログが閉じて、シートの「送る」が押せるようになる
    """

    def __init__(self):
        self.field, self.dialog, self.sent, self.ok_taps = "", True, [], 0

    def __call__(self, **selector):
        room = self

        class Field:
            def set_text(self, text, timeout=None):
                room.field = text or ""

            def clear_text(self, timeout=None):
                room.field = ""
        return Field()

    def dump_hierarchy(self, compressed=True):
        sheet = (node(rid="design_bottom_sheet", bounds="[0,884][540,960]")
                 + node(rid="etText", text=self.field or "メッセージを送信", bounds="[147,896][433,948]",
                        cls="android.widget.EditText", focused=not self.dialog))
        if self.dialog:
            dialog = node(rid="dialogRoot", bounds="[60,300][480,600]", children=(
                node(text="当選者", bounds="[100,330][440,380]")
                + node(text="OK", bounds="[200,520][340,580]", cls="android.widget.Button", clickable=True)))
            return screen(node(rid="content", bounds="[0,0][540,960]", children=sheet + dialog))
        send = node(rid="btnSend", text="送る", bounds="[433,904][511,941]", clickable=True)
        return screen(node(rid="content", bounds="[0,0][540,960]", children=sheet + send))

    def shell(self, command):
        hit = re.findall(r"tap (\d+) (\d+)", str(command))
        if hit:
            x, y = map(int, hit[0])
            if self.dialog and 200 <= x <= 340 and 520 <= y <= 580:
                self.dialog, self.ok_taps = False, self.ok_taps + 1
            elif not self.dialog and 433 <= x <= 511 and 904 <= y <= 941:
                self.sent.append(self.field)
                self.field = ""
        return type("R", (), {"output": ""})()

    def window_size(self):
        return 540, 960


db = new_db()
db.save_setting("auto_ok_enabled", "1")
w, logs = new_worker(db)
room = DialogDuringSend()
check("ダイアログを閉じてから「送る」で送る", w._send_reply(room, TEXT) is True and room.sent == [TEXT], (room.sent, logs[-4:]))
check("閉じたのは1回（OK を押し続けない）", room.ok_taps == 1, room.ok_taps)

db = new_db()                          # 「目印のダイアログを自動で閉じる」が OFF
w, logs = new_worker(db)
room = DialogDuringSend()
check("（自動で閉じる設定が OFF なら、ダイアログは押さない。送れなかったと返す）",
      w._send_reply(room, TEXT) is False and room.ok_taps == 0 and room.sent == [], (room.ok_taps, room.sent))


print()
if FAILS:
    print(f"失敗 {len(FAILS)} 件")
    sys.exit(1)
print("すべて成功")
