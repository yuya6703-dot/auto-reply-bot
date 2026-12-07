# -*- coding: utf-8 -*-
"""
入力欄へ文字を入れる・消すのを速くした（2026-10-16 本人「応答遅いの気になる」）。

【分かったこと】MuMu は uiautomator2 の文字入力（AdbKeyboard）への切り替えを止める（2026-10-14 の記録: MuMuIMETrace: ime shell BLOCKED）。
d.clear_text() と d.send_keys() は先にその切り替えを5秒待ち、3回やり直してから、
- send_keys は「今選ばれている部品に直接入れる」やり方に切り替わって入る（約9秒）
- clear_text は代わりが無く、例外で終わる（約8秒）
送る1回あたり約17秒を捨てていた（実際のログ: 入力欄を押してから送るまで19秒）。

【直し方】はじめから今選ばれている部品を直接さわる（d(focused=True).set_text / clear_text）。入らなかったときだけ前のやり方。
⚠️ 実機には触らない。にせの端末で、遅いやり方を呼ばないことと、入らないときに前のやり方へ戻ることを確かめる。
"""
import os, re, sys, tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "files"))
import auto_reply_app as A

FAILS = []
GRAVITY = "anonymous.sns.community.gravity"


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  {detail}" if not cond else ""))
    if not cond:
        FAILS.append(name)


class FocusedField:
    """d(focused=True) の代わり"""

    def __init__(self, device):
        self.device = device

    def set_text(self, text, timeout=None):
        self.device.calls.append("focused.set_text")
        if self.device.direct_broken:
            raise RuntimeError("UiObjectNotFoundError")
        if not self.device.direct_ignored:
            self.device.field = text or ""

    def clear_text(self, timeout=None):
        self.device.calls.append("focused.clear_text")
        if self.device.direct_broken:
            raise RuntimeError("UiObjectNotFoundError")
        self.device.field = ""


class FakeRoomInput:
    """音声ルームの入力のシートが開いた画面（入力欄と「送る」）。遅いやり方を呼んだら記録する"""

    def __init__(self, field="前の文字", direct_broken=False, direct_ignored=False):
        self.field = field
        self.calls = []
        self.direct_broken = direct_broken      # 部品を直接さわれない
        self.direct_ignored = direct_ignored    # さわれるが、文字が入らない
        self.sent = []

    def __call__(self, **selector):
        assert selector == {"focused": True}, selector
        return FocusedField(self)

    # --- 遅いやり方（MuMu では約8〜9秒） ---
    def clear_text(self):
        self.calls.append("d.clear_text")
        raise RuntimeError("AdbBroadcastError")

    def send_keys(self, text):
        self.calls.append("d.send_keys")
        self.field = text

    def set_clipboard(self, text, label=None):
        raise RuntimeError("java.lang.SecurityException")

    def shell(self, command):
        if "input" in str(command) and "tap" in str(command):
            self.sent.append(self.field)
            self.field = ""
        return type("R", (), {"output": ""})()

    def dump_hierarchy(self, compressed=True):
        shown = self.field.replace("&", "&amp;").replace('"', "&quot;").replace("\n", "&#10;") or "メッセージを送信"
        return ('<hierarchy>'
                f'<node class="android.widget.EditText" resource-id="{GRAVITY}:id/etText" text="{shown}" '
                f'package="{GRAVITY}" display-id="2" bounds="[147,896][433,948]" focused="true" />'
                f'<node class="android.widget.TextView" resource-id="{GRAVITY}:id/btnSend" text="送る" '
                f'package="{GRAVITY}" display-id="2" bounds="[433,904][511,941]" clickable="true" />'
                '</hierarchy>')

    def window_size(self):
        return 540, 960


def worker():
    w = A.AutoReplyWorker(A.DatabaseManager(os.path.join(tempfile.mkdtemp(), "t.db")), lambda m: None)
    w.db.save_setting("mumu_target_package", GRAVITY)
    w._target_display = "2"
    w._clipboard_paste_available = False      # この MuMu では貼り付けが使えない（分かったあとの状態）
    w._check_after_action = lambda d, what: None
    return w


A.time.sleep = lambda seconds: None
TEXT = "テストさん、おはよう。\n今起きたよ😊"

print("■ 入れる: 遅いやり方を呼ばない")
d = FakeRoomInput(field="")
w = worker()
check("入ったと返す", w._type_reply_text(d, TEXT) is True)
check("今選ばれている部品に直接入れる（改行もそのまま）", d.field == TEXT, repr(d.field))
check("d.send_keys（約9秒）を呼ばない", "d.send_keys" not in d.calls, d.calls)

print("■ 消す: 遅いやり方を呼ばない")
d = FakeRoomInput(field="前に打ちかけた文字")
w._clear_input(d)
check("入力欄が空になる", d.field == "", repr(d.field))
check("d.clear_text（約8秒・しかも失敗）を呼ばない", "d.clear_text" not in d.calls, d.calls)

print("■ 送る（消す → 入れる → 「送る」）の全体")
d = FakeRoomInput(field="前に打ちかけた文字")
w = worker()
check("送れたと返す", w._send_reply(d, TEXT) is True)
check("送った文は、前の文字が混ざらず、入れた文だけ", d.sent == [TEXT], d.sent)
check("遅いやり方を1回も呼ばない", not any(c.startswith("d.") for c in d.calls), d.calls)

print("■ 入力のシート（「送る」）が遅れて開くとき（2026-12-07 本人「キーワードの自動貼り付けが途中で止まる」）")
# 実機: 下の入力欄に文を入れると、GRAVITY は少し遅れて入力のシートを開く（ふだん約0.4秒。MuMu が重いと数秒）。
# 以前は0.4秒後に1回だけ「送る」を探し、間に合わないとエンターキーに頼っていた。エンターは今選ばれている部品を押すので、
# 入力欄でない部品が選ばれているとそれを押す（12/7: プロフィール CenterActivity が開き、文は送られずに残った）。
# 下の欄の文が、開いたシートの欄に引き継がれないこともある（2026-10-24 の記録）


class SlowSheetRoom:
    """
    音声ルームの下の入力欄（「送る」は無い）。文を入れると、読み取り sheet_after 回ぶんあとに入力のシートが開く
    （None なら開かない）。carry=False なら、シートの欄は空で開く（文が引き継がれない）。focus は今選ばれている部品
    （"bar"=下の入力欄・"avatar"=入力欄でない部品）。エンターを押すと: 入力欄でない部品が選ばれていれば、それを押して別の画面を開く。
    入力欄が選ばれていれば、enter="other" なら別の画面・"send" なら送る・None なら何も起きない
    """

    def __init__(self, sheet_after=3, carry=True, focus="bar", enter=None):
        self.sheet_after, self.carry, self.focus, self.enter = sheet_after, carry, focus, enter
        self.bar, self.sheet, self.sheet_open, self.other = "", "", False, False
        self.countdown = None
        self.keys, self.sent = [], []

    def __call__(self, **selector):
        room = self

        class Field:
            def set_text(self, text, timeout=None):
                if room.other or (room.focus != "bar" and not room.sheet_open):
                    raise RuntimeError("UiObjectNotFoundError")
                if room.sheet_open:
                    room.sheet = text or ""
                else:
                    room.bar = text or ""
                    if text and room.sheet_after is not None and room.countdown is None:
                        room.countdown = room.sheet_after

            def clear_text(self, timeout=None):
                if room.sheet_open:
                    room.sheet = ""
                elif room.focus == "bar":
                    room.bar = ""
        return Field()

    def dump_hierarchy(self, compressed=True):
        if self.countdown is not None:
            self.countdown -= 1
            if self.countdown <= 0 and not self.sheet_open:
                self.countdown, self.sheet_open = None, True
                self.sheet = self.bar if self.carry else ""
        if self.other:
            return (f'<hierarchy><node class="android.widget.TextView" resource-id="{GRAVITY}:id/tvName" text="プロフィール" '
                    f'package="{GRAVITY}" display-id="2" bounds="[0,100][540,160]" /></hierarchy>')
        esc = lambda s: s.replace("&", "&amp;").replace('"', "&quot;").replace("\n", "&#10;") or "メッセージを送信"
        if self.sheet_open:
            return ('<hierarchy>'
                    f'<node resource-id="{GRAVITY}:id/design_bottom_sheet" package="{GRAVITY}" display-id="2" bounds="[0,884][540,960]" />'
                    f'<node class="android.widget.EditText" resource-id="{GRAVITY}:id/etText" text="{esc(self.sheet)}" '
                    f'package="{GRAVITY}" display-id="2" bounds="[147,896][433,948]" focused="true" />'
                    f'<node class="android.widget.TextView" resource-id="{GRAVITY}:id/btnSend" text="送る" '
                    f'package="{GRAVITY}" display-id="2" bounds="[433,904][511,941]" clickable="true" /></hierarchy>')
        return ('<hierarchy>'
                f'<node class="android.widget.EditText" resource-id="{GRAVITY}:id/etText" text="{esc(self.bar)}" '
                f'package="{GRAVITY}" display-id="2" bounds="[21,884][238,931]" focused="{str(self.focus == "bar").lower()}" '
                'clickable="true" />'
                f'<node class="android.widget.ImageView" resource-id="{GRAVITY}:id/ivPortrait" text="" package="{GRAVITY}" '
                f'display-id="2" bounds="[460,40][520,100]" clickable="true" focused="{str(self.focus == "avatar").lower()}" />'
                '</hierarchy>')

    def shell(self, command):
        command = str(command)
        if "keyevent 66" in command:
            self.keys.append(66)
            if self.focus != "bar" or self.enter == "other":
                self.other = True              # 選ばれていた部品を押して、別の画面が開いた
            elif self.enter == "send":
                self.sent.append(self.bar)
                self.bar = ""
        elif "tap" in command and self.sheet_open:
            x, y = map(int, re.findall(r"tap (\d+) (\d+)", command)[0])
            if 433 <= x <= 511 and 904 <= y <= 941:
                self.sent.append(self.sheet)
                self.sheet, self.sheet_open = "", False
        return type("R", (), {"output": ""})()

    def window_size(self):
        return 540, 960


def logged_worker():
    logs = []
    w = A.AutoReplyWorker(A.DatabaseManager(os.path.join(tempfile.mkdtemp(), "t.db")), logs.append)
    w.db.save_setting("mumu_target_package", GRAVITY)
    w._target_display = "2"
    w._clipboard_paste_available = False
    w._check_after_action = lambda d, what: None
    w._close_keyboard_if_open = lambda d: None
    return w, logs


d = SlowSheetRoom(sheet_after=6)
w, logs = logged_worker()
check("シートが遅れて開いても、出るまで待って「送る」で送る", w._send_reply(d, TEXT) is True and d.sent == [TEXT], (d.sent, logs[-3:]))
check("エンターキーには頼らない", d.keys == [], d.keys)

d = SlowSheetRoom(sheet_after=2, carry=False)
w, logs = logged_worker()
check("開いたシートの欄に文が引き継がれなかったら、入れ直してから送る（空のまま送らない）",
      w._send_reply(d, TEXT) is True and d.sent == [TEXT], (d.sent, logs[-3:]))
check("入れ直したとログに出す", any("入れ直します" in m for m in logs), logs[-4:])

d = SlowSheetRoom(sheet_after=None, focus="avatar")
w, logs = logged_worker()
w._set_focused_text = lambda dd, text: setattr(d, "bar", text) or True     # 下の欄に文は入った（選ばれているのは別の部品）
check("シートが開かず、入力欄でない部品が選ばれていたら、エンターキーは押さない（その部品を押して別の画面を開かない）",
      w._send_reply(d, TEXT) is False and d.keys == [] and not d.other, (d.keys, d.other, logs[-3:]))
check("押さなかったとログに出す", any("エンターキーは押しませんでした" in m for m in logs), logs[-3:])

d = SlowSheetRoom(sheet_after=None, focus="bar", enter="other")
w, logs = logged_worker()
check("入力欄が選ばれていてエンターを押したが、別の画面になったら、送れたことにしない",
      w._send_reply(d, TEXT) is False and d.keys == [66] and d.sent == [], (d.keys, d.sent, logs[-3:]))

d = SlowSheetRoom(sheet_after=None, focus="bar", enter="send")
w, logs = logged_worker()
check("（入力欄が選ばれていて、エンターで送れてルームのままなら、送れたことにする）",
      w._send_reply(d, TEXT) is True and d.keys == [66] and d.sent == [TEXT], (d.keys, d.sent, logs[-3:]))

print("■ 直接さわれないとき・入らないときは、前のやり方へ戻る")
d = FakeRoomInput(field="", direct_broken=True)
w = worker()
check("部品が見つからなければ d.send_keys で入れる", w._type_reply_text(d, TEXT) is True and d.calls[-1] == "d.send_keys"
      and d.field == TEXT, d.calls)
d = FakeRoomInput(field="", direct_ignored=True)
check("直接入れても文字が入らなければ d.send_keys で入れる", w._type_reply_text(d, TEXT) is True and d.calls[-1] == "d.send_keys"
      and d.field == TEXT, d.calls)
d = FakeRoomInput(field="消せない文字", direct_broken=True)
w._clear_input(d)
check("消すのに失敗しても止まらない（そのあとの入れ方が中身を置き換える）", d.calls == ["focused.clear_text"], d.calls)

print("■ メンションは、文を入れてからアイコンをダブルタップし、そのまま送る（2026-10-22 実機で確かめた順番）")
# 本人「メンションを文字入力じゃなくてアイコンダブルタップにしてって言ったのに改善してない」「アイコンダブルタップしたらアプリ側で
# 自動で文字入力されるのよ」。10/22 まではダブルタップのあとに「@名前 ＋文」で入力欄を丸ごと入れ直していて、青いメンションが
# ただの文字になっていた。実機: 下の入力欄に「てすと」→ ダブルタップ → シートが開いて「てすと@名前.. 」（文の後ろに本物のメンション）
with open(os.path.join(_HERE, "fixtures", "voiceroom_guest.xml"), encoding="utf-8") as f:
    ROOM = f.read()


class FakeMentionRoom:
    """音声ルーム。下の入力欄に文を入れられ、アイコンをダブルタップ（2回のタップを1回の shell で）すると、
    GRAVITY がシートを開いて文の後ろに「@名前 」を付ける。シートの「送る」で送る"""

    def __init__(self, inserts=True, opens_page=False, sheet_open=False, extra_input=False, shift_after_text=False,
                 fail_first=False, wrong_person=False, sheet_on_text=False, sheet_sticks=False):
        self.commands, self.calls, self.sent = [], [], []
        self.inserts, self.opens_page, self.sheet_open, self.extra_input = inserts, opens_page, sheet_open, extra_input
        self.shift_after_text, self.fail_first, self.wrong_person = shift_after_text, fail_first, wrong_person
        # 2026-10-24 実機: 下の入力欄に文を入れると、フォーカスが入ってキーボードと入力のシートが開く（10/22 は開かなかった）
        self.sheet_on_text, self.sheet_sticks = sheet_on_text, sheet_sticks
        self.page = False
        self.field = ""
        self.text_set = False
        self.double_taps = 0

    def icon(self):
        """その人のアイコンの真ん中（文を入れたあとにチャット欄が動く画面では、下へずれる）"""
        return (49, 706) if (self.shift_after_text and self.text_set) else (49, 646)

    def __call__(self, **selector):
        room = self

        class Field:
            def set_text(self, text, timeout=None):
                room.calls.append(("set_text", dict(selector), text))
                room.field = text or ""
                room.text_set = room.text_set or bool(text)
                if room.sheet_on_text and text and not room.sheet_open:
                    room.sheet_open = True
                return True

            def clear_text(self, timeout=None):
                room.calls.append(("clear_text", dict(selector)))
                room.field = ""
        return Field()

    def shell(self, command):
        command = str(command)
        self.commands.append(command)
        self.calls.append(("shell", command))
        taps = re.findall(r"input -d 2 tap (\d+) (\d+)", command)
        if len(taps) == 2 and taps[0] == taps[1] and "; sleep" in command and "&" not in command:   # 順番に2回（ダブルタップ）
            self.double_taps += 1
            if self.sheet_open:
                # シートが開いていると、1回目はシートを閉じるだけ、2回目がふつうのタップになってミニプロフィールが開く
                self.sheet_open, self.page = False, True
            elif tuple(map(int, taps[0])) != self.icon():
                pass                       # ずれた所を押した（何も起きない）
            elif self.fail_first and self.double_taps == 1:
                pass                       # 1回目はダブルタップと受け取られなかった
            elif self.opens_page:
                self.page = True
            elif self.inserts:
                self.sheet_open = True
                self.field += "@別の人 " if self.wrong_person else "@伏せ字3 "
        elif "keyevent 4" in command:      # 戻る: 開いているページ・シート（とキーボード）を閉じる。入れた文は下の入力欄に残る
            if self.page:
                self.page = False
            elif not self.sheet_sticks:
                self.sheet_open = False
        elif self.sheet_open and "tap 472 922" in command:      # シートの「送る」
            self.sent.append(self.field)
            self.field, self.sheet_open = "", False
        return type("R", (), {"output": ""})()

    def dump_hierarchy(self, compressed=True):
        if self.page:      # 画面いっぱいのページ（他の人のプロフィールなど）。入力欄も、後ろのチャット欄も無い
            return (f'<hierarchy><node resource-id="{GRAVITY}:id/tvUserName" text="伏せ字3" package="{GRAVITY}" '
                    'display-id="2" bounds="[0,100][540,160]" /></hierarchy>')
        shown = self.field.replace("&", "&amp;").replace('"', "&quot;") or "メッセージを送信"
        if self.sheet_open:   # シートが開くと、画面の読み取りにはシートの部品しか出ない（後ろのチャット欄は読めない）
            return ('<hierarchy>'
                    f'<node resource-id="{GRAVITY}:id/design_bottom_sheet" package="{GRAVITY}" display-id="2" bounds="[0,884][540,960]" />'
                    f'<node class="android.widget.EditText" resource-id="{GRAVITY}:id/etText" text="{shown}" package="{GRAVITY}" '
                    'display-id="2" bounds="[147,896][433,948]" focused="true" />'
                    f'<node class="android.widget.TextView" resource-id="{GRAVITY}:id/btnSend" text="送る" package="{GRAVITY}" '
                    'display-id="2" bounds="[433,904][511,941]" clickable="true" /></hierarchy>')
        xml = ROOM.replace('text="メッセージを送信"', f'text="{shown}"')
        if self.shift_after_text and self.text_set:      # 新しい発言が来て、チャット欄の行が下へずれた
            xml = xml.replace("[21,618][78,675]", "[21,678][78,735]")
        if self.extra_input:   # GRAVITY を2つ開いていて、別の画面にも入力欄がある
            xml = xml.replace("</hierarchy>", f'<node class="android.widget.EditText" resource-id="{GRAVITY}:id/etText" '
                                              'text="メッセージを送信" package="{GRAVITY}" display-id="3" bounds="[0,0][9,9]" /></hierarchy>')
        return xml

    def window_size(self):
        return 540, 960


notes = []
w = worker()
w.agent_note = notes.append
# ここから: 前の送り方（文を入れてからダブルタップ＝文の後ろにメンション）。2026-10-24 から、貼り付けられないときの予備
d = FakeMentionRoom()
check("送れたと返す", w._send_with_mention_after(d, "こんばんは！", "伏せ字3") is True, (notes, d.calls))
check("文の後ろに本物のメンションが付いた形で送る", d.sent == ["こんばんは！@伏せ字3 "], d.sent)
tap_at = next(i for i, c in enumerate(d.calls) if c[0] == "shell" and "tap 49 646" in c[1])
texts = [i for i, c in enumerate(d.calls) if c[0] in ("set_text", "clear_text")]
check("文を入れるのは、ダブルタップの前の1回だけ（下の入力欄へ。シートは開かない）",
      len(texts) == 1 and texts[0] < tap_at and d.calls[texts[0]][2] == "こんばんは！"
      and "resourceIdMatches" in d.calls[texts[0]][1], d.calls)
check("⚠️ ダブルタップのあとは、入力欄を書き直さない（書き直すと青いメンションがただの文字になる）",
      all(c[0] == "shell" for c in d.calls[tap_at:]), d.calls[tap_at:])
check("その人のいちばん新しい発言のアイコンを、すばやく2回タップする（1回の shell で、裏で走らせず順番に。2026-10-23）",
      d.calls[tap_at][1].count("input -d 2 tap 49 646") == 2 and "; sleep 0.05;" in d.calls[tap_at][1]
      and "&" not in d.calls[tap_at][1], d.calls[tap_at])
check("判断のログに", any("メンションが付きました" in n for n in notes), notes)
d = FakeMentionRoom()
check("その人の発言がチャット欄に見えなければ、何もさわらない（メンションなしで送る）",
      w._send_with_mention_after(d, "こんばんは", "いない人") is None and d.calls == [] and "見えないので" in notes[-1])
d = FakeMentionRoom(sheet_open=True)
check("入力のシートが開いていたら（後ろのアイコンの位置が分からない）、さわらない",
      w._send_with_mention_after(d, "こんばんは", "伏せ字3") is None and d.calls == [])
d = FakeMentionRoom(extra_input=True)
check("入力欄がいくつもある（GRAVITY を複数開いている）ときは、どの欄に入るか分からないのでさわらない",
      w._send_with_mention_after(d, "こんばんは", "伏せ字3") is None and d.calls == [])
d = FakeMentionRoom(opens_page=True)
check("ダブルタップでプロフィールなどのページが開いたら、戻るでルームに帰る（何も送らない）",
      w._send_with_mention_after(d, "こんばんは", "伏せ字3") is None and d.sent == []
      and any("input -d 2 keyevent 4" in c for c in d.commands) and "メンションが付かなかった" in notes[-1], d.commands)
d = FakeMentionRoom(inserts=False)
check("何も開かず、ルームの入力欄が見えたままなら、戻るは押さない（ルームから出てしまう）",
      w._send_with_mention_after(d, "こんばんは", "伏せ字3") is None and not any("keyevent 4" in c for c in d.commands), d.commands)
# 2026-10-23 本人「アイコンのダブルタップできてないよ」「間髪入れずにダブルタップしないとメンションにならない」
d = FakeMentionRoom(shift_after_text=True)
check("文を入れたあとにチャット欄が動いても、押す直前に測り直した位置をダブルタップする",
      w._send_with_mention_after(d, "こんばんは", "伏せ字3") is True and d.sent == ["こんばんは@伏せ字3 "]
      and any("input -d 2 tap 49 706" in c for c in d.commands), d.commands)
d = FakeMentionRoom(fail_first=True)
check("1回目でメンションが付かなければ、もう1回だけダブルタップする", w._send_with_mention_after(d, "こんばんは", "伏せ字3") is True
      and d.double_taps == 2 and d.sent == ["こんばんは@伏せ字3 "] and any("もう1回" in n for n in notes), (d.double_taps, notes[-2:]))
d = FakeMentionRoom(inserts=False)
w._send_with_mention_after(d, "こんばんは", "伏せ字3")
check("2回やっても付かなければ、そこでやめる（3回目はしない）", d.double_taps == 2, d.double_taps)
d = FakeMentionRoom(wrong_person=True)
check("⚠️ 別の人へのメンションが付いたら、送らない（入力欄を空にして、メンションなしで送り直す）",
      w._send_with_mention_after(d, "こんばんは", "伏せ字3") is None and d.sent == [] and d.field == ""
      and "別の人" in notes[-1], (d.sent, d.field, notes[-1:]))
# 2026-10-24 リリース前の実機: 文を入れると入力のシートが開くようになっていた。開いたままだとチャット欄が読めず、
# 押す直前の測り直しでダブルタップせずに抜けていた（3回とも「メンションが付かなかった」・1〜2秒で終わる）。
# 戻る1回でシートもキーボードも閉じ、文は下の入力欄に残る（実機で確かめた）
d = FakeMentionRoom(sheet_on_text=True)
check("文を入れてシートが開いたら、戻る1回で閉じてからダブルタップし、メンション付きで送る",
      w._send_with_mention_after(d, "こんばんは", "伏せ字3") is True and d.sent == ["こんばんは@伏せ字3 "], (notes[-2:], d.commands))
backs = [i for i, c in enumerate(d.calls) if c[0] == "shell" and "keyevent 4" in c[1]]
taps = [i for i, c in enumerate(d.calls) if c[0] == "shell" and "tap 49 646" in c[1]]
check("戻るは1回だけ、ダブルタップの前（シートが無いのに押すとルームから出る）", len(backs) == 1 and taps and backs[0] < taps[0],
      d.calls)
check("文は入れ直さない（入れるのは1回だけ）", sum(c[0] == "set_text" for c in d.calls) == 1, d.calls)
d = FakeMentionRoom(sheet_on_text=True, sheet_sticks=True)
check("戻るでシートが閉じなければ、ダブルタップしない（メンションなしで送る。戻るを何度も押さない）",
      w._send_with_mention_after(d, "こんばんは", "伏せ字3") is None and d.double_taps == 0 and d.sent == []
      and sum("keyevent 4" in c for c in d.commands) == 1, d.commands)

# ----------------------------------------------------------------------
# 2026-10-24 本人「送信する内容の後にメンションするんじゃなくてメンションしてから内容書いてチャットに送信して」。
# 実機: 入力欄が空のままダブルタップ →「@名前 」（青）→ PC のクリップボードに文を入れて MuMu に写ってから貼り付け →「@名前 文」、青いまま
print("■ メンションを先に入れ、その後ろに文を貼って送る（2026-10-24）")
PC = {"kind": A.CLIPBOARD_TEXT, "text": "本人がコピーしてあった文", "writes": []}


def fake_clipboard_read():
    return PC["kind"], (PC["text"] if PC["kind"] == A.CLIPBOARD_TEXT else None)


def fake_clipboard_write(text):
    PC["writes"].append(text)
    PC["kind"], PC["text"] = (A.CLIPBOARD_TEXT, text) if text is not None else (A.CLIPBOARD_EMPTY, None)


A.win_clipboard_read, A.win_clipboard_write = fake_clipboard_read, fake_clipboard_write


class PasteRoom(FakeMentionRoom):
    """PC のクリップボードが MuMu に写り（sync）、貼り付け（keyevent 279）でカーソルの位置（文の終わり）に足される"""

    def __init__(self, sync=True, **kw):
        super().__init__(**kw)
        self.sync = sync

    @property
    def clipboard(self):
        return PC["text"] if self.sync and PC["kind"] == A.CLIPBOARD_TEXT else "（前からMuMuにあった文）"

    def shell(self, command):
        if "keyevent 279" in str(command):
            self.commands.append(str(command))
            self.calls.append(("shell", str(command)))
            if self.sheet_open:
                self.field += self.clipboard
            return type("R", (), {"output": ""})()
        return super().shell(command)


guards = []
w = worker()
w.agent_note = notes.append
w.clipboard_guard = lambda borrowed, restored: guards.append((borrowed, restored))
w.MENTION_PASTE_SYNC_WAIT = 0.6
d = PasteRoom()
check("送れたと返す", w._send_with_mention(d, "こんばんは！", "伏せ字3") is True, (notes[-2:], d.calls))
check("メンションが先・文が後の形で送る", d.sent == ["@伏せ字3 こんばんは！"], d.sent)
tap_at = next(i for i, c in enumerate(d.calls) if c[0] == "shell" and "tap 49 646" in c[1])
check("入力欄が空のままダブルタップする（文は先に入れない）", not any(c[0] in ("set_text", "clear_text") for c in d.calls[:tap_at]),
      d.calls[:tap_at])
check("⚠️ メンションのあとは入力欄を書き直さず、貼り付けで足す", all(c[0] == "shell" for c in d.calls[tap_at:])
      and any("keyevent 279" in c[1] for c in d.calls[tap_at:]), d.calls[tap_at:])
check("PC のクリップボードは元に戻す", PC["kind"] == A.CLIPBOARD_TEXT and PC["text"] == "本人がコピーしてあった文"
      and PC["writes"] == ["こんばんは！", "本人がコピーしてあった文"], PC)
check("借りている間は知らせ、返したら戻した中身を渡す（クリップボードの読み上げが AI の文を読まないため）",
      guards == [(True, None), (False, "本人がコピーしてあった文")], guards)
check("判断のログに", any("その後ろに文を入れました" in n for n in notes), notes[-2:])

PC.update(kind=A.CLIPBOARD_TEXT, text="前の文", writes=[])
d = PasteRoom()
d.field = "書きかけ"
check("入力欄に文が残っていたら、空にしてからメンションを入れる（メンションを先頭にするため）",
      w._send_with_mention(d, "こんばんは", "伏せ字3") is True and d.sent == ["@伏せ字3 こんばんは"], (d.sent, d.calls[:3]))

PC.update(kind=A.CLIPBOARD_OTHER, text=None, writes=[])
d = PasteRoom()
check("PC のクリップボードに文字以外（画像など）が入っていたら借りない（戻せない）→ 文の後ろにメンションで送る",
      w._send_with_mention(d, "こんばんは", "伏せ字3") is True and d.sent == ["こんばんは@伏せ字3 "] and PC["writes"] == []
      and any("文の後ろにメンションを付けて送ります" in n for n in notes), (d.sent, PC["writes"], notes[-2:]))

PC.update(kind=A.CLIPBOARD_TEXT, text="前の文", writes=[])
d = PasteRoom(sync=False)
check("MuMu に写らなければ、下書きを捨てて文の後ろにメンションで送る（PC のクリップボードは戻す）",
      w._send_with_mention(d, "こんばんは", "伏せ字3") is True and d.sent == ["こんばんは@伏せ字3 "]
      and PC["text"] == "前の文" and not any("keyevent 279" in c for c in d.commands), (d.sent, PC, d.commands[-4:]))

PC.update(kind=A.CLIPBOARD_EMPTY, text=None, writes=[])
d = PasteRoom()
check("PC のクリップボードが空なら、空に戻す", w._send_with_mention(d, "こんばんは", "伏せ字3") is True
      and d.sent == ["@伏せ字3 こんばんは"] and PC["kind"] == A.CLIPBOARD_EMPTY, (d.sent, PC))

PC.update(kind=A.CLIPBOARD_TEXT, text="前の文", writes=[])
d = PasteRoom(wrong_person=True)
check("⚠️ 別の人へのメンションが付いたら、貼らずに送らない（入力欄を空にして、メンションなしで送り直す）",
      w._send_with_mention(d, "こんばんは", "伏せ字3") is None and d.sent == [] and d.field == "" and PC["writes"] == [],
      (d.sent, d.field, PC["writes"]))
d = PasteRoom()
check("その人の発言が見えなければ、何もさわらない", w._send_with_mention(d, "こんばんは", "いない人") is None and d.calls == [])

print("■ なぞった直後は、チャット欄が止まるまで待ってからアイコンを押す（2026-11-14 なぞる間隔を短くできるようにした）")
# なぞった直後のチャット欄は、はずみでまだ動いている。動いているうちに測った位置を押すと、別の人のアイコンや発言を押してしまう
clock = [100.0]
real_monotonic, real_sleep = A.time.monotonic, A.time.sleep
A.time.monotonic = lambda: clock[0]
A.time.sleep = lambda seconds: clock.__setitem__(0, clock[0] + seconds)
try:
    # (なぞり終えてから何秒たったか, なぞる秒, 待つはずの秒, 名前)。速くなぞるほど、はずみが長く続く（2026-11-14 見直し）
    for ago, swipe, settle, label in ((0.2, 0.2, 1.0, "0.2秒前になぞり終えた"), (5.0, 0.2, 1.0, "5秒前になぞり終えた"),
                                      (0.2, 0.05, 2.2, "とても速い（0.05秒）で0.2秒前になぞり終えた"),
                                      (0.2, 0.1, 1.3, "速い（0.1秒）で0.2秒前になぞり終えた")):
        PC.update(kind=A.CLIPBOARD_TEXT, text="前の文", writes=[])
        w = worker()
        w.agent_note = notes.append
        w.MENTION_PASTE_SYNC_WAIT = 0.6
        w._scroll_swipe_seconds = swipe
        d = PasteRoom()
        tapped_at, read_at = [], []
        plain_shell, plain_dump = d.shell, d.dump_hierarchy
        d.shell = lambda command, plain=plain_shell, at=tapped_at: (
            at.append(clock[0]) if "tap 49 646" in str(command) else None, plain(command))[1]
        d.dump_hierarchy = lambda compressed=True, plain=plain_dump, at=read_at: (at.append(clock[0]), plain(compressed))[1]
        start = clock[0]
        w._last_swipe_at = start - ago
        sent = w._send_with_mention(d, "こんばんは", "伏せ字3")
        check(f"{label}: 送れる", sent is True and d.sent == ["@伏せ字3 こんばんは"], (sent, d.sent))
        if ago < settle:
            # ⚠️ 押す時刻だけでなく、アイコンの位置を測る（画面を読む）のも止まってから（2026-11-14 見直し）
            check(f"{label}: なぞり終えてから{settle}秒たつまで、アイコンの位置を測らない（画面を読まない）",
                  bool(read_at) and read_at[0] - (start - ago) >= settle - 1e-9, (start - ago, read_at[:2]))
            check(f"{label}: なぞり終えてから{settle}秒たつまでアイコンを押さない",
                  bool(tapped_at) and tapped_at[0] - (start - ago) >= settle - 1e-9, (start - ago, tapped_at))
        else:
            check(f"{label}: 止まっていれば待たずに測って押す",
                  bool(tapped_at) and tapped_at[0] == start and read_at and read_at[0] == start, (start, read_at[:1], tapped_at))
finally:
    A.time.monotonic, A.time.sleep = real_monotonic, real_sleep

print("■ クリップボードの読み上げは、監視がクリップボードを借りている間の文（AIの文）を読まない（2026-10-24）")


class ClipWatcher:
    """App のクリップボードの読み上げだけを借りる器（画面は作らない）"""
    _watch_clipboard = A.App._watch_clipboard
    _clipboard_borrow = A.App._clipboard_borrow
    _clipboard_borrowed = A.App._clipboard_borrowed

    def __init__(self):
        self.text, self.spoken, self._clipboard_last_text = "前からコピーしてあった文", [], "前からコピーしてあった文"
        self.clipboard_watch_var = type("V", (), {"get": lambda _self: True})()

    def _read_clipboard_text(self):
        return self.text

    def request_speech(self, text, source=""):
        self.spoken.append(text)

    def after(self, ms, callback):
        return "id"


cw = ClipWatcher()
cw._clipboard_borrow(True, None)
cw.text = "こんばんは（AIの文）"
cw._watch_clipboard()
check("借りている間は読まない", cw.spoken == [], cw.spoken)
cw.text = "前からコピーしてあった文"
cw._clipboard_borrow(False, "前からコピーしてあった文")
cw._watch_clipboard()
check("返したあとも、戻した中身を新しくコピーしたとみなして読まない", cw.spoken == [], cw.spoken)
cw.text = "本人が新しくコピーした文"
cw._watch_clipboard()
check("本人が新しくコピーした文は、今まで通り読む", cw.spoken == ["本人が新しくコピーした文"], cw.spoken)

w.is_running = True
w.is_alive = lambda: True
ok, _ = w.enqueue_agent_text("こんばんは", mention="伏せ字3")
check("AIの文には、メンションする相手を付けて積む", ok and w._manual_queue[-1].mention == "伏せ字3"
      and w._manual_queue[-1] == "こんばんは")

print()
if FAILS:
    print(f"失敗 {len(FAILS)} 件: {FAILS}")
    sys.exit(1)
print("すべて成功")
