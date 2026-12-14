import customtkinter as ctk
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox, filedialog
import sqlite3
import threading
import time
import datetime
import hashlib
from collections import deque
import re
import os
import sys
import json
import subprocess
import shutil
import tempfile
import traceback
import zipfile
import urllib.request
import urllib.error
import io
import math
import struct
import wave
import array
import urllib.parse
import html
import unicodedata
import contextlib
import ctypes
import queue
import difflib
import socket
import secrets
import ssl
import ipaddress

# HTTPSで配信するための自己署名証明書を作るのに使う。
# ⚠️ ブラウザの音声認識・マイクは「安全なページ(https)」でしか動かない。
# 入っていない環境ではHTTPSを諦めて平文で配信する（従来どおり動く）。
try:
    from cryptography import x509
    from cryptography.x509.oid import NameOID
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
except Exception:
    x509 = None
import http.server
# 画面ダンプを「木」として読むために使う。正規表現ではノードが平らに潰れて
# 親子関係が失われるため、「目印とボタンが同じダイアログの中にあるか」を判定できない。
import xml.etree.ElementTree as ET

try:
    import winsound  # Windows標準ライブラリ。アラーム音の再生に使用（Windows以外では利用不可）
except ImportError:
    winsound = None

# 出力デバイスを選んで鳴らすために使う。
# ⚠️ winsound.PlaySound は「Windowsの既定の再生デバイス」にしか鳴らせず、
# 送り先を指定する術がない。VB-CABLE等の仮想デバイスへ流したい場合は
# こちらが要る。入っていない環境でも既定デバイスへは鳴らせるよう、
# 読み込めなければ従来どおり winsound を使う作りにしてある。
try:
    import sounddevice
except Exception:
    # ImportErrorだけでなく、PortAudioのDLLが読めない場合もここに来る
    sounddevice = None

import uiautomator2 as u2
import pygetwindow as gw
import pyautogui
from adbutils import adb

# AIチャット・音声エージェントの部品（設計書/00〜09）。⚠️ agent からはこのファイルを import しない（D3）
from agent.api_keys import (ApiKeyStore, SecretStoreError, validate_api_key, redact_secrets,
                            STATUS_SAVED, STATUS_ENV, STATUS_UNREADABLE)
from agent.llm import PROVIDERS, DEFAULT_PROVIDER_ID, provider_by_label, provider_by_id, PingResult
# 音声（出す方）。段階2で、合成・再生・読み上げの待ち行列をここへ移した（設計書/09 の S2）
from agent.cancel import CancelToken, NEVER
from agent.speech.audio import apply_volume
from agent.speech.voicevox_compat import VoicevoxCompatibleEngine
from agent.speech.playback import AudioPlayer
from agent.speech import mme
from agent.speech.service import (SpeechService, SpeechJob,
                                  EVENT_DONE as SPEECH_EVENT_DONE,
                                  EVENT_CANCELLED as SPEECH_EVENT_CANCELLED,
                                  EVENT_FAILED as SPEECH_EVENT_FAILED,
                                  EVENT_QUEUE_CHANGED as SPEECH_EVENT_QUEUE_CHANGED)
# AIのエージェント（段階3: 骨組み。模擬のAIと手入力の出来事で試す。設計書/09 の S3）
from agent.config import (AgentConfig, NAMES_MAX_CHARS as AGENT_NAMES_MAX_CHARS,
                          WAIT_TEXT_MAX_CHARS as AGENT_WAIT_TEXT_MAX_CHARS,
                          IGNORED_MAX_CHARS as AGENT_IGNORED_MAX_CHARS,
                          load_account_profiles, save_account_profiles,
                          OUTPUT_VOICE as AGENT_OUTPUT_VOICE, OUTPUT_CHAT as AGENT_OUTPUT_CHAT,
                          OUTPUT_VOICE_ROOM as AGENT_OUTPUT_VOICE_ROOM,
                          CHAT_APPROVE as AGENT_CHAT_APPROVE, CHAT_AUTO as AGENT_CHAT_AUTO)
from agent.events import (AgentEvent, make_manual_event, new_event_id as new_agent_event_id,
                          KIND_CHAT_MESSAGE as AGENT_KIND_MESSAGE, KIND_CHAT_NOTICE as AGENT_KIND_NOTICE,
                          SOURCE_GRAVITY as AGENT_SOURCE_GRAVITY)
from agent.llm.mock import MockProvider, MODE_LABELS as MOCK_MODE_LABELS, MODE_SCRIPT as MOCK_MODE_SCRIPT
from agent.llm.gemini import GeminiProvider, MODELS as GEMINI_MODELS, DEFAULT_MODEL as GEMINI_DEFAULT_MODEL
from agent.persona import Persona
from agent.memory.journal import ConversationJournal, FOLDER_NAME as AGENT_JOURNAL_FOLDER
from agent.tools.lookup import SEARCH_KEY_ENV, SEARCH_KEY_ID, TOOL_WEB, Lookup as AgentLookup, user_agent as lookup_user_agent
from agent.hearing import (VoiceListener, list_input_devices as list_voice_input_devices, LOOPBACK_DEFAULT,
                           assess_hearing_input, default_output_name, mumu_speakers, owner_mic_problem)
from agent.voice_style import choose_style as choose_voice_style, speech_adjust
from agent.owner_profile import OwnerProfile, NOTES_FILE as OWNER_NOTES_FILE
from agent.generation import tidy_text as agent_tidy_text
from agent.memory.store import AgentStore, FILE_NAME as AGENT_DB_FILE_NAME, OPEN_RESTORED, OPEN_RECREATED
from agent.runtime import (AgentRuntime, AgentDeps, STATE_LABELS as AGENT_STATE_LABELS,
                           STATE_STOPPED as AGENT_STOPPED, STATE_EMERGENCY as AGENT_EMERGENCY,
                           SPOKEN as AGENT_SPOKEN, SPEECH_CANCELLED as AGENT_SPEECH_CANCELLED,
                           SPEECH_FAILED as AGENT_SPEECH_FAILED, POSTED as AGENT_POSTED,
                           CHAT_DISCARDED as AGENT_CHAT_DISCARDED, CHAT_FAILED as AGENT_CHAT_FAILED)

# ====================================================
# 📁 パス設定
# ====================================================
if getattr(sys, 'frozen', False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_FILE = os.path.join(BASE_DIR, "app_data.db")
DB_FILE_NAME = os.path.basename(DB_FILE)
# AIのエージェントの記録（出来事・判断・発言・利用量）。他の人の名前・発言が入るので app_data.db とは分ける（設計書/07）
AGENT_DB_FILE = os.path.join(BASE_DIR, AGENT_DB_FILE_NAME)
# 長期記憶ファイル（GRAVITYの会話の全文・要約。GRAVITYのアカウントごと・相手ごと。本人がONにしたときだけ書く）
AGENT_JOURNAL_DIR = os.path.join(BASE_DIR, AGENT_JOURNAL_FOLDER)

# アプリのアイコン（窓・タスクバー・exe・ショートカットで共通）。
# ⚠️ exe（--onedir）では同梱したファイルが exe の横ではなく _internal(sys._MEIPASS) に入る。
# .py で動かすときはこのファイルの横にある。両方を探すこと。
APP_ICON_FILE = "app_icon.ico"
# タスクバーでの、このアプリの名札。⚠️ これを決めないと、.py で動かしたときに
# タスクバーが「Python」の仲間として扱い、窓のアイコンではなく Python のアイコンを出す。
APP_USER_MODEL_ID = "AutoReplyBot.App"
# 画面に出るアプリの名前（2026-10-15 本人「自動返信ボットからグラ補助ツールに変更」）。
# ⚠️ exe のファイル名（自動送信ボット.exe）は変えない。自動アップデートは「今動いている exe と同じ名前の exe」を
#    zip の中から探して差し替えるので、変えると配布済みの古い版が更新できなくなる（本人と決定。RELEASE_README.md）。
#    APP_USER_MODEL_ID も変えない（タスクバーに固定したものとの結び付きが切れる）
APP_DISPLAY_NAME = "グラ補助ツール"


def find_app_icon():
    """アイコンのファイルの場所。見つからなければ None（アイコン無しでも動くようにする）"""
    for folder in (getattr(sys, "_MEIPASS", None), BASE_DIR):
        if folder:
            path = os.path.join(folder, APP_ICON_FILE)
            if os.path.exists(path):
                return path
    return None

# ====================================================
# 🔄 アップデート設定
# ====================================================
# ⚠️ 重要: この値は、GitHubでpushするタグ名（例: v1.1.0 の "1.1.0"部分）と必ず一致させてください。
# ずれると「最新なのに古いと表示される」「古いのに最新と表示される」といった誤判定の原因になります。
APP_VERSION = "1.13.0"  # リリースするたびにこの値を上げ、同じ番号でタグ(例: v1.2.0)をpushしてください

# GitHubリポジトリ情報（owner/repo）の既定値。
# 設定タブで変更でき、その場合は settings テーブルの github_owner / github_repo が優先される。
# ここはあくまで「まだ何も設定されていないとき」に使われる出荷時の値。
# ⚠️ アプリの更新確認は「未認証」でGitHub APIを叩くため、指定するリポジトリは
# public である必要がある。private だと利用者側では常に404になり、更新を検知できない。
GITHUB_OWNER = "yuya6703-dot"
GITHUB_REPO = "auto-reply-bot"

# GitHubのowner名・リポジトリ名として許される文字。
# 設定値はそのままURLに埋め込むため、ここで弾いておかないと
# 「../」やクエリ文字列を紛れ込ませて別のURLを叩かせることができてしまう。
GITHUB_OWNER_RE = re.compile(r'^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$')
GITHUB_REPO_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$')


def build_release_api_url(owner, repo):
    """最新リリースを取得するAPIのURLを組み立てる"""
    return (
        "https://api.github.com/repos/"
        f"{urllib.parse.quote(owner, safe='')}/{urllib.parse.quote(repo, safe='')}"
        "/releases/latest"
    )


def parse_github_repository(text):
    """
    入力されたリポジトリ指定を (owner, repo) に正規化する。

    ブラウザのアドレスバーからそのまま貼り付けられることを想定し、
    「owner/repo」以外に以下の形も受け付ける:
        https://github.com/owner/repo  /  同 .git 付き  /  git@github.com:owner/repo.git

    戻り値: (owner, repo, エラーメッセージ)。エラー時は owner と repo が None。
    """
    raw = (text or "").strip()
    if not raw:
        return None, None, "リポジトリを「owner/repo」の形式で入力してください。"

    # URLから貼られた場合は、owner/repo より後ろ（/releases など）が付いていても切り捨てる
    from_url = False

    # SSH形式 git@github.com:owner/repo(.git) を owner/repo に寄せる
    if raw.startswith("git@"):
        raw = raw.split(":", 1)[1] if ":" in raw else raw
        from_url = True

    # URL形式ならホストを確認してからパス部分だけを取り出す
    if "://" in raw:
        parsed = urllib.parse.urlparse(raw)
        host = (parsed.netloc or "").lower().split("@")[-1].split(":")[0]
        if host and host not in ("github.com", "www.github.com"):
            return None, None, f"github.com以外のURLには対応していません: {host}"
        raw = parsed.path
        from_url = True

    raw = raw.strip("/")

    # スキームを省いた「github.com/owner/repo」も受け付ける
    head, _, rest = raw.partition("/")
    if head.lower() in ("github.com", "www.github.com") and rest:
        raw = rest
        from_url = True

    parts = [p for p in raw.split("/") if p]
    if from_url and len(parts) > 2:
        parts = parts[:2]   # 例: owner/repo/releases/latest をそのまま貼られた場合
    if len(parts) != 2:
        return None, None, "「owner/repo」の形式で入力してください（例: yuya6703-dot/auto-reply-bot）。"

    owner, repo = parts
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if not GITHUB_OWNER_RE.match(owner):
        return None, None, f"ユーザー名/組織名として使えない文字が含まれています: {owner}"
    if not GITHUB_REPO_RE.match(repo):
        return None, None, f"リポジトリ名として使えない文字が含まれています: {repo}"
    return owner, repo, ""

# 自動アップデートの確認間隔（時間）。起動直後に1回確認し、以降はこの間隔で繰り返す。
# このアプリは監視ボットとして長時間起動しっぱなしになるため、起動時の1回だけでは新版に気付けない。
# GitHub APIは未認証でも1時間あたり60回叩けるので、この頻度でも制限には全く届かない。
AUTO_UPDATE_CHECK_INTERVAL_HOURS = 6

# ダウンロード済みの新バージョンを、適用するまで置いておく場所。
# ⚠️ ここをアプリフォルダ(BASE_DIR)の中にしてはいけない。差し替えはrobocopyでフォルダ一式を
# コピーするため、コピー元がコピー先の内側にあると自分自身を無限にコピーしてしまう。
PENDING_UPDATE_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"),
    "AutoReplyTool", "pending_update"
)
PENDING_UPDATE_MANIFEST = os.path.join(PENDING_UPDATE_DIR, "manifest.json")

# キーワード自動返信のマスタースイッチ（設定キー）。"1"でON、"0"でOFF。
# ⚠️ セット/ペアごとの有効・無効フラグは書き換えない。ここをOFFにしている間だけ
# 「有効キーワードが0件」として扱い、ONに戻せば元の組み合わせがそのまま復活する。
KEYWORD_AUTO_REPLY_SETTING = "keyword_auto_reply_enabled"

# 手入力送信の既定値。
# GRAVITYのルーム内チャットは1通250文字までで、超えた分は送信されず途中で切れる
# （2026-09-25に本人が確認）。仕様変更やルーム種別で変わり得るため、
# コードに固定せず設定で持ち、利用者が変えられるようにしている。
MANUAL_SEND_BOX_COUNT_SETTING = "manual_send_box_count"
MANUAL_SEND_LIMIT_SETTING = "manual_send_char_limit"
MANUAL_SEND_DEFAULT_BOXES = 3
MANUAL_SEND_DEFAULT_LIMIT = 250

# 絶対に反応させない（無視する）ワードのリスト
IGNORE_WORDS = [
    "がマイクをもらいました"
]

DEFAULT_KEYWORDS = {
    "が音声ルームに参加しました": "よろしくお願いします！"
}

# ====================================================
# 📤 返信の送信まわり
# ====================================================
# Androidのキーコード。貼り付けは KEYCODE_PASTE。
ANDROID_KEYCODE_PASTE = 279

# --- Windows のクリップボード（2026-10-24 メンションのあとに文を足すため） ---
# ⚠️ MuMu の Android 側のクリップボードには、uiautomator2 から書けない（SecurityException）。入力の仕組み（AdbKeyboard）への
#    切り替えも MuMu が止める。ただし MuMu は PC のクリップボードを Android 側へ写す（実測 約2.4秒）ので、PC のクリップボードに
#    入れてから貼り付ければ、カーソルの位置に文を足せる（入力欄を丸ごと入れ替えないので、青いメンションが残る）。
# ⚠️ 監視のスレッドから使うので tkinter のクリップボードは使わない（画面のスレッド専用）
CLIPBOARD_TEXT = "text"        # 文字が入っている
CLIPBOARD_EMPTY = "empty"      # 何も入っていない
CLIPBOARD_OTHER = "other"      # 文字以外（画像など）だけが入っている。戻せないので借りない
_CF_UNICODETEXT = 13
_GMEM_MOVEABLE = 0x0002


def _clipboard_api():
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    return user32, kernel32


def _open_clipboard(user32):
    # ほかのアプリが開いていることがあるので、少しだけ待って開き直す
    for _ in range(20):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.05)
    raise OSError("クリップボードを開けませんでした")


def win_clipboard_read():
    """(種類, 文字)。種類は CLIPBOARD_TEXT / CLIPBOARD_EMPTY / CLIPBOARD_OTHER"""
    user32, kernel32 = _clipboard_api()
    _open_clipboard(user32)
    try:
        if not user32.IsClipboardFormatAvailable(_CF_UNICODETEXT):
            return (CLIPBOARD_EMPTY if user32.CountClipboardFormats() == 0 else CLIPBOARD_OTHER), None
        handle = user32.GetClipboardData(_CF_UNICODETEXT)
        pointer = kernel32.GlobalLock(handle) if handle else None
        if not pointer:
            return CLIPBOARD_OTHER, None
        try:
            return CLIPBOARD_TEXT, ctypes.wstring_at(pointer)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def win_clipboard_write(text):
    """クリップボードを text だけにする（None なら空にする）"""
    user32, kernel32 = _clipboard_api()
    _open_clipboard(user32)
    try:
        user32.EmptyClipboard()
        if text is None:
            return
        data = (text + "\0").encode("utf-16-le")
        handle = kernel32.GlobalAlloc(_GMEM_MOVEABLE, len(data))
        pointer = kernel32.GlobalLock(handle)
        ctypes.memmove(pointer, data, len(data))
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(_CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            raise OSError("クリップボードに入れられませんでした")
    finally:
        user32.CloseClipboard()

# uiautomator2がエミュレータに入れる入力補助IMEのパッケージ名。
# ⚠️ この補助バーには「Send」「Clear Text」ボタンが並んでいる。
# 送信ボタンを画面から探すとき、アプリ側の「送る」ではなく
# この「Send」を押してしまわないよう、パッケージ名で除外する。
UIAUTOMATOR_IME_PACKAGE = "com.github.uiautomator"

# 監視対象アプリの裏に常に居座り、画面ダンプに混ざってくるもの。
# MuMuのランチャーはアプリのアイコン名を10件以上ばらまくため、除外しないと
# 「読み取れた文字」がランチャーで埋まり、肝心のチャットが見えなくなる。
BACKGROUND_NOISE_PACKAGES = (
    "app.lawnchair",            # MuMuのホーム画面（ランチャー）
    "com.android.systemui",     # ステータスバー（時計・電池・通知）
    "com.mumu.launcher",        # 旧バージョンのランチャー
    "com.android.launcher3",
)

# 送信ボタンの文言。完全一致を優先する。
# ⚠️ 部分一致だけで探すと、入力欄のプレースホルダー「メッセージを送信」が
# 「送信」を含むために引っかかり、送信ボタンのつもりで入力欄を押してしまう。
SEND_BUTTON_EXACT_LABELS = ("送る", "送信", "送信する", "Send", "send", "SEND")
SEND_BUTTON_PARTIAL_LABELS = ("送る", "送信", "Send", "send")
# 部分一致で探すときに、これを含む要素は送信ボタンではないとみなす（入力欄の案内文）
SEND_BUTTON_EXCLUDE_WORDS = ("メッセージ", "コメント", "入力", "チャット")

# ====================================================
# ✅ ダイアログの自動OK
# ====================================================
# 自動で閉じてよいダイアログを見分ける目印（カンマ区切り・設定で変更可）。
# ⚠️ この目印が画面に無いダイアログには絶対に触らない。
DEFAULT_AUTO_OK_KEYWORDS = "当選者,選ばれました"

# 押す対象にするボタンの文言。完全一致で探す。
AUTO_OK_BUTTON_LABELS = ("OK", "ok", "Ok", "はい", "確認", "確認する", "閉じる", "とじる")

# bounds属性の中身 "[左,上][右,下]" を読むための式（属性値そのものに当てる）
RE_BOUNDS_VALUE = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")

# ⚠️ MuMuは画面を4枚（mumuscreen000〜003）同時に動かしており、
# アプリごとに別のディスプレイへ表示されることがある。実測(2026-08-08):
#   ディスプレイ0 = ホーム画面(app.lawnchair) ※入力フォーカスを持つ
#   ディスプレイ2 = GRAVITYの音声ルーム
#   ディスプレイ3 = 設定アプリ
# 画面ダンプ(dump_hierarchy)は全ディスプレイをまとめて返すので読み取りはできるが、
# uiautomator2の click/press/swipe は既定のディスプレイ0にしか届かない。
# そのため対象アプリを操作したつもりでホーム画面を触ってしまい、
# 「設定アプリが開く」「ホーム画面に切り替わる」が起きていた。
# 各ノードの display-id を見て対象アプリのディスプレイを特定し、
# 入力は `input -d <番号>` でそのディスプレイへ送ること。
RE_DISPLAY_ID = re.compile(r'display-id="(\d+)"')

# Androidのキーコード（input keyevent に渡す番号）
ANDROID_KEYCODE_BACK = 4
ANDROID_KEYCODE_ENTER = 66

# 同じダイアログを連打しないための最短間隔（秒）
AUTO_OK_MIN_INTERVAL_SECONDS = 2.0

# ====================================================
# 🔔 アラーム音設定
# ====================================================
# アラーム音の種類
ALARM_TYPE_BEEP = "beep"          # 内蔵のビープ音
ALARM_TYPE_ZUNDAMON = "zundamon"  # VOICEVOXでずんだもんに読み上げさせる
ALARM_TYPE_FILE = "file"          # 手持ちの音声ファイル

# VOICEVOX（ローカルで起動しているエンジン）のデフォルトURL
DEFAULT_VOICEVOX_URL = "http://127.0.0.1:50021"

# ずんだもんのスタイルと話者ID。エンジンに接続できた場合は実際の一覧で上書きされる
DEFAULT_ZUNDAMON_STYLES = {
    "ノーマル": 3,
    "あまあま": 1,
    "ツンツン": 7,
    "セクシー": 5,
    "ささやき": 22,
    "ヒソヒソ": 38,
    "ヘロヘロ": 75,
    "なみだめ": 76,
}

# ずんだもんに読み上げさせるワードの初期値
DEFAULT_ZUNDAMON_TEXT = "時間になったのだ！"

# キャラ一覧の初期値 {キャラ名: {スタイル名: 話者ID}}。
# VOICEVOXに接続できたら、実際に入っている全キャラで上書きされる。
DEFAULT_VOICEVOX_SPEAKERS = {"ずんだもん": dict(DEFAULT_ZUNDAMON_STYLES)}

# 読み上げの既定キャラ（設定が無いときに使う）
DEFAULT_SPEECH_SPEAKER_NAME = "ずんだもん"
DEFAULT_SPEECH_STYLE_NAME = "ノーマル"

# AivisSpeech（VOICEVOXと同じAPI形式のローカルエンジン。既定のポートが違う）のデフォルトURL
DEFAULT_AIVISSPEECH_URL = "http://127.0.0.1:10101"

# ⚠️ 話者の選択は "engine:話者ID" という文字列で保存する（例: "voicevox:3"）。
# VOICEVOXとAivisSpeechは別エンジンなので、同じ話者IDが別のキャラを指すことがあり、
# IDだけではどちらのエンジンに投げればよいか判別できない。
# 旧バージョン（AivisSpeech対応前）が保存した裸の数値文字列は voicevox とみなして読む。
TTS_ENGINE_VOICEVOX = "voicevox"
TTS_ENGINE_AIVISSPEECH = "aivisspeech"
TTS_ENGINES = {
    TTS_ENGINE_VOICEVOX: {"label": "VOICEVOX", "default_url": DEFAULT_VOICEVOX_URL},
    TTS_ENGINE_AIVISSPEECH: {"label": "AivisSpeech", "default_url": DEFAULT_AIVISSPEECH_URL},
}

# AivisSpeechの起動を待つ最大秒数（VOICEVOXと同じく、初回起動には時間がかかる）
AIVISSPEECH_STARTUP_TIMEOUT_SECONDS = 90

# ====================================================
# 🗣️ 読み上げ / スマホ連携の設定
# ====================================================
# 1回に読み上げる文字数の上限。長文をそのまま投げるとVOICEVOXの合成に時間がかかり、
# その間ずっと他の読み上げが待たされるため、入口で切っておく。
MAX_SPEECH_TEXT_LENGTH = 200

# ====================================================
# ❓ 疑問文の自動判定（音声認識は句読点を返さないため）
# ====================================================
# ⚠️ 音声認識の結果には「？」が付かない。そのままだと疑問文が
# 平叙文の抑揚で読まれ、質問に聞こえない。
# 実測: AivisSpeechは「？」「！」の両方で音が変わる。
#       VOICEVOXは「？」では変わるが「！」では変わらない。
# 文字の形から疑問文を見分けて「。」を「？」に差し替える。
# 調整に使っていない文での正解率は90%（実測）。

# 文末が疑問を表す形
RE_QUESTION_TAIL = re.compile(
    r"(ますか|ですか|でしょうか|だろうか|ましたか|でしたか|かな|かしら|のか|"
    r"ないか|ませんか|ありますか|いますか|できますか|か)$")

# 「〜たの」「〜るの」など、動詞に「の」が付いた疑問
RE_QUESTION_NO_TAIL = re.compile(r"(た|る|ない|てる|でる|んだ)の$")

# 「か」で終わるが疑問ではない語
RE_NOT_QUESTION = re.compile(
    r"(そうか|確か|たしか|まさか|静か|しずか|明らか|あきらか|"
    r"豊か|ゆたか|細か|こまか|柔らか|やわらか)$")

# 文中にあれば疑問の手がかりになる語
QUESTION_WORDS = ("何", "なに", "なん", "どこ", "いつ", "誰", "だれ", "なぜ",
                  "どうして", "どっち", "どちら", "どれ", "どの", "いくら",
                  "いくつ", "どう", "どんな")

# 疑問詞を含むが疑問ではない決まり文句
QUESTION_FIXED_PHRASES = ("どうもありがとう", "どうも", "どういたしまして",
                          "どうぞ", "どうか", "なんでもない", "なんとなく")

# 断定で終わっていれば、疑問詞があっても疑問とはみなさない
RE_ASSERTIVE_TAIL = re.compile(r"(です|ます|だ|である|した|ない)$")

# 文の区切り（この記号で文を分ける）
RE_SENTENCE_SPLIT = re.compile(r"([。．.！!？?])")


def looks_like_question(sentence):
    """その一文が疑問文らしいか（音声認識には「？」が付かないため、形で見分ける）"""
    s = (sentence or "").strip()
    if not s:
        return False
    if any(s == p or s.startswith(p) for p in QUESTION_FIXED_PHRASES):
        return False
    if RE_NOT_QUESTION.search(s):
        return False
    if RE_QUESTION_TAIL.search(s):
        return True
    if RE_QUESTION_NO_TAIL.search(s):
        return True
    if any(w in s for w in QUESTION_WORDS) and not RE_ASSERTIVE_TAIL.search(s):
        return True
    return False


# ⚠️ 感嘆（！）は文字だけでは判定できない。
# 「すごいですね」は感嘆にも平静にもなり、決めるのは声の勢いだから。
# そのため主な手がかりは「話した声の大きさ」で、文字は補助に使う。
# 実測(AivisSpeech): 「！」を付けると音量が31%増え(RMS 4334->5677)、やや短くなる。
#
# 文字だけで感嘆と言い切れるのは、感動詞がそれ単体で一文になっている場合。
# 「すごいですね」ではなく「すごい」「やった」のような短い一言。
EXCLAIM_WORDS = ("やった", "すごい", "すご", "うわ", "わあ", "わー", "おお", "おー",
                 "えー", "ええ", "うそ", "まじ", "やば", "いいね", "最高", "よし",
                 "おめでとう", "ありがとう", "がんばれ", "頑張れ", "おはよう")

# 言い方の癖を取り除いて見比べるための処理。
# ⚠️ 促音「っ」をどこでも消してはいけない。「やった」が「やた」になり、
#    肝心の語が一致しなくなる。促音を削るのは語尾だけにする。
# ⚠️ 伸ばし棒は語尾だけでは足りない。「すごーい」のように語中に入るため。
RE_EXCLAIM_LONG = re.compile(r"[ー〜~]+")        # 伸ばし棒はどこでも消す
RE_EXCLAIM_TAIL = re.compile(r"[ッっ!！\s]+$")   # 促音・記号は語尾だけ消す


def looks_like_exclamation(sentence):
    """
    その一文が、文字だけで感嘆と言い切れるか。

    ⚠️ 迷ったらFalseにする。余計な「！」は付け忘れよりずっと耳障りなため。
    """
    s = (sentence or "").strip()
    if not s:
        return False
    if looks_like_question(s):
        return False        # 疑問が優先（「すごいですか」は感嘆ではない）
    core = RE_EXCLAIM_TAIL.sub("", RE_EXCLAIM_LONG.sub("", s))
    return core in EXCLAIM_WORDS


def apply_sentence_marks(text, loud=False):
    """
    文ごとに区切りの「。」を「？」「！」へ差し替える。

    loud=True は「普段より大きな声で言われた」という合図。
    感嘆かどうかは声の勢いで決まるので、これが主な手がかりになる。

    ⚠️ 既に「？」「！」が付いている文は触らない。
    自分で打った文（定型文など）の意図を勝手に変えないため。
    """
    raw = (text or "")
    if not raw.strip():
        return raw

    parts = RE_SENTENCE_SPLIT.split(raw)
    out = []
    # split の結果は [本文, 区切り, 本文, 区切り, ...] の並びになる
    for i in range(0, len(parts), 2):
        body = parts[i]
        mark = parts[i + 1] if i + 1 < len(parts) else ""
        if body.strip() and mark in ("。", "．", "."):
            if looks_like_question(body):
                mark = "？"          # 疑問が最優先
            elif loud or looks_like_exclamation(body):
                mark = "！"
        out.append(body + mark)
    return "".join(out)


def apply_question_marks(text):
    """文ごとに疑問文かを見て「。」を「？」に差し替える（声の大きさは使わない）"""
    return apply_sentence_marks(text, loud=False)

# 読み上げ待ちの上限。ここを超える要求は捨てる（連打・誤送信で延々と喋り続けるのを防ぐ）
MAX_SPEECH_QUEUE_SIZE = 20

# 読み上げ履歴として覚えておく件数（アプリを閉じると消える。残したい文は定型文に保存する）
MAX_SPEECH_HISTORY = 30

# 合成済みWAVをメモリに保持する件数の上限。
# 読み上げは毎回違う文が来るため、上限を設けないと使い続けるほどメモリを食い続ける。
MAX_SPEECH_WAV_CACHE = 40

# スマホ連携用の簡易Webサーバーが待ち受けるポート
DEFAULT_PHONE_BRIDGE_PORT = 8765

# 暗証番号を連続で何回間違えたら締め出すか、締め出す秒数。
# 6桁は同じWi-Fi内から総当たりできてしまう桁数なので、失敗が続いたら
# しばらく門を閉じて、総当たりに現実的でない時間がかかるようにする。
PHONE_BRIDGE_MAX_PIN_FAILURES = 5
PHONE_BRIDGE_LOCKOUT_SECONDS = 30

# 解析結果(audio_query)をサーバー側に取っておく件数。
# ⚠️ 解析結果はスマホへ丸ごと返さない。audio_queryは39文字の文でも約7.7KBあり、
# 編集のたびに往復させると重いうえ、スマホから来たJSONをそのままエンジンへ
# 転送することになる。サーバーが預かっておき、スマホからは
# 「どの解析の、何番目の句を、どのアクセントにするか」だけを送らせる。
PHONE_BRIDGE_MAX_ANALYSES = 8

# VOICEVOXの起動を待つ最大秒数（起動には数十秒かかることがある）
VOICEVOX_STARTUP_TIMEOUT_SECONDS = 90

# 起動時エラーやDBエラーを記録するファイル（exeと同じ場所に出力される）
ERROR_LOG_FILE = os.path.join(BASE_DIR, "error_log.txt")
ERROR_LOG_FILE_NAME = os.path.basename(ERROR_LOG_FILE)


def safe_print(message):
    """
    exe(--windowed)ではsys.stdoutがNoneになり、print()がAttributeErrorで落ちる。
    コンソールがあれば出力し、無ければエラーログファイルに追記する。
    """
    try:
        if sys.stdout is not None:
            print(message)
    except Exception:
        pass
    write_error_log(message)


def write_error_log(message):
    """エラー内容をファイルに追記する（exeでの原因調査用）"""
    try:
        # ⚠️ 例外の文言に AI API のキーが紛れても残さない（設計書/06 の 7章）
        message = redact_secrets(message)
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(ERROR_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {message}\n")
    except Exception:
        pass


# 画面から読み取った文字列をログに保存する際に伏せるための設定。
# チャット画面には他の利用者の名前が表示されるため、そのまま保存すると
# 「誰がいつルームに入ったか」という第三者の情報がDBに残り続けてしまう。
SCREEN_TEXT_MASK = "＊＊＊"
# 最初の「から最後の」までをまとめて対象にする（貪欲マッチ）。
# 「[^」]*」のように最短で区切ると、画面の文字に」が含まれていた場合
# （例: 名前が "」ゆうや"）にそこで切れてしまい、後半が伏せられずに残る。
# 監視ログのメッセージは「」を1組しか含まないため、貪欲でも過剰にはならない。
# reply_messageは改行を含むことがあるのでDOTALLが必須。
_QUOTED_TEXT_RE = re.compile(r'「(.*)」', re.DOTALL)


def mask_screen_text(message, keep_words=()):
    """
    ログメッセージのうち、画面から読み取った部分（＝他人の名前が入りうる箇所）を伏せる。

    - 「」で囲まれた画面由来の文字列を ＊＊＊ に置き換える
    - ただし自分で登録した検知ワード・返信ワードは、後から見て何が起きたか
      分からなくなるため、そのまま残す
    - 初回スキャンの一覧（" - 読み取った文字"）は行ごと伏せる

    画面(GUI)の表示には適用しない。監視中は実際の内容が見えたほうが確認しやすく、
    そちらは画面を閉じれば残らないため。
    """
    if not message:
        return message

    if message.startswith(" - "):
        return " - " + SCREEN_TEXT_MASK

    keep_words = [w for w in keep_words if w]

    def mask_one(content):
        if not content:
            return content
        for word in keep_words:
            if word in content:
                # 登録ワードは残し、その前後（名前などが入る部分）だけ伏せる
                head, _, tail = content.partition(word)
                return (SCREEN_TEXT_MASK if head else "") + word + (SCREEN_TEXT_MASK if tail else "")
        return SCREEN_TEXT_MASK

    return _QUOTED_TEXT_RE.sub(lambda m: "「" + mask_one(m.group(1)) + "」", message)


# --- ログを1つにまとめる（2026-10-23 本人「ログの統合して欲しい」→「1つにまとめる」） ---
LOG_KIND_MAIN = "main"      # 監視・送信など（メインのログ）
LOG_KIND_AI = "ai"          # AI の判断のログ
LOG_FILTER_KINDS = {"すべて": None, "監視・送信": LOG_KIND_MAIN, "AI": LOG_KIND_AI}
LOG_VIEW_MAX_LINES = 1000


class UnifiedLog:
    """
    メインタブのログ欄に出す、すべてのログ（監視・送信と、AI の判断のログ）。来た順（＝時刻順）に持ち、種類で絞って見せる。
    画面に出す分だけを持つ（保存は DB の logs。AI の分も保存する）
    """

    def __init__(self, max_entries=3000):
        self._entries = deque(maxlen=max_entries)

    def add(self, kind, text):
        self._entries.append((kind, text))

    def lines(self, kind=None):
        return [text for k, text in self._entries if kind is None or k == kind]

    def clear(self):
        self._entries.clear()


def normalize_number_text(text):
    """
    日本語入力のまま数字を打つと「１０」のような全角数字が入る。
    Pythonのint()は全角も解釈するため動作自体は問題ないが、
    そのままDBに保存すると見た目が揃わないので半角に正規化しておく。
    """
    if not text:
        return ""
    return unicodedata.normalize("NFKC", str(text)).strip()


# エミュレータの自動スクロールの速さ（2026-11-12 本人「自動スクロールの速度を指定設定保存できるようにしてほしい」→ 間隔となぞる速さの両方。
# 2026-11-14 本人「スクロールの速度設定できるようにしてほしいのと今以上に早くできるようにしてほしい」: 保存されていたのは
# 「0.5秒ごと・2秒かけてなぞる」。2秒は**いちばん遅い**なぞり方（数が大きいほど遅い）で、なぞる2秒のあいだ監視も止まる。
# → なぞる速さは「とても速い〜とてもゆっくり」から選ぶ形にし、間隔は「なぞり始めから次のなぞり始めまで」にして、なぞったあとの0.5秒の待ちをやめた）
SCROLL_INTERVAL_SETTING = "emulator_scroll_interval"        # 何秒ごとに下へなぞるか（なぞり始めから次のなぞり始めまで）
SCROLL_SWIPE_SETTING = "emulator_scroll_swipe_seconds"      # 1回を何秒かけてなぞるか（短いほど勢いよく流れる）
SCROLL_INTERVAL_DEFAULT = 3.0
SCROLL_SWIPE_DEFAULT = 0.2
# ⚠️ 0.5秒より短くすると、画面を読む回数も増える（MuMu の負担が増える）
SCROLL_INTERVAL_RANGE = (0.2, 600.0)
# ⚠️ なぞっているあいだ（input swipe）は監視が待つ。長くしすぎると、そのあいだチャットを読めない（2秒は長すぎた）。
#    0.05秒より短くすると、指を置いて離すだけ（タップ）として届き、下にあるアイコンなどを押してしまうことがある
SCROLL_SWIPE_RANGE = (0.05, 1.0)
# なぞる速さの選び方（画面に出す名前, 秒）。秒の数を入れる形では「大きいほど速い」と取り違えやすかった（2026-11-14）
SCROLL_SWIPE_CHOICES = (("とても速い", 0.05), ("速い", 0.1), ("ふつう（今まで）", 0.2), ("ゆっくり", 0.5), ("とてもゆっくり", 1.0))


def parse_scroll_setting(text, value_range):
    """入力欄の秒数（全角も可）を数にする。数字でない・範囲の外なら None"""
    try:
        value = float(normalize_number_text(text))
    except (TypeError, ValueError):
        return None
    low, high = value_range
    return value if low <= value <= high else None


def load_scroll_settings(db):
    """保存した自動スクロールの (間隔の秒, なぞる秒)。保存が無い・壊れていれば今まで通り（3秒ごと・0.2秒）"""
    if db is None:
        return SCROLL_INTERVAL_DEFAULT, SCROLL_SWIPE_DEFAULT
    interval = parse_scroll_setting(db.get_setting(SCROLL_INTERVAL_SETTING, ""), SCROLL_INTERVAL_RANGE)
    swipe = parse_scroll_setting(db.get_setting(SCROLL_SWIPE_SETTING, ""), SCROLL_SWIPE_RANGE)
    return (SCROLL_INTERVAL_DEFAULT if interval is None else interval,
            SCROLL_SWIPE_DEFAULT if swipe is None else swipe)


def format_seconds_setting(value):
    """3.0 → 「3」、0.2 → 「0.2」（入力欄とログに出す形）"""
    return f"{value:g}"


def scroll_swipe_label(seconds):
    """なぞる秒に、いちばん近い選び方の名前（保存した値が選び方に無い数でも、近いものを出す）"""
    return min(SCROLL_SWIPE_CHOICES, key=lambda choice: abs(choice[1] - seconds))[0]


def scroll_swipe_seconds(label):
    """選び方の名前 → なぞる秒。知らない名前なら None"""
    return next((seconds for name, seconds in SCROLL_SWIPE_CHOICES if name == label), None)


def format_hms(total_seconds):
    """秒数を 00:00:00 形式にする。タイマーの残り時間表示と保存済みタイマー一覧の両方で使う。"""
    total_seconds = max(0, int(total_seconds))
    h = total_seconds // 3600
    m = (total_seconds % 3600) // 60
    s = total_seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def format_span(total_seconds):
    """ログに出す時間の長さ。45 → 「45秒」、200 → 「3分20秒」、600 → 「10分」、7500 → 「2時間5分」"""
    total_seconds = max(0, int(round(total_seconds)))
    h, rest = divmod(total_seconds, 3600)
    m, s = divmod(rest, 60)
    if h:
        return f"{h}時間{m}分" if m else f"{h}時間"
    if m:
        return f"{m}分{s}秒" if s else f"{m}分"
    return f"{s}秒"


# ====================================================
# 📋 デイリータスク（タスク画面の読み取り）
# ====================================================
# タスク画面(point.TaskCenterActivity)の部品ID。実測(2026-10-11, Android版GRAVITY)。
# 1行は「行の枠」の中に imgPointTask / llPointTaskInfo / llPointTaskExecute が並ぶ作り。
# タイトル・回数・ポイントは llPointTaskInfo の中、「クリア」の印は llPointTaskExecute の中にある。
TASK_ROW_INFO_ID = "llPointTaskInfo"
TASK_ROW_TITLE_ID = "tvPointTaskTitle"
TASK_ROW_PROGRESS_ID = "tvPointTaskProgress"
TASK_ROW_AWARD_ID = "tvPointAward"
TASK_ROW_EXECUTE_ID = "llPointTaskExecute"
# 行の右側（llPointTaskExecute の中）は、状態で部品が変わる（2026-10-12 リセット後に実測）:
#   未達成               → btnPointTaskExecute「チャレンジ」（押すとそのタスクの画面へ。広告の行は広告が始まる）
#   報酬の受け取り待ち   → btnPointReceive「クリア」（押すと「そのまま受け取る / 広告を見て2倍」を選ぶ画面とみられる）
#   済み                 → imgPointFinish（クリアの印）
TASK_ROW_FINISH_MARK_ID = "imgPointFinish"
TASK_ROW_CHALLENGE_ID = "btnPointTaskExecute"
TASK_ROW_RECEIVE_ID = "btnPointReceive"
TASK_BUTTON_CHALLENGE = "challenge"
TASK_BUTTON_RECEIVE = "receive"

# 回数の表示「1/1回」「40/40回」を読む式
RE_TASK_PROGRESS = re.compile(r"(\d+)\s*/\s*(\d+)")

# 1行のタスクをどう扱うか
TASK_STATE_TODO = "todo"          # まだ回数が残っている → ボットがこなす
TASK_STATE_DONE = "done"          # 終わっている → 触らない
TASK_STATE_UNKNOWN = "unknown"    # 判断できない → その行には触らず、最後にまとめて知らせる

# 投稿・コメント・メッセージの文面の既定値（本人の指定「タスクと記入」。設定タブで変えられる）
DEFAULT_DAILY_TASK_TEXT = "タスク"


def _resource_name(node):
    """resource-id「パッケージ:id/名前」の名前の部分だけを返す"""
    return (node.get("resource-id") or "").rsplit("/", 1)[-1]


def parse_task_progress(text):
    """
    「1/1回」→ (1, 1)。読めなければ None。
    ⚠️ 読めないときに0回扱いなどで推測しない。表示の形が変わった可能性があり、
    推測で「未達成」とみなすと、終わっているタスクをもう一度こなしてしまう。
    """
    m = RE_TASK_PROGRESS.search(unicodedata.normalize("NFKC", text or ""))
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def parse_task_rows(xml_dump, display=None):
    """
    タスク画面のダンプから、見えているタスクの行を読み出す。
    戻り値: [{"title": str, "progress": (済んだ回数, 必要な回数) か None,
              "award": str, "finish_mark": bool,
              "button": TASK_BUTTON_CHALLENGE / TASK_BUTTON_RECEIVE / ""（右のボタン）,
              "button_box": ボタンの枠か None}, ...]（画面の上から順）

    ⚠️ 画面の端で切れて一部が見えない行は返さない。スクロールして全体が見えてから読む。
      ・タイトルが見えない行: どのタスクか分からないまま回数を拾うと、別のタスクの結果と取り違える
      ・右側の枠(llPointTaskExecute)が見えない行: 印は枠の中にあり、タイトルより下から始まる
        （実測 タイトル上端869 / 印上端891）。画面の下端に差しかかると「回数は見えるのに印だけ
        画面外」になり、クリア済みの行が「達成なのに印が無い」と読めてしまう
      ・回数が見えない行: 同じく下端で切れた行。読めない表示(None)と区別がつかなくなる
    display を渡すと、そのディスプレイの部品だけを見る（MuMuのダンプには他の画面も混ざる）。
    """
    root = ET.fromstring(xml_dump)
    rows = []
    for row in root.iter("node"):
        # 行の枠 = llPointTaskInfo を直接の子に持つ部品
        if not any(_resource_name(child) == TASK_ROW_INFO_ID for child in row):
            continue
        if display is not None and row.get("display-id") != str(display):
            continue
        parts = {}
        for node in row.iter("node"):
            parts.setdefault(_resource_name(node), node)

        title_node = parts.get(TASK_ROW_TITLE_ID)
        title = (title_node.get("text") if title_node is not None else "").strip()
        if not title:
            continue
        if TASK_ROW_EXECUTE_ID not in parts or TASK_ROW_PROGRESS_ID not in parts:
            continue
        progress_node = parts.get(TASK_ROW_PROGRESS_ID)
        award_node = parts.get(TASK_ROW_AWARD_ID)
        button, button_box = "", None
        for rid, kind in ((TASK_ROW_CHALLENGE_ID, TASK_BUTTON_CHALLENGE), (TASK_ROW_RECEIVE_ID, TASK_BUTTON_RECEIVE)):
            if rid in parts:
                button, button_box = kind, _node_box(parts[rid])
        rows.append({
            "title": title,
            "progress": parse_task_progress(progress_node.get("text") if progress_node is not None else ""),
            "award": (award_node.get("text") if award_node is not None else "").strip(),
            "finish_mark": TASK_ROW_FINISH_MARK_ID in parts,
            "button": button,
            "button_box": button_box,
        })
    return rows


def classify_task(progress, finish_mark):
    """
    1行のタスクを TASK_STATE_TODO / TASK_STATE_DONE / TASK_STATE_UNKNOWN に分ける。

    progress:    (済んだ回数, 必要な回数)。表示が読めなかったときは None
    finish_mark: 「クリア」の印 (imgPointFinish) が出ているか

    ⚠️ ここで TODO と判定した行は、ボットが実際に投稿・送信などをして回数を増やしに行く。
    取り違えると、終わっているタスクをもう一度こなす（＝余計な投稿が他の人に届く）。
    そのため TODO は「回数が途中で、印も無い」ときだけにし、食い違いは止めて知らせる。
    取り違えたときの害が小さい方（＝こなし損ねるだけの DONE）には、印があれば倒してよい。
    """
    if progress is None:
        # 表示の形が変わったなど。印は済みの強い証拠なので信じる。印も無ければ分からない
        return TASK_STATE_DONE if finish_mark else TASK_STATE_UNKNOWN
    done, total = progress
    if total <= 0:
        return TASK_STATE_UNKNOWN
    if done >= total:
        # 回数は達成なのに印が無い = 報酬の受け取り待ちなど、まだ見たことのない状態。
        # （画面の端で印だけ切れる場合は parse_task_rows が読み飛ばすので、ここには来ない）
        return TASK_STATE_DONE if finish_mark else TASK_STATE_UNKNOWN
    # 回数は途中なのに印がある、は食い違い
    return TASK_STATE_UNKNOWN if finish_mark else TASK_STATE_TODO


# 押してよい画面（2026-10-11 に調べたもの）。これ以外が前面にあるときは、どこも押さずに止めて知らせる。
# ⚠️ 広告(com.mbridge.msdk.reward.player.MBRewardVideoActivity)はGRAVITYと同じパッケージの中に出るので、
# パッケージ名では見分けられない。広告の最後の画面には「install」があり、押すと広告のクリックになる。
# 「押してはいけない画面」を並べる方式では、まだ知らない画面（ポップアップ、更新のお知らせ等）を
# 止められないため、知っている画面だけを許す方式にしている。
TASK_KNOWN_ACTIVITIES = frozenset({
    "com.hiclub.android.gravity.MainActivity",                                  # ホーム・マイページ
    "com.hiclub.android.gravity.point.TaskCenterActivity",                      # タスク
    "com.hiclub.android.gravity.addfeed.view.AddFeedActivity",                  # 投稿を作成
    "com.hiclub.android.gravity.feed.view.NewFeedDetailActivity",               # 投稿の詳細（コメント）
    "com.hiclub.android.gravity.center.view.profile.CenterActivity",            # 相手のプロフィール
    "com.hiclub.android.gravity.center.view.profile.RelationshipListActivityV2",  # 友達・フォロー中
    "com.hiclub.android.gravity.message.view.MessageDetailActivity",            # メッセージ
    "com.hiclub.android.gravity.web.RewardAdWheelLotteryWebActivity",           # ラッキールーレット
    "com.hiclub.android.gravity.feed.view.FeedListActivity",                    # 心のこもった「いいね」の一覧
})

# 押してはいけないボタンの文言（部分一致）。この文言の部品と、それを含む押せる枠には、
# どんな理由があっても押す操作を送らない。
#   ポイントを使う（ルーレット）/ 広告 / 有料のギフト / 広告の最後の画面
# ⚠️ ルーレットの大きいボタンは、回す前は「今日の初回チャンス」（押してよい）、回した後は
# 「広告を見て再チャレンジ！」（押してはいけない）と、同じ場所のまま文言だけが変わる。
# 位置で覚えず、押す直前のダンプで毎回判定すること。
TASK_FORBIDDEN_LABELS = ("200/1回", "2000/10回", "広告を見て", "ギフトを贈る", "install", "Click now",
                         # タスクの報酬を「広告を見て2倍」で受け取るボタン。⚠️ 実物はまだ見ていない
                         # （2026-10-11 本人の話: クリア後に「そのまま」か「広告を見て2倍」かを選ぶ画面が出る）。
                         # ボタンの名前が「広告を見て」を含まなくても止められるよう、「2倍」でも止める
                         "2倍", "２倍")

# タスクの報酬の受け取りの画面の目印。「受け取」と「2倍」が両方画面にあれば、その画面とみなす。
# ここが出たら、そのまま受け取る方も含めて何も押さずに止めて知らせる（本人の決定: 2倍にするかは本人が選ぶ）。
# 片方だけでは判定しない（タイムラインの投稿の本文に「2倍」とだけ書いてあることはありうるため）。
REWARD_CHOICE_RECEIVE_HINTS = ("受け取",)
# ⚠️ 半角の「x2」は入れない。ルーレットの景品の「x200」などにも当たる
REWARD_CHOICE_DOUBLE_HINTS = ("2倍", "２倍", "×2")

# 文言の無い、押してはいけない部品（resource-id の名前）。
#   bpvVoiceRoom: 小さくした音声ルームの丸。ホームやタスク画面の上に別の窓として重なり続け、
#                 押すとルームが開いてタスクの途中で知らない画面になる（2026-10-11 実測 [412,650][540,778]）。
#                 丸は動かせる作りとみられるので、位置を決め打ちにせず毎回この部品を探して避ける
#   ivExit:       音声ルームの退出。「小さくする」(ivZoomout)のすぐ右隣にある
#   btnPointReceive: タスクの行の「クリア」（報酬の受け取り）。受け取り方は本人が選ぶ（2026-10-11 本人の決定）
TASK_FORBIDDEN_IDS = ("bpvVoiceRoom", "ivExit", "btnPointReceive")

# 「チャレンジ」を押してはいけないタスク。⚠️ どの行の「チャレンジ」も同じ部品・同じ文言なので、行のタイトルで見分ける
#   広告を最後まで見る:     押すと広告が始まる（広告は人が見るもの）
#   人気投稿をXにシェアする: 本人が手でやる（MuMuにXが無い）
TASK_CHALLENGE_FORBIDDEN_TITLES = ("広告を最後まで見る", "人気投稿をXにシェアする")

# 押してはいけない枠の周りに取る余白（px）。2026-10-11、調査中に「2000/10回」の枠の
# 20px横を誤って押した（画面の取り違え）。押す位置が少しずれても枠に入らないようにする。
TASK_FORBIDDEN_MARGIN = 10


def parse_top_activity(dumpsys_line):
    """
    `dumpsys activity activities` の topResumedActivity の行から「パッケージ/クラス」を取り出す。
    「pkg/.Cls」の省略形は「pkg/pkg.Cls」に直す。読めなければ空文字。
    """
    m = re.search(r"([\w.]+)/([\w.$]+)", dumpsys_line or "")
    if not m:
        return ""
    package, cls = m.groups()
    if cls.startswith("."):
        cls = package + cls
    return f"{package}/{cls}"


def is_known_task_screen(component, package):
    """
    前面の画面が、押してよい画面（調べたことのある GRAVITY の画面）か。
    ⚠️ パッケージも確かめる。MuMuにはGRAVITYの複製(#N1〜#N7)が入っており、クラス名は同じになりうる。
    """
    pkg, _, cls = (component or "").partition("/")
    return bool(package) and pkg == package and cls in TASK_KNOWN_ACTIVITIES


def _node_box(node):
    """部品の bounds を (左, 上, 右, 下) にする。読めなければ None"""
    m = RE_BOUNDS_VALUE.fullmatch(node.get("bounds") or "")
    return tuple(int(v) for v in m.groups()) if m else None


def _nearest_clickable(node, parent):
    """自分か、一番近い祖先のうち押せる部品。無ければ None"""
    while node is not None and node.get("clickable") != "true":
        node = parent.get(node)
    return node


def _task_row_title(node, parent):
    """タスクの行の中の部品から、その行のタイトルを返す（行の外なら空文字）"""
    row = parent.get(node)
    while row is not None:
        if any(_resource_name(child) == TASK_ROW_INFO_ID for child in row):
            for n in row.iter("node"):
                if _resource_name(n) == TASK_ROW_TITLE_ID:
                    return (n.get("text") or "").strip()
            return ""
        row = parent.get(row)
    return ""


def find_forbidden_boxes(xml_dump, display=None):
    """
    押してはいけないボタンの枠を返す。[(左, 上, 右, 下), ...]
    文言の部品そのものの枠に加え、それを含む一番近い押せる枠も返す。
    ルーレットの「200/1回」は、押せるのが文字の無い親の View で、文言はその子にあるため。
    """
    root = ET.fromstring(xml_dump)
    parent = {child: node for node in root.iter() for child in node}
    boxes = []
    for node in root.iter("node"):
        if display is not None and node.get("display-id") != str(display):
            continue
        label = (node.get("text") or "") + " " + (node.get("content-desc") or "")
        if (not any(word in label for word in TASK_FORBIDDEN_LABELS)
                and _resource_name(node) not in TASK_FORBIDDEN_IDS
                and not (_resource_name(node) == TASK_ROW_CHALLENGE_ID
                         and _task_row_title(node, parent) in TASK_CHALLENGE_FORBIDDEN_TITLES)):
            continue
        for target in (node, _nearest_clickable(node, parent)):
            box = _node_box(target) if target is not None else None
            if box and box not in boxes:
                boxes.append(box)
    return boxes


def has_reward_choice(xml_dump, display=None):
    """
    タスクの報酬の受け取りの画面（「そのまま受け取る」か「広告を見て2倍」かを選ぶ画面）が出ているか。
    ⚠️ 実物はまだ見ていないので、文言の組み合わせで判定している（REWARD_CHOICE_* を参照）。
    """
    root = ET.fromstring(xml_dump)
    texts = [(n.get("text") or "") + " " + (n.get("content-desc") or "") for n in _display_nodes(root, display)]
    return (any(h in t for t in texts for h in REWARD_CHOICE_RECEIVE_HINTS)
            and any(h in t for t in texts for h in REWARD_CHOICE_DOUBLE_HINTS))


def tap_is_safe(x, y, forbidden_boxes, margin=TASK_FORBIDDEN_MARGIN):
    """押す位置が、押してはいけない枠（と周りの余白）のどれにも入っていないか"""
    return not any(left - margin <= x <= right + margin and top - margin <= y <= bottom + margin
                   for left, top, right, bottom in forbidden_boxes)


RE_DUMPSYS_DISPLAY = re.compile(r"^\s*Display #(\d+)")


def parse_display_activity(dumpsys_text, display):
    """
    `dumpsys activity activities` の出力から、指定したディスプレイの前面の画面「パッケージ/クラス」を返す。
    ⚠️ topResumedActivity の行はディスプレイごとに1行ずつ出る（実測: Display #2 → #0 → #3 の順）。
    先頭の行がGRAVITYの画面とは限らないので、「Display #番号」の区切りの中から読むこと。
    display が None なら最初に見つかった行を使う。読めなければ空文字。
    """
    current = None
    for line in (dumpsys_text or "").splitlines():
        m = RE_DUMPSYS_DISPLAY.match(line)
        if m:
            current = m.group(1)
            continue
        if display is not None and current != str(display):
            continue
        if "topResumedActivity=" in line or line.strip().startswith("Resumed:"):
            component = parse_top_activity(line)
            if component:
                return component
    return ""


# ActivityRecord の「u10」= Android のユーザー番号
RE_ACTIVITY_RECORD_USER = re.compile(r"ActivityRecord\{\S+ u(\d+) ")


def parse_app_windows(dumpsys_text, package):
    """
    `dumpsys activity activities` から、前面に package の画面が出ているディスプレイを、出てきた順に返す。
    戻り値: [{"display": "16", "user": "10", "component": "パッケージ/クラス"}, ...]

    ⚠️ MuMuの「アプリ複製」は、Android のユーザーを分けて同じパッケージを動かす（本体=ユーザー0、複製=10〜16）。
       パッケージ名では見分けられないので、ActivityRecord の「u10」で見分ける（2026-10-14 実測）。
    ⚠️ 出力の後半に、同じ画面を別の番号の「Display #」で並べ直した区切りがある（中の行は「ResumedActivity:」）。
       topResumedActivity の行だけを読む。
    """
    windows, current, seen = [], None, set()
    for line in (dumpsys_text or "").splitlines():
        m = RE_DUMPSYS_DISPLAY.match(line)
        if m:
            current = m.group(1)
            continue
        if current is None or current in seen or "topResumedActivity=" not in line:
            continue
        component = parse_top_activity(line)
        if component.partition("/")[0] != package:
            continue
        user = RE_ACTIVITY_RECORD_USER.search(line)
        seen.add(current)
        windows.append({"display": current, "user": user.group(1) if user else "0", "component": component})
    return windows


def gravity_account_label(user, name=""):
    """アカウントの呼び名。本体のGRAVITY（ユーザー0）と、MuMuの「アプリ複製」のGRAVITY（ユーザー10〜）"""
    base = "本体のGRAVITY" if str(user) == "0" else f"複製のGRAVITY（u{user}）"
    return f"{base}「{name}」" if name else base


def parse_my_account(xml_dump, display=None):
    """マイページに出ている、自分の名前とID（tvCustomId）を (名前, ID) で返す。読めなければ空文字"""
    root = ET.fromstring(xml_dump)
    name = custom_id = ""
    for node in _display_nodes(root, display):
        rid = _resource_name(node)
        if rid == "tvName" and not name:
            names = [n for n in node.iter("node") if _resource_name(n) == "shimmerTextView"]
            name = (names[0].get("text") or "").strip() if names else ""
        elif rid == "tvCustomId" and not custom_id:
            custom_id = (node.get("text") or "").strip()
    return name, custom_id


# GRAVITYの音声ルームの画面そのもの（実測: ゲストの画面 VoiceRoomActivity、VoiceRoomType2Activity）。
# タスクの途中では押さない（勝手にルームを出ないため）。止めるときの案内を変えるのに使う。
# ⚠️ 「voiceroom」を含むかで見分けてはいけない。ルームの検索・ランキング・イベント・ガチャも
#    metaverse.voiceroom の下にある（2026-10-14 GRAVITY画面部品.md）
RE_VOICE_ROOM_SCREEN = re.compile(r"\.VoiceRoom(Type\d+)?Activity$")


def is_voice_room_screen(component):
    """前面の画面「パッケージ/クラス」が、音声ルームの画面そのものか"""
    return bool(RE_VOICE_ROOM_SCREEN.search(component or ""))


# 「戻る」を押すだけならしてよい画面（押してよい画面 TASK_KNOWN_ACTIVITIES とは別）。
# ⚠️ 音声ルームを小さくすると、ホームではなく**ルームに入る前の画面**に戻る（2026-10-14 実測:
#    グループチャットの案内から入ったので MsgDetailGroupActivity に戻った）。ルームに入れる画面のうち、実物を見たものを並べる。
#    グループチャットにはルームの案内（押すと入室）があり、検索やランキングにもルームが並ぶので、押してよい画面には入れない
TASK_BACK_ONLY_ACTIVITIES = frozenset({
    "com.hiclub.android.gravity.message.view.MsgDetailGroupActivity",
    "com.hiclub.android.gravity.metaverse.voiceroom.VoiceRoomSearchActivity",
    "com.hiclub.android.gravity.metaverse.voiceroom.VoiceRoomActivityActivity",
    "com.hiclub.android.gravity.metaverse.voiceroom.rank.VoiceRoomRankListActivity",
})


def is_back_only_screen(component, package):
    """前面の画面が、戻るだけを押してよい画面か"""
    pkg, _, cls = (component or "").partition("/")
    return bool(package) and pkg == package and cls in TASK_BACK_ONLY_ACTIVITIES

# デイリータスクの名前（Android版の表示そのまま）→ ボットがどう扱うか
TASK_KIND_POST = "post"
TASK_KIND_COMMENT = "comment"
TASK_KIND_MESSAGE = "message"
TASK_KIND_FOLLOW = "follow"
TASK_KIND_LIKE = "like"          # 心のこもった「いいね」（行の「チャレンジ」→ 専用の一覧でハートを押す）
TASK_KIND_MANUAL = "manual"      # ボットではこなさず、本人に知らせる
DAILY_TASK_KINDS = {
    "投稿する": TASK_KIND_POST,
    "ユーザーの投稿にコメントする": TASK_KIND_COMMENT,
    "ユーザーにメッセージを送る": TASK_KIND_MESSAGE,
    "新規ユーザーを1人フォローする": TASK_KIND_FOLLOW,
    "心のこもった「いいね」をする": TASK_KIND_LIKE,
    "広告を最後まで見る": TASK_KIND_MANUAL,
    "人気投稿をXにシェアする": TASK_KIND_MANUAL,
}
# ボットでこなさない理由（知らせるときに添える）。経緯は開発ログ.md 2026-10-11
TASK_MANUAL_REASONS = {
    "広告を最後まで見る": "広告は人が見るものなので、ボットでは見ません",
    "人気投稿をXにシェアする": "MuMuにXが入っていないため、ご自身でお願いします",
}


def task_kind(title):
    """タスクの名前から扱いを返す。知らないタスクは空文字（触らずに知らせる）"""
    return DAILY_TASK_KINDS.get((title or "").strip(), "")


# --- 画面の中から目当ての部品を探す ---
# どれもダンプ(XML)を受け取って枠を返すだけにしてあり、MuMuを使わずに実物のダンプで試せる。

def _display_nodes(root, display):
    return [n for n in root.iter("node") if display is None or n.get("display-id") == str(display)]


def _has_ancestor(node, parent, resource_name):
    node = parent.get(node)
    while node is not None:
        if _resource_name(node) == resource_name:
            return True
        node = parent.get(node)
    return False


def box_center(box):
    """枠 (左, 上, 右, 下) の中央"""
    return (box[0] + box[2]) // 2, (box[1] + box[3]) // 2


def find_by_id(xml_dump, resource_name, display=None, text=None):
    """resource-id の名前が一致する部品の枠を、画面の上から順に返す。text を渡すと文言も完全一致で絞る"""
    root = ET.fromstring(xml_dump)
    boxes = []
    for node in _display_nodes(root, display):
        if _resource_name(node) != resource_name:
            continue
        if text is not None and (node.get("text") or "").strip() != text:
            continue
        box = _node_box(node)
        if box:
            boxes.append(box)
    return boxes


def room_input_focused(xml_dump, display):
    """その画面のルームの入力欄（etText）にフォーカスがあるか（文を入れると入る。入力のシートが開く前触れ）"""
    root = ET.fromstring(xml_dump)
    return any(_resource_name(node) == ROOM_INPUT_ID and node.get("focused") == "true"
               for node in _display_nodes(root, display))


def find_chat_portrait(xml_dump, display, name):
    """
    チャット欄で、その人（名前が切れて出ても）のいちばん新しい発言の行のアイコン（押せる ivPortrait）の真ん中 (x, y)。
    見つからなければ None。ダブルタップでメンションを入れるのに使う（GRAVITY画面部品.md の userMessageView）
    """
    root = ET.fromstring(xml_dump)
    found = None
    for row in _display_nodes(root, display):
        if _resource_name(row) != "userMessageView":
            continue
        shown = next((n.get("text") or "" for n in row.iter("node") if _resource_name(n) == "shimmerTextView"), "")
        if not shown or not friend_name_matches(shown.strip(), name):
            continue
        icons = [n for n in row.iter("node") if _resource_name(n) == "ivPortrait" and n.get("clickable") == "true"]
        box = _node_box(icons[0]) if icons else None
        if box:
            found = ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)     # 下の行ほど新しい。最後に見つかったものを使う
    return found


def read_room_info(xml_dump, display=None):
    """
    音声ルームの画面から、ルームの様子を読む（押さない。読むだけ）。ルームの画面でなければ None。
    {"name": ルーム名, "permission": 公開設定, "guests": 「ゲスト（N人）」, "seated": 座っている席の数, "empty_seats": 空いた席の数,
     "muted_seats": ミュートの席の数, "my_mic": このアカウントのマイク（"on" / "muted" / ""＝分からない）}
    ⚠️ マイクは下の帯の roomerBtnMicrophone の selected で見る。2026-10-16 実機で、席に座ってマイクONのとき selected=false。
       ただしゲスト（席にいない）の画面も selected=false で、ボタンの中身もまったく同じ（見分けられない）。
       selected=true はミュート（2026-10-22 実機で確かめた。席に座ってミュートのとき selected=true、その席に ivMuted が出る。
       画面の「OFF」の文字は絵の一部で、文字としては読めない）。席のミュートは ivMuted（話せる席は ivVolume）
    ⚠️ 席に座っている人の名前は画面に出ていない（アイコンだけ）。tvTitle は「ミッションへ」にも使われているので、
       上の帯（llTitle）の中のものだけをルーム名にする（GRAVITY画面部品.md）
    """
    root = ET.fromstring(xml_dump)
    parent = {child: node for node in root.iter() for child in node}
    nodes = _display_nodes(root, display)
    if not any(_resource_name(n) == CHAT_LIST_ID for n in nodes):
        return None
    info = {"name": "", "permission": "", "guests": "", "seated": 0, "empty_seats": 0, "muted_seats": 0, "my_mic": ""}
    for node in nodes:
        rid, text = _resource_name(node), (node.get("text") or "").strip()
        if rid == "tvTitle" and text and not info["name"] and _has_ancestor(node, parent, "llTitle"):
            info["name"] = text[:60]
        elif rid == "tvPermission" and text:
            info["permission"] = text[:30]
        elif rid == "tvUserCount" and text:
            info["guests"] = text[:30]
        elif rid == "vSideView":
            info["seated"] += 1
        elif rid == "ivAdd":
            info["empty_seats"] += 1
        elif rid == "ivMuted" and _has_ancestor(node, parent, "rvSeats"):
            info["muted_seats"] += 1
        elif rid == "roomerBtnMicrophone":
            info["my_mic"] = "muted" if node.get("selected") == "true" else "on"
    return info


def find_by_text(xml_dump, text, display=None, clickable_box=True):
    """文言が完全一致する部品の枠（既定では、それを含む押せる枠）を返す"""
    root = ET.fromstring(xml_dump)
    parent = {child: node for node in root.iter() for child in node}
    boxes = []
    for node in _display_nodes(root, display):
        if (node.get("text") or "").strip() != text:
            continue
        target = _nearest_clickable(node, parent) if clickable_box else node
        box = _node_box(target if target is not None else node)
        if box and box not in boxes:
            boxes.append(box)
    return boxes


def text_by_id(xml_dump, resource_name, display=None):
    """resource-id の名前が一致する最初の部品（画面の上から）の文言。無ければ None"""
    root = ET.fromstring(xml_dump)
    for node in _display_nodes(root, display):
        if _resource_name(node) == resource_name:
            return node.get("text") or ""
    return None


def has_text(xml_dump, fragment, display=None):
    """画面のどこかに、fragment を含む文言があるか"""
    root = ET.fromstring(xml_dump)
    return any(fragment in (n.get("text") or "") for n in _display_nodes(root, display))


def find_tab(xml_dump, labels, display=None):
    """
    上のタブのうち、文言が labels のどれかのものを (押せる枠, 選ばれているか) で返す。無ければ (None, False)。
    labels を複数取るのは、同じタブでも表記が揺れるため（Android版「ディリータスク」/ iPhone版「デイリータスク」）。
    """
    root = ET.fromstring(xml_dump)
    parent = {child: node for node in root.iter() for child in node}
    for node in _display_nodes(root, display):
        if (node.get("text") or "").strip() not in labels:
            continue
        clickable = _nearest_clickable(node, parent)
        selected = node.get("selected") == "true" or (clickable is not None and clickable.get("selected") == "true")
        return _node_box(clickable if clickable is not None else node), selected
    return None, False


def find_feed_add_button(xml_dump, display=None):
    """
    ホーム右下の「+」(投稿を作成)の枠。無ければ None。
    ⚠️ 下タブのホームのアイコンも同じ ivFeed。nav_view 配下のものを除いて見分ける。
    """
    root = ET.fromstring(xml_dump)
    parent = {child: node for node in root.iter() for child in node}
    for node in _display_nodes(root, display):
        if _resource_name(node) == "ivFeed" and not _has_ancestor(node, parent, "nav_view"):
            return _node_box(node)
    return None


def find_function_entry(xml_dump, title, display=None):
    """マイページの機能の並び(rvFunction)から、名前が title のものの押せる枠。無ければ None"""
    root = ET.fromstring(xml_dump)
    parent = {child: node for node in root.iter() for child in node}
    for node in _display_nodes(root, display):
        if (_resource_name(node) == "tvTitle" and (node.get("text") or "").strip() == title
                and _has_ancestor(node, parent, "rvFunction")):
            target = _nearest_clickable(node, parent)
            return _node_box(target if target is not None else node)
    return None


# 一覧で名前が長いと末尾が「..」で切れる（実測。10文字ほどの名前が8文字＋「..」になった）
TRUNCATION_MARKS = ("..", "…")


def friend_name_matches(shown, wanted):
    """
    一覧に出ている名前 shown が、設定した名前 wanted の人か。
    ⚠️ 名前は途中で切れて表示されるので、完全一致では見つからない。
    ⚠️ かといって「一部を含むか」で探すと、似た名前の別人に当たる（実測。送り先の名前の
    先頭1文字を除いた部分とほぼ同じ名前の人が、同じ友達の一覧にいた）。
    切れている名前は「wanted の先頭と一致するか」、切れていない名前は完全一致で判定する。
    半角カナ・全角の違いで外れないよう、両方を NFKC で揃えてから比べる。
    """
    shown = unicodedata.normalize("NFKC", (shown or "").strip())
    wanted = unicodedata.normalize("NFKC", (wanted or "").strip())
    if not shown or not wanted:
        return False
    for mark in TRUNCATION_MARKS:
        mark = unicodedata.normalize("NFKC", mark)
        if shown.endswith(mark):
            head = shown[:-len(mark)].strip()
            # 切れた残りが短すぎると、別人の名前の先頭とも一致してしまう
            return len(head) >= 2 and wanted.startswith(head)
    return shown == wanted


def find_friend_in_list(xml_dump, wanted, display=None):
    """友達・フォロー中の一覧(tv_name)から、設定した名前の人の枠を全部返す（2件以上なら取り違えの恐れ）"""
    root = ET.fromstring(xml_dump)
    return [_node_box(n) for n in _display_nodes(root, display)
            if _resource_name(n) == "tv_name" and friend_name_matches(n.get("text"), wanted)]


def _post_cards(root, display):
    """投稿1件ずつの枠(cvRoot)を、画面の上から順に返す"""
    return [n for n in _display_nodes(root, display) if _resource_name(n) == "cvRoot"]


def find_latest_unpinned_post(xml_dump, display=None):
    """
    プロフィールの投稿一覧で、ピン留めでない最初の投稿の「時刻」の枠。見えていなければ None。
    ⚠️ ピン留めは複数ありうる（実測2件）。時刻は「1時間前」のような相対表示で比べにくいので、
    ピンの印(iv_top)が無い最初の投稿を直近とみなす。
    時刻の文字を押すのは、画像を押すと画像の拡大表示が開いてしまうため（文字は投稿の枠ごと反応する）。
    """
    root = ET.fromstring(xml_dump)
    for card in _post_cards(root, display):
        ids = {_resource_name(n) for n in card.iter("node")}
        if "iv_top" in ids:
            continue
        times = [n for n in card.iter("node") if _resource_name(n) == "tv_time" and (n.get("text") or "").strip()]
        if times:
            return _node_box(times[0])
    return None


def find_unfollowed_post(xml_dump, display=None):
    """
    タイムラインで、投稿者をまだフォローしていない投稿（「フォロー」ボタンがある投稿）の時刻の枠。無ければ None。
    ⚠️ タスクの「新規ユーザーを1人フォローする」には使わない。タイムラインからのフォローは数えられなかった
       （2026-10-12 実機の通しで 0/1回 のまま。行の「チャレンジ」から入る必要がある → GravityTaskWorker._do_follow）。
       タイムラインの部品の作りを残すために置いてある（タイムラインでフォローするとボタンが消え、その場で外せない）。
    """
    root = ET.fromstring(xml_dump)
    for card in _post_cards(root, display):
        follow = [n for n in card.iter("node") if _resource_name(n) == "btnFollow"
                  and (n.get("text") or "").strip() == "フォロー"]
        times = [n for n in card.iter("node") if _resource_name(n) == "tv_time" and (n.get("text") or "").strip()]
        if follow and times:
            return _node_box(times[0])
    return None


def parse_like_count(text):
    """いいね数の表示を数にする。「1.1K」のような丸めた表示や空は None（増減を比べられないため）"""
    text = unicodedata.normalize("NFKC", text or "").strip()
    return int(text) if text.isdigit() else None


def find_feed_like_targets(xml_dump, display=None):
    """
    投稿の一覧（ホームのタイムラインや、心のこもった「いいね」の一覧）で、ハートを押せる投稿を上から順に返す。
    戻り値: [{"key": (名前, 時刻), "like_box": ハートの枠, "count": いいね数 か None}, ...]

    ⚠️ 押す前後で「同じ投稿」を見つけ直すため、名前と時刻の組を目印にする（押すと一覧の位置がずれる。実測31px）。
       名前か時刻が画面の外にある投稿は返さない。
    ⚠️ 押してよいのは投稿の操作バー(includeFeedActionBar)の中のハートだけ。コメントにもハートがある。
    ⚠️ ハートの部品は押す前後で属性が変わらない。いいね済みかどうかは画面から分からないので、
       呼び出し側は押す前後のいいね数の増減で確かめること。
    """
    root = ET.fromstring(xml_dump)
    parent = {child: node for node in root.iter() for child in node}
    lists = [n for n in _display_nodes(root, display) if _resource_name(n) == "feedNewList"]
    bottom = _node_box(lists[0])[3] if lists else None
    targets = []
    for card in _post_cards(root, display):
        name = time_text = None
        like = count = None
        for node in card.iter("node"):
            rid = _resource_name(node)
            if rid == "shimmerTextView" and name is None:
                name = (node.get("text") or "").strip()
            elif rid == "tv_time" and time_text is None:
                time_text = (node.get("text") or "").strip()
            elif rid == "clLike" and parent.get(node) is not None \
                    and _resource_name(parent[node]) == "includeFeedActionBar":
                like = node
        if not (name and time_text and like is not None):
            continue
        box = _node_box(like)
        # ハートが一覧の下端で切れている投稿は、スクロールしてから押す
        if box is None or (bottom is not None and box[3] > bottom):
            continue
        counts = [c for c in like.iter("node") if _resource_name(c) == "tvLike"]
        count = parse_like_count(counts[0].get("text")) if counts else None
        targets.append({"key": (name, time_text), "like_box": box, "count": count})
    return targets


def feed_list_signature(xml_dump, display=None):
    """
    投稿の一覧の見た目の目印（各投稿の枠の位置と時刻）。送る前後で同じなら、一覧が動いていない（下まで来た）。
    ⚠️ いいね数は入れない。押すたびに変わるので、動いていないのに動いたと誤る
    """
    root = ET.fromstring(xml_dump)
    signature = []
    for card in _post_cards(root, display):
        times = tuple((n.get("text") or "").strip() for n in card.iter("node") if _resource_name(n) == "tv_time")
        signature.append((_node_box(card), times))
    return tuple(signature)


def find_task_challenge(xml_dump, title, display=None):
    """タスク画面で、タイトルが title の行の「チャレンジ」の枠。無ければ None（済み・受け取り待ち・画面の外）"""
    for row in parse_task_rows(xml_dump, display):
        if row["title"] == title and row["button"] == TASK_BUTTON_CHALLENGE:
            return row["button_box"]
    return None


ROULETTE_FREE_LABEL = "今日の初回チャンス"


def find_roulette_result_close(xml_dump, display=None):
    """
    ルーレットの結果のダイアログの × と、景品の表示（例「x300」）を返す。出ていなければ (None, "")。
    × は文字の無い押せる画像。「広告を見て再チャレンジ」と同じ枠の中にある押せる画像を × とみなす。
    """
    root = ET.fromstring(xml_dump)
    for node in _display_nodes(root, display):
        children = list(node)
        texts = [(c.get("text") or "") for c in node.iter("node")]
        if not any("広告を見て" in t for t in texts):
            continue
        closes = [c for c in children if c.get("class", "").endswith("Image")
                  and c.get("clickable") == "true" and not (c.get("text") or "").strip()]
        if len(closes) != 1:
            continue
        prize = next((t.strip() for t in texts if re.fullmatch(r"x\d+", t.strip())), "")
        return _node_box(closes[0]), prize
    return None, ""


def find_point_shop_buttons(xml_dump, display=None):
    """タスク画面「ポイントを使う」のカードの「交換する」を、並び順(0番目から)で返す。カードの名前は画像で読めない"""
    root = ET.fromstring(xml_dump)
    parent = {child: node for node in root.iter() for child in node}
    found = []
    for node in _display_nodes(root, display):
        if _resource_name(node) == "btnPointConsume" and _has_ancestor(node, parent, "rvPointConsumeItem"):
            card = parent.get(node)
            index = int(card.get("index", "0")) if card is not None else 0
            found.append((index, _node_box(node)))
    return [box for _, box in sorted(found)]


# ====================================================
# 💬 音声ルームのチャット欄（意味で読む）
# ====================================================
# チャット欄の行を「誰が何を言ったか」「どんなお知らせか」で読む
# （2026-10-11 本人の希望「チャット欄の情報理解を高めて、後々の開発に活かしたい」）。
# 自動返信は、ペアの「対象」が「すべての文字（今まで通り）」なら監視範囲の文字を部品を問わず読み（意図した仕様）、
# それ以外の対象（人の発言だけ・お知らせだけ・［参加したとき］など）ならここで読んだ行を使う（2026-10-15〜）。
# 部品は開発ログ.md「チャット欄（rvMessages）の部品」に表がある。

CHAT_KIND_MESSAGE = "message"            # 人の発言（名前と本文）
CHAT_KIND_NOTICE = "notice"              # お知らせの行（参加・いいね・ルーム名の変更など）
CHAT_KIND_ANNOUNCEMENT = "announcement"  # アナウンス（見出し＋本文）
CHAT_KIND_UNKNOWN = "unknown"            # 文字はあるが、まだ知らない形の行

# お知らせの文言 → 種類。(?P<subject>) は、誰が・何に、の部分
CHAT_NOTICE_PATTERNS = (
    ("join", re.compile(r"^(?P<subject>.+?)が音声ルームに参加しました$")),
    ("like", re.compile(r"^(?P<subject>.+?)さんが音声ルームにいいねをしました$")),
    ("mic", re.compile(r"^(?P<subject>.+?)がマイクをもらいました$")),
    ("rename", re.compile(r"^ルーム名を(?P<subject>.+?)に変更しました$")),
)


def chat_notice_kind(text):
    """お知らせの文言から (種類, 誰が・何に) を返す。知らない文言は ("", "")"""
    for kind, pattern in CHAT_NOTICE_PATTERNS:
        m = pattern.match((text or "").strip())
        if m:
            return kind, m.group("subject").strip()
    return "", ""


def parse_chat_rows(xml_dump, display=None):
    """
    音声ルームのチャット欄(rvMessages)を、1行ずつ意味で読む（画面の上から順）。
    戻り値: [{"kind": CHAT_KIND_*, "name": 名前, "text": 本文, "notice": お知らせの種類,
              "subject": お知らせの誰が・何に, "welcome": 「ようこそ！」ボタンがあるか,
              "box": 行の枠, "parts": 行の中の部品のIDの並び}, ...]

    ⚠️ アナウンスの本文と人の発言の本文は、どちらも同じID `tvContent`。行の中に `tvUser`（アナウンスの見出し）が
       あるかで見分ける。名前(`shimmerTextView`)と本文は別の部品なので、行の単位でまとめて読む。
    ⚠️ 画面の端で切れて文字が見えない行は返さない（スクロールすれば読める）。
    """
    root = ET.fromstring(xml_dump)
    lists = [n for n in _display_nodes(root, display) if _resource_name(n) == "rvMessages"]
    if not lists:
        return []
    rows = []
    for row in lists[0]:
        parts, texts = [], {}
        for node in row.iter("node"):
            rid = _resource_name(node)
            if rid and rid not in parts:
                parts.append(rid)
            text = (node.get("text") or "").strip()
            if rid and text:
                texts.setdefault(rid, text)
        if not texts:
            continue
        item = {"kind": CHAT_KIND_UNKNOWN, "name": "", "text": "", "notice": "", "subject": "",
                "welcome": texts.get("tvBtn") == "ようこそ！", "box": _node_box(row), "parts": tuple(parts)}
        if "tvUser" in texts:
            item.update(kind=CHAT_KIND_ANNOUNCEMENT, text=texts.get("tvContent", ""),
                        name=re.sub(r"さんはアナウンスを更新した$", "", texts["tvUser"]).strip())
        elif "shimmerTextView" in texts or "tvContent" in texts:
            item.update(kind=CHAT_KIND_MESSAGE, name=texts.get("shimmerTextView", ""), text=texts.get("tvContent", ""))
        elif "tvText" in texts:
            notice, subject = chat_notice_kind(texts["tvText"])
            item.update(kind=CHAT_KIND_NOTICE, text=texts["tvText"], notice=notice, subject=subject)
        else:
            item["text"] = " / ".join(texts.values())
        rows.append(item)
    return rows


# ====================================================
# 🔑 キーワードのペアの「対象」（どこに出た文字に反応するか）
# ====================================================
# 2026-10-15 本人と（全部任せる）: 範囲の文字を全部拾うと、人の名前・席番号・広告・ルーム名にワードが
# 含まれていても反応する。チャット欄の行を意味で読み（parse_chat_rows）、ペアごとに対象を選べるようにした。
# 既存のペアは KEYWORD_TARGET_ANY のまま（今まで通りの動き）。
KEYWORD_TARGET_ANY = "any"            # 監視範囲の中の文字なら何でも（今まで通り）
KEYWORD_TARGET_MESSAGE = "message"    # 人の発言の本文だけ
KEYWORD_TARGET_NOTICE = "notice"      # お知らせの行だけ
# お知らせの種類そのものをきっかけにする。検知ワードの欄には、この見出しが入る（文言を打たなくてよい）
KEYWORD_EVENT_TARGETS = {
    "join": "［参加したとき］",
    "like": "［ルームにいいねしたとき］",
    "mic": "［マイクをもらったとき］",
    "rename": "［ルーム名を変えたとき］",
}
KEYWORD_TARGET_LABELS = {
    KEYWORD_TARGET_ANY: "すべての文字（今まで通り）",
    KEYWORD_TARGET_MESSAGE: "人の発言の本文だけ",
    KEYWORD_TARGET_NOTICE: "お知らせの行だけ",
    **KEYWORD_EVENT_TARGETS,
}
# 一覧に添える短い印（今まで通りのペアには付けない）
KEYWORD_TARGET_TAGS = {KEYWORD_TARGET_MESSAGE: "〔発言〕", KEYWORD_TARGET_NOTICE: "〔お知らせ〕"}
# キーワードタブのペアの一覧の高さ（行）。ペアの数に合わせ、この範囲に収める。超えた分は一覧の中でスクロールする。
# ⚠️ 高さを決めないと Tk の既定の10行になり、ペアが1件でも9行分が空いて、検知ワードの欄の上に大きな隙間ができていた
#    （一覧の背景がタブの地と同じ色だったので、空いた行が隙間に見えた。下の手入力送信の欄も窓の外へ押し出されていた。
#    2026-12-10 本人「検知ワードの入力欄の上の隙間が気になる」。本人のセットは9つともペア1件）
KEYWORD_LIST_MIN_ROWS = 3
KEYWORD_LIST_MAX_ROWS = 8
# 一覧の背景。手入力送信の欄（CTkTextbox）と同じ色にして、タブの地（#2b2b2b）と見分けられるようにする
KEYWORD_LIST_BG = "#1d1e1e"
# 返信ワードの欄・手入力送信の欄の高さ（行）。中身の行数（折り返しを含む）に合わせ、この範囲に収める。超えた分は欄の中でスクロールする。
# ⚠️ 返信ワードの欄は前は1行の欄で、8〜11行ある返信ワードも1行目しか見えなかった
#    （2026-12-10 本人「入力欄の1行分しか見えてない…1〜7と表示されている場合、ちゃんとそれらも表示されるように」）
KEYWORD_REPLY_MIN_LINES = 2
KEYWORD_REPLY_MAX_LINES = 15
MANUAL_BOX_MIN_LINES = 2
MANUAL_BOX_MAX_LINES = 12

# タブの見出しボタンの最低の幅（拡大率をかける前の値）。文字の方が長い見出しは、文字に合わせて広がったまま（切れない）。
# ⚠️ customtkinter は見出しを文字の幅ぴったりのボタンにするので、2文字の「AI」は 32px（125%）しかなく押しづらかった
#    （2026-12-10 本人「AIの表記の狭さだとクリックしづらい」）。72 なら本人の窓（幅812px）に7つ並べて 638px で収まる
TAB_BUTTON_MIN_WIDTH = 72


def widen_tab_buttons(tabview, min_width=TAB_BUTTON_MIN_WIDTH):
    """
    CTkTabview の見出しボタンに最低の幅を持たせる（押せる広さを揃える）。タブを全部足したあとに呼ぶこと
    （customtkinter はタブを足すたびに見出しを並べ直す）。
    ⚠️ 見出しのボタンは customtkinter の内側（_segmented_button._buttons_dict）にしか無い。版が変わって無くなっていたら何もしない
    """
    buttons = getattr(getattr(tabview, "_segmented_button", None), "_buttons_dict", None) or {}
    for button in buttons.values():
        button.configure(width=min_width)


def text_count(text, *options):
    """
    tk.Text の count を、先頭から最後まで数えて int で返す（例: text_count(t, "update", "ypixels") は中身の高さの画素）。
    ⚠️ tkinter の count は、0 のとき None・数え方が1つのとき (n,) のタプル・"update" を付けると n を返す（Python の版でも違う）
    """
    res = text.count("1.0", "end", *options)
    if res is None:
        return 0
    if isinstance(res, (tuple, list)):
        return int(res[0]) if res else 0
    return int(res)
# 返信ワードに書くと、相手の名前に置き換わる
KEYWORD_NAME_PLACEHOLDER = "{名前}"
# 「誰が」が人の名前のお知らせ（ルーム名の変更は、新しいルーム名なので名前にしない）
NOTICE_KINDS_WITH_PERSON = ("join", "like", "mic")


def clean_display_name(name):
    """チャット欄の名前は長いと「名前..」と切れて出る。末尾の「..」「…」と空白を除く"""
    return re.sub(r"(\s*(\.\.+|…)\s*)+$", "", (name or "").strip())


def render_reply(template, name=""):
    """返信ワードの {名前} を相手の名前に置き換える（名前が読めないときは空にする）"""
    return (template or "").replace(KEYWORD_NAME_PLACEHOLDER, clean_display_name(name))


def chat_row_key(row):
    """
    チャット欄の行の目印（返信済みかを覚えるのに使う）。発言は「名前: 本文」、お知らせは文言そのもの。
    ⚠️ 名前が画面の上で切れて読めない発言は None（目印に使わない）。上へ流れて名前が切れると、
       同じ発言の目印が「名前: 本文」から「本文」に変わり、返信済みと分からずにもう一度返してしまう
    """
    if row["kind"] == CHAT_KIND_MESSAGE:
        return f"{row['name']}: {row['text']}" if row["name"] and row["text"] else None
    if row["kind"] == CHAT_KIND_NOTICE:
        return row["text"] or None
    return None


def match_keyword_rows(rows, target, trigger_word, y_min, y_max, ignore_words=()):
    """
    チャット欄の行のうち、対象が target のペアに当たる行を [(行の目印, 縦の位置, 名前), ...] で返す（上から順）。
    監視範囲(y_min〜y_max)の外の行は数えない（範囲で見る、という今までの考え方を保つ）。
    """
    found = []
    for row in rows or []:
        box, key = row.get("box"), chat_row_key(row)
        if not box or not key:
            continue
        center_y = (box[1] + box[3]) / 2
        if not (y_min <= center_y <= y_max):
            continue
        text = row["text"]
        if target in KEYWORD_EVENT_TARGETS:
            if row["kind"] != CHAT_KIND_NOTICE or row["notice"] != target:
                continue
        elif target == KEYWORD_TARGET_MESSAGE:
            if row["kind"] != CHAT_KIND_MESSAGE or trigger_word not in text:
                continue
        elif target == KEYWORD_TARGET_NOTICE:
            if row["kind"] != CHAT_KIND_NOTICE or trigger_word not in text:
                continue
        else:
            continue
        if target not in KEYWORD_EVENT_TARGETS and any(w in text for w in ignore_words):
            continue
        if row["kind"] == CHAT_KIND_MESSAGE:
            name = row["name"]
        else:
            name = row["subject"] if row["notice"] in NOTICE_KINDS_WITH_PERSON else ""
        found.append((key, center_y, name))
    return found


def name_in_text(text):
    """今まで通りのペアで当たった文字から、名前を読み取れるなら返す（参加・いいね・マイクのお知らせの文型）"""
    kind, subject = chat_notice_kind(text)
    return subject if kind in NOTICE_KINDS_WITH_PERSON else ""


# ====================================================
# 🤖 チャット欄の行を AI の出来事にする（設計書/03 の 3.1、段階5）
# ====================================================
class GravityChatBridge:
    """
    監視ループが読んだチャット欄の行（parse_chat_rows）から、新しい行だけを AI の出来事にして渡す。
    監視スレッドから呼ばれる。AI へ渡すのは on_events（呼び出し側で runtime.submit する）。

    - 「新しい行」は、画面に出ている行の目印ごとの数を前回と比べて決める（同じ画面を何周読んでも1回だけ。T30）。
      同じ人が同じ文を2回言ったら、2つ目は数が増えるので新しい行になる
    - 渡し始めた最初の画面にあった行は「前からあった」（backlog）として渡す（反応はしない。会話の流れとしてだけ使う）
    - ⚠️ 前回知っていた行より上に新しく出た行も「前からあった」にする。チャット欄を上へ戻して昔の発言を読んだとき、
      それに AI が今さら反応しないように。前回の行が1つも残っていない（画面が丸ごと変わった）ときも同じ
    - 自分の発言（手入力で送った文・自動返信の文・このアカウントの名前の発言）は is_self（AI は反応しない。設計書/06 の 9章）。
      このアカウントが誰か（参加・いいね・マイク）のお知らせも自分のこと。名前は切れて出るので friend_name_matches で比べる
    - アナウンス・読めない行・名前が切れた発言は渡さない
    """
    MAX_TEXT = 300

    def __init__(self, on_events, active=lambda: True, self_names=lambda: [], clock=time.time, on_room=None,
                 account=lambda: "", on_own_name=None):
        self._on_events = on_events     # (list[AgentEvent]) -> None
        # () -> 今チャットしている GRAVITY のアカウントの名前か (名前, 名前が分かっているか)（出来事の meta["account"] に付ける）
        self.account = account
        self._on_own_name = on_own_name  # (名前, 本文) -> None。自分が送った文の行の名前＝自分のアカウント名（覚えるため）
        self.active = active            # 渡してよいか（AIが動いていて、本人がスイッチをONにしている）
        self.self_names = self_names    # () -> このアカウントの表示名のリスト（監視スレッドから呼ばれる）
        self._clock = clock
        self._counts = None             # 前回の画面の {行の目印: 数}。None = まだ読んでいない
        self._seq = 0
        self._on_room = on_room         # (dict) -> None。ルームの様子が変わったら知らせる
        self._room = None
        self._announcement = ""         # 最後に見えたアナウンス（流れて見えなくなっても覚えておく）

    def on_room(self, info, rows=()):
        """ルームの様子（read_room_info）とアナウンスの行を受け取り、変わっていたら知らせる"""
        for row in rows or []:
            if row.get("kind") == CHAT_KIND_ANNOUNCEMENT and row.get("text"):
                self._announcement = row["text"][:self.MAX_TEXT]
        if info is None:
            return
        room = dict(info, announcement=self._announcement)
        if room != self._room:
            self._room = room
            if self._on_room is not None:
                self._on_room(dict(room))

    def reset(self):
        """次に読む画面を「前からあった」扱いにする（監視を始め直した・ルームを出た・渡すのを止めていた）"""
        self._counts = None

    def on_rows(self, rows, is_own_text=lambda text: False):
        """新しい行を出来事にして渡す。渡した出来事のリストを返す"""
        first = self._counts is None
        previous = self._counts or {}
        counts, seen, marks = {}, {}, []
        for row in rows or []:
            key = chat_row_key(row)
            if not key:
                marks.append(None)
                continue
            counts[key] = counts.get(key, 0) + 1
            seen[key] = seen.get(key, 0) + 1
            marks.append((key, seen[key] > previous.get(key, 0)))     # (目印, 新しいか)
        self._counts = counts
        known_positions = [i for i, m in enumerate(marks) if m and not m[1]]
        last_known = known_positions[-1] if known_positions else None
        whole_screen_changed = bool(previous) and last_known is None

        now = self._clock()
        my_names = list(self.self_names() or [])
        info = self.account() or ""
        account, account_named = info if isinstance(info, tuple) else (info, True)
        account = account or ""

        def is_me(name):
            return bool(name) and any(friend_name_matches(name, mine) for mine in my_names)

        events = []
        for i, (row, mark) in enumerate(zip(rows or [], marks)):
            if not mark or not mark[1] or row["kind"] not in (CHAT_KIND_MESSAGE, CHAT_KIND_NOTICE):
                continue
            backlog = first or whole_screen_changed or (last_known is not None and i < last_known)
            self._seq += 1
            text = (row["text"] or "")[:self.MAX_TEXT]
            if row["kind"] == CHAT_KIND_MESSAGE:
                kind, speaker = AGENT_KIND_MESSAGE, row["name"]
                sent_by_me = bool(is_own_text(row["text"]))
                if sent_by_me and speaker and not backlog and self._on_own_name is not None:
                    self._on_own_name(speaker, row["text"] or "")   # 自分が送った文の行の名前は、自分のアカウント名（かも）
                is_self = is_me(speaker) or sent_by_me
            else:
                kind = AGENT_KIND_NOTICE
                speaker = row["subject"] if row["notice"] in NOTICE_KINDS_WITH_PERSON else None
                is_self = is_me(speaker)
            events.append(AgentEvent(
                event_id=new_agent_event_id(), kind=kind, source=AGENT_SOURCE_GRAVITY,
                key=f"gravity:{mark[0]}#{self._seq}", speaker=speaker or None, text=text, observed_at=now,
                meta={"backlog": backlog, "notice": row.get("notice", ""), "account": account,
                      "account_named": bool(account_named)}, is_self=is_self))
        if events:
            self._on_events(events)
        return events


# GRAVITYの音声ルームのチャット欄と入力欄の部品（GRAVITY画面部品.md。ゲストの画面で実測）
CHAT_LIST_ID = "rvMessages"     # チャット欄の一覧。⚠️ 上端は画面で変わる（実測 159 と 248）。決め打ちせず毎回探す
ROOM_INPUT_ID = "etText"        # 入力欄。空のときは案内文「メッセージを送信」が文字として入っている
ROOM_INPUT_HINT = "メッセージを送信"


ROOM_SHEET_ID = "design_bottom_sheet"     # 下から出るシート（チャットの入力・人の情報・ギフトなど）
ROOM_SEND_ID = "btnSend"                   # チャットの入力のシートの「送る」

# チャット欄が読めないときの案内（2026-10-16 本人「チャット欄が見つかりませんと表示される」）。
# ⚠️ シートが開いていると、画面の読み取りにはシートの部品しか出ず、後ろのルーム（チャット欄）が隠れる。
#    ルームは開いているのに「ルームを開くと」と案内すると、何をすればよいか分からない
CHAT_HIDDEN_BY_INPUT = ("✍️ チャットの入力欄が開いているあいだは、後ろのチャット欄が隠れて読めません。"
                        "打ち終えるか、MuMuで戻る（BACK）を押して入力欄を閉じると、また読み始めます。")
CHAT_HIDDEN_BY_SHEET = ("⏳ ルームの上に、下から出る画面（シート）が開いていて、チャット欄が隠れています。"
                        "閉じると、また読み始めます。")
CHAT_NOT_IN_ROOM = "⏳ 音声ルームのチャット欄が見つかりません。ルームを開くと読み始めます。"


def chat_missing_message(xml_dump, display=None):
    """チャット欄が読めないとき、どうすれば読めるようになるかの案内（入力欄・シート・ルームの外）"""
    if find_by_id(xml_dump, ROOM_SHEET_ID, display):
        if find_by_id(xml_dump, ROOM_INPUT_ID, display) and find_by_id(xml_dump, ROOM_SEND_ID, display):
            return CHAT_HIDDEN_BY_INPUT
        return CHAT_HIDDEN_BY_SHEET
    return CHAT_NOT_IN_ROOM


def find_chat_list_bounds(xml_dump, display=None):
    """
    音声ルームのチャット欄（rvMessages）の枠 (左, 上, 右, 下)。無ければ None（ルームの画面でない・小さくしている）。
    「範囲を選ばずに開始」では、これを監視範囲の代わりにする（2026-10-15 本人「範囲選択する必要がなくなるかも」）
    """
    boxes = find_by_id(xml_dump, CHAT_LIST_ID, display)
    return boxes[0] if boxes else None


# --- 監視中にルームの画面へ戻す（2026-11-12 本人「この画面（ミニプロフィール）の時にエミュの自動スクロールが発動している場合、
#     自動的に元の音声ルームの画面に戻るようにしてほしい。他の画面になったときも同様に」）。自動スクロールが ON のときだけ ---
GRAVITY_PACKAGE = "anonymous.sns.community.gravity"     # MuMu の「アプリ複製」も同じパッケージ名
RE_DUMPSYS_HIST = re.compile(r"^\s*\* Hist\s+#\d+:")
# 画面の積み重なりを読む命令。全部読むと700行あるので、区切り・積まれた画面・前面の行だけにする（MuMu で1回0.07秒。2026-11-12 実測）
DUMPSYS_HISTORY_COMMAND = "dumpsys activity activities | grep -e 'Display #' -e 'Hist ' -e topResumedActivity"

ROOM_OK = "ok"              # ルームの画面で、チャット欄が見えている
ROOM_BACK = "back"          # ルームの上に GRAVITY の別の画面（ミニプロフィールなど）が重なっている → 戻るで1枚閉じる
ROOM_SHEET = "sheet"        # ルームの上に、入力欄ではないシート（ギフト・機能一覧など）→ 戻るで閉じる
ROOM_BUBBLE = "bubble"      # ルームを小さくしている → 画面の右の丸を押す
ROOM_TYPING = "typing"      # チャットの入力のシートが開いている → 触らない（打っている途中かもしれない）
ROOM_LOST = "lost"          # ルームではない画面で、戻り方が分からない（ルームに入っていない・別のアプリ）→ 止めて待つ
ROOM_UNKNOWN = "unknown"    # 読めない・ルームの画面だがチャット欄もシートも無い（開いた直後など）→ 今まで通り
# ルームの画面ではないとして、自動スクロールと入力を止める状態
ROOM_AWAY_ACTIONS = frozenset({ROOM_BACK, ROOM_SHEET, ROOM_BUBBLE, ROOM_LOST})


def parse_display_history(dumpsys_text, display):
    """
    `dumpsys activity activities` から、そのディスプレイに積まれている画面「パッケージ/クラス」を、上から順に返す。読めなければ []。
    ⚠️ 「* Hist  #N:」の行は「Display #番号 (activities from top to bottom)」の区切りの中に、上から並ぶ（2026-11-12 実測。
       ルームの下に MainActivity が積まれていた）。出力の後半の、同じ画面を別の番号で並べ直した区切りには Hist の行が無い
    """
    if display is None:
        return []
    history, current = [], None
    for line in (dumpsys_text or "").splitlines():
        m = RE_DUMPSYS_DISPLAY.match(line)
        if m:
            if history:
                break
            current = m.group(1)
            continue
        if current == str(display) and RE_DUMPSYS_HIST.match(line):
            component = parse_top_activity(line)
            if component:
                history.append(component)
    return history


def plan_room_return(history, xml_dump, display, package):
    """
    監視中に、音声ルームの画面（チャット欄が見えている）へどう戻すか。戻り値: (ROOM_*, 押す位置 または None)
    ⚠️ ルームの画面そのものでは戻るを押さない（ルームから出る・小さくなる）。シートが見えているときだけ戻るでシートを閉じる
    ⚠️ 戻るを押すのは、ルームより上に積まれた画面が全部 GRAVITY のときだけ（戻るを押していけば必ずルームに着く）
    """
    if not history or not package:
        return ROOM_UNKNOWN, None
    if history[0].partition("/")[0] != package:
        return ROOM_LOST, None          # 別のアプリが前に出ている
    if is_voice_room_screen(history[0]):
        if find_by_id(xml_dump, CHAT_LIST_ID, display):
            return ROOM_OK, None
        if find_by_id(xml_dump, ROOM_SHEET_ID, display):
            if find_by_id(xml_dump, ROOM_INPUT_ID, display) and find_by_id(xml_dump, ROOM_SEND_ID, display):
                return ROOM_TYPING, None
            return ROOM_SHEET, None
        return ROOM_UNKNOWN, None        # ルームの画面だがチャット欄もシートも無い（開いた直後・お知らせの窓など）→ 触らない
    for component in history[1:]:
        if component.partition("/")[0] != package:
            break
        if is_voice_room_screen(component):
            return ROOM_BACK, None
    bubbles = find_by_id(xml_dump, "bpvVoiceRoom", display)
    if bubbles:
        return ROOM_BUBBLE, box_center(bubbles[0])
    return ROOM_LOST, None


SCROLL_START_MARGIN = 8     # なぞり始めを、押せる部品の端からこれだけ離す（px）


def scroll_start_x(xml_dump, display, start_y, screen_width):
    """
    自動スクロールのなぞり始めの x。高さ start_y の横一列のうち、押せる部品（押せる・長押しできる）の無い区間で、
    いちばん広い所の真ん中。チャット欄が見えていれば、その左右の中だけで選ぶ。空いた所が無ければ None（なぞらない）。
    ⚠️ なぞりが重いときにタップとして届いても、何も押さないため（2026-11-14 見直し: 真ん中の x=270 は、
       アナウンスの画像（x 37〜386）やミッションの札（x 0〜292）の上だった）
    """
    try:
        root = ET.fromstring(xml_dump)
    except ET.ParseError:
        return None
    box = find_chat_list_bounds(xml_dump, display)
    left, right = (box[0], box[2]) if box else (0, screen_width)
    taken = []
    for node in _display_nodes(root, display):
        if node.get("clickable") != "true" and node.get("long-clickable") != "true":
            continue
        b = _node_box(node)
        if b and b[1] - SCROLL_START_MARGIN <= start_y <= b[3] + SCROLL_START_MARGIN:
            taken.append((b[0] - SCROLL_START_MARGIN, b[2] + SCROLL_START_MARGIN))
    best, x = None, left
    for a, b in sorted(taken) + [(right, right)]:
        # 同じ広さなら右側（左はしには、ほかの行のアイコンが並ぶ）
        if a > x and (best is None or min(a, right) - x >= best[1] - best[0]):
            best = (x, min(a, right))
        x = max(x, b)
        if x >= right:
            break
    if best is None or best[1] - best[0] < 2 * SCROLL_START_MARGIN:
        return None
    return (best[0] + best[1]) // 2


# ====================================================
# 🗄️ 1. データ永続化 (SQLite3)
# ====================================================
class DatabaseManager:
    # logsテーブルに残す最大件数。監視中は1行ログが出るたびにINSERTされるため、
    # 上限を設けないとDBが際限なく肥大化する。
    MAX_LOG_ROWS = 5000

    def __init__(self, db_name=DB_FILE):
        self.db_name = db_name
        self._log_insert_count = 0
        self.init_db()

    @contextlib.contextmanager
    def get_connection(self):
        """
        接続を作り、ブロックを抜けるときにコミットして必ず閉じる。
        以前は接続を閉じておらず、GCによる解放任せになっていた。
        呼び出し側の `with self.get_connection() as conn:` はそのまま使える。
        """
        conn = sqlite3.connect(self.db_name, timeout=10.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            yield conn
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def init_db(self):
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                # ログ用テーブル
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS logs (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp TEXT,
                        message TEXT
                    )
                ''')
                # 設定用テーブル（座標・自動スクロール等の単一値設定）
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS settings (
                        key TEXT PRIMARY KEY,
                        value TEXT
                    )
                ''')
                # キーワードセット（グループ）テーブル。セットごとに有効/無効を切り替えられる
                # enabled_at: 有効にした順番（大きいほど後）。同じ検知ワードが複数の有効なセットにあるときは、後から有効にした
                # セットのペアを使う（_migrate_keyword_set_enabled_at_column・KEYWORD_SET_PRIORITY_ORDER）
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS keyword_sets (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT UNIQUE,
                        enabled INTEGER DEFAULT 1,
                        sort_order INTEGER DEFAULT 0,
                        enabled_at INTEGER DEFAULT 0
                    )
                ''')
                # キーワード（検知ワード⇔返信ワード）テーブル。set_idでキーワードセットに属する
                # enabled: ペア単位の有効/無効。0のペアはセットが有効でも監視対象から外れる
                # target: どこに出た文字に反応するか（KEYWORD_TARGET_*、KEYWORD_EVENT_TARGETS のキー）
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS keywords (
                        set_id INTEGER,
                        trigger_word TEXT,
                        reply_message TEXT,
                        enabled INTEGER DEFAULT 1,
                        target TEXT DEFAULT 'any',
                        PRIMARY KEY (set_id, trigger_word)
                    )
                ''')
                # 保存したタイマー（プリセット）テーブル。名前を付けて何個でも登録し、一覧から呼び出せる。
                # settingsテーブルのtimer_hours等は「最後に使った時間」として引き続き使うため、こことは別物。
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS timer_presets (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        name TEXT UNIQUE,
                        total_seconds INTEGER NOT NULL,
                        sort_order INTEGER DEFAULT 0
                    )
                ''')
                # よく使う読み上げ文（定型文）。PCの読み上げタブとスマホの両方から呼び出せる
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS speech_phrases (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        text TEXT UNIQUE,
                        sort_order INTEGER DEFAULT 0
                    )
                ''')
                conn.commit()

                self._migrate_legacy_keywords_table(conn, cursor)
                self._migrate_keyword_enabled_column(conn, cursor)
                self._migrate_keyword_target_column(conn, cursor)
                self._migrate_keyword_set_enabled_at_column(conn, cursor)
                self._cleanup_legacy_backup_table(conn, cursor)

                # デフォルトセットが1つも無ければ作成する（初回起動時、またはマイグレーション後）
                cursor.execute('SELECT COUNT(*) FROM keyword_sets')
                set_count = cursor.fetchone()[0]
                if set_count == 0:
                    cursor.execute(
                        'INSERT INTO keyword_sets (name, enabled, sort_order) VALUES (?, 1, 0)',
                        ("デフォルト",)
                    )
                    default_set_id = cursor.lastrowid
                    conn.commit()

                    # 初回起動時はデフォルトキーワードをデフォルトセットに投入
                    cursor.execute('SELECT COUNT(*) FROM keywords')
                    kw_count = cursor.fetchone()[0]
                    if kw_count == 0:
                        for k, v in DEFAULT_KEYWORDS.items():
                            cursor.execute(
                                'INSERT OR REPLACE INTO keywords (set_id, trigger_word, reply_message) VALUES (?, ?, ?)',
                                (default_set_id, k, v)
                            )
                        conn.commit()
        except sqlite3.Error as e:
            safe_print(f"DB初期化エラー: {e}")

    def _migrate_legacy_keywords_table(self, conn, cursor):
        """
        旧バージョン（キーワードセット導入前）のkeywordsテーブルは
        trigger_word単独が主キーで、set_idの概念が無かった。
        既存データがある場合は「デフォルト」セットを作成し、その中に移す。
        すでに新しいスキーマ(set_id列あり)であれば何もしない。
        """
        try:
            cursor.execute("PRAGMA table_info(keywords)")
            columns = [row[1] for row in cursor.fetchall()]
            if "set_id" in columns:
                return  # 既に新しいスキーマなのでマイグレーション不要

            # 旧テーブル（set_id列が無い）が存在する場合、退避してから作り直す
            cursor.execute("SELECT trigger_word, reply_message FROM keywords")
            legacy_rows = cursor.fetchall()

            cursor.execute("ALTER TABLE keywords RENAME TO keywords_legacy_backup")
            cursor.execute('''
                CREATE TABLE keywords (
                    set_id INTEGER,
                    trigger_word TEXT,
                    reply_message TEXT,
                    enabled INTEGER DEFAULT 1,
                    PRIMARY KEY (set_id, trigger_word)
                )
            ''')

            if legacy_rows:
                cursor.execute(
                    'INSERT INTO keyword_sets (name, enabled, sort_order) VALUES (?, 1, 0)',
                    ("デフォルト",)
                )
                default_set_id = cursor.lastrowid
                for trigger_word, reply_message in legacy_rows:
                    cursor.execute(
                        'INSERT OR REPLACE INTO keywords (set_id, trigger_word, reply_message) VALUES (?, ?, ?)',
                        (default_set_id, trigger_word, reply_message)
                    )

            conn.commit()
            safe_print(f"旧キーワードデータ({len(legacy_rows)}件)を「デフォルト」セットに移行しました。")
        except sqlite3.Error as e:
            safe_print(f"キーワードデータの移行中にエラー: {e}")

    def _migrate_keyword_enabled_column(self, conn, cursor):
        """
        ペア単位の有効/無効(enabled列)を後から追加したバージョンへの移行。
        既存DBのkeywordsテーブルにenabled列が無ければ追加し、既存ペアは全て有効(1)にする。
        """
        try:
            cursor.execute("PRAGMA table_info(keywords)")
            columns = [row[1] for row in cursor.fetchall()]
            if "enabled" in columns:
                return
            cursor.execute("ALTER TABLE keywords ADD COLUMN enabled INTEGER DEFAULT 1")
            cursor.execute("UPDATE keywords SET enabled = 1 WHERE enabled IS NULL")
            conn.commit()
            safe_print("keywordsテーブルにenabled列を追加しました（既存ペアは全て有効）。")
        except sqlite3.Error as e:
            safe_print(f"enabled列の追加中にエラー: {e}")

    def _migrate_keyword_target_column(self, conn, cursor):
        """
        ペアの「対象」(target列)を後から追加したバージョンへの移行。
        既存のペアは全て「すべての文字（今まで通り）」にする（動きを変えない）。
        """
        try:
            cursor.execute("PRAGMA table_info(keywords)")
            columns = [row[1] for row in cursor.fetchall()]
            if "target" in columns:
                return
            cursor.execute(f"ALTER TABLE keywords ADD COLUMN target TEXT DEFAULT '{KEYWORD_TARGET_ANY}'")
            cursor.execute("UPDATE keywords SET target = ? WHERE target IS NULL", (KEYWORD_TARGET_ANY,))
            conn.commit()
            safe_print("keywordsテーブルにtarget列を追加しました（既存ペアは全て今まで通り）。")
        except sqlite3.Error as e:
            safe_print(f"target列の追加中にエラー: {e}")

    def _migrate_keyword_set_enabled_at_column(self, conn, cursor):
        """
        セットの「有効にした順番」(enabled_at列)を後から追加したバージョンへの移行（2026-12-10）。
        既存のセットは全て 0（順番が同じなら一覧の並び順で決める。今までとほぼ同じ動き）。
        """
        try:
            cursor.execute("PRAGMA table_info(keyword_sets)")
            columns = [row[1] for row in cursor.fetchall()]
            if "enabled_at" in columns:
                return
            cursor.execute("ALTER TABLE keyword_sets ADD COLUMN enabled_at INTEGER DEFAULT 0")
            cursor.execute("UPDATE keyword_sets SET enabled_at = 0 WHERE enabled_at IS NULL")
            conn.commit()
            safe_print("keyword_setsテーブルにenabled_at列を追加しました（既存のセットは全て0）。")
        except sqlite3.Error as e:
            safe_print(f"enabled_at列の追加中にエラー: {e}")

    def _cleanup_legacy_backup_table(self, conn, cursor):
        """
        旧テーブルの移行時に作られる退避テーブル(keywords_legacy_backup)を削除する。
        keywordsが新スキーマ(set_id列あり)になっていれば移行は完了しているため、
        退避テーブルを残しておく理由はない。
        """
        try:
            cursor.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='keywords_legacy_backup'"
            )
            if not cursor.fetchone():
                return

            cursor.execute("PRAGMA table_info(keywords)")
            columns = [row[1] for row in cursor.fetchall()]
            if "set_id" not in columns:
                return  # 移行が完了していないので退避データは残しておく

            cursor.execute("DROP TABLE keywords_legacy_backup")
            conn.commit()
            safe_print("移行済みの退避テーブル(keywords_legacy_backup)を削除しました。")
        except sqlite3.Error as e:
            safe_print(f"退避テーブルの削除中にエラー: {e}")

    # --- 設定(単一値) ---
    def save_setting(self, key, value):
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)', (key, str(value)))
                conn.commit()
        except sqlite3.Error as e:
            safe_print(f"設定保存エラー: {e}")

    def get_setting(self, key, default_value=None):
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT value FROM settings WHERE key = ?', (key,))
                row = cursor.fetchone()
                return row[0] if row else default_value
        except sqlite3.Error:
            return default_value

    # --- キーワードセット ---
    def get_keyword_sets(self):
        """全キーワードセットを [{'id':, 'name':, 'enabled':}, ...] の形で返す（sort_order順）"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT id, name, enabled FROM keyword_sets ORDER BY sort_order, id')
                return [
                    {"id": row[0], "name": row[1], "enabled": bool(row[2])}
                    for row in cursor.fetchall()
                ]
        except sqlite3.Error:
            return []

    def create_keyword_set(self, name):
        name = name.strip()
        if not name:
            return False, "セット名を入力してください。", None
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT COALESCE(MAX(sort_order), -1) + 1, COALESCE(MAX(enabled_at), 0) + 1 FROM keyword_sets')
                next_order, next_enabled_at = cursor.fetchone()
                # 作ったセットは有効で始まるので、いちばん後に有効にしたセットとして扱う
                cursor.execute(
                    'INSERT INTO keyword_sets (name, enabled, sort_order, enabled_at) VALUES (?, 1, ?, ?)',
                    (name, next_order, next_enabled_at)
                )
                conn.commit()
                return True, "", cursor.lastrowid
        except sqlite3.IntegrityError:
            return False, "同じ名前のセットが既に存在します。", None
        except sqlite3.Error as e:
            return False, str(e), None

    def rename_keyword_set(self, set_id, new_name):
        new_name = new_name.strip()
        if not new_name:
            return False, "セット名を入力してください。"
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('UPDATE keyword_sets SET name = ? WHERE id = ?', (new_name, set_id))
                conn.commit()
            return True, ""
        except sqlite3.IntegrityError:
            return False, "同じ名前のセットが既に存在します。"
        except sqlite3.Error as e:
            return False, str(e)

    def delete_keyword_set(self, set_id):
        """セットと、それに属するキーワードを削除する。最後の1セットは削除させない（呼び出し側で確認済みの前提）"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM keywords WHERE set_id = ?', (set_id,))
                cursor.execute('DELETE FROM keyword_sets WHERE id = ?', (set_id,))
                conn.commit()
            return True, ""
        except sqlite3.Error as e:
            return False, str(e)

    def set_keyword_set_enabled(self, set_id, enabled):
        """
        セットの有効/無効を切り替える。有効にしたときは「いちばん後に有効にしたセット」にする（enabled_at）。
        同じ検知ワードが複数の有効なセットにあるときは、後から有効にしたセットのペアを使う
        （2026-12-10 本人「後から有効にした方を優先で有効にするようにしてほしい」）。
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                if enabled:
                    cursor.execute(
                        'UPDATE keyword_sets SET enabled = 1, '
                        'enabled_at = (SELECT COALESCE(MAX(enabled_at), 0) + 1 FROM keyword_sets) WHERE id = ?',
                        (set_id,)
                    )
                else:
                    cursor.execute('UPDATE keyword_sets SET enabled = 0 WHERE id = ?', (set_id,))
                conn.commit()
            return True, ""
        except sqlite3.Error as e:
            return False, str(e)

    def get_keyword_overrides(self, set_id):
        """
        有効なセット set_id のペアと同じ検知ワードを持つ、ほかの有効なセットのペアのうち、set_id の方が使われるものを
        [(ほかのセットの名前, 検知ワード), ...] で返す（set_id を有効にしたときに、何を上書きしたかを知らせるため）。
        ペアが無効(☐)のものは数えない。
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT o.name, ko.trigger_word
                    FROM keywords k
                    JOIN keyword_sets s ON k.set_id = s.id
                    JOIN keywords ko ON ko.trigger_word = k.trigger_word AND ko.set_id != k.set_id
                    JOIN keyword_sets o ON ko.set_id = o.id
                    WHERE k.set_id = ? AND s.enabled = 1 AND COALESCE(k.enabled, 1) = 1
                      AND o.enabled = 1 AND COALESCE(ko.enabled, 1) = 1
                      AND (o.enabled_at, o.sort_order, o.id) < (s.enabled_at, s.sort_order, s.id)
                    ORDER BY o.sort_order, o.id, ko.trigger_word
                ''', (set_id,))
                return cursor.fetchall()
        except sqlite3.Error:
            return []

    # --- キーワード ---
    def get_keywords_in_set(self, set_id):
        """
        指定セット内のペアを [{'trigger':, 'reply':, 'enabled':, 'target':}, ...] で返す
        （キーワードタブの一覧表示用）
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    'SELECT trigger_word, reply_message, COALESCE(enabled, 1), COALESCE(target, ?) '
                    'FROM keywords WHERE set_id = ?',
                    (KEYWORD_TARGET_ANY, set_id)
                )
                return [
                    {"trigger": row[0], "reply": row[1], "enabled": bool(row[2]), "target": row[3]}
                    for row in cursor.fetchall()
                ]
        except sqlite3.Error:
            return []

    def get_active_keyword_targets(self):
        """
        get_active_keywords と同じペアについて、{検知ワード: 対象} を返す。
        get_active_keywords の形（{検知ワード: 返信ワード}）は監視ループ・テストが広く使っているので変えず、横に並べる。
        """
        if self.get_setting(KEYWORD_AUTO_REPLY_SETTING, "1") != "1":
            return {}
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT k.trigger_word, COALESCE(k.target, ?)
                    FROM keywords k
                    JOIN keyword_sets s ON k.set_id = s.id
                    WHERE s.enabled = 1 AND COALESCE(k.enabled, 1) = 1
                    ORDER BY s.enabled_at, s.sort_order, s.id
                ''', (KEYWORD_TARGET_ANY,))
                return dict(cursor.fetchall())
        except sqlite3.Error:
            return {}

    def get_active_keywords(self):
        """
        有効になっているセットに属し、かつペア自体も有効なキーワードだけを
        1つの {検知ワード: 返信ワード} にまとめて返す。
        監視ループはセットの概念を意識せず、この結果だけを見れば良い。
        複数の有効セットで同じ検知ワードが重複している場合は、後から有効にしたセットのペアを使う
        （enabled_at の小さい順に並べて、後のもので上書きする。get_active_keyword_targets も同じ順にすること。
        ⚠️ 以前は順番を決めておらず、どのセットが勝つかは表の並び次第だった。2026-12-10 本人「後から有効にした方を優先」）。

        「キーワード自動返信」がOFFのときは、有効なセットがあっても空で返す。
        監視ループは元から「有効キーワードが0件なら何も送らない」作りなので、
        ここで止めればループ側を一切変えずに自動返信だけを切れる。
        画面の読み取り・ログ・手入力送信はそのまま動き続ける。
        """
        if self.get_setting(KEYWORD_AUTO_REPLY_SETTING, "1") != "1":
            return {}
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT k.trigger_word, k.reply_message
                    FROM keywords k
                    JOIN keyword_sets s ON k.set_id = s.id
                    WHERE s.enabled = 1 AND COALESCE(k.enabled, 1) = 1
                    ORDER BY s.enabled_at, s.sort_order, s.id
                ''')
                return dict(cursor.fetchall())
        except sqlite3.Error:
            return {}

    def upsert_keyword(self, set_id, trigger_word, reply_message, target=None):
        """
        新規追加は有効状態で作成し、既存ペアの更新時は現在の有効/無効をそのまま維持する。
        target を省くと、新規は「すべての文字（今まで通り）」、既存は今の対象のまま。
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                if target is None:
                    cursor.execute(
                        '''
                        INSERT INTO keywords (set_id, trigger_word, reply_message, enabled, target)
                        VALUES (?, ?, ?, 1, ?)
                        ON CONFLICT(set_id, trigger_word)
                        DO UPDATE SET reply_message = excluded.reply_message
                        ''',
                        (set_id, trigger_word, reply_message, KEYWORD_TARGET_ANY)
                    )
                else:
                    cursor.execute(
                        '''
                        INSERT INTO keywords (set_id, trigger_word, reply_message, enabled, target)
                        VALUES (?, ?, ?, 1, ?)
                        ON CONFLICT(set_id, trigger_word)
                        DO UPDATE SET reply_message = excluded.reply_message, target = excluded.target
                        ''',
                        (set_id, trigger_word, reply_message, target)
                    )
                conn.commit()
            return True, ""
        except sqlite3.Error as e:
            return False, str(e)

    def set_keyword_enabled(self, set_id, trigger_word, enabled):
        """ペア単位の有効/無効を切り替える"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    'UPDATE keywords SET enabled = ? WHERE set_id = ? AND trigger_word = ?',
                    (1 if enabled else 0, set_id, trigger_word)
                )
                conn.commit()
            return True, ""
        except sqlite3.Error as e:
            return False, str(e)

    def delete_keyword(self, set_id, trigger_word):
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    'DELETE FROM keywords WHERE set_id = ? AND trigger_word = ?',
                    (set_id, trigger_word)
                )
                conn.commit()
            return True, ""
        except sqlite3.Error as e:
            return False, str(e)

    # --- 保存したタイマー ---
    def get_timer_presets(self):
        """
        保存済みタイマーを [{'id':, 'name':, 'total_seconds':}, ...] の形で返す（sort_order順）。
        タイマータブの一覧表示用。
        """
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    'SELECT id, name, total_seconds FROM timer_presets ORDER BY sort_order, id'
                )
                return [
                    {"id": row[0], "name": row[1], "total_seconds": int(row[2])}
                    for row in cursor.fetchall()
                ]
        except sqlite3.Error:
            return []

    def create_timer_preset(self, name, total_seconds):
        """
        新しいタイマーを保存する。同名が既にある場合はIntegrityErrorになるので失敗を返す。
        上書きするかどうかは呼び出し側で確認し、update_timer_presetを使うこと。
        """
        name = name.strip()
        if not name:
            return False, "タイマー名を入力してください。", None
        if total_seconds <= 0:
            return False, "1秒以上の時間を設定してください。", None
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT COALESCE(MAX(sort_order), -1) + 1 FROM timer_presets')
                next_order = cursor.fetchone()[0]
                cursor.execute(
                    'INSERT INTO timer_presets (name, total_seconds, sort_order) VALUES (?, ?, ?)',
                    (name, int(total_seconds), next_order)
                )
                conn.commit()
                return True, "", cursor.lastrowid
        except sqlite3.IntegrityError:
            return False, "同じ名前のタイマーが既に保存されています。", None
        except sqlite3.Error as e:
            return False, str(e), None

    def update_timer_preset(self, preset_id, total_seconds):
        """既存タイマーの時間だけを書き換える（名前と並び順はそのまま）"""
        if total_seconds <= 0:
            return False, "1秒以上の時間を設定してください。"
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    'UPDATE timer_presets SET total_seconds = ? WHERE id = ?',
                    (int(total_seconds), preset_id)
                )
                conn.commit()
            return True, ""
        except sqlite3.Error as e:
            return False, str(e)

    def rename_timer_preset(self, preset_id, new_name):
        new_name = new_name.strip()
        if not new_name:
            return False, "タイマー名を入力してください。"
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    'UPDATE timer_presets SET name = ? WHERE id = ?',
                    (new_name, preset_id)
                )
                conn.commit()
            return True, ""
        except sqlite3.IntegrityError:
            return False, "同じ名前のタイマーが既に保存されています。"
        except sqlite3.Error as e:
            return False, str(e)

    def delete_timer_preset(self, preset_id):
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM timer_presets WHERE id = ?', (preset_id,))
                conn.commit()
            return True, ""
        except sqlite3.Error as e:
            return False, str(e)

    # --- 保存した読み上げ文（定型文） ---
    def get_speech_phrases(self):
        """保存済みの定型文を [{'id':, 'text':}, ...] で返す（登録順）"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT id, text FROM speech_phrases ORDER BY sort_order, id')
                return [{"id": row[0], "text": row[1]} for row in cursor.fetchall()]
        except sqlite3.Error:
            return []

    def create_speech_phrase(self, text):
        """
        定型文を保存する。同じ文が既にあれば、増やさずにその既存のidを返す
        （同じ文を何度も読み上げてから保存しても、一覧が重複で埋まらないように）。
        """
        text = (text or "").strip()
        if not text:
            return False, "保存する文を入力してください。", None
        text = text[:MAX_SPEECH_TEXT_LENGTH]
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT id FROM speech_phrases WHERE text = ?', (text,))
                existing = cursor.fetchone()
                if existing:
                    return True, "already", existing[0]

                cursor.execute('SELECT COALESCE(MAX(sort_order), -1) + 1 FROM speech_phrases')
                next_order = cursor.fetchone()[0]
                cursor.execute(
                    'INSERT INTO speech_phrases (text, sort_order) VALUES (?, ?)',
                    (text, next_order)
                )
                conn.commit()
                return True, "", cursor.lastrowid
        except sqlite3.Error as e:
            return False, str(e), None

    def delete_speech_phrase(self, phrase_id):
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM speech_phrases WHERE id = ?', (phrase_id,))
                conn.commit()
            return True, ""
        except sqlite3.Error as e:
            return False, str(e)

    # --- ログ ---
    def save_log(self, message):
        # ⚠️ AI API のキーらしい文字列は、DBに入れる前に伏せる（設計書/06 の 7章）
        message = redact_secrets(message)
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cursor.execute('INSERT INTO logs (timestamp, message) VALUES (?, ?)', (timestamp, message))

                # 毎回COUNTを取ると重いので、一定件数INSERTするごとにまとめて古い行を捨てる
                self._log_insert_count += 1
                if self._log_insert_count >= 200:
                    self._log_insert_count = 0
                    cursor.execute(
                        'DELETE FROM logs WHERE id NOT IN '
                        '(SELECT id FROM logs ORDER BY id DESC LIMIT ?)',
                        (self.MAX_LOG_ROWS,)
                    )
                conn.commit()
        except sqlite3.Error:
            pass

    def prune_logs(self):
        """起動時に呼び、過去バージョンでたまった古いログを上限件数まで削減する"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('SELECT COUNT(*) FROM logs')
                total = cursor.fetchone()[0]
                if total <= self.MAX_LOG_ROWS:
                    return 0
                cursor.execute(
                    'DELETE FROM logs WHERE id NOT IN '
                    '(SELECT id FROM logs ORDER BY id DESC LIMIT ?)',
                    (self.MAX_LOG_ROWS,)
                )
                conn.commit()
                return total - self.MAX_LOG_ROWS
        except sqlite3.Error:
            return 0


# ----------------------------------------------------
# 🖱️ 視覚的に範囲を選択するためのGUIクラス（tkinter Toplevelのまま流用）
# ----------------------------------------------------
class ScreenSelector:
    # これより小さい範囲は「ドラッグせずクリックしただけ」とみなして選択失敗にする
    MIN_SELECTION_SIZE = 20

    def __init__(self, parent):
        self.parent = parent
        self.root = tk.Toplevel(parent)
        self.root.attributes("-alpha", 0.3)

        # -fullscreen はプライマリモニタしか覆わないため、エミュレータをサブモニタに
        # 置いていると範囲選択できなかった。仮想デスクトップ全体を覆うように配置する。
        self.origin_x, self.origin_y, width, height = self._virtual_screen_geometry()
        self.root.overrideredirect(True)
        self.root.geometry(f"{width}x{height}+{self.origin_x}+{self.origin_y}")
        self.root.attributes("-topmost", True)
        self.root.config(cursor="cross")

        self.canvas = tk.Canvas(self.root, cursor="cross", bg="grey", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        # 枠なしウインドウには閉じるボタンが無いため、Escapeで抜けられるようにする
        self.root.bind("<Escape>", self.on_cancel)
        self.root.focus_force()

        self.start_x = self.start_y = self.end_x = self.end_y = 0
        self.rect = None
        self.coords = None
        self.error_message = None

    @staticmethod
    def _virtual_screen_geometry():
        """
        全モニタを含む仮想デスクトップの (左端X, 上端Y, 幅, 高さ) を返す。
        取得に失敗した場合はプライマリモニタのサイズにフォールバックする。
        """
        try:
            user32 = ctypes.windll.user32
            SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
            SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79
            x = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
            y = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
            w = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
            h = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
            if w > 0 and h > 0:
                return x, y, w, h
        except Exception:
            pass
        try:
            w, h = pyautogui.size()
            return 0, 0, int(w), int(h)
        except Exception:
            return 0, 0, 1920, 1080

    def on_press(self, event):
        self.start_x, self.start_y = event.x, event.y
        self.rect = self.canvas.create_rectangle(self.start_x, self.start_y, 1, 1, outline="red", width=2)

    def on_drag(self, event):
        if self.rect is not None:
            self.canvas.coords(self.rect, self.start_x, self.start_y, event.x, event.y)

    def on_cancel(self, event=None):
        self.coords = None
        self.root.destroy()

    def on_release(self, event):
        self.end_x, self.end_y = event.x, event.y

        left = min(self.start_x, self.end_x)
        top = min(self.start_y, self.end_y)
        right = max(self.start_x, self.end_x)
        bottom = max(self.start_y, self.end_y)

        if (right - left) < self.MIN_SELECTION_SIZE or (bottom - top) < self.MIN_SELECTION_SIZE:
            # クリックしただけ・極端に狭い範囲だと監視範囲として意味を成さないので選択失敗にする
            self.coords = None
            self.error_message = (
                "❌ 選択範囲が小さすぎます。監視したいチャットエリアをドラッグして囲んでください。"
            )
            self.root.destroy()
            return

        # キャンバス内座標から、モニタ全体での絶対座標に戻す
        self.coords = (left + self.origin_x, top + self.origin_y,
                       right + self.origin_x, bottom + self.origin_y)
        self.root.destroy()

    def get_coordinates(self):
        self.parent.wait_window(self.root)
        return self.coords


# ====================================================
# 🔄 2. アップデート管理 (GitHub Releases)
# ====================================================
class UpdateManager:
    def __init__(self, db=None, log_callback=None):
        # 監視ワーカーと同じく、設定は都度DBから読む（設定タブで変えたら即座に反映される）。
        # dbを渡さない場合はソースの既定リポジトリを使う。
        self.db = db
        self.log_callback = log_callback or (lambda msg: None)

    def get_repository(self):
        """設定されている(owner, repo)を返す。未設定・空欄なら出荷時の既定値を使う。"""
        owner = repo = ""
        if self.db is not None:
            owner = (self.db.get_setting("github_owner", "") or "").strip()
            repo = (self.db.get_setting("github_repo", "") or "").strip()
        return owner or GITHUB_OWNER, repo or GITHUB_REPO

    def log(self, message):
        try:
            self.log_callback(message)
        except Exception:
            pass

    @staticmethod
    def _parse_version(version_str):
        """'v1.2.3' や '1.2.3' のような文字列をタプル (1,2,3) に変換する"""
        cleaned = version_str.strip().lstrip("vV")
        parts = []
        for p in cleaned.split("."):
            digits = "".join(ch for ch in p if ch.isdigit())
            parts.append(int(digits) if digits else 0)
        while len(parts) < 3:
            parts.append(0)
        return tuple(parts[:3])

    def is_newer(self, latest_version_str, current_version_str):
        try:
            return self._parse_version(latest_version_str) > self._parse_version(current_version_str)
        except Exception:
            return False

    def fetch_latest_release(self, timeout=10, owner=None, repo=None):
        """
        GitHub Releases APIから最新リリース情報を取得する。
        owner/repoを渡すと、保存済みの設定ではなくその指定で問い合わせる（接続テスト用）。
        戻り値: dict{tag_name, name, body, assets:[{name, browser_download_url}, ...]} または None（取得失敗時）
        """
        if owner is None or repo is None:
            owner, repo = self.get_repository()
        try:
            req = urllib.request.Request(
                build_release_api_url(owner, repo),
                headers={
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "auto-reply-tool-updater"
                }
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data
        except urllib.error.HTTPError as e:
            if e.code == 404:
                # リポジトリ名の打ち間違いとpublic/privateの取り違えが同じ404になるため、
                # どのリポジトリを見に行ったのかを必ず添える
                self.log(
                    f"ℹ️ {owner}/{repo} にリリースが見つかりません。"
                    "（リポジトリ名の誤り、またはprivateリポジトリの可能性があります）"
                )
            elif e.code == 403:
                self.log("⚠️ GitHubのアクセス制限に達しました。しばらく待ってからお試しください。")
            else:
                self.log(f"⚠️ アップデート確認中にHTTPエラー: {e}")
            return None
        except Exception as e:
            self.log(f"⚠️ アップデート確認中にエラー: {e}")
            return None

    def find_zip_asset(self, release_data):
        """リリースのアセット一覧から.zipファイルを探す"""
        assets = release_data.get("assets", []) if release_data else []
        for asset in assets:
            name = asset.get("name", "")
            if name.lower().endswith(".zip"):
                return asset
        return None

    def download_asset(self, download_url, dest_path, progress_callback=None, timeout=60):
        """指定URLのファイルをdest_pathへダウンロードする"""
        try:
            req = urllib.request.Request(
                download_url,
                headers={"User-Agent": "auto-reply-tool-updater"}
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                total_size = int(resp.headers.get("Content-Length", 0))
                downloaded = 0
                chunk_size = 1024 * 256
                with open(dest_path, "wb") as f:
                    while True:
                        chunk = resp.read(chunk_size)
                        if not chunk:
                            break
                        f.write(chunk)
                        downloaded += len(chunk)
                        if progress_callback and total_size > 0:
                            progress_callback(downloaded, total_size)
            return True, ""
        except Exception as e:
            return False, str(e)

    def extract_zip(self, zip_path, extract_dir):
        """zipファイルを指定フォルダに展開する"""
        try:
            os.makedirs(extract_dir, exist_ok=True)
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(extract_dir)
            return True, ""
        except Exception as e:
            return False, str(e)

    def find_exe_in_extracted(self, extract_dir, exe_name):
        """
        展開したフォルダの中から目的のexeを再帰的に探す。
        zip内がフォルダで一段ネストされていても対応できるようにするため。
        戻り値: 見つかったexeが入っているフォルダのパス（=新しいアプリ本体一式のルート）
        """
        exe_name_lower = exe_name.lower()
        for root, dirs, files in os.walk(extract_dir):
            for f in files:
                if f.lower() == exe_name_lower:
                    return root
        return None

    def backup_current_installation(self, backup_root_dir):
        """
        現在のアプリフォルダ(BASE_DIR)一式を、アプリフォルダの外側にzipでバックアップする。
        exe単体ではなくフォルダ構成になったため、フォルダごと丸ごと保存する。
        バックアップ先をアプリフォルダの外に置くことで、コピー処理が自分自身を巻き込まないようにしている。
        """
        if not getattr(sys, 'frozen', False):
            self.log("ℹ️ 開発環境（.py実行）のため、バックアップはスキップされます。")
            return None
        try:
            os.makedirs(backup_root_dir, exist_ok=True)
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_base_name = os.path.join(backup_root_dir, f"backup_{timestamp}")
            archive_path = shutil.make_archive(backup_base_name, "zip", BASE_DIR)
            self.log(f"🗂️ 現在のアプリ一式をバックアップしました: {archive_path}")
            return archive_path
        except Exception as e:
            self.log(f"⚠️ バックアップに失敗しました: {e}")
            return None

    @staticmethod
    def _ps_quote(path):
        """PowerShellのシングルクォート文字列として安全に埋め込むため、内部の ' を '' にエスケープする"""
        return str(path).replace("'", "''")

    def create_update_batch_and_launch(self, source_dir, target_dir, target_exe_path,
                                       cleanup_dirs=None, relaunch=True):
        """
        展開済みの新しいアプリ一式(source_dir)を、現在のインストール先(target_dir)へ上書きコピーし、
        再起動するためのPowerShellスクリプトを作成・実行する。
        実行中のexeは自分自身のフォルダを直接上書きできないため、外部スクリプトに処理を委譲してから終了する。

        relaunch=False にすると、差し替え後にアプリを起動し直さない。
        「終了時に自動適用」では、ユーザーが自分でアプリを閉じたのに勝手に再起動しては困るため、
        コピーだけ済ませて終わる（次に手動で起動したときには新バージョンになっている）。

        ユーザーデータ(app_data.db)やエラーログ、backupフォルダは上書き対象から除外する。

        注意: 以前はcmdのbatファイルを使っていたが、フォルダパスに日本語が含まれる場合、
        Shift-JIS(CP932)の一部の漢字（例: 「表」「ソ」など）は2バイト目がバックスラッシュ(\\)や
        キャレット(^)と同じ値になり、cmd.exeのバッチパーサーがコマンドを誤分割してしまう
        既知の問題がある。ユーザーのインストール先フォルダ名は自由な日本語になり得るため、
        この問題を構造的に回避できるPowerShellスクリプト(.ps1、UTF-8 BOM付き)に切り替えている。
        PowerShellはテキストをUnicodeとして正しく解釈するため、この種の文字化け・誤分割は起きない。
        """
        ps1_path = os.path.join(tempfile.gettempdir(), "auto_reply_tool_update.ps1")
        pid = os.getpid()
        cleanup_dirs = cleanup_dirs or []

        cleanup_commands = "\n".join(
            f"Remove-Item -LiteralPath '{self._ps_quote(d)}' -Recurse -Force -ErrorAction SilentlyContinue"
            for d in cleanup_dirs
        )

        source_dir_q = self._ps_quote(source_dir)
        target_dir_q = self._ps_quote(target_dir)
        target_exe_q = self._ps_quote(target_exe_path)
        db_name_q = self._ps_quote(DB_FILE_NAME)
        error_log_name_q = self._ps_quote(ERROR_LOG_FILE_NAME)
        error_log_path_q = self._ps_quote(ERROR_LOG_FILE)
        # AIの記録（agent_data.db と -wal・-shm）も上書きしない。配布物にうっかり入っても消えないように（設計書/07 の 1章）
        agent_db_name = os.path.basename(AGENT_DB_FILE)
        agent_db_q = " ".join(f"'{self._ps_quote(agent_db_name + suffix)}'" for suffix in ("", "-wal", "-shm", "-journal"))
        # 長期記憶ファイルのフォルダも上書きしない（本人が読む・消すファイル）
        agent_journal_q = self._ps_quote(AGENT_JOURNAL_FOLDER)
        self_path_q = self._ps_quote(ps1_path)

        # 再起動する場合のみ新しいexeを起動する。しない場合も、何が起きたかは画面に残しておく。
        relaunch_command = (
            f"Start-Process -FilePath '{target_exe_q}'" if relaunch
            else 'Write-Host "The update is ready. It will be used the next time you start the app."'
        )
        # 再起動しない（＝終了時適用）ときは、コピー失敗時にも起動しないので待つ意味がない
        failure_tail = (
            'Write-Host "Update failed. The previous version will be started."\n    Start-Sleep -Seconds 5'
            if relaunch else
            'Write-Host "Update failed. The app was left unchanged."\n    Start-Sleep -Seconds 5'
        )

        # 1. 現在のプロセスの終了を待つ
        # 2. robocopyで新しいファイル一式を上書きコピー（ユーザーデータ等は除外）
        # 3. コピー結果を確認する（robocopyは 0〜7 が成功、8以上が失敗）
        # 4. 新しいexeを起動する
        # 5. 展開に使った一時フォルダを削除する
        # 6. 自分自身(このスクリプト)を削除する
        #
        # コピーに失敗した場合でもアプリが起動しないままになるのは困るので、
        # 旧バージョンの起動は行いつつ、error_log.txtに失敗を記録して気付けるようにする。
        ps1_content = f'''Write-Host "Applying update. Please wait..."

while (Get-Process -Id {pid} -ErrorAction SilentlyContinue) {{
    Start-Sleep -Seconds 1
}}
Start-Sleep -Seconds 1

robocopy '{source_dir_q}' '{target_dir_q}' /E /XF '{db_name_q}' '{error_log_name_q}' {agent_db_q} /XD 'backup' '{agent_journal_q}' /R:3 /W:1 | Out-Null
$copyExit = $LASTEXITCODE

if ($copyExit -ge 8) {{
    $stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    $line = "[$stamp] アップデートのファイル差し替えに失敗しました (robocopy exit code: $copyExit)。更新は適用されていません。"
    Add-Content -LiteralPath '{error_log_path_q}' -Value $line -Encoding UTF8
    Write-Host $line
    {failure_tail}
}} else {{
    Write-Host "Update applied successfully."
}}

{relaunch_command}

{cleanup_commands}

Remove-Item -LiteralPath '{self_path_q}' -Force -ErrorAction SilentlyContinue
'''
        try:
            # BOM付きUTF-8で保存することで、システムの既定コードページに関係なく
            # PowerShellが常に正しくUnicodeとして読み込むようにする。
            with open(ps1_path, "w", encoding="utf-8-sig") as f:
                f.write(ps1_content)
            subprocess.Popen(
                [
                    "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                    "-File", ps1_path
                ],
                creationflags=subprocess.CREATE_NEW_CONSOLE if hasattr(subprocess, "CREATE_NEW_CONSOLE") else 0
            )
            return True
        except Exception as e:
            self.log(f"⚠️ 更新用スクリプトの起動に失敗しました: {e}")
            return False

    # --- 自動アップデート用のステージング（ダウンロードだけ先に済ませておく仕組み） ---
    def stage_update(self, release_data, exe_name):
        """
        新バージョンをダウンロード・展開し、「いつでも適用できる」状態にして置いておく。
        実際の差し替えはアプリ終了時に行うため、ここではファイルを一切書き換えない。

        時間のかかる処理なので、必ずワーカースレッドから呼ぶこと（UIスレッドから呼ぶと固まる）。
        戻り値: (成功したか, エラーメッセージ)
        """
        version = release_data.get("tag_name", "")
        asset = self.find_zip_asset(release_data)
        if not asset:
            return False, "リリースにzipファイルが見つかりませんでした。"
        download_url = asset.get("browser_download_url")
        if not download_url:
            return False, "ダウンロードURLが取得できませんでした。"

        # 前回の準備物が残っていると、新旧のファイルが混ざったフォルダから
        # exeを探すことになってしまうため、必ず作り直す
        self.clear_pending_update()
        try:
            os.makedirs(PENDING_UPDATE_DIR, exist_ok=True)
        except Exception as e:
            return False, f"作業フォルダを作成できませんでした: {e}"

        zip_path = os.path.join(PENDING_UPDATE_DIR, "update.zip")
        success, err = self.download_asset(download_url, zip_path)
        if not success:
            self.clear_pending_update()
            return False, f"ダウンロードに失敗しました: {err}"

        extract_dir = os.path.join(PENDING_UPDATE_DIR, "extracted")
        success, err = self.extract_zip(zip_path, extract_dir)
        if not success:
            self.clear_pending_update()
            return False, f"zipの展開に失敗しました: {err}"

        # zipの中身が想定通りか（目的のexeが入っているか）を、適用前のこの時点で確かめておく。
        # 終了時に初めて気付くと、ユーザーは何も操作できないまま失敗することになる。
        source_dir = self.find_exe_in_extracted(extract_dir, exe_name)
        if not source_dir:
            self.clear_pending_update()
            return False, f"zip内に「{exe_name}」が見つかりませんでした。"

        try:
            os.remove(zip_path)  # 展開後のzipは不要（フォルダを無駄に太らせない）
        except OSError:
            pass

        manifest = {
            "version": version,
            "source_dir": source_dir,
            "exe_name": exe_name,
            "downloaded_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        try:
            with open(PENDING_UPDATE_MANIFEST, "w", encoding="utf-8") as f:
                json.dump(manifest, f, ensure_ascii=False)
        except Exception as e:
            self.clear_pending_update()
            return False, f"更新情報の保存に失敗しました: {e}"

        return True, ""

    def read_pending_update(self, current_version=APP_VERSION):
        """
        適用待ちの更新情報を返す（無ければNone）。
        アプリを強制終了された場合などに、実体の無い・古い情報が残っていることがあるため、
        「manifestが読める」「展開フォルダが実在する」「現在より新しい」の3点を必ず確かめる。
        """
        try:
            with open(PENDING_UPDATE_MANIFEST, "r", encoding="utf-8") as f:
                manifest = json.load(f)
        except (OSError, ValueError):
            return None

        source_dir = manifest.get("source_dir", "")
        version = manifest.get("version", "")
        if not source_dir or not os.path.isdir(source_dir):
            return None
        if not version or not self.is_newer(version, current_version):
            # 既に適用済み（またはユーザーが手動で新しくした）ので、準備物は用済み
            return None
        return manifest

    def clear_pending_update(self):
        """準備済みの更新一式を削除する（適用後や、失敗して中途半端に残った場合の後片付け）"""
        try:
            shutil.rmtree(PENDING_UPDATE_DIR, ignore_errors=True)
        except Exception:
            pass


# ====================================================
# 📱 スマホ連携（同じWi-Fi内のスマホから文字を受け取る簡易Webサーバー）
# ====================================================
# スマホのブラウザで表示される入力ページ。
# スマホのメッセージアプリと同じ「1行の入力欄＋右に送信ボタン」を画面下端に固定し、
# キーボードが出ている間もその真上に留まるようにしてある。
# 暗証番号は端末のlocalStorageに覚えさせ、2回目以降は入力不要。
PHONE_BRIDGE_PAGE = """<!DOCTYPE html>
<html lang="ja"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>ずんだもんに読み上げてもらう</title>
<style>
  :root {
    --bg:#f2f2f7; --fg:#1c1c1e; --sub:#8e8e93; --bar:#f7f7f8;
    --line:#d1d1d6; --field:#ffffff; --send:#0b84ff; --mine:#e9e9eb;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg:#000000; --fg:#f2f2f7; --sub:#8e8e93; --bar:#1c1c1e;
      --line:#38383a; --field:#2c2c2e; --send:#0b84ff; --mine:#2c2c2e;
    }
  }
  /* border-boxは見た目の都合ではなく必須。content-boxのままだと、入力欄の高さ調整で
     scrollHeight(パディング込み)をheight(パディング別)に書き戻すことになり、
     refreshのたびに欄が16pxずつ伸びていってしまう。 */
  *, *::before, *::after { box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
  /* 本体を position:fixed で固定し、ドキュメント自体は一切スクロールさせない。
     iOSはキーボードを出すときにレイアウトビューポートを勝手にスクロールさせるため、
     通常フローのままだと入力欄がずれて揺れる。固定してしまえばその影響を受けない。 */
  html { height:100%; overflow:hidden; }
  body {
    position:fixed; top:0; left:0; right:0;
    height:100%;          /* JSが実際に見えている高さへ書き換える */
    margin:0;
    background:var(--bg); color:var(--fg);
    font-family:-apple-system,"Hiragino Kaku Gothic ProN","Noto Sans JP",sans-serif;
    display:flex; flex-direction:column; overflow:hidden;
  }
  header {
    flex:none; padding:10px 14px; font-size:13px; color:var(--sub);
    border-bottom:1px solid var(--line); background:var(--bar);
    display:flex; align-items:center; gap:8px;
    padding-top:calc(10px + env(safe-area-inset-top));
  }
  header span { flex:1; }
  header a, header button {
    flex:none; font-size:13px; color:var(--send); background:none;
    border:none; padding:4px 2px; text-decoration:none;
  }
  /* 暗証番号は普段は隠しておき、未入力のときと認証に失敗したときだけ開く */
  #pinrow { flex:none; display:none; padding:10px 14px; background:var(--bar);
            border-bottom:1px solid var(--line); }
  #pinrow.open { display:block; }
  #pin {
    width:100%; box-sizing:border-box; font-size:16px; padding:10px 12px;
    border:1px solid var(--line); border-radius:10px;
    background:var(--field); color:var(--fg);
  }
  /* 画面を左右に分ける。左=送信した内容 / 右=登録したワード */
  #panes { flex:1; display:flex; min-height:0; }
  .pane { flex:1 1 50%; min-width:0; display:flex; flex-direction:column; }
  #logpane { border-right:1px solid var(--line); }
  .panehead {
    flex:none; padding:6px 8px; font-size:12px; font-weight:600; color:var(--sub);
    background:var(--bar); border-bottom:1px solid var(--line);
    white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
  }
  .panebody { flex:1; overflow-y:auto; -webkit-overflow-scrolling:touch; min-height:0; }

  /* 左: 送った文の履歴。新しいものが下に積まれる */
  #log { padding:10px 8px; }
  #hint { color:var(--sub); font-size:13px; text-align:center; margin-top:18px; line-height:1.6; }
  .item { margin:0 0 8px auto; max-width:92%; width:fit-content;
          background:var(--mine); border-radius:14px; padding:7px 10px;
          font-size:14px; line-height:1.4; word-break:break-word; cursor:pointer; }
  .item:active { opacity:.5; }
  .meta { display:block; text-align:right; font-size:10px; color:var(--sub); margin-top:3px; }
  .item.ng { background:#3a2326; }
  .item.ng .meta { color:#ff8a8a; }

  /* 右: 登録したワード。各行の左に送信ボタン、右に削除ボタン */
  #phrases { padding:4px 0; }
  #nophrase { color:var(--sub); font-size:13px; text-align:center; margin-top:18px; line-height:1.6; }
  .prow { display:flex; align-items:center; gap:6px;
          padding:6px 6px; border-bottom:1px solid var(--line); }
  .psend {
    flex:none; width:30px; height:30px; padding:0; border:none; border-radius:15px;
    background:var(--send); color:#fff; font-size:13px; line-height:1;
  }
  .psend:active { opacity:.6; }
  .ptext { flex:1; min-width:0; font-size:14px; line-height:1.35; word-break:break-word; }
  .pdel {
    flex:none; width:26px; height:26px; padding:0; border-radius:13px;
    background:transparent; color:var(--sub); border:1px solid var(--line); font-size:14px;
  }
  .pdel:active { background:#c0392b; color:#fff; }

  /* 入力欄はキーボードに合わせて動かす */
  #dock { flex:none; }

  /* 入力バー。キーボードが出たらその真上に来るようJSでずらす */
  #bar {
    display:flex; align-items:flex-end; gap:8px;
    padding:8px 10px calc(8px + env(safe-area-inset-bottom));
    background:var(--bar); border-top:1px solid var(--line);
  }
  /* キーボードが出ている間はホームインジケータ用の余白が要らない。
     env()の値はキーボードの開閉では変わらないため、そのままだと
     キーボードとの間に34px前後の隙間が残ってしまう。 */
  #bar.kb { padding-bottom:6px; }
  #text {
    flex:1; min-width:0; resize:none; overflow-y:auto;
    max-height:110px; height:38px;
    font-size:16px;               /* 16px未満だとiOSがフォーカス時に勝手にズームする */
    line-height:20px; padding:8px 14px;   /* 20 + 上下8 + 枠2 = ちょうど38pxの1行 */
    border:1px solid var(--line); border-radius:19px;
    background:var(--field); color:var(--fg);
    font-family:inherit;
  }
  #send {
    flex:none; height:38px; padding:0 18px; border:none; border-radius:19px;
    background:var(--send); color:#fff; font-size:16px; font-weight:600;
  }
  #send:disabled { background:var(--line); color:var(--sub); }
  #star {
    flex:none; width:38px; height:38px; border:1px solid var(--line); border-radius:19px;
    background:var(--field); color:var(--fg); font-size:17px; padding:0;
  }
  #star:disabled { opacity:.4; }
</style></head><body>

<header>
  <span id="head">🗣️ ずんだもんに読み上げてもらう</span>
  <a href="/mic">声で話す</a>
  <a href="/voice">声の解析</a>
  <button id="pintoggle" type="button">暗証番号</button>
</header>
<div id="pinrow">
  <input id="pin" type="text" inputmode="numeric" autocomplete="off"
         placeholder="PCの画面に表示されている6桁の番号">
</div>

<div id="panes">
  <div class="pane" id="logpane">
    <div class="panehead">送信した内容</div>
    <div class="panebody"><div id="log"><div id="hint">下の欄に入力して<br>「送る」を押すと<br>読み上げます。<br><br>送った文はタップで<br>もう一度読み上げ。</div></div></div>
  </div>
  <div class="pane" id="phrasepane">
    <div class="panehead">登録したワード</div>
    <div class="panebody"><div id="phrases"><div id="nophrase">⭐ で登録すると<br>ここに並びます。</div></div></div>
  </div>
</div>

<div id="dock">
  <div id="bar">
    <textarea id="text" rows="1" placeholder="メッセージを送信"
              enterkeyhint="send" autocomplete="off" autocapitalize="sentences"></textarea>
    <button id="star" type="button" title="定型文に保存" disabled>⭐</button>
    <button id="send" type="button" disabled>送る</button>
  </div>
</div>

<script>
(function () {
  var pin = document.getElementById('pin'), pinrow = document.getElementById('pinrow');
  var pintoggle = document.getElementById('pintoggle');
  var text = document.getElementById('text'), send = document.getElementById('send');
  var log = document.getElementById('log'), hint = document.getElementById('hint');
  var bar = document.getElementById('bar'), star = document.getElementById('star');
  var phrases = document.getElementById('phrases'), dock = document.getElementById('dock');
  // 実際にスクロールするのは中身ではなく、それを包んでいるペイン側
  var logBody = log.parentNode;

  pin.value = localStorage.getItem('pin') || '';
  if (!pin.value) { pinrow.classList.add('open'); }
  pintoggle.onclick = function () { pinrow.classList.toggle('open'); };
  pin.onchange = function () { localStorage.setItem('pin', pin.value.trim()); };

  // --- キーボードに追従させる ---
  // iOSはキーボードが出てもwindow.innerHeightが変わらないため、position:fixedでは
  // 入力欄がキーボードの裏に隠れてしまう。visualViewportで実際に見えている高さを取り、
  // 隠れる分だけバーを持ち上げる。
  var vv = window.visualViewport;
  if (vv) {
    // 画面全体を「実際に見えている高さ」に縮める。
    // こうすると左右のリストもキーボードの上に収まり、打ちながらワードを選べる。
    //
    // ⚠️ ここで vv.offsetTop を足してはいけない。
    // 「innerHeight - 隠れた分」という書き方は展開すると vv.height + vv.offsetTop になり、
    // iOSがレイアウトビューポートをスクロールさせた分だけ本体が可視領域より高くなって、
    // 入力欄が画面外へはみ出す。見えている高さは vv.height そのもの。
    var applyFit = function () {
      document.body.style.height = vv.height + 'px';
      // iOSはキーボードを出すときにページをスクロールさせる。戻さないと表示がずれる。
      if (window.scrollX || window.scrollY) { window.scrollTo(0, 0); }
      bar.classList.toggle('kb', vv.height < window.innerHeight - 1);
      logBody.scrollTop = logBody.scrollHeight;
    };

    // キーボードの開閉アニメーション中は resize/scroll が毎フレーム飛んでくる。
    // 都度レイアウトし直すと揺れるので、短くまとめてから1回だけ反映する。
    //
    // requestAnimationFrameを使わないのは、画面が描画されていないとき
    // （タブが裏に回っている等）にコールバックが来ず、以後ずっと
    // 反映されないままになるため。setTimeoutなら必ず発火する。
    var pending = null;
    var fit = function () {
      if (pending) { return; }
      pending = setTimeout(function () { pending = null; applyFit(); }, 16);
    };
    vv.addEventListener('resize', fit);
    vv.addEventListener('scroll', fit);
    // 入力欄に触れた瞬間にもiOSは画面をスクロールさせるので、そこでも整え直す
    text.addEventListener('focus', fit);
    text.addEventListener('blur', fit);
    window.addEventListener('orientationchange', fit);
    applyFit();          // 初期表示のぶん
  }

  // --- 入力欄の高さを内容に合わせる（1行から最大数行まで） ---
  // scrollHeightは枠線を含まないので、border-box指定のheightに使うぶんだけ足す
  function autosize() {
    text.style.height = 'auto';
    text.style.height = Math.min(text.scrollHeight + 2, 110) + 'px';
  }
  function refresh() {
    var empty = text.value.trim() === '';
    send.disabled = empty;
    star.disabled = empty;
    autosize();
  }
  text.addEventListener('input', refresh);

  // Enterで送信。改行を入れたいときはShift+Enter（スマホでは改行キー長押し相当）
  text.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit(); }
  });

  function post(path, body) {
    body.pin = pin.value.trim();
    return fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    }).then(function (r) {
      return r.json().then(function (d) { return { status: r.status, data: d }; });
    });
  }

  // --- 登録したワード（左に送信ボタン、右に削除ボタン） ---
  function drawPhrases(list) {
    phrases.textContent = '';
    if (!list || !list.length) {
      var empty = document.createElement('div');
      empty.id = 'nophrase';
      empty.innerHTML = '⭐ で登録すると<br>ここに並びます。';
      phrases.appendChild(empty);
      return;
    }
    list.forEach(function (body) {
      var row = document.createElement('div');
      row.className = 'prow';

      var send = document.createElement('button');
      send.type = 'button';
      send.className = 'psend';
      send.textContent = '▶';
      send.title = '読み上げる';
      send.onclick = function () { speak(body); };

      var label = document.createElement('div');
      label.className = 'ptext';
      label.textContent = body;
      // 文字部分をタップしても送れるようにしておく（ボタンが小さいため）
      label.onclick = function () { speak(body); };

      var del = document.createElement('button');
      del.type = 'button';
      del.className = 'pdel';
      del.textContent = '×';
      del.title = '削除';
      del.onclick = function () { removePhrase(body); };

      row.appendChild(send);
      row.appendChild(label);
      row.appendChild(del);
      phrases.appendChild(row);
    });
  }

  function removePhrase(body) {
    // 消すつもりが無いのに消えるのを防ぐため、一度だけ確認する
    if (!confirm('「' + body + '」を削除しますか？')) { return; }
    post('/phrases/delete', { text: body }).then(function (res) {
      if (res.data.ok) {
        drawPhrases(res.data.phrases);
      } else if (res.status === 403) {
        pinrow.classList.add('open');
      }
    }).catch(function () { /* 消せなくても一覧はそのまま残る */ });
  }

  function loadPhrases() {
    if (!pin.value.trim()) { return; }
    post('/phrases', {}).then(function (res) {
      if (res.data.ok) { drawPhrases(res.data.phrases); }
    }).catch(function () { /* 取得できなくても入力はできるので黙って諦める */ });
  }

  function add(body, ok, note) {
    if (hint) { hint.remove(); hint = null; }
    var item = document.createElement('div');
    item.className = 'item' + (ok ? '' : ' ng');
    var label = document.createTextNode(body);
    item.appendChild(label);
    var meta = document.createElement('span');
    meta.className = 'meta';
    meta.textContent = note;
    item.appendChild(meta);
    // 一度送った文はタップでもう一度読み上げられるようにする
    item.onclick = function () { speak(body); };
    log.appendChild(item);
    while (log.children.length > 30) { log.removeChild(log.firstChild); }
    logBody.scrollTop = logBody.scrollHeight;
    return { item: item, meta: meta };
  }

  // 入力欄・定型文チップ・履歴のタップ、すべてここを通る
  function speak(body) {
    if (!body) { return; }
    var entry = add(body, true, '送信中...');
    post('/speak', { text: body }).then(function (res) {
      if (res.data.ok) {
        localStorage.setItem('pin', pin.value.trim());
        entry.meta.textContent = '✓ ' + res.data.message;
        if (!phrases.querySelector('.prow')) { loadPhrases(); }
      } else {
        entry.item.className = 'item ng';
        entry.meta.textContent = '✕ ' + res.data.message;
        // 暗証番号が違うときは、入れ直せるよう自動で開く
        if (res.status === 403) { pinrow.classList.add('open'); }
      }
    }).catch(function () {
      entry.item.className = 'item ng';
      entry.meta.textContent = '✕ PCに接続できません（同じWi-Fiか確認してください）';
    });
  }

  function submit() {
    var body = text.value.trim();
    if (!body) { return; }
    // 応答を待たずに欄を空にする。ここでフォーカスを外すとiOSではキーボードが
    // 閉じてしまい、連続で送れなくなるため、blurもfocus()のやり直しもしない。
    text.value = '';
    refresh();
    speak(body);
  }

  star.onclick = function () {
    var body = text.value.trim();
    if (!body) { return; }
    post('/phrases/add', { text: body }).then(function (res) {
      if (res.data.ok) {
        drawPhrases(res.data.phrases);
        text.value = '';
        refresh();
      } else if (res.status === 403) {
        pinrow.classList.add('open');
      }
    }).catch(function () { /* 保存できなくても入力内容は残るので何もしない */ });
  };

  send.onclick = submit;
  pin.addEventListener('change', loadPhrases);
  refresh();
  loadPhrases();
})();
</script></body></html>
"""


# スマホの「声の解析」ページ。
# ⚠️ 声の取り込みはスマホのキーボードの音声入力（Gboard等のマイク）に任せている。
# ブラウザのマイク(Web Speech API / getUserMedia)は「安全なページ」でしか使えず、
# このサーバーは平文HTTPで配信しているため、ページ側からマイクは開けない。
# キーボードの音声入力ならOS側の機能なので、平文HTTPでもそのまま使える。
PHONE_BRIDGE_VOICE_PAGE = """<!DOCTYPE html>
<html lang="ja"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>声の解析</title>
<style>
  :root {
    --bg:#f2f2f7; --fg:#1c1c1e; --sub:#8e8e93; --bar:#f7f7f8;
    --line:#d1d1d6; --field:#ffffff; --send:#0b84ff; --card:#ffffff;
    --hi:#0b84ff; --lo:#8e8e93;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg:#000000; --fg:#f2f2f7; --sub:#8e8e93; --bar:#1c1c1e;
      --line:#38383a; --field:#2c2c2e; --send:#0b84ff; --card:#1c1c1e;
    }
  }
  *, *::before, *::after { box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
  html { height:100%; overflow:hidden; }
  body {
    position:fixed; top:0; left:0; right:0; height:100%; margin:0;
    background:var(--bg); color:var(--fg);
    font-family:-apple-system,"Hiragino Kaku Gothic ProN","Noto Sans JP",sans-serif;
    display:flex; flex-direction:column; overflow:hidden;
  }
  header {
    flex:none; padding:10px 14px; font-size:13px; color:var(--sub);
    border-bottom:1px solid var(--line); background:var(--bar);
    display:flex; align-items:center; gap:8px;
    padding-top:calc(10px + env(safe-area-inset-top));
  }
  header span { flex:1; }
  header a, header button {
    flex:none; font-size:13px; color:var(--send); background:none;
    border:none; padding:4px 2px; text-decoration:none;
  }
  #pinrow { flex:none; display:none; padding:10px 14px; background:var(--bar);
            border-bottom:1px solid var(--line); }
  #pinrow.open { display:block; }
  #pin {
    width:100%; font-size:16px; padding:10px 12px;
    border:1px solid var(--line); border-radius:10px;
    background:var(--field); color:var(--fg);
  }

  #body { flex:1; overflow-y:auto; -webkit-overflow-scrolling:touch; padding:12px; }
  #guide { color:var(--sub); font-size:13px; line-height:1.7; margin:4px 2px 14px; }

  .card { background:var(--card); border:1px solid var(--line); border-radius:12px;
          padding:12px; margin-bottom:12px; }
  .cardhead { font-size:12px; font-weight:600; color:var(--sub); margin-bottom:8px; }
  #kana { font-size:15px; line-height:1.6; word-break:break-all; }
  #engine { font-size:11px; color:var(--sub); margin-top:6px; }

  /* アクセント句。モーラを横に並べ、高いモーラを線でつなぐ */
  .phrase { border-top:1px solid var(--line); padding:10px 0 4px; }
  .phrase:first-of-type { border-top:none; }
  .plabel { font-size:11px; color:var(--sub); margin-bottom:6px; }
  .moras { display:flex; flex-wrap:wrap; gap:4px; }
  .mora {
    min-width:38px; padding:6px 4px 4px; border-radius:8px; text-align:center;
    border:1px solid var(--line); background:var(--field); font-size:15px;
    line-height:1.2;
  }
  /* 高く発音されるモーラ。上に線を引いてピッチの高さを示す */
  .mora.high { border-top:3px solid var(--hi); color:var(--fg); }
  .mora.low  { border-top:3px solid var(--lo); color:var(--sub); }
  .mora small { display:block; font-size:9px; color:var(--sub); margin-top:2px; }
  /* アクセント核（ここの直後で下がる） */
  .mora.nucleus { font-weight:700; }
  .mora.nucleus small { color:var(--hi); }

  .accentrow { display:flex; align-items:center; gap:8px; margin-top:10px; flex-wrap:wrap; }
  .accentrow label { font-size:12px; color:var(--sub); }
  .accentrow select {
    font-size:15px; padding:6px 8px; border-radius:8px;
    border:1px solid var(--line); background:var(--field); color:var(--fg);
  }

  #dock { flex:none; background:var(--bar); border-top:1px solid var(--line);
          padding:8px 10px calc(8px + env(safe-area-inset-bottom)); }
  #dock.kb { padding-bottom:8px; }
  #inrow { display:flex; align-items:flex-end; gap:8px; }
  #text {
    flex:1; min-width:0; font-size:16px; line-height:1.35; padding:9px 12px;
    border:1px solid var(--line); border-radius:18px;
    background:var(--field); color:var(--fg); resize:none; max-height:110px;
    font-family:inherit;
  }
  #btns { display:flex; gap:8px; margin-top:8px; }
  #btns button { flex:1; font-size:15px; padding:11px 0; border:none; border-radius:10px; }
  #analyze { background:var(--send); color:#fff; }
  #speak { background:#34c759; color:#fff; }
  #btns button:disabled { opacity:.4; }
  #msg { font-size:12px; color:var(--sub); margin-top:7px; min-height:1.2em; text-align:center; }
  #msg.ng { color:#ff6b6b; }
</style>
</head><body>

<header>
  <span>声の解析</span>
  <a href="/mic">声で話す</a>
  <a href="/">送信</a>
  <button id="pintoggle" type="button">暗証番号</button>
</header>

<div id="pinrow">
  <input id="pin" type="text" inputmode="numeric" autocomplete="off"
         placeholder="PCの画面に表示されている6桁の番号">
</div>

<div id="body">
  <div id="guide">
    下の欄をタップして、<b>キーボードのマイク</b>から話しかけてください。<br>
    文字になったら「解析」を押すと、読み方とアクセントが出ます。<br>
    アクセントを直してから「この読みで喋る」を押すと、PCがその通りに喋ります。
  </div>
  <div id="result"></div>
</div>

<div id="dock">
  <div id="inrow">
    <textarea id="text" rows="1" placeholder="🎤 キーボードのマイクで話す"
              enterkeyhint="done" autocomplete="off"></textarea>
  </div>
  <div id="btns">
    <button id="analyze" type="button" disabled>解析</button>
    <button id="speak" type="button" disabled>この読みで喋る</button>
  </div>
  <div id="msg"></div>
</div>

<script>
(function () {
  var pin = document.getElementById('pin'), pinrow = document.getElementById('pinrow');
  var pintoggle = document.getElementById('pintoggle');
  var text = document.getElementById('text');
  var analyze = document.getElementById('analyze'), speak = document.getElementById('speak');
  var result = document.getElementById('result'), msg = document.getElementById('msg');
  var dock = document.getElementById('dock'), bodyEl = document.getElementById('body');

  var current = null;      // 直近の解析結果 {token, phrases, text}

  pin.value = localStorage.getItem('pin') || '';
  if (!pin.value) { pinrow.classList.add('open'); }
  pintoggle.onclick = function () { pinrow.classList.toggle('open'); };
  pin.onchange = function () { localStorage.setItem('pin', pin.value.trim()); };

  // キーボードに追従させる（送信ページと同じ考え方）。
  // 実際に見えている高さへ body を縮めれば、入力欄がキーボードに隠れない。
  var vv = window.visualViewport;
  if (vv) {
    var pending = null;
    var applyFit = function () {
      document.body.style.height = vv.height + 'px';
      if (window.scrollX || window.scrollY) { window.scrollTo(0, 0); }
      dock.classList.toggle('kb', vv.height < window.innerHeight - 1);
    };
    var fit = function () {
      if (pending) { return; }
      pending = setTimeout(function () { pending = null; applyFit(); }, 16);
    };
    vv.addEventListener('resize', fit);
    vv.addEventListener('scroll', fit);
    text.addEventListener('focus', fit);
    text.addEventListener('blur', fit);
    window.addEventListener('orientationchange', fit);
    applyFit();
  }

  function autosize() {
    text.style.height = 'auto';
    text.style.height = Math.min(text.scrollHeight + 2, 110) + 'px';
  }
  function refresh() {
    analyze.disabled = text.value.trim() === '';
    autosize();
  }
  text.addEventListener('input', refresh);

  function post(path, body) {
    body.pin = pin.value.trim();
    return fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    }).then(function (r) {
      return r.json().then(function (d) { return { status: r.status, data: d }; });
    });
  }

  function say(message, ng) {
    msg.textContent = message || '';
    msg.className = ng ? 'ng' : '';
  }

  // --- 解析結果を描く ---
  // アクセントは「何モーラ目の直後で下がるか」。0は平板（下がらない）。
  // 高く読むモーラを線で示し、核のモーラに印を付ける。
  function draw(data) {
    result.textContent = '';

    var head = document.createElement('div');
    head.className = 'card';
    var h1 = document.createElement('div');
    h1.className = 'cardhead';
    h1.textContent = '読み方';
    var kana = document.createElement('div');
    kana.id = 'kana';
    kana.textContent = data.kana || '(読みを取得できませんでした)';
    var eng = document.createElement('div');
    eng.id = 'engine';
    eng.textContent = '解析: ' + data.engine + ' ／ 「' + data.text + '」';
    head.appendChild(h1); head.appendChild(kana); head.appendChild(eng);
    result.appendChild(head);

    if (!data.phrases || !data.phrases.length) { return; }

    var card = document.createElement('div');
    card.className = 'card';
    var h2 = document.createElement('div');
    h2.className = 'cardhead';
    h2.textContent = 'アクセント（直したいところを選び直せます）';
    card.appendChild(h2);

    data.phrases.forEach(function (phrase, index) {
      var box = document.createElement('div');
      box.className = 'phrase';

      var label = document.createElement('div');
      label.className = 'plabel';
      label.textContent = (index + 1) + 'つ目「' + phrase.surface + '」'
                          + (phrase.pause ? '（このあと間があく）' : '');
      box.appendChild(label);

      var moras = document.createElement('div');
      moras.className = 'moras';
      box.appendChild(moras);

      var row = document.createElement('div');
      row.className = 'accentrow';
      var sel = document.createElement('select');
      var opt0 = document.createElement('option');
      opt0.value = '0';
      opt0.textContent = '平板（下がらない）';
      sel.appendChild(opt0);
      phrase.moras.forEach(function (m, i) {
        var o = document.createElement('option');
        o.value = String(i + 1);
        o.textContent = (i + 1) + '「' + m + '」のあとで下がる';
        sel.appendChild(o);
      });
      sel.value = String(phrase.accent);

      // 高低の帯を引き直す。日本語のアクセントの決まり:
      //   ・1モーラ目と2モーラ目は必ず高さが違う
      //   ・核(accent)のモーラまでが高く、その直後から低くなる
      //   ・核が0(平板)なら、1モーラ目だけ低くて以降ずっと高い
      function paint() {
        var accent = parseInt(sel.value, 10);
        moras.textContent = '';
        phrase.moras.forEach(function (m, i) {
          var pos = i + 1;
          var high;
          if (accent === 0) { high = pos !== 1; }
          else if (accent === 1) { high = pos === 1; }
          else { high = pos > 1 && pos <= accent; }

          var cell = document.createElement('div');
          cell.className = 'mora ' + (high ? 'high' : 'low')
                           + (accent !== 0 && pos === accent ? ' nucleus' : '');
          cell.textContent = m;
          var tag = document.createElement('small');
          tag.textContent = (accent !== 0 && pos === accent) ? '↓' : (high ? '高' : '低');
          cell.appendChild(tag);
          // モーラを直接たたいても、そこを核にできる
          cell.onclick = function () {
            sel.value = (parseInt(sel.value, 10) === pos) ? '0' : String(pos);
            paint();
          };
          moras.appendChild(cell);
        });
      }
      sel.onchange = paint;
      paint();

      var caption = document.createElement('label');
      caption.textContent = 'アクセント:';
      row.appendChild(caption);
      row.appendChild(sel);
      box.appendChild(row);

      phrase._select = sel;
      card.appendChild(box);
    });

    result.appendChild(card);
  }

  function doAnalyze() {
    var body = text.value.trim();
    if (!body) { return; }
    analyze.disabled = true;
    speak.disabled = true;
    say('解析しています...');
    post('/analyze', { text: body }).then(function (res) {
      analyze.disabled = false;
      if (!res.data.ok) {
        if (res.status === 403) { pinrow.classList.add('open'); }
        current = null;
        say(res.data.message || '解析できませんでした。', true);
        return;
      }
      current = res.data;
      draw(res.data);
      speak.disabled = false;
      say(res.data.message || '解析しました。');
      bodyEl.scrollTop = 0;
    }).catch(function () {
      analyze.disabled = false;
      say('PCにつながりませんでした。', true);
    });
  }

  function doSpeak() {
    if (!current) { return; }
    var accents = current.phrases.map(function (p) {
      return p._select ? parseInt(p._select.value, 10) : p.accent;
    });
    speak.disabled = true;
    say('PCで読み上げています...');
    post('/speak_accent', { token: current.token, accents: accents, label: current.text })
      .then(function (res) {
        speak.disabled = false;
        if (!res.data.ok) {
          if (res.status === 403) { pinrow.classList.add('open'); }
          // 解析結果が消えていたら、案内どおり解析し直せるようにする
          if (res.status === 404) { current = null; }
          say(res.data.message || '読み上げられませんでした。', true);
          return;
        }
        say(res.data.message || '読み上げました。');
      }).catch(function () {
        speak.disabled = false;
        say('PCにつながりませんでした。', true);
      });
  }

  analyze.onclick = doAnalyze;
  speak.onclick = doSpeak;
  refresh();
})();
</script></body></html>
"""


# スマホの「声で話す」ページ。
# ⚠️ ブラウザの音声認識(Web Speech API)は「安全なページ」でしか動かない。
# 平文HTTP(http://192.168.x.x:8765/)では使えないため、Tailscale等でHTTPS化した
# アドレスから開く必要がある。使えない場合はその旨を画面に出し、
# キーボードの音声入力を使う既存ページへ誘導する。
#
# ⚠️ 音声そのものはPCへ送らない。必要なのは「話した内容の文字」だけで、
# 読み上げは既存の /speak がそのまま使える。音声を送る仕組みは要らない。
PHONE_BRIDGE_MIC_PAGE = """<!DOCTYPE html>
<html lang="ja"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>声で話す</title>
<style>
  :root {
    --bg:#f2f2f7; --fg:#1c1c1e; --sub:#8e8e93; --bar:#f7f7f8;
    --line:#d1d1d6; --field:#ffffff; --send:#0b84ff; --card:#ffffff; --rec:#ff3b30;
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg:#000000; --fg:#f2f2f7; --sub:#8e8e93; --bar:#1c1c1e;
      --line:#38383a; --field:#2c2c2e; --send:#0b84ff; --card:#1c1c1e;
    }
  }
  *, *::before, *::after { box-sizing:border-box; -webkit-tap-highlight-color:transparent; }
  html { height:100%; overflow:hidden; }
  body {
    position:fixed; top:0; left:0; right:0; height:100%; margin:0;
    background:var(--bg); color:var(--fg);
    font-family:-apple-system,"Hiragino Kaku Gothic ProN","Noto Sans JP",sans-serif;
    display:flex; flex-direction:column; overflow:hidden;
  }
  header {
    flex:none; padding:10px 14px; font-size:13px; color:var(--sub);
    border-bottom:1px solid var(--line); background:var(--bar);
    display:flex; align-items:center; gap:8px;
    padding-top:calc(10px + env(safe-area-inset-top));
  }
  header span { flex:1; }
  header a, header button {
    flex:none; font-size:13px; color:var(--send); background:none;
    border:none; padding:4px 2px; text-decoration:none;
  }
  #pinrow { flex:none; display:none; padding:10px 14px; background:var(--bar);
            border-bottom:1px solid var(--line); }
  #pinrow.open { display:block; }
  #pin { width:100%; font-size:16px; padding:10px 12px;
         border:1px solid var(--line); border-radius:10px;
         background:var(--field); color:var(--fg); }

  #body { flex:1; overflow-y:auto; -webkit-overflow-scrolling:touch; padding:12px; }
  #warn { display:none; background:#3a2326; color:#ffb4b4; border-radius:12px;
          padding:12px; font-size:13px; line-height:1.7; margin-bottom:12px; }
  #warn.show { display:block; }
  #warn a { color:#ffd0d0; }

  #heard { background:var(--card); border:1px solid var(--line); border-radius:12px;
           padding:14px; min-height:90px; font-size:17px; line-height:1.6;
           word-break:break-word; }
  #heard .interim { color:var(--sub); }
  #heard:empty::before { content:"ここに、話した内容が出ます"; color:var(--sub); font-size:14px; }

  #sent { margin-top:12px; }
  .row { background:var(--card); border:1px solid var(--line); border-radius:10px;
         padding:8px 10px; margin-bottom:6px; font-size:14px; line-height:1.4;
         word-break:break-word; }
  .row .t { display:block; font-size:10px; color:var(--sub); margin-top:3px; }
  .row.ng { background:#3a2326; }

  #dock { flex:none; background:var(--bar); border-top:1px solid var(--line);
          padding:10px 12px calc(12px + env(safe-area-inset-bottom)); }
  #mic {
    width:100%; padding:18px 0; border:none; border-radius:14px;
    font-size:17px; font-weight:600; background:var(--send); color:#fff;
  }
  #mic.on { background:var(--rec); }
  #mic:disabled { opacity:.4; }
  #opts { display:flex; align-items:center; gap:14px; margin-top:10px;
          font-size:13px; color:var(--sub); flex-wrap:wrap; }
  #opts label { display:flex; align-items:center; gap:5px; }
  #msg { font-size:12px; color:var(--sub); margin-top:8px; min-height:1.2em; text-align:center; }
  #msg.ng { color:#ff6b6b; }
</style>
</head><body>

<header>
  <span>声で話す</span>
  <a href="/voice">声の解析</a>
  <a href="/">送信</a>
  <button id="pintoggle" type="button">暗証番号</button>
</header>

<div id="pinrow">
  <input id="pin" type="text" inputmode="numeric" autocomplete="off"
         placeholder="PCの画面に表示されている6桁の番号">
</div>

<div id="body">
  <div id="warn">
    <b>このページでは声を聞き取れません。</b><br>
    ブラウザの音声認識は「https://」で開いたときしか使えません。<br>
    いまは「http://」で開いているか、この端末が対応していません。<br><br>
    <a href="/">送信ページ</a>なら、キーボードのマイクで同じことができます。
  </div>

  <div id="heard"></div>
  <div id="sent"></div>
</div>

<div id="dock">
  <button id="mic" type="button">🎤 押して話す</button>
  <div id="opts">
    <label><input type="checkbox" id="auto" checked> 話し終えたら自動で読み上げ</label>
    <label><input type="checkbox" id="cont"> 続けて聞き取る</label>
  </div>
  <div id="msg"></div>
</div>

<script>
(function () {
  var pin = document.getElementById('pin'), pinrow = document.getElementById('pinrow');
  var pintoggle = document.getElementById('pintoggle');
  var micBtn = document.getElementById('mic'), heard = document.getElementById('heard');
  var sent = document.getElementById('sent'), msg = document.getElementById('msg');
  var warn = document.getElementById('warn');
  var autoChk = document.getElementById('auto'), contChk = document.getElementById('cont');

  pin.value = localStorage.getItem('pin') || '';
  if (!pin.value) { pinrow.classList.add('open'); }
  pintoggle.onclick = function () { pinrow.classList.toggle('open'); };
  pin.onchange = function () { localStorage.setItem('pin', pin.value.trim()); };

  function say(text, ng) { msg.textContent = text || ''; msg.className = ng ? 'ng' : ''; }

  function post(path, body) {
    body.pin = pin.value.trim();
    return fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    }).then(function (r) {
      return r.json().then(function (d) { return { status: r.status, data: d }; });
    });
  }

  function addRow(text, ng) {
    var row = document.createElement('div');
    row.className = 'row' + (ng ? ' ng' : '');
    row.textContent = text;
    var t = document.createElement('span');
    t.className = 't';
    t.textContent = new Date().toLocaleTimeString();
    row.appendChild(t);
    // タップでもう一度読み上げ
    row.onclick = function () { speak(text); };
    sent.insertBefore(row, sent.firstChild);
  }

  function speak(text, loud) {
    text = (text || '').trim();
    if (!text) { return; }
    say('PCで読み上げています...');
    // from_speech を付けると、PC側が疑問文を見分けて「。」を「？」に直す。
    // 音声認識は「？」を返さないため、これが無いと質問が平叙文の抑揚で読まれる。
    // loud は「普段より大きな声だった」という合図。「！」の判定に使う。
    post('/speak', { text: text, from_speech: true, loud: !!loud }).then(function (res) {
      if (!res.data.ok) {
        if (res.status === 403) { pinrow.classList.add('open'); }
        say(res.data.message || '読み上げられませんでした。', true);
        return;
      }
      say(res.data.message || '読み上げます。');
    }).catch(function () { say('PCにつながりませんでした。', true); });
  }

  // --- 音声認識 ---
  // ⚠️ 安全なページ(https)でしか使えない。使えない端末・状況では
  //     黙って無反応にせず、理由を画面に出す。
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR || !window.isSecureContext) {
    warn.classList.add('show');
    micBtn.disabled = true;
    micBtn.textContent = '🎤 このページでは使えません';
    say(!window.isSecureContext ? 'https:// で開き直してください。'
                                : 'この端末のブラウザが音声認識に対応していません。', true);
    return;
  }

  var rec = new SR();
  rec.lang = 'ja-JP';
  rec.interimResults = true;
  rec.continuous = false;      // 「続けて聞き取る」ONのときは終了時に自分で再開する

  var listening = false;
  var finalText = '';

  function render(interim) {
    heard.textContent = '';
    if (finalText) { heard.appendChild(document.createTextNode(finalText)); }
    if (interim) {
      var s = document.createElement('span');
      s.className = 'interim';
      s.textContent = interim;
      heard.appendChild(s);
    }
  }

  rec.onstart = function () {
    listening = true;
    micBtn.classList.add('on');
    micBtn.textContent = '■ 聞き取り中（押すと止める）';
    say('話してください...');
  };

  var ENDS_WITH_PUNCT = /[。、！？!?,.]$/;

  // ⚠️ 音声認識は句読点を返さない。そのまま繋ぐと
  //   「こんにちは今日はいい天気ですね」のように一続きになり、
  //   PC側の音声合成が文の切れ目を掴めず、息継ぎのない棒読みになる。
  //   （実測: 句読点なしだと「コンニチワキョオワ」が1つの句として繋がる）
  //   認識が確定した区切り＝話の区切りなので、そこに「。」を補って渡す。
  //
  // ⚠️ 確定した文を「足していく」書き方にしてはいけない。
  //   onresult は同じ結果を何度も配り直すことがある（iOSでよく起きる。
  //   e.resultIndex が既に確定した位置まで巻き戻ってくる）。
  //   足す書き方だと、そのたびに同じ言葉が二重三重に混ざる。
  //   毎回 results 全体から組み立て直せば、何度呼ばれても結果は変わらない。
  function buildFinal(results) {
    var out = '';
    for (var i = 0; i < results.length; i++) {
      if (!results[i].isFinal) { continue; }
      var t = (results[i][0].transcript || '').trim();
      if (!t) { continue; }
      if (out && !ENDS_WITH_PUNCT.test(out)) { out += '。'; }
      out += t;
    }
    return out;
  }

  rec.onresult = function (e) {
    var interim = '';
    for (var i = 0; i < e.results.length; i++) {
      if (!e.results[i].isFinal) { interim += e.results[i][0].transcript; }
    }
    finalText = buildFinal(e.results);
    render(interim);
  };

  rec.onerror = function (e) {
    if (e.error === 'no-speech') { say('声が聞き取れませんでした。'); return; }
    if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
      say('マイクの使用が許可されていません。ブラウザの設定を確認してください。', true);
      stopListening();
      return;
    }
    say('聞き取りに失敗しました（' + e.error + '）。', true);
  };

  rec.onend = function () {
    var text = finalText.trim();
    // 文末にも区切りを付ける（尻切れの読み方になるのを防ぐ）
    if (text && !/[。、！？!?,.]$/.test(text)) { text += '。'; }
    finalText = '';
    var loud = wasLoud();
    rememberLevel();
    if (text) {
      render('');
      if (autoChk.checked) { addRow(text); speak(text, loud); }
      else { addRow(text); say('「読み上げ」は各行をタップしてください。'); }
    }
    // 「続けて聞き取る」なら、止めるまで繰り返す
    if (listening && contChk.checked) {
      try { rec.start(); return; } catch (err) { /* すぐには再開できない場合は下で止める */ }
    }
    stopListening();
  };

  // --- 声の大きさを測る（感嘆「！」の判定に使う） ---
  // ⚠️ 「！」かどうかは文字だけでは決まらない。
  //    「すごいですね」は感嘆にも平静にもなり、決めるのは声の勢い。
  //    そこでマイクの音量を測り、その人の普段の声より大きければ感嘆とみなす。
  //    絶対値ではなく「その人の平均との比」で見るので、声の大きさや
  //    マイクの感度が人それぞれでも成り立つ。
  //
  // ⚠️ 音声認識と同時にマイクを開けるかは端末によって違う。
  //    開けなかった場合は黙って諦め、文字の手がかりだけで判定する。
  var audioCtx = null, analyser = null, micStream = null, levelTimer = null;
  var peakLevel = 0;          // この発話でいちばん大きかった音量
  var loudHistory = [];       // 過去の発話の音量（その人の普段の声を知るため）
  var MAX_LOUD_HISTORY = 12;
  var LOUD_RATIO = 1.35;      // 普段の何倍で「大きな声」とみなすか

  function startLevelMeter() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { return; }
    var Ctx = window.AudioContext || window.webkitAudioContext;
    if (!Ctx) { return; }
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (stream) {
      micStream = stream;
      audioCtx = new Ctx();
      var src = audioCtx.createMediaStreamSource(stream);
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 1024;
      src.connect(analyser);
      var buf = new Uint8Array(analyser.fftSize);
      levelTimer = setInterval(function () {
        analyser.getByteTimeDomainData(buf);
        var sum = 0;
        for (var i = 0; i < buf.length; i++) {
          var v = (buf[i] - 128) / 128;
          sum += v * v;
        }
        var rms = Math.sqrt(sum / buf.length);
        if (rms > peakLevel) { peakLevel = rms; }
      }, 50);
    }).catch(function () {
      // マイクを二重に開けない端末では、文字の手がかりだけで判定する
      analyser = null;
    });
  }

  function stopLevelMeter() {
    if (levelTimer) { clearInterval(levelTimer); levelTimer = null; }
    if (micStream) {
      micStream.getTracks().forEach(function (t) { t.stop(); });
      micStream = null;
    }
    if (audioCtx) { try { audioCtx.close(); } catch (e) {} audioCtx = null; }
    analyser = null;
  }

  // この発話が「普段より大きな声」だったか。
  // 測れていない、または比べる相手が少ないうちは判定しない（false）。
  function wasLoud() {
    if (!peakLevel) { return false; }
    if (loudHistory.length < 3) { return false; }
    var sum = 0;
    for (var i = 0; i < loudHistory.length; i++) { sum += loudHistory[i]; }
    var avg = sum / loudHistory.length;
    return avg > 0 && peakLevel > avg * LOUD_RATIO;
  }

  function rememberLevel() {
    if (peakLevel > 0) {
      loudHistory.push(peakLevel);
      if (loudHistory.length > MAX_LOUD_HISTORY) { loudHistory.shift(); }
    }
    peakLevel = 0;
  }

  function startListening() {
    finalText = '';
    heard.textContent = '';
    peakLevel = 0;
    if (!analyser) { startLevelMeter(); }
    try { rec.start(); }
    catch (err) { say('聞き取りを開始できませんでした。', true); }
  }

  function stopListening() {
    listening = false;
    micBtn.classList.remove('on');
    micBtn.textContent = '🎤 押して話す';
    try { rec.stop(); } catch (err) { /* 既に止まっている */ }
    stopLevelMeter();     // マイクを掴んだままにしない
  }

  micBtn.onclick = function () {
    if (listening) { stopListening(); say(''); }
    else { startListening(); }
  };
})();
</script></body></html>
"""


class _BridgeHTTPServer(http.server.ThreadingHTTPServer):
    """
    待ち受け用のHTTPサーバー。

    ⚠️ allow_reuse_address を明示的に切っている。
    HTTPServerは既定でこれを1にするが、WindowsのSO_REUSEADDRはLinuxと意味が違い、
    「他のプロセスが現に待ち受けているポート」にも後から割り込んで bind できてしまう。
    そのままだと、アプリを二重起動したり他アプリが同じポートを使っていたりしても
    bindが成功し、送った文がどちらのプロセスに届くか分からない状態になる。
    ここでは素直に失敗させ、「ポートが使用中です」と伝えられるようにする。
    """
    allow_reuse_address = False
    daemon_threads = True


class PhoneBridgeServer:
    """
    同じWi-Fi内のスマホから文字を受け取り、PC側で読み上げるための簡易Webサーバー。

    ⚠️ このサーバーは「受け取った文字をPCに喋らせる」ものなので、無防備に開くと
    同じネットワークにいる第三者が自由にPCから音を出せてしまう。そのため
    　・既定では起動しない（設定で明示的にONにしたときだけ待ち受ける）
    　・すべての送信に暗証番号(PIN)を要求する
    　・受け付けるのは読み上げ用の文字だけで、ファイル等には一切触れない
    という前提で作ってある。
    """

    def __init__(self, on_text, log_callback=None, port=DEFAULT_PHONE_BRIDGE_PORT,
                 list_phrases=None, save_phrase=None, delete_phrase=None,
                 analyze_text=None, speak_query=None):
        self.on_text = on_text                       # 受け取った文字を渡す先（読み上げキューへの投入）
        # 定型文の取得・保存・削除。渡されない場合は定型文機能なしで動く
        self.list_phrases = list_phrases or (lambda: [])
        self.save_phrase = save_phrase or (lambda text: False)
        self.delete_phrase = delete_phrase or (lambda text: False)
        # 声の解析ページ用。渡されない場合は解析機能なしで動く
        self.analyze_text = analyze_text or (lambda text: (None, "解析機能が使えません。"))
        self.speak_query = speak_query or (lambda query, label="": (False, "読み上げ機能が使えません。"))
        self.log_callback = log_callback or (lambda m: None)
        self.port = port
        self.pin = ""
        self._httpd = None
        self._thread = None
        # 暗証番号の総当たり対策。連続で失敗したら一定時間すべて受け付けない
        self._fail_count = 0
        self._blocked_until = 0.0
        self._fail_lock = threading.Lock()
        # 解析結果の預かり所（PHONE_BRIDGE_MAX_ANALYSES 参照）
        self._analyses = {}
        self._analysis_lock = threading.Lock()
        # HTTPSで配信しているか。スマホのブラウザでマイク（音声認識）を使うには
        # 「安全なページ」である必要があり、平文HTTPでは使えない。
        self.use_https = False
        self.cert_hostname = ""      # 証明書に書かれている名前（この名前で開いてもらう）
        self.cert_is_trusted = False # 正規の証明書か（自己署名なら警告が出る）

    def remember_analysis(self, query):
        """解析結果を預かり、それを指す合言葉を返す（古いものから捨てる）"""
        token = secrets.token_urlsafe(12)
        with self._analysis_lock:
            self._analyses[token] = query
            while len(self._analyses) > PHONE_BRIDGE_MAX_ANALYSES:
                try:
                    del self._analyses[next(iter(self._analyses))]
                except (StopIteration, KeyError):
                    break
        return token

    def get_analysis(self, token):
        with self._analysis_lock:
            return self._analyses.get(token)

    def check_pin(self, pin):
        """
        暗証番号を照合する。戻り値: (通ったか, 待たされる残り秒数)

        6桁は総当たりが現実的な桁数で、同じWi-Fiにいる相手なら
        スクリプトで数時間も回せば当てられてしまう。失敗が続いたら
        しばらく門を閉じることで、総当たりを非現実的な時間に引き延ばす。
        """
        now = time.time()
        with self._fail_lock:
            if now < self._blocked_until:
                return False, int(self._blocked_until - now) + 1

            ok = bool(self.pin) and secrets.compare_digest(str(pin), self.pin)
            if ok:
                self._fail_count = 0
                return True, 0

            self._fail_count += 1
            if self._fail_count >= PHONE_BRIDGE_MAX_PIN_FAILURES:
                self._fail_count = 0
                self._blocked_until = now + PHONE_BRIDGE_LOCKOUT_SECONDS
                self.log(
                    f"🚫 スマホ連携: 暗証番号の失敗が続いたため、"
                    f"{PHONE_BRIDGE_LOCKOUT_SECONDS}秒間すべての送信を受け付けません。"
                )
                return False, PHONE_BRIDGE_LOCKOUT_SECONDS
            return False, 0

    def log(self, message):
        try:
            self.log_callback(message)
        except Exception:
            pass

    @staticmethod
    def get_lan_ip():
        """このPCがLAN内で使っているIPアドレスを調べる（スマホから開くURLの組み立て用）"""
        try:
            # UDPソケットは connect しても実際にはパケットを送らない。
            # OSのルーティング表から「外に出るときに使うIP」を引くための常套手段。
            with contextlib.closing(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) as s:
                s.settimeout(1.0)
                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]
        except Exception:
            return "127.0.0.1"

    def get_url(self):
        scheme = "https" if self.use_https else "http"
        host = self.cert_hostname or self.get_lan_ip()
        return f"{scheme}://{host}:{self.port}/"

    def is_running(self):
        return self._httpd is not None

    @staticmethod
    def generate_pin():
        """推測されにくい6桁の暗証番号を作る（randomではなくsecretsを使う）"""
        return f"{secrets.randbelow(1000000):06d}"

    def _build_handler(self):
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            # 既定の実装はリクエストのたびに標準エラーへ出力する。
            # exe(--windowed)では出力先が無く、無駄なので黙らせる。
            def log_message(self, fmt, *args):
                pass

            def _send_json(self, status, payload):
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path in ("/", "/index.html"):
                    page = PHONE_BRIDGE_PAGE
                elif self.path in ("/voice", "/voice/"):
                    page = PHONE_BRIDGE_VOICE_PAGE
                elif self.path in ("/mic", "/mic/"):
                    page = PHONE_BRIDGE_MIC_PAGE
                else:
                    self.send_error(404)
                    return
                body = page.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                # ページを端末にキャッシュさせない（PIN入力欄が残り続けないように）
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                if self.path not in ("/speak", "/phrases", "/phrases/add", "/phrases/delete",
                                     "/analyze", "/speak_accent"):
                    self.send_error(404)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = 0
                if length <= 0 or length > 4096:
                    self._send_json(400, {"ok": False, "message": "送信内容が不正です。"})
                    return

                try:
                    payload = json.loads(self.rfile.read(length).decode("utf-8"))
                    pin = str(payload.get("pin", ""))
                    text = str(payload.get("text", ""))
                except Exception:
                    self._send_json(400, {"ok": False, "message": "送信内容が不正です。"})
                    return

                # compare_digestで比較し、応答時間から桁を推測されないようにする。
                # 定型文の取得も同じ照合を通す（保存した文が誰にでも見えては困るため）
                accepted_pin, wait_seconds = server.check_pin(pin)
                if not accepted_pin:
                    if wait_seconds:
                        self._send_json(429, {
                            "ok": False,
                            "message": f"暗証番号の失敗が続いたため、{wait_seconds}秒お待ちください。"
                        })
                        return
                    server.log("⚠️ スマホ連携: 暗証番号が違う送信を拒否しました。")
                    self._send_json(403, {"ok": False, "message": "暗証番号が違います。"})
                    return

                if self.path == "/phrases":
                    self._send_json(200, {"ok": True, "phrases": server.list_phrases()})
                    return

                # --- 編集したアクセントで喋らせる ---
                # 預けてある解析結果に、スマホから来たアクセント位置だけを当てはめる。
                # スマホから受け取るのは数値の配列だけなので、
                # エンジンへ任意のJSONを転送させずに済む。
                if self.path == "/speak_accent":
                    query = server.get_analysis(str(payload.get("token", "")))
                    if query is None:
                        self._send_json(404, {
                            "ok": False, "message": "解析結果が見つかりません。もう一度解析してください。"})
                        return

                    phrases = query.get("accent_phrases") or []
                    accents = payload.get("accents")
                    if not isinstance(accents, list) or len(accents) != len(phrases):
                        self._send_json(400, {"ok": False, "message": "アクセントの指定が不正です。"})
                        return

                    edited = json.loads(json.dumps(query))     # 預かり分を壊さないよう複製する
                    for phrase, raw_accent in zip(edited["accent_phrases"], accents):
                        mora_count = len(phrase.get("moras") or [])
                        try:
                            value = int(raw_accent)
                        except (TypeError, ValueError):
                            self._send_json(400, {"ok": False, "message": "アクセントの指定が不正です。"})
                            return
                        # 0(平板)〜モーラ数 の範囲に収める。範囲外を渡すとエンジンが落ちる
                        phrase["accent"] = max(0, min(mora_count, value))

                    ok, reason = server.speak_query(edited, str(payload.get("label", "")))
                    if not ok:
                        self._send_json(500, {"ok": False, "message": reason})
                        return
                    self._send_json(200, {"ok": True, "message": "このアクセントで読み上げます。"})
                    return

                text = text.strip()
                if not text:
                    self._send_json(400, {"ok": False, "message": "文が空です。"})
                    return

                truncated = len(text) > MAX_SPEECH_TEXT_LENGTH
                text = text[:MAX_SPEECH_TEXT_LENGTH]

                # --- 文を解析して、アクセント構造をスマホへ返す ---
                if self.path == "/analyze":
                    result, reason = server.analyze_text(text)
                    if result is None:
                        self._send_json(503, {"ok": False, "message": reason})
                        return
                    # audio_queryはサーバーが預かり、スマホには合言葉と要約だけ返す
                    self._send_json(200, {
                        "ok": True,
                        "token": server.remember_analysis(result["query"]),
                        "text": text,
                        "kana": result["kana"],
                        "engine": result["engine_label"],
                        "phrases": result["phrases"],
                        "message": "解析しました。" if not truncated
                                   else f"長かったので先頭{MAX_SPEECH_TEXT_LENGTH}文字だけ解析しました。",
                    })
                    return

                if self.path == "/phrases/add":
                    if not server.save_phrase(text):
                        self._send_json(500, {"ok": False, "message": "保存できませんでした。"})
                        return
                    self._send_json(200, {"ok": True, "message": "定型文に保存しました。",
                                          "phrases": server.list_phrases()})
                    return

                if self.path == "/phrases/delete":
                    if not server.delete_phrase(text):
                        self._send_json(404, {"ok": False, "message": "その定型文は見つかりませんでした。"})
                        return
                    self._send_json(200, {"ok": True, "message": "削除しました。",
                                          "phrases": server.list_phrases()})
                    return

                # ⚠️ 音声認識から来た文にだけ「？」「！」を補う。
                # 自分で打った文（定型文など）は、書いたとおりの記号を尊重する。
                # loud は「普段より大きな声だった」という合図（感嘆の主な手がかり）。
                if payload.get("from_speech"):
                    text = apply_sentence_marks(text, loud=bool(payload.get("loud")))

                accepted = server.on_text(text)
                if not accepted:
                    self._send_json(429, {"ok": False, "message": "読み上げが混み合っています。少し待ってください。"})
                    return

                message = "読み上げます。"
                if truncated:
                    message = f"長かったので先頭{MAX_SPEECH_TEXT_LENGTH}文字だけ読み上げます。"
                self._send_json(200, {"ok": True, "message": message})

        return Handler

    # --- HTTPS用の証明書 ---
    # ⚠️ スマホのブラウザでマイク（音声認識）を使うには「安全なページ」が要る。
    # 平文HTTPだとブラウザがマイクを開かせてくれない。
    #
    # 証明書は2通り。
    #   ① Tailscaleの正規証明書 … 警告なしで開ける。ただしtailnet側で
    #      「HTTPS Certificates」を有効にしていないと発行できない
    #   ② 自作の証明書（自己署名）… いつでも作れるが、初回だけブラウザの
    #      警告を手動でまたぐ必要がある
    # ①が使えるなら①、駄目なら②に落とす。
    TAILSCALE_PATHS = (
        r"C:\Program Files\Tailscale\tailscale.exe",
        r"C:\Program Files (x86)\Tailscale\tailscale.exe",
    )

    @classmethod
    def _tailscale_exe(cls):
        for path in cls.TAILSCALE_PATHS:
            if os.path.exists(path):
                return path
        return shutil.which("tailscale") or ""

    @classmethod
    def tailscale_hostname(cls):
        """このPCのTailscale上の名前（使っていなければ空文字）"""
        exe = cls._tailscale_exe()
        if not exe:
            return ""
        try:
            out = subprocess.run([exe, "status", "--json"], capture_output=True,
                                 timeout=10, text=True, encoding="utf-8",
                                 errors="replace").stdout
            name = (json.loads(out).get("Self") or {}).get("DNSName", "")
            return name.rstrip(".")
        except Exception:
            return ""

    def _try_tailscale_cert(self, cert_dir):
        """Tailscaleの正規証明書を取りにいく。取れたら (証明書, 鍵, 名前)"""
        host = self.tailscale_hostname()
        exe = self._tailscale_exe()
        if not host or not exe:
            return None
        # ⚠️ 保存先が無いと tailscale cert は書き込みに失敗する。
        # 作らずに呼ぶと「正規証明書が取れない」と誤判定して自己署名に落ち、
        # 本来は出ないはずのブラウザ警告が出る（実際にそうなっていた）。
        try:
            os.makedirs(cert_dir, exist_ok=True)
        except Exception:
            return None
        cert_path = os.path.join(cert_dir, "tailscale.crt")
        key_path = os.path.join(cert_dir, "tailscale.key")
        try:
            result = subprocess.run(
                [exe, "cert", "--cert-file", cert_path, "--key-file", key_path, host],
                capture_output=True, timeout=120, text=True,
                encoding="utf-8", errors="replace")
        except Exception:
            return None
        if result.returncode != 0 or not os.path.exists(cert_path):
            # tailnet側でHTTPS証明書が有効になっていない場合はここに来る
            return None
        return cert_path, key_path, host

    def _make_self_signed(self, cert_dir):
        """自作の証明書を用意する。既にあって期限内ならそれを使い回す。"""
        if x509 is None:
            return None
        cert_path = os.path.join(cert_dir, "self.crt")
        key_path = os.path.join(cert_dir, "self.key")
        host = self.tailscale_hostname() or self.get_lan_ip()

        # 使い回せるものがあるか（毎回作り直すと、スマホ側で警告をまたぎ直しになる）
        if os.path.exists(cert_path) and os.path.exists(key_path):
            try:
                with open(cert_path, "rb") as f:
                    existing = x509.load_pem_x509_certificate(f.read())
                not_after = existing.not_valid_after_utc
                names = [n.value for n in existing.subject]
                if not_after > datetime.datetime.now(datetime.timezone.utc) and host in names:
                    return cert_path, key_path, host
            except Exception:
                pass

        try:
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, host)])
            alt = [x509.DNSName(host), x509.DNSName("localhost")]
            for addr in {self.get_lan_ip(), "127.0.0.1"}:
                try:
                    alt.append(x509.IPAddress(ipaddress.ip_address(addr)))
                except ValueError:
                    pass
            now = datetime.datetime.now(datetime.timezone.utc)
            cert = (x509.CertificateBuilder()
                    .subject_name(subject).issuer_name(subject)
                    .public_key(key.public_key())
                    .serial_number(x509.random_serial_number())
                    .not_valid_before(now - datetime.timedelta(minutes=5))
                    .not_valid_after(now + datetime.timedelta(days=825))
                    .add_extension(x509.SubjectAlternativeName(alt), critical=False)
                    .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
                    .sign(key, hashes.SHA256()))
            os.makedirs(cert_dir, exist_ok=True)
            with open(cert_path, "wb") as f:
                f.write(cert.public_bytes(serialization.Encoding.PEM))
            with open(key_path, "wb") as f:
                f.write(key.private_bytes(serialization.Encoding.PEM,
                                          serialization.PrivateFormat.TraditionalOpenSSL,
                                          serialization.NoEncryption()))
            return cert_path, key_path, host
        except Exception:
            return None

    def prepare_https(self, cert_dir):
        """
        HTTPSで配信するための証明書を用意する。
        戻り値: (SSLContext, 名前, 正規の証明書か) / 用意できなければ (None, "", False)
        """
        found = self._try_tailscale_cert(cert_dir)
        trusted = found is not None
        if found is None:
            # ⚠️ どちらの証明書になったかは、スマホでの見え方（警告の有無）を
            # 決める重要な違い。黙って落とさず、必ず理由を残す。
            if self.tailscale_hostname():
                self.log("ℹ️ Tailscaleの正規証明書を取得できなかったため、"
                         "自分で作った証明書を使います（初回だけスマホに警告が出ます）。")
            found = self._make_self_signed(cert_dir)
        if found is None:
            return None, "", False
        cert_path, key_path, host = found
        try:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert_path, key_path)
        except Exception:
            return None, "", False
        return context, host, trusted

    def start(self, pin, https=False, cert_dir=None):
        """待ち受けを開始する。戻り値: (成功したか, エラーメッセージ)"""
        if self.is_running():
            return True, ""
        self.pin = pin
        self.use_https = False
        self.cert_hostname = ""
        self.cert_is_trusted = False

        context = None
        if https:
            context, host, trusted = self.prepare_https(cert_dir or BASE_DIR)
            if context is None:
                return False, (
                    "HTTPS用の証明書を用意できませんでした。\n"
                    "HTTPSを使わない設定に戻すか、Tailscaleの管理画面で\n"
                    "「HTTPS Certificates」を有効にしてください。"
                )
            self.cert_hostname, self.cert_is_trusted = host, trusted

        try:
            httpd = _BridgeHTTPServer(("0.0.0.0", self.port), self._build_handler())
        except OSError as e:
            return False, (
                f"ポート{self.port}を使用できませんでした。\n"
                "このアプリを二重に起動していないか、他のアプリが同じポートを使っていないか"
                f"確認してください。\n\n詳細: {e}"
            )

        if context is not None:
            try:
                httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
                self.use_https = True
            except Exception as e:
                httpd.server_close()
                return False, f"HTTPSを開始できませんでした: {str(e).splitlines()[0][:120]}"

        self._httpd = httpd
        self._thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        self._thread.start()
        return True, ""

    def stop(self):
        if not self.is_running():
            return
        httpd, self._httpd = self._httpd, None
        try:
            httpd.shutdown()
            httpd.server_close()
        except Exception:
            pass
        self._thread = None


# ====================================================
# 📱 MuMu Player の操作（公式CLI: MuMuManager.exe 経由）
# ====================================================
class MuMuController:
    """
    MuMu Playerの起動状態を調べ、必要なら本体と対象アプリを起動する。

    ⚠️ adbの接続先を決め打ちしてはいけない。
    MuMu Player 12はインスタンスごとにadbポートが変わり、ホストもlocalhostとは限らない
    （実測環境では 192.168.1.7:5555 で、従来試していた 127.0.0.1:7555 / 16384 はどちらも接続拒否だった）。
    MuMuManager.exe に問い合わせれば正確な host/port が返るので、必ずそちらを使う。

    MuMuが入っていない環境（BlueStacks等）でも困らないよう、
    このクラスが使えない場合は呼び出し側が従来の方法にフォールバックする。
    """

    # インストール先の候補。バージョンや配布版で場所が変わるため複数見る
    KNOWN_PATHS = (
        r"C:\Program Files\Netease\MuMuPlayer\nx_main\MuMuManager.exe",
        r"C:\Program Files\Netease\MuMuPlayerGlobal-12.0\nx_main\MuMuManager.exe",
        r"C:\Program Files\Netease\MuMuPlayer-12.0\nx_main\MuMuManager.exe",
        r"C:\Program Files\Netease\MuMuPlayer-12.0\shell\MuMuManager.exe",
        r"C:\Program Files (x86)\Netease\MuMuPlayer\nx_main\MuMuManager.exe",
    )

    def __init__(self, log_callback=None, manager_path=""):
        self.log_callback = log_callback or (lambda m: None)
        self.manager_path = manager_path or ""
        # 番号の解決結果を短時間だけ覚えておく (key, resolved, 取得時刻)
        self._index_cache = None

    def log(self, message):
        try:
            self.log_callback(message)
        except Exception:
            pass

    # --- 場所の特定 ---
    @classmethod
    def detect_manager_path(cls):
        """MuMuManager.exeを探す。見つからなければ空文字。"""
        for path in cls.KNOWN_PATHS:
            if os.path.exists(path):
                return path
        return ""

    def resolve_manager_path(self):
        """設定された場所を優先し、無ければ自動検出する"""
        if self.manager_path and os.path.exists(self.manager_path):
            return self.manager_path
        return self.detect_manager_path()

    def is_available(self):
        return bool(self.resolve_manager_path())

    # --- CLI実行 ---
    def _run(self, args, timeout=30):
        """
        MuMuManagerを実行して標準出力を返す。失敗時は None。
        exe(--windowed)から呼ぶため、コンソール窓が一瞬出ないようにしている。
        """
        path = self.resolve_manager_path()
        if not path:
            return None
        try:
            result = subprocess.run(
                [path] + list(args),
                capture_output=True, timeout=timeout,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            # 環境によって出力がUTF-8でないことがあるため、壊れた文字は無視して読む
            return result.stdout.decode("utf-8", errors="replace")
        except Exception as e:
            self.log(f"⚠️ MuMuManagerの実行に失敗しました: {e}")
            return None

    @staticmethod
    def _parse_json(raw):
        """出力から最初のJSONオブジェクトを取り出す（前後に文言が混ざることがあるため）"""
        if not raw:
            return None
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            return json.loads(raw[start:end + 1])
        except ValueError:
            return None

    # --- 状態の取得 ---
    @staticmethod
    def _error_message(data):
        """MuMuManagerがエラーを返した場合のメッセージ（正常なら空文字）"""
        if isinstance(data, dict) and data.get("errcode") not in (None, 0):
            return str(data.get("errmsg") or f"エラーコード {data.get('errcode')}")
        return ""

    def list_instances(self):
        """
        存在するインスタンスを {番号: 情報} で返す。

        ⚠️ インスタンス番号を決め打ちしてはいけない。
        MuMu 6にアップデートすると番号が変わることがあり（実測で 0 → 1）、
        しかも1台しか無くても is_main が false になる。
        「0番」も「メイン」も当てにならないので、必ずこの一覧から拾う。
        """
        data = self._parse_json(self._run(["info", "-v", "all"], timeout=20))
        if not data:
            return {}
        # MuMu 6 は {"1": {...}} のように番号をキーにした辞書を返す。
        # 旧バージョンは単一のオブジェクトを返すため、両方を受け付ける。
        if "index" in data:
            return {str(data.get("index", "0")): data}
        return {k: v for k, v in data.items() if isinstance(v, dict) and "index" in v}

    def detect_instance_index(self):
        """
        使うインスタンス番号を決める。優先順: 起動中 > メイン指定 > 一番小さい番号。
        1台も無ければNone。
        """
        instances = self.list_instances()
        if not instances:
            return None
        for picker in (lambda v: v.get("is_android_started"), lambda v: v.get("is_main")):
            hit = [k for k, v in instances.items() if picker(v)]
            if hit:
                return hit[0]
        return sorted(instances, key=lambda k: int(k) if str(k).isdigit() else 9999)[0]

    # 番号の解決結果を使い回す秒数。
    # 番号はMuMuの再インストールでもしない限り変わらないのに、解決のたびに
    # MuMuManagerを起動する（1回あたり約0.3秒）。起動待ちのループでは
    # これが積み上がって待ち時間が伸びるため、短時間だけ覚えておく。
    INDEX_CACHE_SECONDS = 30

    def resolve_index(self, preferred=None, use_cache=True):
        """
        使う番号を確定する。指定された番号が実在すればそれを、無ければ自動検出する。
        """
        key = None if preferred is None else str(preferred)
        now = time.time()
        cache = getattr(self, "_index_cache", None)
        if use_cache and cache and cache[0] == key and (now - cache[2]) < self.INDEX_CACHE_SECONDS:
            return cache[1]

        instances = self.list_instances()
        if key is not None and key in instances:
            resolved = key
        else:
            resolved = self.detect_instance_index()
            # 案内は結論が変わったときだけ。毎回出すとログが埋まる。
            if (resolved is not None and key is not None
                    and (cache is None or cache[1] != resolved or cache[0] != key)):
                self.log(f"ℹ️ MuMuのインスタンス番号 {preferred} が見つからないため、{resolved} を使います。")

        self._index_cache = (key, resolved, now)
        return resolved

    def forget_index_cache(self):
        """MuMuの場所を変えた場合など、番号を必ず取り直したいときに呼ぶ"""
        self._index_cache = None

    def get_info(self, index=None):
        """
        インスタンスの情報（adbポート・起動状態など）を辞書で返す。
        indexを省略するか実在しない番号を渡した場合は、自動検出した番号を使う。
        """
        resolved = self.resolve_index(index)
        if resolved is None:
            return None
        data = self._parse_json(self._run(["info", "-v", str(resolved)], timeout=20))
        error = self._error_message(data)
        if error:
            self.log(f"⚠️ MuMu: {error}")
            return None
        return data

    @staticmethod
    def background_frame_limit_of(settings):
        """
        インスタンスの設定（setting -a の中身）から、「フレームレートを動的に調整」が ON のときの、操作していない窓の
        フレームレートの上限を返す。OFF・上限がふだんと同じ（下がらない）・読めないときは None
        """
        if not isinstance(settings, dict):
            return None
        if str(settings.get("dynamic_adjust_frame_rate", "")).strip().lower() != "true":
            return None
        try:
            low = int(str(settings.get("dynamic_low_frame_rate_limit", "")).strip())
        except ValueError:
            return None
        try:
            high = int(str(settings.get("max_frame_rate", "")).strip())
        except ValueError:
            high = 0
        if high and low >= high:
            return None
        return low

    def background_frame_limit(self, index=None):
        """
        MuMu の窓が後ろにある（操作していない）ときにフレームレートを下げる設定なら、その上限。下げないなら None。読むだけ。
        ⚠️ 2026-12-10 実測: 本人の MuMu は ON・上限5で、メインモニターで別の作業をしているあいだ、返信が遅れたり送れなかったりした
        """
        resolved = self.resolve_index(index)
        if resolved is None:
            return None
        data = self._parse_json(self._run(["setting", "-v", str(resolved), "-a"], timeout=20))
        if self._error_message(data):
            return None
        return self.background_frame_limit_of(data)

    @staticmethod
    def is_android_ready(info):
        """Androidが起動しきっているか。ここがTrueにならないとadb接続もアプリ起動もできない。"""
        if not info:
            return False
        return bool(info.get("is_android_started")) and info.get("player_state") == "start_finished"

    @staticmethod
    def get_adb_address(info):
        """接続すべき 'host:port' を返す（取得できなければNone）"""
        if not info:
            return None
        port = info.get("adb_port")
        if not port:
            return None
        host = info.get("adb_host_ip") or "127.0.0.1"
        return f"{host}:{port}"

    def list_apps(self, index=None):
        """
        インストール済みアプリを (現在起動中のパッケージ, {パッケージ: アプリ名}) で返す。
        パッケージ名を手で入力させずに選ばせるために使う。
        """
        resolved = self.resolve_index(index)
        if resolved is None:
            return "", {}
        data = self._parse_json(
            self._run(["control", "-v", str(resolved), "app", "info", "-i"], timeout=30))
        error = self._error_message(data)
        if error:
            # MuMuが起動していないと "player not running" が返る
            self.log(f"⚠️ MuMu: {error}")
            return "", {}
        if not data:
            return "", {}
        active = data.get("active", "") or ""
        apps = {
            pkg: (value.get("app_name") or pkg)
            for pkg, value in data.items()
            if pkg != "active" and isinstance(value, dict)
        }
        return active, apps

    # --- 起動 ---
    def launch(self, index=None, package="", wait_seconds=120):
        """
        MuMu本体（必要ならアプリも）を起動し、Androidの起動完了まで待つ。
        戻り値: (成功したか, メッセージ)

        packageを渡すと本体の起動とアプリの起動をまとめて依頼できる。
        既に起動済みでも同じ呼び方で問題ない。
        """
        if not self.is_available():
            return False, "MuMuManager.exeが見つかりません。MuMuの場所を設定してください。"

        resolved = self.resolve_index(index)
        if resolved is None:
            return False, ("MuMuのインスタンスが見つかりません。"
                           "MuMuを一度手動で起動して、端末が作成されているか確認してください。")

        info = self.get_info(resolved)
        already = self.is_android_ready(info)

        args = ["control", "-v", str(resolved), "launch"]
        if package:
            args += ["-pkg", package]
        if already and package:
            # 起動済みなら、本体ではなくアプリだけを前面に出す
            args = ["control", "-v", str(resolved), "app", "launch", "-pkg", package]
        elif already and not package:
            return True, "MuMuは既に起動しています。"

        self.log("🚀 MuMuを起動しています..." if not already else "🚀 対象アプリを起動しています...")
        raw = self._run(args, timeout=60)
        if raw is None:
            return False, "起動コマンドの実行に失敗しました。"
        error = self._error_message(self._parse_json(raw))
        if error:
            return False, f"起動できませんでした（{error}）。"

        deadline = time.time() + wait_seconds
        while time.time() < deadline:
            if self.is_android_ready(self.get_info(resolved)):
                # Androidが起動した直後はアプリ側の準備が整っていないことがあるため少し待つ
                time.sleep(2)
                return True, f"起動しました（インスタンス {resolved}）。"
            time.sleep(3)
        return False, f"{wait_seconds}秒待ってもMuMuの起動が完了しませんでした。"


# ====================================================
# 🤖 2. 監視ワーカー (uiautomator2 + XML解析 + 自動返信)
# ====================================================
class AgentChatText(str):
    """
    AI がチャットに書き込む文（段階5b）。手入力送信の待ち行列に、手入力の文と一緒に並ぶ。
    ふつうの文字列と同じに送られるが、印が付いているので緊急停止で AI の分だけ捨てられる（本人の手入力は消さない。T50）。
    mention はメンションする相手のアカウント名（送るときに、その人のアイコンをダブルタップする）
    """
    mention = None


class AutoReplyWorker:
    def __init__(self, db: DatabaseManager, log_callback):
        self.db = db
        self.log_callback = log_callback
        self.is_running = False
        self.thread = None

        # MuMuの検出・起動用。dbがNoneのテスト時でも作れるようにしておく
        saved_path = db.get_setting("mumu_manager_path", "") if db is not None else ""
        self.mumu = MuMuController(self.log_callback, manager_path=saved_path or "")

        # 監視開始時に判明する前面アプリ。裏のランチャー等を読み飛ばすのに使う
        self._foreground_package = ""
        # 対象アプリが前面から外れているか（外れたときだけ知らせるための状態）
        self._foreground_away = False
        self._last_foreground_check = 0
        # ルームの画面へ戻す処理の状態（_return_to_room_if_away）
        self._reset_room_return()
        # クリップボード貼り付けが使える端末か。一度失敗したらFalseにして以降は試さない
        self._clipboard_paste_available = True
        # 対象アプリが表示されているディスプレイ番号（MuMuは画面を複数持つ）。
        # ⚠️ このワーカーは起動から終了まで使い回されるので、監視を始めるたびに
        # 消しておくこと。前回の番号が残っていると、対象アプリがまだ表示されて
        # いない間、別の画面のつもりで読み書きしてしまう。
        self._target_display = None

        self.re_node = re.compile(r'<node\s+([^>]+)>')
        self.re_text = re.compile(r'text="([^"]+)"')
        self.re_desc = re.compile(r'content-desc="([^"]+)"')
        self.re_bounds = re.compile(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"')
        self.re_class = re.compile(r'class="([^"]+)"')
        self.re_clickable = re.compile(r'clickable="true"')
        # どのアプリの部品かを見分ける（uiautomator2の入力補助バーを除外するのに使う）
        self.re_package = re.compile(r'package="([^"]+)"')
        # 部品の名前（入力欄を etText で探すのに使う）
        self.re_resource = re.compile(r'resource-id="([^"]*)"')

        self._last_seen_any_chat = ""

        # 監視ループから毎回DBを読むと0.3秒ごとに何度も接続することになるため、
        # 短時間だけ結果を保持する（設定変更への追従はこの秒数だけ遅れる）
        self._config_cache = None
        self._config_cache_time = 0.0
        self.CONFIG_CACHE_SECONDS = 1.0

        # ログ保存時にマスクせず残す語（自分で登録した検知ワード・返信ワード）。
        # 設定を読み込むたびに最新化される。
        self._log_keep_words = []

        # 手入力した文字の送信待ちと、直近で手入力送信した文。
        # ⚠️ 送信そのものは必ず監視スレッドにやらせること。別スレッドから直接
        #    エミュレータへ入力すると監視ループの操作と混ざる。MuMuは画面を
        #    4枚同時に動かしていて座標が重なるため、狙いと別の画面を触ってしまい
        #    「設定アプリが勝手に開く」「ホーム画面に戻る」が起きる。
        self._manual_queue = []
        self._recent_manual_texts = []
        self._manual_lock = threading.Lock()
        self._agent_discards = 0      # 緊急停止で AI の文を捨てた回数（取り出し中の文を戻さないための印）
        # 有効なペアの {検知ワード: 対象}（KEYWORD_TARGET_*）。_get_runtime_config が更新する
        self._keyword_targets = {}
        # 自動スクロールの (間隔の秒, なぞる秒)。_get_runtime_config で設定を読み直す（監視中に変えても数秒で効く）
        self._scroll_interval, self._scroll_swipe_seconds = SCROLL_INTERVAL_DEFAULT, SCROLL_SWIPE_DEFAULT
        self._last_swipe_at = None          # 最後になぞり終えた時刻（time.monotonic）
        self._scroll_checked_at = None      # なぞったあと、アプリが消えていないかを最後に確かめた時刻
        self._window_width_cache = None     # (画面の幅, 読んだ時刻, 読んだ端末)
        self._last_input_error = ""         # 最後に送れなかった画面操作のエラー（_run_input に log_failure=False で送ったとき）
        self._reset_scroll_report()
        # 自動返信で送った文（{名前} を差し込んだもの）。自分の発言の見分けに使う（_remember_own_text）
        self._recent_reply_texts = []
        # 範囲を選ばずに開始したか（チャット欄の枠を監視範囲にする）。_run_monitor が決める
        self._auto_range = False
        # 範囲を選ばずに開始したとき、始めた時点でチャット欄が見つかったか（見つからなければ、出した案内の文）
        self._auto_chat_found = False
        self._auto_chat_missing_message = None
        # チャット欄の行を AI へ渡す橋（GravityChatBridge）。App が set_agent_bridge で渡す。None なら渡さない
        self._agent_bridge = None
        # AIタブの判断のログにも出したいこと（AIの文を実際に送れたか・チャット欄が隠れたか）。App が渡す（監視スレッドから呼ぶ）
        self.agent_note = None
        # PC のクリップボードを借りるとき (借りる/返す, 返した中身) で知らせる。App がクリップボードの読み上げを止めるのに使う
        self.clipboard_guard = None
        # 今チャットしている GRAVITY のアカウントが、どの GRAVITY か（MuMu の Android のユーザー。本体=0、アプリ複製=10〜）。
        # ⚠️ アカウントそのものは GRAVITY のアカウント（名前）。ユーザー番号は、名前を引くための手がかりにだけ使う
        self.agent_account_user = None
        self._agent_account_display = None
        self._agent_account_checked_at = 0.0

    def log(self, message):
        # 画面には実際の内容を表示し、DBに保存する分だけ第三者の名前を伏せる
        self.log_callback(message)
        self.db.save_log(mask_screen_text(message, self._log_keep_words))

    # --- 起動 / 停止 ---
    def start(self, screen_x1, screen_y1, screen_x2, screen_y2):
        """
        監視スレッドを開始する。開始できた場合のみTrueを返す。
        停止直後はis_runningがFalseでもスレッドがまだ後片付け中のことがあるため、
        スレッドの生存も確認しないと監視が二重に走って同じ返信が2回送られてしまう。
        """
        if self.is_running or self.is_alive():
            return False
        self.is_running = True
        self._config_cache = None
        self._config_cache_time = 0.0
        self.thread = threading.Thread(
            target=self._monitor_loop,
            args=(screen_x1, screen_y1, screen_x2, screen_y2),
            daemon=True
        )
        self.thread.start()
        return True

    def stop(self):
        self.is_running = False
        self.log("⚠️ 停止リクエストを送信しました。現在の処理が終わり次第停止します...")

    def is_alive(self):
        return self.thread is not None and self.thread.is_alive()

    def set_agent_bridge(self, bridge):
        """チャット欄の行を AI へ渡す橋をつなぐ（段階5）。⚠️ 渡すかどうかは bridge.active() が毎周回決める"""
        self._agent_bridge = bridge

    def _agent_note(self, message):
        """AIタブの判断のログにも出す（2026-10-16 本人「AIの判断記録ログにも表示できるようにした方がいい」）"""
        note = self.agent_note
        if note is None:
            return
        try:
            note(message)
        except Exception:
            pass

    def _agent_bridge_active(self):
        bridge = self._agent_bridge
        try:
            return bridge is not None and bool(bridge.active())
        except Exception:
            return False

    AGENT_ACCOUNT_RECHECK_SECONDS = 60

    def _send_with_mention(self, d, text, name):
        """
        AI の文を、相手へのメンション付きで送る。戻り値: True＝送った / False＝送ろうとして失敗した /
        None＝メンションを付けられなかった（何も送っていない。呼ぶ側がメンションなしのふつうの送り方で送る）。

        メンションを先・文を後にする（2026-10-24 本人「送信する内容の後にメンションするんじゃなくてメンションしてから内容書いて
        チャットに送信して」。実機で、メンションのあとに貼り付けた文が付き、メンションは青いまま）:
          1) 入力欄が空のまま、その人のいちばん新しい発言のアイコンをダブルタップ → GRAVITY がシートを開き、本物のメンション（青い「@名前 」）を入れる
          2) 文を PC のクリップボードに入れ、MuMu に写ってから貼り付ける（カーソルの位置に足す。入力欄を丸ごと入れ替えないのでメンションが残る）
          3) そのまま「送る」を押す。PC のクリップボードは元に戻す
        貼り付けられなければ、下書きを捨てて前の送り方（文を入れてからダブルタップ＝文の後ろにメンション。_send_with_mention_after）にする。
        ⚠️ メンションのあとに入力欄を書き直さない（set_text で書き直すと、青いメンションがただの文字になる）
        """
        display = self._target_display
        # なぞった直後はチャット欄がまだ動いている。止まってからアイコンの位置を測る（2026-11-14 なぞる間隔を短くできるようにした）
        self._wait_scroll_settled()
        try:
            xml = d.dump_hierarchy(compressed=True)
        except Exception:
            return None
        if find_chat_portrait(xml, display, name) is None:
            self._agent_note(f"@ 「{name}」の発言がチャット欄に見えないので、メンションなしで送ります。")
            return None
        if find_by_id(xml, ROOM_SHEET_ID, display) or len(find_by_id(xml, ROOM_INPUT_ID)) != 1:
            # 入力のシートが開いている・入力欄がいくつもある（GRAVITY を複数開いている）ときは、どの欄に入るか分からない
            self._agent_note(f"@ 入力欄を決められないので、メンションなしで送ります（「{name}」）。")
            return None
        current = self._current_input_text(d).strip()
        if current and current != ROOM_INPUT_HINT:
            # 入力欄に文が残っていると、メンションはその後ろに付く。先頭にするため、空にしてシートを閉じる
            try:
                d(resourceIdMatches=rf".*:id/{ROOM_INPUT_ID}$").set_text("", timeout=self.FOCUSED_FIELD_WAIT)
            except Exception:
                return None
            if not self._close_sheet_keeping_text(d):
                return None
        mine = self._normalize_for_compare(text)
        for attempt in range(2):
            try:
                xml = d.dump_hierarchy(compressed=True)
            except Exception:
                return None
            if find_by_id(xml, ROOM_SHEET_ID, display):
                break
            point = find_chat_portrait(xml, display, name)       # 押す直前に測り直す（チャット欄が動くことがある）
            if point is None:
                break
            tap = self._input_command("tap", *point)
            try:
                d.shell(f"{tap}; sleep {self.DOUBLE_TAP_GAP}; {tap}")
            except Exception:
                return None
            if self._wait_for_input(d, lambda field: field.startswith("@"), self.MENTION_ADDED_WAIT):
                raw = self._current_input_text(d)
                tagged = raw[1:].strip()
                if not friend_name_matches(tagged, name):
                    self._agent_note(f"⚠️ 別の人（「{tagged}」）へのメンションになったので、送らずに、メンションなしで送り直します"
                                     f"（「{name}」）。")
                    self._clear_mention_draft(d)
                    return None
                if self._paste_after_mention(d, text) and self._wait_for_input(
                        d, lambda field: field.startswith("@") and field.endswith(mine), self.MENTION_TEXT_WAIT):
                    self._agent_note(f"@ アイコンのダブルタップで「{name}」へのメンションを入れ、その後ろに文を入れました。")
                    is_sent = self._tap_send_button(d)
                    time.sleep(1.0)
                    self._close_keyboard_if_open(d)
                    return is_sent
                # 貼り付けられなかった。下書きを捨てて、文の後ろにメンションを付ける前の送り方にする
                self._agent_note(f"@ メンションのあとに文を入れられなかったので、文の後ろにメンションを付けて送ります（「{name}」）。")
                self._clear_mention_draft(d)
                return self._send_with_mention_after(d, text, name)
            self._close_if_left_room_input(d)     # ミニプロフィールなどが開いていたら閉じて、もう1回だけ
            if attempt == 0:
                self._agent_note(f"@ メンションが付かなかったので、もう1回ダブルタップします（「{name}」）。")
        self._agent_note(f"⚠️ アイコンをダブルタップしてもメンションが付かなかったので、メンションなしで送ります（「{name}」）。")
        return None

    MENTION_PASTE_SYNC_WAIT = 5.0    # PC のクリップボードが MuMu に写るまで待つ上限（秒。実測 約2.4秒）

    def _paste_after_mention(self, d, text):
        """
        文を PC のクリップボードに入れ、MuMu に写ってから入力欄に貼り付ける。貼り付けを送れたら True。
        PC のクリップボードは必ず元に戻す。⚠️ 文字以外（画像など）が入っていたら戻せないので、借りずに False
        """
        try:
            kind, saved = win_clipboard_read()
        except Exception:
            return False
        if kind == CLIPBOARD_OTHER:
            return False
        guard = self.clipboard_guard
        if guard is not None:
            guard(True, None)        # クリップボードの読み上げに、借りている間は読まないよう知らせる
        try:
            win_clipboard_write(text)
            deadline = time.monotonic() + self.MENTION_PASTE_SYNC_WAIT
            while True:
                time.sleep(0.2)
                try:
                    if d.clipboard == text:
                        break
                except Exception:
                    pass
                if time.monotonic() >= deadline:
                    return False
            return bool(self._keyevent(d, ANDROID_KEYCODE_PASTE))
        except Exception:
            return False
        finally:
            try:
                win_clipboard_write(saved if kind == CLIPBOARD_TEXT else None)
            except Exception:
                pass
            if guard is not None:
                guard(False, saved)

    def _send_with_mention_after(self, d, text, name):
        """
        前の送り方（2026-10-22〜10-24）: 文を入れてからダブルタップ → 文の後ろにメンション。貼り付けられないときに使う。

        順番が大事（2026-10-22 実機で確かめた。本人「アイコンダブルタップしたらアプリ側で自動で文字入力されるのよ」
        「なまえの文字がアカウント名が青く表示されていたらメンション成功」）:
          1) 下の入力欄（etText）へ文を入れる。⚠️ 2026-10-24 実機: 入れると入力のシートが開くようになった（10/22 は開かなかった）
             → 戻る1回で閉じる（文は下の入力欄に残る。_close_sheet_keeping_text）
          2) その人のいちばん新しい発言のアイコンをダブルタップ → GRAVITY がシートを開き、文の後ろに本物のメンション（青い「@名前 」）を付ける
             （実機: 「てすと」を入れてダブルタップ →「てすと@名前.. 」）
          3) そのまま「送る」を押す
        ⚠️ メンションのあとに入力欄を書き直さない。書き直すと青いメンションが消え、ただの文字の「@名前」になる
           （10/22 まではダブルタップ →「@名前 ＋文」で丸ごと入れ直していて、メンションになっていなかった）。
           画面の部品の上では、本物のメンションもただの文字（「@名前 」）にしか見えないので、「あとから触らない」順番で守る
        ⚠️ シートが開いていると後ろのチャット欄が読めない（アイコンの位置が分からない）ので、シートを開く前にやる
        """
        display = self._target_display
        try:
            xml = d.dump_hierarchy(compressed=True)
        except Exception:
            return None
        point = find_chat_portrait(xml, display, name)
        if point is None:
            self._agent_note(f"@ 「{name}」の発言がチャット欄に見えないので、メンションなしで送ります。")
            return None
        if find_by_id(xml, ROOM_SHEET_ID, display) or len(find_by_id(xml, ROOM_INPUT_ID)) != 1:
            # 入力のシートが開いている・入力欄がいくつもある（GRAVITY を複数開いている）ときは、どの欄に入るか分からない
            self._agent_note(f"@ 入力欄を決められないので、メンションなしで送ります（「{name}」）。")
            return None
        try:
            d(resourceIdMatches=rf".*:id/{ROOM_INPUT_ID}$").set_text(text, timeout=self.FOCUSED_FIELD_WAIT)
        except Exception:
            return None
        mine = self._normalize_for_compare(text)
        # ⚠️ 入れた直後に画面を読むと、まだ反映されていないことがある（2026-10-22 実機: 0.6秒後に読むと案内文のままだった）
        if not self._wait_for_input(d, lambda field: field.startswith(mine), self.MENTION_TEXT_WAIT):
            return None
        if not self._close_sheet_keeping_text(d):
            self._agent_note(f"@ 入力のシートが閉じないので、メンションなしで送ります（「{name}」）。")
            return None
        for attempt in range(2):
            # ⚠️ 押す直前にアイコンの位置を測り直す（文を入れて反映を待つ間に、新しい発言でチャット欄が動くことがある。
            #    ずれた所を押すと、メンションが付かないか、別の人へのメンションになる）
            try:
                xml = d.dump_hierarchy(compressed=True)
            except Exception:
                return None
            if find_by_id(xml, ROOM_SHEET_ID, display):
                break           # シートが開いているとダブルタップにならない（1回目でシートが閉じ、2回目がふつうのタップになる）
            point = find_chat_portrait(xml, display, name)
            if point is None:
                break
            tap = self._input_command("tap", *point)
            try:
                # ⚠️ 2回のタップは順番に送る（2026-10-23 本人「間髪入れずにダブルタップしないとメンションにならない」）。
                #    前は1回目を裏で走らせていて、画面の読み取りで忙しいと2回目と重なったり入れ替わったりしてダブルタップにならなかった。
                #    間は DOUBLE_TAP_GAP 秒＋命令1回ぶん（Android 15 の実測 17〜40ミリ秒）。Android のダブルタップは0.04〜0.3秒の間
                d.shell(f"{tap}; sleep {self.DOUBLE_TAP_GAP}; {tap}")
            except Exception:
                return None
            if self._wait_for_input(d, lambda field: field.startswith(mine) and "@" in field[len(mine):],
                                    self.MENTION_ADDED_WAIT):
                raw = self._current_input_text(d)
                tagged = raw[raw.rfind("@") + 1:].strip() if "@" in raw else ""
                if not friend_name_matches(tagged, name):
                    # ずれた所を押して、別の人のアイコンだった。送らない（メンションごと入力欄を空にして、メンションなしで送り直す）
                    self._agent_note(f"⚠️ 別の人（「{tagged}」）へのメンションになったので、送らずに、メンションなしで送り直します"
                                     f"（「{name}」）。")
                    self._clear_mention_draft(d)
                    return None
                self._agent_note(f"@ アイコンのダブルタップで「{name}」へのメンションが付きました（文の後ろ）。")
                is_sent = self._tap_send_button(d)
                time.sleep(1.0)
                self._close_keyboard_if_open(d)
                return is_sent
            self._close_if_left_room_input(d)     # ミニプロフィールなどが開いていたら閉じて、もう1回だけ
            if attempt == 0:
                self._agent_note(f"@ メンションが付かなかったので、もう1回ダブルタップします（「{name}」）。")
        self._agent_note(f"⚠️ アイコンをダブルタップしてもメンションが付かなかったので、メンションなしで送ります（「{name}」）。")
        return None

    def _close_sheet_keeping_text(self, d):
        """
        文を入れたあと、入力のシートが開いていたら戻る1回で閉じ、チャット欄が見えるまで待つ。見えたら True。
        ⚠️ 2026-10-24 実機: 下の入力欄に文を入れると、フォーカスが入ってキーボードと入力のシートが開く（10/22 は開かなかった）。
           開いたままだとチャット欄が読めず（アイコンの位置が分からない）、押しても1回目はシートを閉じるだけ・2回目がふつうの
           タップになる（ミニプロフィールが開く）。戻る1回でシートもキーボードも閉じ、文は下の入力欄に残る。
        ⚠️ 戻るは1回だけ（シートが無いのに押すとルームから出る）
        """
        display = self._target_display
        deadline = time.monotonic() + self.MENTION_TEXT_WAIT
        pressed = False
        while True:
            try:
                xml = d.dump_hierarchy(compressed=True)
            except Exception:
                return False
            if find_by_id(xml, ROOM_SHEET_ID, display):
                if not pressed:
                    self._keyevent(d, ANDROID_KEYCODE_BACK)
                    pressed = True
            elif find_by_id(xml, CHAT_LIST_ID, display) and (
                    pressed or not room_input_focused(xml, display) or time.monotonic() >= deadline):
                # 入力欄にフォーカスがあるのにシートがまだ無いときは、これから開くかもしれないので少し待つ
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.3)

    def _close_if_left_room_input(self, d):
        """
        ダブルタップが1回ずつのタップとして届くと、ミニプロフィール（VoiceRoomPassportActivity）などが開く。ルームの入力欄が
        見えなければ、開いたもの（シートでも、画面いっぱいのページでも）を戻るで閉じる。⚠️ 見えていれば押さない（ルームから出る）
        """
        try:
            if not find_by_id(d.dump_hierarchy(compressed=True), ROOM_INPUT_ID, self._target_display):
                self._keyevent(d, ANDROID_KEYCODE_BACK)
                time.sleep(0.8)
        except Exception:
            pass

    def _clear_mention_draft(self, d):
        """入れた文とメンションを捨てる（入力欄を空にして、シートを閉じる）。⚠️ 送るボタンは押さない"""
        try:
            d(resourceIdMatches=rf".*:id/{ROOM_INPUT_ID}$").set_text("", timeout=self.FOCUSED_FIELD_WAIT)
        except Exception:
            pass
        time.sleep(0.4)
        try:
            if find_by_id(d.dump_hierarchy(compressed=True), ROOM_SHEET_ID, self._target_display):
                self._keyevent(d, ANDROID_KEYCODE_BACK)
                time.sleep(0.8)
        except Exception:
            pass

    DOUBLE_TAP_GAP = 0.05
    MENTION_TEXT_WAIT = 2.0          # 下の入力欄に入れた文が、画面の読み取りに出るまで待つ上限（秒）
    MENTION_ADDED_WAIT = 3.0         # ダブルタップのあと、シートが開いてメンションが付くまで待つ上限（秒）

    def _wait_for_input(self, d, ok, timeout):
        """入力欄の文字（空白・改行は除いて比べる）が ok を満たすまで、少しずつ読み直して待つ。満たしたら True"""
        deadline = time.monotonic() + timeout
        while True:
            time.sleep(0.3)
            if ok(self._normalize_for_compare(self._current_input_text(d))):
                return True
            if time.monotonic() >= deadline:
                return False

    def _update_agent_account(self, d):
        """
        今の画面がどのアカウント（本体・複製）かを見分ける。画面が変わったときと、1分ごとだけ dumpsys を読む（毎周回は読まない）
        ⚠️ MuMu の「アプリ複製」はパッケージ名が同じなので、ActivityRecord の「u10」で見分ける（parse_app_windows）
        """
        now = time.time()
        if self._target_display is None or (self._target_display == self._agent_account_display
                                            and now - self._agent_account_checked_at < self.AGENT_ACCOUNT_RECHECK_SECONDS):
            return
        self._agent_account_display = self._target_display
        self._agent_account_checked_at = now
        try:
            result = d.shell("dumpsys activity activities")
            windows = parse_app_windows(getattr(result, "output", result) or "", self._monitor_target_package())
        except Exception:
            return
        user = next((w["user"] for w in windows if w["display"] == str(self._target_display)), None)
        if user is not None:
            self.agent_account_user = user

    def _reset_agent_bridge(self):
        if self._agent_bridge is not None:
            self._agent_bridge.reset()

    # --- 手入力送信 ---
    # 送信待ちに積める上限。連打などで無限にたまらないようにする
    MAX_MANUAL_QUEUE = 20
    # 「自分が手入力で送った文」として覚えておく件数。
    # ⚠️ 送信待ちの上限と同じにしておくこと。長文を分けて20件まとめて送ったとき、
    # 先に送った分が記録から溢れると、自分の発言に自動返信してしまう
    MAX_RECENT_MANUAL_TEXTS = MAX_MANUAL_QUEUE

    def enqueue_manual_texts(self, texts):
        """
        手入力した複数の文を、まとめて送信待ちに積む。1通ずつ順番に送られる。
        戻り値: (受け付けた件数, 画面に出す文言)

        ⚠️ ここからエミュレータへ直接送ってはいけない。UIスレッドを止めてしまううえ、
        監視ループの操作と競合する。積むだけにして、送るのは監視スレッドに任せる。

        ⚠️ 全部入らないなら1件も積まない。長文を分けたものが途中まで送られると、
        文章が切れた状態で相手に届く。それは長さ制限を避けるためにこの機能を
        作った目的そのものを壊す。
        """
        cleaned = [t.strip() for t in (texts or [])]
        cleaned = [t for t in cleaned if t]
        if not cleaned:
            return 0, "送る文字が入力されていません。"
        if not (self.is_running and self.is_alive()):
            return 0, "監視中ではないため送信できません。先に「▶ 開始」で監視を始めてください。"

        with self._manual_lock:
            room = self.MAX_MANUAL_QUEUE - len(self._manual_queue)
            if len(cleaned) > room:
                if len(cleaned) == 1:
                    return 0, (f"送信待ちが{self.MAX_MANUAL_QUEUE}件たまっています。"
                               "送り終わるまで少し待ってください。")
                return 0, (f"{len(cleaned)}件をまとめて入れる余裕がありません（残り{room}件）。"
                           "途中まで送ると文章が切れてしまうため、1件も積みませんでした。")
            self._manual_queue.extend(cleaned)
            waiting = len(self._manual_queue)

        if len(cleaned) > 1:
            return len(cleaned), f"{len(cleaned)}件を順番に送ります（送信待ち{waiting}件）。"
        if waiting > 1:
            return 1, f"送信待ちに追加しました（順番待ち{waiting}件）。"
        return 1, "送信待ちに追加しました。"

    def enqueue_agent_text(self, text, mention=None):
        """
        AI の文を1件、送信待ちに積む（段階5b）。戻り値: (受け付けたか, 理由)。
        mention はメンションする相手のアカウント名（送るときに、その人のアイコンをダブルタップする）。
        ⚠️ 送るのは手入力と同じく監視スレッドだけ。送った文は自分の発言として覚える（自分に自動返信しない）
        """
        text = (text or "").strip()
        if not text:
            return False, "送る文がありません。"
        if not (self.is_running and self.is_alive()):
            return False, "監視中ではないため送信できません。"
        with self._manual_lock:
            if len(self._manual_queue) >= self.MAX_MANUAL_QUEUE:
                return False, "送信待ちが一杯です。"
            item = AgentChatText(text)
            item.mention = (mention or "").strip() or None
            self._manual_queue.append(item)
        return True, ""

    def discard_agent_texts(self):
        """送信待ちから AI の文だけを捨てる（緊急停止）。捨てた件数を返す"""
        with self._manual_lock:
            # 取り出して送っている途中の AI の文も、送信待ちに戻さずに捨てるための印（_drain_manual_sends）
            self._agent_discards += 1
            before = len(self._manual_queue)
            self._manual_queue = [t for t in self._manual_queue if not isinstance(t, AgentChatText)]
            return before - len(self._manual_queue)

    def enqueue_manual_text(self, text):
        """手入力した1件を送信待ちに積む。戻り値: (受け付けたか, 画面に出す文言)"""
        count, message = self.enqueue_manual_texts([text])
        return bool(count), message

    def has_manual_pending(self):
        """送信待ちの手入力があるか（監視ループが毎周回これで様子を見る）"""
        with self._manual_lock:
            return bool(self._manual_queue)

    def _is_own_manual_text(self, chat_line):
        """
        画面のこの行が、自分が手入力で送った文かどうか。

        ⚠️ これが無いと、手入力した文に検知ワードが含まれていた場合に
        自分の発言へ自動返信してしまう（自分相手に延々と返し続ける）。
        既存の「返信ワードを含む行は対象外」という考え方を、手入力にも広げたもの。
        """
        with self._manual_lock:
            recent = list(self._recent_manual_texts) + list(self._recent_reply_texts)
        return any(text and text in chat_line for text in recent)

    def was_sent_exactly(self, chat_line):
        """
        画面のこの行の本文が、このアプリが最近送った文（手入力・自動返信・AI）とまったく同じか。
        自分のアカウント名を覚えるときに使う。⚠️「含む」では数えない（他の人の「こんにちは！よろしく」を自分と取り違える）
        """
        line = (chat_line or "").strip()
        with self._manual_lock:
            recent = list(self._recent_manual_texts) + list(self._recent_reply_texts)
        return bool(line) and any(line == (text or "").strip() for text in recent)

    # 自動返信で送った文（{名前} を差し込んだもの）を覚えておく件数
    MAX_RECENT_REPLY_TEXTS = 20

    def _remember_own_text(self, text):
        """
        自動返信で実際に送った文も、自分の発言として覚える。
        ⚠️ 返信ワードに {名前} があると送る文が毎回変わり、「返信ワードを含む行は自分の発言」の見分けが効かない。
           送った文そのものを覚えておけば、それを含む行に自動返信し返さずに済む
        ⚠️ 手入力の記録(_recent_manual_texts)とは別に持つ。同じ箱に入れると、手入力の分を押し出してしまう
           （手入力は送信待ちの上限と同じ件数を覚える約束。tests/test_regression_manual_memory.py）
        """
        if not text:
            return
        with self._manual_lock:
            self._recent_reply_texts.append(text)
            while len(self._recent_reply_texts) > self.MAX_RECENT_REPLY_TEXTS:
                self._recent_reply_texts.pop(0)

    # --- エミュレータ接続 ---
    # MuMu の「フレームレートを動的に調整」を確かめたか（監視・タスクを始めるたびに False に戻す）
    _frame_limit_checked = False

    def _prepare_mumu(self, launch_app=True):
        """
        設定に応じてMuMu本体と対象アプリを起動し、接続すべき 'host:port' を返す。
        MuMuを使っていない環境では何もせずNoneを返す（従来の探索に任せる）。
        launch_app=False なら、起動するのはMuMu本体だけ（アプリは起動しない）。
        """
        if not self.mumu.is_available():
            return None

        # 番号は決め打ちしない。保存値が無ければ resolve_index が自動検出する
        index = self.db.get_setting("mumu_instance_index", "") or None
        package = (self.db.get_setting("mumu_target_package", "") or "").strip() if launch_app else ""
        auto_launch = self.db.get_setting("mumu_auto_launch", "0") == "1"

        if auto_launch:
            success, message = self.mumu.launch(index=index, package=package)
            if success:
                self.log(f"✅ MuMu: {message}")
            else:
                # 起動に失敗しても、既に動いている可能性があるので接続は試す
                self.log(f"⚠️ MuMu: {message}")

        info = self.mumu.get_info(index)
        if not self.mumu.is_android_ready(info):
            # MuMuは見つかっているのにAndroidが動いていない状態。
            # ここで黙ると、この後「エミュレータが見つかりません」という
            # 的外れなメッセージだけが出て、原因にたどり着けない。
            if info:
                state = info.get("player_state") or "Android未起動"
                self.log(f"⚠️ MuMu（インスタンス {info.get('index', '?')}）はまだ使える状態ではありません（{state}）。")
                if not auto_launch:
                    self.log("💡 設定タブの「📱 エミュレータ(MuMu)」で自動起動をONにするか、"
                             "MuMuの端末を起動してから開始してください。")
            else:
                self.log("⚠️ MuMuのインスタンスが見つかりません。"
                         "MuMuを一度手動で起動して、端末が作成されているか確認してください。")
            return None
        address = self.mumu.get_adb_address(info)
        if address:
            self.log(f"📱 MuMuが示すadbの接続先: {address}")
        # MuMu の窓が後ろにあると遅くなる設定なら知らせる（監視・タスクを始めるときに1回。つなぎ直しのたびには出さない）
        if not self._frame_limit_checked:
            self._frame_limit_checked = True
            self._warn_background_frame_limit()
        return address

    def _connect_to_emulator(self):
        self.log("🔄 エミュレータの検出を試みています...")

        # ① MuMuに直接聞くのが最も確実。
        #    ポート決め打ちはインスタンスごとに変わるため当てにならない。
        mumu_address = None
        try:
            mumu_address = self._prepare_mumu()
        except Exception as e:
            self.log(f"⚠️ MuMuの準備中にエラーが発生しました: {e}")

        candidates = []
        if mumu_address:
            candidates.append(mumu_address)
        # ② 従来の決め打ちポート（他のエミュレータや古いMuMu向けの保険）
        candidates += ["127.0.0.1:7555", "127.0.0.1:16384", "127.0.0.1:5555"]

        for address in candidates:
            try:
                adb.connect(address, timeout=3.0)
            except Exception:
                continue

        device_list = adb.device_list()
        if not device_list:
            raise Exception(
                "接続可能なエミュレータが見つかりません。\n"
                "MuMuが起動しているか確認してください。"
                "（設定タブの「エミュレータ(MuMu)」で自動起動を有効にできます）"
            )

        # MuMuから得た接続先が一覧にあるならそれを使う。
        # ⚠️ MuMuが返すのはLAN側のアドレス(例 192.168.1.7:16416)で、
        # adbが実際に持っているのは 127.0.0.1:7555 のような別のものであることがある。
        # 「取得した接続先」と「実際に繋いだ先」が食い違うと原因追跡がしづらいので、
        # 使えなかった場合はその旨をはっきり残す。
        serials = [dev.serial for dev in device_list]
        if mumu_address and mumu_address in serials:
            target_serial = mumu_address
        else:
            target_serial = serials[0]
            if mumu_address:
                self.log(f"ℹ️ {mumu_address} はadbに登録されていないため、{target_serial} を使います。"
                         f"（adbが把握している端末: {', '.join(serials)}）")
        d = u2.connect(target_serial)

        try:
            d.settings['waitForIdleTimeout'] = 0
        except Exception:
            pass
        try:
            d.settings['wait_timeout'] = 0.0
        except Exception:
            pass
        try:
            d.set_fastinput_ime(True)
        except Exception:
            pass

        self.log(f"🔌 エミュレータ ({target_serial}) に接続しました。")
        return d

    def _calculate_y_bounds(self, d, screen_y1, screen_y2):
        """
        画面上でドラッグした監視範囲(PCの絶対座標)を、Android内部の座標に変換する。

        エミュレータのウインドウ位置・サイズを基準にしている。これは意図した仕様で、
        「画面で見えている場所をそのまま指定する」ための作りなので、
        ウインドウ依存を無くそうとしないこと。
        ウインドウを動かしたりサイズを変えたりした場合は、範囲を選び直せばよい。
        """
        emu_window = None
        for w in gw.getAllWindows():
            if w.title and any(k in w.title.lower() for k in ["bluestacks", "ldplayer", "noxplayer", "mumu", "android device"]):
                emu_window = w
                self.log(f"🪟 ウインドウ検出: {w.title}")
                break

        if not emu_window:
            self.log("⚠️ エミュレータのウインドウが見つかりません。画面全体の絶対座標で監視します。")
            emu_top, emu_height = 0, pyautogui.size()[1]
        else:
            emu_top, emu_height = emu_window.top, emu_window.height

        # 最小化中のウインドウは高さが0や負になることがあり、そのまま割り算するとエラーになる
        if emu_height <= 0:
            self.log("⚠️ エミュレータのウインドウサイズを取得できませんでした（最小化されている可能性があります）。")
            self.log("💡 エミュレータを画面に表示した状態でもう一度開始してください。画面全体の座標で代用します。")
            emu_top, emu_height = 0, max(1, pyautogui.size()[1])

        _, w_height = d.window_size()
        if not w_height or w_height <= 0:
            raise Exception("エミュレータの画面サイズを取得できませんでした。")
        y_min = max(0, int(((screen_y1 - emu_top) / emu_height) * w_height) - 150)
        y_max = min(w_height, int(((screen_y2 - emu_top) / emu_height) * w_height) + 150)

        self.log(f"🤖 Android内部の監視範囲確定: Y軸 {y_min}px 〜 {y_max}px")
        return y_min, y_max, w_height

    def _auto_chat_bounds(self, d):
        """
        範囲を選ばずに開始したときの、最初の監視範囲。音声ルームのチャット欄(rvMessages)の上下を返す。
        見つからなければ画面全体を返す（監視ループは、チャット欄が見つかるまで何も検知せずに待つ）。
        戻り値: (上, 下, 画面の高さ)
        """
        _, w_height = d.window_size()
        if not w_height or w_height <= 0:
            raise Exception("エミュレータの画面サイズを取得できませんでした。")
        xml = d.dump_hierarchy(compressed=True)
        self._update_target_display(xml)
        box = find_chat_list_bounds(xml, self._target_display)
        self._auto_chat_found = bool(box)
        self._auto_chat_missing_message = None
        if box:
            self.log(f"💬 音声ルームのチャット欄を見つけました。この中を見ます（Y {box[1]}〜{box[3]}px。範囲の選択は要りません）。")
            return box[1], box[3], w_height
        self._auto_chat_missing_message = chat_missing_message(xml, self._target_display)
        self.log(self._auto_chat_missing_message)
        return 0, w_height, w_height

    def _warn_background_frame_limit(self):
        """
        MuMu の「フレームレートを動的に調整」が ON なら、開始のときに1回知らせる（読むだけ。設定は変えない）。
        ⚠️ ON だと、MuMu の窓が後ろにあるあいだ（メインモニターで別の作業をしているときなど）、MuMu の中の画面の刻みが
           1秒5回などに落ち、アプリの動きも同じだけ遅くなる。入力のシートが開くのが遅れ、返信が遅れたり送れなかったりした
           （2026-12-10 実測: dumpsys display の mActiveRenderFrameRate=5.0。押してから文字が入るまで 2〜3秒 → 9〜16秒）
        """
        mumu = getattr(self, "mumu", None)
        if mumu is None or self.db is None:
            return
        try:
            if not mumu.is_available():
                return
            low = mumu.background_frame_limit(self.db.get_setting("mumu_instance_index", "") or None)
        except Exception:
            return
        if low is None:
            return
        self.log(f"💡 MuMu の「フレームレートを動的に調整」が ON です。MuMu の窓が後ろにあるあいだ（メインモニターで別の作業を"
                 f"しているときなど）は、MuMu の中の画面が1秒{low}回まで遅くなり、返信が遅れたり送れなかったりします。"
                 "MuMu の設定でこれを OFF にすると、後ろにあってもふだんの速さで動きます。")

    def _log_active_keywords(self):
        """
        いま実際に使われる検知ワードを開始時に並べる。

        セットが有効でもペアが☐無効だと監視対象から外れるため、
        「有効にしたつもりのワードが動いていない」ことに気付けない。
        検知が起きないときの原因が真っ先にここだと分かるよう、開始時に必ず出す。
        """
        # 自分でOFFにしている場合と、設定し忘れている場合を混同させない。
        # どちらも「有効キーワード0件」になるが、直す場所が全く違うため。
        if self.db and self.db.get_setting(KEYWORD_AUTO_REPLY_SETTING, "1") != "1":
            self.log("⏸️ キーワード自動返信はOFFです。検知しても自動では送りません。")
            self.log("💡 画面の読み取りと手入力送信は、このまま使えます。")
            return

        keywords = self.db.get_active_keywords() if self.db else {}
        if not keywords:
            self.log("⚠️ 有効な検知ワードが1つもありません。このままでは何も反応しません。")
            self.log("💡 キーワードタブで、使いたいペアをダブルクリックして☑にしてください。")
            return

        targets = self.db.get_active_keyword_targets() if self.db else {}
        self.log(f"🔑 有効な検知ワード（{len(keywords)}件）:")
        for trigger in keywords:
            target = targets.get(trigger, KEYWORD_TARGET_ANY)
            if target in KEYWORD_EVENT_TARGETS:
                self.log(f" ・{trigger}（お知らせの種類で反応）")
            elif target != KEYWORD_TARGET_ANY:
                self.log(f" ・「{trigger}」（{KEYWORD_TARGET_LABELS[target]}）")
            else:
                self.log(f" ・「{trigger}」")

    def _warn_if_target_app_not_foreground(self, d):
        """
        監視対象のアプリが前面に出ているか確かめ、出ていなければ警告する。

        MuMuのホーム画面のままだと、アイコン名（GRAVITY / 設定 / ギャラリー…）ばかりを
        読み取り続けて検知ワードには永久に一致しない。ログを見ても
        「動いてはいるが何も起きない」という分かりにくい状態になるため、
        開始時にはっきり知らせる。
        """
        target = (self.db.get_setting("mumu_target_package", "") or "").strip() if self.db else ""
        try:
            current = (d.app_current() or {}).get("package", "")
        except Exception:
            self._foreground_package = ""
            return      # 取得できない環境では黙って通す

        # 裏のランチャー等を読み飛ばすために、前面アプリを覚えておく
        self._foreground_package = current or ""
        if not current:
            return
        if target and current == target:
            return

        if not target:
            self.log(f"ℹ️ 現在エミュレータで開いているアプリ: {current}")
            self.log("💡 設定タブの「📱 エミュレータ(MuMu)」で監視対象アプリを選んでおくと、"
                     "違うアプリを見ているときに警告できます。")
            return

        name = (self.db.get_setting("mumu_target_name", "") or target) if self.db else target
        self.log(f"⚠️ 監視対象の「{name}」が前面にありません（今開いているのは {current}）。")
        self.log("💡 このままでは検知ワードに一致しません。対象アプリを開いてから開始するか、"
                 "設定タブの「📱 エミュレータ(MuMu)」で自動起動をONにしてください。")

    def _perform_initial_scan(self, d, y_min, y_max):
        self.log("🔍 [テスト] 監視範囲内から読み取れる文字を調べています...")
        try:
            xml_dump = d.dump_hierarchy(compressed=True)
            # 監視ループより先に、対象アプリがどの画面に出ているかを確定させる。
            # ここで決めておかないと、この最初の一覧に別画面の
            # ランチャーのアイコン名が混ざって「何を見ているか」が分からなくなる。
            self._update_target_display(xml_dump)
            chat_texts, _, _, _ = self._extract_chat_texts(xml_dump, y_min, y_max)

            dumped_texts = []
            for t, _ in chat_texts:
                if t.strip() and t not in dumped_texts:
                    dumped_texts.append(t)

            if dumped_texts:
                self.log("📋 監視範囲内で以下の文字を認識しました（最初の15件）:")
                for t in dumped_texts[:15]:
                    self.log(f" - {t}")
                self._diagnose_keyword_mismatch(dumped_texts)
            else:
                self.log("⚠️ 監視範囲内から文字を全く読み取れませんでした。範囲がずれているか、画像化されています。")
        except Exception as e:
            self.log(f"⚠️ 文字スキャン中にエラーまたはタイムアウト: {e}")
            self.log("💡 アプリの構造が複雑すぎるか、読み取りがブロックされています。")

    # 返信済みとして覚えておくメッセージの件数。
    # 長時間動かすと際限なく増えるため上限を設ける。古い行は画面から流れて消えるので、
    # ある程度で忘れても二重送信にはつながらない。
    MAX_REPLIED_LOGS = 300

    def _remember_replied(self, replied_logs, text):
        """返信済みの行を記録する（古いものから捨てて上限を保つ）"""
        replied_logs[text] = time.time()
        while len(replied_logs) > self.MAX_REPLIED_LOGS:
            try:
                del replied_logs[next(iter(replied_logs))]
            except (StopIteration, KeyError):
                break

    # 同じ行へ再挑戦するまでにあける秒数（前回失敗した行だけ待たせる）
    RETRY_SAME_LOG_SECONDS = 15

    def _select_pending_replies(self, matched_elements, replied_logs, reply_message,
                                last_log, last_time):
        """
        検知ワードに一致した行のうち、これから返信すべきものを古い順に返す。

        ⚠️ 一番下(最新)の1件だけを見てはいけない。
        短時間に複数人が参加すると一致する行が同時に何件も並ぶが、最新の1件へ
        返信して「返信済み」にした後も、次の周回で選ばれるのは同じ最新行なので、
        上に居る人には順番が回らずログにも何も出ないまま流れて消えていた。

        15秒待たせるのは「直前に試して失敗した行」だけにする。
        全体を待たせると、1件の失敗で後続の人への返信まで止まってしまう。

        ⚠️ この選び方は監視ループから切り出してある。以前はループの中に
        直接書かれていたため、検証しようとするとテスト側へ同じ判定を書き写す
        しかなく、実装を変えてもテストが通り続けてしまう状態だった。
        """
        pending = [
            item for item in sorted(matched_elements, key=lambda x: x[1])
            if item[0] not in replied_logs
            and reply_message not in item[0]
            and not self._is_own_manual_text(item[0])
        ]
        now = time.time()
        return [
            item for item in pending
            if item[0] != last_log or (now - last_time) > self.RETRY_SAME_LOG_SECONDS
        ]

    def _forget_replied_off_screen(self, replied_logs, chat_texts, extra_visible=()):
        """
        画面から消えたメッセージは「返信済み」の記録から外す。

        ⚠️ 「画面に残っている間だけ覚える」のが肝。
        ずっと覚えていると、同じ人が入り直しても文面が同じために二度と返信できない。
        逆にまったく覚えないと、画面に残り続ける行へ延々と返信してしまう。
        「見えている間は送らない／流れて消えたら忘れる」なら両方を満たせる。

        画面を1件も読めなかった周回では何も忘れない。読み取りが一瞬失敗しただけで
        記録が消えると、まだ画面にある行へ返信し直してしまうため。
        """
        if not chat_texts:
            return
        # extra_visible: チャット欄の行の目印（chat_row_key）。対象を選んだペアは、範囲の文字ではなくこれで覚えている
        visible = {text for text, _ in chat_texts} | set(extra_visible)
        for logged in [t for t in replied_logs if t not in visible]:
            del replied_logs[logged]

    # 検知ワードの「惜しい間違い」とみなす共通部分の最低文字数。
    # 短すぎると「が」「は」だけで反応してしまい、助言として役に立たない。
    MIN_NEAR_MISS_LENGTH = 4

    def _diagnose_keyword_mismatch(self, screen_texts):
        """
        検知ワードが画面のどの文字とも一致しないとき、惜しい候補を示して直し方を伝える。

        「が音声ルームに参加しました」に対して「がルームに参加しました」のように、
        間に語が挟まっているだけで部分一致しない、という間違いは気付きにくい。
        画面には答えが出ているので、共通部分を計算してそのまま提案する。
        """
        keywords = list(self.db.get_active_keywords().keys()) if self.db else []
        # お知らせの種類で反応するペア（［参加したとき］など）は、文字で比べない
        targets = self.db.get_active_keyword_targets() if self.db else {}
        keywords = [k for k in keywords if targets.get(k, KEYWORD_TARGET_ANY) not in KEYWORD_EVENT_TARGETS]
        if not keywords or not screen_texts:
            return

        matched = [k for k in keywords if any(k in t for t in screen_texts)]
        if matched:
            return      # 一致しているワードがあるなら助言は不要

        for keyword in keywords:
            best_text, best_common = "", ""
            for text in screen_texts:
                match = difflib.SequenceMatcher(None, keyword, text).find_longest_match(
                    0, len(keyword), 0, len(text)
                )
                common = keyword[match.a:match.a + match.size]
                if len(common) > len(best_common):
                    best_text, best_common = text, common

            if len(best_common) < self.MIN_NEAR_MISS_LENGTH:
                continue

            self.log(f"⚠️ 検知ワード「{keyword}」は、今の画面のどの文字とも一致しません。")
            self.log(f"💡 画面には似た文字があります:「{best_text[:40]}」")
            if best_common != keyword:
                self.log(f"💡 検知ワードを「{best_common}」に変えると一致します"
                         "（キーワードタブで書き換えて「➕ 追加 / 更新」）。")

    def _get_auto_ok_keywords(self):
        """自動で閉じてよいダイアログの目印を返す"""
        raw = self.db.get_setting("auto_ok_keywords", DEFAULT_AUTO_OK_KEYWORDS) if self.db else ""
        return [k.strip() for k in (raw or DEFAULT_AUTO_OK_KEYWORDS).split(",") if k.strip()]

    # ダイアログとみなす入れ物の、画面に対する最大の面積比。
    # 本物のダイアログは画面の一部にとどまる。目印とボタンをくくる入れ物が
    # 画面まるごとなら、それは「同じダイアログの中」ではなく単に同じ画面にあるだけ。
    AUTO_OK_MAX_DIALOG_AREA_RATIO = 0.6

    def _element_label(self, el):
        """ElementTreeの要素の表示文字（text と content-desc）"""
        return ((el.get("text") or "") + (el.get("content-desc") or "")).strip()

    def _element_bounds(self, el):
        """bounds属性 "[l,t][r,b]" を (l, t, r, b) にする。読めなければNone"""
        m = RE_BOUNDS_VALUE.match(el.get("bounds") or "")
        return tuple(map(int, m.groups())) if m else None

    def _find_dialog_ok_button(self, xml_dump, keywords):
        """
        目印とOKボタンが「同じダイアログの中」にある場合だけ、押す座標を返す。
        戻り値: (目印, ボタンのラベル, (x, y)) / 該当なしならNone

        ⚠️ 目印が画面のどこかにあるだけで押してはいけない。
        監視しているのはチャット画面であり、抽選機などが「当選者は…」という
        文章を本文として流す。本文と、画面のどこかにあるボタンを結び付けて押すと、
        ダイアログでも何でもないものを押してしまう。
        目印とボタンが同じ入れ物（ダイアログ）に入っていることまで確かめる。

        判定には木構造が要る。正規表現でノードを平らに集めると親子関係が失われ、
        「同じダイアログか」は原理的に判定できない。
        """
        # 目印がダンプのどこにも無いなら、木に組み立てるまでもない。
        # この関数は監視ループ（毎秒3回ほど）から呼ばれるので、
        # 何も起きていない平常時にXMLを解析し直さないようにする。
        # XMLはエスケープされているため、生の形と両方で見る。
        if not any(k in xml_dump or html.escape(k) in xml_dump for k in keywords):
            return None

        try:
            root = ET.fromstring(xml_dump)
        except Exception:
            return None      # 画面ダンプが読めないときは押さない（安全側）

        # 画面の大きさは、ダンプの最上位ノード（＝各ウィンドウ）の一番大きいものから求める。
        # d.window_size()に頼ると、取得に失敗した時に大きさの判定ごと消えてしまい、
        # 「画面まるごと＝ダイアログではない」の歯止めが効かなくなる。
        screen_area = 0
        for window in root:
            box = self._element_bounds(window)
            if box:
                left, top, right, bottom = box
                screen_area = max(screen_area, max(0, right - left) * max(0, bottom - top))
        if not screen_area:
            return None      # 大きさが分からなければ判定できない（安全側）

        parents = {child: parent for parent in root.iter() for child in parent}

        def ancestors(el):
            """自分自身から根までを、近い順に並べて返す"""
            chain = [el]
            while el in parents:
                el = parents[el]
                chain.append(el)
            return chain

        target = self._monitor_target_package()
        display = getattr(self, "_target_display", None)
        markers, buttons = [], []
        for el in root.iter("node"):
            if target and el.get("package") != target:
                continue      # 対象アプリ以外（ランチャー等）は最初から相手にしない
            if display is not None and el.get("display-id") not in (display, None):
                continue      # 別のディスプレイに出ている同名アプリは触らない
            label = self._element_label(el)
            if not label:
                continue
            matched = next((k for k in keywords if k in label), None)
            if matched:
                markers.append((matched, el))
            if el.get("clickable") == "true" and label in AUTO_OK_BUTTON_LABELS:
                buttons.append((label, el))

        if not markers or not buttons:
            return None

        for matched_keyword, marker_el in markers:
            marker_chain = set(ancestors(marker_el))
            for label, button_el in buttons:
                # 目印とボタンを最初にくくる入れ物 ＝ 最も近い共通の親
                container = next((a for a in ancestors(button_el) if a in marker_chain), None)
                if container is None:
                    continue
                box = self._element_bounds(container)
                if not box:
                    continue
                left, top, right, bottom = box
                area = max(0, right - left) * max(0, bottom - top)
                if area > screen_area * self.AUTO_OK_MAX_DIALOG_AREA_RATIO:
                    continue      # 入れ物が画面まるごと ＝ ダイアログではない
                b_box = self._element_bounds(button_el)
                if not b_box:
                    continue
                bl, bt, br, bb = b_box
                return matched_keyword, label, ((bl + br) / 2, (bt + bb) / 2)

        return None

    def _auto_dismiss_dialog(self, d, all_nodes, xml_dump):
        """
        目印を含むダイアログが出ていたら、OKボタンを押して閉じる。
        戻り値: 押したらTrue（呼び出し側は画面を取り直すこと）

        ⚠️ 「OK」ボタンを見つけたら押す、という作りにしてはいけない。
        購入確認・規約同意・権限許可など、押してはいけないダイアログにもOKはあり、
        誤爆すると取り返しがつかない。目印（既定では「当選者」「選ばれました」）が
        そのボタンと同じダイアログの中にあることまで確かめてから押す。
        """
        if not self.db or self.db.get_setting("auto_ok_enabled", "0") != "1":
            return False

        # 連打防止。押した直後は画面が切り替わる途中のことがある
        now = time.time()
        if now - getattr(self, "_last_auto_ok_time", 0) < AUTO_OK_MIN_INTERVAL_SECONDS:
            return False

        keywords = self._get_auto_ok_keywords()
        if not keywords:
            return False

        found = self._find_dialog_ok_button(xml_dump, keywords)
        if not found:
            return False
        matched_keyword, label, (cx, cy) = found

        # ⚠️ 渡すのは絞り込む前の all_nodes。
        # 対象アプリだけに絞ったノードを渡すと、_blocking_overlay_at が見るのは
        # 「対象アプリ以外の押せる部品」なので該当が1件も無く、判定が素通りになる。
        blocker = self._blocking_overlay_at(all_nodes, cx, cy)
        if blocker:
            self.log(f"🛑 ダイアログの「{label}」({int(cx)},{int(cy)})に別アプリの「{blocker}」が"
                     "重なっています。タップを中止しました。")
            return False
        if not self._tap(d, cx, cy):
            return False      # 押せていないので「閉じた」と扱わない
        self._last_auto_ok_time = now
        self.log(f"✅ 「{matched_keyword}」のダイアログを検出し、"
                 f"「{label}」({int(cx)},{int(cy)})を押して閉じました。")
        self._check_after_action(d, f"ダイアログの「{label}」(目印「{matched_keyword}」)")
        return True

    def _is_background_noise_node(self, node):
        """
        監視対象アプリ以外の部品かどうか。

        ⚠️ 画面ダンプには、前面のアプリだけでなく
        　・MuMuのランチャー(app.lawnchair) … 常に裏にいて、ダンプの先頭に来る
        　・ステータスバー(com.android.systemui) … 時計・電池・通知
        　・uiautomator2の入力補助IME
        も一緒に入ってくる。特にランチャーはアイコン名を10件以上ばらまくため、
        除外しないと「読み取れた文字」がランチャーで埋まり、
        肝心のチャットが見えず「対象アプリを見ていない」ように誤解させる。
        """
        p_match = self.re_package.search(node)
        if not p_match:
            return False
        package = p_match.group(1)
        if package.startswith(UIAUTOMATOR_IME_PACKAGE):
            return True
        if package in BACKGROUND_NOISE_PACKAGES:
            return True
        # 監視対象が分かっている場合は、それ以外をすべて裏の部品とみなす。
        # 設定で選んだアプリを最優先にする（開始時に前面だったアプリは、
        # ホーム画面から始めた場合などに対象と食い違うため当てにできない）。
        target = self._monitor_target_package()
        return bool(target) and package != target

    # 前面アプリを見張る間隔（秒）。毎周回だと通信が増えるため間引く。
    FOREGROUND_CHECK_INTERVAL_SECONDS = 10

    def _watch_foreground_change(self, d):
        """
        対象アプリが前面から外れたら知らせ、戻ったら知らせる。

        外れている間は画面を読めないので、検知も送信も何も起きない。
        黙っていると「動いているのに反応しない」という一番分かりにくい状態になる。
        """
        target = self._monitor_target_package()
        if not target:
            return
        now = time.time()
        if now - getattr(self, "_last_foreground_check", 0) < self.FOREGROUND_CHECK_INTERVAL_SECONDS:
            return
        self._last_foreground_check = now

        # 複数画面があるため、前面判定ではなく「どこかの画面に出ているか」で見る
        shown, other = self._target_still_shown(d)

        was_away = getattr(self, "_foreground_away", False)
        if not shown and not was_away:
            self._foreground_away = True
            self.log(f"⚠️ 監視対象のアプリが表示から消えました（今は {other or '不明'}）。"
                     "この間は検知も送信も行われません。")
            # 自動起動をONにしている場合は「対象アプリを開いてよい」と了解済みなので、
            # そのまま戻す。OFFなら知らせるだけにとどめる。
            if self.db is not None and self.db.get_setting("mumu_auto_launch", "0") == "1":
                self._restore_target_app_if_left(d)
                if self._target_still_shown(d)[0]:
                    self._foreground_away = False
            else:
                self.log("💡 設定タブの「📱 エミュレータ(MuMu)」で自動起動をONにしておくと、"
                         "消えたときに自動で戻します。")
        elif shown and was_away:
            self._foreground_away = False
            self.log("✅ 監視対象のアプリが表示に戻りました。監視を再開します。")

    def _current_package(self, d):
        """今前面に出ているアプリのパッケージ名（取得できなければ空文字）"""
        try:
            return (d.app_current() or {}).get("package", "") or ""
        except Exception:
            return ""

    def _target_still_shown(self, d):
        """
        対象アプリが今もどこかのディスプレイに出ているかを調べる。
        戻り値: (出ているか, 参考として見えた別アプリ名)

        ⚠️ app_current() だけで判断してはいけない。
        あれは「入力フォーカスを持つ画面のアプリ」を返すため、MuMuのように
        画面が複数あると、対象アプリが自分の画面に正しく出ていても
        「別のアプリになった」と誤判定する。実測では、GRAVITYがディスプレイ2に
        正常に出ているのにホーム画面(ディスプレイ0)の名前が返り、
        そのたびにアプリを開き直していた。
        ディスプレイごとの最前面を見て、どこかに居れば正常とみなす。
        """
        target = self._monitor_target_package()
        if not target:
            return True, ""
        try:
            out = d.shell("dumpsys activity activities | grep topResumedActivity").output
        except Exception:
            return True, ""      # 確認できないときは騒がない（安全側）
        # ⚠️ 出力が「画面ごとの最前面」の形をしているか必ず確かめる。
        # grepが使えない等でエラー文字列が返ると「対象が消えた」と誤判定し、
        # 自動起動がONだとアプリを開き直して音声ルームから抜けてしまう。
        # 判断できない時は「居る」として扱う（余計なことをしない）。
        packages = re.findall(r"u0 ([\w.]+)/", out or "")
        if not packages:
            return True, ""
        others = [p for p in packages if p != target]
        return (target in packages), (others[-1] if others else "")

    def _check_after_action(self, d, description):
        """
        画面を操作した直後に、対象アプリが表示から消えていないか確認して記録する。

        「いつの間にか別のアプリが開いている／ホームに戻っている」という症状は、
        どの操作が引き金かが分からないと直しようがない。
        操作ごとに確認して、原因になった操作を名指しで残す。
        """
        target = self._monitor_target_package()
        if not target:
            return
        shown, other = self._target_still_shown(d)
        if not shown:
            self.log(f"🔀 【{description}】の直後に対象アプリが表示から消えました"
                     f"（今見えているのは {other or '不明'} / 対象は {target}）")

    # --- ルームの画面でないあいだは止めて、ルームに戻してから再開する（2026-11-12 本人「他の画面を検知したときに自動スクロールと
    #     キーボード入力を停止して元の音声ルームに戻ってから停止を解除してまた動くようにしたい」。plan_room_return の注意書き） ---
    ROOM_CHECK_SECONDS = 3.0            # 画面の積み重なりを読む間隔（送る直前には必ず読む）
    ROOM_CHECK_HIDDEN_SECONDS = 1.0     # チャット欄が見えないあいだに読む間隔
    ROOM_RETURN_AFTER_SECONDS = 3.0     # ルームでない画面がこれだけ続いたら戻す（開いた直後・人が押した直後に、すぐ閉じない）
    ROOM_RETURN_MAX_TRIES = 5           # 同じ画面で続けて戻せなかったら、画面が変わるまでやめる（戻るが効かない画面で押し続けない）
    # 押したあと同じ画面のままなら、押し直すのはこれだけ待ってから。⚠️ MuMu が重いと、戻るを押してから画面が閉じるまで時間がかかる。
    # 閉じきる前に2回目を押すと、2回目はミニプロフィールが閉じた後のルームに届き、ルームから出てしまう（小さくしたルームの丸も同じ:
    # ルームが開ききる前に2回目を押すと、開いたルームの同じ位置（席など）を押してしまう）
    ROOM_RETRY_SECONDS = 5.0
    # 止めているあいだ（ルームの画面でない・チャット欄が見つからない）、「まだ止めている」と書く間隔（秒）
    PAUSE_REMIND_SECONDS = 600.0

    def _reset_room_return(self):
        self._room_checked_at = None
        self._room_state = (ROOM_UNKNOWN, None, "")
        self._room_away = False         # ルームの画面でない（自動スクロールも入力もしない）
        self._room_away_since = None
        self._room_paused = False       # 止めたとログに出したか（再開したときに出すため）
        self._room_paused_at = None     # 止めた時刻（再開したときに、止めていた長さを出す）
        self._room_reminded_at = None   # 「まだ止めている」を最後に出した時刻（PAUSE_REMIND_SECONDS ごと）
        self._room_return_key = None
        self._room_return_tries = 0
        self._room_last_press = None     # (押した時刻, 押したときの前面の画面)

    def _room_logic_applies(self):
        """GRAVITY を監視しているときだけ（ほかのアプリには音声ルームが無いので、止めると何もできなくなる）"""
        return self._target_display is not None and self._monitor_target_package() == GRAVITY_PACKAGE

    def _room_history(self, d):
        """対象のディスプレイに積まれた画面（上から）。読めなければ []（そのときは止めない）"""
        try:
            result = d.shell(DUMPSYS_HISTORY_COMMAND)
            return parse_display_history(getattr(result, "output", result) or "", self._target_display)
        except Exception:
            return []

    def _update_room_state(self, d, xml_dump, interval):
        """interval 秒ごと（前の結果が無ければ今すぐ）、ルームの画面かを読み直して self._room_away を決める"""
        now = time.monotonic()
        if self._room_checked_at is not None and now - self._room_checked_at < interval:
            return
        self._room_checked_at = now
        history = self._room_history(d)
        action, where = plan_room_return(history, xml_dump, self._target_display, self._monitor_target_package())
        self._room_state = (action, where, history[0] if history else "")
        self._room_away = action in ROOM_AWAY_ACTIONS
        if not self._room_away:
            self._room_away_since = None
            self._room_return_key, self._room_return_tries = None, 0
            self._room_last_press = None
        elif self._room_away_since is None:
            self._room_away_since = now

    def _room_gate(self, d, xml_dump):
        """
        監視の1周ごとに呼ぶ。ルームの画面でないあいだ True（呼び出し側は、自動スクロールも入力もせずに次の周回へ進む）。
        止めた・再開したことはログに1回ずつ出し、ルームへ戻す操作（_return_to_room_if_away）もここでする
        """
        if not self._room_logic_applies():
            return False
        # チャット欄が見えないあいだは早めに読む。見えていたのに見えなくなったら、すぐ読む
        # （画面が変わった。「チャット欄が見つかりません」より先に、止めた理由を出す）
        hidden = find_chat_list_bounds(xml_dump, self._target_display) is None
        if not hidden:
            interval = self.ROOM_CHECK_SECONDS
        elif self._room_state[0] == ROOM_OK:
            interval = 0.0
        else:
            interval = self.ROOM_CHECK_HIDDEN_SECONDS
        self._update_room_state(d, xml_dump, interval)
        action, _, top = self._room_state
        if not self._room_away:
            if self._room_paused:
                self._room_paused = False
                paused = f"（{format_span(time.monotonic() - self._room_paused_at)}止めていました）" \
                    if self._room_paused_at is not None else ""
                self.log(f"▶️ 音声ルームの画面に戻ったので、自動スクロールと入力を再開します{paused}。")
                self._agent_note("▶️ 音声ルームの画面に戻ったので、また読み始めます。")
            return False
        where = {ROOM_SHEET: "ルームの上にシートが開いている", ROOM_BUBBLE: "ルームを小さくしている"}.get(
            action, f"{top.rsplit('.', 1)[-1] or '別の画面'}が開いている")
        now = time.monotonic()
        if self._room_paused and self._room_paused_at is not None \
                and now - self._room_reminded_at >= self.PAUSE_REMIND_SECONDS:
            # ⚠️ 止めた・再開したの2行だけだと、長く止めているあいだ、ログを見ても止まっていることに気づけない
            #    （2026-12-14 は「止めます」から「再開します」まで8時間半。2026-12-15 本人「自動スクロールされない時のログとか」）
            self._room_reminded_at = now
            self.log(f"⏸️ まだ音声ルームの画面ではない（{where}）ので、自動スクロールと入力を止めています"
                     f"（{format_span(now - self._room_paused_at)}）。")
        if not self._room_paused:
            self._room_paused = True
            self._room_paused_at = self._room_reminded_at = now
            package = self._monitor_target_package()
            if (action == ROOM_LOST and top and top.partition("/")[0] != package and self._last_swipe_at is not None
                    and time.monotonic() - self._last_swipe_at <= self.SCROLL_BLAME_SECONDS):
                # なぞったあとの確かめ（_check_after_action）は3秒に1回で、見つける前にここで止めるので、ここで名指しする
                # （「いつの間にか設定アプリ/ホーム画面」の犯人を残す。2026-11-14 見直し: 出なくなっていた）
                self.log(f"🔀 【スクロール】の直後に対象アプリが表示から消えました"
                         f"（今見えているのは {top.partition('/')[0]} / 対象は {package}）")
            if self._room_auto_return_enabled() and action != ROOM_LOST:
                then = "音声ルームの画面に戻してから再開します。"
            elif action == ROOM_LOST:
                then = "音声ルームの画面になったら再開します。"
            else:
                then = "エミュレータの自動スクロールが OFF なので、ルームには戻しません。MuMuでルームに戻すと再開します。"
            self.log(f"⏸️ 音声ルームの画面ではない（{where}）ので、自動スクロールと入力を止めます。{then}")
            self._agent_note(f"⏸️ 音声ルームの画面ではない（{where}）ので、チャットを読むのも送るのも止めています。")
        # ルームに戻ったときの画面は「前からあった」にする（出ている間の発言に今さら反応しない）
        self._reset_agent_bridge()
        if self._return_to_room_if_away(d):
            self._room_checked_at = None        # 押した結果は、次の周回ですぐ読み直す
            time.sleep(0.8)
        return True

    def _room_input_allowed(self, d):
        """
        入力（返信・手入力・AIの文）の直前に、今もルームの画面かを確かめる（3秒ごとの見張りの間に画面が変わっていることがある）。
        ルームの画面でなければ False（送らない。手入力・AIの文は送信待ちに残す）。積み重なりが読めなければ止めない
        """
        if not self._room_logic_applies():
            return True
        if self._room_away:
            return False            # この周回で、もうルームの外と分かっている（次の周回で止めて戻す）
        history = self._room_history(d)
        if not history or is_voice_room_screen(history[0]):
            return True
        self.log(f"⏸️ 音声ルームの画面ではない（{history[0].rsplit('.', 1)[-1]}）ので、今は入力しません。")
        self._room_away, self._room_checked_at = True, None     # 次の周回で止めて、ルームに戻す
        return False

    def _room_auto_return_enabled(self):
        return self.db is None or self.db.get_setting("emulator_auto_scroll", "1") == "1"

    def _return_to_room_if_away(self, d):
        """
        ルームの画面でないあいだ、音声ルームの画面（チャット欄が見えている）へ戻す。何か押したら True。
        エミュレータの自動スクロールが ON のときだけ（本人「自動スクロールが発動している場合」。OFF にすれば、人が他の画面を見ていても戻さない）。
        ミニプロフィールなど、ルームの上に重なった GRAVITY の画面・シートは戻るで閉じ、小さくしたルームは画面の右の丸を押す。
        ⚠️ チャットの入力のシートは閉じない（打っている途中かもしれない）。戻り方が分からない画面（ルームに入っていない）では何もしない
        ⚠️ 押す直前に読み直す。読んでから押すまでの間にシートが閉じていると、ルームの画面で戻るを押してしまう（ルームから出る）
        """
        action, _, top = self._room_state
        if not self._room_auto_return_enabled() or action not in (ROOM_BACK, ROOM_SHEET, ROOM_BUBBLE):
            return False
        key = (action, top)
        if key != self._room_return_key:
            # 画面が変わった（1枚閉じて次の画面になった・別の画面を開いた）。戻せなかった回数は数え直す
            self._room_return_key, self._room_return_tries = key, 0
        now = time.monotonic()
        if self._room_away_since is None or now - self._room_away_since < self.ROOM_RETURN_AFTER_SECONDS:
            return False
        if self._room_last_press is not None:
            pressed_at, pressed_top = self._room_last_press
            if top == pressed_top and now - pressed_at < self.ROOM_RETRY_SECONDS:
                return False            # 前に押したのが、まだ効いていないかもしれない
        if self._room_return_tries >= self.ROOM_RETURN_MAX_TRIES:
            if self._room_return_tries == self.ROOM_RETURN_MAX_TRIES:
                self._room_return_tries += 1
                self.log(f"⚠️ 音声ルームの画面に戻せませんでした（{self.ROOM_RETURN_MAX_TRIES}回試しました）。"
                         "MuMuの画面でルームに戻してください。戻すと再開します。")
            return False

        try:
            fresh = d.dump_hierarchy(compressed=True)
        except Exception:
            return False
        history = self._room_history(d)
        again, where = plan_room_return(history, fresh, self._target_display, self._monitor_target_package())
        if (again, history[0] if history else "") != key:
            return False
        self._room_return_tries += 1
        self._room_last_press = (now, top)
        if action == ROOM_BUBBLE:
            self.log("🔼 音声ルームが小さくなっていたので、画面の右の丸を押してルームに戻ります。")
            return self._tap(d, *where)
        if action == ROOM_SHEET:
            self.log("↩️ 音声ルームの上に開いたシートを、戻るで閉じます。")
        else:
            self.log(f"↩️ 音声ルームの上に開いた画面（{top.rsplit('.', 1)[-1]}）を、戻るで閉じます。")
        return self._keyevent(d, ANDROID_KEYCODE_BACK)

    def _restore_target_app_if_left(self, d):
        """
        返信のあとで対象アプリが前面から外れていたら、開き直して戻す。
        （BACKの押しすぎなどで背面に落ちた場合の保険）
        """
        target = self._monitor_target_package()
        if not target:
            return
        # ⚠️ app_current() だけで判断しないこと。複数画面では対象アプリが
        # 自分の画面に正しく出ていても別アプリ名が返り、そのたびに
        # app_start() で音声ルームを開き直してしまう（実測で多発した）。
        shown, other = self._target_still_shown(d)
        if shown:
            return

        self.log(f"⚠️ 送信後に対象アプリが表示から消えました（今は {other or '不明'}）。開き直します。")
        try:
            d.app_start(target)
            time.sleep(1.5)
            back_shown, back_other = self._target_still_shown(d)
            if back_shown:
                self.log("✅ 対象アプリに戻りました。")
            else:
                self.log(f"⚠️ 対象アプリに戻せませんでした（今は {back_other or '不明'}）。")
        except Exception as e:
            self.log(f"⚠️ 対象アプリを開き直せませんでした: {str(e).splitlines()[0][:100]}")

    # ------------------------------------------------------------------
    # ディスプレイの扱い
    # MuMuは複数の画面を同時に動かすため、「どの画面を操作するか」を
    # 明示しないと、対象アプリではなくホーム画面を触ってしまう。
    # ------------------------------------------------------------------

    def _update_target_display(self, xml_dump):
        """
        画面ダンプから、対象アプリが表示されているディスプレイ番号を割り出して覚える。
        見つからなければ前回の値を保つ（アプリが一瞬消えても操作先を見失わないため）。

        ⚠️ 「最初に見つかった1件」で決めてはいけない。
        アプリが2つの画面にまたがって残っていることがあり、
        中身がほとんど無い残留ウィンドウの方を選ぶと、そちらへ入力を送ってしまう。
        部品の数が一番多い画面＝実際に描画されている画面を選ぶ。
        """
        target = self._monitor_target_package()
        if not target:
            return None

        counts = {}
        for node in self.re_node.findall(xml_dump):
            p_match = self.re_package.search(node)
            if not (p_match and p_match.group(1) == target):
                continue
            d_match = RE_DISPLAY_ID.search(node)
            if d_match:
                counts[d_match.group(1)] = counts.get(d_match.group(1), 0) + 1

        if not counts:
            return self._target_display

        found = max(counts, key=counts.get)
        if found != self._target_display:
            previous = self._target_display
            self._target_display = found
            others = {k: v for k, v in counts.items() if k != found}
            extra = f"（他の画面にも残っています: {others}）" if others else ""
            if previous is None:
                self.log(f"🖥️ 対象アプリはディスプレイ {found} に表示されています"
                         f"（部品{counts[found]}個）。操作はこの画面へ送ります。{extra}")
            else:
                self.log(f"🖥️ 対象アプリの表示先がディスプレイ {previous} → {found} "
                         f"に変わりました。{extra}")
        return found

    def _same_display_nodes(self, xml_dump):
        """対象アプリと同じディスプレイのノードだけを返す（番号不明なら全件）"""
        display = getattr(self, "_target_display", None)
        nodes = self.re_node.findall(xml_dump)
        if display is None:
            return nodes
        # display-idが無いノード（古いAndroid）は単一画面とみなして残す
        return [n for n in nodes if self._node_display(n) in (display, None)]

    def _node_display(self, node):
        m = RE_DISPLAY_ID.search(node)
        return m.group(1) if m else None

    def _input_command(self, *args):
        """`input -d <番号> ...` の形にする。番号が分からなければ既定の画面へ送る"""
        display = getattr(self, "_target_display", None)
        prefix = f"input -d {display} " if display is not None else "input "
        return prefix + " ".join(str(a) for a in args)

    # inputコマンドが失敗したことを示す文字列。
    # ⚠️ 終了コードは当てにならない。実測では存在しないディスプレイ番号を
    # 指定しても `input -d 99 tap 1 1` は終了コード0を返し、何も起きないまま
    # 成功したように見える。出力の中身で判断するしかない。
    INPUT_ERROR_HINTS = ("error", "exception", "not found", "usage:", "denied", "failed")

    def _run_input(self, d, *args, log_failure=True):
        """
        `input` を対象アプリのディスプレイへ送り、失敗らしき出力があれば知らせる。
        log_failure=False なら知らせず、理由を self._last_input_error に残す（呼んだ側がまとめて書くとき。自動スクロール）
        """
        command = self._input_command(*args)
        self._last_input_error = ""
        try:
            result = d.shell(command)
        except Exception as e:
            self._last_input_error = (str(e).splitlines() or [type(e).__name__])[0][:100]
            if log_failure:
                self.log(f"⚠️ 画面操作を送れませんでした（{args[0]}）: {self._last_input_error}")
            return False
        output = (getattr(result, "output", result) or "")
        if isinstance(output, str) and any(h in output.lower() for h in self.INPUT_ERROR_HINTS):
            self._last_input_error = output.strip()[:120]
            if log_failure:
                self.log(f"⚠️ 画面操作が失敗した可能性があります: {command} → {self._last_input_error}")
            return False
        return True

    def _tap(self, d, x, y):
        """対象アプリのディスプレイをタップする"""
        return self._run_input(d, "tap", int(x), int(y))

    def _swipe(self, d, x1, y1, x2, y2, duration_ms=200, log_failure=True):
        """対象アプリのディスプレイをなぞる"""
        return self._run_input(d, "swipe", int(x1), int(y1), int(x2), int(y2), int(duration_ms),
                               log_failure=log_failure)

    def _keyevent(self, d, keycode):
        """対象アプリのディスプレイへキーを送る"""
        return self._run_input(d, "keyevent", int(keycode))

    # 対象アプリ名を読み直す間隔（秒）。設定変更には十分速く追従しつつ、
    # 画面1枚あたり100回以上のDB読み出しを避けるための短時間キャッシュ。
    TARGET_PACKAGE_CACHE_SECONDS = 1.0

    def _monitor_target_package(self):
        """
        監視対象アプリのパッケージ名（設定 > 開始時に前面だったアプリ）

        ⚠️ ここを毎回DBから読んではいけない。
        _is_background_noise_node が画面のノード1つごとにこれを呼ぶため、
        素直に実装すると画面1枚の読み取りで100回以上SQLiteへ接続することになる。
        実測では _extract_chat_texts 1回が477msかかり（うち4.75秒/10回がDB接続）、
        毎秒3回動く監視ループがCPUを占有していた。
        設定変更には1秒以内に追従できればよいので、短時間だけ覚えておく。
        """
        now = time.time()
        cache = getattr(self, "_target_package_cache", None)
        if cache and (now - cache[1]) < self.TARGET_PACKAGE_CACHE_SECONDS:
            return cache[0]

        value = ""
        if self.db is not None:
            value = (self.db.get_setting("mumu_target_package", "") or "").strip()
        if not value:
            value = getattr(self, "_foreground_package", "") or ""
        self._target_package_cache = (value, now)
        return value

    def _extract_chat_texts(self, xml_dump, y_min, y_max, x_range=None):
        # x_range=(左, 右) を渡すと左右でも絞る（範囲を選ばずに開始したとき、チャット欄の枠の左右。
        # 上下だけだと、同じ高さにある右の席の番号や「ゲスト（N人）」まで拾う）。範囲を選んだときは上下だけ（今まで通り）
        # ⚠️ まず「対象アプリと同じディスプレイ」だけに絞る。
        # MuMuは複数画面を同時に動かし、ダンプには全部が入ってくる。
        # どれも同じ大きさなので座標が偶然重なり、絞らないと
        # 別画面のランチャーの部品を対象アプリの部品と取り違える。
        nodes = self._same_display_nodes(xml_dump)
        chat_texts = []
        out_of_bounds_texts = []

        # 監視対象アプリ以外（ランチャー・ステータスバー・IME）を除く。
        app_nodes = [n for n in nodes if not self._is_background_noise_node(n)]

        # 文字を読むぶんには、万一すべて除外されてしまった場合に限り
        # 全ノードで読み直す（前面アプリの判定を誤って検知が死ぬのを避けるため）。
        # ⚠️ ただしタップには絶対にこの緩い方を使わないこと。
        # ランチャーだけが映っている画面では全ノードがノイズ判定になり、
        # ここで全ノードに戻すと「設定」アイコンなどを押す対象として復活してしまう。
        # 押し間違えるより、何もしない方が安全。
        scan_nodes = app_nodes if app_nodes else nodes

        for node in scan_nodes:
            text_match = self.re_text.search(node)
            desc_match = self.re_desc.search(node)
            bounds_match = self.re_bounds.search(node)

            t = ""
            if text_match and text_match.group(1).strip():
                t = text_match.group(1)
            elif desc_match and desc_match.group(1).strip():
                t = desc_match.group(1)

            # XMLダンプ内では & < > などが &amp; &lt; &gt; にエスケープされている。
            # 元の文字に戻さないと、これらを含む検知ワードが永久に一致しない。
            if t:
                t = html.unescape(t)

            if t and bounds_match:
                left, top, right, bottom = map(int, bounds_match.groups())

                if (right - left) < 10 or (bottom - top) < 10:
                    continue
                if left < 0 or right < 0:
                    continue

                center_y = (top + bottom) / 2
                in_x = x_range is None or x_range[0] <= (left + right) / 2 <= x_range[1]
                if y_min <= center_y <= y_max and in_x:
                    chat_texts.append((t, center_y))
                else:
                    out_of_bounds_texts.append(t)
        # ⚠️ 返すのは厳密に絞り込んだ方(app_nodes)。scan_nodes は使わない。
        # 呼び出し側はこれをタップ対象の候補にするため、
        # 「全部除外されたら全ノードに戻す」緩和をここに持ち込むと、
        # ランチャーだけの画面で「設定」アイコン等を押してしまう。
        # 4つ目は絞り込む前の全ノード。ランチャー等が重なっていないかを
        # 座標で確かめるために必要（_blocking_overlay_at 参照）。
        return chat_texts, out_of_bounds_texts, app_nodes, nodes

    # 入力欄とみなす最低幅（画面幅に対する割合）。
    # ⚠️ これが無いと、アイコン（幅100px前後）と入力欄（画面の大半を占める）を区別できず、
    # 「設定」「ギャラリー」などのアイコンをタップして別のアプリを開いてしまう。
    MIN_INPUT_WIDTH_RATIO = 0.3

    def _blocking_overlay_at(self, all_nodes, x, y):
        """
        指定した座標に、対象アプリ以外の押せる部品が重なっていないか調べる。
        重なっていればそのラベルを返す（タップしてはいけない座標）。

        ⚠️ 呼び出し側は、対象アプリと同じディスプレイのノードだけを渡すこと。
        MuMuは画面を4枚（mumuscreen000〜003）同時に動かしており、
        画面ダンプには全ディスプレイのウィンドウが1つの木にまとめて入る。
        どれも720x1280なので座標が偶然重なり、別ディスプレイのランチャーの
        設定アイコン[146,1158][253,1260]がGRAVITYの入力欄(中心173,1209)と
        必ず重なって見える。ディスプレイで絞らずにここへ渡すと、
        正常時でも永久にタップできなくなる。
        """
        for node in all_nodes:
            if not self._is_background_noise_node(node):
                continue
            if not self.re_clickable.search(node):
                continue
            b_match = self.re_bounds.search(node)
            if not b_match:
                continue
            left, top, right, bottom = map(int, b_match.groups())
            if left <= x <= right and top <= y <= bottom:
                return self._node_label(node) or "(名前なし)"
        return ""

    def _find_and_tap_input(self, d, nodes, half_y, all_nodes=None):
        target_x, target_y = None, None
        # 重なり判定には、絞り込む前の全ノードが要る（ランチャー等も見るため）
        all_nodes = all_nodes if all_nodes is not None else nodes

        # ⚠️ 監視対象アプリ以外の部品は絶対に触らない。
        # 画面ダンプにはMuMuのランチャーやステータスバーも含まれており、
        # 除外しないとランチャーの「設定」アイコンなどをタップして
        # 関係のないアプリを勝手に開いてしまう。
        nodes = [n for n in nodes if not self._is_background_noise_node(n)]

        try:
            screen_width = d.window_size()[0] or 0
        except Exception:
            screen_width = 0
        min_width = screen_width * self.MIN_INPUT_WIDTH_RATIO

        # GRAVITYの音声ルームの入力欄は、部品の名前(etText)で直接探す（2026-10-15）。
        # ⚠️ 下の「下半分で『メッセージ』などの文字を含むもの」は、チャット欄の発言も拾う。チャット欄の部品は
        #    入力欄より先に並ぶので、下の方に「メッセージください」のような発言があると、入力欄ではなくその発言を押していた
        for node in nodes:
            r_match = self.re_resource.search(node)
            b_match = self.re_bounds.search(node)
            if r_match and b_match and r_match.group(1).endswith(f":id/{ROOM_INPUT_ID}"):
                left, top, right, bottom = map(int, b_match.groups())
                target_x, target_y = (left + right) / 2, (top + bottom) / 2
                self.log(f"👆 音声ルームの入力欄({ROOM_INPUT_ID})をタップしました。")
                break

        if not target_x and self._room_logic_applies():
            # GRAVITY の音声ルームでは、入力欄(etText)だけを押す先にする。
            # ⚠️ 下の探し方（下半分の「メッセージ」などを含む部品・押せる横長の枠）は、チャット欄の名前の行に当たる
            #    （チャット欄は画面の下半分まで伸びている）。押すとプロフィールが開いていた（2026-12-10 21:11・21:35 の記録。
            #    本人「メインモニターで他の作業をしながら同時に」）。読んだ画面が古い（画面が変わる途中だった）ことがあるので、
            #    少し待って読み直し、それでも無ければ何も押さない
            found = self._wait_room_input(d)
            if found is None:
                self.log(f"⚠️ 音声ルームの入力欄({ROOM_INPUT_ID})が見つからないので、何も押しませんでした（送っていません）。")
                return False
            (left, top, right, bottom), all_nodes = found
            target_x, target_y = (left + right) / 2, (top + bottom) / 2
            self.log(f"👆 音声ルームの入力欄({ROOM_INPUT_ID})をタップしました（読み直して見つけました）。")

        for node in ([] if target_x else nodes):
            t_match = self.re_text.search(node)
            d_match = self.re_desc.search(node)
            b_match = self.re_bounds.search(node)
            if b_match:
                left, top, right, bottom = map(int, b_match.groups())
                if bottom > half_y:
                    t_val = (t_match.group(1) if t_match else "") + (d_match.group(1) if d_match else "")
                    if any(ph in t_val for ph in ["メッセージ", "チャット", "入力", "タップ", "Tap", "一緒に", "コメント", "話そう", "発言"]):
                        target_x, target_y = (left + right) / 2, (top + bottom) / 2
                        self.log(f"👆 画面下部の入力ボタン(「{html.unescape(t_val)[:10]}」)をタップしました。")
                        break

        if not target_x:
            for node in nodes:
                c_match = self.re_class.search(node)
                b_match = self.re_bounds.search(node)
                if c_match and "EditText" in c_match.group(1) and b_match:
                    left, top, right, bottom = map(int, b_match.groups())
                    if bottom > half_y:
                        target_x, target_y = (left + right) / 2, (top + bottom) / 2
                        self.log("👆 画面下部のテキスト入力欄(EditText)をタップしました。")
                        break

        if not target_x:
            # 最後の手段。ここが一番誤爆しやすいので、横に長い要素だけに絞る。
            # 入力欄は画面の大半を占めるのに対し、アイコンやボタンは小さい。
            for node in nodes:
                c_match = self.re_class.search(node)
                cl_match = self.re_clickable.search(node)
                b_match = self.re_bounds.search(node)
                if c_match and "TextView" in c_match.group(1) and cl_match and b_match:
                    left, top, right, bottom = map(int, b_match.groups())
                    if bottom > half_y and (right - left) >= min_width:
                        target_x, target_y = (left + right) / 2, (top + bottom) / 2
                        label = self._node_label(node)
                        self.log(f"👆 画面下部のクリック可能な枠(「{label[:10]}」幅{right - left})をタップしました。")
                        break

        if target_x and target_y:
            blocker = self._blocking_overlay_at(all_nodes, target_x, target_y)
            if blocker:
                self.log(f"🛑 入力欄({int(target_x)},{int(target_y)})に別アプリの「{blocker}」が重なっています。"
                         "押すと関係のないアプリが開くため、タップを中止しました。")
                self.log("💡 対象アプリが実際に画面に表示されているか確認してください"
                         "（前面と報告されていても、ホーム画面が表示されたままのことがあります）。")
                return False
            if not self._tap(d, target_x, target_y):
                # 送れなかったのに成功と答えると、この後の入力が宙に浮く
                return False
            self._check_after_action(d, f"入力欄をタップ({int(target_x)},{int(target_y)})")
            return True

        self.log("⚠️ 入力欄が見つかりませんでした。誤って別のものをタップしないよう、何もしません。")
        return False

    # GRAVITY の音声ルームで、入力欄(etText)が見つかるまで画面を読み直して待つ上限（秒）。2026-12-10
    ROOM_INPUT_WAIT = 2.0

    def _wait_room_input(self, d):
        """
        画面を読み直して、ルームの入力欄(etText)の枠を探す。見つかれば (枠, 読み直した画面の全ノード)、
        ROOM_INPUT_WAIT 秒待っても無ければ None。全ノードは、押す前に別アプリが重なっていないかを確かめるのに使う
        """
        deadline = time.monotonic() + self.ROOM_INPUT_WAIT
        while self.is_running:
            try:
                xml = d.dump_hierarchy(compressed=True)
                boxes = find_by_id(xml, ROOM_INPUT_ID, self._target_display)
            except Exception:
                boxes = []
            else:
                if boxes:
                    return boxes[0], self.re_node.findall(xml)
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.3)
        return None

    def _is_ime_node(self, node):
        """uiautomator2の入力補助バー(Switch IME / Send / Clear Text)の部品かどうか"""
        p_match = self.re_package.search(node)
        return bool(p_match and p_match.group(1).startswith(UIAUTOMATOR_IME_PACKAGE))

    def _node_label(self, node):
        """要素の表示文字（text と content-desc）を、XMLのエスケープを戻して返す"""
        t_match = self.re_text.search(node)
        d_match = self.re_desc.search(node)
        label = (t_match.group(1) if t_match else "") + (d_match.group(1) if d_match else "")
        return html.unescape(label).strip()

    @staticmethod
    def _normalize_for_compare(text):
        """
        「入力欄に入った文字」と「入れようとした文字」を見比べるための正規化。

        ⚠️ 改行と空白は消してから比べること。アプリ側の入力欄が1行用だと、
        入れた改行が勝手に捨てられたり空白に変わったりする。そのまま比べると
        「入らなかった」と誤判定し、直接入力でもう一度打ち込んで文字が二重になる。
        """
        return re.sub(r"\s+", "", text or "")

    def _input_text_matches(self, d, expected):
        """入力欄に expected の書き出しが入っているか（改行・空白の違いは無視する）"""
        head = self._normalize_for_compare(expected[:15])
        if not head:
            # 空白だけの文字列は比べようがない。入った扱いにして先へ進める
            return True
        return head in self._normalize_for_compare(self._current_input_text(d))

    def _current_input_text(self, d):
        """入力欄(EditText)に今入っている文字を返す。見つからない・空なら空文字。"""
        try:
            xml = d.dump_hierarchy(compressed=True)
        except Exception:
            return ""
        for node in self._same_display_nodes(xml):
            if self._is_ime_node(node):
                continue
            c_match = self.re_class.search(node)
            if not (c_match and "EditText" in c_match.group(1)):
                continue
            t_match = self.re_text.search(node)
            if t_match:
                return html.unescape(t_match.group(1))
        return ""

    def _fill_reply_text(self, d, reply_message):
        """
        返信ワードを入力欄に入れる。

        本命はクリップボード経由の貼り付け。日本語をIMEで1文字ずつ送るより速く、
        変換の途中状態が残らないため確実に狙った文字列が入る。
        ただし機種やアプリによっては貼り付けキーを受け付けないことがあるので、
        画面を見て入ったか確かめ、駄目なら従来どおりの直接入力に切り替える。
        """
        # 一度でも貼り付けが使えないと分かった端末では、以降は試さない。
        # Android 10以降はクリップボードへの書き込みが前面アプリ等に制限されており、
        # uiautomator2の常駐サービス(shell権限)からは SecurityException で必ず失敗する。
        # 毎回試すと1回あたり約1秒を捨てるうえ、長大な例外がログを埋めてしまう。
        if not self._clipboard_paste_available:
            return self._type_reply_text(d, reply_message)

        try:
            d.set_clipboard(reply_message, label="auto_reply")
            time.sleep(0.3)
            self._keyevent(d, ANDROID_KEYCODE_PASTE)
            time.sleep(0.6)
            # 長文は折り返しや省略が起きうるので、先頭部分が入っていれば成功とみなす
            if self._input_text_matches(d, reply_message):
                self.log("📋 返信ワードを貼り付けました。")
                return True
            self._clipboard_paste_available = False
            self.log("⚠️ 貼り付けが反映されなかったため、以降は直接入力で送信します。")
        except Exception as e:
            self._clipboard_paste_available = False
            reason = str(e)
            if "SecurityException" in reason:
                # 端末側の仕様による制限。原因が伝わる一行にまとめる
                reason = "Androidのセキュリティ制限でクリップボードに書き込めません"
            else:
                reason = reason.split("\n")[0][:120]
            self.log(f"ℹ️ このエミュレータでは貼り付けが使えません（{reason}）。以降は直接入力で送信します。")

        return self._type_reply_text(d, reply_message)

    def _set_focused_text(self, d, reply_message):
        """
        今選ばれている入力欄に、文字を直接入れる（部品の操作。文字入力の切り替えを使わないので速い）。入ったら True。
        改行もそのまま入る（d.send_keys が MuMu で結局使っていたのと同じやり方。2026-10-14 の記録）
        """
        try:
            d(focused=True).set_text(reply_message, timeout=self.FOCUSED_FIELD_WAIT)
        except Exception:
            return False
        time.sleep(0.2)
        return self._input_text_matches(d, reply_message)

    def _type_reply_text(self, d, reply_message):
        """
        直接入力する（貼り付けが使えない端末での本命の入力方法）。
        まず入力欄に直接入れ（速い）、入らなかったときだけ IME 経由（d.send_keys）にする。
        ⚠️ d.send_keys は MuMu では文字入力の切り替えを待ってやり直し、約9秒かかってから同じ直接入力に切り替わっていた
        """
        if self._set_focused_text(d, reply_message):
            self.log("⌨️ 入力欄に文字を入れました。")
            return True
        try:
            d.send_keys(reply_message)
            time.sleep(0.4)
            self.log("⌨️ キーボード経由で文字を入力しました。")
            return True
        except Exception as e:
            self.log(f"❌ 返信ワードを入力できませんでした: {str(e).split(chr(10))[0][:120]}")
            return False

    # 文字を入れてから「送る」（入力のシート）が出るまで待つ上限（秒）。2026-12-07
    SEND_BUTTON_WAIT = 3.0

    def _enter_to_send(self, d, reply_message):
        """
        「送る」が見つからないときの保険として、エンターキーで送る。送れたら True。
        ⚠️ エンターキーは「今選ばれている部品」を押す。入力欄でない部品（自分のアイコンなど）が選ばれていると、そこを押して
           別の画面を開く（2026-12-07 実機: エンターのあとにプロフィール CenterActivity が開き、文は送られていなかった）。
           入力欄が選ばれているときだけ押し、押したあとルームの画面でなくなっていたら、送れたことにはしない
        """
        try:
            xml = d.dump_hierarchy(compressed=True)
        except Exception:
            return False
        if not room_input_focused(xml, self._target_display):
            self.log("⚠️ 送信ボタンが見つからず、入力欄も選ばれていないので、エンターキーは押しませんでした（送っていません）。")
            return False
        self._keyevent(d, ANDROID_KEYCODE_ENTER)
        time.sleep(0.6)
        self._check_after_action(d, "エンターキー")
        try:
            after = d.dump_hierarchy(compressed=True)
        except Exception:
            return False
        if not find_by_id(after, ROOM_INPUT_ID, self._target_display):
            # 入れた文字が見えなくなっても、別の画面になっただけかもしれない（送れたとは言えない）
            self.log("⚠️ エンターキーのあと、ルームの入力欄が見えなくなりました（送れていないかもしれません）。")
            return False
        if self._input_text_matches(d, reply_message):
            return False
        self.log("↩️ 送信ボタンが見つからないため、エンターキーで送信しました。")
        return True

    def _tap_send_button(self, d, expected=None, wait=0.0):
        """
        アプリ側の「送る」ボタンを探してタップする。
        wait 秒まで、出るまで画面を読み直して待つ（入力のシートは、文字を入れてから少し遅れて開く。2026-12-07）。
        expected を渡すと、押す前に入力欄にその文が入っているかを確かめ、無ければ（下の欄に入れた文がシートの欄に
        引き継がれなかった。2026-10-24 の記録）今選ばれている欄に入れ直してから押す。入れ直しても入らなければ押さない

        ⚠️ 2つの引っかけがあるので注意すること。
        　1) uiautomator2の入力補助バーにも「Send」ボタンがあるので除外する
        　2) 入力欄の案内文が「メッセージを送信」なので、「送信」の部分一致だけで探すと
        　   送信ボタンのつもりで入力欄を押してしまう。まず完全一致で探す。
        """
        deadline = time.monotonic() + wait
        refilled = False
        dismissed = False
        while True:
            try:
                xml = d.dump_hierarchy(compressed=True)
            except Exception as e:
                self.log(f"⚠️ 送信ボタンを探せませんでした: {e}")
                return False
            hit = self._find_send_button(xml)
            if (not hit and wait > 0 and not dismissed
                    and self._auto_dismiss_dialog(d, self.re_node.findall(xml), xml)):
                # 待っているあいだに「当選者」などのダイアログが出て、入力のシートを隠していた（2026-12-08・09・10 の記録 3回。
                # 数秒後に監視の周回で閉じていたが、その返信は送れていなかった）。閉じてから、もう一度「送る」を待つ（1回だけ）
                dismissed = True
                deadline = max(deadline, time.monotonic() + wait)
                time.sleep(0.6)
                continue
            if hit and expected is not None and not self._input_text_matches(d, expected):
                if refilled:
                    self.log("⚠️ 入力欄に文が入っていないので、送信ボタンは押しませんでした。")
                    return False
                refilled = True
                self.log("✍️ 開いた入力欄に文が入っていなかったので、入れ直します。")
                self._set_focused_text(d, expected)
                continue
            if hit or time.monotonic() >= deadline:
                break
            time.sleep(0.3)
        return self._tap_found_send_button(d, xml, hit)

    def _find_send_button(self, xml):
        """画面の読み取りから「送る」ボタンを探す。(文言, 枠) か None"""

        exact_hit, partial_hit = None, None
        for node in self._same_display_nodes(xml):
            # 入力欄の探索と同じく、監視対象アプリ以外の部品には触らない
            if self._is_background_noise_node(node):
                continue
            b_match = self.re_bounds.search(node)
            if not b_match:
                continue
            c_match = self.re_class.search(node)
            if c_match and "EditText" in c_match.group(1):
                continue      # 入力欄そのものは送信ボタンではない

            label = self._node_label(node)
            if not label:
                continue
            bounds = tuple(map(int, b_match.groups()))

            if label in SEND_BUTTON_EXACT_LABELS:
                exact_hit = (label, bounds)
                break
            if (partial_hit is None
                    and any(k in label for k in SEND_BUTTON_PARTIAL_LABELS)
                    and not any(ng in label for ng in SEND_BUTTON_EXCLUDE_WORDS)):
                partial_hit = (label, bounds)
        return exact_hit or partial_hit

    def _tap_found_send_button(self, d, xml, hit):
        """見つけた「送る」を押す（見つからなければ、画面に何があったかを残して False）"""
        if not hit:
            # 見つからない理由を追えるよう、画面に何があったかを残す。
            # 「送信ボタンが無い」のか「別の名前だった」のかを切り分けるため。
            candidates = []
            for node in self._same_display_nodes(xml):
                if self._is_background_noise_node(node):
                    continue
                if not self.re_clickable.search(node):
                    continue
                label = self._node_label(node)
                if label:
                    candidates.append(label[:12])
            if candidates:
                self.log(f"🔎 送信ボタンが見つかりません。画面の押せる要素: {' / '.join(candidates[:10])}")
            else:
                self.log("🔎 送信ボタンが見つかりません。押せる要素が1つもありませんでした。")
            return False

        label, (left, top, right, bottom) = hit
        cx, cy = (left + right) / 2, (top + bottom) / 2
        blocker = self._blocking_overlay_at(self._same_display_nodes(xml), cx, cy)
        if blocker:
            self.log(f"🛑 送信ボタン({int(cx)},{int(cy)})に別アプリの「{blocker}」が重なっています。"
                     "タップを中止しました。")
            return False
        if not self._tap(d, cx, cy):
            return False
        self.log(f"👆 送信ボタン(「{label[:10]}」)をタップしました。")
        self._check_after_action(d, f"送信ボタン「{label[:10]}」をタップ")
        return True

    # 入力欄（今選ばれている部品）を直接さわるときに、部品が見つかるまで待つ秒数
    FOCUSED_FIELD_WAIT = 2.0

    def _clear_input(self, d):
        """
        入力欄を空にする。
        ⚠️ d.clear_text() を使わない。uiautomator2 は先に自分の文字入力（AdbKeyboard）へ切り替えようとするが、
           MuMu はその切り替えを止める（MuMuIMETrace: ime shell BLOCKED）。切り替えを5秒待ち、3回やり直した末に失敗するので、
           1回あたり約8秒を捨てていた（2026-10-16 本人「応答遅いの気になる」）。今選ばれている部品を直接空にする
        """
        try:
            d(focused=True).clear_text(timeout=self.FOCUSED_FIELD_WAIT)
            time.sleep(0.1)
        except Exception:
            pass

    def _send_reply(self, d, reply_message):
        """入力欄に返信ワードを入れて送信する（入力欄は呼び出し側でタップ済み）。メンション付きは _send_with_mention"""
        self._clear_input(d)

        if not self._fill_reply_text(d, reply_message):
            return False

        # ⚠️ GRAVITY は、文字を入れてから少し遅れて入力のシート（「送る」がある）を開く（ふだん約0.4秒。MuMu が重いと数秒）。
        #    以前は0.4秒後に1回だけ探していて、間に合わないとエンターキーに頼り、文が入ったまま送られずに止まっていた
        #    （2026-12-07 本人「キーワードの自動貼り付けが途中で止まる」。記録: 押してから文字が入るまで8秒かかった回など）。
        #    出るまで待ち、シートの欄に文が無ければ入れ直してから押す
        is_sent = self._tap_send_button(d, expected=reply_message, wait=self.SEND_BUTTON_WAIT)

        if not is_sent:
            # 送信ボタンが見当たらないレイアウト向けの保険。
            # 先にEnterを打たないのは、Enterで送信された直後だとボタンが消えてしまい
            # 「送信ボタンが無い＝失敗」と誤判定されるため。
            #
            # 成否は「入力欄が空か」ではなく「入れた文字が消えたか」で判断する。
            # このアプリは空のとき案内文「メッセージを送信」が入力欄の文字として出るため、
            # 空判定にすると送信できていても失敗扱いになってしまう。
            is_sent = self._enter_to_send(d, reply_message)

        if is_sent:
            self.log(f" ✉️ 「{reply_message}」を送信しました。")
        else:
            self.log(f"⚠️ 「{reply_message}」を送信できませんでした。入力欄に文字が残っている可能性があります。")

        time.sleep(1.0)
        self._close_keyboard_if_open(d)
        return is_sent

    def _is_keyboard_shown(self, d):
        """
        ソフトキーボードが表示されているかを調べる。
        判断できない場合はFalse（＝BACKを押さない）にして、安全側に倒す。
        """
        try:
            output = d.shell("dumpsys input_method").output
        except Exception:
            return False
        for line in output.splitlines():
            if "mInputShown" in line:
                return "mInputShown=true" in line.replace(" ", "")
        return False

    def _close_keyboard_if_open(self, d):
        """
        キーボードが出ているときだけBACKで閉じる。

        ⚠️ 無条件にBACKを押してはいけない。
        エンターキーで送信した直後はキーボードが既に閉じているため、
        そのBACKはアプリの「戻る」として働き、チャット画面がルートだと
        ホーム画面まで戻ってしまう（＝以後まったく送信できなくなる）。
        """
        if not self._is_keyboard_shown(d):
            self.log("🔽 キーボードは閉じています（BACKは押しません）。")
            return
        self._keyevent(d, ANDROID_KEYCODE_BACK)
        time.sleep(0.3)
        self.log("🔽 キーボードを閉じて待機状態に戻りました。")
        self._check_after_action(d, "BACKキー")

    def _scroll_down(self, d, y_min, y_max, silent=False, xml_dump=None):
        """
        チャット欄を下へなぞって最新を出す。なぞらなかったときは、理由を _note_scroll_skipped へ渡す
        （まとめて書く。2026-12-15 本人「自動スクロールされない時のログとか残すようにしてほしい」）
        """
        # エミュレータ自動スクロールがオフの場合は一切スクロールしない（定期分・送信直後分の両方）
        if self.db.get_setting("emulator_auto_scroll", "1") != "1":
            self._note_scroll_off()
            return
        self._scroll_off_noted = False

        center_x = self._window_width(d) // 2

        margin = (y_max - y_min) * 0.2
        start_y = int(y_max - margin)
        end_y = int(y_min + margin)

        if start_y <= end_y + 50:
            self._note_scroll_skipped(
                "short", f"チャット欄の高さが {int(y_max - y_min)}px しかなく、なぞる幅が無い"
                         "（キーボードやシートで狭くなっているかもしれません）")
            return
        if self._room_logic_applies():
            # ⚠️ なぞる直前に、いちばん上がルームの画面かを読み直す（周回の始めに読んだあとにミニプロフィールが開くと、
            #    その音量の目盛りの上をなぞってしまう。こまめになぞるほど当たりやすい。2026-11-14 見直し）
            history = self._room_history(d)
            if history and not is_voice_room_screen(history[0]):
                # ここでは書かない（次の周回の _room_gate が「⏸️ 音声ルームの画面ではない」と書く）
                self._room_away, self._room_checked_at = True, None     # 次の周回で止めて、ルームに戻す
                return
            # ⚠️ なぞり始めは、押せる部品の無い所にする。MuMu が重く、指を置いてから動かすまでが遅れると、
            #    なぞりが「置いて離すだけ」（タップ）として届き、なぞり始めの部品を押す（ミッションの札・アナウンスの画像
            #    など。とても速い（0.05秒）ほど起きやすい。2026-11-14 見直し）。空いた所が無ければ、この回はなぞらない
            if xml_dump is None:
                try:
                    xml_dump = d.dump_hierarchy(compressed=True)
                except Exception as e:
                    self._note_scroll_skipped("dump", f"なぞる前に画面を読み取れなかった: {str(e)[:80]}")
                    return
            start_x = scroll_start_x(xml_dump, self._target_display, start_y, self._window_width(d))
            if start_x is None:
                self._note_scroll_skipped(
                    "no_spot", f"なぞり始めの高さ（Y {start_y}px）の横一列が、押せる部品でふさがっている")
                return
            center_x = start_x
        if not silent:
            self.log("⏬ 画面をスクロールして最新を表示します...")
        try:
            # 送れなかったことは、ここではなくまとめて書く（0.5秒ごとになぞる設定で、1回ごとに書くと1分に120行になる）
            if not self._swipe(d, center_x, start_y, center_x, end_y,
                               duration_ms=int(round(self._scroll_swipe_seconds * 1000)), log_failure=False):
                self._note_scroll_skipped(
                    "swipe", f"なぞる操作を送れなかった: {self._last_input_error or '理由は分かりません'}")
                return
            self._last_swipe_at = time.monotonic()
        except Exception as e:
            # スクロールは補助的な操作なので、失敗しても監視自体は続行する。
            # 特にエミュレータで別アプリのウインドウが前面に出ていると
            # 「Injecting to another application requires INJECT_EVENTS permission」
            # (SecurityException) が出るが、これは一時的で監視の続行には支障がない。
            # 以前はこの例外がループのエラー処理まで伝播し、接続断と誤判定されて
            # 毎回フル再接続が走っていた。
            self._note_scroll_skipped("swipe", f"なぞる操作でエラーになった: {str(e)[:80]}")
            return
        self._note_scrolled()
        # 別アプリへ切り替わったかの確認は、silentでも行う。
        # このスクロールが一番回数の多い操作であり、ここを黙らせると
        # 「いつの間にか設定アプリ/ホーム画面」の犯人を名指しできなくなる。
        # ⚠️ 以前はなぞるたびに0.5秒待ってから確かめていた。なぞる間隔を短くできるようにしたので（2026-11-14）、
        #    確かめるのは3秒に1回だけにし、待たない（待つと、その周回だけなぞる間隔が延びる）。
        #    GRAVITY のときは、なぞった直後に別のアプリが前に出ると、次の周回の _room_gate が止めるときに
        #    「スクロールの直後」と名指しする（SCROLL_BLAME_SECONDS）
        now = time.monotonic()
        if self._scroll_checked_at is None or now - self._scroll_checked_at >= self.SCROLL_CHECK_SECONDS:
            self._scroll_checked_at = now
            self._check_after_action(d, "スクロール")

    # --- 自動スクロールをしなかったことを書く（2026-12-15 本人「自動スクロールされない時のログとか残すようにしてほしい」）
    # ⚠️ 1回ごとには書かない。本人の設定は0.5秒ごとで、なぞれない画面が続くと1分に120行になり、ほかのログが流れて読めなくなる。
    #    書くのは「しなかった最初の1回（理由つき）」「続くあいだ1分ごとのまとめ（回数と理由）」「なぞれるようになった1回」だけ
    SCROLL_REPORT_SECONDS = 60.0
    # 画面を1回読むのにこれ以上かかったら書く（読んでいるあいだは、なぞるのも返信もできない。MuMu が重いと長くなる）
    SLOW_READ_SECONDS = 2.0

    def _reset_scroll_report(self):
        self._scroll_off_noted = False          # 自動スクロールが OFF なことを書いたか（ON に戻ったら、また書けるようにする）
        self._scroll_streak = None              # なぞれない状態が続いている間: [始めた時刻, 回数, 書いたか]
        self._scroll_reported_at = None         # この係が最後に書いた時刻
        self._scroll_window = [0, 0, {}]        # 最後に書いてからの [なぞらなかった回数, なぞった回数, {理由の種類: [回数, 文]}]
        self._slow_read_reported_at = None

    def _note_scroll_off(self):
        if not self._scroll_off_noted:
            self._scroll_off_noted = True
            self.log("⏸️ エミュレータの自動スクロールが OFF なので、自動スクロールはしません（メインタブの「エミュレータを自動スクロール」で ON にできます）。")

    def _note_scroll_skipped(self, key, reason):
        """自動スクロールをしなかった（なぞらなかった）。key は理由の種類（まとめで数える）、reason は書く文"""
        now = time.monotonic()
        if self._scroll_streak is None:
            self._scroll_streak = [now, 0, False]
        self._scroll_streak[1] += 1
        window = self._scroll_window
        window[0] += 1
        window[2].setdefault(key, [0, reason])
        window[2][key][0] += 1
        window[2][key][1] = reason
        if self._scroll_reported_at is not None and now - self._scroll_reported_at < self.SCROLL_REPORT_SECONDS:
            return
        if window[0] == 1:
            self.log(f"⏸️ 自動スクロールをしませんでした。理由: {reason}。続くあいだは1分ごとにまとめて書きます。")
        else:
            self._log_scroll_summary(now)
        self._scroll_streak[2] = True
        self._scroll_reported_at = now
        self._scroll_window = [0, 0, {}]

    def _note_scrolled(self):
        """自動スクロールでなぞれた"""
        now = time.monotonic()
        self._scroll_window[1] += 1
        streak, self._scroll_streak = self._scroll_streak, None
        if streak and streak[2]:
            self.log(f"▶️ 自動スクロールを再開しました（止まっていた{format_span(max(1.0, now - streak[0]))}のあいだに"
                     f" {streak[1]}回なぞれませんでした）。")
            self._scroll_reported_at = now
            self._scroll_window = [0, 0, {}]
        elif self._scroll_window[0] and now - self._scroll_reported_at >= self.SCROLL_REPORT_SECONDS:
            # なぞれない回が、なぞれる回にまじる（書く間もなく直る）ときも、1分に1回はまとめて書く
            self._log_scroll_summary(now)
            self._scroll_reported_at = now
            self._scroll_window = [0, 0, {}]

    def _log_scroll_summary(self, now):
        skipped, scrolled, reasons = self._scroll_window
        detail = "／".join(f"{text}（{count}回）"
                          for text, count in sorted(((t, c) for c, t in reasons.values()), key=lambda r: -r[1])[:3])
        self.log(f"⏸️ 自動スクロールをしなかった回があります（ここ{format_span(now - self._scroll_reported_at)}で"
                 f" なぞらなかった {skipped}回・なぞった {scrolled}回）。理由: {detail}")

    def _note_read_seconds(self, seconds):
        """監視の1周で画面を読むのにかかった秒。長ければ1分に1回まで書く"""
        if seconds < self.SLOW_READ_SECONDS:
            return
        now = time.monotonic()
        if self._slow_read_reported_at is not None and now - self._slow_read_reported_at < self.SCROLL_REPORT_SECONDS:
            return
        self._slow_read_reported_at = now
        self.log(f"⏱️ 画面を1回読むのに{seconds:.1f}秒かかりました（読んでいるあいだは、自動スクロールも返信もできません。"
                 "MuMu が重いと長くなります。続くときは1分に1回だけ書きます）。")

    # なぞったあと、アプリが消えていないかを確かめる間隔（秒）
    SCROLL_CHECK_SECONDS = 3.0
    # 画面の幅を読み直す間隔（秒）。d.window_size() は adb で読むので、なぞるたびには読まない（2026-11-14 見直し）
    WINDOW_SIZE_RECHECK_SECONDS = 30.0
    # なぞった直後（この秒数のうち）に別のアプリが前に出たら、「スクロールの直後に消えた」と名指しする
    SCROLL_BLAME_SECONDS = 2.0

    def _window_width(self, d):
        """画面の幅（なぞる位置の真ん中に使う）。30秒ごと・つなぎ直したときだけ読み直す"""
        now = time.monotonic()
        cache = self._window_width_cache
        if cache is None or cache[2] is not d or now - cache[1] >= self.WINDOW_SIZE_RECHECK_SECONDS:
            width, _ = d.window_size()
            self._window_width_cache = cache = (width, now, d)
        return cache[0]
    # なぞったあと、チャット欄の動き（はずみ）が止まるまで待つ秒。アイコンをダブルタップする前だけ待つ
    # （動いているうちに測った位置を押すと、別の人のアイコンや発言を押してしまう）。
    # 速くなぞるほど、はずみが長く続く（Android の標準の計算で、0.05秒は約2秒・0.1秒は約1.2秒。2026-11-14 見直し）
    SCROLL_SETTLE_SECONDS = 1.0
    SCROLL_SETTLE_BY_SWIPE = ((0.05, 2.2), (0.1, 1.3))     # (なぞる秒がこれ以下なら, 待つ秒)

    def _scroll_settle_seconds(self):
        for swipe, settle in self.SCROLL_SETTLE_BY_SWIPE:
            if self._scroll_swipe_seconds <= swipe:
                return settle
        return self.SCROLL_SETTLE_SECONDS

    def _wait_scroll_settled(self):
        """なぞった直後なら、チャット欄が止まるまで待つ（アイコンの位置を測って押す前に呼ぶ）"""
        if self._last_swipe_at is None:
            return
        left = self._scroll_settle_seconds() - (time.monotonic() - self._last_swipe_at)
        if left > 0:
            time.sleep(left)

    def _get_cooldown_settings(self):
        """クールダウン機能のオンオフと秒数をDBから取得する"""
        enabled = self.db.get_setting("cooldown_enabled", "1") == "1"
        try:
            seconds = float(normalize_number_text(self.db.get_setting("cooldown_seconds", "10")))
            if seconds < 0:
                seconds = 0.0
        except (TypeError, ValueError):
            seconds = 10.0
        return enabled, seconds

    def _get_runtime_config(self):
        """
        監視ループが毎周回で必要とする「有効キーワード」と「クールダウン設定」をまとめて返す。
        ループは0.3秒間隔で回るため毎回DBに接続すると無駄が大きい。
        CONFIG_CACHE_SECONDSの間はキャッシュを使い回す（設定変更の反映がその分だけ遅れる）。
        """
        now = time.time()
        if self._config_cache is not None and (now - self._config_cache_time) < self.CONFIG_CACHE_SECONDS:
            return self._config_cache

        keywords_map = self.db.get_active_keywords()
        # ペアごとの対象。戻り値の形は変えずに横に持つ（テストや他の呼び出しが3つ組を前提にしている）
        self._keyword_targets = self.db.get_active_keyword_targets()
        self._scroll_interval, self._scroll_swipe_seconds = load_scroll_settings(self.db)
        cooldown_enabled, cooldown_seconds = self._get_cooldown_settings()

        # ログのマスク対象外にする語を更新する。
        # 長い語から順に見て、部分一致で短い語が先に当たらないようにする。
        self._log_keep_words = sorted(
            set(keywords_map.keys()) | set(keywords_map.values()),
            key=len, reverse=True
        )

        self._config_cache = (keywords_map, cooldown_enabled, cooldown_seconds)
        self._config_cache_time = now
        return self._config_cache

    def _execute_reply(self, d, nodes, half_y, y_min_internal, y_max_internal, reply_message,
                       failure_count, FAILURE_WARN_THRESHOLD, all_nodes=None):
        """
        入力欄タップ〜送信〜スクロールまでを実行し、(更新後のfailure_count, 送信できたか) を返す。

        送信できたかを呼び出し側に返すのは、同じメッセージへの二重送信を防ぐため。
        成功した行はもう返信済みとして扱い、失敗した行だけ再挑戦させる。
        """
        sent_ok = False
        # ⚠️ 押す直前に、今もルームの画面かを確かめる（ミニプロフィールなどの上で入力欄の位置を押さない。2026-11-12 本人）
        if not self._room_input_allowed(d):
            return failure_count, False
        if self._find_and_tap_input(d, nodes, half_y, all_nodes=all_nodes):
            time.sleep(1.0)
            sent_ok = self._send_reply(d, reply_message)

            if sent_ok:
                failure_count = 0
            else:
                failure_count += 1
                self.log(f"⚠️ 送信ボタンが見つからず失敗としてカウントしました。(連続失敗 {failure_count}回)")

            # 送信の流れで対象アプリが背面に落ちてしまった場合は戻す。
            # 放置すると以後ずっと画面が読めず、何も反応しなくなる。
            self._restore_target_app_if_left(d)

            self._scroll_down(d, y_min_internal, y_max_internal, silent=False)
        else:
            failure_count += 1
            self.log(f"⚠️ 入力欄(EditTextやプレースホルダー)が見つからなかったため、返信をスキップしました。(連続失敗 {failure_count}回)")

        if failure_count >= FAILURE_WARN_THRESHOLD:
            self.log(f"🚨 入力欄・送信ボタンの検出に {failure_count}回連続で失敗しています。アプリのUIレイアウトが変わっていないか確認してください。")
            failure_count = 0

        return failure_count, sent_ok

    def _drain_manual_sends(self, d, nodes, half_y, y_min_internal, y_max_internal,
                            failure_count, FAILURE_WARN_THRESHOLD, all_nodes=None):
        """
        手入力送信の待ち行列を、積まれた順に送り切る。
        戻り値: (更新後のfailure_count, 1件でも送ったか)

        ⚠️ 1件送るごとに画面を読み直すこと。nodes（入力欄や送信ボタンの位置）は
        送信した瞬間に古くなるため、2件目を古いnodesのまま送ると座標を外す。
        """
        sent_any = False
        while self.is_running:
            # ルームの画面でなければ送らず、送信待ちに残す（ルームに戻ってから送る。2026-11-12 本人）
            if self.has_manual_pending() and not self._room_input_allowed(d):
                break
            with self._manual_lock:
                if not self._manual_queue:
                    break
                text = self._manual_queue.pop(0)
                discards_at_pop = self._agent_discards
                # 送る前に覚える。送信後に覚えると、その間に監視ループが1周して
                # 自分の発言へ自動返信してしまう隙ができる。
                self._recent_manual_texts.append(text)
                while len(self._recent_manual_texts) > self.MAX_RECENT_MANUAL_TEXTS:
                    self._recent_manual_texts.pop(0)

            self.log(f"🤖 AIの文を送信します:「{text}」" if isinstance(text, AgentChatText)
                     else f"✍️ 手入力送信します:「{text}」")
            sent_ok = None
            if isinstance(text, AgentChatText) and text.mention:
                # メンション付き: 文を入れてからアイコンをダブルタップし、そのまま送る（_send_with_mention）
                sent_ok = self._send_with_mention(d, str(text), text.mention)
                if sent_ok is not None:
                    failure_count = 0 if sent_ok else failure_count + 1
                    self._restore_target_app_if_left(d)
                    self._scroll_down(d, y_min_internal, y_max_internal, silent=False)
                else:
                    try:                   # 画面にさわったかもしれない。入力欄・送るボタンの位置を読み直す
                        xml_dump = d.dump_hierarchy(compressed=True)
                        _, _, nodes, all_nodes = self._extract_chat_texts(xml_dump, y_min_internal, y_max_internal)
                    except Exception:
                        pass
            if sent_ok is None:
                failure_count, sent_ok = self._execute_reply(
                    d, nodes, half_y, y_min_internal, y_max_internal, text,
                    failure_count, FAILURE_WARN_THRESHOLD, all_nodes=all_nodes
                )
                if not sent_ok and self._room_away:
                    # 入力の直前にルームの画面でなくなっていた（取り出してから押すまでの間に変わった）。送っていないので、
                    # 送信待ちの先頭に戻す（ルームに戻ってから送る。2026-11-14 見直し: 「失敗」として消していた）
                    with self._manual_lock:
                        if self._recent_manual_texts and self._recent_manual_texts[-1] is text:
                            self._recent_manual_texts.pop()
                        if isinstance(text, AgentChatText) and self._agent_discards != discards_at_pop:
                            # 取り出したあとに緊急停止が押された。戻さずに捨てる（緊急停止のあとに AI の文を送らない）
                            back = None
                        elif isinstance(text, AgentChatText) and text.mention:
                            # メンションはもう試した（付けられなかった）。メンションを外して戻す（戻すたびに同じ人のアイコンを
                            # ダブルタップし直して、ミニプロフィールを開き続けないため。2026-11-14 見直し）
                            back = AgentChatText(str(text))
                        else:
                            back = text
                        if back is not None:
                            self._manual_queue.insert(0, back)
                    if back is None:
                        self.log(f"🛑 緊急停止が押されたので、送りかけていたAIの文は送りませんでした:「{text}」")
                        self._agent_note(f"🛑 緊急停止が押されたので、送りかけていた文は送りませんでした:「{text}」")
                    break
            sent_any = True
            if not sent_ok:
                self.log("⚠️ 手入力送信に失敗しました。入力欄に文字が残っていないか確認してください。")
            if isinstance(text, AgentChatText):
                self._agent_note(f"✉️ チャットに送りました:「{text}」" if sent_ok
                                 else f"⚠️ チャットに送れませんでした（入力欄・送るボタンが見つからない など）:「{text}」")

            with self._manual_lock:
                more = bool(self._manual_queue)
            if not more:
                break

            # 次の1件のために画面を取り直す
            try:
                xml_dump = d.dump_hierarchy(compressed=True)
                self._update_target_display(xml_dump)
                _, _, nodes, all_nodes = self._extract_chat_texts(
                    xml_dump, y_min_internal, y_max_internal)
            except Exception as e:
                self.log(f"⚠️ 画面を読み直せなかったため、残りの手入力は次の周回で送ります: {e}")
                break
            time.sleep(0.5)

        return failure_count, sent_any

    # --- メインループ ---
    def _monitor_loop(self, screen_x1, screen_y1, screen_x2, screen_y2):
        # 準備段階(接続・監視範囲の計算)で例外が起きた場合もfinallyを必ず通すため、
        # 処理全体をtryで囲む。以前は準備段階が外に出ており、ここで例外が起きると
        # スレッドだけが静かに死に、is_runningがTrueのまま残ってUIが「実行中」で固まっていた。
        try:
            self._run_monitor(screen_x1, screen_y1, screen_x2, screen_y2)
        except Exception as e:
            self.log(f"❌ 監視処理が予期しないエラーで停止しました: {e}")
            write_error_log(f"監視スレッドの異常終了: {traceback.format_exc()}")
        finally:
            self.log("🛑 ツールを停止しました。")
            self.is_running = False

    def _run_monitor(self, screen_x1, screen_y1, screen_x2, screen_y2):
        # 前回の監視で覚えたディスプレイ番号は持ち越さない。
        # 対象アプリを変えた場合や、まだ起動しきっていない場合に、
        # 古い画面を相手にしてしまうため。
        self._target_display = None
        self._reset_room_return()
        self._reset_scroll_report()             # 自動スクロールをしなかったことの書き方も、前回の監視から持ち越さない
        self._frame_limit_checked = False       # MuMu の窓が後ろにあると遅くなる設定かを、始めるときに1回だけ知らせる
        # AI へ渡す行も、始めた時点の画面は「前からあった」にする（前回の監視の続きにしない）
        self._reset_agent_bridge()
        try:
            d = self._connect_to_emulator()
        except Exception as e:
            self.log(f"❌ エミュレータ接続エラー: {e}")
            return

        # 範囲を渡されなければ、GRAVITYの音声ルームのチャット欄の枠を監視範囲にする（範囲を選ばずに開始）
        self._auto_range = screen_y1 is None
        try:
            if self._auto_range:
                y_min_internal, y_max_internal, w_height = self._auto_chat_bounds(d)
            else:
                y_min_internal, y_max_internal, w_height = self._calculate_y_bounds(d, screen_y1, screen_y2)
        except Exception as e:
            self.log(f"❌ 監視範囲の計算に失敗しました: {e}")
            self.log("💡 エミュレータのウインドウが最小化・非表示になっていないか確認してください。")
            return
        # 開始のときに「チャット欄が見つかりません」などと出していれば、周回の中では同じ案内を繰り返さない
        # （出した案内の文を覚える。入力欄が開いた・閉じたなど、理由が変わったら出し直す）
        chat_missing_logged = (getattr(self, "_auto_chat_missing_message", None) or True) \
            if self._auto_range and not self._auto_chat_found else False
        # チャット欄が見つからなくなった時刻と、「まだ見つからない」を最後に書いた時刻（PAUSE_REMIND_SECONDS ごとに書く）
        chat_missing_since = chat_missing_reminded_at = time.monotonic() if chat_missing_logged else None

        half_y = w_height / 2

        self._warn_if_target_app_not_foreground(d)
        self._log_active_keywords()
        self._perform_initial_scan(d, y_min_internal, y_max_internal)
        self.log(" 監視を開始しました... (■ 停止ボタンで終了)")

        last_processed_logs = {}
        # 返信済みのメッセージ本文。画面に残り続ける行へ二重に返信しないための記録。
        # 挿入順を保つdictなので、増えすぎたら古い方から捨てられる。
        replied_logs = {}
        out_of_bounds_warned = {}
        error_count = 0
        reconnect_attempts = 0
        MAX_RECONNECT_ATTEMPTS = 3

        # トリガーごとに「最後に実際に送信した時刻」を記録し、クールダウン設定が有効な場合、
        # 同じトリガーの連続検知が設定秒数未満の間隔になる場合は送信を遅らせる（キューイング）
        last_sent_time = {}
        # 遅延待ち中のトリガー: {trigger_word: (latest_log, reply_message)}
        pending_sends = {}

        # 「入力欄が見つからない」「送信ボタンが見つからない」といった、例外にはならないが
        # 実質的に失敗している操作をカウントする（UI変化やレイアウト崩れの早期発見用）
        failure_count = 0
        FAILURE_WARN_THRESHOLD = 5

        self._last_seen_any_chat = ""

        last_scroll_time = time.time()

        # 接続断らしきエラーかどうかを文字列で簡易判定するためのキーワード
        CONNECTION_ERROR_HINTS = [
            "connection", "connect", "timeout", "timed out", "refused",
            "closed", "adb", "device", "socket", "broken pipe", "not found"
        ]

        # 上のキーワードに引っかかるが、実際には接続断ではないエラー。
        # 例: swipe失敗時のSecurityExceptionはスタックトレースに "UiDevice.swipe" を含むため
        # "device" に一致してしまい、接続は正常なのに毎回フル再接続が走っていた。
        # こちらを先に判定し、該当する場合は再接続の対象外にする。
        NOT_CONNECTION_ERROR_HINTS = [
            "securityexception", "inject_events", "permission",
            "illegalargumentexception", "nullpointerexception",
        ]

        while self.is_running:
            try:
                # 有効なセットのみ。短時間キャッシュしつつ再読み込みして設定変更に追従する
                keywords_map, cooldown_enabled, cooldown_seconds = self._get_runtime_config()

                read_started = time.monotonic()
                xml_dump = d.dump_hierarchy(compressed=True)
                self._note_read_seconds(time.monotonic() - read_started)
                # 対象アプリがどのディスプレイに出ているかを毎回確かめる。
                # MuMuは複数画面を同時に動かすため、ここを間違えると
                # 読み取りはできるのに操作だけ別の画面へ届く。
                self._update_target_display(xml_dump)
                # 範囲を選ばずに開始したときは、毎回チャット欄の枠を監視範囲にする（キーボードなどで位置が変わりうる）
                chat_missing = False
                x_range = None
                if self._auto_range:
                    chat_box = find_chat_list_bounds(xml_dump, self._target_display)
                    if chat_box:
                        y_min_internal, y_max_internal = chat_box[1], chat_box[3]
                        x_range = (chat_box[0], chat_box[2])
                    else:
                        chat_missing = True
                chat_texts, out_of_bounds_texts, nodes, all_nodes = self._extract_chat_texts(
                    xml_dump, y_min_internal, y_max_internal, x_range)

                # ダイアログはチャットを覆い隠すので、検知より先に片付ける。
                # 押したら画面が変わるため、次の周回で取り直す。
                if self._auto_dismiss_dialog(d, all_nodes, xml_dump):
                    time.sleep(0.6)
                    continue

                # ルームの画面でない（ミニプロフィール・別の画面・小さくした）あいだは、自動スクロールも入力もせず、
                # 音声ルームの画面に戻してから再開する（2026-11-12 本人。_room_gate）
                if self._room_gate(d, xml_dump):
                    # ⚠️ 止めているあいだも、対象のアプリが表示から消えていないかは今まで通り見張る
                    #    （別のアプリが前に出たときに、自動起動が ON なら開き直す。範囲を選んで始めたときは、今までここまで来ていた）
                    self._watch_foreground_change(d)
                    # うまく回った周回なので、連続エラーの数を戻す（戻さないと、長く止めているあいだのたまのエラーが
                    # 積み重なって自動停止する。2026-11-14 見直し）
                    error_count = 0
                    reconnect_attempts = 0
                    time.sleep(0.5)
                    continue

                # チャット欄が無い（ルームの画面でない・小さくしている）間は、何も検知せずに待つ。
                # ⚠️ 前の枠のまま読むと、ホーム画面などの文字に反応してしまう
                if chat_missing:
                    message = chat_missing_message(xml_dump, self._target_display)
                    if chat_missing_logged != message:
                        self.log(message)
                        self._agent_note(message)
                        chat_missing_logged = message
                    now = time.monotonic()
                    if chat_missing_since is None:
                        chat_missing_since = chat_missing_reminded_at = now
                    elif now - chat_missing_reminded_at >= self.PAUSE_REMIND_SECONDS:
                        # ⚠️ 長く見つからないあいだ、ログを見ても止まっていることに気づけない（_room_gate の「まだ止めている」と同じ）
                        chat_missing_reminded_at = now
                        self.log(f"⏳ まだ音声ルームのチャット欄が見つからないので、読み取りと自動スクロールを止めています"
                                 f"（{format_span(now - chat_missing_since)}）。")
                    # ルームに戻ったときの画面は「前からあった」にする（出ている間の発言に今さら反応しない）
                    self._reset_agent_bridge()
                    # うまく回った周回なので、連続エラーの数を戻す（上の、止めている周回と同じ）
                    error_count = 0
                    reconnect_attempts = 0
                    time.sleep(0.5)
                    continue
                if chat_missing_logged:
                    self.log(f"💬 チャット欄が見えるようになったので、読み始めます（Y {y_min_internal}〜{y_max_internal}px）。")
                    self._agent_note("💬 チャット欄が見えるようになったので、また読み始めます。")
                    chat_missing_logged = False
                chat_missing_since = None

                # 手入力送信の待ちがあれば、キーワード判定より先に送る。
                # 人がいま送ろうとしている文を後回しにすると、会話の順序が入れ替わる。
                if self.has_manual_pending():
                    failure_count, manual_sent = self._drain_manual_sends(
                        d, nodes, half_y, y_min_internal, y_max_internal,
                        failure_count, FAILURE_WARN_THRESHOLD, all_nodes=all_nodes
                    )
                    if manual_sent:
                        last_scroll_time = time.time()
                        # 送信で画面が変わっている。古い読み取り結果のまま
                        # キーワード判定へ進まず、次の周回で取り直す。
                        continue

                chat_texts = [item for item in chat_texts if not any(ignore in item[0] for ignore in IGNORE_WORDS)]
                out_of_bounds_texts = [t for t in out_of_bounds_texts if not any(ignore in t for ignore in IGNORE_WORDS)]

                # 対象を選んだペア（人の発言だけ・お知らせだけ・お知らせの種類）があるか、AI へ渡すときだけ、
                # チャット欄の行を意味で読む。今まで通りのペアだけなら読まない（動きも重さも変えない）
                agent_active = self._agent_bridge_active()
                chat_rows = []
                if agent_active or any(t != KEYWORD_TARGET_ANY for t in self._keyword_targets.values()):
                    try:
                        chat_rows = parse_chat_rows(xml_dump, self._target_display)
                    except ET.ParseError:
                        chat_rows = []
                # AI へ新しい行を渡す（段階5）。⚠️ 渡すだけ。AI の判断と声は別のスレッドで、監視は待たない
                if agent_active:
                    own_replies = [r for r in keywords_map.values() if r and KEYWORD_NAME_PLACEHOLDER not in r]
                    self._update_agent_account(d)
                    try:
                        # ルームの様子（ルーム名・ゲスト・席・アナウンス）も渡す。読むだけ
                        self._agent_bridge.on_room(read_room_info(xml_dump, self._target_display), chat_rows)
                        self._agent_bridge.on_rows(
                            chat_rows, lambda text: any(r in text for r in own_replies) or self._is_own_manual_text(text))
                    except Exception:
                        write_error_log(f"AIへチャット欄の行を渡す処理でエラー:\n{traceback.format_exc()}")
                else:
                    self._reset_agent_bridge()
                row_keys = [key for key in (chat_row_key(row) for row in chat_rows) if key]

                # 画面から流れて消えた行は「返信済み」の記録から外す。
                # 同じ人が入り直した時に、文面が同じというだけで
                # 二度と返信できなくなるのを防ぐ。
                self._forget_replied_off_screen(replied_logs, chat_texts, row_keys)

                # 検知ワードの有無を素早く判定するための検索用文字列。
                # 生のXMLではなく、エスケープを戻した後のテキストを使う。
                detected_texts_joined = "\n".join([t for t, _ in chat_texts] + out_of_bounds_texts)

                if chat_texts:
                    current_latest = max(chat_texts, key=lambda x: x[1])[0]
                    if current_latest != self._last_seen_any_chat:
                        is_own_reply = (any(reply in current_latest for reply in keywords_map.values())
                                        or self._is_own_manual_text(current_latest))
                        if not is_own_reply:
                            # 「検知」だと検知ワードに一致したように読めてしまうため、
                            # 単に画面が変わっただけであることが分かる文言にしている。
                            # 実際に一致したときは「🎯 検知!【ワード】」が出る。
                            self.log(f"👀 画面の文字を読み取りました:「{current_latest}」")
                        self._last_seen_any_chat = current_latest

                # キーワード自動返信をOFFにした（または有効な検知ワードが無くなった）場合、
                # 待機中だった送信も取り消す。「OFFにしたのに少し後から送られた」を防ぐ。
                if not keywords_map and pending_sends:
                    self.log(f"⏸️ 有効な検知ワードが無くなったため、待機中だった送信{len(pending_sends)}件を取り消しました。")
                    pending_sends.clear()

                # 遅延待ち（クールダウン）中の送信をチェックする。
                # 機能がオフになった場合は待機させず、たまっているものを即座に送信する。
                for trigger_word in list(pending_sends.keys()):
                    if not self.is_running:
                        break
                    sent_at = last_sent_time.get(trigger_word, 0)
                    if (not cooldown_enabled) or (time.time() - sent_at >= cooldown_seconds):
                        latest_log, reply_message = pending_sends.pop(trigger_word)
                        if cooldown_enabled:
                            self.log(f"⏰ クールダウン({cooldown_seconds:.0f}秒)が経過したため送信します。【{trigger_word}】ログ:「{latest_log}」")
                        else:
                            self.log(f"⏰ クールダウンがOFFになったため、待機中だった送信を実行します。【{trigger_word}】ログ:「{latest_log}」")
                        failure_count, sent_ok = self._execute_reply(
                            d, nodes, half_y,
                            y_min_internal, y_max_internal, reply_message,
                            failure_count, FAILURE_WARN_THRESHOLD, all_nodes=all_nodes
                        )
                        if not sent_ok and self._room_away:
                            # 入力の直前にルームの画面でなくなっていた（_room_input_allowed）。送っていないので、待機中の先頭に戻し、
                            # 送ったことにもしない（ルームに戻ったらすぐ送る。2026-11-14 見直し: 捨てていた）
                            pending_sends = {trigger_word: (latest_log, reply_message), **pending_sends}
                            break
                        if sent_ok:
                            self._remember_replied(replied_logs, latest_log)
                            # 待ち行列には {名前} を差し込んだ後の文が入っている
                            if reply_message != keywords_map.get(trigger_word, reply_message):
                                self._remember_own_text(reply_message)
                        last_sent_time[trigger_word] = time.time()
                        last_scroll_time = time.time()
                        last_processed_logs[trigger_word] = (latest_log, time.time())
                        time.sleep(1)

                for trigger_word, reply_message in list(keywords_map.items()):
                    if not self.is_running:
                        break

                    # ⚠️ 既にクールダウン待ちの行があるトリガーは、今回は触らない。
                    # 待ち行列は1トリガーにつき1件しか持てないため、ここで次の行を
                    # 拾うと待機中の行を上書きしてしまい、古い人を追い越して
                    # 新しい人へ先に返信してしまう（「順番に送る」が崩れる）。
                    if trigger_word in pending_sends:
                        continue

                    target = self._keyword_targets.get(trigger_word, KEYWORD_TARGET_ANY)
                    if target == KEYWORD_TARGET_ANY:
                        # 今まで通り: 監視範囲の文字なら何でも
                        if trigger_word not in detected_texts_joined:
                            continue
                        matched_elements = [item for item in chat_texts if trigger_word in item[0]]
                        row_names = {}

                        if not matched_elements:
                            out_of_bounds_matched = [t for t in out_of_bounds_texts if trigger_word in t]
                            # 範囲を選ばずに開始したときは、範囲の外＝チャット欄の外（席・名前・広告）。選び直す範囲は無い
                            if out_of_bounds_matched and not self._auto_range:
                                latest_out = out_of_bounds_matched[-1]
                                if out_of_bounds_warned.get(trigger_word) != latest_out:
                                    self.log(f"⚠️ 【範囲外】で文字を検知しました:「{latest_out}」")
                                    self.log("💡 監視範囲がズレているため無視されました。範囲を少し広めに選択し直してみてください。")
                                    out_of_bounds_warned[trigger_word] = latest_out
                            continue
                    else:
                        # 対象を選んだペア: チャット欄の行のうち、発言・お知らせ・お知らせの種類が合うものだけ
                        rows_hit = match_keyword_rows(chat_rows, target, trigger_word,
                                                      y_min_internal, y_max_internal, IGNORE_WORDS)
                        if not rows_hit:
                            continue
                        matched_elements = [(key, center_y) for key, center_y, _ in rows_hit]
                        row_names = {key: name for key, _, name in rows_hit}

                    last_log, last_time = last_processed_logs.get(trigger_word, ("", 0))
                    pending = self._select_pending_replies(
                        matched_elements, replied_logs, reply_message, last_log, last_time)

                    if pending:
                        latest_log = pending[0][0]
                        # 返信ワードの {名前} を、相手の名前に置き換える
                        name = row_names.get(latest_log, "") if target != KEYWORD_TARGET_ANY else name_in_text(latest_log)
                        template = reply_message
                        reply_message = render_reply(template, name)
                        self.log(f"🎯 検知!【{trigger_word}】ログ:「{latest_log}」")
                        if len(pending) > 1:
                            self.log(f"📥 未返信があと{len(pending) - 1}件あります。順番に処理します。")

                        # クールダウン機能が有効かつ、同じトリガーの前回送信から設定秒数経っていない場合は、
                        # 即座に送信せずキューに入れて後で送る（連続送信の抑制）
                        sent_at = last_sent_time.get(trigger_word)
                        elapsed = time.time() - sent_at if sent_at is not None else None

                        if cooldown_enabled and elapsed is not None and elapsed < cooldown_seconds:
                            remaining = cooldown_seconds - elapsed
                            pending_sends[trigger_word] = (latest_log, reply_message)
                            last_processed_logs[trigger_word] = (latest_log, time.time())
                            self.log(f"⏳ 前回送信から{elapsed:.1f}秒しか経っていないため、あと{remaining:.1f}秒待ってから送信します。")
                        else:
                            failure_count, sent_ok = self._execute_reply(
                                d, nodes, half_y, y_min_internal, y_max_internal,
                                reply_message, failure_count, FAILURE_WARN_THRESHOLD,
                                all_nodes=all_nodes
                            )
                            if not sent_ok and self._room_away:
                                # 入力の直前にルームの画面でなくなっていた。送っていないので、送ったことにはしない
                                # （ルームに戻ったとき、まだ画面にあればすぐ返す。2026-11-14 見直し: 15秒とクールダウンの分だけ返さなかった）
                                break
                            if sent_ok:
                                self._remember_replied(replied_logs, latest_log)
                                if reply_message != template:
                                    self._remember_own_text(reply_message)
                            last_sent_time[trigger_word] = time.time()
                            last_scroll_time = time.time()
                            last_processed_logs[trigger_word] = (latest_log, time.time())
                            time.sleep(1)

                # 対象アプリが前面から外れていないか、ときどき見張る。
                # 外れたままだと画面が読めず、検知も送信も静かに空振りし続けるため。
                self._watch_foreground_change(d)

                # 間隔は「なぞり始めから次のなぞり始めまで」（以前はなぞり終えてから数えていたので、なぞる時間と
                # なぞったあとの待ちの分だけ、設定より遅くなっていた。2026-11-14 本人「今以上に早く」）
                # ⚠️ この周回の入力の直前に、ルームの画面でなくなったと分かっていたら（_room_input_allowed）なぞらない
                #    （ミニプロフィールの上をなぞると、音量の目盛りなどに触れる。次の周回で止めて、ルームに戻す。2026-11-14 見直し）
                if time.time() - last_scroll_time >= self._scroll_interval and not self._room_away:
                    last_scroll_time = time.time()
                    self._scroll_down(d, y_min_internal, y_max_internal, silent=True, xml_dump=xml_dump)

                # ふだんは0.3秒ごとに読む。次のなぞりがそれより早く来るとき（間隔を0.3秒より短くしたとき）は、それに合わせる
                next_scroll = self._scroll_interval - (time.time() - last_scroll_time)
                time.sleep(min(0.3, max(0.05, next_scroll)))
                error_count = 0
                reconnect_attempts = 0

            except Exception as e:
                error_count += 1
                error_text = str(e).lower()
                looks_like_connection_error = (
                    any(hint in error_text for hint in CONNECTION_ERROR_HINTS)
                    and not any(hint in error_text for hint in NOT_CONNECTION_ERROR_HINTS)
                )

                self.log(f"❌ エラーが発生しました ({error_count}回目): {e}")

                if looks_like_connection_error and reconnect_attempts < MAX_RECONNECT_ATTEMPTS:
                    reconnect_attempts += 1
                    self.log(f"🔄 接続断の可能性があるため、再接続を試みます... ({reconnect_attempts}/{MAX_RECONNECT_ATTEMPTS}回目)")
                    time.sleep(2)
                    try:
                        d = self._connect_to_emulator()
                        # ⚠️ 範囲を選ばずに始めた監視（チャット欄で自動開始）には、選んだ範囲（PCの座標）が無い。範囲を選んだときの
                        #    計算に None を渡して必ず落ち、つなぎ直せていても「再接続に失敗」と数えて、MuMu が起動し直したあとに
                        #    自動停止していた（2026-12-09 の記録 6回。2026-12-10 本人「メインモニターで他の作業をしながら同時に」）
                        if self._auto_range:
                            y_min_internal, y_max_internal, w_height = self._auto_chat_bounds(d)
                            # 「チャット欄が見つかりません」をここで出していれば、周回の中で同じ案内を繰り返さない（開始のときと同じ）
                            chat_missing_logged = (self._auto_chat_missing_message or True) \
                                if not self._auto_chat_found else False
                        else:
                            y_min_internal, y_max_internal, w_height = self._calculate_y_bounds(d, screen_y1, screen_y2)
                        half_y = w_height / 2
                        self.log("✅ 再接続に成功しました。監視を継続します。")
                        error_count = 0
                        continue
                    except Exception as reconnect_error:
                        self.log(f"❌ 再接続に失敗しました: {reconnect_error}")

                if error_count >= 5:
                    self.log("⚠️ 連続してエラーが発生したため、ツールを自動停止します。エミュレータとの接続状態を確認してください。")
                    self.is_running = False
                time.sleep(2)


# ====================================================
# 📋 2b. デイリータスク・ルーレットの実行
# ====================================================
class TaskStop(Exception):
    """想定外のことが起きた。何も押さずに止めて、本人に知らせる（2026-10-11 本人の決定）"""


class TaskStepFailed(TaskStop):
    """
    1つのタスクの途中で、目当ての部品が見つからない・画面が変わらない・文字が入らない・送り先が違う（どれも何も送っていない）。
    タスクをこなしている間なら、そのタスクだけ飛ばして次のタスクへ進む（2026-11-07 本人「タスクろくにしてくれない」:
    投稿の本文欄が読めなかっただけで、残りのいいね・コメント・メッセージ・フォローも全部やめていた）。
    ⚠️ 知らない画面・報酬の受け取りの画面・音声ルーム・押してはいけないボタンの近くは、今までどおり TaskStop で全部止める
    """


class TaskCancelled(Exception):
    """中止ボタンが押された"""


class GravityTaskWorker(AutoReplyWorker):
    """
    GRAVITYのデイリータスクと、ラッキールーレットの無料の1回をこなす（この2つは別の仕事として扱う）。
    接続・ディスプレイの特定・文字入力は AutoReplyWorker のものをそのまま使う。

    ⚠️ 自動返信の監視と同時に動かしてはいけない（Appの開始ボタンで弾いている）。
    どちらも同じ画面を操作するので、操作が混ざって狙いと別の場所を押す。

    ⚠️ このクラスの「押す・なぞる・キー・文字入力」は、すべて上書きしてある。毎回その場で画面を読み直し、
      ・押してよい画面(TASK_KNOWN_ACTIVITIES)でなければ止める（広告の画面・音声ルームもここで止まる）
      ・押す位置が、押してはいけないボタン(TASK_FORBIDDEN_LABELS)の近くなら止める
    この守りを各タスクの処理に任せずここに置くのは、手前の処理が画面を取り違えても最後に止めるため
    （2026-10-11、調査中に画面を取り違えて「2000/10回」の20px横を押した。開発ログ参照）。
    """

    JOB_TASKS = "tasks"
    JOB_ROULETTE = "roulette"
    JOB_NAMES = {JOB_TASKS: "タスク", JOB_ROULETTE: "ルーレット"}

    # 画面が切り替わるのを待つ最長の秒数
    SCREEN_WAIT_SECONDS = 10.0
    # ルーレットを押してから結果のダイアログが出るまでの最長（実測は約8秒）
    ROULETTE_RESULT_WAIT_SECONDS = 20.0
    # 一覧を探すときのスクロールの上限回数
    MAX_SCROLLS = 8
    # ホーム画面まで戻るときの「戻る」の上限回数（入力の後の1回目はキーボードを閉じるだけ）
    MAX_BACKS = 6
    # 一覧を少しずつ送るなぞり（画面は 540x960）。⚠️ 大きく送ると行を飛ばす（実測でコメントの行が写らなかった）
    SCROLL_X, SCROLL_FROM_Y, SCROLL_TO_Y, SCROLL_MS = 270, 760, 520, 500

    # 報酬の受け取りの画面が出たときの知らせ。⚠️ 「広告を見て2倍」はボットでは押さない（広告は人が見るもの）。
    # 「そのまま受け取る」も押さない（2倍にするかどうかは本人が選ぶ。2026-10-11 本人の決定）
    REWARD_STOP_MESSAGE = ("タスクの報酬の受け取りの画面が出ました。そのまま受け取るか、広告を見て2倍にするかを、"
                           "ご自身で選んでください（ボットはどちらも押していません）。"
                           "選び終わったら、もう一度「📋 タスクをこなす」を押すと残りから続けます。")

    MAIN_ACTIVITY = ".gravity.MainActivity"
    TASK_CENTER_ACTIVITY = ".point.TaskCenterActivity"
    ADD_FEED_ACTIVITY = ".addfeed.view.AddFeedActivity"
    FEED_DETAIL_ACTIVITY = ".feed.view.NewFeedDetailActivity"
    PROFILE_ACTIVITY = ".center.view.profile.CenterActivity"
    RELATIONSHIP_ACTIVITY = ".center.view.profile.RelationshipListActivityV2"
    MESSAGE_ACTIVITY = ".message.view.MessageDetailActivity"
    ROULETTE_ACTIVITY = ".web.RewardAdWheelLotteryWebActivity"
    HEART_LIST_ACTIVITY = ".feed.view.FeedListActivity"

    # アカウントごとの「今日の分が済んだ日」を覚える設定の名前（JSON: {ユーザー番号: {...}}）
    ACCOUNTS_SETTING = "gravity_task_accounts"
    # 仕事ごとの、済んだ日を入れる欄
    JOB_DONE_FIELDS = {JOB_TASKS: "tasks_date", JOB_ROULETTE: "roulette_date"}

    def __init__(self, db, log_callback, notify_callback=None):
        super().__init__(db, log_callback)
        # 止まったとき・本人の番のときに呼ぶ (見出し, 本文)。ワーカースレッドから呼ばれる
        self.notify_callback = notify_callback or (lambda title, message: None)
        # 音声ルームを小さくしてから始めたか（終わったときに、戻り方を知らせるため）
        self._minimized_room = False
        # 音声ルームを小さくしたアカウントの呼び名（複数のアカウントをこなしたとき、どれのルームかを知らせるため）
        self._minimized_room_accounts = []
        # 音声ルームを小さくした画面（チャットで頼まれたときは、終わったらそこのルームに戻る）
        self._minimized_room_displays = []
        # 終わったら、小さくした音声ルームに戻るか（チャットで「タスクして」と頼まれたときだけ。2026-10-24）
        self.return_to_room = False
        # 終わり方: done / notes（本人の番が残った）/ already（今日の分は済み）/ stopped / cancelled。走っている間は None
        self.outcome = None
        # 小さくしたルームに全部戻れたか（小さくしていなければ True）
        self.returned_to_room = False
        # 今こなしているアカウントの画面。決めたら、部品の数で選び直さない（別のアカウントの画面へ移らないため）
        self._account_display = None
        # 今こなしているアカウントの、マイページで読んだ名前とID
        self._account_seen = {}
        # 最後にこなしたタスクで、ボットの番のものが全部済んだか（済んだ日を覚えるかの判断に使う）
        self._bot_part_complete = False
        self._reset_read_stats()

    # --- 起動 / 停止 ---
    def start_job(self, job, return_to_room=False):
        """仕事(JOB_TASKS / JOB_ROULETTE)を別スレッドで始める。始められたときだけ True。return_to_room なら終わったらルームに戻る"""
        if self.is_running or self.is_alive():
            return False
        self.is_running = True
        self.return_to_room = return_to_room
        self.outcome = None
        self.returned_to_room = False
        self.thread = threading.Thread(target=self._job_main, args=(job,), daemon=True)
        self.thread.start()
        return True

    def stop(self):
        self.is_running = False
        self.log("⚠️ 中止を受け付けました。今の操作が終わり次第止めます...")

    def _job_main(self, job):
        name = self.JOB_NAMES.get(job, job)
        # 前回のディスプレイ番号は持ち越さない（AutoReplyWorker._run_monitor と同じ理由）
        self._target_display = None
        self._account_display = None
        self._minimized_room_accounts = []
        self._minimized_room_displays = []
        self._frame_limit_checked = False       # MuMu の窓が後ろにあると遅くなる設定かを、始めるときに1回だけ知らせる
        d = None
        outcome = "stopped"
        try:
            if not self._monitor_target_package():
                raise TaskStop("対象のアプリが決まっていません。設定タブの「📱 エミュレータ(MuMu)」で"
                               "GRAVITYを選んでから、もう一度押してください。")
            d = self._connect_to_emulator()
            self.log(f"📋 {name}を始めます。")
            notice = self._run_on_accounts(d, job)
            outcome = ("already" if notice and "今日の分は済んでいます" in notice[0] else "notes") if notice else "done"
            if notice:
                self.notify_callback(*notice)
        except TaskCancelled:
            outcome = "cancelled"
            self.log(f"⏹️ {name}を中止しました。")
        except TaskStop as e:
            self.log(f"⏸️ {name}を止めました: {e}")
            self._save_stop_screen(d, f"止めた_{name}")
            self.notify_callback(f"{name}を止めました", str(e))
        except Exception as e:
            first_line = (str(e).splitlines() or [type(e).__name__])[0][:150]
            write_error_log(f"{name}の実行中のエラー:\n{traceback.format_exc()}")
            self.log(f"❌ {name}の途中でエラーが起きたため止めました: {first_line}")
            self.notify_callback(f"{name}を止めました", f"エラーが起きました: {first_line}")
        finally:
            if self.return_to_room:
                # チャットで頼まれたときは、小さくしたルームに戻る（2026-10-24 本人「ルームに戻る」）
                self.returned_to_room = d is not None and self._return_to_voice_rooms(d) if self._minimized_room_displays \
                    else True
            elif self._minimized_room_accounts:
                # ボタンで始めたときは、終わってもルームには戻らない（2026-10-14 本人の決定）。戻り方だけ伝える
                which = "、".join(self._minimized_room_accounts)
                self.log(f"ℹ️ 音声ルームは小さくしたままです（{which}）。画面の右の丸を押すとルームに戻れます。")
            self.outcome = outcome
            self._account_display = None
            self.is_running = False

    # --- アカウントごと（MuMuの「アプリ複製」で、GRAVITYを複数開いていることがある） ---
    def _prepare_mumu(self, launch_app=True):
        """
        タスク・ルーレットでは、GRAVITYのアプリは起動しない（自動起動がONでも、起動するのはMuMu本体だけ）。
        ⚠️ アプリを起動すると、必ず本体のGRAVITY（ユーザー0）が開く。2026-10-14 本人: 本体を閉じて複製のアカウントで
           始めたら、タスクの済んだ本体をわざわざ起動して、そちらをこなそうとした（複製には触れなかった）。
           どのアカウントをこなすかは、開いているGRAVITYの画面から選ぶ（_run_on_accounts）
        """
        return super()._prepare_mumu(launch_app=False)

    def _update_target_display(self, xml_dump):
        """こなすアカウントの画面を決めたら、そこから動かない（部品の数で選び直すと、別のアカウントの画面へ移りうる）"""
        if self._account_display is not None:
            self._target_display = self._account_display
            return self._account_display
        return super()._update_target_display(xml_dump)

    @staticmethod
    def _today():
        """タスクは毎日0時にリセットされる（タスク画面の表示「毎日深夜0時にリセット」）。PCの日付で数える"""
        return datetime.date.today().isoformat()

    def _load_accounts(self):
        try:
            data = json.loads(self.db.get_setting(self.ACCOUNTS_SETTING, "") or "{}")
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def _save_accounts(self, accounts):
        self.db.save_setting(self.ACCOUNTS_SETTING, json.dumps(accounts, ensure_ascii=False))

    def forget_today(self):
        """今日の「済み」の記録を消す（ボットが済みと思い込んで飛ばすアカウントを、こなし直させたいとき）"""
        today = self._today()
        accounts = self._load_accounts()
        for record in accounts.values():
            for field in self.JOB_DONE_FIELDS.values():
                if record.get(field) == today:
                    record.pop(field)
        self._save_accounts(accounts)

    def _open_windows(self, d):
        result = d.shell("dumpsys activity activities")
        return parse_app_windows(getattr(result, "output", result) or "", self._monitor_target_package())

    def _run_on_accounts(self, d, job):
        """
        開いているGRAVITYを、画面ごと（=アカウントごと）に順にこなす。知らせる内容 (見出し, 本文) か None を返す。
        ・今日の分が済んだと覚えているアカウントは触らずに飛ばす（毎日0時にリセットされるので、日付で覚える）
        ・閉じているアカウントは起動しない（_prepare_mumu）
        ・途中で止まったら（知らない画面・報酬の受け取りの画面など）、残りのアカウントもそこで止める（本人の方針）。
          済んだアカウントは覚えているので、もう一度押すと残りから続く
        """
        name = self.JOB_NAMES.get(job, job)
        field = self.JOB_DONE_FIELDS[job]
        today = self._today()
        windows = self._open_windows(d)
        if not windows:
            raise TaskStop("GRAVITYの画面が開いていません。こなしたいアカウントのGRAVITYを開いてから、もう一度押してください"
                           "（閉じているアカウントは、ボットからは起動しません）。")
        accounts = self._load_accounts()
        listed = "、".join(f"{gravity_account_label(w['user'], accounts.get(w['user'], {}).get('name', ''))}"
                          f"{'（今日の分は済み）' if accounts.get(w['user'], {}).get(field) == today else ''}"
                          for w in windows)
        self.log(f"👥 開いているGRAVITY: {listed}")

        notices, worked = [], 0
        for window in windows:
            user = window["user"]
            record = accounts.setdefault(user, {})
            label = gravity_account_label(user, record.get("name", ""))
            if record.get(field) == today:
                self.log(f"⏭️ {label}: 今日の{name}は済んでいます（0時にリセット）。触らずに飛ばします。")
                continue
            worked += 1
            self._account_display = window["display"]
            self._target_display = window["display"]
            self._account_seen = {}
            self._minimized_room = False
            self.log(f"👤 {label}（画面 {window['display']}）の{name}を始めます。")
            try:
                if job == self.JOB_TASKS:
                    notice = self._run_daily_tasks(d)
                    complete = self._bot_part_complete
                else:
                    notice = self._run_roulette(d)
                    complete = True
            except TaskStop as e:
                raise TaskStop(f"【{self._account_label(user, {**record, **self._account_seen})}】{e}") from e
            finally:
                # マイページで読んだ名前は、途中で止まっても覚えておく（次からの知らせで名前で呼ぶため）
                if self._account_seen:
                    seen_id = self._account_seen.get("custom_id")
                    if seen_id and record.get("custom_id") not in (None, seen_id):
                        # 同じ枠に別のアカウントでログインし直している。前のアカウントの「済み」は当てはまらない
                        for done_field in self.JOB_DONE_FIELDS.values():
                            record.pop(done_field, None)
                    record.update(self._account_seen)
                    self._save_accounts(accounts)
                if self._minimized_room:
                    self._minimized_room_accounts.append(self._account_label(user, record))
                    self._minimized_room_displays.append(window["display"])
            if complete:
                record[field] = today
                self._save_accounts(accounts)
            if notice:
                notices.append((self._account_label(user, record), notice))

        if not worked:
            message = "開いているGRAVITYは、どれも今日の分が済んでいます。0時のリセットの後に、また押してください。"
            self.log(f"ℹ️ {message}")
            return f"{name}: 今日の分は済んでいます", message
        if not notices:
            return None
        if len(notices) == 1 and len(windows) == 1:
            return notices[0][1]
        title = notices[0][1][0] if len(notices) == 1 else f"{name}: ご自身の番です（{len(notices)}アカウント）"
        return title, "\n\n".join(f"【{label}】\n{message}" for label, (_, message) in notices)

    @staticmethod
    def _account_label(user, record):
        return gravity_account_label(user, record.get("name", ""))

    # --- 画面を読む ---
    def _check_cancel(self):
        if not self.is_running:
            raise TaskCancelled()

    def _read_screen(self, d):
        """今の画面のダンプと、GRAVITYのディスプレイの前面の画面「パッケージ/クラス」を読む"""
        self._check_cancel()
        started = time.monotonic()
        xml = d.dump_hierarchy()
        display = self._update_target_display(xml)
        result = d.shell("dumpsys activity activities")
        component = parse_display_activity(getattr(result, "output", result) or "", display)
        elapsed = time.monotonic() - started
        self._read_count += 1
        self._read_seconds += elapsed
        self._read_slowest = max(self._read_slowest, elapsed)
        # タスクの報酬の受け取りの画面は、どの処理の途中で出ても、ここで止める（読むたびに確かめる）
        if has_reward_choice(xml, display):
            raise TaskStop(self.REWARD_STOP_MESSAGE)
        return xml, component

    def _reset_read_stats(self):
        """画面を読んだ回数・かかった秒数（タスクが遅いときに、どこで時間がかかったかを出すため）"""
        self._read_count, self._read_seconds, self._read_slowest = 0, 0.0, 0.0

    def _read_stats_text(self):
        average = self._read_seconds / self._read_count if self._read_count else 0.0
        return f"画面を読んだ{self._read_count}回・1回あたり平均{average:.1f}秒・いちばん長くて{self._read_slowest:.1f}秒"

    # 止めた・飛ばしたときの画面を残す数（新しいものから）
    STOP_SCREENS_KEEP = 10

    def _save_stop_screen(self, d, label):
        """
        止めた・飛ばしたときの画面（部品の一覧）を残す。あとで「なぜ見つからなかったか」を調べるため
        （2026-11-07 は残っておらず、Android の記録の時刻から推した）。
        ⚠️ ほかの人の名前・投稿が入るので、設定（app_data.db）と同じフォルダの task_stop_screens にだけ置き
           （リポジトリ・配布物には入れない）、新しい STOP_SCREENS_KEEP 個だけ残す
        """
        db_name = getattr(self.db, "db_name", None)
        if d is None or not db_name:
            return
        folder = os.path.join(os.path.dirname(os.path.abspath(db_name)), "task_stop_screens")
        try:
            xml = d.dump_hierarchy()
            os.makedirs(folder, exist_ok=True)
            name = re.sub(r'[\\/:*?"<>|\s]+', "_", label)[:40]
            with open(os.path.join(folder, f"{datetime.datetime.now():%Y%m%d_%H%M%S}_{name}.xml"), "w",
                      encoding="utf-8") as f:
                f.write(xml)
            saved = sorted(n for n in os.listdir(folder) if n.endswith(".xml"))
            for old in saved[:-self.STOP_SCREENS_KEEP]:
                os.remove(os.path.join(folder, old))
        except Exception:
            pass                # 残せなくても、止める・飛ばすこと自体は続ける

    def _require_known_screen(self, component):
        """押してよい画面でなければ止める"""
        if is_known_task_screen(component, self._monitor_target_package()):
            return
        cls = component.rsplit("/", 1)[-1] if component else ""
        if is_voice_room_screen(component):
            # 始めるときの音声ルームは _minimize_voice_room_if_needed が小さくする。ここに来るのは途中で開いたとき
            raise TaskStop("途中でGRAVITYが音声ルームの画面になりました。勝手にルームを触らないよう、"
                           "何も押さずに止めました。")
        raise TaskStop(f"知らない画面が出ています（{cls.rsplit('.', 1)[-1] or '不明'}）。"
                       f"何も押さずに止めました。MuMuの画面を確かめてください。")

    def _return_to_voice_rooms(self, d):
        """小さくした音声ルームに全部戻る。戻れたら（小さくしていなければ）True"""
        ok = True
        for display in self._minimized_room_displays:
            ok = self._return_to_voice_room(d, display) and ok
        return ok

    def _return_to_voice_room(self, d, display):
        """
        小さくした音声ルームに戻る（チャットで「タスクして」と頼まれたときだけ。2026-10-24 本人「ルームに戻る」）。
        画面の右の丸(bpvVoiceRoom)を押す。⚠️ タスクの途中では押さない部品なので、_tap を通さずにここだけで押す。
        丸はほとんどの画面に重なって読めるが、出ていない画面（ガチャなど）で終わったときは、ホームへ戻ってから探す
        """
        self._account_display = self._target_display = display
        try:
            xml, component = self._read_screen(d)
            if is_voice_room_screen(component):
                return True
            boxes = find_by_id(xml, "bpvVoiceRoom", display)
            if not boxes:
                self._go_main(d, "tab_center")
                xml, component = self._read_screen(d)
                boxes = find_by_id(xml, "bpvVoiceRoom", display)
            if not boxes:
                self.log("⚠️ 小さくした音声ルームの丸が見つからないので、ルームに戻れませんでした。")
                return False
            x, y = box_center(boxes[0])
            self.log("🔼 小さくした音声ルームに戻ります（画面の右の丸を押します）。")
            if not AutoReplyWorker._tap(self, d, x, y):
                self.log("⚠️ 丸を押す操作を送れませんでした。")
                return False
            deadline = time.time() + self.SCREEN_WAIT_SECONDS
            while True:
                time.sleep(0.7)
                xml, component = self._read_screen(d)
                if is_voice_room_screen(component) and find_by_id(xml, CHAT_LIST_ID, display):
                    self.log("✅ 音声ルームに戻りました。")
                    return True
                if time.time() >= deadline:
                    self.log("⚠️ 丸を押しても、音声ルームの画面になりませんでした。")
                    return False
        except (TaskStop, TaskCancelled) as e:
            self.log(f"⚠️ 音声ルームに戻れませんでした: {e}")
            return False
        except Exception:
            write_error_log(f"音声ルームに戻るところでエラー:\n{traceback.format_exc()}")
            self.log("⚠️ 音声ルームに戻るところでエラーが起きました（error_log.txt）。")
            return False

    def _minimize_voice_room_if_needed(self, d):
        """
        音声ルームの画面から始めたときは、退出せずに「小さくする」(ivZoomout)を押してホーム画面へ移る（本人の指示）。
        小さくしたルームは、画面の右に丸い窓(bpvVoiceRoom)として残る。ボタンで始めたときは、終わってもルームには戻らない（本人の決定）。
        チャットで「タスクして」と頼まれたときだけ、終わったら丸を押して戻る（_return_to_voice_room。2026-10-24）。

        ⚠️ 「小さくする」のすぐ右隣が退出(ivExit)。押す位置が退出の枠（と余白）に入るなら押さずに止める。
        ⚠️ 音声ルームは押してよい画面に入れていない（タスクの途中で勝手にルームを触らないため）。
           この1回だけは _tap を通さず、ここで個別に確かめてから押す。
        ⚠️ 小さくすると、ルームに入る前の画面に戻る（ホームとは限らない。2026-10-14 実測: グループチャット）。
           その画面が戻るだけ押してよい画面(TASK_BACK_ONLY_ACTIVITIES)なら、ここでは待つのをやめ、
           ホームへは続く _go_main が戻るで移る。
        """
        self._minimized_room = False
        xml, component = self._read_screen(d)
        package, _, cls = component.partition("/")
        if not is_voice_room_screen(component) or package != self._monitor_target_package():
            return
        boxes = find_by_id(xml, "ivZoomout", self._target_display)
        if len(boxes) != 1:
            raise TaskStop("音声ルームの「小さくする」ボタンが見つかりませんでした。何も押さずに止めました。")
        x, y = box_center(boxes[0])
        if not tap_is_safe(x, y, find_forbidden_boxes(xml, self._target_display)):
            raise TaskStop("音声ルームの「小さくする」ボタンが退出ボタンなどに近すぎたため、何も押さずに止めました。")
        self.log("🔽 音声ルームを小さくしてから始めます（ルームからは出ません）。")
        if not AutoReplyWorker._tap(self, d, x, y):
            raise TaskStop("画面を押す操作を送れませんでした。")
        self._minimized_room = True
        # ⚠️ 押した直後は、まだ音声ルームの画面が残っていることがある。ふだんの _wait_for は
        #    知らない画面ですぐ止めるので使わず、音声ルームの間だけは待つ
        deadline = time.time() + self.SCREEN_WAIT_SECONDS
        while True:
            time.sleep(0.7)
            _, component = self._read_screen(d)
            if component.endswith(self.MAIN_ACTIVITY):
                return
            if not is_voice_room_screen(component):
                if is_back_only_screen(component, self._monitor_target_package()):
                    self.log(f"   ↩️ ルームに入る前の画面（{component.rsplit('.', 1)[-1]}）に戻りました。"
                             f"戻るでホーム画面へ移ります。")
                    return
                self._require_known_screen(component)
                return
            if time.time() >= deadline:
                raise TaskStop("音声ルームを小さくしても、ルームの画面のままでした。")

    def _wait_for(self, d, condition, what, timeout=None):
        """condition(xml, component) が真になるまで読み直す。知らない画面が出たら、その場で止める"""
        deadline = time.time() + (timeout or self.SCREEN_WAIT_SECONDS)
        while True:
            xml, component = self._read_screen(d)
            self._require_known_screen(component)
            if condition(xml, component):
                return xml, component
            if time.time() >= deadline:
                raise TaskStepFailed(f"{what}を待ちましたが、画面が変わりませんでした。")
            time.sleep(0.7)

    def _scroll_until(self, d, finder, what):
        """finder(xml) が何か返すまで、一覧を少しずつ送りながら探す"""
        for i in range(self.MAX_SCROLLS + 1):
            xml, component = self._read_screen(d)
            self._require_known_screen(component)
            found = finder(xml)
            if found:
                return found
            if i < self.MAX_SCROLLS:
                self._scroll_down(d)
        raise TaskStepFailed(f"{what}が見つかりませんでした。")

    def _scroll_down(self, d):
        self._swipe(d, self.SCROLL_X, self.SCROLL_FROM_Y, self.SCROLL_X, self.SCROLL_TO_Y, self.SCROLL_MS)
        time.sleep(0.8)

    # --- 操作（⚠️ すべての操作はこの4つを通る。守りはここにある） ---
    def _tap(self, d, x, y):
        xml, component = self._read_screen(d)
        self._require_known_screen(component)
        if not tap_is_safe(x, y, find_forbidden_boxes(xml, self._target_display)):
            raise TaskStop(f"押そうとした位置 ({x},{y}) が、押してはいけないボタン"
                           f"（ポイント消費・広告・ギフトなど）の近くでした。何も押さずに止めました。")
        if not super()._tap(d, x, y):
            raise TaskStop("画面を押す操作を送れませんでした。")
        return True

    def _swipe(self, d, x1, y1, x2, y2, duration_ms=200):
        _, component = self._read_screen(d)
        self._require_known_screen(component)
        return super()._swipe(d, x1, y1, x2, y2, duration_ms)

    def _keyevent(self, d, keycode):
        _, component = self._read_screen(d)
        self._require_known_screen(component)
        return super()._keyevent(d, keycode)

    def _type_text(self, d, text):
        _, component = self._read_screen(d)
        self._require_known_screen(component)
        return self._type_reply_text(d, text)

    def _tap_box(self, d, box, what):
        if not box:
            raise TaskStepFailed(f"{what}が見つかりませんでした。")
        x, y = box_center(box)
        self._tap(d, x, y)
        time.sleep(0.8)

    def _back(self, d):
        self._keyevent(d, ANDROID_KEYCODE_BACK)
        time.sleep(1.0)

    def _enter_text(self, d, resource_name, text, what):
        """
        入力欄が読めるまで待って押し、文字を入れ、欄の中身が狙いどおりか確かめる（違えば送らずに止める）。
        ⚠️ 画面が開いた直後は、まだ入力欄が読めないことがある（2026-11-07 実機: 投稿の作成画面が出てから0.2秒以内に読み、
           本文欄が無いとして止まった。少し後に読むと本文欄はあった）
        """
        xml, _ = self._wait_for(d, lambda x, c: find_by_id(x, resource_name, self._target_display), what)
        self._tap_box(d, find_by_id(xml, resource_name, self._target_display)[0], what)
        if not self._type_text(d, text):
            raise TaskStepFailed(f"{what}に文字を入れられませんでした。")
        time.sleep(0.5)
        xml, _ = self._read_screen(d)
        shown = (text_by_id(xml, resource_name, self._target_display) or "").strip()
        if shown != text.strip():
            raise TaskStepFailed(f"{what}に入った文字が狙いと違いました（「{shown[:20]}」）。送らずに止めました。")

    # --- 画面の移動 ---
    def _go_main(self, d, tab_id):
        """下のタブ（tab_feed=ホーム / tab_center=マイページ）を開く。ほかの画面にいれば戻るで戻る"""
        for _ in range(self.MAX_BACKS + 1):
            xml, component = self._read_screen(d)
            if is_back_only_screen(component, self._monitor_target_package()):
                # 戻るだけを押してよい画面（グループチャットなど）。⚠️ 押してよい画面ではないので、
                # 守りのある _keyevent ではなく、ここで確かめた上で戻るだけを送る
                if not AutoReplyWorker._keyevent(self, d, ANDROID_KEYCODE_BACK):
                    raise TaskStop("戻る操作を送れませんでした。")
                time.sleep(1.0)
                continue
            self._require_known_screen(component)
            if component.endswith(self.MAIN_ACTIVITY):
                break
            self._back(d)
        else:
            raise TaskStop("ホーム画面まで戻れませんでした。")
        boxes = find_by_id(xml, tab_id, self._target_display)
        self._tap_box(d, boxes[0] if boxes else None, "下のタブ")

    def _open_task_center(self, d):
        """マイページ →「タスク」→「ディリータスク」タブ。開いた時点のダンプを返す"""
        self._go_main(d, "tab_center")
        xml, _ = self._wait_for(
            d, lambda x, c: find_function_entry(x, "タスク", self._target_display), "マイページの表示")
        # どのアカウントかを、知らせの中で名前で呼ぶために覚える
        my_name, my_id = parse_my_account(xml, self._target_display)
        self._account_seen.update({k: v for k, v in (("name", my_name), ("custom_id", my_id)) if v})
        self._tap_box(d, find_function_entry(xml, "タスク", self._target_display), "マイページの「タスク」")
        xml, _ = self._wait_for(d, lambda x, c: c.endswith(self.TASK_CENTER_ACTIVITY), "タスク画面")
        box, selected = find_tab(xml, ("ディリータスク", "デイリータスク"), self._target_display)
        if box and not selected:
            self._tap_box(d, box, "「ディリータスク」のタブ")
            xml, _ = self._read_screen(d)
        return xml

    def _open_friend_profile(self, d, friend):
        """マイページ →「友達」→「友達」タブ → 送り先 → プロフィール。プロフィールのダンプを返す"""
        self._go_main(d, "tab_center")
        xml, _ = self._wait_for(d, lambda x, c: find_by_id(x, "llFriend", self._target_display), "マイページの表示")
        self._tap_box(d, find_by_id(xml, "llFriend", self._target_display)[0], "マイページの「友達」")
        xml, _ = self._wait_for(d, lambda x, c: c.endswith(self.RELATIONSHIP_ACTIVITY), "友達の一覧")
        # ⚠️ 「友達」を押しても、最初は「おすすめ」タブが開く（実測）
        box, selected = find_tab(xml, ("友達",), self._target_display)
        if not selected:
            self._tap_box(d, box, "「友達」のタブ")
            self._wait_for(d, lambda x, c: find_tab(x, ("友達",), self._target_display)[1], "「友達」のタブ")

        def find_friend(x):
            boxes = find_friend_in_list(x, friend, self._target_display)
            if len(boxes) > 1:
                raise TaskStepFailed(f"友達の一覧に「{friend}」と見分けのつかない名前が{len(boxes)}人います。"
                               f"送り先を取り違えないよう止めました。設定の名前を確かめてください。")
            return boxes[0] if boxes else None

        self._tap_box(d, self._scroll_until(d, find_friend, f"友達の一覧の「{friend}」"), "送り先の名前")
        xml, _ = self._wait_for(d, lambda x, c: c.endswith(self.PROFILE_ACTIVITY), "送り先のプロフィール")
        name = text_by_id(xml, "shimmerTextView", self._target_display)
        if not friend_name_matches(name, friend):
            raise TaskStepFailed(f"開いたプロフィールの名前（「{name}」）が送り先と違いました。何も送らずに止めました。")
        return xml

    # --- デイリータスク ---
    def _read_daily_tasks(self, d):
        """タスク画面の行を、少しずつスクロールしながら全部読む（画面の上から順）"""
        rows, order, unchanged = {}, [], 0
        for _ in range(self.MAX_SCROLLS + 1):
            xml, component = self._read_screen(d)
            self._require_known_screen(component)
            new = 0
            for row in parse_task_rows(xml, self._target_display):
                if row["title"] not in rows:
                    order.append(row["title"])
                    new += 1
                rows[row["title"]] = row
            # 下の「ポイントを使う」のカードまで来たら、タスクの一覧は読み終わっている
            if find_point_shop_buttons(xml, self._target_display):
                break
            unchanged = unchanged + 1 if new == 0 else 0
            if unchanged >= 2:
                break
            self._scroll_down(d)
        return [rows[title] for title in order]

    @staticmethod
    def _looks_unclaimed(row):
        """
        報酬の受け取り待ちの行か。右に「クリア」(btnPointReceive)があれば確実（2026-10-12 実測）。
        ボタンが読めないときは、回数は達成しているのにクリアの印が無いことで判断する
        """
        if row.get("button") == TASK_BUTTON_RECEIVE:
            return True
        progress = row["progress"]
        return bool(progress) and progress[1] > 0 and progress[0] >= progress[1] and not row["finish_mark"]

    def _run_daily_tasks(self, d):
        """タスクを読み、ボットがこなせるものをこなし、最後にまとめて知らせる。知らせる内容 (見出し, 本文) か None を返す"""
        friend = (self.db.get_setting("daily_task_friend_name", "") or "").strip()
        text = (self.db.get_setting("daily_task_text", DEFAULT_DAILY_TASK_TEXT) or "").strip()

        # どこで時間がかかったかを出す（2026-11-07 実機: タスク画面まで89秒・一覧を読むのに60秒かかっていた。原因は未確定）
        self._reset_read_stats()
        started = time.monotonic()
        self._minimize_voice_room_if_needed(d)
        self._open_task_center(d)
        opened = time.monotonic()
        rows = self._read_daily_tasks(d)
        self.log(f"   ⏱️ タスク画面まで{opened - started:.0f}秒・一覧を読むのに{time.monotonic() - opened:.0f}秒"
                 f"（{self._read_stats_text()}）")
        if not rows:
            raise TaskStop("タスク画面からタスクを読み取れませんでした。")

        # ボットの番なのに済んでいないタスク。無ければ「今日の分は済み」と覚え、0時まではこのアカウントを飛ばす
        self._bot_part_complete = False
        unfinished = []
        todo, notes = [], []
        for row in rows:
            state = classify_task(row["progress"], row["finish_mark"])
            kind = task_kind(row["title"])
            progress = f"{row['progress'][0]}/{row['progress'][1]}回" if row["progress"] else "回数不明"
            if state == TASK_STATE_DONE:
                self.log(f"   ✔ 済み: {row['title']}（{progress}）")
            elif state == TASK_STATE_UNKNOWN and self._looks_unclaimed(row):
                # 回数は達成しているのに印が無い = 報酬の受け取り待ちとみられる（本人の話から。実物は未確認）。
                # ⚠️ 受け取りはボットではしない（2倍にするかどうかは本人が選ぶ）
                self.log(f"   🎁 受け取り待ち: {row['title']}（{progress}）")
                notes.append(f"・{row['title']}（{progress}）: 報酬の受け取り待ちのようです。"
                             f"そのまま受け取るか、広告を見て2倍にするかを、ご自身で選んでください")
            elif state == TASK_STATE_UNKNOWN:
                mark = "クリアの印あり" if row["finish_mark"] else "クリアの印なし"
                self.log(f"   ? 判断できない: {row['title']}（{progress}・{mark}）")
                notes.append(f"・{row['title']}: 状態を判断できませんでした（{progress}・{mark}）。画面を確かめてください")
                if kind and kind != TASK_KIND_MANUAL:
                    unfinished.append(row["title"])
            elif kind == TASK_KIND_MANUAL:
                self.log(f"   ✋ ご自身で: {row['title']}（{progress}）")
                notes.append(f"・{row['title']}（{progress}）: {TASK_MANUAL_REASONS.get(row['title'], 'ご自身でお願いします')}")
            elif not kind:
                self.log(f"   ? 知らないタスク: {row['title']}（{progress}）")
                notes.append(f"・{row['title']}: 知らないタスクなので触っていません")
            else:
                self.log(f"   ▶ こなす: {row['title']}（{progress}）")
                todo.append((row, kind))

        done_titles, skipped = [], []
        start_progress = {}      # こなす前の回数（確かめるときに「前 → 後」で知らせるため）
        self._follow_left_on = False
        for row, kind in todo:
            if kind in (TASK_KIND_COMMENT, TASK_KIND_MESSAGE) and not friend:
                notes.append(f"・{row['title']}: 送り先が決まっていないので飛ばしました（設定タブで名前を入れてください）")
                unfinished.append(row["title"])
                continue
            if kind not in (TASK_KIND_FOLLOW, TASK_KIND_LIKE) and not text:
                notes.append(f"・{row['title']}: 文面が空なので飛ばしました（設定タブで入れてください）")
                unfinished.append(row["title"])
                continue
            self.log(f"▶ {row['title']}")
            try:
                if kind == TASK_KIND_POST:
                    self._do_post(d, text)
                elif kind == TASK_KIND_COMMENT:
                    self._do_comment(d, friend, text)
                elif kind == TASK_KIND_MESSAGE:
                    self._do_message(d, friend, text)
                elif kind == TASK_KIND_FOLLOW:
                    self._do_follow(d, row)
                    if self._follow_left_on:
                        notes.append(f"・{row['title']}: フォローを外すボタンが出ない画面だったので、フォローしたままです")
                elif kind == TASK_KIND_LIKE:
                    self._do_like(d, row)
            except TaskStepFailed as e:
                # このタスクだけ飛ばして次へ（次のタスクは、戻るでホームへ戻ってから始まる）。知らない画面などは TaskStop で全部止まる
                self.log(f"   ⏭️ {row['title']}: {e} このタスクは飛ばして、次へ進みます。")
                notes.append(f"・{row['title']}: 途中で飛ばしました（{e}）")
                unfinished.append(row["title"])
                skipped.append(row["title"])
                self._save_stop_screen(d, f"飛ばした_{row['title']}")
                continue
            done_titles.append(row["title"])
            start_progress[row["title"]] = row["progress"]

        if done_titles:
            # こなしたタスクの回数が本当に増えたかを、タスク画面で確かめる
            self._open_task_center(d)
            after = {row["title"]: row for row in self._read_daily_tasks(d)}
            for title in done_titles:
                row = after.get(title)
                if row and classify_task(row["progress"], row["finish_mark"]) == TASK_STATE_DONE:
                    self.log(f"   ✅ {title}: 済みになりました")
                elif row and self._looks_unclaimed(row):
                    # こなして回数は達成したが、報酬はまだ受け取っていない（受け取りは本人が選ぶ）
                    self.log(f"   ✅ {title}: 回数は達成しました。報酬は受け取り待ちです")
                    notes.append(f"・{title}: こなしました。報酬の受け取り待ちです。"
                                 f"そのまま受け取るか、広告を見て2倍にするかを、ご自身で選んでください")
                else:
                    # ⚠️ 「前 → 後」を並べて知らせる。2026-10-12 の実機の通しで、いいねが 0 → 20/40回 と増えていたのに
                    #    「回数が増えていません（20/40回）」と知らせてしまった
                    def shown(progress):
                        return f"{progress[0]}/{progress[1]}回" if progress else "読めず"
                    before = start_progress.get(title)
                    now = row["progress"] if row else None
                    change = f"{shown(before)} → {shown(now)}"
                    unfinished.append(title)
                    if before and now and now[0] > before[0]:
                        self.log(f"   ⚠️ {title}: 増えましたが、まだ済みになっていません（{change}）")
                        notes.append(f"・{title}: こなしましたが、まだ済みになっていません（{change}）")
                    else:
                        self.log(f"   ⚠️ {title}: こなしましたが、回数が増えていません（{change}）")
                        notes.append(f"・{title}: こなしましたが、回数が増えていません（{change}）")

        self._bot_part_complete = not unfinished
        if notes:
            self.log("✋ ご自身で見ていただきたいこと:\n" + "\n".join(notes))
            if skipped:
                return f"タスク: こなせなかったものがあります（{len(skipped)}件）", "\n".join(notes)
            return "タスク: ご自身の番です", "\n".join(notes)
        self.log("🎉 今日のタスクは、ボットでこなせるものは全部済みです。")
        return None

    def _do_post(self, d, text):
        self._go_main(d, "tab_feed")
        xml, _ = self._wait_for(d, lambda x, c: find_feed_add_button(x, self._target_display), "ホームの「+」")
        self._tap_box(d, find_feed_add_button(xml, self._target_display), "ホームの「+」")
        self._wait_for(d, lambda x, c: c.endswith(self.ADD_FEED_ACTIVITY), "投稿の作成画面")
        self._enter_text(d, "etContent", text, "投稿の本文欄")
        xml, _ = self._read_screen(d)
        boxes = find_by_id(xml, "btnAddFeedSubmit", self._target_display)
        self._tap_box(d, boxes[0] if boxes else None, "「投稿」ボタン")
        self._wait_for(d, lambda x, c: not c.endswith(self.ADD_FEED_ACTIVITY), "投稿の完了（作成画面が閉じる）", timeout=15)
        self.log("   ✅ 投稿しました。")

    def _do_comment(self, d, friend, text):
        self._open_friend_profile(d, friend)
        post = self._scroll_until(
            d, lambda x: find_latest_unpinned_post(x, self._target_display), "送り先のピン留めでない投稿")
        self._tap_box(d, post, "送り先の直近の投稿")
        xml, _ = self._wait_for(d, lambda x, c: c.endswith(self.FEED_DETAIL_ACTIVITY), "投稿の詳細画面")
        author = text_by_id(xml, "shimmerTextView", self._target_display)
        if not friend_name_matches(author, friend):
            raise TaskStepFailed(f"開いた投稿の投稿者（「{author}」）が送り先と違いました。何も送らずに止めました。")
        self._enter_text(d, "etContent", text, "コメント欄")
        xml, _ = self._read_screen(d)
        boxes = find_by_id(xml, "btnSend", self._target_display, text="送る")
        self._tap_box(d, boxes[0] if boxes else None, "コメントの「送る」")
        self._wait_for(d, lambda x, c: (text_by_id(x, "etContent", self._target_display) or "").strip() != text,
                       "コメントの送信（欄が空に戻る）")
        self.log("   ✅ コメントしました。")

    def _do_message(self, d, friend, text):
        xml = self._open_friend_profile(d, friend)
        boxes = find_by_id(xml, "tvIm", self._target_display, text="メッセージ")
        self._tap_box(d, boxes[0] if boxes else None, "プロフィールの「メッセージ」")
        self._wait_for(d, lambda x, c: c.endswith(self.MESSAGE_ACTIVITY), "メッセージ画面")
        self._enter_text(d, "msg_detail_et", text, "メッセージの入力欄")
        xml, _ = self._read_screen(d)
        boxes = find_by_id(xml, "ivSendText", self._target_display)
        self._tap_box(d, boxes[0] if boxes else None, "メッセージの送信ボタン")
        self._wait_for(d, lambda x, c: (text_by_id(x, "msg_detail_et", self._target_display) or "").strip() != text,
                       "メッセージの送信（欄が空に戻る）")
        self.log("   ✅ メッセージを送りました。")

    # 心のこもった「いいね」: 1件押すごとに空ける秒数（短い間に大量に押すと、機械的な操作とみなされやすい）
    LIKE_INTERVAL_SECONDS = 1.5
    # いいねする投稿を探して一覧を送る回数の上限（1回開くごと）。
    # 下まで来たかは一覧が動かないことで見分けるので、これは止まらなくなったときの保険。
    # 1回の送りは240pxで投稿1件（約425px）より短く、40件を探すには60回以上送ることもある
    MAX_LIKE_SCROLLS = 80
    # 送っても一覧が動かないことが、この回数続いたら下まで来たとみなす（下で続きを読み込む間は動かないことがある）
    LIKE_LIST_STUCK_SCROLLS = 2
    # 一覧の投稿が尽きたら、開き直す回数の上限。
    # 2026-10-12 実測: 1回目は20件で投稿が尽きた（0/40 → 20/40）。開き直すと新しい投稿が出て、残り20件をいいねできた
    MAX_LIKE_ROUNDS = 4

    def _do_like(self, d, row):
        """
        心のこもった「いいね」（本人の指示: タスクの「チャレンジ」を押し、出てきた一覧で普通のハートを押す）。
        ⚠️ ハートは押すと「いいね」と「取り消し」が入れ替わり、いいね済みかは画面から分からない。
           押すたびに、いいね数が1増えたかを確かめる。減ったら（いいね済みだった）もう一度押して元に戻し、数えない。
           いいね数が読めない投稿（1000以上で「1.1K」になる等）は、確かめられないので押さない。
        """
        title = row["title"]
        done, total = row["progress"] or (0, 0)
        needed = total - done
        if needed <= 0:
            return
        state = {"liked": 0, "attempts": 0, "tried": set()}
        for round_no in range(self.MAX_LIKE_ROUNDS):
            if state["liked"] >= needed:
                break
            if round_no > 0:
                self.log("   🔄 一覧の投稿が尽きたので、一覧を開き直します")
            if not self._open_like_list(d, title):
                break
            self._like_in_list(d, needed, state)
        liked = state["liked"]
        if liked < needed:
            self.log(f"   ⚠️ いいねできたのは {liked}/{needed} 件でした（押せる投稿が見つかりませんでした）")
        else:
            self.log(f"   ✅ いいねを {liked} 件しました。")

    def _open_task_challenge(self, d, title):
        """
        タスク画面の、タイトルが title の行の「チャレンジ」を押す。行に「チャレンジ」が無ければ（済み・受け取り待ち）False。
        ⚠️ どの行の「チャレンジ」も同じ部品・同じ文言。必ず行の中のボタンを押す（広告の行は守りが止める）。
        ⚠️ 心のこもった「いいね」と新規ユーザーのフォローは、ここから入った先でこなさないと数えられない（2026-10-12 本人）
        """
        self._open_task_center(d)

        def find_row(x):
            rows = [r for r in parse_task_rows(x, self._target_display) if r["title"] == title]
            return rows[0] if rows else None

        row = self._scroll_until(d, find_row, f"「{title}」の行")
        if row["button"] != TASK_BUTTON_CHALLENGE:
            return False
        self._tap_box(d, row["button_box"], f"「{title}」の「チャレンジ」")
        return True

    def _open_like_list(self, d, title):
        """心のこもった「いいね」の一覧を開く。行に「チャレンジ」が無ければ False"""
        if not self._open_task_challenge(d, title):
            return False
        # ⚠️ 題名は投稿より先に出る。投稿が出る前に読むと、空の一覧を送って「下まで来た」と誤る
        self._wait_for(d, lambda x, c: c.endswith(self.HEART_LIST_ACTIVITY)
                       and text_by_id(x, "tvTitle", self._target_display) == title
                       and find_by_id(x, "cvRoot", self._target_display), "心のこもった「いいね」の一覧の投稿")
        return True

    def _like_in_list(self, d, needed, state):
        """
        開いている一覧で、いいねできる投稿がなくなるまで押す。一覧の下まで来たら戻る（開き直しは呼び出し側）。
        ⚠️ 下まで来たかは、送っても一覧が動かないことで見分ける。「送っても新しい投稿が出ない」で見分けると、
           画像付きの縦に長い投稿の途中でも下まで来たと誤る（1回の送りは投稿1件より短い）。
           2026-10-13 本人: ほとんど送っていないのに「いいねできたのは…件」と出た
           （前の作りは、その数え方に加えて、いいねした後に数え直していなかった）
        """
        stuck, scrolls, before_scroll = 0, 0, None
        while state["liked"] < needed and state["attempts"] < needed + 20:
            xml, _ = self._read_screen(d)
            if before_scroll is not None:
                # 送った直後の画面。送る前と同じなら、一覧が動いていない
                same = feed_list_signature(xml, self._target_display) == before_scroll
                stuck = stuck + 1 if same else 0
                before_scroll = None
            targets = find_feed_like_targets(xml, self._target_display)
            candidates = [t for t in targets if t["key"] not in state["tried"] and t["count"] is not None]
            if not candidates:
                if stuck >= self.LIKE_LIST_STUCK_SCROLLS or scrolls >= self.MAX_LIKE_SCROLLS:
                    return
                before_scroll = feed_list_signature(xml, self._target_display)
                self._scroll_down(d)
                scrolls += 1
                continue
            target = candidates[0]
            state["tried"].add(target["key"])
            state["attempts"] += 1
            self._tap_box(d, target["like_box"], "ハート")
            after = self._find_like_target(d, target["key"])
            if after is not None and after["count"] == target["count"] + 1:
                state["liked"] += 1
                self.log(f"   ❤️ いいね {state['liked']}/{needed}")
            elif after is not None and after["count"] == target["count"] - 1:
                # いいね済みの投稿だった。押したことで取り消したので、もう一度押して元に戻す
                self._tap_box(d, after["like_box"], "ハート（元に戻す）")
                again = self._find_like_target(d, target["key"])
                if again is None or again["count"] != target["count"]:
                    raise TaskStop("いいね済みの投稿のいいねを取り消してしまい、元に戻せたか確かめられませんでした。"
                                   "一覧を確かめてください。")
                self.log("   ↩️ いいね済みの投稿だったので、元に戻しました（数えません）")
            else:
                self.log("   ? いいね数の変わり方を確かめられなかった投稿がありました（数えません）")
            time.sleep(self.LIKE_INTERVAL_SECONDS)

    def _find_like_target(self, d, key):
        """押した直後の画面で、同じ投稿（名前と時刻の組）を探し直す。位置がずれるため"""
        xml, _ = self._read_screen(d)
        for target in find_feed_like_targets(xml, self._target_display):
            if target["key"] == key:
                return target
        return None

    def _do_follow(self, d, row):
        """
        新規ユーザーを1人フォローする。⚠️ 行の「チャレンジ」から入った先でフォローしないと数えられない
        （2026-10-12 本人。実機の通しで、ホームのタイムラインからのフォローは 0/1回 のままだった）。
        フォローしたらすぐ外す（本人の希望）。外せない画面なら、フォローしたままにして知らせる。

        ⚠️ 「チャレンジ」の先の画面はまだ見ていない（調べた日はもう受け取り待ちで「チャレンジ」が無かった）。
           特定の画面に決め打ちせず、開いた画面の「フォロー」(btnFollow) を探す。押してよい画面の一覧に無い画面なら、
           守りが何も押さずに止めて、画面の名前を知らせる（その名前を TASK_KNOWN_ACTIVITIES に足せば動く）。
        """
        title = row["title"]
        if not self._open_task_challenge(d, title):
            return
        disp = lambda: self._target_display
        xml, _ = self._wait_for(d, lambda x, c: find_by_id(x, "btnFollow", disp(), text="フォロー"),
                                "「フォロー」ボタンのある画面")
        following_before = len(find_by_id(xml, "btnFollow", disp(), text="フォロー中"))
        target = find_by_id(xml, "btnFollow", disp(), text="フォロー")[0]
        self._tap_box(d, target, "「フォロー」")
        # フォローできたか: 「フォロー中」が増えるか、押した「フォロー」が消える（ホームのタイムラインでは消えた）
        xml, _ = self._wait_for(
            d, lambda x, c: len(find_by_id(x, "btnFollow", disp(), text="フォロー中")) > following_before
            or target not in find_by_id(x, "btnFollow", disp(), text="フォロー"), "フォローの反映")
        self.log("   ✅ フォローしました。すぐに外します。")

        following = find_by_id(xml, "btnFollow", disp(), text="フォロー中")
        if len(following) <= following_before:
            self.log("   ⚠️ この画面ではフォローを外すボタンが出ないため、フォローしたままにしました")
            self._follow_left_on = True
            return
        # 押した「フォロー」に一番近い「フォロー中」が、いまフォローした人
        nearest = min(following, key=lambda b: abs(b[1] - target[1]) + abs(b[0] - target[0]))
        self._tap_box(d, nearest, "「フォロー中」")
        xml, _ = self._wait_for(d, lambda x, c: has_text(x, "フォローを外しますか", disp()), "解除の確認")
        boxes = find_by_text(xml, "確認", disp())
        self._tap_box(d, boxes[0] if boxes else None, "解除の「確認」")
        self._wait_for(d, lambda x, c: len(find_by_id(x, "btnFollow", disp(), text="フォロー中")) <= following_before,
                       "フォローの解除")
        self.log("   ✅ フォローを外しました。")

    # --- ラッキールーレット（タスクとは別） ---
    def _run_roulette(self, d):
        """無料の1回だけを回す。ポイントで回す・広告で回すボタンは、上の守りで押せないようにしてある"""
        self._minimize_voice_room_if_needed(d)
        xml = self._open_task_center(d)
        before = text_by_id(xml, "tvPoint", self._target_display)
        buttons = self._scroll_until(
            d, lambda x: find_point_shop_buttons(x, self._target_display), "「ポイントを使う」のカード")
        # ⚠️ カードの名前は画像で読めないので並び順（0番目）で開き、開いた画面で本当にルーレットか確かめる
        self._tap_box(d, buttons[0], "ルーレットのカード")
        self._wait_for(d, lambda x, c: c.endswith(self.ROULETTE_ACTIVITY)
                       and has_text(x, "ラッキールーレット", self._target_display), "ルーレットの画面")
        xml, _ = self._wait_for(
            d, lambda x, c: find_by_text(x, ROULETTE_FREE_LABEL, self._target_display)
            or has_text(x, "再チャレンジ", self._target_display), "ルーレットのボタンの表示")
        free = find_by_text(xml, ROULETTE_FREE_LABEL, self._target_display)
        if not free:
            self.log("ℹ️ 今日の無料の1回は、もう回してあります。")
            self._back(d)
            return None
        self._tap_box(d, free[0], "「今日の初回チャンス」")
        xml, _ = self._wait_for(
            d, lambda x, c: find_roulette_result_close(x, self._target_display)[0], "ルーレットの結果",
            timeout=self.ROULETTE_RESULT_WAIT_SECONDS)
        close, prize = find_roulette_result_close(xml, self._target_display)
        self.log(f"🎡 ルーレットの結果: {prize or '（景品の表示を読めませんでした）'}")
        self._tap_box(d, close, "結果の ×")
        self._wait_for(d, lambda x, c: not find_roulette_result_close(x, self._target_display)[0], "結果を閉じる")
        self._back(d)
        xml, _ = self._wait_for(d, lambda x, c: c.endswith(self.TASK_CENTER_ACTIVITY), "タスク画面に戻る")
        after = text_by_id(xml, "tvPoint", self._target_display)
        if before is not None and after is not None:
            self.log(f"   マイポイント: {before} → {after}")
        return None


# ====================================================
# 🖥️ 3. GUI (CustomTkinter)
# ====================================================
class App(ctk.CTk):
    def __init__(self):
        # ⚠️ 窓を作る前に名札を決める。後から決めても、作った窓はPythonの仲間として並んだまま
        if sys.platform.startswith("win"):
            try:
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
            except Exception:
                pass
        super().__init__()
        self.title(f"{APP_DISPLAY_NAME}  (v{APP_VERSION})")
        self.geometry("800x650")
        ctk.set_appearance_mode("Dark")
        self._apply_window_icon(self)

        self.db = DatabaseManager()
        # AI API のキー（DPAPI で暗号化して settings 表へ。設計書/05 の 3章）
        self.api_keys = ApiKeyStore(self.db)
        # 音声（段階2）。⚠️ 画面より先に作る（スマホ連携・クリップボードが読み上げを頼むことがあるため）
        # 宛先・声・音量は、合成・再生する時点で getter から読む（ワーカーのスレッドからは DB の値になる）
        self.tts_engines = {
            TTS_ENGINE_VOICEVOX: VoicevoxCompatibleEngine(
                TTS_ENGINE_VOICEVOX, self.get_voicevox_url, cache_size=MAX_SPEECH_WAV_CACHE),
            TTS_ENGINE_AIVISSPEECH: VoicevoxCompatibleEngine(
                TTS_ENGINE_AIVISSPEECH, self.get_aivisspeech_url, cache_size=MAX_SPEECH_WAV_CACHE),
        }
        self.audio_player = self._make_audio_player()
        # sounddevice の機材の一覧を読み直したら知らせる（いつ Windows の並びが変わったか、後で分かるように）
        mme.PORTAUDIO.on_refresh = lambda: self._post_to_ui(lambda: self.append_log(
            "🔄 Windowsの音の機材の並びが変わっていたので、機材の一覧を読み直しました。"))
        self.speech_service = SpeechService(
            synthesize=self.synthesize_voice_wav,
            # 用件に出力先が無ければ読み上げの出力先へ。AI の声は、応答のしかたが「ルームへ」なら読み上げの出力先、
            # それ以外は ""（PCの既定＝スピーカー）
            play=lambda wav, volume, cancel, device: self.audio_player.play(
                wav, volume, self.get_audio_output_device() if device is None else device, cancel),
            default_voice=self.get_speech_speaker_id,
            default_volume=self.get_speech_volume,
            on_event=self._on_speech_event,
            max_queue=MAX_SPEECH_QUEUE_SIZE)
        self.worker = AutoReplyWorker(self.db, self.append_log)
        # GRAVITYのタスク・ルーレット。⚠️ 監視(self.worker)と同時に動かさない（start_* の両方で弾く）
        self.task_worker = GravityTaskWorker(self.db, self.append_log, self._notify_gravity_job)
        self.updater = UpdateManager(self.db, self.append_log)

        # 自動アップデート用の状態。ダウンロードは1度に1つだけ走らせる
        self._update_staging_in_progress = False
        self._auto_update_after_id = None

        # 終了処理に入ったかどうか。繰り返し予約している処理を止めるのに使う
        self._closing = False
        self._pump_after_id = None

        # スマホ連携サーバー。UI構築時に状態を参照するため、先に作っておく
        self.phone_bridge = PhoneBridgeServer(
            self._on_phone_bridge_text, self.append_log,
            list_phrases=self._phone_bridge_phrases,
            save_phrase=self._on_phone_bridge_save_phrase,
            delete_phrase=self._on_phone_bridge_delete_phrase,
            analyze_text=self._on_phone_bridge_analyze,
            speak_query=self._on_phone_bridge_speak_query,
        )
        self._voicevox_process = None
        self._aivisspeech_process = None

        self.last_coords = self._load_last_coords()

        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.build_ui()
        self.append_log(f"[システム] アプリケーション起動 (v{APP_VERSION})")

        # 過去バージョンでたまった古いログを整理する（DBの肥大化対策）
        removed_logs = self.db.prune_logs()
        if removed_logs:
            self.append_log(f"🧹 古いログ{removed_logs}件を整理しました（最新{self.db.MAX_LOG_ROWS}件を保持）。")

        # 前回終了時に適用済みの準備物が残っていれば片付けてから、表示を最新にする
        if self.updater.read_pending_update() is None:
            self.updater.clear_pending_update()
        self._refresh_version_label()

        # 前回ONのままだった読み上げ関連の機能を復帰させる
        self.after(300, self._restore_speech_features)

        # 起動時に1回、以降はAUTO_UPDATE_CHECK_INTERVAL_HOURSごとに確認する
        # （バックグラウンド・失敗しても無視）
        self.after(1500, self._run_scheduled_update_check)

    def _restore_speech_features(self):
        """前回ONにしていたクリップボード監視・スマホ連携・VOICEVOX/AivisSpeech自動起動を再開する"""
        if self.db.get_setting("voicevox_autostart", "0") == "1":
            self.start_voicevox(silent=True)
        if self.db.get_setting("aivisspeech_autostart", "0") == "1":
            self.start_aivisspeech(silent=True)

        if self.clipboard_watch_var.get():
            self._clipboard_last_text = (self._read_clipboard_text() or "").strip()
            self._watch_clipboard()

        if self.phone_bridge_var.get():
            success, err = self.phone_bridge.start(self.get_phone_bridge_pin(), https=self.get_phone_bridge_https())
            if success:
                self.append_log(f"📱 スマホ連携を開始しました（{self.phone_bridge.get_url()}）。")
            else:
                self.phone_bridge_var.set(False)
                self.append_log(f"⚠️ スマホ連携を開始できませんでした: {err}")
            self._refresh_phone_bridge_info()

    # --- 座標の保存/読込 (settingsテーブルにJSON文字列で保持) ---
    def _load_last_coords(self):
        raw = self.db.get_setting("last_coords")
        if raw:
            try:
                coords = json.loads(raw)
                if isinstance(coords, list) and len(coords) == 4:
                    return tuple(coords)
            except Exception:
                pass
        return None

    def _save_last_coords(self, coords):
        self.db.save_setting("last_coords", json.dumps(list(coords)))

    # --- UI構築 ---
    def build_ui(self):
        self.tabview = ctk.CTkTabview(self)
        self.tabview.pack(fill="both", expand=True, padx=10, pady=10)

        self.tab_main = self.tabview.add("メイン")
        # 2026-12-10 本人「キーワード設定の表記をキーワードに」「手入力送信を別枠でキーワード設定とタイマーの間に」
        self.tab_keywords = self.tabview.add("キーワード")
        self.tab_manual = self.tabview.add("手入力送信")
        self.tab_timer = self.tabview.add("タイマー")
        self.tab_speech = self.tabview.add("読み上げ")
        self.tab_agent = self.tabview.add("AI")
        self.tab_settings = self.tabview.add("設定")
        widen_tab_buttons(self.tabview)

        self.build_main_tab()
        self.build_keywords_tab()
        self.build_manual_tab()
        self.build_timer_tab()
        self.build_speech_tab()
        self.build_agent_tab()      # ⚠️ 読み上げタブの後（伝言板 _ui_queue は読み上げタブで作る）
        self.build_settings_tab()

    # --- メインタブ ---
    # ダイアログにアイコンを付け直すまでの時間（ミリ秒）。下の _apply_window_icon を参照
    ICON_REAPPLY_MS = 400

    @staticmethod
    def _apply_window_icon(window):
        """
        窓（本体・ダイアログ）にアプリのアイコンを付ける。ダイアログは作った直後にここを呼ぶこと。

        ⚠️ CustomTkinterは窓を作ってから0.2秒後に、自分の既定のアイコンで上書きする（5.2.2で確認）。
          ・本体の窓(CTk): 先に iconbitmap を呼んだ窓には上書きしない → すぐ付ければ足りる
          ・ダイアログ(CTkToplevel): 目印を見ずに無条件で上書きする → 上書きの後にもう一度付ける
        Tkの「既定のアイコン」の指定も、この上書きに負けるので使えない。
        """
        path = find_app_icon()
        if not path:
            return

        def apply():
            try:
                window.iconbitmap(path)
            except Exception:
                pass   # 付け直す前に窓が閉じられた場合など

        apply()
        try:
            window.after(App.ICON_REAPPLY_MS, apply)
        except Exception:
            pass

    def build_main_tab(self):
        btn_frame = ctk.CTkFrame(self.tab_main, fg_color="transparent")
        btn_frame.pack(fill="x", pady=10)

        self.start_btn = ctk.CTkButton(
            btn_frame, text="▶ 範囲選択して開始", fg_color="#1f6aa5", hover_color="#144870",
            command=self.start_monitoring
        )
        self.start_btn.pack(side="left", padx=5, expand=True, fill="x")

        # GRAVITYの音声ルームなら、チャット欄の枠(rvMessages)を自動で監視範囲にする（2026-10-15）
        self.start_auto_btn = ctk.CTkButton(
            btn_frame, text="▶ チャット欄で自動開始", fg_color="#7a4fb5", hover_color="#5a3a86",
            command=lambda: self.start_monitoring(auto=True)
        )
        self.start_auto_btn.pack(side="left", padx=5, expand=True, fill="x")

        self.start_prev_btn = ctk.CTkButton(
            btn_frame, text="▶ 前回の範囲で開始", fg_color="green", hover_color="darkgreen",
            command=lambda: self.start_monitoring(use_last=True),
            state="normal" if self.last_coords else "disabled"
        )
        self.start_prev_btn.pack(side="left", padx=5, expand=True, fill="x")

        self.stop_btn = ctk.CTkButton(
            btn_frame, text="■ 停止", fg_color="red", hover_color="darkred",
            command=self.stop_monitoring, state="disabled"
        )
        self.stop_btn.pack(side="left", padx=5, expand=True, fill="x")

        # GRAVITYのタスク・ルーレット。タスクとルーレットは別の仕事なのでボタンも分ける（本人の指定）
        job_frame = ctk.CTkFrame(self.tab_main, fg_color="transparent")
        job_frame.pack(fill="x", pady=(0, 10))

        self.daily_task_btn = ctk.CTkButton(
            job_frame, text="📋 タスクをこなす", fg_color="#8a6418", hover_color="#644810",
            command=lambda: self.start_gravity_job(GravityTaskWorker.JOB_TASKS)
        )
        self.daily_task_btn.pack(side="left", padx=5, expand=True, fill="x")

        self.roulette_btn = ctk.CTkButton(
            job_frame, text="🎡 ルーレットを回す（無料の1回）", fg_color="#6a3f8a", hover_color="#4b2c63",
            command=lambda: self.start_gravity_job(GravityTaskWorker.JOB_ROULETTE)
        )
        self.roulette_btn.pack(side="left", padx=5, expand=True, fill="x")

        self.gravity_job_stop_btn = ctk.CTkButton(
            job_frame, text="■ 中止", fg_color="red", hover_color="darkred",
            command=self.stop_gravity_job, state="disabled"
        )
        self.gravity_job_stop_btn.pack(side="left", padx=5, expand=True, fill="x")

        # キーワード自動返信のON/OFF（2026-12-10 本人「キーワード自動返信のオンオフをメインでできるように」。前はキーワード設定タブにあった）
        self.auto_reply_switch, self.auto_reply_hint = self._build_auto_reply_switch(self.tab_main)
        self._refresh_auto_reply_hint()

        # スクロール系オプション（ログ表示欄／エミュレータ本体、それぞれ独立）
        scroll_opts_frame = ctk.CTkFrame(self.tab_main, fg_color="transparent")
        scroll_opts_frame.pack(anchor="e", padx=15, pady=(0, 5))

        self.auto_scroll_var = ctk.BooleanVar(value=True)
        self.auto_scroll_chk = ctk.CTkCheckBox(
            scroll_opts_frame, text="ログを自動スクロール", variable=self.auto_scroll_var
        )
        self.auto_scroll_chk.pack(side="left", padx=(0, 15))

        emulator_scroll_default = self.db.get_setting("emulator_auto_scroll", "1") == "1"
        self.emulator_auto_scroll_var = ctk.BooleanVar(value=emulator_scroll_default)
        self.emulator_auto_scroll_chk = ctk.CTkCheckBox(
            scroll_opts_frame, text="エミュレータを自動スクロール",
            variable=self.emulator_auto_scroll_var,
            command=self.on_emulator_auto_scroll_toggle
        )
        self.emulator_auto_scroll_chk.pack(side="left")

        # 自動スクロールの速さ（間隔・なぞる速さ）。保存すると、監視中でも数秒で効く（2026-11-12 本人）。
        # なぞる速さは選ぶ形（2026-11-14 本人「スクロールの速度設定できるようにしてほしい」。秒の数を入れる形では、
        # 「2秒かけてなぞる」＝いちばん遅いなぞり方が保存されていた。数が大きいほど速いと取り違えやすかった）
        scroll_speed_frame = ctk.CTkFrame(self.tab_main, fg_color="transparent")
        scroll_speed_frame.pack(anchor="e", padx=15, pady=(0, 5))
        interval, swipe = load_scroll_settings(self.db)
        ctk.CTkLabel(scroll_speed_frame, text="エミュレータの自動スクロール:").pack(side="left", padx=(0, 6))
        self.scroll_interval_entry = ctk.CTkEntry(scroll_speed_frame, width=55)
        self.scroll_interval_entry.insert(0, format_seconds_setting(interval))
        self.scroll_interval_entry.pack(side="left")
        ctk.CTkLabel(scroll_speed_frame, text="秒ごとに、なぞる速さ").pack(side="left", padx=(4, 6))
        self.scroll_swipe_menu = ctk.CTkOptionMenu(
            scroll_speed_frame, values=[name for name, _ in SCROLL_SWIPE_CHOICES], width=150,
            command=self.on_scroll_swipe_selected
        )
        self.scroll_swipe_menu.set(scroll_swipe_label(swipe))
        self.scroll_swipe_menu.pack(side="left", padx=(0, 10))
        ctk.CTkButton(
            scroll_speed_frame, text="💾 保存", width=70, command=self.save_emulator_scroll_settings
        ).pack(side="left")
        self.scroll_interval_entry.bind("<Return>", lambda event: self.save_emulator_scroll_settings())
        self.scroll_interval_entry.bind("<Button-3>", self._show_entry_context_menu)

        # アップデート関連（バージョン表示 + 手動確認ボタン）
        update_frame = ctk.CTkFrame(self.tab_main, fg_color="transparent")
        update_frame.pack(fill="x", padx=15, pady=(0, 5))

        self.version_label = ctk.CTkLabel(update_frame, text=f"バージョン: v{APP_VERSION}", text_color="gray")
        self.version_label.pack(side="left")

        self.update_check_btn = ctk.CTkButton(
            update_frame, text="🔄 アップデート確認", width=140,
            fg_color="#555555", hover_color="#3a3a3a",
            command=lambda: self.check_for_updates(silent=False)
        )
        self.update_check_btn.pack(side="right")

        ctk.CTkButton(
            update_frame, text="📋 ログをコピー", width=130,
            fg_color="#555555", hover_color="#3a3a3a",
            command=self.copy_all_log
        ).pack(side="right", padx=(0, 5))

        # ログは1つにまとめて、種類で絞って見せる（2026-10-23 本人「ログの統合して欲しい」→「1つにまとめる」）
        self.unified_log = UnifiedLog()
        log_filter_row = ctk.CTkFrame(self.tab_main, fg_color="transparent")
        log_filter_row.pack(fill="x", padx=15, pady=(0, 0))
        ctk.CTkLabel(log_filter_row, text="ログの表示:").pack(side="left", padx=(0, 6))
        self.log_filter_var = ctk.StringVar(value="すべて")
        ctk.CTkSegmentedButton(log_filter_row, values=list(LOG_FILTER_KINDS), variable=self.log_filter_var,
                               command=self.on_log_filter_changed).pack(side="left")
        ctk.CTkLabel(log_filter_row, text="（🤖 で始まる行は AI の判断のログ。AIタブにも出ます）", text_color="gray").pack(
            side="left", padx=(8, 0))
        self.log_textbox = ctk.CTkTextbox(self.tab_main, state="disabled")
        self.log_textbox.pack(fill="both", expand=True, padx=10, pady=10)

        # ログは読み取り専用なので、キーワード欄の右クリックメニュー（切り取り・貼り付けを含む）
        # ではなく、コピー用の専用メニューを用意する
        self.log_context_menu = tk.Menu(self, tearoff=0)
        self.log_context_menu.add_command(label="コピー", command=self.copy_log_selection)
        self.log_context_menu.add_command(label="すべて選択", command=self.select_all_log)
        self.log_context_menu.add_separator()
        self.log_context_menu.add_command(label="ログ全体をコピー", command=self.copy_all_log)
        self.log_context_menu.add_separator()
        self.log_context_menu.add_command(label="表示を消去", command=self.clear_log_display)

        self.log_textbox.bind("<Button-3>", self._show_log_context_menu)
        # TkのTextでは Ctrl+A が「行頭へ移動」なので、全選択として割り当て直す
        for seq in ("<Control-a>", "<Control-A>"):
            self.log_textbox.bind(seq, lambda e: (self.select_all_log(), "break")[1])

    # --- キーワード自動返信のスイッチ（メインタブ・手入力送信タブ） ---
    def _build_auto_reply_switch(self, parent):
        """
        キーワード自動返信のON/OFFのスイッチを parent の上に1行で置き、(スイッチ, 横に添える説明のラベル) を返す。
        メインタブと手入力送信タブの2か所に置き、どちらも同じ変数(auto_reply_var)につなぐ（どちらで切り替えても両方に出る）。
        2026-12-10 本人「キーワード自動返信のオンオフをメインでできるように」。前はキーワード設定タブにあった。
        ⚠️ OFFにしてもセット/ペアごとの☑は書き換えない。OFFの間だけ
        「有効キーワードが0件」として扱うので、ONに戻せば以前の組み合わせが
        そのまま復活する。フラグを直接消すと、戻すときに元の状態が分からなくなる。
        """
        if getattr(self, "auto_reply_var", None) is None:
            self.auto_reply_var = ctk.BooleanVar(
                value=self.db.get_setting(KEYWORD_AUTO_REPLY_SETTING, "1") == "1"
            )
        frame = ctk.CTkFrame(parent, fg_color="transparent")
        frame.pack(fill="x", padx=10, pady=(0, 5))
        switch = ctk.CTkSwitch(
            frame, text="キーワード自動返信", variable=self.auto_reply_var,
            command=self.on_auto_reply_toggle
        )
        switch.pack(side="left", padx=(5, 10))
        hint = ctk.CTkLabel(frame, text="", text_color="gray")
        hint.pack(side="left")
        return switch, hint

    # --- キーワードタブ ---
    def build_keywords_tab(self):
        # --- セット選択・管理エリア ---
        set_frame = ctk.CTkFrame(self.tab_keywords, fg_color="transparent")
        set_frame.pack(fill="x", padx=10, pady=(10, 5))

        ctk.CTkLabel(set_frame, text="セット:").pack(side="left", padx=(0, 5))

        self.keyword_set_var = ctk.StringVar(value="")
        self.keyword_set_menu = ctk.CTkOptionMenu(
            set_frame, variable=self.keyword_set_var, values=[""],
            command=self.on_keyword_set_selected, width=200
        )
        self.keyword_set_menu.pack(side="left", padx=(0, 10))

        self.keyword_set_enabled_var = ctk.BooleanVar(value=True)
        self.keyword_set_enabled_chk = ctk.CTkCheckBox(
            set_frame, text="このセットを有効にする",
            variable=self.keyword_set_enabled_var,
            command=self.on_keyword_set_enabled_toggle
        )
        self.keyword_set_enabled_chk.pack(side="left", padx=(0, 15))

        ctk.CTkButton(set_frame, text="＋新規", width=70,
                      command=self.create_new_keyword_set).pack(side="left", padx=3)
        ctk.CTkButton(set_frame, text="✏️名前変更", width=90,
                      command=self.rename_current_keyword_set).pack(side="left", padx=3)
        ctk.CTkButton(set_frame, text="🗑️セット削除", width=100, fg_color="red", hover_color="darkred",
                      command=self.delete_current_keyword_set).pack(side="left", padx=3)

        # ⚠️ 1行を短くしておく（本人の窓の幅 809px では、長い1行は両端が切れて読めなかった）
        ctk.CTkLabel(
            self.tab_keywords,
            text="選んだセットのペアを一覧から選んで直すか、新しく入力して追加します。\n"
                 "ダブルクリック（または「🔀 有効/無効 切替」）で、ペアごとにオン(☑)／オフ(☐)。\n"
                 "同じ検知ワードが複数の有効なセットにあるときは、後から有効にしたセットを使います。",
            justify="left"
        ).pack(padx=15, pady=(5, 5), anchor="w")

        # ⚠️ 一覧は伸ばさない（高さはペアの数に合わせる。KEYWORD_LIST_MIN_ROWS）
        list_frame = ctk.CTkFrame(self.tab_keywords, fg_color="transparent")
        list_frame.pack(padx=10, pady=5, fill="x")

        # CTkにはリストボックスが無いため、標準tkinter Listboxを埋め込む。
        # exportselection=False: 既定のままだと、下の検知ワード欄・返信ワード欄で文字を選択した
        # 瞬間にこの一覧の選択が外れてしまう（Tkは選択をアプリ内で1つしか保持しないため）。
        # ペアを選んでから返信ワードをコピーし、そのあと「削除」を押すと
        # 「未選択です」と言われる、という分かりにくい挙動になっていた。
        # bd=6・relief="flat": 背景と同じ色の縁を内側の余白として使う（Listbox には余白の指定が無い）
        self.keyword_listbox = tk.Listbox(list_frame, font=("", 11), bg=KEYWORD_LIST_BG, fg="#dce4ee",
                                           selectbackground="#1f6aa5", highlightthickness=0, bd=6, relief="flat",
                                           exportselection=False, height=KEYWORD_LIST_MIN_ROWS)
        # スクロールバーは、ペアが KEYWORD_LIST_MAX_ROWS を超えて一覧に収まらないときだけ出す（refresh_keyword_listbox）
        # height を小さくしておく: 既定(200)のままだと、出したときに一覧がその高さまで引き伸ばされ、行数の上限が効かない
        self.keyword_list_scroll = ctk.CTkScrollbar(list_frame, command=self.keyword_listbox.yview, height=20)
        self.keyword_listbox.config(yscrollcommand=self.keyword_list_scroll.set)
        self.keyword_listbox.pack(side="left", fill="both", expand=True, padx=(5, 0), pady=5)
        self.keyword_listbox.bind("<<ListboxSelect>>", self.on_keyword_select)
        self.keyword_listbox.bind("<Double-Button-1>", self.toggle_selected_keyword_enabled)

        edit_frame = ctk.CTkFrame(self.tab_keywords, fg_color="transparent")
        edit_frame.pack(fill="x", padx=10, pady=10)

        ctk.CTkLabel(edit_frame, text="検知ワード:").grid(row=0, column=0, sticky="e", padx=5, pady=5)
        self.trigger_entry = ctk.CTkEntry(edit_frame, width=300)
        self.trigger_entry.grid(row=0, column=1, padx=5, pady=5, sticky="w")

        # どこに出た文字に反応するか。お知らせの種類（［参加したとき］など）を選ぶと、検知ワードは打たなくてよい
        ctk.CTkLabel(edit_frame, text="対象:").grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.keyword_target_var = ctk.StringVar(value=KEYWORD_TARGET_LABELS[KEYWORD_TARGET_ANY])
        self.keyword_target_menu = ctk.CTkOptionMenu(
            edit_frame, variable=self.keyword_target_var, values=list(KEYWORD_TARGET_LABELS.values()),
            command=self.on_keyword_target_selected, width=300
        )
        self.keyword_target_menu.grid(row=1, column=1, padx=5, pady=5, sticky="w")

        # 返信ワードは複数行。中身の行数に合わせて欄の高さを変える（KEYWORD_REPLY_MIN_LINES〜MAX_LINES）。
        # ⚠️ 前は1行の欄(CTkEntry)で、8〜11行ある返信ワードも1行目しか見えなかった
        #    （2026-12-10 本人「入力欄の1行分しか見えてない…1〜7と表示されている場合、ちゃんとそれらも表示されるように」）
        ctk.CTkLabel(edit_frame, text="返信ワード:").grid(row=2, column=0, sticky="ne", padx=5, pady=(9, 5))
        entry_theme = ctk.ThemeManager.theme["CTkEntry"]
        self.reply_box = ctk.CTkTextbox(
            edit_frame, width=420, height=40, wrap="char", border_width=2,
            fg_color=entry_theme["fg_color"], border_color=entry_theme["border_color"]
        )
        self.reply_box.grid(row=2, column=1, padx=5, pady=5, sticky="w")
        for seq in ("<KeyRelease>", "<<Paste>>", "<<Cut>>", "<Configure>"):
            self.reply_box.bind(seq, lambda e: self.after_idle(self._fit_reply_box))

        ctk.CTkLabel(
            edit_frame,
            text="Enter で改行できます。\n"
                 f"{KEYWORD_NAME_PLACEHOLDER} と書くと、相手の名前に置き換えます（読めないときは空になります）。\n"
                 "「人の発言の本文だけ」「お知らせの行だけ」と［…したとき］は、チャット欄を\n"
                 "行ごとに読んで判断します（人の名前・席番号・広告などには反応しません）。",
            justify="left", text_color="gray"
        ).grid(row=3, column=1, padx=5, pady=(0, 5), sticky="w")

        # 検知ワード・返信ワード欄で、他アプリからコピーした文字列を貼り付けたり
        # 入力済みの文字列をコピーしたりできるよう、右クリックメニューを用意する
        self.entry_context_menu = tk.Menu(self, tearoff=0)
        self.entry_context_menu.add_command(label="切り取り", command=lambda: self._entry_menu_action("cut"))
        self.entry_context_menu.add_command(label="コピー", command=lambda: self._entry_menu_action("copy"))
        self.entry_context_menu.add_command(label="貼り付け", command=lambda: self._entry_menu_action("paste"))
        self.entry_context_menu.add_separator()
        self.entry_context_menu.add_command(label="全て選択", command=lambda: self._entry_menu_action("select_all"))

        for entry_widget in (self.trigger_entry, self.reply_box):
            entry_widget.bind("<Button-3>", self._show_entry_context_menu)

        kw_btn_frame = ctk.CTkFrame(edit_frame, fg_color="transparent")
        kw_btn_frame.grid(row=4, column=1, pady=10, sticky="w")

        ctk.CTkButton(kw_btn_frame, text="➕ 追加 / 更新", command=self.add_or_update_keyword, width=120).pack(side="left", padx=5)
        ctk.CTkButton(kw_btn_frame, text="🔀 有効/無効 切替", command=self.toggle_selected_keyword_enabled,
                      width=140).pack(side="left", padx=5)
        ctk.CTkButton(kw_btn_frame, text="🗑️ 削除", fg_color="red", hover_color="darkred",
                      command=self.delete_keyword, width=80).pack(side="left", padx=5)

        self.refresh_keyword_set_menu(select_set_id=None)

    def _get_reply_text(self):
        """返信ワードの欄の文字（最後に Tk が足す改行は含めない）"""
        return self.reply_box.get("1.0", "end-1c")

    def _set_reply_text(self, text):
        """返信ワードの欄の文字を入れ替え、高さを中身に合わせる"""
        self.reply_box.delete("1.0", "end")
        if text:
            self.reply_box.insert("1.0", text)
        self.after_idle(self._fit_reply_box)

    def _fit_reply_box(self):
        self._fit_textbox_height(self.reply_box, KEYWORD_REPLY_MIN_LINES, KEYWORD_REPLY_MAX_LINES)

    def _fit_textbox_height(self, box, min_lines, max_lines):
        """
        CTkTextbox の高さを、中身の表示行数（折り返しを含む）に合わせる。max_lines を超えたら、その高さで止めて中でスクロールする。
        ⚠️ 中身の高さ（実際の画素）と、今見えている高さの差だけ直す。CTk の height は拡大率(125%など)をかける前の値で、
           内側の余白も CTk が足すので、行の高さから直接は計算しない。
        """
        inner = getattr(box, "_textbox", None)
        try:
            if inner is None or not box.winfo_exists():
                return
            if inner.winfo_height() <= 1:
                return              # まだ並べ終わっていない（並んだら <Configure> でもう一度呼ばれる）
            # 文字が並ぶところの高さ（tk.Text の縁・上下の余白を除く。除かないと最後の行が少し欠ける）
            inset = 2 * sum(int(float(inner.cget(name))) for name in ("borderwidth", "highlightthickness", "pady"))
            visible = inner.winfo_height() - inset
            line = tkfont.Font(font=inner.cget("font")).metrics("linespace")
            content = text_count(inner, "update", "ypixels")
            want = max(line * min_lines, min(content, line * max_lines))
            if abs(want - visible) < 2:
                return
            desired = float(box.cget("height"))
            scale = box.winfo_height() / desired if desired > 0 else 1.0
            box.configure(height=max(1, round(desired + (want - visible) / max(scale, 0.1))))
        except (tk.TclError, ValueError):
            pass

    # --- 手入力送信タブ ---
    def build_manual_tab(self):
        """
        手入力送信（Windowsでコピーした文をそのままエミュレータへ）。
        2026-12-10 本人「手入力送信やその関連機能を別枠でキーワード設定とタイマーの間で」。前はキーワード設定タブの下にあった。
        ⚠️ 前は「自動返信のスイッチと同じタブに置く。手で送る直前に自動返信を切る、という操作が必ずセットになるため、
           別タブに離すと片方を忘れて自分の発言と自動返信が混ざる」としていた。スイッチはメインタブへ移したので、
           ここにも同じスイッチを置く（同じ変数につながっている）。
        """
        self.manual_auto_reply_switch, note = self._build_auto_reply_switch(self.tab_manual)
        note.configure(text="（メインタブのスイッチと同じです。手で送るあいだ自動返信を止めたいときに）")

        manual_frame = ctk.CTkFrame(self.tab_manual)
        manual_frame.pack(fill="both", expand=True, padx=10, pady=(5, 10))

        manual_header = ctk.CTkFrame(manual_frame, fg_color="transparent")
        manual_header.pack(fill="x", padx=8, pady=(6, 0))

        ctk.CTkLabel(
            manual_header, text="手入力送信", font=ctk.CTkFont(weight="bold")
        ).pack(side="left")

        self.manual_send_hint = ctk.CTkLabel(
            manual_header, text="監視を開始すると送れます。", text_color="gray"
        )
        self.manual_send_hint.pack(side="left", padx=(8, 0))

        self.manual_send_all_btn = ctk.CTkButton(
            manual_header, text="📨 まとめて送信", width=140,
            command=self.send_manual_all, state="disabled"
        )
        self.manual_send_all_btn.pack(side="right")

        ctk.CTkButton(
            manual_header, text="＋欄を追加", width=90,
            fg_color="#555555", hover_color="#3a3a3a",
            command=self.add_manual_send_box
        ).pack(side="right", padx=(0, 5))

        # 1通あたりの上限。GRAVITY側の制限に合わせて利用者が決める
        limit_row = ctk.CTkFrame(manual_frame, fg_color="transparent")
        limit_row.pack(fill="x", padx=8, pady=(4, 0))

        ctk.CTkLabel(limit_row, text="1通あたりの上限:").pack(side="left")
        self.manual_limit_entry = ctk.CTkEntry(limit_row, width=60, justify="center")
        self.manual_limit_entry.insert(0, str(self.get_manual_char_limit()))
        self.manual_limit_entry.pack(side="left", padx=(5, 3))
        self.manual_limit_entry.bind("<FocusOut>", lambda e: self.save_manual_char_limit())
        self.manual_limit_entry.bind("<Return>", lambda e: self.save_manual_char_limit(log=True))
        self.manual_limit_entry.bind("<Button-3>", self._show_entry_context_menu)
        ctk.CTkLabel(limit_row, text="文字").pack(side="left")
        ctk.CTkLabel(
            limit_row, text="（超えた欄は赤くなります。超えたままではまとめて送信できません）",
            text_color="gray"
        ).pack(side="left", padx=(8, 0))

        # 入力欄の並び。欄を増やしてもタブの縦幅が膨らまないよう、ここだけスクロールする
        self.manual_boxes_frame = ctk.CTkScrollableFrame(
            manual_frame, height=175, fg_color="transparent"
        )
        # 窓の余った高さはここへ回す（それぞれの欄は、中身の行数に合わせて高さが変わる。_fit_manual_box）
        self.manual_boxes_frame.pack(fill="both", expand=True, padx=8, pady=(4, 8))

        self.manual_boxes = []
        for _ in range(self.get_manual_box_count()):
            self._create_manual_send_box(save=False)

    # --- キーワードセット管理 ---
    def refresh_keyword_set_menu(self, select_set_id=None):
        """
        セット選択プルダウンの中身をDBの最新状態に合わせて更新する。
        select_set_idを指定すると、そのセットを選択状態にする（省略時は現在の選択を維持、それも無ければ先頭）。
        """
        sets = self.db.get_keyword_sets()
        self._keyword_sets_cache = sets  # 名前⇔id変換用に保持

        if not sets:
            # 万一セットが1つも無い状態（削除しすぎた等）になった場合はデフォルトを作り直す
            self.db.create_keyword_set("デフォルト")
            sets = self.db.get_keyword_sets()
            self._keyword_sets_cache = sets

        names = [s["name"] for s in sets]
        self.keyword_set_menu.configure(values=names)

        target_id = select_set_id
        if target_id is None:
            # 現在選択中のセット名がまだ存在するなら維持、無ければ先頭のセットにする
            current_name = self.keyword_set_var.get()
            current_set = next((s for s in sets if s["name"] == current_name), None)
            target_id = current_set["id"] if current_set else sets[0]["id"]

        target_set = next((s for s in sets if s["id"] == target_id), sets[0])
        self.keyword_set_var.set(target_set["name"])
        self.current_keyword_set_id = target_set["id"]
        self.keyword_set_enabled_var.set(target_set["enabled"])

        self.refresh_keyword_listbox()

    def on_keyword_set_selected(self, selected_name):
        selected_set = next((s for s in self._keyword_sets_cache if s["name"] == selected_name), None)
        if not selected_set:
            return
        self.current_keyword_set_id = selected_set["id"]
        self.keyword_set_enabled_var.set(selected_set["enabled"])
        self.trigger_entry.delete(0, tk.END)
        self._set_reply_text("")
        self.refresh_keyword_listbox()

    def on_keyword_set_enabled_toggle(self):
        enabled = self.keyword_set_enabled_var.get()
        success, err = self.db.set_keyword_set_enabled(self.current_keyword_set_id, enabled)
        if success:
            state_text = "有効" if enabled else "無効"
            set_name = self.keyword_set_var.get()
            self.append_log(f"⚙️ セット「{set_name}」を{state_text}にしました。")
            if enabled:
                # 同じ検知ワードがほかの有効なセットにもあれば、後から有効にしたこのセットのペアを使う（DatabaseManager.set_keyword_set_enabled）
                overrides = self.db.get_keyword_overrides(self.current_keyword_set_id)
                if overrides:
                    others = "・".join(f"「{name}」" for name in dict.fromkeys(name for name, _ in overrides))
                    self.append_log(f"💡 同じ検知ワードのペア（{len(overrides)}件）が、有効なセット{others}にもあります。"
                                    f"後から有効にした「{set_name}」の返信を使います。")
            self.refresh_keyword_set_menu(select_set_id=self.current_keyword_set_id)
        else:
            messagebox.showerror("エラー", f"セットの有効/無効切り替えに失敗しました。\n\n詳細: {err}")

    def create_new_keyword_set(self):
        dialog = ctk.CTkInputDialog(text="新しいセットの名前を入力してください:", title="新規セット作成")
        name = dialog.get_input()
        if not name:
            return
        success, err, new_id = self.db.create_keyword_set(name)
        if success:
            self.append_log(f"✅ セット「{name.strip()}」を作成しました。")
            self.refresh_keyword_set_menu(select_set_id=new_id)
        else:
            messagebox.showerror("作成エラー", err)

    def rename_current_keyword_set(self):
        current_name = self.keyword_set_var.get()
        dialog = ctk.CTkInputDialog(text=f"「{current_name}」の新しい名前を入力してください:", title="セット名を変更")
        new_name = dialog.get_input()
        if not new_name:
            return
        success, err = self.db.rename_keyword_set(self.current_keyword_set_id, new_name)
        if success:
            self.append_log(f"✅ セット名を「{current_name}」→「{new_name.strip()}」に変更しました。")
            self.refresh_keyword_set_menu(select_set_id=self.current_keyword_set_id)
        else:
            messagebox.showerror("変更エラー", err)

    def delete_current_keyword_set(self):
        if len(self._keyword_sets_cache) <= 1:
            messagebox.showwarning("削除できません", "最後の1セットは削除できません。少なくとも1つのセットが必要です。")
            return

        current_name = self.keyword_set_var.get()
        keyword_count = len(self.db.get_keywords_in_set(self.current_keyword_set_id))
        if not messagebox.askyesno(
            "確認",
            f"セット「{current_name}」を削除します。\n"
            f"このセットに含まれるキーワード({keyword_count}件)も一緒に削除されます。\n\n"
            "よろしいですか？"
        ):
            return

        success, err = self.db.delete_keyword_set(self.current_keyword_set_id)
        if success:
            self.append_log(f"🗑️ セット「{current_name}」を削除しました。")
            self.refresh_keyword_set_menu(select_set_id=None)
        else:
            messagebox.showerror("削除エラー", err)

    def _show_entry_context_menu(self, event):
        # 右クリックされたウィジェットにフォーカスを移してから、そのウィジェットを対象にメニューを開く
        widget = event.widget
        widget.focus_set()
        self._entry_menu_target = widget
        self.entry_context_menu.tk_popup(event.x_root, event.y_root)

    def _entry_menu_action(self, action):
        widget = getattr(self, "_entry_menu_target", None)
        if widget is None:
            return
        try:
            if action == "cut":
                widget.event_generate("<<Cut>>")
            elif action == "copy":
                widget.event_generate("<<Copy>>")
            elif action == "paste":
                widget.event_generate("<<Paste>>")
            elif action == "select_all":
                # 読み上げ欄は複数行のText、キーワード欄は1行のEntryで、全選択の方法が違う
                if hasattr(widget, "tag_add") and hasattr(widget, "index"):
                    widget.tag_add("sel", "1.0", "end-1c")
                    widget.mark_set("insert", "end-1c")
                    return
                try:
                    widget.select_range(0, "end")
                    widget.icursor("end")
                except AttributeError:
                    # CTkEntryのバージョン差異で直接メソッドが無い場合、内部のtk.Entryを使う
                    inner_entry = getattr(widget, "_entry", None)
                    if inner_entry is not None:
                        inner_entry.select_range(0, "end")
                        inner_entry.icursor("end")
        except Exception:
            pass

    def _refresh_auto_reply_hint(self):
        """メインタブのスイッチの効き方を言葉で添える（キーワードタブの☑との関係が見ただけでは分からないため）"""
        hint = getattr(self, "auto_reply_hint", None)
        if hint is None:
            return
        if self.auto_reply_var.get():
            hint.configure(text="キーワードタブの ☑ のペアが一致したら自動で返信します。")
        else:
            hint.configure(text="OFFの間は自動で返信しません（キーワードタブの☑はそのまま保たれます）。")

    def on_auto_reply_toggle(self):
        """キーワード自動返信のON/OFF。監視は止めず、自動での送信だけを切る"""
        value = "1" if self.auto_reply_var.get() else "0"
        self.db.save_setting(KEYWORD_AUTO_REPLY_SETTING, value)
        self._refresh_auto_reply_hint()
        if value == "1":
            self.append_log("⚙️ キーワード自動返信を ON にしました。")
        else:
            self.append_log("⚙️ キーワード自動返信を OFF にしました。（画面の読み取りと手入力送信は続きます）")

    # --- 手入力送信 ---
    # 上限を超えた欄を示す色。通常時の枠は目立たせない
    MANUAL_OVER_COLOR = "#e05555"
    MANUAL_NORMAL_BORDER = "#4a4a4a"

    def get_manual_box_count(self):
        """入力欄をいくつ出すか。壊れた値が保存されていても必ず1以上を返す"""
        try:
            count = int(normalize_number_text(
                self.db.get_setting(MANUAL_SEND_BOX_COUNT_SETTING, str(MANUAL_SEND_DEFAULT_BOXES))))
        except (TypeError, ValueError):
            count = MANUAL_SEND_DEFAULT_BOXES
        return max(1, min(count, AutoReplyWorker.MAX_MANUAL_QUEUE))

    def get_manual_char_limit(self):
        """1通あたりの上限文字数。0以下なら上限なしとして扱う"""
        try:
            limit = int(normalize_number_text(
                self.db.get_setting(MANUAL_SEND_LIMIT_SETTING, str(MANUAL_SEND_DEFAULT_LIMIT))))
        except (TypeError, ValueError):
            limit = MANUAL_SEND_DEFAULT_LIMIT
        return max(0, limit)

    def save_manual_char_limit(self, log=False):
        """上限の入力を検証して保存し、各欄の文字数表示を作り直す"""
        raw = normalize_number_text(self.manual_limit_entry.get().strip())
        try:
            limit = max(0, int(raw))
        except (TypeError, ValueError):
            # 数字として読めない場合は保存済みの値へ戻す（黙って0にしない）
            limit = self.get_manual_char_limit()
            self.append_log(f"⚠️ 上限は数字で入力してください。{limit}文字のままにします。")
        self.db.save_setting(MANUAL_SEND_LIMIT_SETTING, limit)
        self.manual_limit_entry.delete(0, "end")
        self.manual_limit_entry.insert(0, str(limit))
        self._refresh_manual_counts()
        if log:
            if limit == 0:
                self.append_log("⚙️ 1通あたりの上限を「なし」にしました。")
            else:
                self.append_log(f"⚙️ 1通あたりの上限を {limit}文字 にしました。")

    def _create_manual_send_box(self, save=True):
        """入力欄を1つ増やす。番号の振り直しは _renumber_manual_boxes が行う"""
        if len(self.manual_boxes) >= AutoReplyWorker.MAX_MANUAL_QUEUE:
            self.append_log(
                f"⚠️ 入力欄は最大{AutoReplyWorker.MAX_MANUAL_QUEUE}個までです"
                "（一度に送れる件数と同じにしてあります）。")
            return None

        row = ctk.CTkFrame(self.manual_boxes_frame, fg_color="transparent")
        row.pack(fill="x", pady=2)

        index_label = ctk.CTkLabel(row, text="", width=22, text_color="gray")
        index_label.pack(side="left")

        # ⚠️ 右側の部品を先にpackすること。テキスト欄はexpandするので、
        # 後回しにすると押し出されて見えなくなる。
        remove_btn = ctk.CTkButton(row, text="－", width=28,
                                   fg_color="#555555", hover_color="#3a3a3a")
        remove_btn.pack(side="right", padx=(5, 0))

        count_label = ctk.CTkLabel(row, text="", width=84, text_color="gray")
        count_label.pack(side="right", padx=(5, 0))

        box = ctk.CTkTextbox(row, height=50, border_width=1,
                             border_color=self.MANUAL_NORMAL_BORDER)
        box.pack(side="left", fill="x", expand=True)
        box.bind("<Button-3>", self._show_entry_context_menu)
        # Enterは改行に使うため、その欄だけ送るのはCtrl+Enter
        for seq in ("<Control-Return>", "<Control-KP_Enter>"):
            box.bind(seq, lambda e, b=box: (self.send_manual_box(b), "break")[1])
        # 貼り付けは文字が入る前にイベントが来るため、after_idleで数え直す
        for seq in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
            box.bind(seq, lambda e: self.after_idle(self._refresh_manual_counts))
        # 欄の高さを中身の行数に合わせる（MANUAL_BOX_MIN_LINES〜MAX_LINES。2026-12-10 本人「入力欄の1行分しか見えてない」）
        for seq in ("<KeyRelease>", "<<Paste>>", "<<Cut>>", "<Configure>"):
            box.bind(seq, lambda e, b=box: self.after_idle(lambda: self._fit_manual_box(b)))

        entry = {"row": row, "box": box, "count": count_label, "index": index_label}
        remove_btn.configure(command=lambda en=entry: self.remove_manual_send_box(en))
        self.manual_boxes.append(entry)

        self._renumber_manual_boxes()
        self._refresh_manual_counts()
        if save:
            self.db.save_setting(MANUAL_SEND_BOX_COUNT_SETTING, len(self.manual_boxes))
        return entry

    def _fit_manual_box(self, box):
        self._fit_textbox_height(box, MANUAL_BOX_MIN_LINES, MANUAL_BOX_MAX_LINES)

    def add_manual_send_box(self):
        if self._create_manual_send_box() is not None:
            self.append_log(f"➕ 入力欄を{len(self.manual_boxes)}個にしました。")

    def remove_manual_send_box(self, entry):
        """入力欄を1つ減らす。最後の1つは残す（送る手段が無くなるため）"""
        if len(self.manual_boxes) <= 1:
            self.append_log("⚠️ 入力欄は1つ以上必要です。")
            return
        text = entry["box"].get("1.0", "end-1c").strip()
        if text and not messagebox.askyesno(
            "確認",
            "この欄には文字が入っています。削除しますか？\n\n"
            f"「{text[:60]}」"
        ):
            return
        entry["row"].destroy()
        self.manual_boxes.remove(entry)
        self._renumber_manual_boxes()
        self.db.save_setting(MANUAL_SEND_BOX_COUNT_SETTING, len(self.manual_boxes))
        self.append_log(f"➖ 入力欄を{len(self.manual_boxes)}個にしました。")

    def _renumber_manual_boxes(self):
        """送られる順番が一目で分かるよう、上から1,2,3...と振り直す"""
        for number, entry in enumerate(self.manual_boxes, start=1):
            entry["index"].configure(text=str(number))

    def _refresh_manual_counts(self):
        """各欄の文字数を出し、上限を超えている欄を赤くする"""
        limit = self.get_manual_char_limit()
        for entry in self.manual_boxes:
            length = len(entry["box"].get("1.0", "end-1c"))
            if limit <= 0:
                entry["count"].configure(text=f"{length}文字", text_color="gray")
                entry["box"].configure(border_color=self.MANUAL_NORMAL_BORDER)
                continue
            over = length > limit
            entry["count"].configure(
                text=f"{length} / {limit}",
                text_color=self.MANUAL_OVER_COLOR if over else "gray"
            )
            entry["box"].configure(
                border_color=self.MANUAL_OVER_COLOR if over else self.MANUAL_NORMAL_BORDER
            )

    def _manual_boxes_over_limit(self, entries=None):
        """上限を超えている欄の番号を返す（空の欄は送らないので対象外）"""
        limit = self.get_manual_char_limit()
        if limit <= 0:
            return []
        over = []
        for number, entry in enumerate(self.manual_boxes, start=1):
            if entries is not None and entry not in entries:
                continue
            text = entry["box"].get("1.0", "end-1c")
            if text.strip() and len(text) > limit:
                over.append(number)
        return over

    def send_manual_box(self, box):
        """その欄だけを送る（Ctrl+Enter）"""
        target = next((e for e in self.manual_boxes if e["box"] is box), None)
        if target is None:
            return
        self._send_manual_entries([target])

    def send_manual_all(self):
        """
        入力欄を上から順に、1通ずつ送る。

        GRAVITYのルーム内チャットは1通250文字までで、超えた分は送信されず途中で切れる。
        あらかじめ欄に分けておき、ここで順番に送ることで切れずに届く。
        """
        filled = [e for e in self.manual_boxes if e["box"].get("1.0", "end-1c").strip()]
        if not filled:
            self.append_log("⚠️ 送る文字が入力されていません。")
            return
        self._send_manual_entries(filled, label="まとめて")

    def _send_manual_entries(self, entries, label=""):
        """
        指定した欄の中身を送信待ちへ積み、受け付けられた欄だけを空にする。

        ⚠️ 上限を超えた欄があるときは1件も送らない。切れると分かっているものを
        送ってしまっては、この機能を作った意味が無い。
        """
        blocking = self._manual_boxes_over_limit(entries)
        if blocking:
            numbers = "・".join(str(n) for n in blocking)
            self.append_log(
                f"⚠️ {numbers}番目の欄が上限({self.get_manual_char_limit()}文字)を"
                "超えています。送っても途中で切れるため、送信しませんでした。"
                "欄を分けてください。")
            return

        texts = [e["box"].get("1.0", "end-1c") for e in entries]
        accepted, message = self.worker.enqueue_manual_texts(texts)
        if not accepted:
            self.append_log(f"⚠️ {message}")
            return

        # 受け付けられたときだけ消す。失敗時に消すと打ち直しになる
        for entry in entries:
            entry["box"].delete("1.0", "end")
            self.after_idle(lambda b=entry["box"]: self._fit_manual_box(b))
        self._refresh_manual_counts()
        self.append_log(f"📨 {label}{message}")

    def _set_manual_send_enabled(self, enabled):
        """監視中だけ送信できるようにする（停止中はエミュレータへの経路が無い）"""
        self.manual_send_all_btn.configure(state="normal" if enabled else "disabled")
        self.manual_send_hint.configure(text="" if enabled else "監視を開始すると送れます。")

    def on_emulator_auto_scroll_toggle(self):
        value = "1" if self.emulator_auto_scroll_var.get() else "0"
        self.db.save_setting("emulator_auto_scroll", value)
        state_text = "ON" if value == "1" else "OFF"
        # ルームの画面へ戻す動きも、このスイッチで決まる（2026-11-12 本人「自動スクロールが発動している場合」）
        what = ("監視中にミニプロフィールなどルーム以外の画面になったら、音声ルームの画面に戻します" if value == "1"
                else "ルーム以外の画面になっても、音声ルームの画面に戻しません")
        self.append_log(f"⚙️ エミュレータ自動スクロールを {state_text} に切り替えました（{what}）。")

    def on_scroll_swipe_selected(self, label):
        """
        なぞる速さを選んだとき（選んだだけで保存する）。間隔の欄が読めない値（範囲の外・書きかけ）でも、なぞる速さは保存し、
        間隔の欄は保存済みの値に戻す（2026-11-14 見直し: 警告だけ出して何も保存せず、メニューは選んだ名前のままだった）
        """
        typed = self.scroll_interval_entry.get()
        if parse_scroll_setting(typed, SCROLL_INTERVAL_RANGE) is None:
            saved_interval, _ = load_scroll_settings(self.db)
            self.scroll_interval_entry.delete(0, tk.END)
            self.scroll_interval_entry.insert(0, format_seconds_setting(saved_interval))
            self.append_log(f"⚠️ 間隔「{typed}」は {format_seconds_setting(SCROLL_INTERVAL_RANGE[0])}〜"
                            f"{format_seconds_setting(SCROLL_INTERVAL_RANGE[1])} 秒の外なので、間隔は"
                            f"{format_seconds_setting(saved_interval)}秒ごとのままにします（小さいほど、こまめになぞります）。")
        self.save_emulator_scroll_settings()

    def save_emulator_scroll_settings(self):
        """自動スクロールの間隔・なぞる速さを保存する（監視中なら、設定を読み直す数秒のうちに効く）"""
        interval = parse_scroll_setting(self.scroll_interval_entry.get(), SCROLL_INTERVAL_RANGE)
        label = self.scroll_swipe_menu.get()
        swipe = scroll_swipe_seconds(label)
        if interval is None or swipe is None:
            messagebox.showwarning(
                "入力エラー",
                f"自動スクロールの間隔は {format_seconds_setting(SCROLL_INTERVAL_RANGE[0])}〜"
                f"{format_seconds_setting(SCROLL_INTERVAL_RANGE[1])} 秒の数で入れてください"
                f"（小さいほど、こまめになぞります）。")
            return
        # 入力欄も、保存した形（半角・余分な0なし）に揃える
        self.scroll_interval_entry.delete(0, tk.END)
        self.scroll_interval_entry.insert(0, format_seconds_setting(interval))
        self.db.save_setting(SCROLL_INTERVAL_SETTING, format_seconds_setting(interval))
        self.db.save_setting(SCROLL_SWIPE_SETTING, format_seconds_setting(swipe))
        off = ("" if self.db.get_setting("emulator_auto_scroll", "1") == "1"
               else "（今は自動スクロールが OFF です。ON にすると、この速さでなぞります）")
        busy = ("（0.5秒より短くすると、画面を読む回数も増えて MuMu の負担が増えます）"
                if interval < 0.5 else "")
        self.append_log(f"✅ エミュレータの自動スクロールを、{format_seconds_setting(interval)}秒ごとに・"
                        f"なぞる速さ「{label}」に設定しました{off}{busy}。")

    # ====================================================
    # ⏱️ タイマー／アラーム機能
    # ====================================================
    def build_timer_tab(self):
        self.timer_running = False
        self.timer_end_time = None  # time.time()ベースの終了予定時刻（ずれ防止のため経過秒数のカウントではなくこちらを使う）
        self.timer_after_id = None
        self.timer_remaining_seconds = 0
        self.alarm_stop_flag = False

        # 保存したタイマー一覧を追加して縦に長くなったため、スクロールできるようにしておく
        # （ウィンドウを小さくしてもアラーム設定が画面外に隠れて操作できなくなることがない）
        frame = ctk.CTkScrollableFrame(self.tab_timer, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(
            frame, text="カウントダウンタイマー",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(anchor="w", pady=(0, 15))

        # 時間入力欄（時・分・秒）
        input_frame = ctk.CTkFrame(frame, fg_color="transparent")
        input_frame.pack(anchor="w", pady=(0, 15))

        # 過去バージョンで全角数字のまま保存された値が残っていることがあるため正規化して表示する
        saved_h = normalize_number_text(self.db.get_setting("timer_hours", "0")) or "0"
        saved_m = normalize_number_text(self.db.get_setting("timer_minutes", "10")) or "0"
        saved_s = normalize_number_text(self.db.get_setting("timer_seconds", "0")) or "0"

        self.timer_hour_entry = ctk.CTkEntry(input_frame, width=60, justify="center")
        self.timer_hour_entry.insert(0, saved_h)
        self.timer_hour_entry.pack(side="left")
        ctk.CTkLabel(input_frame, text="時間").pack(side="left", padx=(5, 15))

        self.timer_minute_entry = ctk.CTkEntry(input_frame, width=60, justify="center")
        self.timer_minute_entry.insert(0, saved_m)
        self.timer_minute_entry.pack(side="left")
        ctk.CTkLabel(input_frame, text="分").pack(side="left", padx=(5, 15))

        self.timer_second_entry = ctk.CTkEntry(input_frame, width=60, justify="center")
        self.timer_second_entry.insert(0, saved_s)
        self.timer_second_entry.pack(side="left")
        ctk.CTkLabel(input_frame, text="秒").pack(side="left", padx=(5, 0))

        # 残り時間の大きな表示
        self.timer_display_label = ctk.CTkLabel(
            frame, text="00:00:00",
            font=ctk.CTkFont(size=48, weight="bold")
        )
        self.timer_display_label.pack(pady=(10, 20))

        # 操作ボタン
        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.pack(pady=(0, 15))

        self.timer_start_btn = ctk.CTkButton(
            btn_frame, text="▶ 開始", fg_color="green", hover_color="darkgreen",
            command=self.start_timer, width=100
        )
        self.timer_start_btn.pack(side="left", padx=5)

        self.timer_pause_btn = ctk.CTkButton(
            btn_frame, text="⏸ 一時停止", fg_color="#555555", hover_color="#3a3a3a",
            command=self.pause_timer, width=100, state="disabled"
        )
        self.timer_pause_btn.pack(side="left", padx=5)

        self.timer_reset_btn = ctk.CTkButton(
            btn_frame, text="🔄 リセット", fg_color="gray", hover_color="#444444",
            command=self.reset_timer, width=100
        )
        self.timer_reset_btn.pack(side="left", padx=5)

        # 名前を付けて保存したタイマーの一覧
        self.build_timer_preset_section(frame)

        # 音のオンオフ
        sound_enabled_default = self.db.get_setting("timer_sound_enabled", "1") == "1"
        self.timer_sound_enabled_var = ctk.BooleanVar(value=sound_enabled_default)
        self.timer_sound_chk = ctk.CTkCheckBox(
            frame, text="時間になったら音を鳴らす",
            variable=self.timer_sound_enabled_var,
            command=self.on_timer_sound_toggle
        )
        self.timer_sound_chk.pack(anchor="w")

        self.build_alarm_sound_section(frame)

        # 初期表示を入力欄の値で更新
        self._update_timer_display(self._get_timer_input_seconds())
        self.refresh_timer_preset_listbox()

    # --- 保存したタイマー一覧 ---
    def build_timer_preset_section(self, parent):
        """
        名前を付けて保存したタイマーを一覧表示するエリアを作る。
        一覧をクリックすると上の時・分・秒の入力欄に読み込まれ、ダブルクリックでそのまま開始する。
        """
        self._timer_presets_cache = []
        # Tkは selection_set / delete などプログラム側の操作でも <<ListboxSelect>> を発生させる。
        # 一覧を作り直す間はハンドラを止めておかないと、意図せず読み込み処理が走ってしまう。
        self._suppress_preset_select = False

        section = ctk.CTkFrame(parent)
        section.pack(fill="x", pady=(5, 0))

        ctk.CTkLabel(
            section, text="📋 保存したタイマー一覧",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 2))

        ctk.CTkLabel(
            section,
            text="クリックで上の入力欄に読み込み、ダブルクリックでそのまま開始します。",
            text_color="#9a9a9a"
        ).pack(anchor="w", padx=12, pady=(0, 6))

        list_frame = ctk.CTkFrame(section, fg_color="transparent")
        list_frame.pack(fill="x", padx=12, pady=(0, 8))

        # CTkにはリストボックスが無いため、キーワード一覧と同じく標準tkinter Listboxを埋め込む。
        # exportselection=False: これを付けないと、キーワードタブの一覧を触った瞬間に
        # こちらの選択が解除されてしまう（Tkは既定で選択をアプリ内で1つしか保持しないため）。
        self.timer_preset_listbox = tk.Listbox(
            list_frame, height=5, font=("", 11), bg="#2b2b2b", fg="#dce4ee",
            selectbackground="#1f6aa5", highlightthickness=0, bd=0, exportselection=False
        )
        y_scroll = tk.Scrollbar(list_frame, command=self.timer_preset_listbox.yview)
        self.timer_preset_listbox.config(yscrollcommand=y_scroll.set)
        y_scroll.pack(side="right", fill="y")
        self.timer_preset_listbox.pack(side="left", fill="both", expand=True, pady=2)
        self.timer_preset_listbox.bind("<<ListboxSelect>>", self.on_timer_preset_select)
        self.timer_preset_listbox.bind("<Double-Button-1>", self.start_selected_timer_preset)

        btn_frame = ctk.CTkFrame(section, fg_color="transparent")
        btn_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 10))

        ctk.CTkButton(btn_frame, text="💾 現在の時間を保存", width=150,
                      command=self.save_current_timer_preset).pack(side="left", padx=(0, 5))
        ctk.CTkButton(btn_frame, text="▶ 読み込んで開始", width=130,
                      fg_color="green", hover_color="darkgreen",
                      command=self.start_selected_timer_preset).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="✏️ 名前変更", width=90,
                      command=self.rename_selected_timer_preset).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="🗑️ 削除", width=80,
                      fg_color="red", hover_color="darkred",
                      command=self.delete_selected_timer_preset).pack(side="left", padx=5)

    def refresh_timer_preset_listbox(self, select_preset_id=None):
        """
        一覧の中身をDBの最新状態に合わせて作り直す。
        select_preset_idを指定すると、その行を選択状態にする（保存直後に選んだままにするため）。
        """
        self._suppress_preset_select = True
        try:
            self.timer_preset_listbox.delete(0, tk.END)
            presets = self.db.get_timer_presets()
            self._timer_presets_cache = presets

            if not presets:
                # 空の一覧は「壊れている」ように見えるため、使い方の案内を1行だけ出す
                self.timer_preset_listbox.insert(tk.END, "  （保存したタイマーはありません）")
                self.timer_preset_listbox.itemconfig(0, fg="#7a7a7a")
                return

            for index, preset in enumerate(presets):
                self.timer_preset_listbox.insert(
                    tk.END, f"⏱ {preset['name']}  ─  {format_hms(preset['total_seconds'])}"
                )
                if preset["id"] == select_preset_id:
                    self.timer_preset_listbox.selection_set(index)
                    self.timer_preset_listbox.see(index)
        finally:
            self._suppress_preset_select = False

    def _selected_timer_preset(self):
        """一覧で選択中のタイマー情報を返す（未選択、または空の案内行ならNone）"""
        selection = self.timer_preset_listbox.curselection()
        if not selection:
            return None
        presets = getattr(self, "_timer_presets_cache", [])
        index = selection[0]
        if index >= len(presets):
            return None
        return presets[index]

    def _set_timer_inputs(self, total_seconds):
        """合計秒数を時・分・秒の入力欄に反映する（一覧から読み込むときに使う）"""
        total_seconds = max(0, int(total_seconds))
        for entry, value in (
            (self.timer_hour_entry, total_seconds // 3600),
            (self.timer_minute_entry, (total_seconds % 3600) // 60),
            (self.timer_second_entry, total_seconds % 60),
        ):
            entry.delete(0, tk.END)
            entry.insert(0, str(value))

    def save_current_timer_preset(self):
        """入力欄の時間に名前を付けて保存する。同名があった場合の扱いは下の判断メソッドに任せる。"""
        total_seconds = self._get_timer_input_seconds()
        if total_seconds <= 0:
            messagebox.showwarning("入力エラー", "1秒以上の時間を設定してください。")
            return

        dialog = ctk.CTkInputDialog(
            text=f"保存するタイマーの名前を入力してください:\n（時間: {format_hms(total_seconds)}）",
            title="タイマーを保存"
        )
        name = (dialog.get_input() or "").strip()
        if not name:
            return

        existing = next(
            (p for p in self._timer_presets_cache if p["name"] == name), None
        )
        if existing:
            action, payload = self._resolve_duplicate_preset_name(name, existing, total_seconds)
            if action == "cancel":
                return
            if action == "overwrite":
                success, err = self.db.update_timer_preset(payload, total_seconds)
                if success:
                    self.append_log(
                        f"💾 タイマー「{name}」を{format_hms(total_seconds)}に更新しました。"
                    )
                    self.refresh_timer_preset_listbox(select_preset_id=payload)
                else:
                    messagebox.showerror("保存エラー", f"タイマーの更新に失敗しました。\n\n詳細: {err}")
                return
            name = payload  # "create": 別名で新規保存する

        success, err, new_id = self.db.create_timer_preset(name, total_seconds)
        if success:
            self.append_log(f"💾 タイマー「{name}」({format_hms(total_seconds)}) を保存しました。")
            self.refresh_timer_preset_listbox(select_preset_id=new_id)
        else:
            messagebox.showerror("保存エラー", err)

    def _resolve_duplicate_preset_name(self, name, existing, total_seconds):
        """
        保存しようとした名前が既存のタイマーと重複したときの扱いを決める。

        name          : 入力された名前
        existing      : 同名の既存タイマー {'id':, 'name':, 'total_seconds':}
        total_seconds : 今回保存しようとしている秒数

        戻り値: ("overwrite", 既存のid) → その既存タイマーの時間を書き換える
                ("create", 使う名前)    → その名前で新規保存する
                ("cancel", None)        → 何もしない
        """
        overwrite = messagebox.askyesno(
            "同じ名前のタイマーがあります",
            f"「{name}」は既に保存されています。\n"
            f"　現在: {format_hms(existing['total_seconds'])}\n"
            f"　新しい時間: {format_hms(total_seconds)}\n\n"
            "この時間で上書きしますか？"
        )
        return ("overwrite", existing["id"]) if overwrite else ("cancel", None)

    def on_timer_preset_select(self, event=None):
        """一覧で選ぶだけで入力欄に読み込む（開始はしない）"""
        if self._suppress_preset_select:
            return
        # 動作中・一時停止中に行をクリックしただけで確認ダイアログが出るのは煩わしいので、
        # その場合は選択するだけにとどめる（切り替えはダブルクリックか各ボタンで行う）
        if self.timer_running or self.timer_remaining_seconds > 0:
            return
        preset = self._selected_timer_preset()
        if preset:
            self.apply_timer_preset(preset, start=False)

    def start_selected_timer_preset(self, event=None):
        """一覧のタイマーを読み込んでそのまま開始する（ボタン、またはダブルクリックから呼ばれる）"""
        preset = self._selected_timer_preset()
        if not preset:
            messagebox.showinfo("未選択", "開始するタイマーを一覧から選択してください。")
            return
        self.apply_timer_preset(preset, start=True)

    def apply_timer_preset(self, preset, start=False):
        """
        選んだタイマーを入力欄に読み込む。start=Trueならそのまま開始する。
        動作中・一時停止中の状態が残っているとカウントが混ざるため、必ずリセットしてから読み込む。
        """
        if (self.timer_running or self.timer_remaining_seconds > 0) \
                and not self._confirm_preset_change_while_running(preset):
            return

        self.reset_timer()
        self._set_timer_inputs(preset["total_seconds"])
        self._update_timer_display(preset["total_seconds"])

        if start:
            self.append_log(f"⏱️ 保存したタイマー「{preset['name']}」を開始します。")
            self.start_timer()

    def _confirm_preset_change_while_running(self, preset):
        """動作中／一時停止中のタイマーを捨てて別のタイマーに切り替えて良いか確認する"""
        return messagebox.askyesno(
            "タイマーを切り替えますか？",
            f"現在のタイマー（残り {self.timer_display_label.cget('text')}）を破棄して、\n"
            f"「{preset['name']}」({format_hms(preset['total_seconds'])}) に切り替えます。\n\n"
            "よろしいですか？"
        )

    def rename_selected_timer_preset(self):
        preset = self._selected_timer_preset()
        if not preset:
            messagebox.showinfo("未選択", "名前を変更するタイマーを一覧から選択してください。")
            return
        dialog = ctk.CTkInputDialog(
            text=f"「{preset['name']}」の新しい名前を入力してください:", title="タイマー名を変更"
        )
        new_name = (dialog.get_input() or "").strip()
        if not new_name or new_name == preset["name"]:
            return
        success, err = self.db.rename_timer_preset(preset["id"], new_name)
        if success:
            self.append_log(f"✏️ タイマー名を「{preset['name']}」→「{new_name}」に変更しました。")
            self.refresh_timer_preset_listbox(select_preset_id=preset["id"])
        else:
            messagebox.showerror("変更エラー", err)

    def delete_selected_timer_preset(self):
        preset = self._selected_timer_preset()
        if not preset:
            messagebox.showinfo("未選択", "削除するタイマーを一覧から選択してください。")
            return
        if not messagebox.askyesno(
            "確認",
            f"保存したタイマー「{preset['name']}」({format_hms(preset['total_seconds'])}) を削除します。\n\n"
            "よろしいですか？"
        ):
            return
        success, err = self.db.delete_timer_preset(preset["id"])
        if success:
            self.append_log(f"🗑️ 保存したタイマー「{preset['name']}」を削除しました。")
            self.refresh_timer_preset_listbox()
        else:
            messagebox.showerror("削除エラー", f"タイマーの削除に失敗しました。\n\n詳細: {err}")

    def _get_timer_input_seconds(self):
        """時・分・秒の入力欄から合計秒数を取得する。不正な値は0として扱う。"""
        def parse(entry):
            try:
                v = int(normalize_number_text(entry.get()) or "0")
                return max(0, v)
            except ValueError:
                return 0
        h = parse(self.timer_hour_entry)
        m = parse(self.timer_minute_entry)
        s = parse(self.timer_second_entry)
        return h * 3600 + m * 60 + s

    def _update_timer_display(self, total_seconds):
        self.timer_display_label.configure(text=format_hms(total_seconds))

    # --- アラーム音の設定UI ---
    ALARM_TYPE_LABELS = {
        ALARM_TYPE_BEEP: "ビープ音",
        ALARM_TYPE_ZUNDAMON: "ずんだもん音声",
        ALARM_TYPE_FILE: "音声ファイル",
    }

    def _alarm_type_from_label(self, label):
        for value, text in self.ALARM_TYPE_LABELS.items():
            if text == label:
                return value
        return ALARM_TYPE_BEEP

    def build_alarm_sound_section(self, parent):
        """アラーム音の種類・ずんだもん設定・音声ファイル・音量をまとめたエリアを作る"""
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", pady=(10, 0))

        ctk.CTkLabel(
            section, text="🔔 アラーム音の設定",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 5))

        # --- 音の種類 ---
        type_frame = ctk.CTkFrame(section, fg_color="transparent")
        type_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 5))

        ctk.CTkLabel(type_frame, text="音の種類:").pack(side="left", padx=(0, 8))

        saved_type = self.db.get_setting("alarm_sound_type", ALARM_TYPE_BEEP)
        if saved_type not in self.ALARM_TYPE_LABELS:
            saved_type = ALARM_TYPE_BEEP
        self.alarm_type_var = ctk.StringVar(value=self.ALARM_TYPE_LABELS[saved_type])
        ctk.CTkOptionMenu(
            type_frame, variable=self.alarm_type_var,
            values=list(self.ALARM_TYPE_LABELS.values()),
            command=self.on_alarm_type_change, width=170
        ).pack(side="left")

        # --- ずんだもん設定 ---
        self.zundamon_frame = ctk.CTkFrame(section, fg_color="transparent")

        word_frame = ctk.CTkFrame(self.zundamon_frame, fg_color="transparent")
        word_frame.pack(anchor="w", fill="x", pady=(0, 5))

        ctk.CTkLabel(word_frame, text="読み上げるワード:").pack(side="left", padx=(0, 8))
        self.zundamon_text_entry = ctk.CTkEntry(word_frame, width=330)
        self.zundamon_text_entry.insert(
            0, self.db.get_setting("alarm_zundamon_text", DEFAULT_ZUNDAMON_TEXT)
        )
        self.zundamon_text_entry.pack(side="left")
        # 入力欄から離れた時・Enterを押した時に自動保存する（保存ボタンの押し忘れ防止）
        self.zundamon_text_entry.bind("<FocusOut>", lambda e: self.save_zundamon_text())
        self.zundamon_text_entry.bind("<Return>", lambda e: self.save_zundamon_text(log=True))
        self.zundamon_text_entry.bind("<Button-3>", self._show_entry_context_menu)

        ctk.CTkButton(word_frame, text="💾 保存", width=70,
                      command=lambda: self.save_zundamon_text(log=True)).pack(side="left", padx=(8, 0))

        style_frame = ctk.CTkFrame(self.zundamon_frame, fg_color="transparent")
        style_frame.pack(anchor="w", fill="x", pady=(0, 5))

        # アラームの声も、読み上げと同じくVOICEVOX・AivisSpeechの全キャラから選べる
        speakers = self.get_all_speakers()
        saved_speaker = self.get_zundamon_speaker_id()
        alarm_char, alarm_style = self.find_speaker_by_id(saved_speaker)
        if alarm_char not in speakers:
            alarm_char = next(iter(speakers))
            alarm_style = next(iter(speakers[alarm_char]))

        ctk.CTkLabel(style_frame, text="キャラ:").pack(side="left", padx=(0, 6))
        self.alarm_char_var = ctk.StringVar(value=alarm_char)
        self.alarm_char_menu = ctk.CTkOptionMenu(
            style_frame, variable=self.alarm_char_var, values=sorted(speakers.keys()),
            command=self.on_alarm_char_change, width=150
        )
        self.alarm_char_menu.pack(side="left", padx=(0, 10))

        ctk.CTkLabel(style_frame, text="スタイル:").pack(side="left", padx=(0, 6))
        self.zundamon_style_var = ctk.StringVar(value=alarm_style)
        self.zundamon_style_menu = ctk.CTkOptionMenu(
            style_frame, variable=self.zundamon_style_var,
            values=list(speakers.get(alarm_char, {"ノーマル": 3}).keys()),
            command=self.on_zundamon_style_change, width=130
        )
        self.zundamon_style_menu.pack(side="left")

        ctk.CTkLabel(style_frame, text="VOICEVOX URL:").pack(side="left", padx=(15, 8))
        self.voicevox_url_entry = ctk.CTkEntry(style_frame, width=200)
        self.voicevox_url_entry.insert(0, self.db.get_setting("voicevox_url", DEFAULT_VOICEVOX_URL))
        self.voicevox_url_entry.pack(side="left")
        self.voicevox_url_entry.bind("<FocusOut>", lambda e: self.save_voicevox_url())
        self.voicevox_url_entry.bind("<Return>", lambda e: self.save_voicevox_url())
        self.voicevox_url_entry.bind("<Button-3>", self._show_entry_context_menu)

        ctk.CTkButton(style_frame, text="🔄 接続確認", width=100,
                      command=self.check_voicevox_connection).pack(side="left", padx=(8, 0))

        ctk.CTkLabel(
            self.zundamon_frame,
            text="※ ずんだもん音声にはVOICEVOX（無料）をPCで起動しておく必要があります。\n"
                 "　 VOICEVOXを起動した状態で「接続確認」を押すと、選べるスタイルが最新化されます。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", pady=(0, 5))

        # --- 音声ファイル設定 ---
        self.alarm_file_frame = ctk.CTkFrame(section, fg_color="transparent")

        ctk.CTkLabel(self.alarm_file_frame, text="音声ファイル:").pack(side="left", padx=(0, 8))
        self.alarm_file_label = ctk.CTkLabel(
            self.alarm_file_frame,
            text=self._alarm_file_display_text(), text_color="gray70", anchor="w"
        )
        self.alarm_file_label.pack(side="left", padx=(0, 8))
        ctk.CTkButton(self.alarm_file_frame, text="📂 参照", width=80,
                      command=self.select_alarm_sound_file).pack(side="left")

        # --- 音量スライダー ---
        volume_frame = ctk.CTkFrame(section, fg_color="transparent")
        volume_frame.pack(anchor="w", fill="x", padx=12, pady=(5, 12))

        try:
            saved_volume = int(float(self.db.get_setting("alarm_volume", "50")))
        except (TypeError, ValueError):
            saved_volume = 50
        saved_volume = max(0, min(100, saved_volume))

        ctk.CTkLabel(volume_frame, text="🔊 アラーム音量:").pack(side="left", padx=(0, 8))

        self.alarm_volume_var = ctk.IntVar(value=saved_volume)
        self.alarm_volume_slider = ctk.CTkSlider(
            volume_frame, from_=0, to=100, number_of_steps=100,
            variable=self.alarm_volume_var, command=self.on_alarm_volume_change,
            width=220
        )
        self.alarm_volume_slider.pack(side="left")

        self.alarm_volume_label = ctk.CTkLabel(volume_frame, text=f"{saved_volume}%", width=45)
        self.alarm_volume_label.pack(side="left", padx=(8, 10))

        ctk.CTkButton(volume_frame, text="🔉 試聴", width=70,
                      command=self.test_alarm_sound).pack(side="left")

        self._update_alarm_type_visibility()

    def _alarm_file_display_text(self):
        path = self.get_alarm_sound_file()
        return os.path.basename(path) if path else "（未選択）"

    def _update_alarm_type_visibility(self):
        """選択中の種類に応じて、関係する設定欄だけを表示する"""
        sound_type = self.get_alarm_sound_type()

        self.zundamon_frame.pack_forget()
        self.alarm_file_frame.pack_forget()

        if sound_type == ALARM_TYPE_ZUNDAMON:
            self.zundamon_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 5))
        elif sound_type == ALARM_TYPE_FILE:
            self.alarm_file_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 5))

    def on_alarm_type_change(self, _label=None):
        sound_type = self.get_alarm_sound_type()
        self.db.save_setting("alarm_sound_type", sound_type)
        self._update_alarm_type_visibility()
        self.append_log(f"⚙️ アラーム音を「{self.ALARM_TYPE_LABELS[sound_type]}」に設定しました。")

    def save_zundamon_text(self, log=False):
        text = self.zundamon_text_entry.get().strip()
        if not text:
            text = DEFAULT_ZUNDAMON_TEXT
            self.zundamon_text_entry.delete(0, tk.END)
            self.zundamon_text_entry.insert(0, text)
        if text == self.db.get_setting("alarm_zundamon_text", DEFAULT_ZUNDAMON_TEXT):
            return
        self.db.save_setting("alarm_zundamon_text", text)
        if log:
            self.append_log(f"✅ ずんだもんの読み上げワードを「{text}」に設定しました。")

    def on_alarm_char_change(self, char_name=None):
        """アラームのキャラを変えたら、そのキャラのスタイルにプルダウンを差し替える"""
        styles = self.get_all_speakers().get(self.alarm_char_var.get(), {})
        if not styles:
            return
        names = list(styles.keys())
        self.zundamon_style_menu.configure(values=names)
        if self.zundamon_style_var.get() not in styles:
            self.zundamon_style_var.set(names[0])
        self.on_zundamon_style_change()

    def on_zundamon_style_change(self, _style_name=None):
        speaker_id = self.get_zundamon_speaker_id()
        self.db.save_setting("alarm_zundamon_speaker", str(speaker_id))
        self.append_log(
            f"⚙️ アラームの声を「{self.alarm_char_var.get()} / {self.zundamon_style_var.get()}」に設定しました。"
        )

    def save_voicevox_url(self):
        url = self.get_voicevox_url()
        if url != (self.db.get_setting("voicevox_url", DEFAULT_VOICEVOX_URL) or "").rstrip("/"):
            self.db.save_setting("voicevox_url", url)

    def check_voicevox_connection(self):
        """
        VOICEVOXに接続してキャラ一覧を取り直す。
        読み上げタブの「🔄 キャラ一覧を取得」と同じ処理（取得結果は両方のタブで共有される）。
        """
        self.save_voicevox_url()
        self.refresh_voicevox_speakers()

    def save_aivisspeech_url(self):
        url = self.get_aivisspeech_url()
        if url != (self.db.get_setting("aivisspeech_url", DEFAULT_AIVISSPEECH_URL) or "").rstrip("/"):
            self.db.save_setting("aivisspeech_url", url)

    def check_aivisspeech_connection(self):
        """AivisSpeechに接続してキャラ一覧を取り直す（VOICEVOX版と同じ形）"""
        self.save_aivisspeech_url()
        self.refresh_aivisspeech_speakers()

    def select_alarm_sound_file(self):
        path = filedialog.askopenfilename(
            title="アラームに使う音声ファイルを選択",
            filetypes=[("WAVファイル", "*.wav"), ("すべてのファイル", "*.*")]
        )
        if not path:
            return
        self.db.save_setting("alarm_sound_file", path)
        self.alarm_file_label.configure(text=self._alarm_file_display_text())
        self.append_log(f"✅ アラーム音の音声ファイルを設定しました: {os.path.basename(path)}")

    def on_timer_sound_toggle(self):
        value = "1" if self.timer_sound_enabled_var.get() else "0"
        self.db.save_setting("timer_sound_enabled", value)

    def on_alarm_volume_change(self, value):
        """スライダー操作時。表示を更新し、値をDBに保存する（次回起動時も維持）。"""
        volume = int(float(value))
        self.alarm_volume_label.configure(text=f"{volume}%")

        # ドラッグ中に毎回DBへ書かないよう、少し待ってからまとめて保存する
        pending_id = getattr(self, "_alarm_volume_save_id", None)
        if pending_id is not None:
            try:
                self.after_cancel(pending_id)
            except Exception:
                pass
        self._alarm_volume_save_id = self.after(
            300, lambda: self.db.save_setting("alarm_volume", str(volume))
        )

    def start_timer(self):
        if self.timer_running:
            return

        # 一時停止からの再開でなければ、入力欄から新しく時間を取得する
        if self.timer_end_time is None:
            total_seconds = self._get_timer_input_seconds()
            if total_seconds <= 0:
                messagebox.showwarning("入力エラー", "1秒以上の時間を設定してください。")
                return

            # 次回起動時にも使えるよう、設定した時間を保存する（全角数字は半角に揃えて保存）
            for key, entry in (
                ("timer_hours", self.timer_hour_entry),
                ("timer_minutes", self.timer_minute_entry),
                ("timer_seconds", self.timer_second_entry),
            ):
                value = normalize_number_text(entry.get()) or "0"
                entry.delete(0, tk.END)
                entry.insert(0, value)
                self.db.save_setting(key, value)

            self.timer_remaining_seconds = total_seconds
            self.timer_end_time = time.time() + total_seconds
            self.append_log(f"⏱️ タイマーを開始しました（{total_seconds}秒）")
        else:
            # 一時停止からの再開：残り秒数から終了時刻を再計算する
            self.timer_end_time = time.time() + self.timer_remaining_seconds
            self.append_log("⏱️ タイマーを再開しました。")

        self.timer_running = True
        self.timer_start_btn.configure(state="disabled")
        self.timer_pause_btn.configure(state="normal")
        self._timer_tick()

    def pause_timer(self):
        if not self.timer_running:
            return
        self.timer_running = False
        if self.timer_after_id is not None:
            self.after_cancel(self.timer_after_id)
            self.timer_after_id = None
        # 残り秒数を確定させておく（再開時に使うため）
        self.timer_remaining_seconds = max(0, int(self.timer_end_time - time.time())) if self.timer_end_time else 0
        self.timer_end_time = None
        self.timer_start_btn.configure(state="normal")
        self.timer_pause_btn.configure(state="disabled")
        self.append_log("⏸️ タイマーを一時停止しました。")

    def reset_timer(self):
        self.timer_running = False
        if self.timer_after_id is not None:
            self.after_cancel(self.timer_after_id)
            self.timer_after_id = None
        self.timer_end_time = None
        self.timer_remaining_seconds = 0
        self.timer_start_btn.configure(state="normal")
        self.timer_pause_btn.configure(state="disabled")
        self._update_timer_display(self._get_timer_input_seconds())

    def _timer_tick(self):
        if not self.timer_running or self.timer_end_time is None:
            return

        remaining = self.timer_end_time - time.time()

        if remaining <= 0:
            self._update_timer_display(0)
            self.timer_running = False
            self.timer_end_time = None
            self.timer_remaining_seconds = 0
            self.timer_start_btn.configure(state="normal")
            self.timer_pause_btn.configure(state="disabled")
            self.append_log("🔔 タイマーの時間になりました！")
            self._trigger_alarm()
            return

        self._update_timer_display(remaining)
        self.timer_after_id = self.after(200, self._timer_tick)

    def _build_beep_wav(self, volume_percent, frequency=1000, duration_ms=400, sample_rate=22050):
        """
        指定音量のビープ音をWAVデータ（bytes）として生成する。
        winsound.Beepは音量を変えられないため、自前で波形を作ってPlaySoundで再生する。
        volume_percent: 0〜100。0の場合はNoneを返す（無音）。
        """
        volume_percent = max(0, min(100, int(volume_percent)))
        if volume_percent == 0:
            return None

        # 体感の音量変化が自然になるよう、振幅は2乗カーブで小さくする
        amplitude = int(32767 * (volume_percent / 100.0) ** 2)
        total_samples = int(sample_rate * duration_ms / 1000)
        fade_samples = max(1, int(sample_rate * 0.005))  # 前後5msをフェードしてプチッというノイズを防ぐ

        frames = bytearray()
        for i in range(total_samples):
            gain = 1.0
            if i < fade_samples:
                gain = i / fade_samples
            elif i > total_samples - fade_samples:
                gain = max(0.0, (total_samples - i) / fade_samples)
            value = int(amplitude * gain * math.sin(2 * math.pi * frequency * i / sample_rate))
            frames += struct.pack('<h', value)

        buffer = io.BytesIO()
        with wave.open(buffer, 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(bytes(frames))
        return buffer.getvalue()

    def get_alarm_volume(self):
        """現在のアラーム音量(0〜100)を返す。UI未構築時やワーカースレッドからは保存値を読む。"""
        var = getattr(self, "alarm_volume_var", None)
        if var is not None and self._on_main_thread():
            return int(var.get())
        try:
            return int(float(self.db.get_setting("alarm_volume", "50")))
        except (TypeError, ValueError):
            return 50

    def _apply_volume_to_wav(self, wav_data, volume_percent):
        """WAVデータ(bytes)の音量を変更したWAVデータを返す（中身は agent/speech/audio.py に移した）"""
        return apply_volume(wav_data, volume_percent)

    # --- 各アラーム設定の取得（UIが未構築でもDBから読めるようにしておく） ---
    def get_alarm_sound_type(self):
        # _prepare_alarm_wav 経由でワーカースレッドからも呼ばれるため、
        # メインスレッド以外ではウィジェットに触らずDBの保存値を使う（_on_main_thread参照）
        var = getattr(self, "alarm_type_var", None)
        if var is not None and self._on_main_thread():
            return self._alarm_type_from_label(var.get())
        return self.db.get_setting("alarm_sound_type", ALARM_TYPE_BEEP)

    @staticmethod
    def _on_main_thread():
        """
        いまメインスレッドかどうか。UIウィジェットを読んで良いかの判定に使う。

        ⚠️ Tclインタプリタはスレッド安全ではないため、ワーカースレッドから
        ウィジェットやTk変数を読んではいけない。しかも厄介なことに、失敗の仕方が一定しない。
        after() は RuntimeError を投げるが、Variable.get() は例外にならず
        インタプリタのロック待ちで「そのまま止まる」。
        try/exceptでは後者を防げず、読み上げやアラームのスレッドが二度と進まなくなる。

        そのため「例外を受け止める」のではなく「そもそも触らない」方針にしている。
        設定はUI側が変更のたびにDBへ保存しているので、ワーカーからはDBを読めば同じ値が得られる。
        """
        return threading.current_thread() is threading.main_thread()

    def get_zundamon_text(self):
        entry = getattr(self, "zundamon_text_entry", None)
        if entry is not None and self._on_main_thread():
            return entry.get().strip() or DEFAULT_ZUNDAMON_TEXT
        return self.db.get_setting("alarm_zundamon_text", DEFAULT_ZUNDAMON_TEXT)

    # 話者未設定時の既定選択（VOICEVOXのずんだもん・ノーマル）
    DEFAULT_VOICE_SELECTOR = f"{TTS_ENGINE_VOICEVOX}:{DEFAULT_ZUNDAMON_STYLES['ノーマル']}"

    def get_zundamon_speaker_id(self):
        """アラームに使う話者選択("engine:話者ID")。読み上げ用は get_speech_speaker_id"""
        var = getattr(self, "zundamon_style_var", None)
        char_var = getattr(self, "alarm_char_var", None)
        if var is not None and char_var is not None and self._on_main_thread():
            styles = self.get_all_speakers().get(char_var.get(), {})
            if var.get() in styles:
                return styles[var.get()]
        saved = self.db.get_setting("alarm_zundamon_speaker", self.DEFAULT_VOICE_SELECTOR)
        return self._normalize_voice_selector(saved) or self.DEFAULT_VOICE_SELECTOR

    def get_speech_speaker_id(self):
        """
        読み上げに使う話者選択("engine:話者ID")。アラーム用とは別に持つ。
        （アラームは注意を引きたい／読み上げは会話用と、目的が違うため設定を分けている）
        """
        var = getattr(self, "speech_style_var", None)
        if var is not None and self._on_main_thread():
            speakers = self.get_all_speakers()
            char = self.speech_char_var.get()
            style = var.get()
            if char in speakers and style in speakers[char]:
                return speakers[char][style]
        saved = self.db.get_setting("speech_speaker_id", self.DEFAULT_VOICE_SELECTOR)
        return self._normalize_voice_selector(saved) or self.DEFAULT_VOICE_SELECTOR

    def get_speech_volume(self):
        """読み上げの音量(0〜100)。ワーカースレッドからも呼ばれるのでDBフォールバックあり。"""
        var = getattr(self, "speech_volume_var", None)
        if var is not None and self._on_main_thread():
            return int(var.get())
        try:
            return int(float(self.db.get_setting("speech_volume", "50")))
        except (TypeError, ValueError):
            return 50

    def get_voicevox_url(self):
        entry = getattr(self, "voicevox_url_entry", None)
        if entry is not None and self._on_main_thread():
            return entry.get().strip().rstrip("/") or DEFAULT_VOICEVOX_URL
        return (self.db.get_setting("voicevox_url", DEFAULT_VOICEVOX_URL) or DEFAULT_VOICEVOX_URL).rstrip("/")

    def get_alarm_sound_file(self):
        return self.db.get_setting("alarm_sound_file", "") or ""

    # --- VOICEVOX（ずんだもん音声）連携 ---
    # ⚠️ HTTP の中身・時間制限・合成結果の覚えは agent/speech/voicevox_compat.py に移した（段階2）。
    #    ここは呼び出し口だけ残している（アクセント解析・話者一覧の取得・タイマーなどが呼ぶ）
    def _voicevox_request(self, path, method="GET", data=None, timeout=30):
        return self.tts_engines[TTS_ENGINE_VOICEVOX].request(path, method=method, data=data, timeout=timeout)

    def fetch_voicevox_speakers(self):
        """
        VOICEVOXエンジンから全キャラのスタイル一覧を {キャラ名: {スタイル名: 話者ID}} で返す。
        接続できない場合は例外を投げる（呼び出し側でメッセージ表示）。
        """
        return self.tts_engines[TTS_ENGINE_VOICEVOX].fetch_speakers()

    def get_voicevox_speakers(self):
        """保存済みのキャラ一覧を返す。まだ取得していなければ既定値（ずんだもんのみ）。"""
        cached = getattr(self, "_voicevox_speakers", None)
        if cached:
            return cached
        raw = self.db.get_setting("voicevox_speakers", "")
        if raw:
            try:
                loaded = json.loads(raw)
                if isinstance(loaded, dict) and loaded:
                    self._voicevox_speakers = {
                        k: {sk: int(sv) for sk, sv in v.items()}
                        for k, v in loaded.items() if isinstance(v, dict)
                    }
                    return self._voicevox_speakers
            except (ValueError, TypeError):
                pass
        self._voicevox_speakers = {k: dict(v) for k, v in DEFAULT_VOICEVOX_SPEAKERS.items()}
        return self._voicevox_speakers

    def find_speaker_by_id(self, voice_selector):
        """
        話者選択("engine:話者ID"。旧形式の裸のIDも受け付ける)から
        (キャラ表示名, スタイル名) を逆引きする。見つからなければ既定値。
        検索はVOICEVOX・AivisSpeechの両方から（get_all_speakers参照）。
        """
        selector = self._normalize_voice_selector(voice_selector)
        if selector is not None:
            for name, styles in self.get_all_speakers().items():
                for style_name, sid in styles.items():
                    if sid == selector:
                        return name, style_name
        return DEFAULT_SPEECH_SPEAKER_NAME, DEFAULT_SPEECH_STYLE_NAME

    def synthesize_zundamon_wav(self, text, speaker_id):
        """
        ずんだもんの読み上げ音声をVOICEVOXで合成してWAVデータ(bytes)を返す。
        同じ内容の再合成を避けるため、結果はメモリ上にキャッシュする。

        ⚠️ 保持件数に上限を設けている。アラームだけで使っていた頃は決まった文しか
        通らなかったが、読み上げ機能では貼り付け・クリップボード・スマホから
        いくらでも違う文が流れてくる。WAVは数秒でも100KB前後あるため、
        上限なしだと長時間の使用でメモリを際限なく食う。（覚えは VoicevoxCompatibleEngine が持つ）
        """
        return self.tts_engines[TTS_ENGINE_VOICEVOX].synthesize(text, speaker_id)

    # --- AivisSpeech連携 ---
    # ⚠️ AivisSpeechはVOICEVOXと同じAPI形式（/speakers, /audio_query, /synthesis）の
    # ローカルエンジンだが、既定のポートが違う別プロセスなので、URL・キャラ一覧・
    # WAVキャッシュはVOICEVOXとは完全に分けて持つ。上のVOICEVOX用の各メソッドと
    # 1対1で対応している（コメントの重複は避け、違いがある部分だけ補足する）。
    def get_aivisspeech_url(self):
        entry = getattr(self, "aivisspeech_url_entry", None)
        if entry is not None and self._on_main_thread():
            return entry.get().strip().rstrip("/") or DEFAULT_AIVISSPEECH_URL
        return (self.db.get_setting("aivisspeech_url", DEFAULT_AIVISSPEECH_URL) or DEFAULT_AIVISSPEECH_URL).rstrip("/")

    def _aivisspeech_request(self, path, method="GET", data=None, timeout=30):
        return self.tts_engines[TTS_ENGINE_AIVISSPEECH].request(path, method=method, data=data, timeout=timeout)

    def fetch_aivisspeech_speakers(self):
        """AivisSpeechエンジンから全キャラのスタイル一覧を {キャラ名: {スタイル名: 話者ID}} で返す。"""
        return self.tts_engines[TTS_ENGINE_AIVISSPEECH].fetch_speakers()

    def get_aivisspeech_speakers(self):
        """
        保存済みのAivisSpeechキャラ一覧を返す。まだ一度も取得していなければ空。

        ⚠️ VOICEVOXと違い、既定値（ハードコードされた話者ID）は用意しない。
        AivisSpeechはユーザーが入れる音声モデルによってキャラ構成が変わるため、
        実際に接続して取得するまでは「選べるキャラが無い」のが正直な状態。
        当て推量のIDを既定値にすると、確認もせず合成に失敗する原因になる。
        """
        cached = getattr(self, "_aivisspeech_speakers", None)
        if cached is not None:
            return cached
        raw = self.db.get_setting("aivisspeech_speakers", "")
        if raw:
            try:
                loaded = json.loads(raw)
                if isinstance(loaded, dict) and loaded:
                    self._aivisspeech_speakers = {
                        k: {sk: int(sv) for sk, sv in v.items()}
                        for k, v in loaded.items() if isinstance(v, dict)
                    }
                    return self._aivisspeech_speakers
            except (ValueError, TypeError):
                pass
        self._aivisspeech_speakers = {}
        return self._aivisspeech_speakers

    def synthesize_aivisspeech_wav(self, text, speaker_id):
        """AivisSpeechで読み上げ音声を合成してWAVデータ(bytes)を返す。挙動はVOICEVOX版と同じ。"""
        return self.tts_engines[TTS_ENGINE_AIVISSPEECH].synthesize(text, speaker_id)

    # --- VOICEVOX / AivisSpeech をまとめて扱う層 ---
    # ⚠️ 話者の選択は "engine:話者ID" の文字列（例: "voicevox:3"）で表す。
    # 裸の数値（旧バージョンがDBに保存した形式）は voicevox とみなして読み替える。
    def _normalize_voice_selector(self, raw):
        """"3" や "voicevox:3" を "voicevox:3" の形に正規化する。読めなければNone。"""
        text = str(raw).strip() if raw is not None else ""
        if not text:
            return None
        if ":" in text:
            engine, _, sid = text.partition(":")
            if engine in TTS_ENGINES and sid.lstrip("-").isdigit():
                return f"{engine}:{sid}"
            return None
        if text.lstrip("-").isdigit():
            return f"{TTS_ENGINE_VOICEVOX}:{text}"
        return None

    def _split_voice_selector(self, raw):
        """話者選択を (エンジン名, 話者ID(int)) に分解する。読めなければVOICEVOXの既定値。"""
        selector = self._normalize_voice_selector(raw)
        if selector is None:
            selector = f"{TTS_ENGINE_VOICEVOX}:{DEFAULT_ZUNDAMON_STYLES['ノーマル']}"
        engine, _, sid = selector.partition(":")
        return engine, int(sid)

    def get_all_speakers(self):
        """
        VOICEVOXとAivisSpeech、両方のキャラをまとめた一覧を返す。
        {表示名: {スタイル名: "engine:話者ID"}}

        AivisSpeech側のキャラ名には印を付けて区別する。VOICEVOX側の表示名は
        AivisSpeech対応前と同じ無印のまま（既存の保存設定・表示への影響を避けるため）。
        """
        combined = {}
        for name, styles in self.get_voicevox_speakers().items():
            combined[name] = {style: f"{TTS_ENGINE_VOICEVOX}:{sid}" for style, sid in styles.items()}

        suffix = f"（{TTS_ENGINES[TTS_ENGINE_AIVISSPEECH]['label']}）"
        for name, styles in self.get_aivisspeech_speakers().items():
            display_name = f"{name}{suffix}"
            while display_name in combined:      # 名前が衝突した場合の保険
                display_name += "_"
            combined[display_name] = {style: f"{TTS_ENGINE_AIVISSPEECH}:{sid}" for style, sid in styles.items()}
        return combined

    def synthesize_voice_wav(self, text, voice_selector, adjust=None):
        """
        話者選択("engine:話者ID")に従って、正しいエンジンで音声を合成する。
        アラーム・読み上げのどちらも、実際の合成はここを通す。
        adjust は読み方の調整（AI が決めた速さ・抑揚。audio_query に入れる値）。
        """
        engine, speaker_id = self._split_voice_selector(voice_selector)
        if engine == TTS_ENGINE_AIVISSPEECH:
            return self.tts_engines[TTS_ENGINE_AIVISSPEECH].synthesize(text, speaker_id, adjust)
        return self.tts_engines[TTS_ENGINE_VOICEVOX].synthesize(text, speaker_id, adjust)

    def _engine_request(self, engine, path, method="GET", data=None, timeout=30):
        """エンジン名に応じて、正しいエンジンへHTTPリクエストを投げる"""
        if engine == TTS_ENGINE_AIVISSPEECH:
            return self._aivisspeech_request(path, method=method, data=data, timeout=timeout)
        return self._voicevox_request(path, method=method, data=data, timeout=timeout)

    # --- アクセント解析（スマホの解析ページ用） ---
    def analyze_accent(self, text, voice_selector=None):
        """
        文を今の声のエンジンに解析させ、アクセント句・モーラの構造を返す。

        戻り値: {"engine":..., "speaker":..., "kana":..., "query":<audio_query全体>,
                 "phrases":[{"surface":..., "accent":..., "moras":[...]}]}

        「どういうものなのか」を見せるのが目的なので、エンジンが返した
        audio_query をそのまま query に入れて持ち回る。合成し直すときに
        同じものを送り返せば、解析結果と実際に喋る音がずれない。
        """
        selector = self._normalize_voice_selector(voice_selector) or self.get_speech_speaker_id()
        engine, speaker_id = self._split_voice_selector(selector)

        raw = self._engine_request(
            engine, f"/audio_query?text={urllib.parse.quote(text)}&speaker={speaker_id}",
            method="POST", data=b"", timeout=30)
        query = json.loads(raw.decode("utf-8"))
        return {
            "engine": engine,
            "engine_label": TTS_ENGINES[engine]["label"],
            "selector": selector,
            "kana": query.get("kana") or "",
            "phrases": self._summarize_accent_phrases(query.get("accent_phrases") or []),
            "query": query,
        }

    @staticmethod
    def _summarize_accent_phrases(accent_phrases):
        """画面に出しやすい形（表記・アクセント核の位置・モーラ一覧）に整える"""
        result = []
        for phrase in accent_phrases:
            moras = phrase.get("moras") or []
            result.append({
                "surface": "".join(m.get("text", "") for m in moras),
                "accent": phrase.get("accent", 0),
                "moras": [m.get("text", "") for m in moras],
                "pause": bool(phrase.get("pause_mora")),
            })
        return result

    def synthesize_from_query(self, query, voice_selector, recalculate=True):
        """
        編集済みの audio_query から音声を合成する。

        ⚠️ accent の数値を書き換えただけでは音は変わらない。
        moras には既にピッチ(pitch)が入っており、/synthesis はそちらを見るため、
        accent だけ直しても元のままの音が返ってくる（実測で確認済み）。
        アクセントを変えたら必ず /mora_data に通してピッチを計算し直すこと。
        """
        engine, speaker_id = self._split_voice_selector(voice_selector)

        if recalculate and query.get("accent_phrases"):
            try:
                raw = self._engine_request(
                    engine, f"/mora_data?speaker={speaker_id}", method="POST",
                    data=json.dumps(query["accent_phrases"]).encode("utf-8"), timeout=30)
                query = dict(query, accent_phrases=json.loads(raw.decode("utf-8")))
            except Exception:
                # 再計算できなくても、元のクエリで喋れるだけは喋らせる
                pass

        return self._engine_request(
            engine, f"/synthesis?speaker={speaker_id}", method="POST",
            data=json.dumps(query).encode("utf-8"), timeout=60)

    # --- 再生 ---
    def _play_wav_bytes(self, wav_data, volume_percent, cancel=NEVER):
        """
        WAVデータを鳴らす（鳴り終わるか、cancel で止められるまで戻らない）。出力デバイスが選ばれていればそこへ、
        選ばれていなければWindowsの既定デバイスへ流す。アラーム・試聴が使う。
        読み上げは音声サービス（self.speech_service）を通す。
        ⚠️ 中身は agent/speech/playback.py の AudioPlayer に移した（段階2。途中で止められる作り）
        """
        return self.audio_player.play(wav_data, volume_percent, self.get_audio_output_device(), cancel)

    def _make_audio_player(self):
        """
        読み上げ・アラーム・試聴・AIの声を鳴らす部品。
        ⚠️ 鳴らすのは winmm（MME）を直接。番号は鳴らす直前に名前から引く（2026-11-03 スマホの読み上げがルームで聞こえない:
           sounddevice の番号は起動したときのままで、既定の再生デバイスが変わったあと「CABLE Input」の番号が
           モニターのスピーカーを指し、例外も出ずにそちらへ鳴っていた。agent/speech/mme.py）。winmm が無い環境だけ sounddevice
        """
        if mme.available():
            return AudioPlayer(mme.WaveOut, winsound, mme.find_output, mme.default_output,
                               on_device_failed=self._warn_output_device_once)
        return AudioPlayer(
            sounddevice, winsound, self._resolve_output_device_index, self._default_output_device_index,
            on_device_failed=self._warn_output_device_once)

    def _default_output_device_index(self):
        """
        MME の既定の出力デバイスの番号（無ければ None）。
        出力先が「既定のデバイス」のときも、止められる再生（sounddevice）で鳴らすために使う。
        ⚠️ 既定のホストAPIの既定ではなく、MME の既定を引く（DirectSound・WASAPI は使えない。下の AUDIO_HOST_API）
        """
        if sounddevice is None:
            return None
        try:
            with mme.PORTAUDIO.lock:
                for api in sounddevice.query_hostapis():
                    if api.get("name") == self.AUDIO_HOST_API:
                        index = api.get("default_output_device", -1)
                        return index if isinstance(index, int) and index >= 0 else None
        except Exception:
            return None
        return None

    def _warn_output_device_once(self, device_name):
        """出力デバイスで鳴らせなかったことを、同じ相手につき1度だけ知らせる"""
        if getattr(self, "_warned_output_device", None) == device_name:
            return
        self._warned_output_device = device_name
        self._post_to_ui(lambda: self.append_log(
            f"⚠️ 出力デバイス「{device_name}」で鳴らせませんでした。"
            "既定のデバイスで鳴らします（設定を選び直してください）。"))

    # --- 出力デバイスの選択 ---
    # ⚠️ 保存するのはデバイス名。番号(index)は機器の抜き差しや再起動で
    # ずれるため、番号で覚えると気付かないうちに別のデバイスへ鳴らしてしまう。
    #
    # ⚠️ ホストAPIは MME を使う。DirectSound を使ってはいけない。
    # 実測(2026-08-13):
    #   ・DirectSoundで CABLE Input へ再生 -> CABLE Output に届く信号は peak=1（無音）
    #   ・MMEで        CABLE Input へ再生 -> CABLE Output に peak=15002 で届く
    #   ・DirectSoundの録音は read() が即座に無音を返し続ける（実時間の5781倍）
    #   ・MMEの録音は正常（1秒でおよそ44100フレーム）
    # DirectSoundは「ストリームを開けて、書き込めて、時間もかかる」ため
    # 例外も出ず成功しているように見えるのに、音だけが届かない。
    # MMEは名前が31文字で切れるが、それは表示上の都合にすぎない。
    # 実際に音が通ることを優先する。
    #
    # WASAPI と WDM-KS は音声エンジンの出力(24000Hz)を
    # 「Invalid sample rate」で拒否するため使えない。
    AUDIO_HOST_API = "MME"
    AUDIO_OUTPUT_DEFAULT_LABEL = "既定のデバイス（Windowsの設定に従う）"

    def list_output_devices(self):
        """
        選べる出力デバイス名の一覧を返す（先頭は既定を表す項目）。
        鳴らすのと同じ winmm の今の一覧（起動した後につないだ機材も 🔄 で出る。sounddevice の一覧は起動したときのまま）
        """
        names = [self.AUDIO_OUTPUT_DEFAULT_LABEL]
        current = mme.output_names()
        if current is not None:
            for name in current:
                name = (name or "").strip()
                if name and name not in names:
                    names.append(name)
            return names
        if sounddevice is None:
            return names
        try:
            host_apis = sounddevice.query_hostapis()
            for device in sounddevice.query_devices():
                if device.get("max_output_channels", 0) <= 0:
                    continue
                if host_apis[device["hostapi"]]["name"] != self.AUDIO_HOST_API:
                    continue
                name = (device.get("name") or "").strip()
                if name and name not in names:
                    names.append(name)
        except Exception:
            pass
        return names

    def _resolve_output_device_index(self, device_name):
        """デバイス名から今の番号を引く。見つからなければNone"""
        return self._resolve_device_index(device_name, want_output=True)

    def _resolve_device_index(self, device_name, want_output):
        """
        デバイス名から今の番号を引く（入力・出力の共通処理）。

        ⚠️ 完全一致だけで探してはいけない。
        以前のバージョンは DirectSound の完全な名前を保存していたが、
        今は MME を使っており、MMEはデバイス名を31文字で切る
        （例: 'CABLE Input (VB-Audio Virtual Cable)' -> 'CABLE Input (VB-Audio Virtual C'）。
        完全一致だけだと、更新した瞬間に保存済みの設定が全部「見つからない」になる。
        前方一致でも拾えるようにして、設定を引き継げるようにしておく。

        ⚠️ 返すのは sounddevice の番号（起動したときの一覧の番号）。開く前に mme.PORTAUDIO.hold で、
        一覧が今の並びのままか確かめること（並びが変わっていると、同じ番号で別の機材が開く）
        """
        if sounddevice is None or not device_name:
            return None
        key = "max_output_channels" if want_output else "max_input_channels"
        try:
            with mme.PORTAUDIO.lock:
                host_apis = sounddevice.query_hostapis()
                devices = sounddevice.query_devices()
            fallback = None
            for index, device in enumerate(devices):
                if device.get(key, 0) <= 0:
                    continue
                if host_apis[device["hostapi"]]["name"] != self.AUDIO_HOST_API:
                    continue
                name = (device.get("name") or "").strip()
                if name == device_name:
                    return index
                # 保存値(長い)が、今の名前(切れている)で始まっているか
                if fallback is None and name and device_name.startswith(name):
                    fallback = index
            return fallback
        except Exception:
            return None

    @staticmethod
    def _match_saved_device(saved, devices, default_label):
        """
        保存されている名前を、今の一覧の表記に合わせる。

        ⚠️ 完全一致だけで判定すると、DirectSound時代に保存した長い名前が
        MMEの切り詰められた名前と一致せず、更新した瞬間に設定が
        「見つからない」扱いになって既定へ戻ってしまう。前方一致でも拾う。
        """
        if not saved or saved == default_label:
            return default_label
        if saved in devices:
            return saved
        for name in devices:
            if name != default_label and name and saved.startswith(name):
                return name
        return default_label

    def get_audio_output_device(self):
        """
        選ばれている出力デバイス名。既定を使う場合は空文字。
        ワーカースレッドからも呼ばれるのでDBを読む（_on_main_thread参照）。
        """
        name = (self.db.get_setting("audio_output_device", "") or "").strip()
        return "" if name == self.AUDIO_OUTPUT_DEFAULT_LABEL else name

    # --- 入力デバイス（マイク）の選択 ---
    # ⚠️ 出力側と同じく、保存するのはデバイス名。番号は抜き差しでずれる。
    AUDIO_INPUT_DEFAULT_LABEL = "既定のマイク（Windowsの設定に従う）"

    def list_input_devices(self):
        """選べる入力デバイス名の一覧を返す（先頭は既定を表す項目）"""
        names = [self.AUDIO_INPUT_DEFAULT_LABEL]
        if sounddevice is None:
            return names
        try:
            with mme.PORTAUDIO.lock:
                # 並びが変わっていれば読み直す（つないだ機材も 🔄 で出る。ほかの流れが開いていれば古いまま）
                mme.PORTAUDIO.refresh(sounddevice, need=(mme.INPUT,))
                host_apis = sounddevice.query_hostapis()
                devices = sounddevice.query_devices()
            for device in devices:
                if device.get("max_input_channels", 0) <= 0:
                    continue
                if host_apis[device["hostapi"]]["name"] != self.AUDIO_HOST_API:
                    continue
                name = (device.get("name") or "").strip()
                if name and name not in names:
                    names.append(name)
        except Exception:
            pass
        return names

    def _resolve_input_device_index(self, device_name):
        """入力デバイス名から今の番号を引く。名前が空なら既定(None)を返す"""
        return self._resolve_device_index(device_name, want_output=False)

    def get_audio_input_device(self):
        """選ばれている入力デバイス名。既定を使う場合は空文字。"""
        name = (self.db.get_setting("audio_input_device", "") or "").strip()
        return "" if name == self.AUDIO_INPUT_DEFAULT_LABEL else name

    def measure_input_level(self, seconds=1.0):
        """
        マイクが拾えているか確かめるため、少しだけ録って音の大きさ(0〜100)を返す。
        録れなければ (None, 理由) を返す。
        """
        if sounddevice is None:
            return None, "この環境ではマイクを扱えません。"
        # 開いている間は、機材の一覧を作り直させない。入力の並びが変わったのに作り直せなければ開かない（agent/speech/mme.py）
        if not mme.PORTAUDIO.hold(sounddevice, need=(mme.INPUT,)):
            return None, mme.PORTAUDIO.refusal(sounddevice).replace("\n", "")
        try:
            name = self.get_audio_input_device()
            index = self._resolve_input_device_index(name)
            if name and index is None:
                return None, f"マイク「{name}」が見つかりません。"
            try:
                channels, rate = self._input_stream_format(index)
                captured = bytearray()
                with sounddevice.RawInputStream(
                        samplerate=rate, channels=channels, dtype="int16", device=index) as stream:
                    deadline = time.time() + seconds
                    while time.time() < deadline:
                        data, _overflowed = stream.read(1024)
                        captured += bytes(data)
            except Exception as e:
                return None, f"マイクを開けませんでした（{str(e).splitlines()[-1][:80]}）。"
        finally:
            mme.PORTAUDIO.release()

        if not captured:
            return None, "マイクから何も録れませんでした。"
        samples = array.array("h")
        samples.frombytes(bytes(captured[: len(captured) // 2 * 2]))
        peak = max((abs(v) for v in samples), default=0)
        return int(peak / 32767 * 100), ""

    def _input_stream_format(self, index):
        """その入力デバイスで使うチャンネル数とサンプリングレートを決める"""
        channels, rate = 1, 44100
        try:
            with mme.PORTAUDIO.lock:
                info = sounddevice.query_devices(index if index is not None else None, "input")
            channels = min(2, max(1, int(info.get("max_input_channels", 1))))
            rate = int(info.get("default_samplerate") or 44100)
        except Exception:
            pass
        return channels, rate

    # --- マイクの音を出力先へ流す（パススルー） ---
    # ⚠️ 出力先がスピーカーだと、スピーカーの音をマイクが拾って
    # ハウリングする。VB-CABLE等の仮想デバイスへ流す使い方を想定している。
    def is_input_passthrough_running(self):
        thread = getattr(self, "_passthrough_thread", None)
        return thread is not None and thread.is_alive()

    def start_input_passthrough(self):
        """マイクの音を、選んでいる出力先へ流し続ける。戻り値: (開始できたか, 理由)"""
        if self.is_input_passthrough_running():
            return True, ""
        if sounddevice is None:
            return False, "この環境ではマイクを扱えません。"
        # 転送している間は、機材の一覧を作り直させない。並びが変わったのに作り直せなければ開かない（入力も出力も使う。agent/speech/mme.py）
        if not mme.PORTAUDIO.hold(sounddevice, need=mme.BOTH):
            return False, mme.PORTAUDIO.refusal(sounddevice)
        started = False
        try:
            in_name = self.get_audio_input_device()
            in_index = self._resolve_input_device_index(in_name)
            if in_name and in_index is None:
                return False, f"マイク「{in_name}」が見つかりません。"

            out_name = self.get_audio_output_device()
            out_index = self._resolve_output_device_index(out_name)
            if not out_name:
                return False, ("出力先が「既定のデバイス」のままです。\n"
                               "スピーカーへ流すとハウリングするため、"
                               "VB-CABLE等の出力先を選んでから使ってください。")
            if out_index is None:
                return False, f"出力先「{out_name}」が見つかりません。"

            self._passthrough_stop = threading.Event()
            stop_event = self._passthrough_stop

            def run():
                try:
                    channels, rate = self._input_stream_format(in_index)
                    with sounddevice.RawInputStream(
                            samplerate=rate, channels=channels, dtype="int16",
                            device=in_index, blocksize=1024) as source, \
                         sounddevice.RawOutputStream(
                            samplerate=rate, channels=channels, dtype="int16",
                            device=out_index, blocksize=1024) as sink:
                        while not stop_event.is_set():
                            data, _overflowed = source.read(1024)
                            sink.write(data)
                except Exception as e:
                    message = f"⚠️ マイクの転送が止まりました（{str(e).splitlines()[-1][:80]}）。"
                    self._post_to_ui(lambda: self.append_log(message))
                    self._post_to_ui(self._sync_passthrough_ui)
                finally:
                    mme.PORTAUDIO.release()

            self._passthrough_thread = threading.Thread(target=run, daemon=True)
            self._passthrough_thread.start()
            started = True
            return True, ""
        finally:
            if not started:
                mme.PORTAUDIO.release()

    def stop_input_passthrough(self):
        event = getattr(self, "_passthrough_stop", None)
        if event is not None:
            event.set()
        thread = getattr(self, "_passthrough_thread", None)
        if thread is not None:
            thread.join(timeout=2)
        self._passthrough_thread = None

    def _play_beep_once(self, volume_percent):
        """指定音量でビープ音を1回鳴らす（再生が終わるまでブロックする）"""
        if winsound is None:
            return False
        wav_data = self._build_beep_wav(volume_percent)
        if wav_data is None:
            return False
        try:
            winsound.PlaySound(wav_data, winsound.SND_MEMORY)
            return True
        except Exception:
            # WAV再生に失敗した環境では、音量調整なしの従来のビープにフォールバックする
            try:
                winsound.Beep(1000, 400)
                return True
            except Exception:
                return False

    def _prepare_alarm_wav(self):
        """
        現在の設定に応じて、鳴らすWAVデータ(bytes)を用意して返す。
        (wav_data, error_message) を返し、wav_dataがNoneならビープ音で代替する。
        """
        sound_type = self.get_alarm_sound_type()

        if sound_type == ALARM_TYPE_ZUNDAMON:
            voice_selector = self.get_zundamon_speaker_id()
            try:
                return self.synthesize_voice_wav(self.get_zundamon_text(), voice_selector), None
            except Exception as e:
                engine, _ = self._split_voice_selector(voice_selector)
                return None, (
                    f"音声の生成に失敗しました（{e}）。\n"
                    f"{TTS_ENGINES[engine]['label']}が起動しているか確認してください。ビープ音で代替します。"
                )

        if sound_type == ALARM_TYPE_FILE:
            path = self.get_alarm_sound_file()
            if not path or not os.path.exists(path):
                return None, "音声ファイルが見つかりません。ビープ音で代替します。"
            try:
                with open(path, "rb") as f:
                    return f.read(), None
            except Exception as e:
                return None, f"音声ファイルを読み込めませんでした（{e}）。ビープ音で代替します。"

        return None, None  # ビープ音

    def _play_alarm_once(self, wav_data, volume_percent, cancel=NEVER):
        """用意済みのWAV（無ければビープ音）を1回鳴らす。cancel で途中で止まる（ビープ音は短いので止めない）"""
        if wav_data:
            if self._play_wav_bytes(wav_data, volume_percent, cancel):
                return True
        if cancel.cancelled:
            return True
        return self._play_beep_once(volume_percent)

    def test_alarm_sound(self):
        """「試聴」ボタン用。現在の設定・音量で1回だけ鳴らす。"""
        volume = self.get_alarm_volume()
        if volume == 0:
            messagebox.showinfo("音量0", "音量が0のため音は鳴りません。スライダーを上げてください。")
            return

        def run():
            wav_data, error = self._prepare_alarm_wav()
            if error:
                self.after(0, lambda: messagebox.showwarning("アラーム音", error))
            self._play_alarm_once(wav_data, volume)

        threading.Thread(target=run, daemon=True).start()

    def _trigger_alarm(self):
        """タイマー終了時にアラーム音を鳴らし、確認ダイアログを表示する"""
        self.alarm_stop_flag = False
        # OK を押したら、鳴っている途中の音も止める（段階2より前は最後まで鳴ってから止まっていた）。
        # ⚠️ アラームは読み上げの待ち行列には入れない。読み上げが詰まっていても時間どおりに鳴らすため。
        #    読み上げの「⏹ 止める」でも止まらない（止めるのはこのダイアログの OK）
        alarm_cancel = CancelToken()

        if self.timer_sound_enabled_var.get() and winsound is not None:
            volume = self.get_alarm_volume()

            def alarm_loop():
                # 音声の用意は1回だけ行い、ダイアログが閉じられるまで繰り返し鳴らす
                wav_data, error = self._prepare_alarm_wav()
                if error:
                    self.append_log(f"⚠️ {error}")
                while not self.alarm_stop_flag:
                    if not self._play_alarm_once(wav_data, volume, alarm_cancel):
                        break
                    time.sleep(0.3)

            if volume > 0:
                threading.Thread(target=alarm_loop, daemon=True).start()

        def show_alarm_dialog():
            dialog = ctk.CTkToplevel(self)
            self._apply_window_icon(dialog)
            dialog.title("タイマー")
            dialog.geometry("320x150")
            dialog.grab_set()
            dialog.attributes("-topmost", True)

            ctk.CTkLabel(
                dialog, text="⏰ 設定した時間になりました！",
                font=ctk.CTkFont(size=16, weight="bold")
            ).pack(pady=(25, 15))

            def on_ok():
                self.alarm_stop_flag = True
                alarm_cancel.cancel()
                dialog.destroy()

            ctk.CTkButton(dialog, text="OK", command=on_ok, width=100).pack(pady=5)
            dialog.protocol("WM_DELETE_WINDOW", on_ok)

        self.after(0, show_alarm_dialog)

    # ====================================================
    # 🤖 AIタブ（段階3: エージェントの骨組み。設計書/09 の S3）
    # ====================================================
    # ⚠️ 今は「テスト用（模擬）」のAIと、手で入れた出来事だけで動く。GRAVITYのチャットとはまだつながない（S5）。
    #    AIの声はPCの既定の出力（スピーカー）にだけ鳴らす。読み上げの出力先（VB-CABLE など）には流さない（設計書/06 の 9章）
    AGENT_LOG_MAX_LINES = 500

    def build_agent_tab(self):
        self.agent_runtime = None      # 初めて使うときに作る（使わない人の PC に agent_data.db を作らない）
        self.agent_store = None
        self._agent_mock = None
        # GRAVITYのチャット欄の行を AI へ渡すか（段階5）。⚠️ 監視スレッドが読むので Tk の変数ではなく素の値で持つ
        self._agent_gravity_on = self.db.get_setting(self.AGENT_GRAVITY_SETTING, "0") == "1"
        # このアカウントの表示名（監視スレッドが読むので素の値で持つ。設定を保存したら入れ替える）
        self._agent_self_names = AgentConfig.load(self.db.get_setting).self_name_list
        # チャットしている GRAVITY のアカウントの名前（どの GRAVITY か＝Android のユーザーごと）。自分が送った文の行から覚える
        try:
            self._agent_account_names = json.loads(self.db.get_setting(self.AGENT_ACCOUNT_NAMES_SETTING, "") or "{}")
        except ValueError:
            self._agent_account_names = {}
        self._agent_task_names = self._load_task_account_names()
        self._agent_account_votes = {}       # {ユーザー: {名前: 見た回数}}（覚える前の候補）
        self._agent_profiles = load_account_profiles(self.db.get_setting)   # GRAVITYのアカウントごとの設定
        self._agent_persona_target = None    # 人格の欄で編集しているもの（None＝共通の人格、名前＝そのアカウント用）
        self.agent_bridge = GravityChatBridge(self._on_gravity_events, active=self._agent_gravity_active,
                                              self_names=self._agent_my_names,
                                              on_room=self._on_gravity_room,
                                              account=self._gravity_account_info,
                                              on_own_name=self._learn_gravity_account_name)
        self.worker.set_agent_bridge(self.agent_bridge)
        # 監視ワーカーで起きた、AIに関わること（実際に送れたか・チャット欄が隠れたか）も判断のログに出す
        self.worker.agent_note = lambda message: self._post_to_ui(lambda: self._append_agent_log(message))
        self.worker.clipboard_guard = self._clipboard_borrow

        frame = ctk.CTkScrollableFrame(self.tab_agent, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=20, pady=15)

        ctk.CTkLabel(frame, text="🤖 AI（会話に加わるエージェント）",
                     font=ctk.CTkFont(size=16, weight="bold")).pack(anchor="w", pady=(0, 3))
        ctk.CTkLabel(
            frame,
            text="手で入れた出来事に対して、AIが「黙る」か「喋る」かを決める流れを確かめられます。\n"
                 "AIは設定タブ「🤖 AI API」で選んだ提供元を使います（テスト用（模擬）か Gemini）。\n"
                 "「💬 GRAVITYのチャットをAIに渡す」をONにすると、監視中に読んだチャット欄の新しい行もAIに届きます。\n"
                 "応答のしかたは「声（PCのスピーカーだけ）」「声（読み上げの出力先＝ルームへ）」「チャットに書き込む」から選べます。\n"
                 "声は読み上げツール（VOICEVOX / AivisSpeech）で作り、AIは文ごとに声の様子・速さ・抑揚を選びます。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", pady=(0, 10))

        # --- 状態と操作 ---
        control = ctk.CTkFrame(frame)
        control.pack(fill="x", pady=(0, 10))
        self.agent_state_label = ctk.CTkLabel(control, text="状態: 停止中", font=ctk.CTkFont(weight="bold"))
        self.agent_state_label.pack(anchor="w", padx=12, pady=(10, 4))
        self.agent_provider_label = ctk.CTkLabel(control, text="", justify="left", text_color="gray70")
        self.agent_provider_label.pack(anchor="w", padx=12, pady=(0, 6))

        buttons = ctk.CTkFrame(control, fg_color="transparent")
        buttons.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        self.agent_start_btn = ctk.CTkButton(buttons, text="▶ 開始", width=80, fg_color="green",
                                             hover_color="darkgreen", command=self.start_agent)
        self.agent_start_btn.pack(side="left", padx=(0, 5))
        self.agent_stop_btn = ctk.CTkButton(buttons, text="■ 停止", width=80, command=self.stop_agent)
        self.agent_stop_btn.pack(side="left", padx=5)
        self.agent_emergency_btn = ctk.CTkButton(buttons, text="🛑 緊急停止", width=110, fg_color="#B00020",
                                                 hover_color="#7A0016", command=self.emergency_stop_agent)
        self.agent_emergency_btn.pack(side="left", padx=5)
        self.agent_resume_btn = ctk.CTkButton(buttons, text="↩ 再開", width=80, fg_color="#555555",
                                              hover_color="#3a3a3a", command=self.resume_agent)
        self.agent_resume_btn.pack(side="left", padx=5)
        ctk.CTkButton(buttons, text="⏹ 音声を止める", width=120, fg_color="#8B0000", hover_color="#5C0000",
                      command=self.stop_speech).pack(side="left", padx=5)
        # オーナーの合図「静かにして」の解除（PC の前からも戻せる）
        self.agent_unmute_btn = ctk.CTkButton(buttons, text="🔈 静かにを解く", width=120, fg_color="#555555",
                                              hover_color="#3a3a3a", command=self.unmute_agent, state="disabled")
        self.agent_unmute_btn.pack(side="left", padx=5)

        self.agent_gravity_var = ctk.BooleanVar(value=self._agent_gravity_on)
        ctk.CTkSwitch(control, text="💬 GRAVITYのチャットをAIに渡す（メインタブで監視している間だけ）",
                      variable=self.agent_gravity_var, command=self.on_agent_gravity_toggled).pack(
            anchor="w", padx=12, pady=(2, 6))
        self.agent_initiative_var = ctk.BooleanVar(value=AgentConfig.load(self.db.get_setting).initiative_enabled)
        ctk.CTkSwitch(control, text="💭 静かなときに自分から話しかける（5分静かなら考える。15分に1回まで）",
                      variable=self.agent_initiative_var, command=self.on_agent_initiative_toggled).pack(
            anchor="w", padx=12, pady=(0, 6))

        # 話しかけられたら続けて話す（2026-10-16 本人「間を空けなくても連続して会話できるように」。頼まれた機能なので既定ON）
        self.agent_conversation_var = ctk.BooleanVar(value=AgentConfig.load(self.db.get_setting).conversation_enabled)
        ctk.CTkSwitch(control, text="💬 話しかけられたら続けて話す（呼ばれた・話している相手には1分に4回まで。3秒はあける）",
                      variable=self.agent_conversation_var, command=self.on_agent_conversation_toggled).pack(
            anchor="w", padx=12, pady=(0, 6))
        # AI のマイクがミュートなら、声の代わりにチャットで返す（2026-10-16 本人「マイクをミュートにしていることをAIが把握できるように」）
        self.agent_mute_chat_var = ctk.BooleanVar(value=AgentConfig.load(self.db.get_setting).mute_fallback_chat)
        ctk.CTkSwitch(control, text="🎙 AIのマイクがミュートのときは、声の代わりにチャットで返す（声でルームへ答えるとき）",
                      variable=self.agent_mute_chat_var, command=self.on_agent_mute_chat_toggled).pack(
            anchor="w", padx=12, pady=(0, 6))
        # 考え中のつなぎ言葉（2026-10-16 本人「考えてる最中にあーとか、えーととかをいうとか、うーんとかもね」。既定ON）
        self.agent_filler_var = ctk.BooleanVar(value=AgentConfig.load(self.db.get_setting).thinking_fillers)
        ctk.CTkSwitch(control, text="🤔 考え中に「えーと」「うーん」などを言う（声で答えるとき。返事に2秒以上かかったら）",
                      variable=self.agent_filler_var, command=self.on_agent_filler_toggled).pack(anchor="w", padx=12, pady=(0, 6))
        # 返さなかったら考え直す（2026-10-22 本人「無視した場合のこと考えて相手はこう考えるかもしれないと、心の中で考え、
        # 再度返すべきか考える機能欲しい」。既定ON）
        self.agent_reconsider_var = ctk.BooleanVar(value=AgentConfig.load(self.db.get_setting).reconsider_enabled)
        ctk.CTkSwitch(control, text="💭 返さなかったら、相手がどう思うか心の中で考えて、少しあとでもう一度考える（1分に1回まで）",
                      variable=self.agent_reconsider_var, command=self.on_agent_reconsider_toggled).pack(
            anchor="w", padx=12, pady=(0, 6))
        # オーナーに「タスクして」と頼まれたら（2026-10-24）
        self.agent_owner_tasks_var = ctk.BooleanVar(value=AgentConfig.load(self.db.get_setting).owner_tasks_enabled)
        ctk.CTkSwitch(control, text="📋 オーナーにチャットで「タスクして」と頼まれたら、監視を止めてタスクをこなし、終わったらルームに戻る",
                      variable=self.agent_owner_tasks_var, command=self.on_agent_owner_tasks_toggled).pack(
            anchor="w", padx=12, pady=(0, 6))
        # 頼まれたら調べる（2026-10-16 本人「調べるからちょっと待っててねみたいな一言」「チャットの中の話ね」）
        lookup_config = AgentConfig.load(self.db.get_setting)
        self.agent_lookup_var = ctk.BooleanVar(value=lookup_config.lookup_enabled)
        ctk.CTkSwitch(control, text="🔎 頼まれたら調べる（Wikipedia・天気・ウェブ検索・ニュース。調べる前に「待って」の一言を出す）",
                      variable=self.agent_lookup_var, command=self.on_agent_lookup_toggled).pack(
            anchor="w", padx=12, pady=(0, 4))
        wait_row = ctk.CTkFrame(control, fg_color="transparent")
        wait_row.pack(anchor="w", fill="x", padx=40, pady=(0, 6))
        ctk.CTkLabel(wait_row, text="待っての一言:").pack(side="left", padx=(0, 6))
        self.agent_wait_text_entry = ctk.CTkEntry(wait_row, width=260, placeholder_text="空なら一言は出さない")
        self.agent_wait_text_entry.pack(side="left", padx=(0, 6))
        self.agent_wait_text_entry.bind("<Button-3>", self._show_entry_context_menu)
        if lookup_config.lookup_wait_text:
            self.agent_wait_text_entry.insert(0, lookup_config.lookup_wait_text)
        ctk.CTkButton(wait_row, text="💾", width=40, command=self.save_agent_wait_text).pack(side="left")

        self.agent_usage_label = ctk.CTkLabel(control, text="", text_color="gray70", justify="left")
        self.agent_usage_label.pack(anchor="w", padx=12, pady=(0, 10))

        # --- 設定 ---
        settings = ctk.CTkFrame(frame)
        settings.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(settings, text="⚙️ 設定", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=12, pady=(10, 4))
        config = AgentConfig.load(self.db.get_setting)
        row = ctk.CTkFrame(settings, fg_color="transparent")
        row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(row, text="AIの呼ばれ方:", width=110, anchor="w").pack(side="left")
        self.agent_name_entry = ctk.CTkEntry(row, width=260, placeholder_text="例: アイ、アイちゃん（「、」で区切って複数）")
        self.agent_name_entry.pack(side="left", padx=(0, 12))
        self.agent_name_entry.bind("<Button-3>", self._show_entry_context_menu)
        if config.ai_name:      # ⚠️ 空を入れると、薄く出る説明（placeholder）が消える
            self.agent_name_entry.insert(0, config.ai_name)
        self_row = ctk.CTkFrame(settings, fg_color="transparent")
        self_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(self_row, text="自分の\nアカウント名:", width=110, anchor="w", justify="left").pack(side="left")
        self.agent_self_names_entry = ctk.CTkEntry(
            self_row, width=260, placeholder_text="GRAVITYでのこのアカウントの表示名")
        self.agent_self_names_entry.pack(side="left", padx=(0, 8))
        self.agent_self_names_entry.bind("<Button-3>", self._show_entry_context_menu)
        if config.self_names:
            self.agent_self_names_entry.insert(0, config.self_names)
        ctk.CTkLabel(self_row, text="（この名前の発言は、AI自身の発言として扱う）", text_color="gray70").pack(side="left")
        owner_row = ctk.CTkFrame(settings, fg_color="transparent")
        owner_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(owner_row, text="オーナーの名前:", width=110, anchor="w").pack(side="left")
        self.agent_owner_entry = ctk.CTkEntry(owner_row, width=260, placeholder_text="あなたのGRAVITYでの表示名")
        self.agent_owner_entry.pack(side="left", padx=(0, 8))
        self.agent_owner_entry.bind("<Button-3>", self._show_entry_context_menu)
        if config.owner_names:
            self.agent_owner_entry.insert(0, config.owner_names)
        ctk.CTkLabel(owner_row, text="（AIはこの人と親しく話す。規則は同じ）", text_color="gray70").pack(side="left")
        ignored_row = ctk.CTkFrame(settings, fg_color="transparent")
        ignored_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(ignored_row, text="反応しない人:", width=110, anchor="w").pack(side="left")
        self.agent_ignored_entry = ctk.CTkEntry(ignored_row, width=260, placeholder_text="名前を「、」で区切って複数")
        self.agent_ignored_entry.pack(side="left", padx=(0, 8))
        self.agent_ignored_entry.bind("<Button-3>", self._show_entry_context_menu)
        if config.ignored_people:
            self.agent_ignored_entry.insert(0, config.ignored_people)
        ctk.CTkLabel(ignored_row, text="（荒らしなど。この人の発言には反応せず、覚えない。記録には残る）",
                     text_color="gray70").pack(side="left")
        ctk.CTkLabel(row, text="1日にAIを呼ぶ上限:", anchor="w").pack(side="left", padx=(0, 6))
        self.agent_limit_entry = ctk.CTkEntry(row, width=70)
        self.agent_limit_entry.pack(side="left", padx=(0, 4))
        self.agent_limit_entry.insert(0, str(config.daily_call_limit))
        ctk.CTkLabel(row, text="回").pack(side="left", padx=(0, 12))
        ctk.CTkButton(row, text="💾 保存", width=70, command=self.save_agent_settings).pack(side="left")

        model_row = ctk.CTkFrame(settings, fg_color="transparent")
        model_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(model_row, text="Geminiのモデル:", width=110, anchor="w").pack(side="left")
        model_labels = dict(GEMINI_MODELS)
        self.agent_model_var = ctk.StringVar(value=model_labels.get(config.model or GEMINI_DEFAULT_MODEL,
                                                                    model_labels[GEMINI_DEFAULT_MODEL]))
        ctk.CTkOptionMenu(model_row, variable=self.agent_model_var, values=list(model_labels.values()),
                          width=300).pack(side="left")

        cost_row = ctk.CTkFrame(settings, fg_color="transparent")
        cost_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(cost_row, text="費用の上限:", width=110, anchor="w").pack(side="left")
        ctk.CTkLabel(cost_row, text="1日 $").pack(side="left")
        self.agent_cost_day_entry = ctk.CTkEntry(cost_row, width=70)
        self.agent_cost_day_entry.pack(side="left", padx=(2, 12))
        self.agent_cost_day_entry.insert(0, f"{config.daily_cost_limit_usd:g}")
        ctk.CTkLabel(cost_row, text="1か月 $").pack(side="left")
        self.agent_cost_month_entry = ctk.CTkEntry(cost_row, width=70)
        self.agent_cost_month_entry.pack(side="left", padx=(2, 12))
        self.agent_cost_month_entry.insert(0, f"{config.monthly_cost_limit_usd:g}")
        ctk.CTkLabel(cost_row, text="（見積もり。8割で知らせ、超えたらAIを呼ばない）", text_color="gray70").pack(side="left")

        mock_row = ctk.CTkFrame(settings, fg_color="transparent")
        mock_row.pack(anchor="w", fill="x", padx=12, pady=(0, 10))
        ctk.CTkLabel(mock_row, text="模擬AIの返事:", width=110, anchor="w").pack(side="left")
        self.agent_mock_mode_var = ctk.StringVar(value=MOCK_MODE_LABELS[MOCK_MODE_SCRIPT])
        ctk.CTkOptionMenu(mock_row, variable=self.agent_mock_mode_var, values=list(MOCK_MODE_LABELS.values()),
                          command=self.on_agent_mock_mode_selected, width=280).pack(side="left")

        output_row = ctk.CTkFrame(settings, fg_color="transparent")
        output_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(output_row, text="応答のしかた:", width=110, anchor="w").pack(side="left")
        self.agent_output_var = ctk.StringVar(value=self.AGENT_OUTPUT_LABELS[config.output_mode])
        ctk.CTkOptionMenu(output_row, variable=self.agent_output_var, values=list(self.AGENT_OUTPUT_LABELS.values()),
                          command=self.on_agent_output_selected, width=260).pack(side="left", padx=(0, 12))
        ctk.CTkLabel(output_row, text="チャットに送る前に:").pack(side="left", padx=(0, 6))
        self.agent_chat_send_var = ctk.StringVar(value=self.AGENT_CHAT_SEND_LABELS[config.chat_send_mode])
        ctk.CTkOptionMenu(output_row, variable=self.agent_chat_send_var,
                          values=list(self.AGENT_CHAT_SEND_LABELS.values()),
                          command=self.on_agent_chat_send_selected, width=220).pack(side="left")
        self.agent_mention_var = ctk.BooleanVar(value=config.chat_mention)
        ctk.CTkSwitch(settings, text="特定の人にチャットで返すときは、文の頭にメンション（@名前）を付ける",
                      variable=self.agent_mention_var, command=self.on_agent_mention_toggled).pack(anchor="w", padx=12, pady=(0, 4))
        self.agent_emoji_var = ctk.BooleanVar(value=config.chat_emoji)
        ctk.CTkSwitch(settings, text="チャットで気持ちをGRAVITYの顔で表す（[にこやか] など。AIが1〜2個まで選ぶ。真面目な話では控えめに）",
                      variable=self.agent_emoji_var, command=self.on_agent_emoji_toggled).pack(anchor="w", padx=12, pady=(0, 4))
        ctk.CTkLabel(settings, text="チャットは1分に1通・1時間に20通まで（話しかけられたときは、続けて話すがONなら1分に4回まで）。"
                                    "送るのはメインタブの監視です（監視していないと送れません）。",
                     text_color="gray70").pack(anchor="w", padx=12, pady=(0, 10))

        self.build_agent_accounts_section(frame)
        self.build_agent_hearing_section(frame)
        self.build_agent_persona_section(frame)
        self.build_agent_memory_section(frame)

        # --- 手で出来事を入れる ---
        manual = ctk.CTkFrame(frame)
        manual.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(manual, text="📥 出来事を入れて試す", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=12, pady=(10, 2))
        ctk.CTkLabel(manual, text="ルームで誰かが発言した、という出来事を手で作ります。続けて入れると、まとめて1回だけ判断します。",
                     justify="left", text_color="gray70").pack(anchor="w", padx=12, pady=(0, 6))
        who_row = ctk.CTkFrame(manual, fg_color="transparent")
        who_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(who_row, text="名前:", width=50, anchor="w").pack(side="left")
        self.agent_event_name_entry = ctk.CTkEntry(who_row, width=140)
        self.agent_event_name_entry.pack(side="left", padx=(0, 12))
        self.agent_event_name_entry.insert(0, "テスト")
        ctk.CTkLabel(who_row, text="種類:", anchor="w").pack(side="left", padx=(0, 6))
        self.agent_event_kind_var = ctk.StringVar(value="発言")
        ctk.CTkOptionMenu(who_row, variable=self.agent_event_kind_var, values=["発言", "お知らせ"],
                          width=110).pack(side="left")
        text_row = ctk.CTkFrame(manual, fg_color="transparent")
        text_row.pack(anchor="w", fill="x", padx=12, pady=(0, 10))
        ctk.CTkLabel(text_row, text="本文:", width=50, anchor="w").pack(side="left")
        self.agent_event_text_entry = ctk.CTkEntry(text_row, width=420, placeholder_text="例: 今日の晩ごはん何にした？")
        self.agent_event_text_entry.pack(side="left", padx=(0, 6))
        self.agent_event_text_entry.bind("<Return>", lambda e: self.submit_agent_manual_event())
        self.agent_event_text_entry.bind("<Button-3>", self._show_entry_context_menu)
        ctk.CTkButton(text_row, text="📥 入れる", width=80, command=self.submit_agent_manual_event).pack(side="left")

        # --- 判断のログ ---
        log_section = ctk.CTkFrame(frame)
        log_section.pack(fill="x", pady=(0, 10))
        log_head = ctk.CTkFrame(log_section, fg_color="transparent")
        log_head.pack(anchor="w", fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(log_head, text="🧾 判断のログ", font=ctk.CTkFont(weight="bold")).pack(side="left")
        ctk.CTkButton(log_head, text="🧹 消去", width=70, fg_color="gray", hover_color="#444444",
                      command=self.clear_agent_log).pack(side="left", padx=(12, 0))
        self.agent_log_textbox = ctk.CTkTextbox(log_section, height=220, state="disabled", wrap="word")
        self.agent_log_textbox.pack(fill="x", padx=12, pady=(0, 12))

        # 前にAIを使ったことがあれば、保存した人格と記憶を出す（使ったことが無ければ記録のファイルは作らない）
        if os.path.exists(AGENT_DB_FILE) and self._ensure_agent_runtime() is not None:
            self._fill_agent_persona(self.agent_runtime.common_persona())
        self.refresh_agent_memory_list()
        self.refresh_agent_accounts()
        self._refresh_agent_provider_label()
        self._refresh_agent_state()

    # 人格の欄の上限（文字数・行数）。長すぎると毎回AIへ送る量が増える
    PERSONA_LIMITS = {"name": 20, "summary": 300, "character": 600, "speaking_style": 200}
    PERSONA_MAX_LINES = {"boundaries": 10, "example_lines": 5}
    PERSONA_LINE_CHARS = 60

    def build_agent_persona_section(self, parent):
        """人格（話し方・性格）の設定（設計書/04 の 7章）。判断の規則や上限は変えない"""
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(section, text="🎭 人格", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=12, pady=(10, 2))
        ctk.CTkLabel(section, text="AIの話し方・性格です。文の作り方にだけ効きます（喋る回数や間の規則は変わりません）。\n"
                                   "声は読み上げタブの声を使います。",
                     justify="left", text_color="gray70").pack(anchor="w", padx=12, pady=(0, 6))
        self.agent_persona_widgets = {}

        def add_entry(key, label):
            row = ctk.CTkFrame(section, fg_color="transparent")
            row.pack(anchor="w", fill="x", padx=12, pady=(0, 4))
            ctk.CTkLabel(row, text=label, width=110, anchor="w", justify="left").pack(side="left")
            entry = ctk.CTkEntry(row, width=520)
            entry.pack(side="left")
            entry.bind("<Button-3>", self._show_entry_context_menu)
            self.agent_persona_widgets[key] = entry

        def add_box(key, label, height):
            row = ctk.CTkFrame(section, fg_color="transparent")
            row.pack(anchor="w", fill="x", padx=12, pady=(0, 4))
            ctk.CTkLabel(row, text=label, width=110, anchor="nw", justify="left").pack(side="left", anchor="n")
            box = ctk.CTkTextbox(row, width=520, height=height, wrap="word")
            box.pack(side="left")
            self.agent_persona_widgets[key] = box

        add_entry("name", "名前（空なら\nAIの名前）:")
        add_box("summary", "要約:", 50)
        add_box("character", "性格:", 70)
        add_entry("speaking_style", "話し方:")
        add_box("boundaries", "しないこと\n（1行に1つ）:", 70)
        add_box("example_lines", "口調の例\n（1行に1つ）:", 50)
        # 声（2026-10-16: アカウントごとの人格で声も変えられるように。前は人格に声を選ぶところが無かった）
        voice_row = ctk.CTkFrame(section, fg_color="transparent")
        voice_row.pack(anchor="w", fill="x", padx=12, pady=(0, 4))
        ctk.CTkLabel(voice_row, text="声:", width=110, anchor="w").pack(side="left")
        self.agent_persona_voice_var = ctk.StringVar(value=self.PERSONA_VOICE_DEFAULT)
        self.agent_persona_voice_menu = ctk.CTkOptionMenu(voice_row, variable=self.agent_persona_voice_var,
                                                          values=self._persona_voice_labels(), width=360)
        self.agent_persona_voice_menu.pack(side="left", padx=(0, 6))
        ctk.CTkLabel(voice_row, text="（読み上げツールの声。AIは文ごとに同じキャラのスタイルを選びます）",
                     text_color="gray70").pack(side="left")
        self.agent_persona_target_label = ctk.CTkLabel(section, text="", anchor="w", text_color="#8ab4f8")
        self.agent_persona_target_label.pack(anchor="w", padx=12, pady=(2, 0))
        buttons = ctk.CTkFrame(section, fg_color="transparent")
        buttons.pack(anchor="w", fill="x", padx=12, pady=(2, 10))
        ctk.CTkButton(buttons, text="💾 人格を保存", width=120, command=self.save_agent_persona).pack(side="left", padx=(0, 6))
        ctk.CTkButton(buttons, text="↺ 既定に戻す", width=110, fg_color="#555555", hover_color="#3a3a3a",
                      command=self.reset_agent_persona).pack(side="left", padx=(0, 6))
        ctk.CTkButton(buttons, text="↩ 共通の人格を編集", width=140, fg_color="#555555", hover_color="#3a3a3a",
                      command=self.edit_common_agent_persona).pack(side="left")
        self._fill_agent_persona(Persona())
        self._refresh_agent_persona_target()

    # --- GRAVITYのアカウントごとの設定（2026-10-16 本人「全部やろうか」。アカウントは GRAVITY のアカウントだけ） ---
    MEMORY_FILTER_ALL = "すべて"
    MEMORY_FILTER_UNKNOWN = "（アカウント不明）"
    NO_ACCOUNT_YET = "（まだ分かりません）"

    def build_agent_accounts_section(self, parent):
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(section, text="🪪 GRAVITYのアカウント", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=12, pady=(10, 2))
        ctk.CTkLabel(section, text="AIを動かすGRAVITYのアカウントごとに、呼ばれ方・オーナーの名前・人格を変えられます。\n"
                                   "空の欄は「⚙️ 設定」の値と、共通の人格を使います。記憶とファイルは、いつもアカウントごとに分かれます。",
                     justify="left", text_color="gray70").pack(anchor="w", padx=12, pady=(0, 6))
        self.agent_account_now_label = ctk.CTkLabel(section, text="", anchor="w")
        self.agent_account_now_label.pack(anchor="w", padx=12, pady=(0, 4))
        row = ctk.CTkFrame(section, fg_color="transparent")
        row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(row, text="アカウント:", width=110, anchor="w").pack(side="left")
        self.agent_account_var = ctk.StringVar(value=self.NO_ACCOUNT_YET)
        self.agent_account_menu = ctk.CTkOptionMenu(row, variable=self.agent_account_var, values=[self.NO_ACCOUNT_YET],
                                                    width=260, command=lambda _value: self._fill_agent_account_profile())
        self.agent_account_menu.pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="🔄", width=40, fg_color="#555555", hover_color="#3a3a3a",
                      command=self.refresh_agent_accounts).pack(side="left")
        name_row = ctk.CTkFrame(section, fg_color="transparent")
        name_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(name_row, text="AIの呼ばれ方:", width=110, anchor="w").pack(side="left")
        self.agent_profile_name_entry = ctk.CTkEntry(name_row, width=260, placeholder_text="空なら「⚙️ 設定」の呼ばれ方")
        self.agent_profile_name_entry.pack(side="left", padx=(0, 8))
        self.agent_profile_name_entry.bind("<Button-3>", self._show_entry_context_menu)
        owner_row = ctk.CTkFrame(section, fg_color="transparent")
        owner_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(owner_row, text="オーナーの名前:", width=110, anchor="w").pack(side="left")
        self.agent_profile_owner_entry = ctk.CTkEntry(owner_row, width=260, placeholder_text="空なら「⚙️ 設定」のオーナー")
        self.agent_profile_owner_entry.pack(side="left", padx=(0, 8))
        self.agent_profile_owner_entry.bind("<Button-3>", self._show_entry_context_menu)
        ctk.CTkButton(owner_row, text="💾 このアカウントに保存", width=170,
                      command=self.save_agent_account_profile).pack(side="left")
        persona_row = ctk.CTkFrame(section, fg_color="transparent")
        persona_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        self.agent_profile_persona_label = ctk.CTkLabel(persona_row, text="", width=260, anchor="w")
        self.agent_profile_persona_label.pack(side="left", padx=(0, 8))
        ctk.CTkButton(persona_row, text="🎭 このアカウントの人格を編集", width=190,
                      command=self.edit_agent_account_persona).pack(side="left", padx=(0, 6))
        ctk.CTkButton(persona_row, text="↺ 共通の人格に戻す", width=140, fg_color="#555555", hover_color="#3a3a3a",
                      command=self.clear_agent_account_persona).pack(side="left")
        move_row = ctk.CTkFrame(section, fg_color="transparent")
        move_row.pack(anchor="w", fill="x", padx=12, pady=(0, 10))
        self.agent_unknown_memories_label = ctk.CTkLabel(move_row, text="", anchor="w", text_color="gray70")
        self.agent_unknown_memories_label.pack(side="left", padx=(0, 8))
        self.agent_unknown_memories_button = ctk.CTkButton(
            move_row, text="📦 このアカウントの記憶にする", width=190, fg_color="#555555", hover_color="#3a3a3a",
            command=self.move_unknown_agent_memories)
        self.agent_unknown_memories_button.pack(side="left")

    # --- 声を聞く（2026-10-16 本人「iPad mini 6から音を拾う仕組み」→「1から6まで」の6） ---
    NO_INPUT_DEVICE = "（音声入力が見つかりません）"
    NO_OWNER_MIC = "（使わない）"
    HEARING_THRESHOLD_MAX = 0.2

    def build_agent_hearing_section(self, parent):
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(section, text="👂 声を聞く（PCの音声入力。iPadなど）", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=12, pady=(10, 2))
        ctk.CTkLabel(section, text="ルームの音をPCの音声入力に入れると（iPadをライン入力につなぐ・仮想ケーブル など）、"
                                   "話し声を文字にしてAIに渡します。\n"
                                   "誰が話したかは分かりません。音はPCに保存しません。BGMが流れていると音楽も拾うので、"
                                   "下の音量の表示を見て、しきい値を声だけが超えるくらいにしてください。",
                     justify="left", text_color="gray70").pack(anchor="w", padx=12, pady=(0, 6))
        config = AgentConfig.load(self.db.get_setting)
        self._voice_listener = None
        self._owner_mic_listener = None          # オーナーのマイク（任意）
        self._voice_listener_factory = VoiceListener
        self.agent_hearing_var = ctk.BooleanVar(value=config.hearing_enabled)
        ctk.CTkSwitch(section, text="👂 声を聞く（文字にするために、音をAIの提供元へ送ります）", variable=self.agent_hearing_var,
                      command=self.on_agent_hearing_toggled).pack(anchor="w", padx=12, pady=(0, 6))
        row = ctk.CTkFrame(section, fg_color="transparent")
        row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(row, text="音声入力:", width=110, anchor="w").pack(side="left")
        self.agent_hearing_device_var = ctk.StringVar(value=config.hearing_device or self.NO_INPUT_DEVICE)
        self.agent_hearing_device_menu = ctk.CTkOptionMenu(row, variable=self.agent_hearing_device_var,
                                                           values=[self.NO_INPUT_DEVICE], width=320,
                                                           command=self.on_agent_hearing_device_selected)
        self.agent_hearing_device_menu.pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="🔄", width=40, fg_color="#555555", hover_color="#3a3a3a",
                      command=self.refresh_agent_hearing_devices).pack(side="left")
        level_row = ctk.CTkFrame(section, fg_color="transparent")
        level_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(level_row, text="しきい値:", width=110, anchor="w").pack(side="left")
        self.agent_hearing_threshold = ctk.CTkSlider(level_row, from_=0.005, to=self.HEARING_THRESHOLD_MAX, width=200,
                                                     command=self.on_agent_hearing_threshold_changed)
        self.agent_hearing_threshold.set(min(self.HEARING_THRESHOLD_MAX, max(0.005, config.hearing_threshold)))
        self.agent_hearing_threshold.pack(side="left", padx=(0, 10))
        ctk.CTkLabel(level_row, text="今の音量:").pack(side="left", padx=(0, 4))
        self.agent_hearing_level = ctk.CTkProgressBar(level_row, width=160)
        self.agent_hearing_level.set(0)
        self.agent_hearing_level.pack(side="left")
        owner_mic_row = ctk.CTkFrame(section, fg_color="transparent")
        owner_mic_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(owner_mic_row, text="オーナーの\nマイク（任意）:", width=110, anchor="w", justify="left").pack(side="left")
        self.agent_owner_mic_var = ctk.StringVar(value=config.hearing_owner_device or self.NO_OWNER_MIC)
        self.agent_owner_mic_menu = ctk.CTkOptionMenu(owner_mic_row, variable=self.agent_owner_mic_var,
                                                      values=[self.NO_OWNER_MIC], width=320,
                                                      command=self.on_agent_owner_mic_selected)
        self.agent_owner_mic_menu.pack(side="left", padx=(0, 6))
        ctk.CTkLabel(owner_mic_row, text="（ここで聞いた声はオーナーの声。声でも「静かにして」などが効く）",
                     text_color="gray70").pack(side="left")
        hint_row = ctk.CTkFrame(section, fg_color="transparent")
        hint_row.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(hint_row, text="聞き取りの\nヒント:", width=110, anchor="w", justify="left").pack(side="left")
        self.agent_hearing_hints_entry = ctk.CTkEntry(hint_row, width=320,
                                                      placeholder_text="よく出る名前・言葉を「、」で区切って（聞き間違いを直すのに使う）")
        self.agent_hearing_hints_entry.pack(side="left", padx=(0, 6))
        self.agent_hearing_hints_entry.bind("<Button-3>", self._show_entry_context_menu)
        if config.hearing_hints:
            self.agent_hearing_hints_entry.insert(0, config.hearing_hints)
        ctk.CTkButton(hint_row, text="💾", width=40, command=self.save_agent_hearing_hints).pack(side="left")
        self.agent_hearing_status = ctk.CTkLabel(section, text="止まっています", anchor="w", text_color="gray70")
        self.agent_hearing_status.pack(anchor="w", padx=12, pady=(0, 10))
        self.refresh_agent_hearing_devices()

    def refresh_agent_hearing_devices(self):
        # 一覧を読み直せないとき（ほかの流れが開いている・PortAudio を立ち上げ直せない）は古い一覧のまま。選んでいた入力は替えない。
        # ⚠️ 読み直せたかは、一覧を作った後の状態で見る（一覧を作るときにも読み直すので、先に見ると食い違う）
        with mme.PORTAUDIO.lock:
            devices = list_voice_input_devices()
            fresh = sounddevice is None or mme.INPUT not in mme.PORTAUDIO.stale(sounddevice)
        self.agent_hearing_device_menu.configure(values=devices or [self.NO_INPUT_DEVICE])
        self.agent_owner_mic_menu.configure(values=[self.NO_OWNER_MIC] + devices)
        if not fresh:
            self._append_agent_log("ℹ️ " + mme.PORTAUDIO.refusal(sounddevice, listing=True).replace("\n", ""))
            return
        if self.agent_owner_mic_var.get() not in devices:
            self.agent_owner_mic_var.set(self.NO_OWNER_MIC)
        current = self.agent_hearing_device_var.get()
        if current not in devices:
            saved = self.db.get_setting("agent.hearing_device", "") or ""
            self.agent_hearing_device_var.set(saved if saved in devices else (devices[0] if devices else self.NO_INPUT_DEVICE))

    def _selected_hearing_device(self):
        device = self.agent_hearing_device_var.get()
        return "" if device == self.NO_INPUT_DEVICE else device

    def on_agent_hearing_toggled(self):
        on = bool(self.agent_hearing_var.get())
        if on and not messagebox.askyesno(
                "声を聞く",
                "PCの音声入力（iPadをつないだライン入力など）から、ルームの話し声を聞いて文字にし、AIに渡します。\n"
                "文字にするために、ルームの他の人の声をAIの提供元へ送ります。音はPCに保存しません"
                "（文字にした内容は、チャットと同じように記録・ファイルに残ることがあります）。\n"
                "誰が話したかは分かりません。1時間に文字にするのは10分ぶんまでです（BGMを拾うとすぐ上限になります）。\n\n"
                "声を聞くようにしますか？"):
            self.agent_hearing_var.set(False)
            return
        if on and not self._selected_hearing_device():
            messagebox.showinfo("声を聞く", "音声入力が見つかりません。iPadなどをつないでから「🔄」を押してください。")
            self.agent_hearing_var.set(False)
            return
        self.db.save_setting("agent.hearing_enabled", "1" if on else "0")
        self.db.save_setting("agent.hearing_device", self._selected_hearing_device())
        if self.agent_runtime is not None:
            self.agent_runtime.config.hearing_enabled = on
            self.agent_runtime.config.hearing_device = self._selected_hearing_device()
        if on:
            self._append_agent_log(f"👂 声を聞きます（{self._selected_hearing_device()}）。"
                                   + ("" if self.agent_runtime is not None and self.agent_runtime.running
                                      else "「▶ 開始」すると聞き始めます。"))
            self._check_hearing_route(self._selected_hearing_device(), popup=True)
            self._start_voice_listener(route_checked=True)
        else:
            self._stop_voice_listener()
            self._append_agent_log("👂 声を聞くのをやめました。")

    def save_agent_hearing_hints(self):
        """聞き取りのヒント（文字にするときに渡す名前・言葉）"""
        hints = self.agent_hearing_hints_entry.get().strip()
        if len(hints) > AGENT_IGNORED_MAX_CHARS:
            messagebox.showwarning("声を聞く", f"聞き取りのヒントは、全部で{AGENT_IGNORED_MAX_CHARS}文字までにしてください。")
            return
        self.db.save_setting("agent.hearing_hints", hints)
        if self.agent_runtime is not None:
            self.agent_runtime.config.hearing_hints = hints
        self._append_agent_log(f"👂 聞き取りのヒントを保存しました（{hints or 'なし'}）。")

    def _hearing_route(self, device):
        """
        選んだ聞く入力で、ルームの音が取れるか (ok, 説明)。MuMu のスピーカーの設定を読んで確かめる（agent.hearing.assess_hearing_input）。
        2026-10-16 は MuMu のスピーカーが既定の出力で CABLE Output には読み上げしか来ず、2026-10-19 は MuMu のスピーカーが
        CABLE Input で CABLE Output が正しかった（流し方で正しい入力が逆になる）
        """
        manager = MuMuController(manager_path=self.db.get_setting("mumu_manager_path", "") or "").resolve_manager_path()
        return assess_hearing_input(
            device, mumu_speakers(manager), tts_output=self.db.get_setting("audio_output_device", "") or "",
            default_output=default_output_name() if device == LOOPBACK_DEFAULT else "")

    def _check_hearing_route(self, device, popup):
        """聞く入力でルームの音が取れないなら知らせる（popup なら窓でも）。取れるときは判断のログに1行。戻り値は ok"""
        ok, why = self._hearing_route(device)
        if ok is False:
            self._append_agent_log(f"⚠️ 👂 {why}")
            if popup:
                messagebox.showwarning("声を聞く", why)
        elif why:
            self._append_agent_log(f"👂 {why}")
        return ok

    def on_agent_hearing_device_selected(self, _value=None):
        device = self._selected_hearing_device()
        self._check_hearing_route(device, popup=True)
        self.db.save_setting("agent.hearing_device", device)
        if self.agent_runtime is not None:
            self.agent_runtime.config.hearing_device = device
        if self._voice_listener is not None:          # 聞いている途中なら、新しい入力で聞き直す
            self._stop_voice_listener()
            self._start_voice_listener()

    def _owner_mic_problem(self, device):
        return owner_mic_problem(device, self._selected_hearing_device(),
                                 self.db.get_setting("audio_output_device", "") or "")

    def on_agent_owner_mic_selected(self, _value=None):
        device = self.agent_owner_mic_var.get()
        device = "" if device == self.NO_OWNER_MIC else device
        problem = self._owner_mic_problem(device)
        if problem:                                    # ルームの音・AI の声が流れる入力は、オーナーの声にしない（2026-10-22）
            messagebox.showwarning("オーナーのマイク", problem)
            self.agent_owner_mic_var.set(self.NO_OWNER_MIC)
            device = ""
        self.db.save_setting("agent.hearing_owner_device", device)
        if self.agent_runtime is not None:
            self.agent_runtime.config.hearing_owner_device = device
        if self._voice_listener is not None:          # 聞いている途中なら、聞き直す
            self._stop_voice_listener()
            self._start_voice_listener()
        self._append_agent_log(f"👂 オーナーのマイク: {device or '使わない'}")

    def on_agent_hearing_threshold_changed(self, value):
        value = round(float(value), 3)
        self.db.save_setting("agent.hearing_threshold", str(value))
        if self.agent_runtime is not None:
            self.agent_runtime.config.hearing_threshold = value
        if self._voice_listener is not None:
            self._voice_listener.set_threshold(value)

    def _start_voice_listener(self, route_checked=False):
        """AIが動いていて、声を聞くがONで、入力が選んであれば聞き始める。route_checked なら入力の確かめは済んでいる"""
        runtime = self.agent_runtime
        device = self._selected_hearing_device()
        if (self._voice_listener is not None or runtime is None or not runtime.running
                or not self.agent_hearing_var.get() or not device):
            return
        listener = self._voice_listener_factory(
            device, float(self.agent_hearing_threshold.get()), self._on_voice_segment,
            on_error=lambda message: write_error_log(f"声を聞くところでエラー: {message}"),
            on_activity=runtime.on_voice_activity)       # 話している間は、AI が喋り始めない
        ok, why = listener.start()
        if not ok:
            self._append_agent_log(f"⚠️ {why}")
            self.agent_hearing_status.configure(text=why)
            return
        self._voice_listener = listener
        runtime.config.hearing_active = True       # AI に「ルームの声も届く」と伝える
        self.agent_hearing_status.configure(text=f"聞いています（{device}）")
        # 前から保存してある入力でも確かめる（2026-10-19: 選び直したときしか知らせず、合わない入力を黙って聞き続けていた）
        ok = self._hearing_route(device)[0] if route_checked else self._check_hearing_route(device, popup=False)
        if ok is False:
            self.agent_hearing_status.configure(text=f"聞いています（{device}）— ⚠️ この入力ではルームの声が聞こえません")
        self._start_owner_mic(runtime)
        self._poll_voice_level()

    def _start_owner_mic(self, runtime):
        """オーナーのマイク（任意）も聞く。ここで聞いた声はオーナーの声（オーナーの名前が要る）"""
        device = self.agent_owner_mic_var.get()
        if device == self.NO_OWNER_MIC or not device:
            return
        problem = self._owner_mic_problem(device)
        if problem:                                    # 前から保存してあった場合も、ここで止める
            self._append_agent_log(f"⚠️ オーナーのマイク: {problem}")
            return
        owners = runtime.config.owner_name_list
        if not owners:
            self._append_agent_log("⚠️ オーナーのマイクを使うには、「⚙️ 設定」でオーナーの名前を入れてください。")
            return
        owner = owners[0]
        listener = self._voice_listener_factory(
            device, float(self.agent_hearing_threshold.get()),
            lambda wav, seconds: self._on_voice_segment(wav, seconds, speaker=owner),
            on_error=lambda message: write_error_log(f"オーナーのマイクを聞くところでエラー: {message}"),
            on_activity=runtime.on_voice_activity)
        ok, why = listener.start()
        if not ok:
            self._append_agent_log(f"⚠️ オーナーのマイク: {why}")
            return
        self._owner_mic_listener = listener
        self._append_agent_log(f"👂 オーナーのマイクも聞いています（{device}。ここの声は「{owner}」の声）。")

    def _stop_voice_listener(self):
        owner_mic, self._owner_mic_listener = getattr(self, "_owner_mic_listener", None), None
        if owner_mic is not None:
            owner_mic.stop()
        listener, self._voice_listener = self._voice_listener, None
        if self.agent_runtime is not None:
            self.agent_runtime.config.hearing_active = False    # AI に「声は聞こえていない」と伝える
        if listener is not None:
            listener.stop()
            if self.agent_runtime is not None:
                self.agent_runtime.on_voice_activity(False)     # 聞くのをやめたら「話している」も終わり
        self.agent_hearing_level.set(0)
        self.agent_hearing_status.configure(text="止まっています")

    def _on_voice_segment(self, wav, seconds, speaker=None):
        """聞くスレッドから。文字にしてAIへ（runtime.hear が提供元へ送る）。⚠️ Tk に触らない"""
        runtime = self.agent_runtime
        if runtime is None:
            return
        text = runtime.hear(wav, seconds, speaker=speaker)
        if text:
            self._post_to_ui(lambda: self.agent_hearing_status.configure(
                text=f"聞いています — 最後に聞こえた: 「{text[:40]}」"))

    def _poll_voice_level(self):
        listener = self._voice_listener
        if listener is None:
            return
        self.agent_hearing_level.set(min(1.0, listener.level / self.HEARING_THRESHOLD_MAX))
        self.after(200, self._poll_voice_level)

    def _known_gravity_accounts(self):
        """選べる GRAVITY のアカウント（覚えた名前・タスク機能の名前・設定の名前・アカウントごとの設定・記憶があるもの）"""
        names = []

        def add(name):
            name = clean_display_name(name or "")
            if name and name not in names:
                names.append(name)
        current, named = self._gravity_account_info()
        if named:
            add(current)
        for name in list(self._agent_account_names.values()) + list(self._agent_task_names.values()):
            add(name)
        for name in self._agent_self_names:
            add(name)
        for name in self._agent_profiles:
            add(name)
        store = self.agent_store
        if store is not None:
            for account, _count in store.memory_accounts():
                add(account)
        return names

    def _selected_agent_account(self):
        account = self.agent_account_var.get()
        return "" if account == self.NO_ACCOUNT_YET else account

    def refresh_agent_accounts(self):
        """アカウントの区画を今の状態にする（覚えた名前・設定・人格・アカウント不明の記憶）"""
        current, named = self._gravity_account_info()
        self.agent_account_now_label.configure(
            text=f"今チャットしているアカウント: {current}" + ("" if named else "（名前はまだ分かりません）"))
        accounts = self._known_gravity_accounts()
        self.agent_account_menu.configure(values=accounts or [self.NO_ACCOUNT_YET])
        if self.agent_account_var.get() not in accounts:
            self.agent_account_var.set(accounts[0] if accounts else self.NO_ACCOUNT_YET)
        self._fill_agent_account_profile()

    def _fill_agent_account_profile(self):
        account = self._selected_agent_account()
        profile = self._agent_profiles.get(account, {})
        for entry, key in ((self.agent_profile_name_entry, "ai_name"), (self.agent_profile_owner_entry, "owner_names")):
            entry.delete(0, "end")
            if profile.get(key):         # ⚠️ 空を入れると、薄く出る説明（placeholder）が消える
                entry.insert(0, profile[key])
        runtime = self.agent_runtime if self._agent_memory_store() is not None else None
        own = runtime.account_persona(account) if (runtime is not None and account) else None
        self.agent_profile_persona_label.configure(
            text="人格: このアカウント用の人格" if own is not None else "人格: 共通の人格を使う")
        store = self.agent_store
        unknown = dict(store.memory_accounts()).get("", 0) if store is not None else 0
        self.agent_unknown_memories_label.configure(
            text=f"アカウントが分からない古い記憶: {unknown}件" if unknown else "アカウントが分からない記憶はありません")
        self.agent_unknown_memories_button.configure(state="normal" if unknown and account else "disabled")

    def save_agent_account_profile(self):
        account = self._selected_agent_account()
        if not account:
            messagebox.showinfo("AI", "アカウントがまだ分かりません。GRAVITYのチャットにつないで、AIか自分が何か送ると分かります。")
            return
        name = self.agent_profile_name_entry.get().strip()
        owner = self.agent_profile_owner_entry.get().strip()
        if max(len(name), len(owner)) > AGENT_NAMES_MAX_CHARS:
            messagebox.showwarning("AI", f"呼ばれ方・オーナーの名前は、それぞれ{AGENT_NAMES_MAX_CHARS}文字までにしてください。")
            return
        profiles = dict(self._agent_profiles)
        if name or owner:
            profiles[account] = {"ai_name": name, "owner_names": owner}
        else:
            profiles.pop(account, None)
        save_account_profiles(self.db.save_setting, profiles)
        self._agent_profiles = profiles
        if self.agent_runtime is not None:
            self.agent_runtime.config.account_profiles = profiles
        self._append_agent_log(f"🪪 「{account}」の設定を保存しました（呼ばれ方: {name or '共通'}、オーナー: {owner or '共通'}）。")

    def edit_agent_account_persona(self):
        """人格の欄に、このアカウント用の人格（無ければ共通の人格を写したもの）を出して、編集先をこのアカウントにする"""
        account = self._selected_agent_account()
        if not account:
            messagebox.showinfo("AI", "アカウントがまだ分かりません。GRAVITYのチャットにつないで、AIか自分が何か送ると分かります。")
            return
        runtime = self._ensure_agent_runtime()
        if runtime is None:
            return
        self._agent_persona_target = account
        self._fill_agent_persona(runtime.account_persona(account) or runtime.common_persona())
        self._refresh_agent_persona_target()
        self._append_agent_log(f"🎭 下の「🎭 人格」の欄で、「{account}」用の人格を編集できます（保存するまで使われません）。")

    def clear_agent_account_persona(self):
        account = self._selected_agent_account()
        runtime = self._ensure_agent_runtime() if account else None
        if runtime is None or runtime.account_persona(account) is None:
            messagebox.showinfo("AI", "このアカウント用の人格はありません（共通の人格を使っています）。")
            return
        if not messagebox.askyesno("AI", f"「{account}」用の人格を消して、共通の人格に戻しますか？"):
            return
        runtime.clear_account_persona(account)
        if self._agent_persona_target == account:
            self.edit_common_agent_persona()
        self._append_agent_log(f"🎭 「{account}」は共通の人格に戻りました。")
        self._fill_agent_account_profile()

    def move_unknown_agent_memories(self):
        """アカウントが分からない古い記憶（アカウントごとに分ける前に覚えたもの）を、選んだアカウントの記憶にする"""
        account = self._selected_agent_account()
        store = self._agent_memory_store()
        count = dict(store.memory_accounts()).get("", 0) if store is not None else 0
        if not account or not count:
            return
        if not messagebox.askyesno("記憶", f"アカウントが分からない記憶{count}件を、「{account}」の記憶にしますか？\n"
                                           "（アカウントごとに分ける前に覚えたものです。あとから分け直すことはできません）"):
            return
        moved = self.agent_runtime.move_account("", account)
        self._append_agent_log(f"📦 アカウントが分からない記憶{moved}件を「{account}」の記憶にしました。")
        self.refresh_agent_memory_list()
        self._fill_agent_account_profile()

    # --- 記憶（2026-10-16。⚠️ 他の人のことを覚える。どれも本人がONにしたときだけ・このPCの中だけ・見て消せる） ---
    AGENT_MEMORY_SWITCHES = (
        ("memory_enabled", "🧠 会話を覚える（人・この場・自分が言ったこと。GRAVITYのアカウントごと）",
         "GRAVITYのチャットの会話から、あとで役立つことをAIに選ばせて、このPCの記録（agent_data.db）に残します。\n"
         "GRAVITYのアカウントごとに分けて覚えます（AIタブの手入力は覚えません）。何日も来ていなかった人に気づくと、AIに伝えます。\n"
         "ルームの他の人の名前と、その人について分かったこと（好きな話題など）も入ります。\n"
         "健康・信条・性的指向・犯罪歴・住所・本名などの繊細な事柄は覚えません。\n"
         "覚えたことは下の一覧で見られ、1件ずつ・全部消せます。使わない記憶は30〜180日で消えます。\n\n覚えるようにしますか？"),
        ("impressions_enabled", "人の印象を推定する（話し方・好み。推定として扱い、口に出さない）",
         "人の話し方や好みの印象を、AIに推定させて覚えます（例: 冗談が好きそう〈推定・確からしさ低〉）。\n"
         "推定は事実として扱わず、本人に向かって言いません。接し方の参考にするだけです。\n"
         "「会話を覚える」がONのときだけ動きます。\n\n推定するようにしますか？"),
        ("journal_enabled", "📒 会話をファイルに残す（GRAVITYのアカウントごと・相手ごと。メモ帳で読める）",
         "GRAVITYのチャットの会話の全文を、アプリのフォルダの「AIの記憶」に、GRAVITYのアカウントごと・話した相手ごとのファイルで残します。\n"
         "「会話を覚える」もONなら、相手ごとのファイルに、AIがまとめた「覚えていること」も書きます。\n"
         "話しかけてきた人のファイルの「メモ（自分で書く）」と、前のやりとり（数行）は、AIも読んで会話に使います（AIの提供元へ送ります）。\n"
         "ルームの他の人の名前と発言がそのまま入ります。このPCの中だけで、自動では消しません（フォルダを開いて、読む・消すができます）。\n\n"
         "会話をファイルに残すようにしますか？"),
        ("digest_enabled", "📝 1日のまとめを作る（会話をファイルに残すがONのとき。AIを1日1回呼ぶ）",
         "会話が静かなときに、前の日の会話の記録から「まとめ」を作り、「AIの記憶」の「まとめ」フォルダに残します。\n"
         "その日の会話の記録（ルームの他の人の名前と発言）を、AIの提供元へ送ります。AIを1日1回呼び、回数と費用の上限に数えます。\n"
         "「会話をファイルに残す」がONのときだけ動きます。\n\n1日のまとめを作るようにしますか？"),
        ("owner_profile_enabled", "👑 オーナーの自己分析を読む・気づいたことを書き足す（下でフォルダを選ぶ）",
         "下で選んだ「自己分析のフォルダ」のメモ（.md / .txt）を、AIが読んで「オーナーと話すときに役立つ人物像」に短くまとめます。\n"
         "まとめるために、フォルダの中身をAIの提供元へ送ります（本名・会社名などはまとめに書かないように指示します）。\n"
         "オーナーが会話にいるときだけ使い、ルームでオーナーの個人的なことは話題にしません。\n"
         "「会話を覚える」もONなら、会話の整理のときに、オーナーの発言・ふるまいから気づいたこと（性格・人への接し方・癖・"
         "言動のパターン。推定）を、そのフォルダの「AIが気づいたこと.md」に書き足します。\n\n"
         "オーナーの自己分析を読むようにしますか？"),
        ("relationships_enabled", "関係の値を持つ（なじみ・やりとりの温かさ）",
         "AIとその人との「なじみ」（話した量）と「温かさ」（やりとりが和やかか）を数値で持ちます。\n"
         "1回に動く量には上限があり、値は口に出しません。接し方を変えるためだけに使います。\n"
         "「会話を覚える」がONのときだけ動きます。\n\n関係の値を持つようにしますか？"),
    )

    def build_agent_memory_section(self, parent):
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(section, text="🧠 記憶", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=12, pady=(10, 2))
        ctk.CTkLabel(section, text="どれも最初はOFFです。覚えたことはこのPCの中（agent_data.db と「AIの記憶」フォルダ）だけにあり、ここで見て消せます。",
                     justify="left", text_color="gray70").pack(anchor="w", padx=12, pady=(0, 6))
        config = AgentConfig.load(self.db.get_setting)
        self.agent_memory_vars = {}
        for name, label, _confirm in self.AGENT_MEMORY_SWITCHES:
            var = ctk.BooleanVar(value=getattr(config, name))
            self.agent_memory_vars[name] = var
            ctk.CTkSwitch(section, text=label, variable=var,
                          command=lambda n=name: self.on_agent_memory_toggled(n)).pack(anchor="w", padx=12, pady=(0, 4))

        owner_row = ctk.CTkFrame(section, fg_color="transparent")
        owner_row.pack(anchor="w", fill="x", padx=12, pady=(0, 4))
        ctk.CTkLabel(owner_row, text="自己分析のフォルダ:", anchor="w").pack(side="left", padx=(0, 6))
        self.agent_owner_dir_label = ctk.CTkLabel(owner_row, text="", anchor="w", text_color="gray70")
        self.agent_owner_dir_label.pack(side="left", padx=(0, 8))
        ctk.CTkButton(owner_row, text="📁 選ぶ", width=70, fg_color="#555555", hover_color="#3a3a3a",
                      command=self.choose_agent_owner_dir).pack(side="left", padx=(0, 6))
        ctk.CTkButton(owner_row, text="📂 開く", width=70, fg_color="#555555", hover_color="#3a3a3a",
                      command=self.open_agent_owner_dir).pack(side="left")
        self._refresh_agent_owner_dir()

        lists = ctk.CTkFrame(section, fg_color="transparent")
        lists.pack(fill="x", padx=12, pady=(6, 4))
        head = ctk.CTkFrame(lists, fg_color="transparent")
        head.pack(anchor="w", fill="x")
        ctk.CTkLabel(head, text="覚えていること:", anchor="w").pack(side="left")
        ctk.CTkLabel(head, text="表示するアカウント:", anchor="w", text_color="gray70").pack(side="left", padx=(16, 4))
        self.agent_memory_filter_var = ctk.StringVar(value=self.MEMORY_FILTER_ALL)
        self.agent_memory_filter_menu = ctk.CTkOptionMenu(head, variable=self.agent_memory_filter_var,
                                                          values=[self.MEMORY_FILTER_ALL], width=200,
                                                          command=lambda _value: self.refresh_agent_memory_list())
        self.agent_memory_filter_menu.pack(side="left")
        self.agent_memory_listbox = tk.Listbox(lists, height=6, font=("", 10), bg="#2b2b2b", fg="#dce4ee",
                                               selectbackground="#1f6aa5", highlightthickness=0, bd=0,
                                               exportselection=False)
        self.agent_memory_listbox.pack(fill="x", pady=(2, 6))
        ctk.CTkLabel(lists, text="関係の値:", anchor="w").pack(anchor="w")
        self.agent_relationship_listbox = tk.Listbox(lists, height=3, font=("", 10), bg="#2b2b2b", fg="#dce4ee",
                                                     selectbackground="#1f6aa5", highlightthickness=0, bd=0,
                                                     exportselection=False)
        self.agent_relationship_listbox.pack(fill="x", pady=(2, 4))

        buttons = ctk.CTkFrame(section, fg_color="transparent")
        buttons.pack(anchor="w", fill="x", padx=12, pady=(0, 10))
        ctk.CTkButton(buttons, text="🔄 一覧を更新", width=110, fg_color="#555555", hover_color="#3a3a3a",
                      command=self.refresh_agent_memory_list).pack(side="left", padx=(0, 6))
        ctk.CTkButton(buttons, text="🗑 選んだ記憶を消す", width=140, fg_color="gray", hover_color="#444444",
                      command=self.delete_selected_agent_memory).pack(side="left", padx=(0, 6))
        ctk.CTkButton(buttons, text="🗑 記憶を全部消す", width=130, fg_color="red", hover_color="darkred",
                      command=self.delete_all_agent_memory).pack(side="left", padx=(0, 6))
        ctk.CTkButton(buttons, text="↺ 関係の値をリセット", width=150, fg_color="#555555", hover_color="#3a3a3a",
                      command=self.reset_agent_relationships).pack(side="left", padx=(0, 6))
        ctk.CTkButton(buttons, text="📂 フォルダを開く", width=120, fg_color="#555555", hover_color="#3a3a3a",
                      command=self.open_agent_journal_folder).pack(side="left", padx=(0, 6))
        ctk.CTkButton(buttons, text="📝 今日のまとめを作る", width=150, fg_color="#555555", hover_color="#3a3a3a",
                      command=self.make_agent_digest_now).pack(side="left")
        self._agent_memory_ids = []

    def on_agent_memory_toggled(self, name):
        var = self.agent_memory_vars[name]
        on = bool(var.get())
        if name == "owner_profile_enabled" and on and not self.db.get_setting("agent.owner_profile_dir", ""):
            messagebox.showinfo("記憶", "先に「📁 選ぶ」で、自己分析のフォルダを選んでください。")
            var.set(False)
            return
        confirm = next(text for n, _label, text in self.AGENT_MEMORY_SWITCHES if n == name)
        if on and not messagebox.askyesno("記憶", confirm):
            var.set(False)
            return
        self.db.save_setting(f"agent.{name}", "1" if on else "0")
        if self.agent_runtime is not None:
            setattr(self.agent_runtime.config, name, on)
        label = next(label for n, label, _text in self.AGENT_MEMORY_SWITCHES if n == name)
        self._append_agent_log(f"{'✅' if on else '⏸'} {label.split('（')[0]}: {'ON' if on else 'OFF'}")

    def _agent_memory_store(self):
        """記憶の一覧を読む store。AIを一度も使っていなければ None（記録のファイルを作らない）"""
        if self.agent_store is not None:
            return self.agent_store
        if os.path.exists(AGENT_DB_FILE) and self._ensure_agent_runtime() is not None:
            return self.agent_store
        return None

    def refresh_agent_memory_list(self):
        store = self._agent_memory_store()
        self.agent_memory_listbox.delete(0, "end")
        self.agent_relationship_listbox.delete(0, "end")
        self._agent_memory_ids = []
        if store is None:
            self.agent_memory_listbox.insert("end", "（まだありません）")
            return
        accounts = [a for a, _count in store.memory_accounts()]
        choices = [self.MEMORY_FILTER_ALL] + [a or self.MEMORY_FILTER_UNKNOWN for a in accounts]
        self.agent_memory_filter_menu.configure(values=choices)
        selected = self.agent_memory_filter_var.get()
        if selected not in choices:
            selected = self.MEMORY_FILTER_ALL
            self.agent_memory_filter_var.set(selected)
        wanted = None if selected == self.MEMORY_FILTER_ALL else ("" if selected == self.MEMORY_FILTER_UNKNOWN else selected)
        scope_labels = {"person": "人", "room": "この場", "self": "自分", "impression": "印象（推定）", "plan": "予定"}
        for mem_id, account, scope, person, content, conf in store.memories_with_account(limit=500):
            if wanted is not None and account != wanted:
                continue
            where = f"{account}／" if account and wanted is None else ""
            who = f"{person}・" if person and scope in ("person", "impression", "plan") else ""
            confidence = {"low": "低", "mid": "中", "high": "高"}.get(conf, "?")
            mark = f"・確からしさ{confidence}" if scope == "impression" else ""
            self.agent_memory_listbox.insert("end", f"[{where}{who}{scope_labels.get(scope, scope)}{mark}] {content}")
            self._agent_memory_ids.append(mem_id)
        if not self._agent_memory_ids:
            self.agent_memory_listbox.insert("end", "（まだありません）")
        for _key, name, familiarity, warmth, _upd in store.relationships():
            self.agent_relationship_listbox.insert("end", f"{name}: なじみ {familiarity:.0f} ・ 温かさ {warmth:+.0f}")

    def delete_selected_agent_memory(self):
        selection = self.agent_memory_listbox.curselection()
        store = self._agent_memory_store()
        if not selection or store is None or selection[0] >= len(self._agent_memory_ids):
            messagebox.showinfo("記憶", "消す記憶を一覧から選んでください。")
            return
        store.delete_memory(self._agent_memory_ids[selection[0]])
        self._append_agent_log("🗑 記憶を1件消しました。")
        self.refresh_agent_memory_list()

    def delete_all_agent_memory(self):
        store = self._agent_memory_store()
        if store is None:
            return
        if not messagebox.askyesno("記憶", "覚えていること・人・関係の値を全部消しますか？（元に戻せません）"):
            return
        store.delete_all_memories()
        self._append_agent_log("🗑 記憶を全部消しました。")
        self.refresh_agent_memory_list()

    def _refresh_agent_owner_dir(self):
        folder = self.db.get_setting("agent.owner_profile_dir", "") or ""
        self.agent_owner_dir_label.configure(text=folder or "（まだ選んでいません）")

    def choose_agent_owner_dir(self):
        """オーナーの自己分析のフォルダを選ぶ（場所は設定に入れる。リポジトリには書かない）"""
        folder = filedialog.askdirectory(title="自己分析のフォルダを選んでください",
                                         initialdir=self.db.get_setting("agent.owner_profile_dir", "") or None)
        if not folder:
            return
        folder = os.path.normpath(folder)
        self.db.save_setting("agent.owner_profile_dir", folder)
        if self.agent_runtime is not None:
            self.agent_runtime.config.owner_profile_dir = folder
        self._refresh_agent_owner_dir()
        self._append_agent_log(f"👑 自己分析のフォルダを選びました（気づいたことは「{OWNER_NOTES_FILE}」に書き足します）。")

    def open_agent_owner_dir(self):
        folder = self.db.get_setting("agent.owner_profile_dir", "") or ""
        if not folder or not os.path.isdir(folder):
            messagebox.showinfo("記憶", "自己分析のフォルダがまだ選ばれていないか、見つかりません。")
            return
        try:
            os.startfile(folder)
        except Exception as e:
            messagebox.showerror("記憶", f"フォルダを開けませんでした。\n{folder}\n{e}")

    def make_agent_digest_now(self):
        """今日のここまでの会話の記録から、まとめを作る（AIを1回呼ぶ）"""
        runtime = self.agent_runtime
        if runtime is None or not runtime.running:
            messagebox.showinfo("記憶", "先に「▶ 開始」を押してください。")
            return
        if not (runtime.config.journal_enabled and runtime.config.digest_enabled):
            messagebox.showinfo("記憶", "「📒 会話をファイルに残す」と「📝 1日のまとめを作る」をONにしてください。")
            return
        runtime.request_digest(time.strftime("%Y-%m-%d"))
        self._append_agent_log("📝 今日のまとめを作ります（手が空いたら）。")

    def open_agent_journal_folder(self):
        """長期記憶ファイルのフォルダ（AIの記憶）を開く。無ければ作る"""
        folder = AGENT_JOURNAL_DIR
        try:
            os.makedirs(folder, exist_ok=True)
            os.startfile(folder)
        except Exception as e:
            messagebox.showerror("記憶", f"フォルダを開けませんでした。\n{folder}\n{e}")

    def reset_agent_relationships(self):
        store = self._agent_memory_store()
        if store is None:
            return
        if not messagebox.askyesno("記憶", "関係の値（なじみ・温かさ）を全部リセットしますか？"):
            return
        store.reset_relationships()
        self._append_agent_log("↺ 関係の値をリセットしました。")
        self.refresh_agent_memory_list()

    PERSONA_VOICE_DEFAULT = "読み上げタブの声（共通）"

    def _persona_voice_choices(self):
        """{表示: "engine:話者ID"}（読み上げタブと同じキャラ一覧から）"""
        choices = {}
        try:
            for name, styles in self.get_all_speakers().items():
                for style, selector in styles.items():
                    choices[f"{name}（{style}）"] = selector
        except Exception:
            pass
        return choices

    def _persona_voice_labels(self):
        return [self.PERSONA_VOICE_DEFAULT] + list(self._persona_voice_choices())

    def _fill_agent_persona(self, persona):
        voice_label = next((label for label, selector in self._persona_voice_choices().items()
                            if selector == persona.voice), self.PERSONA_VOICE_DEFAULT)
        self.agent_persona_voice_menu.configure(values=self._persona_voice_labels())
        self.agent_persona_voice_var.set(voice_label)
        values = {"name": persona.name, "summary": persona.summary, "character": persona.character,
                  "speaking_style": persona.speaking_style, "boundaries": "\n".join(persona.boundaries),
                  "example_lines": "\n".join(persona.example_lines)}
        for key, widget in self.agent_persona_widgets.items():
            if isinstance(widget, ctk.CTkTextbox):
                widget.delete("1.0", "end")
                widget.insert("1.0", values[key])
            else:
                widget.delete(0, "end")
                if values[key]:
                    widget.insert(0, values[key])

    def _read_agent_persona(self):
        """欄から人格を作る。上限を超えていたら (None, 理由)"""
        raw = {}
        for key, widget in self.agent_persona_widgets.items():
            raw[key] = (widget.get("1.0", "end") if isinstance(widget, ctk.CTkTextbox) else widget.get()).strip()
        labels = {"name": "名前", "summary": "要約", "character": "性格", "speaking_style": "話し方",
                  "boundaries": "しないこと", "example_lines": "口調の例"}
        for key, limit in self.PERSONA_LIMITS.items():
            if len(raw[key]) > limit:
                return None, f"{labels[key]}は{limit}文字までにしてください（今{len(raw[key])}文字）。"
        lists = {}
        for key, max_lines in self.PERSONA_MAX_LINES.items():
            lines = [line.strip() for line in raw[key].splitlines() if line.strip()]
            if len(lines) > max_lines:
                return None, f"{labels[key]}は{max_lines}行までにしてください。"
            if any(len(line) > self.PERSONA_LINE_CHARS for line in lines):
                return None, f"{labels[key]}は1行{self.PERSONA_LINE_CHARS}文字までにしてください。"
            lists[key] = lines
        if not raw["summary"]:
            return None, "要約を入れてください（AIが判断するときに使います）。"
        base = self.agent_runtime.persona if self.agent_runtime is not None else Persona()
        return Persona(persona_id=base.persona_id, name=raw["name"], summary=raw["summary"],
                       character=raw["character"], speaking_style=raw["speaking_style"],
                       boundaries=lists["boundaries"], example_lines=lists["example_lines"],
                       voice=self._persona_voice_choices().get(self.agent_persona_voice_var.get())), ""

    def save_agent_persona(self):
        persona, problem = self._read_agent_persona()
        if persona is None:
            messagebox.showwarning("人格", problem)
            return
        runtime = self._ensure_agent_runtime()
        if runtime is None:
            return
        account = self._agent_persona_target
        runtime.set_persona(persona, account=account)
        if account:
            self._append_agent_log(f"🎭 「{account}」用の人格を保存しました（このアカウントでチャットするとき、次の判断から使います）。")
        else:
            self._append_agent_log("🎭 人格を保存しました（次の判断から使います）。")
        self.refresh_agent_accounts()

    def _refresh_agent_persona_target(self):
        account = self._agent_persona_target
        self.agent_persona_target_label.configure(
            text=f"編集中: 「{account}」用の人格（保存すると、このアカウントでだけ使います）" if account
            else "編集中: 共通の人格（アカウント用の人格が無いアカウントで使います）")

    def edit_common_agent_persona(self):
        """人格の欄を、共通の人格の編集に戻す"""
        runtime = self._ensure_agent_runtime()
        self._agent_persona_target = None
        self._fill_agent_persona(runtime.common_persona() if runtime is not None else Persona())
        self._refresh_agent_persona_target()

    def reset_agent_persona(self):
        if not messagebox.askyesno("人格", "人格の欄を既定に戻しますか？（保存するまでは使われません）"):
            return
        self._fill_agent_persona(Persona())

    # --- AIタブ: GRAVITYのチャットを渡す（段階5） ---
    AGENT_GRAVITY_SETTING = "agent.gravity_bridge"
    AGENT_GRAVITY_CONSENT_SETTING = "agent.gravity_consent"     # 了解をもらった提供元（変えたら聞き直す）

    def _agent_gravity_active(self):
        """監視スレッドから呼ばれる。⚠️ Tk に触らない"""
        runtime = self.agent_runtime
        return bool(self._agent_gravity_on and runtime is not None and runtime.running
                    and runtime.state != AGENT_EMERGENCY)

    def _confirm_agent_gravity_consent(self):
        """
        ルームの他の人の名前と発言を外部の AI へ送ってよいか、本人に確かめる（設計書/06 の 8章 H1・H8）。
        模擬なら送らないので聞かない。提供元を変えたら聞き直す。了解をもらえたら True
        """
        info = provider_by_id(self.db.get_setting("ai_api_provider", DEFAULT_PROVIDER_ID) or DEFAULT_PROVIDER_ID)
        if info.factory is None or info.factory is MockProvider:
            return True
        if self.db.get_setting(self.AGENT_GRAVITY_CONSENT_SETTING, "") == info.provider_id:
            return True
        free_tier = ("\n\n⚠️ Geminiの無料枠では、送った内容がGoogleの製品の改善に使われます（有料枠では使われません）。"
                     if info.factory is GeminiProvider else "")
        ok = messagebox.askyesno(
            "GRAVITYのチャットをAIに渡す",
            f"チャット欄に出た、ルームの他の人の名前と発言を、{info.label}に送ってAIに判断させます。{free_tier}\n\n"
            "AIがルームで声を出したりチャットに書いたりするのは、「応答のしかた」でそう選んだときだけです。\n\n送ってよいですか？")
        if ok:
            self.db.save_setting(self.AGENT_GRAVITY_CONSENT_SETTING, info.provider_id)
        return ok

    def on_agent_gravity_toggled(self):
        on = bool(self.agent_gravity_var.get())
        if on and not self._confirm_agent_gravity_consent():
            self.agent_gravity_var.set(False)
            on = False
        self._agent_gravity_on = on
        self.db.save_setting(self.AGENT_GRAVITY_SETTING, "1" if on else "0")
        if on:
            note = "" if self.worker.is_running else "（メインタブで監視を始めると届きます）"
            self._append_agent_log(f"💬 GRAVITYのチャットをAIに渡します{note}。")
        else:
            self._append_agent_log("💬 GRAVITYのチャットをAIに渡すのをやめました。")

    def on_agent_initiative_toggled(self):
        on = bool(self.agent_initiative_var.get())
        if on and not messagebox.askyesno(
                "自分から話しかける",
                "チャットがしばらく静かなとき、AIが自分から話題を出すかを考えます（話さないと決めることもあります）。\n"
                "直近30分にやりとりがあった場だけ、15分に1回までです。応答のしかた（声 / チャット）で出します。\n\n"
                "自分から話しかけるようにしますか？"):
            self.agent_initiative_var.set(False)
            return
        self.db.save_setting("agent.initiative_enabled", "1" if on else "0")
        if self.agent_runtime is not None:
            self.agent_runtime.config.initiative_enabled = on
        self._append_agent_log("💭 静かなときに自分から話しかけます。" if on else "💭 自分から話しかけるのをやめました。")

    def on_agent_mention_toggled(self):
        on = bool(self.agent_mention_var.get())
        self.db.save_setting("agent.chat_mention", "1" if on else "0")
        if self.agent_runtime is not None:
            self.agent_runtime.config.chat_mention = on
        self._append_agent_log("@ 特定の人に返すときは、メンションを付けます。" if on else "@ メンションは付けません。")

    def on_agent_emoji_toggled(self):
        on = bool(self.agent_emoji_var.get())
        self.db.save_setting("agent.chat_emoji", "1" if on else "0")
        if self.agent_runtime is not None:
            self.agent_runtime.config.chat_emoji = on
        self._append_agent_log("😊 チャットで気持ちをGRAVITYの顔で表します。" if on else "😊 チャットでGRAVITYの顔・絵文字は使いません。")

    def on_agent_mute_chat_toggled(self):
        on = bool(self.agent_mute_chat_var.get())
        self.db.save_setting("agent.mute_fallback_chat", "1" if on else "0")
        if self.agent_runtime is not None:
            self.agent_runtime.config.mute_fallback_chat = on
        self._append_agent_log("🎙 AIのマイクがミュートのときは、チャットで返します。" if on
                               else "🎙 AIのマイクがミュートでも、声で返します（ルームには届きません）。")

    def on_agent_reconsider_toggled(self):
        on = bool(self.agent_reconsider_var.get())
        self.db.save_setting("agent.reconsider_enabled", "1" if on else "0")
        if self.agent_runtime is not None:
            self.agent_runtime.config.reconsider_enabled = on
        self._append_agent_log("💭 返さなかったら、相手の気持ちを考えてもう一度考えます。" if on
                               else "💭 返さないと決めたら、考え直しません。")

    def on_agent_owner_tasks_toggled(self):
        on = bool(self.agent_owner_tasks_var.get())
        self.db.save_setting("agent.owner_tasks_enabled", "1" if on else "0")
        if self.agent_runtime is not None:
            self.agent_runtime.config.owner_tasks_enabled = on
        self._append_agent_log("📋 オーナーに「タスクして」と頼まれたら、タスクをこなします（終わったらルームに戻ります）。" if on
                               else "📋 オーナーに「タスクして」と頼まれても、タスクはこなしません（断ります）。")

    def on_agent_filler_toggled(self):
        on = bool(self.agent_filler_var.get())
        self.db.save_setting("agent.thinking_fillers", "1" if on else "0")
        if self.agent_runtime is not None:
            self.agent_runtime.config.thinking_fillers = on
        self._append_agent_log("🤔 考え中に「えーと」などを言います。" if on else "🤔 考え中のつなぎ言葉は言いません。")

    def on_agent_conversation_toggled(self):
        on = bool(self.agent_conversation_var.get())
        self._set_agent_config_value("conversation_enabled", "1" if on else "0")
        if self.agent_runtime is not None:
            self.agent_runtime.config.conversation_enabled = on
        self._append_agent_log("💬 話しかけられたら続けて話します。" if on
                               else "💬 話しかけられても、ふだんの上限で返します（チャットは1分に1通）。")

    def unmute_agent(self):
        """オーナーの合図「静かにして」を PC から解く"""
        if self.agent_runtime is not None:
            self.agent_runtime.set_muted(0)
        self._refresh_agent_state()

    def on_agent_lookup_toggled(self):
        on = bool(self.agent_lookup_var.get())
        wait = self.agent_wait_text_entry.get().strip()
        searchable = bool(self._search_api_key())
        if on and not messagebox.askyesno(
                "頼まれたら調べる",
                "チャットで頼まれたら、AIが Wikipedia（日本語版）と天気（Open-Meteo）を調べて答えます。\n"
                "調べる言葉（作品名・地名など）は AI が決めて、Wikipedia・Open-Meteo へ送ります"
                "（ルームの人のことは調べないように指示しています）。調べるのは1時間に10回までです。\n"
                + ("設定タブで Tavily のキーを保存しているので、ウェブ検索とニュースも使います"
                   "（調べる言葉は Tavily へ送ります。1日30回まで）。\n" if searchable else
                   "設定タブで Tavily のキーを保存すると、ウェブ検索とニュースも使えます。\n")
                + (f"調べる前に「{wait}」と出します。下書きを見せる設定でも、この一言だけは確かめずに送ります。\n"
                   if wait else "")
                + "\n頼まれたら調べるようにしますか？"):
            self.agent_lookup_var.set(False)
            return
        self.db.save_setting("agent.lookup_enabled", "1" if on else "0")
        if self.agent_runtime is not None:
            self.agent_runtime.config.lookup_enabled = on
        what = "Wikipedia・天気・ウェブ検索・ニュース" if searchable else "Wikipedia・天気"
        self._append_agent_log(f"🔎 頼まれたら調べます（{what}）。" if on else "🔎 調べるのをやめました。")

    def save_agent_wait_text(self):
        """調べる前の「待って」の一言（空なら出さない）"""
        text = " ".join(self.agent_wait_text_entry.get().split())
        if len(text) > AGENT_WAIT_TEXT_MAX_CHARS:
            messagebox.showwarning("AI", f"待っての一言は{AGENT_WAIT_TEXT_MAX_CHARS}文字までにしてください。")
            return
        self.db.save_setting("agent.lookup_wait_text", text)
        if self.agent_runtime is not None:
            self.agent_runtime.config.lookup_wait_text = text
        self._append_agent_log(f"🔎 待っての一言を「{text}」にしました。" if text else "🔎 待っての一言は出さないようにしました。")

    AGENT_ACCOUNT_NAMES_SETTING = "agent.account_names"

    def _load_task_account_names(self):
        """タスク機能がマイページから覚えた、アカウントごとの名前 {ユーザー: 名前}"""
        self._agent_task_names_at = time.time()
        try:
            data = json.loads(self.db.get_setting(GravityTaskWorker.ACCOUNTS_SETTING, "") or "{}")
        except ValueError:
            return {}
        return {str(user): record.get("name", "") for user, record in data.items()
                if isinstance(record, dict) and record.get("name")}

    def _current_account_user(self):
        return str(self.worker.agent_account_user or "0")

    def _gravity_account_info(self):
        """
        監視スレッドから。今チャットしている GRAVITY のアカウント (名前, 名前が分かっているか)。
        見分け方の順: 自分が送った文の行から覚えた名前 → タスク機能が覚えた名前 → 設定の「自分のアカウント名」→ 「本体のGRAVITY」など
        ⚠️ 設定の名前は、ほかの GRAVITY（本体・アプリ複製）の名前だと分かっているものは使わない（別のアカウントと混ぜない）
        ⚠️ 「本体のGRAVITY」などは仮の呼び名（名前が分かっていない）。名前が分かったら、そこまでの記憶とファイルを移す
        """
        user = self._current_account_user()
        if (user not in self._agent_account_names and user not in self._agent_task_names
                and time.time() - self._agent_task_names_at > 60):
            self._agent_task_names = self._load_task_account_names()     # タスク機能があとから覚えたかもしれない（1分に1回だけ読む）
        name = self._agent_account_names.get(user) or self._agent_task_names.get(user)
        if name:
            return clean_display_name(name), True
        others = {clean_display_name(n) for u, n in list(self._agent_account_names.items())
                  + list(self._agent_task_names.items()) if u != user and n}
        for name in self._agent_self_names:
            if clean_display_name(name) not in others:
                return clean_display_name(name), True
        return gravity_account_label(user), False

    def _gravity_account_name(self):
        """今チャットしている GRAVITY のアカウントの名前（分からなければ「本体のGRAVITY」などの仮の呼び名）"""
        return self._gravity_account_info()[0]

    def _agent_my_names(self):
        """自分の発言を見分ける名前（設定の名前＋今のアカウントの覚えた名前）"""
        names = list(self._agent_self_names)
        user = self._current_account_user()
        for name in (self._agent_account_names.get(user), self._agent_task_names.get(user)):
            if name and name not in names:
                names.append(name)
        return names

    # 同じ名前を、送った文の行で何回見たら覚えるか。⚠️ 1回だと、他の人がたまたま同じ「おはよう」を書いたときに取り違える
    ACCOUNT_NAME_VOTES = 2

    def _learn_gravity_account_name(self, name, text=""):
        """
        監視スレッドから。自分が送った文の行の名前を、今のアカウントの名前として覚える。
        送った文とまったく同じ本文の新しい行で、同じ名前を2回見たら覚える（切れて出た名前は、切れていない方を残す）
        """
        name = clean_display_name(name)
        user = self._current_account_user()
        known = self._agent_account_names.get(user, "")
        if not name or name == known or (known and known.startswith(name)):
            return
        if not self.worker.was_sent_exactly(text):
            return
        if not (known and name.startswith(known)):       # 切れて覚えていた名前の続きが見えたときは、すぐ直す
            votes = self._agent_account_votes.setdefault(user, {})
            votes[name] = votes.get(name, 0) + 1
            if votes[name] < self.ACCOUNT_NAME_VOTES:
                return
        self._agent_account_votes.pop(user, None)
        previous, previous_named = self._gravity_account_info()
        names = dict(self._agent_account_names)
        names[user] = name
        self._agent_account_names = names
        try:
            self.db.save_setting(self.AGENT_ACCOUNT_NAMES_SETTING, json.dumps(names, ensure_ascii=False))
        except Exception:
            pass
        label = gravity_account_label(user, name)
        self._post_to_ui(lambda: self._append_agent_log(f"🪪 チャットしているGRAVITYのアカウントを覚えました: {label}"))
        runtime = self.agent_runtime
        if not previous_named and runtime is not None:
            # 仮の呼び名（「本体のGRAVITY」）で覚えた記憶とファイルを、分かった名前へ移す（別のアカウントに分かれたままにしない）
            try:
                moved = runtime.move_account(previous, name)
            except Exception:
                write_error_log(f"記憶を移すところでエラー:\n{traceback.format_exc()}")
                moved = 0
            self._post_to_ui(lambda: self._append_agent_log(
                f"📦 「{previous}」として覚えた記憶（{moved}件）とファイルを「{name}」へ移しました。"))
        self._post_to_ui(self.refresh_agent_accounts)

    def _on_gravity_room(self, info):
        """監視スレッドから。ルームの様子を AI に渡し、判断のログに短く出す"""
        runtime = self.agent_runtime
        if runtime is not None:
            runtime.set_room_info(info)
        parts = [f"「{info['name']}」" if info.get("name") else "", info.get("guests", ""),
                 f"席{info.get('seated', 0)}人" if info.get("seated") else "",
                 f"ミュート{info['muted_seats']}人" if info.get("muted_seats") else "",
                 "AIのマイクはミュート" if info.get("my_mic") == "muted" else ""]
        line = "🏠 ルームの様子: " + "・".join(p for p in parts if p)
        if info.get("announcement"):
            line += "（アナウンスあり）"
        self._post_to_ui(lambda: self._append_agent_log(line))

    def _on_gravity_events(self, events):
        """監視スレッドから呼ばれる。新しい行を AI の受付箱へ入れ、AIタブのログに出す（⚠️ Tk には伝言板で）"""
        runtime = self.agent_runtime
        if runtime is None:
            return
        backlog, lines = 0, []
        for event in events:
            if not runtime.submit(event):
                continue
            if event.backlog:
                backlog += 1
                continue
            who = f"{event.speaker}: " if event.kind == AGENT_KIND_MESSAGE else "お知らせ: "
            mark = "（自分）" if event.is_self else ""
            lines.append(f"📥 [GRAVITY] {who}{event.text}{mark}")
        if backlog:
            lines.insert(0, f"📜 画面にあった{backlog}件を、前からの会話として渡しました（これには反応しません）。")
        for line in lines:
            self._post_to_ui(lambda line=line: self._append_agent_log(line))

    # --- AIタブ: 応答のしかた（声 / チャット。段階5b） ---
    AGENT_OUTPUT_LABELS = {AGENT_OUTPUT_VOICE: "🔊 声で答える（PCのスピーカーだけ）",
                           AGENT_OUTPUT_VOICE_ROOM: "📢 声で答える（読み上げの出力先＝ルームへ）",
                           AGENT_OUTPUT_CHAT: "💬 チャットに書き込む"}
    AGENT_CHAT_SEND_LABELS = {AGENT_CHAT_APPROVE: "毎回確認する（下書きを見せる）",
                              AGENT_CHAT_AUTO: "確認せずに送る"}

    def _set_agent_config_value(self, name, value):
        """設定を1つ保存し、動いているエージェントにもすぐ効かせる"""
        self.db.save_setting(f"agent.{name}", value)
        if self.agent_runtime is not None:
            setattr(self.agent_runtime.config, name, value)

    def on_agent_output_selected(self, label):
        mode = next((m for m, text in self.AGENT_OUTPUT_LABELS.items() if text == label), AGENT_OUTPUT_VOICE)
        current = AgentConfig.load(self.db.get_setting).output_mode
        if mode == current:
            return
        if mode == AGENT_OUTPUT_CHAT and not messagebox.askyesno(
                "チャットに書き込む",
                "AIが、GRAVITYのルームのチャットに書き込みます。\n"
                "このアカウントの発言として、ルームの全員に見えます。\n\n"
                "送るのはメインタブの監視です（監視していないと送れません）。1分に1通・1時間に20通までです。\n"
                "「チャットに送る前に」が「毎回確認する」なら、送る前に下書きを見せます（60秒で捨てます）。\n\n"
                "チャットに書き込むようにしますか？"):
            self.agent_output_var.set(self.AGENT_OUTPUT_LABELS[current])
            return
        if mode == AGENT_OUTPUT_VOICE_ROOM and not messagebox.askyesno(
                "声でルームに答える",
                "AIの声を、読み上げと同じ出力先（読み上げタブで選んだ VB-CABLE など）に流します。\n"
                "GRAVITYのマイクがその出力を拾っていれば、ルームの全員に聞こえます。\n\n"
                "声は読み上げタブの声（人格で声を選んでいればその声）で、AIが文ごとに声の様子・速さ・抑揚を選びます。\n"
                "読み上げと同じ順番待ちに入ります。「⏹ 音声を止める」「🛑 緊急停止」で止まります。\n\n"
                "声でルームに答えるようにしますか？"):
            self.agent_output_var.set(self.AGENT_OUTPUT_LABELS[current])
            return
        self._set_agent_config_value("output_mode", mode)
        self._append_agent_log(f"🔀 応答のしかた: {self.AGENT_OUTPUT_LABELS[mode]}")

    def on_agent_chat_send_selected(self, label):
        mode = next((m for m, text in self.AGENT_CHAT_SEND_LABELS.items() if text == label), AGENT_CHAT_APPROVE)
        current = AgentConfig.load(self.db.get_setting).chat_send_mode
        if mode == current:
            return
        if mode == AGENT_CHAT_AUTO and not messagebox.askyesno(
                "確認せずに送る",
                "AIの文を、下書きを見せずにそのままチャットに送ります。\n"
                "AIが変なことを書いても、送る前に止められません（緊急停止で、まだ送っていない分は捨てられます）。\n\n"
                "確認せずに送るようにしますか？"):
            self.agent_chat_send_var.set(self.AGENT_CHAT_SEND_LABELS[current])
            return
        self._set_agent_config_value("chat_send_mode", mode)
        self._append_agent_log(f"🔀 チャットに送る前に: {self.AGENT_CHAT_SEND_LABELS[mode]}")

    def _agent_post_chat(self, utterance, cancel):
        """
        AIの文をチャットへ（エージェントのスレッドから呼ばれる）。確認するなら下書きを見せて、本人の答えを待つ。
        ⚠️ ここからエミュレータを触らない。監視ワーカーの送信待ちに積むだけ（送るのは監視スレッドだけ）
        """
        runtime = self.agent_runtime
        config = runtime.config if runtime is not None else AgentConfig()
        if not self.worker.is_running:
            return AGENT_CHAT_FAILED       # 送れないのに下書きを見せても仕方ない
        text = utterance.text
        # ⚠️ 調べる前の「待って」の一言だけは、下書きを見せずに送る（本人の決定 2026-10-16。中身の決まった短い一言）
        if config.chat_send_mode != AGENT_CHAT_AUTO and not getattr(utterance, "skip_approval", False):
            holder, done = {"ok": False, "text": text}, threading.Event()
            self._post_to_ui(lambda: self._show_agent_chat_draft(text, holder, done, cancel,
                                                                 config.chat_approval_seconds))
            while not done.wait(0.2):
                if getattr(self, "_closing", False):
                    return AGENT_SPEECH_CANCELLED
                if cancel.cancelled:
                    # 緊急停止。下書きはすぐ閉じる（窓の1秒ごとの見回りを待たない）
                    self._post_to_ui(lambda: holder.get("close", lambda: None)())
                    return AGENT_SPEECH_CANCELLED
            if cancel.cancelled:
                return AGENT_SPEECH_CANCELLED
            if not holder["ok"]:
                return AGENT_CHAT_DISCARDED
            text = holder["text"]
        ok, _reason = self.worker.enqueue_agent_text(text, mention=getattr(utterance, "mention", None))
        return AGENT_POSTED if ok else AGENT_CHAT_FAILED

    def _show_agent_chat_draft(self, text, holder, done, cancel, seconds):
        """AIの下書きを見せる（画面のスレッド）。送る / 捨てる / 時間切れ / 緊急停止で閉じて done を立てる"""
        dialog = ctk.CTkToplevel(self)
        self._apply_window_icon(dialog)
        dialog.title("AIの下書き")
        dialog.geometry("480x280")
        dialog.attributes("-topmost", True)
        self._agent_draft_dialog = dialog
        names = "・".join(AgentConfig.load(self.db.get_setting).self_name_list) or "このアカウント"
        ctk.CTkLabel(dialog, text="AIがチャットに書こうとしています。\n"
                                  f"{names}の発言として、ルームの全員に見えます（直してから送ることもできます）。",
                     justify="left", wraplength=450).pack(anchor="w", padx=14, pady=(12, 6))
        box = ctk.CTkTextbox(dialog, height=90, wrap="word")
        box.pack(fill="x", padx=14)
        box.insert("1.0", text)
        countdown = ctk.CTkLabel(dialog, text="", text_color="gray70")
        countdown.pack(anchor="w", padx=14, pady=(4, 0))

        def edited_text():
            # チャットは改行を2つまで残す（AIの文と同じ整え方）
            return agent_tidy_text(box.get("1.0", "end"), keep_newlines=True)

        def finish(ok):
            if done.is_set():
                return
            holder["ok"] = ok
            holder["text"] = edited_text()
            done.set()
            self._agent_draft_dialog = None
            try:
                dialog.destroy()
            except Exception:
                pass

        def send():
            edited = edited_text()
            limit = self.get_manual_char_limit()
            if not edited:
                messagebox.showwarning("AIの下書き", "送る文が空です。", parent=dialog)
                return
            if limit and len(edited) > limit:
                messagebox.showwarning("AIの下書き", f"1通{limit}文字までです（今{len(edited)}文字）。", parent=dialog)
                return
            finish(True)

        def tick(remaining):
            if done.is_set():
                return
            if cancel.cancelled:
                finish(False)
                return
            if remaining <= 0:
                self._append_agent_log("⏱ 下書きは、時間が過ぎたので捨てました。")
                finish(False)
                return
            countdown.configure(text=f"あと{remaining}秒で捨てます")
            dialog.after(1000, tick, remaining - 1)

        buttons = ctk.CTkFrame(dialog, fg_color="transparent")
        buttons.pack(anchor="e", padx=14, pady=10)
        ctk.CTkButton(buttons, text="🗑 捨てる", width=100, fg_color="gray", hover_color="#444444",
                      command=lambda: finish(False)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(buttons, text="📨 送る", width=100, fg_color="green", hover_color="darkgreen",
                      command=send).pack(side="left")
        dialog.protocol("WM_DELETE_WINDOW", lambda: finish(False))
        holder["close"] = lambda: finish(False)      # 緊急停止のとき、待っている側から閉じる
        tick(int(seconds))

    # --- AIタブ: 中身 ---
    def _ensure_agent_runtime(self):
        """エージェントを（まだ無ければ）作る。作れなければ None（理由は画面に出す）"""
        if self.agent_runtime is not None:
            return self.agent_runtime
        store = AgentStore(AGENT_DB_FILE)
        try:
            status = store.open()
        except Exception as e:
            write_error_log(f"AIの記録（{AGENT_DB_FILE_NAME}）を開けませんでした: {e}")
            messagebox.showerror("AI", f"AIの記録（{AGENT_DB_FILE_NAME}）を開けませんでした。\n{e}")
            return None
        if status == OPEN_RESTORED:
            self.append_log(f"⚠️ AIの記録（{AGENT_DB_FILE_NAME}）が壊れていたので、バックアップから戻しました。")
        elif status == OPEN_RECREATED:
            self.append_log(f"⚠️ AIの記録（{AGENT_DB_FILE_NAME}）が壊れていたので、空で作り直しました。")
        # 頼まれたら調べる（Wikipedia・天気。検索のキーがあればウェブ検索・ニュースも）
        lookup = self._make_lookup()
        deps = AgentDeps(
            provider_factory=self._agent_provider,
            speak=self._agent_speak,
            post_chat=self._agent_post_chat,
            journal=ConversationJournal(AGENT_JOURNAL_DIR, enabled_getter=lambda: True),
            voice_styles=self._agent_voice_styles,
            voice_profile=self._agent_voice_profile,
            owner_profile=OwnerProfile(lambda: self.db.get_setting("agent.owner_profile_dir", "") or ""),
            lookup=lookup.run,
            lookup_tools=lookup.available_tools,
            tasks_ready=self._agent_tasks_ready,
            run_tasks=self._agent_run_tasks,
            stop_speech=self.speech_service.stop_all,
            store=store,
            on_log=lambda line: self._post_to_ui(lambda: self._append_agent_log(line)),
            on_notice=self.append_log,
            on_state=lambda state: self._post_to_ui(self._refresh_agent_state),
            on_error=lambda detail: write_error_log(f"AIのエージェントで想定外のエラー:\n{detail}"),
        )
        self.agent_store = store
        self.agent_runtime = AgentRuntime(deps, AgentConfig.load(self.db.get_setting))
        return self.agent_runtime

    def _make_lookup(self):
        # ⚠️ Wikimedia の決まりで、User-Agent にアプリ名と連絡先（公開リポジトリ）を入れる
        return AgentLookup(lookup_user_agent("GraHojoTool", APP_VERSION, f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"),
                           search_key=self._search_api_key)

    def _search_api_key(self):
        """ウェブ検索（Tavily）のキー。使う直前に読む（無い・読めなければ None）"""
        try:
            return self.api_keys.load(SEARCH_KEY_ID, SEARCH_KEY_ENV)
        except SecretStoreError:
            return None

    def _agent_provider(self):
        """設定タブ「🤖 AI API」で選んだ提供元を作る。まだ使えなければ None、キーが無ければ ValueError（理由を言う）"""
        info = provider_by_id(self.db.get_setting("ai_api_provider", DEFAULT_PROVIDER_ID) or DEFAULT_PROVIDER_ID)
        if info.factory is None:
            return None
        try:
            key = self.api_keys.load(info.provider_id, info.env_var) or ""
        except SecretStoreError:
            key = ""
        if not key and info.factory is not MockProvider:
            raise ValueError(f"{info.label}のAPIキーがありません。設定タブの「🤖 AI API」で保存してください。")
        provider = info.factory(key)
        key = None
        if isinstance(provider, GeminiProvider):
            provider.model = AgentConfig.load(self.db.get_setting).model or GEMINI_DEFAULT_MODEL
        if isinstance(provider, MockProvider):
            provider.mode = self._selected_agent_mock_mode()
            self._agent_mock = provider
        return provider

    def _selected_agent_mock_mode(self):
        label = self.agent_mock_mode_var.get()
        return next((mode for mode, text in MOCK_MODE_LABELS.items() if text == label), MOCK_MODE_SCRIPT)

    def on_agent_mock_mode_selected(self, _label):
        if self._agent_mock is not None:
            self._agent_mock.mode = self._selected_agent_mock_mode()
        self._append_agent_log(f"🎭 模擬AIの返事: {self.agent_mock_mode_var.get()}")

    def _agent_speak(self, utterance, cancel):
        """
        AIの発言を音声サービスへ。鳴り終わる（止められる・失敗する）まで戻らない（エージェントのスレッドから呼ばれる）。
        ⚠️ 出力先は ""（PCの既定＝スピーカー）。読み上げの出力先（VB-CABLE でルームへ）には流さない
        """
        runtime = self.agent_runtime
        persona = runtime.persona if runtime is not None else None
        voice = getattr(persona, "voice", None) or self.get_speech_speaker_id()
        # AI が選んだ声の様子（無ければ感情から近いもの）を、同じキャラのスタイルから探す
        styles = self._agent_voice_style_map(voice)
        style = choose_voice_style(list(styles), getattr(utterance, "style", None), getattr(utterance, "emotion", None))
        if style:
            voice = styles[style]
        to_room = runtime is not None and runtime.config.output_mode == AGENT_OUTPUT_VOICE_ROOM
        job = SpeechJob(text=utterance.text, source="AI", voice=voice, priority=utterance.priority, cancel=cancel,
                        device=None if to_room else "",
                        adjust=speech_adjust(**{name: getattr(utterance, name, None)
                                                for name in ("speed", "intonation", "pitch", "pause", "volume", "tempo")}))
        if not self.speech_service.enqueue(job):
            return AGENT_SPEECH_FAILED
        while not job.finished.wait(0.5):
            if self.speech_service.closed:
                break
        return {SPEECH_EVENT_DONE: AGENT_SPOKEN,
                SPEECH_EVENT_CANCELLED: AGENT_SPEECH_CANCELLED}.get(job.outcome, AGENT_SPEECH_FAILED)

    def _agent_voice_style_map(self, voice):
        """その声（"engine:話者ID"）と同じキャラのスタイル {名前: "engine:話者ID"}。分からなければ空（どのスレッドからでもよい）"""
        try:
            for styles in self.get_all_speakers().values():
                if voice in styles.values():
                    return dict(styles)
        except Exception:
            pass
        return {}

    def _agent_voice_profile(self):
        """エージェントから。今の AI の声の名前（「キャラ名（スタイル）」）。AI が自分の声を知るため"""
        runtime = self.agent_runtime
        persona = runtime.persona if runtime is not None else None
        voice = getattr(persona, "voice", None) or self.get_speech_speaker_id()
        try:
            for name, styles in self.get_all_speakers().items():
                for style, selector in styles.items():
                    if selector == voice:
                        return f"{name}（{style}）"
        except Exception:
            pass
        return ""

    def _agent_voice_styles(self):
        """エージェントから。今の AI の声で使える声の様子の名前（AI が文ごとに選ぶ）"""
        runtime = self.agent_runtime
        persona = runtime.persona if runtime is not None else None
        return list(self._agent_voice_style_map(getattr(persona, "voice", None) or self.get_speech_speaker_id()))

    def _append_agent_log(self, line):
        stamp = datetime.datetime.now().strftime("%H:%M:%S")
        # メインタブのログにもまとめて出し（🤖 で始める）、保存もする（2026-10-23 本人「ログの統合して欲しい」）。
        # ⚠️ 保存するときは、画面の文字（「」の中＝ほかの人の名前・発言）を伏せる。受け取った発言をそのまま書いた行（📥）は保存しない
        #    （中身は AI の記録 agent_data.db にある）。前は画面に出るだけで、あとから理由を調べられなかった
        self._add_to_unified(LOG_KIND_AI, f"🤖 {stamp} {line}")
        if not line.lstrip().startswith("📥"):
            try:
                self.db.save_log(mask_screen_text(f"🤖 {line}"))
            except Exception:
                pass
        box = getattr(self, "agent_log_textbox", None)
        if box is None or not box.winfo_exists():
            return
        box.configure(state="normal")
        box.insert("end", f"{stamp} {line}\n")
        lines = int(box.index("end-1c").split(".")[0])
        if lines > self.AGENT_LOG_MAX_LINES:
            box.delete("1.0", f"{lines - self.AGENT_LOG_MAX_LINES}.0")
        box.configure(state="disabled")
        box.yview("end")

    def clear_agent_log(self):
        self.agent_log_textbox.configure(state="normal")
        self.agent_log_textbox.delete("1.0", "end")
        self.agent_log_textbox.configure(state="disabled")

    def _refresh_agent_provider_label(self):
        info = provider_by_id(self.db.get_setting("ai_api_provider", DEFAULT_PROVIDER_ID) or DEFAULT_PROVIDER_ID)
        if info.factory is None:
            text = (f"使うAI: {info.label} — 設定タブの「🤖 AI API」で提供元を選ぶと始められます"
                    "（テスト用（模擬）か Gemini）。")
        elif info.factory is GeminiProvider:
            model = AgentConfig.load(self.db.get_setting).model or GEMINI_DEFAULT_MODEL
            text = (f"使うAI: {info.label}（{model}）\n"
                    "⚠️ 無料枠では、送った内容がGoogleの製品の改善に使われます。")
        else:
            text = f"使うAI: {info.label}"
        self.agent_provider_label.configure(text=text)

    def _refresh_agent_state(self):
        runtime = self.agent_runtime
        state = runtime.state if runtime is not None else AGENT_STOPPED
        muted = runtime.muted_until if runtime is not None else None
        quiet = f"（オーナーの合図で静か: {time.strftime('%H:%M', time.localtime(muted))}まで）" if muted else ""
        self.agent_state_label.configure(text=f"状態: {AGENT_STATE_LABELS.get(state, state)}{quiet}",
                                         text_color="#FF6B6B" if state == AGENT_EMERGENCY else ("gray90" if state == AGENT_STOPPED else "#7CFC9A"))
        self.agent_unmute_btn.configure(state="normal" if muted else "disabled")
        running = runtime is not None and runtime.running
        emergency = state == AGENT_EMERGENCY
        self.agent_start_btn.configure(state="normal" if not running and not emergency else "disabled")
        self.agent_stop_btn.configure(state="normal" if running else "disabled")
        self.agent_resume_btn.configure(state="normal" if emergency else "disabled")
        self._refresh_agent_usage()

    def _refresh_agent_usage(self):
        config = AgentConfig.load(self.db.get_setting)
        calls, cost, month_cost = 0, 0.0, 0.0
        if self.agent_runtime is not None:
            try:
                calls, cost = self.agent_runtime.today_usage()
                _calls, month_cost = self.agent_runtime.month_usage()
            except Exception:
                return
        self.agent_usage_label.configure(
            text=f"今日AIを呼んだ回数: {calls} / {config.daily_call_limit}回\n"
                 f"費用の見積もり: 今日 ${cost:.4f} / ${config.daily_cost_limit_usd:.2f}・"
                 f"今月 ${month_cost:.4f} / ${config.monthly_cost_limit_usd:.2f}（請求額ではありません）")

    def start_agent(self):
        runtime = self._ensure_agent_runtime()
        if runtime is None:
            return
        # 渡すスイッチがONのまま提供元を変えていたら、ここで聞き直す（了解が無ければスイッチを切る）
        if self._agent_gravity_on and not self._confirm_agent_gravity_consent():
            self.agent_gravity_var.set(False)
            self._agent_gravity_on = False
            self.db.save_setting(self.AGENT_GRAVITY_SETTING, "0")
            self._append_agent_log("💬 了解をもらえなかったので、GRAVITYのチャットは渡しません。")
        runtime.config = AgentConfig.load(self.db.get_setting)
        runtime.gate.config = runtime.config
        try:
            runtime.deps.store.backup_daily()
        except Exception as e:
            write_error_log(f"AIの記録のバックアップに失敗しました: {e}")
        ok, message = runtime.start()
        if not ok:
            messagebox.showinfo("AI", message)
        else:
            self._start_voice_listener()
        self._refresh_agent_state()

    def stop_agent(self):
        self._stop_voice_listener()
        if self.agent_runtime is not None:
            self.agent_runtime.stop()
        self._refresh_agent_state()

    def emergency_stop_agent(self):
        """どの状態からでも。AIも音声もすぐ止め、「再開」を押すまで何もしない"""
        # まだ送っていない AI の文を捨てる（本人の手入力の分は残す。T50）
        dropped = self.worker.discard_agent_texts()
        if dropped:
            self.append_log(f"🛑 送信待ちにあったAIの文{dropped}件を捨てました。")
        self._stop_voice_listener()
        if self.agent_runtime is not None:
            self.agent_runtime.emergency_stop()
        else:
            self.speech_service.stop_all()
            self.append_log("🛑 緊急停止: 音声を止めました（AIは動いていませんでした）。")
        self._refresh_agent_state()

    def resume_agent(self):
        if self.agent_runtime is not None:
            self.agent_runtime.resume()
            if self.agent_runtime.running:
                self._start_voice_listener()
        self._refresh_agent_state()

    def save_agent_settings(self):
        config = AgentConfig.load(self.db.get_setting)
        name = self.agent_name_entry.get().strip()
        self_names = self.agent_self_names_entry.get().strip()
        owner_names = self.agent_owner_entry.get().strip()
        ignored = self.agent_ignored_entry.get().strip()
        if len(ignored) > AGENT_IGNORED_MAX_CHARS:
            messagebox.showwarning("AI", f"反応しない人は、全部で{AGENT_IGNORED_MAX_CHARS}文字までにしてください。")
            return
        if max(len(name), len(self_names), len(owner_names)) > AGENT_NAMES_MAX_CHARS:
            messagebox.showwarning("AI", f"呼ばれ方・自分のアカウント名・オーナーの名前は、それぞれ{AGENT_NAMES_MAX_CHARS}文字までにしてください。")
            return
        try:
            limit = int(self.agent_limit_entry.get().strip())
        except ValueError:
            messagebox.showwarning("AI", "1日にAIを呼ぶ上限は、0以上の数で入れてください。")
            return
        if limit < 0:
            messagebox.showwarning("AI", "1日にAIを呼ぶ上限は、0以上の数で入れてください。")
            return
        try:
            cost_day = float(self.agent_cost_day_entry.get().strip())
            cost_month = float(self.agent_cost_month_entry.get().strip())
        except ValueError:
            messagebox.showwarning("AI", "費用の上限は、0以上の数（米ドル）で入れてください。")
            return
        if cost_day < 0 or cost_month < 0:
            messagebox.showwarning("AI", "費用の上限は、0以上の数（米ドル）で入れてください。")
            return
        model = next((code for code, label in GEMINI_MODELS if label == self.agent_model_var.get()), GEMINI_DEFAULT_MODEL)
        config.ai_name, config.self_names, config.daily_call_limit = name, self_names, limit
        config.owner_names = owner_names
        config.ignored_people = ignored
        config.daily_cost_limit_usd, config.monthly_cost_limit_usd, config.model = cost_day, cost_month, model
        config.save(self.db.save_setting)
        self._agent_self_names = config.self_name_list
        if self.agent_runtime is not None:
            live = self.agent_runtime.config
            live.ai_name, live.self_names, live.daily_call_limit = name, self_names, limit
            live.owner_names = owner_names
            live.ignored_people = ignored
            live.daily_cost_limit_usd, live.monthly_cost_limit_usd, live.model = cost_day, cost_month, model
        self._append_agent_log(f"⚙️ 設定を保存しました（呼ばれ方: {'・'.join(config.ai_names) or '（なし）'}、"
                               f"自分のアカウント名: {'・'.join(config.self_name_list) or '（なし）'}、"
                               f"反応しない人: {'・'.join(config.ignored_name_list) or '（なし）'}、1日の上限: {limit}回、"
                               f"費用の上限: 1日 ${cost_day:g}・1か月 ${cost_month:g}、モデル: {model}）。"
                               "モデルの変更は、次に「▶ 開始」したときから使います。")
        self._refresh_agent_provider_label()
        self._refresh_agent_usage()

    def submit_agent_manual_event(self):
        text = self.agent_event_text_entry.get().strip()
        if not text:
            return
        runtime = self.agent_runtime
        if runtime is None or not runtime.running:
            messagebox.showinfo("AI", "先に「▶ 開始」を押してください。")
            return
        kind = AGENT_KIND_NOTICE if self.agent_event_kind_var.get() == "お知らせ" else AGENT_KIND_MESSAGE
        speaker = self.agent_event_name_entry.get().strip() if kind == AGENT_KIND_MESSAGE else ""
        event = make_manual_event(text[:200], speaker=speaker, kind=kind)
        if runtime.submit(event):
            who = f"{speaker}: " if speaker else "お知らせ: "
            self._append_agent_log(f"📥 {who}{event.text}")
            self.agent_event_text_entry.delete(0, "end")
        else:
            self._append_agent_log("⚠️ 受け付けられませんでした（止まっている・緊急停止中・待ちが一杯）。")

    # --- 設定タブ（送信クールダウン） ---
    def build_settings_tab(self):
        # ⚠️ 中身を tab_settings へ直接置かないこと。
        # エミュレータ・自動OK・クールダウン・GitHub・自動更新・ローカル更新と
        # 区画が増えて縦に長くなっており、素のフレームだと下がはみ出したまま
        # スクロールできず、画面外の設定を操作できなくなる。
        # タイマータブ・読み上げタブと同じくスクロール枠で包む。
        self.settings_scroll = ctk.CTkScrollableFrame(self.tab_settings, fg_color="transparent")
        self.settings_scroll.pack(fill="both", expand=True)

        self.build_emulator_section(self.settings_scroll)
        self.build_auto_ok_section(self.settings_scroll)
        self.build_daily_task_section(self.settings_scroll)
        self.build_ai_api_section(self.settings_scroll)
        self.build_search_api_section(self.settings_scroll)

        frame = ctk.CTkFrame(self.settings_scroll, fg_color="transparent")
        frame.pack(fill="x", padx=20, pady=(10, 20))

        ctk.CTkLabel(
            frame,
            text="連続送信を抑制する設定です。同じ検知ワードが短時間に連続した場合、\n設定した秒数が経過するまで送信を遅らせます。",
            justify="left"
        ).pack(anchor="w", pady=(0, 15))

        cooldown_enabled_default = self.db.get_setting("cooldown_enabled", "1") == "1"
        self.cooldown_enabled_var = ctk.BooleanVar(value=cooldown_enabled_default)
        self.cooldown_enabled_chk = ctk.CTkCheckBox(
            frame, text="送信間隔（クールダウン）を有効にする",
            variable=self.cooldown_enabled_var,
            command=self.on_cooldown_enabled_toggle
        )
        self.cooldown_enabled_chk.pack(anchor="w", pady=(0, 15))

        seconds_frame = ctk.CTkFrame(frame, fg_color="transparent")
        seconds_frame.pack(anchor="w", pady=(0, 10))

        ctk.CTkLabel(seconds_frame, text="最短送信間隔（秒）:").pack(side="left", padx=(0, 10))
        self.cooldown_seconds_entry = ctk.CTkEntry(seconds_frame, width=100)
        self.cooldown_seconds_entry.insert(0, normalize_number_text(self.db.get_setting("cooldown_seconds", "10")) or "10")
        self.cooldown_seconds_entry.pack(side="left")
        self.cooldown_seconds_entry.bind("<Button-3>", self._show_entry_context_menu)

        ctk.CTkButton(
            frame, text="💾 保存", command=self.save_cooldown_settings, width=120
        ).pack(anchor="w", pady=(15, 0))

        # --- GitHub連携（更新の取得元リポジトリ） ---
        github_separator = ctk.CTkFrame(self.settings_scroll, height=2, fg_color="gray30")
        github_separator.pack(fill="x", padx=20, pady=(20, 15))

        github_frame = ctk.CTkFrame(self.settings_scroll, fg_color="transparent")
        github_frame.pack(fill="x", padx=20, pady=(0, 5))

        ctk.CTkLabel(
            github_frame, text="GitHub連携（アップデートの取得元）",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", pady=(0, 5))

        ctk.CTkLabel(
            github_frame,
            text="アップデートを取得するリポジトリです。変更するとexeを作り直さずに配布元を切り替えられます。\n"
                 "「owner/repo」のほか、GitHubのURLをそのまま貼り付けても構いません。\n"
                 "⚠️ 未認証でアクセスするため、publicリポジトリである必要があります。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", pady=(0, 10))

        repo_input_frame = ctk.CTkFrame(github_frame, fg_color="transparent")
        repo_input_frame.pack(anchor="w", fill="x", pady=(0, 8))

        ctk.CTkLabel(repo_input_frame, text="リポジトリ:").pack(side="left", padx=(0, 8))

        current_owner, current_repo = self.updater.get_repository()
        self.github_repo_entry = ctk.CTkEntry(repo_input_frame, width=320)
        self.github_repo_entry.insert(0, f"{current_owner}/{current_repo}")
        self.github_repo_entry.pack(side="left")
        self.github_repo_entry.bind("<Button-3>", self._show_entry_context_menu)
        self.github_repo_entry.bind("<Return>", lambda e: self.save_github_repository())

        ctk.CTkButton(repo_input_frame, text="💾 保存", width=70,
                      command=self.save_github_repository).pack(side="left", padx=(8, 0))

        self.github_test_btn = ctk.CTkButton(
            repo_input_frame, text="🔗 接続テスト", width=110,
            fg_color="#555555", hover_color="#3a3a3a",
            command=self.test_github_connection
        )
        self.github_test_btn.pack(side="left", padx=(5, 0))

        ctk.CTkButton(
            repo_input_frame, text="↩️ 既定に戻す", width=110,
            fg_color="#555555", hover_color="#3a3a3a",
            command=self.reset_github_repository
        ).pack(side="left", padx=(5, 0))

        self.github_status_label = ctk.CTkLabel(github_frame, text="", justify="left")
        self.github_status_label.pack(anchor="w")

        # --- 自動アップデート ---
        auto_update_separator = ctk.CTkFrame(self.settings_scroll, height=2, fg_color="gray30")
        auto_update_separator.pack(fill="x", padx=20, pady=(20, 15))

        auto_update_frame = ctk.CTkFrame(self.settings_scroll, fg_color="transparent")
        auto_update_frame.pack(fill="x", padx=20, pady=(0, 5))

        ctk.CTkLabel(
            auto_update_frame, text="自動アップデート",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", pady=(0, 5))

        self.auto_update_enabled_var = ctk.BooleanVar(value=self.is_auto_update_enabled())
        ctk.CTkCheckBox(
            auto_update_frame,
            text="新しいバージョンを自動でダウンロードし、終了時に適用する",
            variable=self.auto_update_enabled_var,
            command=self.on_auto_update_toggle
        ).pack(anchor="w", pady=(0, 8))

        ctk.CTkLabel(
            auto_update_frame,
            text=f"起動時と、その後{AUTO_UPDATE_CHECK_INTERVAL_HOURS}時間ごとに新しいバージョンを確認します。\n"
                 "見つかった場合は裏でダウンロードするだけなので、監視や作業は中断されません。\n"
                 "実際の差し替えはアプリを閉じたときに行われ、次に起動すると新しいバージョンになっています。\n"
                 "OFFにすると、これまでどおり確認ダイアログが出るだけになります。",
            justify="left", text_color="gray70"
        ).pack(anchor="w")

        # --- ローカルzipからのアップデート（動作確認・デバッグ用） ---
        separator = ctk.CTkFrame(self.settings_scroll, height=2, fg_color="gray30")
        separator.pack(fill="x", padx=20, pady=(20, 20))

        local_update_frame = ctk.CTkFrame(self.settings_scroll, fg_color="transparent")
        local_update_frame.pack(fill="x", padx=20, pady=(0, 20))

        ctk.CTkLabel(
            local_update_frame,
            text="アップデート（開発者向け）",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", pady=(0, 5))

        ctk.CTkLabel(
            local_update_frame,
            text="GitHubに公開せず、手元のzipファイルを直接指定してアップデートを適用できます。\n"
                 "動作確認やデバッグ用の機能です。zipの中身はGitHub配布時と同じ構成\n"
                 "（exeを含むフォルダ一式）にしてください。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", pady=(0, 10))

        ctk.CTkButton(
            local_update_frame, text="📂 ローカルzipから更新", width=180,
            fg_color="#555555", hover_color="#3a3a3a",
            command=self._start_local_update
        ).pack(anchor="w")

    # ====================================================
    # 🗣️ 読み上げタブ
    # ====================================================
    def build_speech_tab(self):
        # 読み上げの待ち行列とスレッドは音声サービス（self.speech_service。__init__ で作る）が持つ
        self._speech_history = []
        self._speech_phrases_cache = []
        self._clipboard_last_text = None
        self._clipboard_after_id = None
        # ワーカースレッドからの画面更新依頼を受け取る伝言板（_post_to_ui参照）
        self._ui_queue = queue.Queue()
        self._pump_ui_queue()

        frame = ctk.CTkScrollableFrame(self.tab_speech, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=20, pady=15)

        ctk.CTkLabel(
            frame, text="ずんだもんに読み上げてもらう",
            font=ctk.CTkFont(size=16, weight="bold")
        ).pack(anchor="w", pady=(0, 3))

        ctk.CTkLabel(
            frame,
            text="マイクで話せないときに、打った文をキャラの声で流すための機能です。\n"
                 "読み上げにはVOICEVOXまたはAivisSpeechの起動が必要です"
                 "（声の選択は下の「🎤 読み上げの声」にあります）。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", pady=(0, 10))

        # --- VOICEVOXの起動 ---
        # ⚠️ VOICEVOXのURL設定はタイマータブ側にあるが、あちらはアラーム種類が
        # 「ずんだもん」のときしか表示されない。読み上げは種類に関係なくVOICEVOXが要るため、
        # 起動まわりの操作はこのタブにも独立して置く。
        voicevox_section = ctk.CTkFrame(frame)
        voicevox_section.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(
            voicevox_section, text="🟢 VOICEVOXの起動",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 5))

        voicevox_path_frame = ctk.CTkFrame(voicevox_section, fg_color="transparent")
        voicevox_path_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 5))

        ctk.CTkLabel(voicevox_path_frame, text="VOICEVOXの場所:").pack(side="left", padx=(0, 8))
        self.voicevox_path_label = ctk.CTkLabel(
            voicevox_path_frame, text=self._voicevox_path_display_text(),
            text_color="gray70", anchor="w"
        )
        self.voicevox_path_label.pack(side="left", padx=(0, 8))
        ctk.CTkButton(voicevox_path_frame, text="📂 場所を選択", width=110,
                      command=self.select_voicevox_exe).pack(side="left", padx=(0, 5))
        ctk.CTkButton(voicevox_path_frame, text="▶ 今すぐ起動", width=110,
                      fg_color="green", hover_color="darkgreen",
                      command=lambda: self.start_voicevox(silent=False)).pack(side="left", padx=5)

        self.voicevox_autostart_var = ctk.BooleanVar(
            value=self.db.get_setting("voicevox_autostart", "0") == "1"
        )
        ctk.CTkCheckBox(
            voicevox_section, text="このツールの起動と同時にVOICEVOXも起動する",
            variable=self.voicevox_autostart_var,
            command=self.on_voicevox_autostart_toggle
        ).pack(anchor="w", padx=12, pady=(0, 5))

        self.voicevox_status_label = ctk.CTkLabel(
            voicevox_section, text="", justify="left", text_color="gray70"
        )
        self.voicevox_status_label.pack(anchor="w", padx=12, pady=(0, 10))

        # --- AivisSpeechの起動 ---
        # VOICEVOXと同じAPI形式の別エンジン。両方インストールしておいて、
        # アラーム・読み上げのキャラごとにどちらのエンジンを使うか選べる。
        aivisspeech_section = ctk.CTkFrame(frame)
        aivisspeech_section.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(
            aivisspeech_section, text="🟣 AivisSpeechの起動",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 5))

        aivisspeech_path_frame = ctk.CTkFrame(aivisspeech_section, fg_color="transparent")
        aivisspeech_path_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 5))

        ctk.CTkLabel(aivisspeech_path_frame, text="AivisSpeechの場所:").pack(side="left", padx=(0, 8))
        self.aivisspeech_path_label = ctk.CTkLabel(
            aivisspeech_path_frame, text=self._aivisspeech_path_display_text(),
            text_color="gray70", anchor="w"
        )
        self.aivisspeech_path_label.pack(side="left", padx=(0, 8))
        ctk.CTkButton(aivisspeech_path_frame, text="📂 場所を選択", width=110,
                      command=self.select_aivisspeech_exe).pack(side="left", padx=(0, 5))
        ctk.CTkButton(aivisspeech_path_frame, text="▶ 今すぐ起動", width=110,
                      fg_color="green", hover_color="darkgreen",
                      command=lambda: self.start_aivisspeech(silent=False)).pack(side="left", padx=5)

        self.aivisspeech_autostart_var = ctk.BooleanVar(
            value=self.db.get_setting("aivisspeech_autostart", "0") == "1"
        )
        ctk.CTkCheckBox(
            aivisspeech_section, text="このツールの起動と同時にAivisSpeechも起動する",
            variable=self.aivisspeech_autostart_var,
            command=self.on_aivisspeech_autostart_toggle
        ).pack(anchor="w", padx=12, pady=(0, 5))

        aivisspeech_url_frame = ctk.CTkFrame(aivisspeech_section, fg_color="transparent")
        aivisspeech_url_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 5))

        ctk.CTkLabel(aivisspeech_url_frame, text="AivisSpeech URL:").pack(side="left", padx=(0, 8))
        self.aivisspeech_url_entry = ctk.CTkEntry(aivisspeech_url_frame, width=200)
        self.aivisspeech_url_entry.insert(0, self.db.get_setting("aivisspeech_url", DEFAULT_AIVISSPEECH_URL))
        self.aivisspeech_url_entry.pack(side="left")
        self.aivisspeech_url_entry.bind("<FocusOut>", lambda e: self.save_aivisspeech_url())
        self.aivisspeech_url_entry.bind("<Return>", lambda e: self.save_aivisspeech_url())
        self.aivisspeech_url_entry.bind("<Button-3>", self._show_entry_context_menu)

        ctk.CTkButton(aivisspeech_url_frame, text="🔄 接続確認", width=100,
                      command=self.check_aivisspeech_connection).pack(side="left", padx=(8, 5))
        ctk.CTkButton(aivisspeech_url_frame, text="🔄 キャラ一覧を取得", width=150,
                      command=self.refresh_aivisspeech_speakers).pack(side="left")

        self.aivisspeech_status_label = ctk.CTkLabel(
            aivisspeech_section, text="", justify="left", text_color="gray70"
        )
        self.aivisspeech_status_label.pack(anchor="w", padx=12, pady=(0, 10))

        self.build_speech_voice_section(frame)

        # --- 貼り付け欄 ---
        self.speech_textbox = ctk.CTkTextbox(frame, height=110)
        self.speech_textbox.pack(fill="x", pady=(0, 8))
        # LINEなど他アプリからコピーした文をここに貼り付けて使う想定なので、
        # キーワード欄と同じ右クリックメニュー（切り取り/コピー/貼り付け）を付ける
        self.speech_textbox.bind("<Button-3>", self._show_entry_context_menu)
        # Ctrl+Enterで送信。改行を打ちながら書けるよう、Enter単体では送信しない
        self.speech_textbox.bind("<Control-Return>", lambda e: (self.speak_textbox_content(), "break")[1])

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.pack(anchor="w", fill="x", pady=(0, 5))

        ctk.CTkButton(btn_frame, text="🔊 読み上げ (Ctrl+Enter)", width=190,
                      fg_color="green", hover_color="darkgreen",
                      command=self.speak_textbox_content).pack(side="left", padx=(0, 5))
        ctk.CTkButton(btn_frame, text="📋 クリップボードを読み上げ", width=190,
                      command=self.speak_clipboard_once).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="🧹 消去", width=70,
                      fg_color="gray", hover_color="#444444",
                      command=lambda: self.speech_textbox.delete("1.0", tk.END)).pack(side="left", padx=5)

        queue_row = ctk.CTkFrame(frame, fg_color="transparent")
        queue_row.pack(anchor="w", fill="x", pady=(0, 10))
        self.speech_queue_label = ctk.CTkLabel(queue_row, text="読み上げ待ち: なし", text_color="gray70")
        self.speech_queue_label.pack(side="left")
        # 今の読み上げを途中で止め、待っている分も捨てる（アラーム・試聴は別の経路なので止まらない）
        self.speech_stop_btn = ctk.CTkButton(queue_row, text="⏹ 止める", width=90,
                                             fg_color="#8B0000", hover_color="#5C0000",
                                             command=self.stop_speech)
        self.speech_stop_btn.pack(side="left", padx=(12, 0))

        self.build_speech_history_section(frame)
        self.build_speech_phrase_section(frame)

        # --- クリップボード自動監視 ---
        clip_section = ctk.CTkFrame(frame)
        clip_section.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(
            clip_section, text="📋 クリップボード自動読み上げ",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 3))

        self.clipboard_watch_var = ctk.BooleanVar(
            value=self.db.get_setting("clipboard_watch_enabled", "0") == "1"
        )
        ctk.CTkCheckBox(
            clip_section, text="文字をコピーしたら自動で読み上げる",
            variable=self.clipboard_watch_var,
            command=self.on_clipboard_watch_toggle
        ).pack(anchor="w", padx=12, pady=(0, 5))

        ctk.CTkLabel(
            clip_section,
            text="LINEなどでメッセージをコピーすると、そのまま読み上げます。\n"
                 "ONの間はコピーした内容がすべて読み上げられるので、必要なときだけお使いください。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 10))

        self.build_phone_bridge_section(frame)

    def build_speech_history_section(self, parent):
        """直前に読み上げた文の一覧。選んで「もう一度読み上げ」できる。"""
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(
            section, text="🕘 読み上げた履歴",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 2))

        ctk.CTkLabel(
            section,
            text="ダブルクリックでもう一度読み上げます。履歴はアプリを閉じると消えるので、"
                 "また使う文は「⭐ 定型文に保存」しておいてください。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 6))

        list_frame = ctk.CTkFrame(section, fg_color="transparent")
        list_frame.pack(fill="x", padx=12, pady=(0, 8))

        self.speech_history_listbox = tk.Listbox(
            list_frame, height=5, font=("", 11), bg="#2b2b2b", fg="#dce4ee",
            selectbackground="#1f6aa5", highlightthickness=0, bd=0, exportselection=False
        )
        y_scroll = tk.Scrollbar(list_frame, command=self.speech_history_listbox.yview)
        self.speech_history_listbox.config(yscrollcommand=y_scroll.set)
        y_scroll.pack(side="right", fill="y")
        self.speech_history_listbox.pack(side="left", fill="both", expand=True, pady=2)
        self.speech_history_listbox.bind("<Double-Button-1>", lambda e: self.replay_selected_history())

        btn_frame = ctk.CTkFrame(section, fg_color="transparent")
        btn_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 10))

        ctk.CTkButton(btn_frame, text="🔊 もう一度読み上げ", width=160,
                      fg_color="green", hover_color="darkgreen",
                      command=self.replay_selected_history).pack(side="left", padx=(0, 5))
        ctk.CTkButton(btn_frame, text="⭐ 定型文に保存", width=140,
                      command=self.save_selected_history_as_phrase).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="🧹 履歴を消去", width=110,
                      fg_color="gray", hover_color="#444444",
                      command=self.clear_speech_history).pack(side="left", padx=5)

        self._refresh_speech_history_listbox()

    def build_speech_phrase_section(self, parent):
        """よく使う文を保存しておき、ワンクリックで読み上げられるようにする一覧"""
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(
            section, text="⭐ 保存した定型文",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 2))

        ctk.CTkLabel(
            section,
            text="よく使う文を保存しておくと、ダブルクリックですぐ読み上げられます。\n"
                 "ここに保存した文はスマホ側の画面にも並び、タップするだけで読み上げられます。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 6))

        list_frame = ctk.CTkFrame(section, fg_color="transparent")
        list_frame.pack(fill="x", padx=12, pady=(0, 8))

        self.speech_phrase_listbox = tk.Listbox(
            list_frame, height=5, font=("", 11), bg="#2b2b2b", fg="#dce4ee",
            selectbackground="#1f6aa5", highlightthickness=0, bd=0, exportselection=False
        )
        y_scroll = tk.Scrollbar(list_frame, command=self.speech_phrase_listbox.yview)
        self.speech_phrase_listbox.config(yscrollcommand=y_scroll.set)
        y_scroll.pack(side="right", fill="y")
        self.speech_phrase_listbox.pack(side="left", fill="both", expand=True, pady=2)
        self.speech_phrase_listbox.bind("<Double-Button-1>", lambda e: self.speak_selected_phrase())

        btn_frame = ctk.CTkFrame(section, fg_color="transparent")
        btn_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 10))

        ctk.CTkButton(btn_frame, text="🔊 読み上げ", width=110,
                      fg_color="green", hover_color="darkgreen",
                      command=self.speak_selected_phrase).pack(side="left", padx=(0, 5))
        ctk.CTkButton(btn_frame, text="⭐ 入力中の文を保存", width=160,
                      command=self.save_textbox_as_phrase).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="✏️ 入力欄に取り込む", width=150,
                      command=self.load_phrase_into_textbox).pack(side="left", padx=5)
        ctk.CTkButton(btn_frame, text="🗑️ 削除", width=80,
                      fg_color="red", hover_color="darkred",
                      command=self.delete_selected_phrase).pack(side="left", padx=5)

        self._refresh_speech_phrase_listbox()

    # --- 履歴 ---
    def _add_speech_history(self, text):
        """読み上げた文を履歴に積む（既にある文は増やさず、最新の位置へ動かす）"""
        history = self._speech_history
        if text in history:
            history.remove(text)
        history.insert(0, text)
        del history[MAX_SPEECH_HISTORY:]
        self._refresh_speech_history_listbox()

    def _refresh_speech_history_listbox(self):
        self.speech_history_listbox.delete(0, tk.END)
        if not self._speech_history:
            self.speech_history_listbox.insert(tk.END, "  （まだ読み上げていません）")
            self.speech_history_listbox.itemconfig(0, fg="#7a7a7a")
            return
        for text in self._speech_history:
            self.speech_history_listbox.insert(tk.END, f"  {text}")

    def _selected_history_text(self):
        selection = self.speech_history_listbox.curselection()
        if not selection or not self._speech_history:
            return None
        index = selection[0]
        if index >= len(self._speech_history):
            return None
        return self._speech_history[index]

    def replay_selected_history(self):
        text = self._selected_history_text()
        if not text:
            messagebox.showinfo("未選択", "もう一度読み上げる文を履歴から選択してください。")
            return
        self.request_speech(text, source="履歴")

    def save_selected_history_as_phrase(self):
        text = self._selected_history_text()
        if not text:
            messagebox.showinfo("未選択", "定型文に保存する文を履歴から選択してください。")
            return
        self._save_phrase(text)

    def clear_speech_history(self):
        self._speech_history.clear()
        self._refresh_speech_history_listbox()

    # --- 定型文 ---
    def _refresh_speech_phrase_listbox(self, select_phrase_id=None):
        self.speech_phrase_listbox.delete(0, tk.END)
        phrases = self.db.get_speech_phrases()
        self._speech_phrases_cache = phrases

        if not phrases:
            self.speech_phrase_listbox.insert(tk.END, "  （保存した定型文はありません）")
            self.speech_phrase_listbox.itemconfig(0, fg="#7a7a7a")
            return

        for index, phrase in enumerate(phrases):
            self.speech_phrase_listbox.insert(tk.END, f"⭐ {phrase['text']}")
            if phrase["id"] == select_phrase_id:
                self.speech_phrase_listbox.selection_set(index)
                self.speech_phrase_listbox.see(index)

    def _selected_phrase(self):
        selection = self.speech_phrase_listbox.curselection()
        if not selection:
            return None
        phrases = getattr(self, "_speech_phrases_cache", [])
        index = selection[0]
        if index >= len(phrases):
            return None
        return phrases[index]

    def _save_phrase(self, text):
        success, err, phrase_id = self.db.create_speech_phrase(text)
        if not success:
            messagebox.showerror("保存エラー", f"定型文の保存に失敗しました。\n\n詳細: {err}")
            return
        self._refresh_speech_phrase_listbox(select_phrase_id=phrase_id)
        if err == "already":
            self.append_log(f"ℹ️ 「{text}」は既に定型文に保存されています。")
        else:
            self.append_log(f"⭐ 定型文に保存しました:「{text}」")

    def save_textbox_as_phrase(self):
        text = self.speech_textbox.get("1.0", tk.END).strip()
        if not text:
            messagebox.showinfo("入力なし", "上の入力欄に保存したい文を入力してください。")
            return
        self._save_phrase(text)

    def speak_selected_phrase(self):
        phrase = self._selected_phrase()
        if not phrase:
            messagebox.showinfo("未選択", "読み上げる定型文を一覧から選択してください。")
            return
        self.request_speech(phrase["text"], source="定型文")

    def load_phrase_into_textbox(self):
        phrase = self._selected_phrase()
        if not phrase:
            messagebox.showinfo("未選択", "取り込む定型文を一覧から選択してください。")
            return
        self.speech_textbox.delete("1.0", tk.END)
        self.speech_textbox.insert("1.0", phrase["text"])

    def delete_selected_phrase(self):
        phrase = self._selected_phrase()
        if not phrase:
            messagebox.showinfo("未選択", "削除する定型文を一覧から選択してください。")
            return
        if not messagebox.askyesno("確認", f"定型文「{phrase['text']}」を削除します。\n\nよろしいですか？"):
            return
        success, err = self.db.delete_speech_phrase(phrase["id"])
        if success:
            self._refresh_speech_phrase_listbox()
            self.append_log(f"🗑️ 定型文を削除しました:「{phrase['text']}」")
        else:
            messagebox.showerror("削除エラー", f"定型文の削除に失敗しました。\n\n詳細: {err}")

    def build_speech_voice_section(self, parent):
        """読み上げに使う声（キャラ・スタイル）と音量の設定エリア"""
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(
            section, text="🎤 読み上げの声",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 3))

        ctk.CTkLabel(
            section,
            text="VOICEVOXやAivisSpeechに入っているキャラから選べます。アラーム音の声とは別に設定できます。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 8))

        speakers = self.get_all_speakers()
        saved_id = self.get_speech_speaker_id()
        char_name, style_name = self.find_speaker_by_id(saved_id)
        if char_name not in speakers:
            char_name = next(iter(speakers))
            style_name = next(iter(speakers[char_name]))

        voice_frame = ctk.CTkFrame(section, fg_color="transparent")
        voice_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 8))

        ctk.CTkLabel(voice_frame, text="キャラ:").pack(side="left", padx=(0, 6))
        self.speech_char_var = ctk.StringVar(value=char_name)
        self.speech_char_menu = ctk.CTkOptionMenu(
            voice_frame, variable=self.speech_char_var, values=sorted(speakers.keys()),
            command=self.on_speech_char_change, width=170
        )
        self.speech_char_menu.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(voice_frame, text="スタイル:").pack(side="left", padx=(0, 6))
        self.speech_style_var = ctk.StringVar(value=style_name)
        self.speech_style_menu = ctk.CTkOptionMenu(
            voice_frame, variable=self.speech_style_var,
            values=list(speakers.get(char_name, {"ノーマル": 3}).keys()),
            command=self.on_speech_style_change, width=140
        )
        self.speech_style_menu.pack(side="left", padx=(0, 12))

        ctk.CTkButton(voice_frame, text="🔄 キャラ一覧を取得", width=150,
                      command=self.refresh_voicevox_speakers).pack(side="left", padx=(0, 5))

        vol_frame = ctk.CTkFrame(section, fg_color="transparent")
        vol_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 10))

        ctk.CTkLabel(vol_frame, text="音量:").pack(side="left", padx=(0, 8))
        saved_volume = self.get_speech_volume()
        self.speech_volume_var = ctk.IntVar(value=saved_volume)
        ctk.CTkSlider(
            vol_frame, from_=0, to=100, number_of_steps=100,
            variable=self.speech_volume_var, command=self.on_speech_volume_change, width=220
        ).pack(side="left", padx=(0, 8))
        self.speech_volume_label = ctk.CTkLabel(vol_frame, text=f"{saved_volume}%", width=45)
        self.speech_volume_label.pack(side="left", padx=(0, 12))

        ctk.CTkButton(vol_frame, text="🔊 試聴", width=90,
                      command=self.test_speech_voice).pack(side="left")

        self.build_audio_output_section(section)

    def build_audio_output_section(self, parent):
        """読み上げ・アラームを鳴らす出力デバイスを選ぶエリア"""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(anchor="w", fill="x", padx=12, pady=(0, 10))

        ctk.CTkLabel(row, text="出力先:").pack(side="left", padx=(0, 8))

        devices = self.list_output_devices()
        saved = self._match_saved_device(
            (self.db.get_setting("audio_output_device", "") or "").strip(),
            devices, self.AUDIO_OUTPUT_DEFAULT_LABEL)
        # 名前が切り詰められた分（旧バージョンからの引き継ぎ）は、
        # 今の表記に置き換えて保存し直す
        if saved != self.AUDIO_OUTPUT_DEFAULT_LABEL:
            self.db.save_setting("audio_output_device", saved)
        self.audio_output_var = ctk.StringVar(value=saved)
        self.audio_output_menu = ctk.CTkOptionMenu(
            row, variable=self.audio_output_var, values=devices,
            command=self.on_audio_output_change, width=290)
        self.audio_output_menu.pack(side="left", padx=(0, 8))

        ctk.CTkButton(row, text="🔄", width=36,
                      command=self.refresh_output_devices).pack(side="left", padx=(0, 8))

        if sounddevice is None:
            # 出せない理由を黙って隠さない
            ctk.CTkLabel(
                row, text="※ この環境では出力先を選べません（既定のデバイスに鳴ります）",
                text_color="#d08a4a").pack(side="left")
        else:
            ctk.CTkLabel(
                row, text="※ VB-CABLE等を選ぶと、その先へ声を流せます",
                text_color="gray70").pack(side="left")

        self.build_audio_input_section(parent)

    def build_audio_input_section(self, parent):
        """マイク（入力デバイス）を選ぶエリア"""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(anchor="w", fill="x", padx=12, pady=(0, 4))

        ctk.CTkLabel(row, text="マイク:").pack(side="left", padx=(0, 8))

        devices = self.list_input_devices()
        saved = self._match_saved_device(
            (self.db.get_setting("audio_input_device", "") or "").strip(),
            devices, self.AUDIO_INPUT_DEFAULT_LABEL)
        if saved != self.AUDIO_INPUT_DEFAULT_LABEL:
            self.db.save_setting("audio_input_device", saved)
        self.audio_input_var = ctk.StringVar(value=saved)
        self.audio_input_menu = ctk.CTkOptionMenu(
            row, variable=self.audio_input_var, values=devices,
            command=self.on_audio_input_change, width=290)
        self.audio_input_menu.pack(side="left", padx=(0, 8))

        ctk.CTkButton(row, text="🔄", width=36,
                      command=self.refresh_input_devices).pack(side="left", padx=(0, 8))
        ctk.CTkButton(row, text="🎙️ 拾えるか確認", width=130,
                      command=self.check_input_level).pack(side="left")

        pass_row = ctk.CTkFrame(parent, fg_color="transparent")
        pass_row.pack(anchor="w", fill="x", padx=12, pady=(0, 10))

        self.input_passthrough_var = ctk.BooleanVar(value=False)
        self.input_passthrough_check = ctk.CTkCheckBox(
            pass_row, text="マイクの音を出力先へ流す",
            variable=self.input_passthrough_var,
            command=self.on_input_passthrough_toggle)
        self.input_passthrough_check.pack(side="left", padx=(0, 10))

        self.input_status_label = ctk.CTkLabel(pass_row, text="", text_color="gray70")
        self.input_status_label.pack(side="left")

        if sounddevice is None:
            self.input_passthrough_check.configure(state="disabled")
            self._set_input_status("※ この環境ではマイクを扱えません", "#d08a4a")
        else:
            self._set_input_status("※ 自分の声と読み上げを、同じ出力先にまとめられます")

    def _set_input_status(self, text, color="gray70"):
        self.input_status_label.configure(text=text, text_color=color)

    def _sync_passthrough_ui(self):
        """転送が止まったときに、チェックの状態を実態に合わせる"""
        if not self.is_input_passthrough_running():
            self.input_passthrough_var.set(False)
            self._set_input_status("※ マイクの転送は止まっています")

    def refresh_input_devices(self):
        # 一覧を読み直せないとき（ほかの流れが開いている・PortAudio を立ち上げ直せない）は古い一覧のまま。選んでいたマイクは消さない。
        # ⚠️ 読み直せたかは、一覧を作った後の状態で見る（一覧を作るときにも読み直すので、先に見ると食い違う）
        with mme.PORTAUDIO.lock:
            devices = self.list_input_devices()
            fresh = sounddevice is None or mme.INPUT not in mme.PORTAUDIO.stale(sounddevice)
        self.audio_input_menu.configure(values=devices)
        if not fresh:
            self.append_log("ℹ️ " + mme.PORTAUDIO.refusal(sounddevice, listing=True).replace("\n", ""))
        elif self.audio_input_var.get() not in devices:
            self.audio_input_var.set(self.AUDIO_INPUT_DEFAULT_LABEL)
            self.db.save_setting("audio_input_device", "")
            self.append_log("ℹ️ 選んでいたマイクが見つからないため、既定に戻しました。")
        self.append_log(f"🔄 マイクの一覧を更新しました（{len(devices) - 1}件）。")

    def on_audio_input_change(self, name=None):
        chosen = self.audio_input_var.get()
        if chosen == self.AUDIO_INPUT_DEFAULT_LABEL:
            self.db.save_setting("audio_input_device", "")
            self.append_log("⚙️ マイクを既定のデバイスにしました。")
        else:
            self.db.save_setting("audio_input_device", chosen)
            self.append_log(f"⚙️ マイクを「{chosen}」にしました。")
        # 転送中にマイクを変えたら、新しいマイクで開き直す
        if self.is_input_passthrough_running():
            self.stop_input_passthrough()
            started, reason = self.start_input_passthrough()
            if not started:
                self.input_passthrough_var.set(False)
                self._set_input_status(f"⚠️ {reason.splitlines()[0]}", "#d08a4a")

    def check_input_level(self):
        """マイクが拾えているかを、実際に少し録って確かめる"""
        self._set_input_status("マイクを確認しています...")
        self.update_idletasks()

        def run():
            level, reason = self.measure_input_level()
            if level is None:
                self._post_to_ui(lambda: self._set_input_status(f"⚠️ {reason}", "#d08a4a"))
                self._post_to_ui(lambda: self.append_log(f"⚠️ マイクの確認: {reason}"))
                return
            if level < 2:
                text, color = f"音を拾えていません（音量 {level}%）。話しながらもう一度お試しください。", "#d08a4a"
            else:
                text, color = f"✅ 拾えています（音量 {level}%）", "#4a9e4a"
            self._post_to_ui(lambda: self._set_input_status(text, color))
            self._post_to_ui(lambda: self.append_log(f"🎙️ マイクの確認: 音量 {level}%"))

        threading.Thread(target=run, daemon=True).start()

    def on_input_passthrough_toggle(self):
        if self.input_passthrough_var.get():
            started, reason = self.start_input_passthrough()
            if not started:
                self.input_passthrough_var.set(False)
                self._set_input_status(f"⚠️ {reason.splitlines()[0]}", "#d08a4a")
                messagebox.showwarning("マイクの転送", reason)
                return
            out = self.get_audio_output_device()
            self._set_input_status(f"🔴 転送中 → {out}", "#4a9e4a")
            self.append_log(f"🔴 マイクの音を「{out}」へ流し始めました。")
        else:
            self.stop_input_passthrough()
            self._set_input_status("※ 自分の声と読み上げを、同じ出力先にまとめられます")
            self.append_log("⏹️ マイクの転送を止めました。")

    def refresh_output_devices(self):
        """つなぎ直した機器を拾い直す"""
        devices = self.list_output_devices()
        self.audio_output_menu.configure(values=devices)
        if self.audio_output_var.get() not in devices:
            self.audio_output_var.set(self.AUDIO_OUTPUT_DEFAULT_LABEL)
            self.db.save_setting("audio_output_device", "")
            self.append_log("ℹ️ 選んでいた出力先が見つからないため、既定のデバイスに戻しました。")
        self.append_log(f"🔄 出力先の一覧を更新しました（{len(devices) - 1}件）。")

    def on_audio_output_change(self, name=None):
        chosen = self.audio_output_var.get()
        if chosen == self.AUDIO_OUTPUT_DEFAULT_LABEL:
            self.db.save_setting("audio_output_device", "")
            self.append_log("⚙️ 出力先を既定のデバイスにしました。")
        else:
            self.db.save_setting("audio_output_device", chosen)
            self.append_log(f"⚙️ 出力先を「{chosen}」にしました。")
        # 選び直したら、前の機器で出した警告は忘れる
        self._warned_output_device = None

    def on_speech_char_change(self, char_name=None):
        """キャラを変えたら、そのキャラが持つスタイルにプルダウンを差し替える"""
        speakers = self.get_all_speakers()
        styles = speakers.get(self.speech_char_var.get(), {})
        if not styles:
            return
        names = list(styles.keys())
        self.speech_style_menu.configure(values=names)
        if self.speech_style_var.get() not in styles:
            self.speech_style_var.set(names[0])
        self.on_speech_style_change()

    def on_speech_style_change(self, style_name=None):
        speakers = self.get_all_speakers()
        char = self.speech_char_var.get()
        style = self.speech_style_var.get()
        speaker_id = speakers.get(char, {}).get(style)
        if speaker_id is None:
            return
        self.db.save_setting("speech_speaker_id", str(speaker_id))
        self.append_log(f"⚙️ 読み上げの声を「{char} / {style}」に設定しました。")

    def on_speech_volume_change(self, value):
        volume = int(float(value))
        self.speech_volume_label.configure(text=f"{volume}%")
        # ドラッグ中に毎回DBへ書かないよう、少し待ってからまとめて保存する
        pending_id = getattr(self, "_speech_volume_save_id", None)
        if pending_id is not None:
            try:
                self.after_cancel(pending_id)
            except Exception:
                pass
        self._speech_volume_save_id = self.after(
            300, lambda: self.db.save_setting("speech_volume", str(volume))
        )

    def refresh_voicevox_speakers(self):
        """VOICEVOXから全キャラを取り直してプルダウンに反映する"""
        self.append_log("🔄 VOICEVOXからキャラ一覧を取得しています...")

        def run():
            try:
                speakers = self.fetch_voicevox_speakers()
            except Exception as e:
                message = (
                    f"VOICEVOXからキャラ一覧を取得できませんでした。\n\n"
                    f"URL: {self.get_voicevox_url()}\n詳細: {e}\n\n"
                    "VOICEVOXを起動してから、もう一度お試しください。"
                )
                self._post_to_ui(lambda: messagebox.showerror("取得できません", message))
                self._post_to_ui(lambda: self.append_log("⚠️ キャラ一覧を取得できませんでした。"))
                return
            self._post_to_ui(lambda: self._apply_voicevox_speakers(speakers))

        threading.Thread(target=run, daemon=True).start()

    def refresh_aivisspeech_speakers(self):
        """AivisSpeechから全キャラを取り直してプルダウンに反映する（VOICEVOX版と同じ形）"""
        self.append_log("🔄 AivisSpeechからキャラ一覧を取得しています...")

        def run():
            try:
                speakers = self.fetch_aivisspeech_speakers()
            except Exception as e:
                message = (
                    f"AivisSpeechからキャラ一覧を取得できませんでした。\n\n"
                    f"URL: {self.get_aivisspeech_url()}\n詳細: {e}\n\n"
                    "AivisSpeechを起動してから、もう一度お試しください。"
                )
                self._post_to_ui(lambda: messagebox.showerror("取得できません", message))
                self._post_to_ui(lambda: self.append_log("⚠️ キャラ一覧を取得できませんでした。"))
                return
            self._post_to_ui(lambda: self._apply_aivisspeech_speakers(speakers))

        threading.Thread(target=run, daemon=True).start()

    def _refresh_voice_dropdowns(self):
        """
        キャラ選択プルダウン(アラーム/読み上げ)を、いま分かっている全エンジンの
        キャラ(get_all_speakers)で作り直す。

        ⚠️ どちらか一方のエンジンだけを取得し直した場合でも、必ずここを通して
        「取得済みの全エンジン分」で作り直すこと。取得した側の一覧だけで
        プルダウンを差し替えると、もう一方のエンジンの選択肢が消えてしまう。
        """
        speakers = self.get_all_speakers()
        names = sorted(speakers.keys())
        # 読み上げタブとアラーム（タイマータブ）は同じキャラ一覧を共有する
        for char_var, char_menu, on_change in (
            (getattr(self, "speech_char_var", None), getattr(self, "speech_char_menu", None),
             self.on_speech_char_change),
            (getattr(self, "alarm_char_var", None), getattr(self, "alarm_char_menu", None),
             self.on_alarm_char_change),
        ):
            if char_var is None or char_menu is None:
                continue
            char_menu.configure(values=names)
            if names and char_var.get() not in speakers:
                char_var.set(names[0])
            on_change()

    def _apply_voicevox_speakers(self, speakers):
        """取得したVOICEVOXのキャラ一覧を保存し、両方のプルダウンに反映する"""
        self._voicevox_speakers = speakers
        self.db.save_setting("voicevox_speakers", json.dumps(speakers, ensure_ascii=False))
        # 合成結果のキャッシュは話者IDごとなので捨てなくてよいが、
        # スタイル構成が変わった可能性があるため念のため空にする
        self.tts_engines[TTS_ENGINE_VOICEVOX].clear_cache()
        self._refresh_voice_dropdowns()

        total_styles = sum(len(v) for v in speakers.values())
        self.append_log(f"✅ VOICEVOXから{len(speakers)}キャラ・{total_styles}スタイルを読み込みました。")
        messagebox.showinfo(
            "取得しました",
            f"{len(speakers)}キャラ・{total_styles}スタイルを読み込みました。\n"
            "「キャラ」と「スタイル」から選んでください。"
        )

    def _apply_aivisspeech_speakers(self, speakers):
        """取得したAivisSpeechのキャラ一覧を保存し、両方のプルダウンに反映する"""
        self._aivisspeech_speakers = speakers
        self.db.save_setting("aivisspeech_speakers", json.dumps(speakers, ensure_ascii=False))
        self.tts_engines[TTS_ENGINE_AIVISSPEECH].clear_cache()
        self._refresh_voice_dropdowns()

        total_styles = sum(len(v) for v in speakers.values())
        self.append_log(f"✅ AivisSpeechから{len(speakers)}キャラ・{total_styles}スタイルを読み込みました。")
        messagebox.showinfo(
            "取得しました",
            f"{len(speakers)}キャラ・{total_styles}スタイルを読み込みました。\n"
            "「キャラ」と「スタイル」から選んでください。"
        )

    def test_speech_voice(self):
        """現在の声・音量で試聴する"""
        if self.get_speech_volume() == 0:
            messagebox.showinfo("音量0", "音量が0のため音は鳴りません。スライダーを上げてください。")
            return
        char = self.speech_char_var.get()
        self.request_speech(f"{char}の声で読み上げます。", source="試聴")

    def build_phone_bridge_section(self, parent):
        """スマホから文字を送って読み上げさせるための設定エリア"""
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(
            section, text="📱 スマホから送って読み上げ",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 3))

        ctk.CTkLabel(
            section,
            text="ONにすると、同じWi-Fiにいるスマホのブラウザから文を送れるようになります。\n"
                 "スマホで打った文が、そのままPCのずんだもんの声で流れます。\n"
                 "⚠️ 同じネットワークの人が音を出せてしまわないよう、送信には暗証番号が必要です。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 8))

        self.phone_bridge_var = ctk.BooleanVar(
            value=self.db.get_setting("phone_bridge_enabled", "0") == "1"
        )
        ctk.CTkCheckBox(
            section, text="スマホからの受け取りを有効にする",
            variable=self.phone_bridge_var,
            command=self.on_phone_bridge_toggle
        ).pack(anchor="w", padx=12, pady=(0, 8))

        # ⚠️ スマホのブラウザでマイク（音声認識）を使うには「安全なページ(https)」が要る。
        # 平文HTTPだとブラウザがマイクを開かせてくれないため、この切り替えを用意する。
        self.phone_bridge_https_var = ctk.BooleanVar(
            value=self.db.get_setting("phone_bridge_https", "0") == "1"
        )
        https_check = ctk.CTkCheckBox(
            section, text="HTTPSで配信する（スマホのマイクで話すために必要）",
            variable=self.phone_bridge_https_var,
            command=self.on_phone_bridge_https_toggle
        )
        https_check.pack(anchor="w", padx=12, pady=(0, 4))
        if x509 is None:
            https_check.configure(state="disabled")
            ctk.CTkLabel(
                section, text="※ この環境ではHTTPSを使えません（証明書を作る部品がありません）",
                text_color="#d08a4a", justify="left"
            ).pack(anchor="w", padx=12, pady=(0, 6))

        self.phone_bridge_info_label = ctk.CTkLabel(
            section, text="", justify="left", font=ctk.CTkFont(size=13)
        )
        self.phone_bridge_info_label.pack(anchor="w", padx=12, pady=(0, 5))

        phone_btn_frame = ctk.CTkFrame(section, fg_color="transparent")
        phone_btn_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 10))

        ctk.CTkButton(phone_btn_frame, text="🔢 暗証番号を作り直す", width=160,
                      fg_color="#555555", hover_color="#3a3a3a",
                      command=self.regenerate_phone_bridge_pin).pack(side="left", padx=(0, 5))
        ctk.CTkButton(phone_btn_frame, text="📋 URLをコピー", width=130,
                      fg_color="#555555", hover_color="#3a3a3a",
                      command=self.copy_phone_bridge_url).pack(side="left", padx=5)

        self._refresh_phone_bridge_info()

    # ====================================================
    # 🗣️ 読み上げ（ずんだもん）
    # ====================================================
    def _post_to_ui(self, callback):
        """
        ワーカースレッドからUIスレッドへ処理を渡す。

        ⚠️ ここで self.after() を直接呼んではいけない。after()の内部で行う
        Tclへの登録は、メインスレッド以外から呼ぶと例外になるか、
        Tclインタプリタのロック待ちで「そのまま止まる」かのどちらかになる。
        止まった場合、読み上げワーカーは次の1件に進めず、以後まったく喋らなくなる。

        そこで、ワーカーはTkにいっさい触れず、ただのキューに用件を置くだけにする。
        取り出して実行するのはメインスレッド側(_pump_ui_queue)の仕事。
        """
        self._ui_queue.put(callback)

    # UI更新の失敗を記録する種類の上限。
    # 同じ失敗が毎周回で起きてもファイルを溢れさせないための歯止め。
    MAX_UI_ERROR_KINDS = 20

    def _record_ui_callback_error(self, detail):
        """UI更新の失敗を残す（同じ内容は1度だけ／ループは止めない）"""
        seen = getattr(self, "_ui_error_seen", None)
        if seen is None:
            seen = self._ui_error_seen = {}
        key = (detail.strip().splitlines() or ["unknown"])[-1][:200]
        seen[key] = seen.get(key, 0) + 1
        if seen[key] != 1 or len(seen) > self.MAX_UI_ERROR_KINDS:
            return
        write_error_log(f"UI更新の処理に失敗しました:\n{detail}")
        # 画面にも一度だけ知らせる。ここでの失敗が再帰しないよう印を立てる。
        if not getattr(self, "_ui_error_notified", False):
            self._ui_error_notified = True
            try:
                self.append_log(
                    "⚠️ 画面の更新処理でエラーが発生しました。"
                    f"詳細は {os.path.basename(ERROR_LOG_FILE)} を確認してください。")
            except Exception:
                pass

    def _pump_ui_queue(self):
        """
        ワーカーから届いた用件をメインスレッドで実行する。
        起動中はずっと回り続けるため、1件の失敗でループが途切れないようにする。
        """
        try:
            while True:
                try:
                    callback = self._ui_queue.get_nowait()
                except queue.Empty:
                    break
                try:
                    callback()
                except Exception:
                    # ⚠️ 握りつぶすだけにしてはいけない。
                    # ここはワーカーからUIへの用件が すべて 通る一本道なので、
                    # 何も残さないと「ログが出ない」「読み上げ履歴が増えない」
                    # といった症状の手掛かりが完全に消える。
                    # ループは止めず、同じ内容は1度だけ記録する。
                    self._record_ui_callback_error(traceback.format_exc())
        finally:
            # 終了処理に入っていたら予約し直さない（破棄後の発火を避ける）
            if not getattr(self, "_closing", False):
                try:
                    self._pump_after_id = self.after(120, self._pump_ui_queue)
                except tk.TclError:
                    pass

    def request_speech(self, text, source=""):
        """
        読み上げを依頼する。どのスレッドから呼んでもよい。
        戻り値: 受け付けたらTrue、待ち行列が一杯で捨てたらFalse。
        """
        text = (text or "").strip()
        if not text:
            return False
        text = text[:MAX_SPEECH_TEXT_LENGTH]

        # 貼り付け欄・クリップボード・スマホの3系統から同時に来るので、音声サービスの1本の待ち行列で順番に喋る。
        # 声と音量は「喋る時点」の読み上げ用の設定を読む（アラームとは別の声・音量）
        if not self.speech_service.enqueue(SpeechJob(text=text, source=source)):
            # 連打や誤送信で延々と喋り続けないよう、溢れた分は捨てる
            self._post_to_ui(lambda: self.append_log("⚠️ 読み上げの待ち行列が一杯のため、1件を破棄しました。"))
            return False

        label = f"[{source}] " if source else ""
        self._post_to_ui(lambda: self.append_log(f"🗣️ 読み上げ: {label}「{text}」"))
        self._post_to_ui(lambda: self._add_speech_history(text))
        return True

    def _on_speech_event(self, kind, job, detail):
        """
        音声サービスからの知らせ。⚠️ 音声サービスのスレッドから呼ばれるので、画面には伝言板を通して触る。
        """
        if kind == SPEECH_EVENT_QUEUE_CHANGED:
            self._post_to_ui(self._refresh_speech_queue_label)
        elif kind == SPEECH_EVENT_FAILED:
            # エンジン未起動などで失敗しても、音声サービスは次の用件へ進む（以前のワーカーと同じ）
            engine, _ = self._split_voice_selector(job.voice or self.get_speech_speaker_id())
            message = (
                f"⚠️ 読み上げに失敗しました（{detail}）。"
                f"{TTS_ENGINES[engine]['label']}が起動しているか確認してください。"
            )
            self._post_to_ui(lambda m=message: self.append_log(m))

    def stop_speech(self):
        """「⏹ 止める」: 今の読み上げを途中で止め、待っている分も捨てる"""
        busy = self.speech_service.is_busy()
        dropped = self.speech_service.stop_all()
        if not busy and not dropped:
            self.append_log("⏹ 止める読み上げはありません。")
            return
        self.append_log(f"⏹ 読み上げを止めました（待っていた{dropped}件も取り消し）。" if dropped
                        else "⏹ 読み上げを止めました。")

    def _refresh_speech_queue_label(self):
        waiting = self.speech_service.pending_count()
        self.speech_queue_label.configure(
            text=f"読み上げ待ち: {waiting}件" if waiting else "読み上げ待ち: なし"
        )

    def speak_textbox_content(self):
        """貼り付け欄の内容を読み上げる。読み上げたら欄は空にして、次の文をすぐ打てるようにする。"""
        text = self.speech_textbox.get("1.0", tk.END).strip()
        if not text:
            return
        if self.request_speech(text, source="手入力"):
            self.speech_textbox.delete("1.0", tk.END)

    def _read_clipboard_text(self):
        """クリップボードの文字列を取り出す（画像など文字以外が入っている場合はNone）"""
        try:
            return self.clipboard_get()
        except tk.TclError:
            return None

    def speak_clipboard_once(self):
        text = (self._read_clipboard_text() or "").strip()
        if not text:
            messagebox.showinfo("クリップボード", "クリップボードに文字が入っていません。")
            return
        # 手動で押した分は、自動監視が同じ内容を二重に読まないよう記憶しておく
        self._clipboard_last_text = text
        self.request_speech(text, source="クリップボード")

    def on_clipboard_watch_toggle(self):
        enabled = self.clipboard_watch_var.get()
        self.db.save_setting("clipboard_watch_enabled", "1" if enabled else "0")
        if enabled:
            # ONにした瞬間に、既にコピー済みの内容を読み上げてしまわないようにする
            self._clipboard_last_text = (self._read_clipboard_text() or "").strip()
            self._watch_clipboard()
            self.append_log("⚙️ クリップボードの自動読み上げを ON にしました。")
        else:
            if self._clipboard_after_id is not None:
                self.after_cancel(self._clipboard_after_id)
                self._clipboard_after_id = None
            self.append_log("⚙️ クリップボードの自動読み上げを OFF にしました。")

    # メンションのあとに文を貼るため、監視がPCのクリップボードを借りている間（2026-10-24）。⚠️ 借りた文（AIの文）を読み上げない
    _clipboard_borrowed = False

    def _clipboard_borrow(self, borrowed, restored):
        """監視のスレッドから呼ばれる。返したら、戻した中身を「もう読んだ」にする（戻したものを新しくコピーしたとみなさない）"""
        if not borrowed:
            self._clipboard_last_text = (restored or "").strip()
        self._clipboard_borrowed = borrowed

    def _watch_clipboard(self):
        """クリップボードを定期的に見て、内容が変わっていたら読み上げる"""
        if getattr(self, "_closing", False) or not self.clipboard_watch_var.get():
            self._clipboard_after_id = None
            return
        text = None if self._clipboard_borrowed else (self._read_clipboard_text() or "").strip()
        if text and text != self._clipboard_last_text:
            self._clipboard_last_text = text
            self.request_speech(text, source="クリップボード")
        self._clipboard_after_id = self.after(700, self._watch_clipboard)

    # --- VOICEVOXの自動起動 ---
    def get_voicevox_exe_path(self):
        return self.db.get_setting("voicevox_exe_path", "") or ""

    def is_voicevox_ready(self, timeout=2):
        """VOICEVOXエンジンが応答するか（＝すでに起動しているか）を確かめる"""
        try:
            self._voicevox_request("/version", timeout=timeout)
            return True
        except Exception:
            return False

    def select_voicevox_exe(self):
        path = filedialog.askopenfilename(
            title="VOICEVOXの実行ファイル(VOICEVOX.exe)を選択",
            filetypes=[("実行ファイル", "*.exe"), ("すべてのファイル", "*.*")]
        )
        if not path:
            return
        self.db.save_setting("voicevox_exe_path", path)
        self.voicevox_path_label.configure(text=self._voicevox_path_display_text())
        self.append_log(f"✅ VOICEVOXの場所を設定しました: {os.path.basename(path)}")

    def _voicevox_path_display_text(self):
        path = self.get_voicevox_exe_path()
        return os.path.basename(path) if path else "未設定"

    def on_voicevox_autostart_toggle(self):
        enabled = self.voicevox_autostart_var.get()
        self.db.save_setting("voicevox_autostart", "1" if enabled else "0")
        self.append_log(f"⚙️ VOICEVOXの同時起動を {'ON' if enabled else 'OFF'} にしました。")
        if enabled and not self.get_voicevox_exe_path():
            messagebox.showinfo(
                "VOICEVOXの場所",
                "VOICEVOXの実行ファイルの場所を設定してください。\n"
                "「📂 場所を選択」から VOICEVOX.exe を指定します。"
            )

    def start_voicevox(self, silent=False):
        """
        VOICEVOXを起動する。すでに起動していれば何もしない。
        起動には時間がかかるため、待ち受けは必ずワーカースレッドで行う。
        """
        path = self.get_voicevox_exe_path()
        if not path or not os.path.exists(path):
            message = (
                "VOICEVOXの場所が設定されていません。「📂 場所を選択」から指定してください。"
                if not path else
                f"設定されたVOICEVOXが見つかりません: {path}"
            )
            self._set_voicevox_status(f"⚠️ {message}", "#d08a4a")
            self.append_log(f"⚠️ {message}")
            if not silent:
                messagebox.showwarning("VOICEVOX", message)
            return

        self._set_voicevox_status("VOICEVOXの状態を確認しています...", "gray70")

        # 起動待ちは最大90秒ループするため、画面更新は必ず_post_to_ui経由で行う。
        # ここで直接 self.after() を呼ぶと、Tclのロック待ちでこのスレッドが止まり、
        # 起動が終わっても画面がいつまでも「確認中」のままになりうる。
        def run():
            if self.is_voicevox_ready():
                self._post_to_ui(lambda: self._on_voicevox_ready(already_running=True))
                return

            try:
                # 別プロセスとして起動し、こちらの終了に巻き込まれないようにする
                self._voicevox_process = subprocess.Popen([path], cwd=os.path.dirname(path) or None)
            except Exception as e:
                # except節を抜けると変数eは消える。_post_to_uiのlambdaは後からメインスレッドで
                # 実行されるため、lambda内でeを参照するとNameErrorになり、
                # 肝心の失敗理由が表示されない。先に文字列へ組み立てておく。
                message = f"起動に失敗しました: {e}"
                self._post_to_ui(lambda: self._on_voicevox_failed(message, silent))
                return

            self._post_to_ui(lambda: self._set_voicevox_status(
                "VOICEVOXを起動しています...（初回は時間がかかります）", "gray70"))

            # エンジンが応答を返せるようになるまで待つ。
            # プロセスが立ち上がっただけでは合成できないため、/version が通るまでを「起動完了」とする。
            deadline = time.time() + VOICEVOX_STARTUP_TIMEOUT_SECONDS
            while time.time() < deadline:
                if self.is_voicevox_ready():
                    self._post_to_ui(lambda: self._on_voicevox_ready(already_running=False))
                    return
                time.sleep(2)

            self._post_to_ui(lambda: self._on_voicevox_failed(
                f"{VOICEVOX_STARTUP_TIMEOUT_SECONDS}秒待っても応答がありませんでした。", silent))

        threading.Thread(target=run, daemon=True).start()

    def _on_voicevox_ready(self, already_running):
        if already_running:
            self._set_voicevox_status("✅ VOICEVOXは既に起動しています。", "#4a9e4a")
            self.append_log("✅ VOICEVOXは既に起動していました。")
        else:
            self._set_voicevox_status("✅ VOICEVOXの起動が完了しました。", "#4a9e4a")
            self.append_log("✅ VOICEVOXを起動しました。読み上げが使えます。")

    def _on_voicevox_failed(self, message, silent):
        self._set_voicevox_status(f"⚠️ {message}", "#d08a4a")
        self.append_log(f"⚠️ VOICEVOX: {message}")
        if not silent:
            messagebox.showwarning("VOICEVOX", message)

    def _set_voicevox_status(self, text, color="gray70"):
        self.voicevox_status_label.configure(text=text, text_color=color)

    # --- AivisSpeechの自動起動 ---
    # ⚠️ VOICEVOXの起動処理と1対1で対応している（同じ罠・同じ対策も含めて）。
    # 特に start_aivisspeech の except節: 節を抜けると変数eは消えるため、
    # _post_to_ui に渡すlambdaの中でeを直接参照するとNameErrorになり、
    # 肝心の失敗理由が表示されない。VOICEVOX版と同じく、先に文字列へ組み立てておく。
    def get_aivisspeech_exe_path(self):
        return self.db.get_setting("aivisspeech_exe_path", "") or ""

    def is_aivisspeech_ready(self, timeout=2):
        """AivisSpeechエンジンが応答するか（＝すでに起動しているか）を確かめる"""
        try:
            self._aivisspeech_request("/version", timeout=timeout)
            return True
        except Exception:
            return False

    def select_aivisspeech_exe(self):
        path = filedialog.askopenfilename(
            title="AivisSpeechの実行ファイル(AivisSpeech.exe)を選択",
            filetypes=[("実行ファイル", "*.exe"), ("すべてのファイル", "*.*")]
        )
        if not path:
            return
        self.db.save_setting("aivisspeech_exe_path", path)
        self.aivisspeech_path_label.configure(text=self._aivisspeech_path_display_text())
        self.append_log(f"✅ AivisSpeechの場所を設定しました: {os.path.basename(path)}")

    def _aivisspeech_path_display_text(self):
        path = self.get_aivisspeech_exe_path()
        return os.path.basename(path) if path else "未設定"

    def on_aivisspeech_autostart_toggle(self):
        enabled = self.aivisspeech_autostart_var.get()
        self.db.save_setting("aivisspeech_autostart", "1" if enabled else "0")
        self.append_log(f"⚙️ AivisSpeechの同時起動を {'ON' if enabled else 'OFF'} にしました。")
        if enabled and not self.get_aivisspeech_exe_path():
            messagebox.showinfo(
                "AivisSpeechの場所",
                "AivisSpeechの実行ファイルの場所を設定してください。\n"
                "「📂 場所を選択」から AivisSpeech.exe を指定します。"
            )

    def start_aivisspeech(self, silent=False):
        """
        AivisSpeechを起動する。すでに起動していれば何もしない。
        起動には時間がかかるため、待ち受けは必ずワーカースレッドで行う。
        """
        path = self.get_aivisspeech_exe_path()
        if not path or not os.path.exists(path):
            message = (
                "AivisSpeechの場所が設定されていません。「📂 場所を選択」から指定してください。"
                if not path else
                f"設定されたAivisSpeechが見つかりません: {path}"
            )
            self._set_aivisspeech_status(f"⚠️ {message}", "#d08a4a")
            self.append_log(f"⚠️ {message}")
            if not silent:
                messagebox.showwarning("AivisSpeech", message)
            return

        self._set_aivisspeech_status("AivisSpeechの状態を確認しています...", "gray70")

        def run():
            if self.is_aivisspeech_ready():
                self._post_to_ui(lambda: self._on_aivisspeech_ready(already_running=True))
                return

            try:
                self._aivisspeech_process = subprocess.Popen([path], cwd=os.path.dirname(path) or None)
            except Exception as e:
                message = f"起動に失敗しました: {e}"
                self._post_to_ui(lambda: self._on_aivisspeech_failed(message, silent))
                return

            self._post_to_ui(lambda: self._set_aivisspeech_status(
                "AivisSpeechを起動しています...（初回は時間がかかります）", "gray70"))

            deadline = time.time() + AIVISSPEECH_STARTUP_TIMEOUT_SECONDS
            while time.time() < deadline:
                if self.is_aivisspeech_ready():
                    self._post_to_ui(lambda: self._on_aivisspeech_ready(already_running=False))
                    return
                time.sleep(2)

            self._post_to_ui(lambda: self._on_aivisspeech_failed(
                f"{AIVISSPEECH_STARTUP_TIMEOUT_SECONDS}秒待っても応答がありませんでした。", silent))

        threading.Thread(target=run, daemon=True).start()

    def _on_aivisspeech_ready(self, already_running):
        if already_running:
            self._set_aivisspeech_status("✅ AivisSpeechは既に起動しています。", "#4a9e4a")
            self.append_log("✅ AivisSpeechは既に起動していました。")
        else:
            self._set_aivisspeech_status("✅ AivisSpeechの起動が完了しました。", "#4a9e4a")
            self.append_log("✅ AivisSpeechを起動しました。読み上げが使えます。")

    def _on_aivisspeech_failed(self, message, silent):
        self._set_aivisspeech_status(f"⚠️ {message}", "#d08a4a")
        self.append_log(f"⚠️ AivisSpeech: {message}")
        if not silent:
            messagebox.showwarning("AivisSpeech", message)

    def _set_aivisspeech_status(self, text, color="gray70"):
        self.aivisspeech_status_label.configure(text=text, text_color=color)

    # --- スマホ連携 ---
    def get_phone_bridge_pin(self):
        """暗証番号を返す。まだ無ければ作って保存する（毎回入力し直さずに済むように）。"""
        pin = (self.db.get_setting("phone_bridge_pin", "") or "").strip()
        if not pin.isdigit() or len(pin) != 6:
            pin = PhoneBridgeServer.generate_pin()
            self.db.save_setting("phone_bridge_pin", pin)
        return pin

    def get_phone_bridge_https(self):
        """HTTPSで配信する設定か（証明書を作る部品が無ければ常にFalse）"""
        if x509 is None:
            return False
        return self.db.get_setting("phone_bridge_https", "0") == "1"

    def on_phone_bridge_https_toggle(self):
        enabled = self.phone_bridge_https_var.get()
        self.db.save_setting("phone_bridge_https", "1" if enabled else "0")
        self.append_log(f"⚙️ スマホ連携のHTTPSを {'ON' if enabled else 'OFF'} にしました。")
        # 配信方式が変わるので、動いていれば開き直す
        if self.phone_bridge.is_running():
            self.phone_bridge.stop()
            success, err = self.phone_bridge.start(self.get_phone_bridge_pin(),
                                                   https=self.get_phone_bridge_https())
            if not success:
                self.phone_bridge_https_var.set(False)
                self.db.save_setting("phone_bridge_https", "0")
                self.phone_bridge.start(self.get_phone_bridge_pin(), https=False)
                messagebox.showwarning("HTTPSにできません", err)
                self.append_log(f"⚠️ HTTPSにできなかったため、通常の配信に戻しました: {err}")
        self._refresh_phone_bridge_info()

    def _refresh_phone_bridge_info(self):
        if self.phone_bridge.is_running():
            bridge = self.phone_bridge
            if bridge.use_https and bridge.cert_is_trusted:
                extra = "\n　　🔒 正規の証明書です（警告は出ません）。スマホのマイクが使えます。"
            elif bridge.use_https:
                extra = ("\n　　🔒 自分で作った証明書のため、初回だけスマホに警告が出ます。"
                         "\n　　　　「詳細」→「アクセスする」で進んでください。以降は出ません。")
            else:
                extra = ("\n　　ℹ️ 通常の配信です。スマホのマイクで話す機能を使うには、"
                         "\n　　　　上の「HTTPSで配信する」をONにしてください。")
            self.phone_bridge_info_label.configure(
                text=f"✅ 受け取り中です。スマホのブラウザで下のURLを開いてください。\n"
                     f"　　URL: {bridge.get_url()}\n"
                     f"　　暗証番号: {self.get_phone_bridge_pin()}{extra}",
                text_color="#4a9e4a"
            )
        else:
            self.phone_bridge_info_label.configure(
                text="停止中です。チェックを入れると受け取りを開始します。", text_color="gray70"
            )

    def on_phone_bridge_toggle(self):
        enabled = self.phone_bridge_var.get()
        if enabled:
            success, err = self.phone_bridge.start(self.get_phone_bridge_pin(), https=self.get_phone_bridge_https())
            if not success:
                self.phone_bridge_var.set(False)
                self.db.save_setting("phone_bridge_enabled", "0")
                self._refresh_phone_bridge_info()
                messagebox.showerror("開始できません", err)
                self.append_log(f"❌ スマホ連携を開始できませんでした: {err}")
                return
            self.append_log(f"📱 スマホ連携を開始しました（{self.phone_bridge.get_url()}）。")
        else:
            self.phone_bridge.stop()
            self.append_log("📱 スマホ連携を停止しました。")

        self.db.save_setting("phone_bridge_enabled", "1" if enabled else "0")
        self._refresh_phone_bridge_info()

    def regenerate_phone_bridge_pin(self):
        """暗証番号を作り直す。動作中なら、その場から新しい番号だけを受け付けるようにする。"""
        pin = PhoneBridgeServer.generate_pin()
        self.db.save_setting("phone_bridge_pin", pin)
        if self.phone_bridge.is_running():
            self.phone_bridge.pin = pin
        self._refresh_phone_bridge_info()
        self.append_log("🔢 スマホ連携の暗証番号を作り直しました。スマホ側で入れ直してください。")

    def copy_phone_bridge_url(self):
        url = self.phone_bridge.get_url()
        # Windowsのクリップボードは一度に1つのアプリしか掴めない。
        # 他のアプリが操作中だと一瞬失敗することがあるため、落とさず知らせる。
        try:
            self.clipboard_clear()
            self.clipboard_append(url)
        except tk.TclError:
            self.append_log(f"⚠️ クリップボードを使用できませんでした。URL: {url}")
            messagebox.showinfo("URL", f"コピーできませんでした。手で入力してください。\n\n{url}")
            return
        # 自動監視がこのURLを読み上げてしまわないようにしておく
        self._clipboard_last_text = url
        self.append_log(f"📋 スマホ連携のURLをコピーしました: {url}")

    def _on_phone_bridge_text(self, text):
        """
        スマホから文字が届いたときにサーバースレッドから呼ばれる。
        戻り値はそのままスマホ側の表示に使われる（Falseなら「混み合っています」）。
        """
        return self.request_speech(text, source="スマホ")

    def _phone_bridge_phrases(self):
        """
        スマホ画面に並べる定型文を返す。サーバースレッドから呼ばれるため、
        UIのリストではなくDBを直接読む（_on_main_thread参照）。
        """
        return [p["text"] for p in self.db.get_speech_phrases()]

    def _on_phone_bridge_save_phrase(self, text):
        """スマホから「⭐」で保存されたときにサーバースレッドから呼ばれる"""
        success, _err, _phrase_id = self.db.create_speech_phrase(text)
        if success:
            self._post_to_ui(self._refresh_speech_phrase_listbox)
            self._post_to_ui(lambda: self.append_log(f"⭐ スマホから定型文を保存しました:「{text}」"))
        return success

    def _on_phone_bridge_delete_phrase(self, text):
        """スマホから「×」で削除されたときにサーバースレッドから呼ばれる"""
        target = next(
            (p for p in self.db.get_speech_phrases() if p["text"] == text), None
        )
        if not target:
            return False
        success, _err = self.db.delete_speech_phrase(target["id"])
        if success:
            self._post_to_ui(self._refresh_speech_phrase_listbox)
            self._post_to_ui(lambda: self.append_log(f"🗑️ スマホから定型文を削除しました:「{text}」"))
        return success

    # --- スマホの「声の解析」ページ用 ---
    # ⚠️ どちらもサーバースレッドから呼ばれる。UIウィジェットには触らないこと。
    def _on_phone_bridge_analyze(self, text):
        """スマホから届いた文を解析して、アクセント構造を返す。失敗したら (None, 理由)"""
        try:
            result = self.analyze_accent(text)
        except Exception as e:
            engine, _ = self._split_voice_selector(self.get_speech_speaker_id())
            reason = (f"{TTS_ENGINES[engine]['label']}に解析させられませんでした"
                      f"（{str(e).splitlines()[0][:80]}）。起動しているか確認してください。")
            self._post_to_ui(lambda: self.append_log(f"⚠️ スマホの解析: {reason}"))
            return None, reason
        self._post_to_ui(lambda: self.append_log(f"🔍 スマホから解析しました:「{text}」→ {result['kana'] or '(読みなし)'}"))
        return result, ""

    def _on_phone_bridge_speak_query(self, query, label=""):
        """
        スマホで編集されたアクセントのまま喋らせる。

        request_speech は「文字から合成する」ので、ここは編集済みクエリからWAVを作ってから、
        合成済みの音として同じ待ち行列に入れる（ほかの読み上げと重ならず、「⏹ 止める」で止まる）。
        """
        selector = self.get_speech_speaker_id()
        try:
            wav_data = self.synthesize_from_query(query, selector)
        except Exception as e:
            engine, _ = self._split_voice_selector(selector)
            reason = (f"{TTS_ENGINES[engine]['label']}で合成できませんでした"
                      f"（{str(e).splitlines()[0][:80]}）。")
            self._post_to_ui(lambda: self.append_log(f"⚠️ スマホの解析: {reason}"))
            return False, reason

        # 待ち行列に入れるだけなので、鳴り終わるのを待たずにスマホへ返事できる
        if not self.speech_service.enqueue(SpeechJob(wav=wav_data, source="スマホの解析", voice=selector)):
            reason = "読み上げの待ち行列が一杯です。少し待ってからもう一度送ってください。"
            self._post_to_ui(lambda: self.append_log(f"⚠️ スマホの解析: {reason}"))
            return False, reason
        shown = label or "(編集したアクセント)"
        self._post_to_ui(lambda: self.append_log(f"🗣️ スマホの解析から読み上げました:「{shown}」"))
        return True, ""

    # --- GitHub連携 ---
    def _set_github_status(self, text, color="gray70"):
        self.github_status_label.configure(text=text, text_color=color)

    def save_github_repository(self):
        """入力されたリポジトリを検証して保存する。取得元が変わるので準備済みの更新は破棄する。"""
        owner, repo, err = parse_github_repository(self.github_repo_entry.get())
        if err:
            self._set_github_status(f"⚠️ {err}", "#d08a4a")
            messagebox.showwarning("入力エラー", err)
            return

        old_owner, old_repo = self.updater.get_repository()
        self.db.save_setting("github_owner", owner)
        self.db.save_setting("github_repo", repo)

        # 入力を正規化した形（URLで貼られた場合は owner/repo）に整えて表示し直す
        self.github_repo_entry.delete(0, tk.END)
        self.github_repo_entry.insert(0, f"{owner}/{repo}")

        if (owner, repo) != (old_owner, old_repo):
            # 別のリポジトリから落としたファイルを、切り替え後の配布元のものとして
            # 適用してしまわないよう、準備済みの更新は捨てる
            if self.updater.read_pending_update():
                self.append_log("🧹 取得元が変わったため、ダウンロード済みの更新ファイルを破棄しました。")
            self.updater.clear_pending_update()
            self._refresh_version_label()

        self.append_log(f"⚙️ アップデートの取得元を {owner}/{repo} に設定しました。")
        self._set_github_status(f"✅ {owner}/{repo} を保存しました。", "#4a9e4a")

    def reset_github_repository(self):
        """出荷時の既定リポジトリに戻す"""
        self.db.save_setting("github_owner", "")
        self.db.save_setting("github_repo", "")
        self.github_repo_entry.delete(0, tk.END)
        self.github_repo_entry.insert(0, f"{GITHUB_OWNER}/{GITHUB_REPO}")
        self.updater.clear_pending_update()
        self._refresh_version_label()
        self.append_log(f"⚙️ アップデートの取得元を既定 ({GITHUB_OWNER}/{GITHUB_REPO}) に戻しました。")
        self._set_github_status(f"✅ 既定の {GITHUB_OWNER}/{GITHUB_REPO} に戻しました。", "#4a9e4a")

    def test_github_connection(self):
        """
        入力中のリポジトリに実際に問い合わせて、更新の取得元として使えるかを確かめる。
        保存しなくても試せるようにしてあるので、打ち間違いをその場で発見できる。
        """
        owner, repo, err = parse_github_repository(self.github_repo_entry.get())
        if err:
            self._set_github_status(f"⚠️ {err}", "#d08a4a")
            return

        self.github_test_btn.configure(state="disabled", text="確認中...")
        self._set_github_status(f"{owner}/{repo} に接続しています...", "gray70")

        def run():
            release = self.updater.fetch_latest_release(owner=owner, repo=repo)
            self.after(0, lambda: self._on_github_test_done(owner, repo, release))

        threading.Thread(target=run, daemon=True).start()

    def _on_github_test_done(self, owner, repo, release):
        self.github_test_btn.configure(state="normal", text="🔗 接続テスト")

        if release is None:
            self._set_github_status(
                f"❌ {owner}/{repo} からリリース情報を取得できませんでした。\n"
                "リポジトリ名の誤り、private設定、ネットワーク未接続などが考えられます（詳細はログ）。",
                "#c05a5a"
            )
            return

        tag = release.get("tag_name", "") or "(タグ名なし)"
        # 接続できただけでは不十分。zipアセットが無いリリースは、更新の段階になって
        # 初めて「zipが見つかりません」で失敗するため、ここで一緒に確かめておく。
        asset = self.updater.find_zip_asset(release)
        if not asset:
            self._set_github_status(
                f"⚠️ {owner}/{repo} に接続できました（最新: {tag}）。\n"
                "ただしリリースにzipファイルが無いため、このままでは更新を適用できません。",
                "#d08a4a"
            )
            return

        self._set_github_status(
            f"✅ {owner}/{repo} に接続できました。\n"
            f"最新リリース: {tag} / 配布ファイル: {asset.get('name', '')}",
            "#4a9e4a"
        )

    # --- ダイアログの自動OK ---
    def build_auto_ok_section(self, parent):
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", padx=20, pady=(10, 0))

        ctk.CTkLabel(
            section, text="✅ ダイアログの自動OK",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 3))

        ctk.CTkLabel(
            section,
            text="「当選者」のように、目印の文言を含むダイアログが出たらOKを自動で押します。\n"
                 "⚠️ 目印が画面にあるときだけ押します。目印なしで「OK」を押すことはありません\n"
                 "　（購入確認や規約同意など、押してはいけないダイアログを避けるため）。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 8))

        self.auto_ok_var = ctk.BooleanVar(
            value=self.db.get_setting("auto_ok_enabled", "0") == "1"
        )
        ctk.CTkCheckBox(
            section, text="目印を含むダイアログのOKを自動で押す",
            variable=self.auto_ok_var,
            command=self.on_auto_ok_toggle
        ).pack(anchor="w", padx=12, pady=(0, 8))

        kw_frame = ctk.CTkFrame(section, fg_color="transparent")
        kw_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(kw_frame, text="目印の文言:").pack(side="left", padx=(0, 8))
        self.auto_ok_keywords_entry = ctk.CTkEntry(kw_frame, width=280)
        self.auto_ok_keywords_entry.insert(
            0, self.db.get_setting("auto_ok_keywords", DEFAULT_AUTO_OK_KEYWORDS) or DEFAULT_AUTO_OK_KEYWORDS
        )
        self.auto_ok_keywords_entry.pack(side="left", padx=(0, 5))
        self.auto_ok_keywords_entry.bind("<Button-3>", self._show_entry_context_menu)
        self.auto_ok_keywords_entry.bind("<Return>", lambda e: self.save_auto_ok_keywords())
        ctk.CTkButton(kw_frame, text="💾 保存", width=70,
                      command=self.save_auto_ok_keywords).pack(side="left", padx=(0, 5))
        ctk.CTkButton(kw_frame, text="↩️ 既定に戻す", width=110,
                      fg_color="#555555", hover_color="#3a3a3a",
                      command=self.reset_auto_ok_keywords).pack(side="left")

        ctk.CTkLabel(
            section,
            text="カンマ区切りで複数指定できます（例: 当選者,選ばれました）。\n"
                 f"押す対象のボタン: {' / '.join(AUTO_OK_BUTTON_LABELS[:5])} など",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 10))

    def on_auto_ok_toggle(self):
        enabled = self.auto_ok_var.get()
        self.db.save_setting("auto_ok_enabled", "1" if enabled else "0")
        self.append_log(f"⚙️ ダイアログの自動OKを {'ON' if enabled else 'OFF'} にしました。")
        if enabled:
            words = self.db.get_setting("auto_ok_keywords", DEFAULT_AUTO_OK_KEYWORDS)
            self.append_log(f"　 目印:「{words}」を含むダイアログだけが対象です。")

    def save_auto_ok_keywords(self):
        text = self.auto_ok_keywords_entry.get().strip()
        words = [w.strip() for w in text.split(",") if w.strip()]
        if not words:
            messagebox.showwarning(
                "入力エラー",
                "目印の文言を1つ以上入れてください。\n"
                "空にすると、どのダイアログを押してよいか判断できません。"
            )
            return
        cleaned = ",".join(words)
        self.db.save_setting("auto_ok_keywords", cleaned)
        self.auto_ok_keywords_entry.delete(0, tk.END)
        self.auto_ok_keywords_entry.insert(0, cleaned)
        self.append_log(f"⚙️ 自動OKの目印を「{cleaned}」に設定しました。")

    def reset_auto_ok_keywords(self):
        self.db.save_setting("auto_ok_keywords", DEFAULT_AUTO_OK_KEYWORDS)
        self.auto_ok_keywords_entry.delete(0, tk.END)
        self.auto_ok_keywords_entry.insert(0, DEFAULT_AUTO_OK_KEYWORDS)
        self.append_log(f"⚙️ 自動OKの目印を既定「{DEFAULT_AUTO_OK_KEYWORDS}」に戻しました。")

    # --- GRAVITYのタスク・ルーレット ---
    def build_daily_task_section(self, parent):
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", padx=20, pady=(10, 0))

        ctk.CTkLabel(
            section, text="📋 GRAVITYのタスク・ルーレット",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 3))

        ctk.CTkLabel(
            section,
            text="メインタブの「📋 タスクをこなす」で、デイリータスクのうち次の5つをこなします:\n"
                 "　投稿する / ユーザーの投稿にコメントする / ユーザーにメッセージを送る /\n"
                 "　新規ユーザーを1人フォローする（フォローしたらすぐ外します）/\n"
                 "　心のこもった「いいね」をする（「チャレンジ」の一覧でハートを押します。いいね済みの投稿は元に戻します）\n"
                 "広告・Xへのシェアは、ボットではこなさず、ご自身の番としてお知らせします。\n"
                 "タスクの報酬は受け取りません（そのまま受け取るか、広告を見て2倍にするかは、ご自身で選んでください）。\n"
                 "「🎡 ルーレットを回す」は、無料の1回（今日の初回チャンス）だけを回します。\n"
                 "⚠️ ポイントで回す・広告で回すボタン、ギフト、広告の画面には、ボットは触りません。\n"
                 "⚠️ 知らない画面が出たら、何も押さずに止めてお知らせします。\n"
                 "　 自動返信の監視中は実行できません（同じ画面を操作して混ざるため）。\n"
                 "音声ルームの画面から始めたときは、退出せずに「小さくする」を押してから始めます。\n"
                 "　 終わってもルームには戻りません（画面の右の丸を押すと戻れます）。\n"
                 "MuMuの「アプリ複製」でGRAVITYを複数開いているときは、開いているものを順にこなします。\n"
                 "　 閉じているアカウントは起動しません。こなしたいアカウントのGRAVITYを開いてから押してください。\n"
                 "　 今日の分が済んだアカウントは覚えておき、0時のリセットまでは触らずに飛ばします。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 8))

        forget_frame = ctk.CTkFrame(section, fg_color="transparent")
        forget_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 8))
        self.daily_task_forget_btn = ctk.CTkButton(
            forget_frame, text="🔄 今日の「済み」の記録を消す", width=200,
            fg_color="#555555", hover_color="#3a3a3a", command=self.forget_daily_task_today)
        self.daily_task_forget_btn.pack(side="left", padx=(0, 8))
        ctk.CTkLabel(forget_frame, text="済みとして飛ばしたアカウントを、こなし直させたいときに",
                     text_color="gray70").pack(side="left")

        name_frame = ctk.CTkFrame(section, fg_color="transparent")
        name_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(name_frame, text="送り先の名前:", width=110, anchor="w").pack(side="left", padx=(0, 8))
        self.daily_task_friend_entry = ctk.CTkEntry(name_frame, width=260)
        self.daily_task_friend_entry.insert(0, self.db.get_setting("daily_task_friend_name", "") or "")
        self.daily_task_friend_entry.pack(side="left", padx=(0, 5))
        self.daily_task_friend_entry.bind("<Button-3>", self._show_entry_context_menu)
        self.daily_task_friend_entry.bind("<Return>", lambda e: self.save_daily_task_friend())
        ctk.CTkButton(name_frame, text="💾 保存", width=70,
                      command=self.save_daily_task_friend).pack(side="left")

        ctk.CTkLabel(
            section,
            text="メッセージとコメントを送る相手です（あらかじめ了解をとった人にしてください）。\n"
                 "マイページの「友達」の一覧から探し、コメントはその人のピン留めでない一番新しい投稿に付けます。\n"
                 "一覧では長い名前が「..」で切れて出るため、名前の先頭が一致する人を選びます。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 8))

        text_frame = ctk.CTkFrame(section, fg_color="transparent")
        text_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(text_frame, text="文面:", width=110, anchor="w").pack(side="left", padx=(0, 8))
        self.daily_task_text_entry = ctk.CTkEntry(text_frame, width=260)
        self.daily_task_text_entry.insert(
            0, self.db.get_setting("daily_task_text", DEFAULT_DAILY_TASK_TEXT) or DEFAULT_DAILY_TASK_TEXT)
        self.daily_task_text_entry.pack(side="left", padx=(0, 5))
        self.daily_task_text_entry.bind("<Button-3>", self._show_entry_context_menu)
        self.daily_task_text_entry.bind("<Return>", lambda e: self.save_daily_task_text())
        ctk.CTkButton(text_frame, text="💾 保存", width=70,
                      command=self.save_daily_task_text).pack(side="left")

        ctk.CTkLabel(
            section, text="投稿・コメント・メッセージの3つとも、この文を使います。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 8))

        self.daily_task_notify_var = ctk.BooleanVar(
            value=self.db.get_setting("daily_task_notify_sound", "1") == "1"
        )
        ctk.CTkCheckBox(
            section, text="止まったとき・ご自身の番のときに音で知らせる（タイマータブのアラーム音を使います）",
            variable=self.daily_task_notify_var,
            command=self.on_daily_task_notify_toggle
        ).pack(anchor="w", padx=12, pady=(0, 12))

    def forget_daily_task_today(self):
        if self.task_worker.is_running or self.task_worker.is_alive():
            self.append_log("⚠️ タスク・ルーレットの実行中は、記録を消せません。終わってからもう一度押してください。")
            return
        self.task_worker.forget_today()
        self.append_log("⚙️ 今日の「済み」の記録を消しました。次に押すと、開いているアカウントをすべてこなし直します。")

    def save_daily_task_friend(self):
        name = self.daily_task_friend_entry.get().strip()
        self.db.save_setting("daily_task_friend_name", name)
        if name:
            self.append_log(f"⚙️ タスクの送り先を「{name}」に設定しました。")
        else:
            self.append_log("⚙️ タスクの送り先を空にしました。メッセージとコメントは飛ばします。")

    def save_daily_task_text(self):
        text = self.daily_task_text_entry.get().strip()
        if not text:
            messagebox.showwarning("入力エラー", "文面を入れてください。\n空のままでは投稿・コメント・メッセージを送れません。")
            return
        self.db.save_setting("daily_task_text", text)
        self.append_log(f"⚙️ タスクの文面を「{text}」に設定しました。")

    def on_daily_task_notify_toggle(self):
        enabled = self.daily_task_notify_var.get()
        self.db.save_setting("daily_task_notify_sound", "1" if enabled else "0")
        self.append_log(f"⚙️ タスクのお知らせの音を {'ON' if enabled else 'OFF'} にしました。")

    # --- AI API（設計書/05「3. AI API キーの入力と保存」。段階1） ---
    # 本人の要望（2026-10-15）「AI API という値を入力して保存するための箱と、保存する機能と、そのボタン」。
    # ⚠️ キーは画面・ログに一切出さない。状態の表示にもキーの一部（末尾など）を出さない
    AI_API_KEY_MASK = "●"

    def build_ai_api_section(self, parent):
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", padx=20, pady=(10, 0))

        ctk.CTkLabel(section, text="🤖 AI API", font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=12, pady=(10, 3))
        ctk.CTkLabel(
            section,
            text="AIの機能で使うAPIキーを保存します。\n"
                 "キーは、このPCのWindowsユーザーだけが読み出せる形で暗号化して保存します。画面やログには表示しません。\n"
                 "提供元はまだ決まっていないので、今は「未定」として保存しておけます（接続確認は提供元が決まってから）。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 8))

        provider_frame = ctk.CTkFrame(section, fg_color="transparent")
        provider_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(provider_frame, text="提供元:", width=70, anchor="w").pack(side="left", padx=(0, 8))
        saved_provider = provider_by_id(self.db.get_setting("ai_api_provider", DEFAULT_PROVIDER_ID) or DEFAULT_PROVIDER_ID)
        self.ai_provider_var = ctk.StringVar(value=saved_provider.label)
        self.ai_provider_menu = ctk.CTkOptionMenu(
            provider_frame, variable=self.ai_provider_var, values=[p.label for p in PROVIDERS.values()],
            command=self.on_ai_provider_selected, width=260)
        self.ai_provider_menu.pack(side="left")

        key_frame = ctk.CTkFrame(section, fg_color="transparent")
        key_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(key_frame, text="APIキー:", width=70, anchor="w").pack(side="left", padx=(0, 8))
        self.ai_api_key_entry = ctk.CTkEntry(key_frame, width=300, show=self.AI_API_KEY_MASK)
        self.ai_api_key_entry.pack(side="left", padx=(0, 5))
        self.ai_api_key_entry.bind("<Button-3>", self._show_entry_context_menu)
        self.ai_api_key_entry.bind("<Return>", lambda e: self.save_ai_api_key())

        # 押している間だけ見せる（離したら隠す。押しっぱなしで画面に出たままにならないように）
        self.ai_api_reveal_btn = ctk.CTkButton(key_frame, text="👁", width=36,
                                               fg_color="#555555", hover_color="#3a3a3a")
        self.ai_api_reveal_btn.pack(side="left", padx=(0, 5))
        self.ai_api_reveal_btn.bind("<ButtonPress-1>", lambda e: self._set_ai_key_reveal(True))
        self.ai_api_reveal_btn.bind("<ButtonRelease-1>", lambda e: self._set_ai_key_reveal(False))
        self.ai_api_reveal_btn.bind("<Leave>", lambda e: self._set_ai_key_reveal(False))

        ctk.CTkButton(key_frame, text="💾 保存", width=70,
                      command=self.save_ai_api_key).pack(side="left", padx=(0, 5))
        ctk.CTkButton(key_frame, text="🗑 削除", width=70, fg_color="red", hover_color="darkred",
                      command=self.delete_ai_api_key).pack(side="left", padx=(0, 5))
        self.ai_api_test_btn = ctk.CTkButton(key_frame, text="🔌 接続確認", width=100,
                                             fg_color="#555555", hover_color="#3a3a3a",
                                             command=self.test_ai_api_connection)
        self.ai_api_test_btn.pack(side="left")

        self.ai_api_status_label = ctk.CTkLabel(section, text="", justify="left", text_color="gray70")
        self.ai_api_status_label.pack(anchor="w", padx=12, pady=(0, 12))
        self._refresh_ai_api_status()

    def _selected_ai_provider(self):
        return provider_by_label(self.ai_provider_var.get())

    def _set_ai_key_reveal(self, reveal):
        self.ai_api_key_entry.configure(show="" if reveal else self.AI_API_KEY_MASK)

    def _refresh_ai_api_status(self, note="", ok=None):
        """保存の状態と、接続確認ができるかを表示する。⚠️ キーの一部も表示しない"""
        info = self._selected_ai_provider()
        state = self.api_keys.status(info.provider_id, info.env_var)
        if state == STATUS_SAVED:
            text, color = "保存済み（暗号化してこのPCに保存）", "#4a9e4a"
        elif state == STATUS_ENV:
            text, color = f"環境変数 {info.env_var} のキーを使います（保存はしていません）", "#4a9e4a"
        elif state == STATUS_UNREADABLE:
            text, color = "保存されていますが、このPCのユーザーでは読み出せません。入れ直してください。", "#d08a4a"
        else:
            text, color = "未保存", "gray70"
        if info.note:
            text += f"\n※ {info.note}"
        if note:
            text += f"\n{note}"
            color = "#4a9e4a" if ok else "#d08a4a"
        self.ai_api_status_label.configure(text=f"状態: {text}", text_color=color)
        # 接続確認は、提供元のアダプターがあるときだけ押せる
        self.ai_api_test_btn.configure(state="normal" if info.factory else "disabled")

    def on_ai_provider_selected(self, label):
        info = self._selected_ai_provider()
        self.db.save_setting("ai_api_provider", info.provider_id)
        if getattr(self, "agent_provider_label", None) is not None:
            self._refresh_agent_provider_label()
        # 別の提供元のキーを打ちかけのまま、こちらへ保存しないよう欄を空にする
        self.ai_api_key_entry.delete(0, "end")
        self._set_ai_key_reveal(False)
        self._refresh_ai_api_status()

    def save_ai_api_key(self):
        info = self._selected_ai_provider()
        key, problem = validate_api_key(self.ai_api_key_entry.get())
        if key is None:
            messagebox.showwarning("APIキー", problem)
            return
        try:
            self.api_keys.save(info.provider_id, key)
        except (SecretStoreError, ValueError) as e:
            messagebox.showerror("APIキー", f"保存できませんでした。\n\n{e}")
            return
        finally:
            key = None
        self.ai_api_key_entry.delete(0, "end")
        self._set_ai_key_reveal(False)
        self._refresh_ai_api_status()
        self.append_log(f"🔐 AI API（{info.label}）のキーを暗号化して保存しました。")

    def delete_ai_api_key(self):
        info = self._selected_ai_provider()
        if self.api_keys.status(info.provider_id) not in (STATUS_SAVED, STATUS_UNREADABLE):
            messagebox.showinfo("APIキーの削除", f"{info.label}には、保存されているキーがありません。")
            return
        if not messagebox.askyesno("APIキーの削除", f"{info.label}の保存済みのAPIキーを削除しますか？"):
            return
        self.api_keys.delete(info.provider_id)
        self._refresh_ai_api_status()
        self.append_log(f"🗑️ AI API（{info.label}）の保存済みのキーを削除しました。")

    def test_ai_api_connection(self):
        """入力欄にキーがあればそれで、無ければ保存済み（または環境変数）のキーで、接続を確かめる"""
        info = self._selected_ai_provider()
        if info.factory is None:
            messagebox.showinfo("接続確認", info.note)
            return
        typed = self.ai_api_key_entry.get().strip()
        if typed:
            key, problem = validate_api_key(typed)
            if key is None:
                messagebox.showwarning("APIキー", problem)
                return
        else:
            key = self.api_keys.load(info.provider_id, info.env_var)
        if not key:
            messagebox.showinfo("接続確認", "APIキーを入力するか、保存してから押してください。")
            return

        self.ai_api_test_btn.configure(state="disabled")
        self.ai_api_status_label.configure(text="状態: 接続を確認しています...", text_color="gray70")

        def run(api_key=key):
            try:
                result = info.factory(api_key).ping(timeout_seconds=10.0)
            except Exception:
                write_error_log(f"AI APIの接続確認でエラー:\n{traceback.format_exc()}")
                result = PingResult(ok=False, kind="unknown")
            self._post_to_ui(lambda: self._on_ai_api_test_done(info, result))

        threading.Thread(target=run, daemon=True).start()

    def _on_ai_api_test_done(self, info, result):
        self._refresh_ai_api_status(note=f"接続確認: {result.message}", ok=result.ok)
        self.append_log(f"{'✅' if result.ok else '⚠️'} AI API（{info.label}）の接続確認: {result.message}")

    # --- ウェブ検索・ニュース（Tavily。2026-10-23 本人「代わりに調べて…チャットで返して」→「Tavilyで作る」） ---
    # キーは AI API と同じく DPAPI で暗号化して settings へ（ai_api_key.tavily）。⚠️ 画面・ログにキーを出さない
    def build_search_api_section(self, parent):
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", padx=20, pady=(10, 0))
        ctk.CTkLabel(section, text="🔎 ウェブ検索・ニュース（Tavily）", font=ctk.CTkFont(weight="bold")).pack(
            anchor="w", padx=12, pady=(10, 3))
        ctk.CTkLabel(
            section,
            text="キーを保存すると、AIタブの「頼まれたら調べる」で、ウェブ検索とニュース（ここ1週間）も使います。\n"
                 "キーは https://app.tavily.com で作れます（無料で毎月1,000回・カード不要）。"
                 "調べる言葉は Tavily（アメリカの会社）に送られます。\n"
                 "キーは AI API と同じく暗号化して保存し、画面やログには表示しません。ウェブ検索は1日30回までにしています。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 8))
        key_frame = ctk.CTkFrame(section, fg_color="transparent")
        key_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(key_frame, text="APIキー:", width=70, anchor="w").pack(side="left", padx=(0, 8))
        self.search_api_key_entry = ctk.CTkEntry(key_frame, width=300, show=self.AI_API_KEY_MASK)
        self.search_api_key_entry.pack(side="left", padx=(0, 5))
        self.search_api_key_entry.bind("<Button-3>", self._show_entry_context_menu)
        self.search_api_key_entry.bind("<Return>", lambda e: self.save_search_api_key())
        ctk.CTkButton(key_frame, text="💾 保存", width=70,
                      command=self.save_search_api_key).pack(side="left", padx=(0, 5))
        ctk.CTkButton(key_frame, text="🗑 削除", width=70, fg_color="red", hover_color="darkred",
                      command=self.delete_search_api_key).pack(side="left", padx=(0, 5))
        self.search_api_test_btn = ctk.CTkButton(key_frame, text="🔌 接続確認", width=100,
                                                 fg_color="#555555", hover_color="#3a3a3a",
                                                 command=self.test_search_api_connection)
        self.search_api_test_btn.pack(side="left")
        self.search_api_status_label = ctk.CTkLabel(section, text="", justify="left", text_color="gray70")
        self.search_api_status_label.pack(anchor="w", padx=12, pady=(0, 12))
        self._refresh_search_api_status()

    def _refresh_search_api_status(self, note="", ok=None):
        """保存の状態を表示する。⚠️ キーの一部も表示しない"""
        state = self.api_keys.status(SEARCH_KEY_ID, SEARCH_KEY_ENV)
        if state == STATUS_SAVED:
            text, color = "保存済み（暗号化してこのPCに保存）", "#4a9e4a"
        elif state == STATUS_ENV:
            text, color = f"環境変数 {SEARCH_KEY_ENV} のキーを使います（保存はしていません）", "#4a9e4a"
        elif state == STATUS_UNREADABLE:
            text, color = "保存されていますが、このPCのユーザーでは読み出せません。入れ直してください。", "#d08a4a"
        else:
            text, color = "未保存（ウェブ検索・ニュースは使いません）", "gray70"
        if note:
            text += f"\n{note}"
            color = "#4a9e4a" if ok else "#d08a4a"
        self.search_api_status_label.configure(text=f"状態: {text}", text_color=color)

    def save_search_api_key(self):
        key, problem = validate_api_key(self.search_api_key_entry.get())
        if key is None:
            messagebox.showwarning("ウェブ検索のキー", problem)
            return
        try:
            self.api_keys.save(SEARCH_KEY_ID, key)
        except (SecretStoreError, ValueError) as e:
            messagebox.showerror("ウェブ検索のキー", f"保存できませんでした。\n\n{e}")
            return
        finally:
            key = None
        self.search_api_key_entry.delete(0, "end")
        self._refresh_search_api_status()
        self.append_log("🔐 ウェブ検索（Tavily）のキーを暗号化して保存しました。")

    def delete_search_api_key(self):
        if self.api_keys.status(SEARCH_KEY_ID) not in (STATUS_SAVED, STATUS_UNREADABLE):
            messagebox.showinfo("ウェブ検索のキーの削除", "保存されているキーがありません。")
            return
        if not messagebox.askyesno("ウェブ検索のキーの削除", "保存済みのウェブ検索（Tavily）のキーを削除しますか？"):
            return
        self.api_keys.delete(SEARCH_KEY_ID)
        self._refresh_search_api_status()
        self.append_log("🗑️ ウェブ検索（Tavily）の保存済みのキーを削除しました。")

    def test_search_api_connection(self):
        """保存済みのキーで1回だけ検索して確かめる（無料の回数を1回使う）"""
        if not self._search_api_key():
            messagebox.showinfo("接続確認", "キーを保存してから押してください。")
            return
        self.search_api_test_btn.configure(state="disabled")
        self.search_api_status_label.configure(text="状態: 接続を確認しています...", text_color="gray70")

        def run():
            try:
                result = self._make_lookup().run(TOOL_WEB, "Tavily")
                note, ok = ("接続確認: つながりました" if result.ok else f"接続確認: {result.note}"), result.ok
            except Exception:
                write_error_log(f"ウェブ検索の接続確認でエラー:\n{traceback.format_exc()}")
                note, ok = "接続確認: 想定外のエラー（error_log.txt）", False

            def done():
                self.search_api_test_btn.configure(state="normal")
                self._refresh_search_api_status(note=note, ok=ok)
                self.append_log(f"{'✅' if ok else '⚠️'} ウェブ検索（Tavily）の{note}")
            self._post_to_ui(done)

        threading.Thread(target=run, daemon=True).start()

    # --- エミュレータ(MuMu) ---
    def build_emulator_section(self, parent):
        """MuMuの場所・対象アプリ・自動起動の設定エリア"""
        section = ctk.CTkFrame(parent)
        section.pack(fill="x", padx=20, pady=(20, 0))

        ctk.CTkLabel(
            section, text="📱 エミュレータ(MuMu)",
            font=ctk.CTkFont(weight="bold")
        ).pack(anchor="w", padx=12, pady=(10, 3))

        ctk.CTkLabel(
            section,
            text="MuMu本体と、監視したいアプリの起動をこのツールから行えます。\n"
                 "接続先(adbのポート)もMuMuに直接問い合わせるため、手で設定する必要はありません。",
            justify="left", text_color="gray70"
        ).pack(anchor="w", padx=12, pady=(0, 8))

        # MuMuManager.exe の場所
        path_frame = ctk.CTkFrame(section, fg_color="transparent")
        path_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(path_frame, text="MuMuの場所:").pack(side="left", padx=(0, 8))
        self.mumu_path_label = ctk.CTkLabel(path_frame, text="", text_color="gray70", anchor="w")
        self.mumu_path_label.pack(side="left", padx=(0, 8))
        ctk.CTkButton(path_frame, text="📂 参照", width=80,
                      command=self.select_mumu_manager).pack(side="left", padx=(0, 5))

        # 対象アプリ
        app_frame = ctk.CTkFrame(section, fg_color="transparent")
        app_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkLabel(app_frame, text="監視するアプリ:").pack(side="left", padx=(0, 8))
        self.mumu_app_var = ctk.StringVar(value="")
        self.mumu_app_menu = ctk.CTkOptionMenu(
            app_frame, variable=self.mumu_app_var, values=[""],
            command=self.on_mumu_app_selected, width=240
        )
        self.mumu_app_menu.pack(side="left", padx=(0, 5))
        ctk.CTkButton(app_frame, text="🔄 一覧を取得", width=120,
                      command=self.refresh_mumu_apps).pack(side="left", padx=5)

        self.mumu_auto_launch_var = ctk.BooleanVar(
            value=self.db.get_setting("mumu_auto_launch", "0") == "1"
        )
        ctk.CTkCheckBox(
            section, text="監視を開始するとき、MuMuと上のアプリを自動で起動する",
            variable=self.mumu_auto_launch_var,
            command=self.on_mumu_auto_launch_toggle
        ).pack(anchor="w", padx=12, pady=(0, 6))

        btn_frame = ctk.CTkFrame(section, fg_color="transparent")
        btn_frame.pack(anchor="w", fill="x", padx=12, pady=(0, 6))
        ctk.CTkButton(btn_frame, text="▶ 今すぐ起動", width=120,
                      fg_color="green", hover_color="darkgreen",
                      command=self.launch_mumu_now).pack(side="left", padx=(0, 5))
        ctk.CTkButton(btn_frame, text="🔌 接続を確認", width=120,
                      fg_color="#555555", hover_color="#3a3a3a",
                      command=self.check_mumu_connection).pack(side="left", padx=5)

        self.mumu_status_label = ctk.CTkLabel(section, text="", justify="left", text_color="gray70")
        self.mumu_status_label.pack(anchor="w", padx=12, pady=(0, 10))

        self._mumu_apps = {}
        self._refresh_mumu_path_label()
        self._restore_saved_mumu_app()

    def _set_mumu_status(self, text, color="gray70"):
        self.mumu_status_label.configure(text=text, text_color=color)

    def _refresh_mumu_path_label(self):
        path = self.worker.mumu.resolve_manager_path()
        if path:
            saved = self.db.get_setting("mumu_manager_path", "") or ""
            suffix = "" if saved else "（自動検出）"
            self.mumu_path_label.configure(text=os.path.basename(path) + suffix, text_color="gray70")
        else:
            self.mumu_path_label.configure(text="見つかりません", text_color="#d08a4a")

    def _restore_saved_mumu_app(self):
        """保存済みのパッケージを、一覧を取らずに表示だけ戻す"""
        package = self.db.get_setting("mumu_target_package", "") or ""
        name = self.db.get_setting("mumu_target_name", "") or package
        if package:
            label = f"{name} ({package})"
            self.mumu_app_menu.configure(values=[label])
            self.mumu_app_var.set(label)
            self._mumu_apps = {label: package}

    def select_mumu_manager(self):
        path = filedialog.askopenfilename(
            title="MuMuManager.exe を選択",
            filetypes=[("MuMuManager", "MuMuManager.exe"), ("実行ファイル", "*.exe")]
        )
        if not path:
            return
        self.db.save_setting("mumu_manager_path", path)
        self.worker.mumu.manager_path = path
        # 別のMuMuを指定したなら、番号は覚え直す
        self.worker.mumu.forget_index_cache()
        self._refresh_mumu_path_label()
        self.append_log(f"✅ MuMuの場所を設定しました: {path}")

    def refresh_mumu_apps(self):
        """MuMuにインストール済みのアプリ一覧を取得してプルダウンに入れる"""
        if not self.worker.mumu.is_available():
            self._set_mumu_status("⚠️ MuMuManager.exeが見つかりません。「📂 参照」で指定してください。", "#d08a4a")
            return
        self._set_mumu_status("アプリ一覧を取得しています...", "gray70")

        def run():
            active, apps = self.worker.mumu.list_apps(
                self.db.get_setting("mumu_instance_index", "") or None
            )
            self._post_to_ui(lambda: self._on_mumu_apps(active, apps))

        threading.Thread(target=run, daemon=True).start()

    def _on_mumu_apps(self, active, apps):
        if not apps:
            self._set_mumu_status("⚠️ アプリ一覧を取得できませんでした。MuMuが起動しているか確認してください。", "#d08a4a")
            return
        # 自動化の補助として入っているATX自身は監視対象になりえないので除く
        apps = {pkg: name for pkg, name in apps.items() if not pkg.startswith(UIAUTOMATOR_IME_PACKAGE)}
        self._mumu_apps = {f"{name} ({pkg})": pkg for pkg, name in sorted(apps.items(), key=lambda kv: kv[1])}
        labels = list(self._mumu_apps.keys())
        self.mumu_app_menu.configure(values=labels)

        saved = self.db.get_setting("mumu_target_package", "") or ""
        prefer = saved or active
        chosen = next((lb for lb, pkg in self._mumu_apps.items() if pkg == prefer), labels[0])
        self.mumu_app_var.set(chosen)
        self.on_mumu_app_selected(chosen)

        note = f"（現在起動中: {active}）" if active else ""
        self._set_mumu_status(f"✅ アプリ{len(labels)}件を読み込みました。{note}", "#4a9e4a")

    def on_mumu_app_selected(self, label):
        package = self._mumu_apps.get(label, "")
        if not package:
            return
        self.db.save_setting("mumu_target_package", package)
        self.db.save_setting("mumu_target_name", label.rsplit(" (", 1)[0])
        self.append_log(f"⚙️ 監視するアプリを「{label}」に設定しました。")

    def on_mumu_auto_launch_toggle(self):
        enabled = self.mumu_auto_launch_var.get()
        self.db.save_setting("mumu_auto_launch", "1" if enabled else "0")
        self.append_log(f"⚙️ MuMuの自動起動を {'ON' if enabled else 'OFF'} にしました。")
        if enabled and not (self.db.get_setting("mumu_target_package", "") or ""):
            self._set_mumu_status("ℹ️ 「🔄 一覧を取得」で監視するアプリを選んでおいてください。", "gray70")

    def launch_mumu_now(self):
        """設定タブの「▶ 今すぐ起動」。MuMuと対象アプリを起動する。"""
        if not self.worker.mumu.is_available():
            self._set_mumu_status("⚠️ MuMuManager.exeが見つかりません。「📂 参照」で指定してください。", "#d08a4a")
            return
        package = self.db.get_setting("mumu_target_package", "") or ""
        self._set_mumu_status("MuMuを起動しています...（初回は時間がかかります）", "gray70")

        def run():
            success, message = self.worker.mumu.launch(
                index=self.db.get_setting("mumu_instance_index", "") or None,
                package=package,
            )
            self._post_to_ui(lambda: self._set_mumu_status(
                ("✅ " if success else "⚠️ ") + message, "#4a9e4a" if success else "#d08a4a"))
            self._post_to_ui(lambda: self.append_log(("✅ MuMu: " if success else "⚠️ MuMu: ") + message))

        threading.Thread(target=run, daemon=True).start()

    def check_mumu_connection(self):
        """MuMuに問い合わせて、接続先と起動状態を確認する"""
        if not self.worker.mumu.is_available():
            self._set_mumu_status("⚠️ MuMuManager.exeが見つかりません。「📂 参照」で指定してください。", "#d08a4a")
            return
        self._set_mumu_status("MuMuの状態を確認しています...", "gray70")

        def run():
            # 番号は決め打ちしない。保存値が無ければ resolve_index が自動検出する
            index = self.db.get_setting("mumu_instance_index", "") or None
            instances = self.worker.mumu.list_instances()
            if not instances:
                self._post_to_ui(lambda: self._set_mumu_status(
                    "⚠️ MuMuのインスタンスが見つかりません。"
                    "MuMuを一度手動で起動して、端末が作成されているか確認してください。", "#d08a4a"))
                return
            resolved = self.worker.mumu.resolve_index(index)
            info = self.worker.mumu.get_info(resolved)
            ready = self.worker.mumu.is_android_ready(info)
            address = self.worker.mumu.get_adb_address(info)
            found = "／".join(f"{k}:{v.get('name', '')}" for k, v in instances.items())
            if ready and address:
                text = f"✅ 起動中です（インスタンス {resolved}）。接続先: {address}"
                color = "#4a9e4a"
            elif info:
                text = (f"⚠️ インスタンス {resolved} は検出できましたが、まだ起動しきっていません"
                        f"（{info.get('player_state') or 'Android未起動'}）。\n"
                        f"　　「▶ 今すぐ起動」を押すか、MuMuを起動してください。")
                color = "#d08a4a"
            else:
                text = (f"⚠️ MuMuの状態を取得できませんでした。\n"
                        f"　　見つかったインスタンス: {found}")
                color = "#d08a4a"
            self._post_to_ui(lambda: self._set_mumu_status(text, color))

        threading.Thread(target=run, daemon=True).start()

    def on_auto_update_toggle(self):
        enabled = self.auto_update_enabled_var.get()
        self.db.save_setting("auto_update_enabled", "1" if enabled else "0")
        self.append_log(f"⚙️ 自動アップデートを {'ON' if enabled else 'OFF'} に切り替えました。")
        if not enabled:
            # OFFにした以上、勝手に適用されないよう準備済みのものは破棄する
            if self.updater.read_pending_update():
                self.append_log("🧹 ダウンロード済みの更新ファイルを破棄しました。")
            self.updater.clear_pending_update()
        self._refresh_version_label()

    def on_cooldown_enabled_toggle(self):
        value = "1" if self.cooldown_enabled_var.get() else "0"
        self.db.save_setting("cooldown_enabled", value)
        state_text = "ON" if value == "1" else "OFF"
        self.append_log(f"⚙️ 送信クールダウンを {state_text} に切り替えました。")

    def save_cooldown_settings(self):
        # 日本語入力のままだと全角数字が入りうるので半角に正規化してから解釈する
        raw = normalize_number_text(self.cooldown_seconds_entry.get())
        try:
            seconds = float(raw)
            if seconds < 0:
                raise ValueError("負の値は指定できません。")
        except ValueError:
            messagebox.showwarning("入力エラー", "最短送信間隔には0以上の数値を入力してください。")
            return

        # 入力欄も正規化後の値に揃えておく
        self.cooldown_seconds_entry.delete(0, tk.END)
        self.cooldown_seconds_entry.insert(0, str(seconds))

        self.db.save_setting("cooldown_seconds", str(seconds))
        self.append_log(f"✅ 送信クールダウンを {seconds:.1f}秒 に設定しました。")

    def refresh_keyword_listbox(self):
        self.keyword_listbox.delete(0, tk.END)
        self._keyword_rows = []
        set_id = getattr(self, "current_keyword_set_id", None)
        if set_id is None:
            return
        rows = self.db.get_keywords_in_set(set_id)
        self._keyword_rows = rows
        for index, row in enumerate(rows):
            mark = "☑" if row["enabled"] else "☐"
            tag = KEYWORD_TARGET_TAGS.get(row.get("target"), "")
            self.keyword_listbox.insert(tk.END, f"{mark} {tag}{row['trigger']}  ➔  {row['reply']}")
            # 無効なペアはグレー表示にして、ひと目で区別できるようにする
            if not row["enabled"]:
                self.keyword_listbox.itemconfig(index, fg="#7a7a7a")
        # 一覧の高さをペアの数に合わせる（空いた行が、検知ワードの欄の上の隙間に見えないように。KEYWORD_LIST_MIN_ROWS）
        self.keyword_listbox.configure(height=max(KEYWORD_LIST_MIN_ROWS, min(len(rows), KEYWORD_LIST_MAX_ROWS)))
        if len(rows) > KEYWORD_LIST_MAX_ROWS:
            self.keyword_list_scroll.pack(side="right", fill="y", pady=5, before=self.keyword_listbox)
        else:
            self.keyword_list_scroll.pack_forget()

    def _selected_keyword_row(self):
        """一覧で選択中のペア情報を返す（未選択ならNone）"""
        selection = self.keyword_listbox.curselection()
        if not selection:
            return None
        rows = getattr(self, "_keyword_rows", [])
        index = selection[0]
        if index >= len(rows):
            return None
        return rows[index]

    def on_keyword_select(self, event):
        row = self._selected_keyword_row()
        if row:
            target = row.get("target") or KEYWORD_TARGET_ANY
            self.keyword_target_var.set(KEYWORD_TARGET_LABELS.get(target, KEYWORD_TARGET_LABELS[KEYWORD_TARGET_ANY]))
            self._set_trigger_entry(row["trigger"], editable=target not in KEYWORD_EVENT_TARGETS)
            self._set_reply_text(row["reply"])

    def _selected_keyword_target(self):
        """「対象」で選んでいるもの（KEYWORD_TARGET_* か KEYWORD_EVENT_TARGETS のキー）"""
        label = self.keyword_target_var.get()
        return next((key for key, text in KEYWORD_TARGET_LABELS.items() if text == label), KEYWORD_TARGET_ANY)

    def _set_trigger_entry(self, text, editable=True):
        """
        検知ワードの欄の文字と、打てるかどうかを変える。
        ⚠️ 打てない状態の欄は、消す・入れるが効かない。一度打てる状態に戻してから書き換える
        """
        self.trigger_entry.configure(state="normal")
        self.trigger_entry.delete(0, tk.END)
        self.trigger_entry.insert(0, text)
        self.trigger_entry.configure(state="normal" if editable else "disabled")

    def on_keyword_target_selected(self, label):
        """
        「対象」を選んだとき。お知らせの種類（［参加したとき］など）なら、検知ワードの欄にその見出しを入れて打てなくする。
        文字で反応する対象に戻したときは、欄に残った見出しを消して打てるようにする。
        """
        target = self._selected_keyword_target()
        if target in KEYWORD_EVENT_TARGETS:
            self._set_trigger_entry(KEYWORD_EVENT_TARGETS[target], editable=False)
        elif self.trigger_entry.get() in KEYWORD_EVENT_TARGETS.values():
            self._set_trigger_entry("", editable=True)
        else:
            self.trigger_entry.configure(state="normal")

    def toggle_selected_keyword_enabled(self, event=None):
        """選択中のペアの有効/無効を切り替える（ボタン、またはダブルクリックから呼ばれる）"""
        row = self._selected_keyword_row()
        if not row:
            messagebox.showinfo("未選択", "有効/無効を切り替えるペアを一覧から選択してください。")
            return
        new_state = not row["enabled"]
        success, err = self.db.set_keyword_enabled(
            self.current_keyword_set_id, row["trigger"], new_state
        )
        if success:
            selected_index = self.keyword_listbox.curselection()
            self.refresh_keyword_listbox()
            # 切り替え後も同じ行を選択したままにする（連続で切り替えやすいように）
            if selected_index:
                self.keyword_listbox.selection_set(selected_index[0])
            state_text = "有効" if new_state else "無効"
            self.append_log(f"⚙️ ペア「{row['trigger']}」➔「{row['reply']}」を{state_text}にしました。")
        else:
            messagebox.showerror("エラー", f"有効/無効の切り替えに失敗しました。\n\n詳細: {err}")

    def add_or_update_keyword(self):
        target = self._selected_keyword_target()
        # お知らせの種類で反応するペアは、検知ワードの欄に決まった見出しを入れる（打った文字は使わない）
        k = KEYWORD_EVENT_TARGETS[target] if target in KEYWORD_EVENT_TARGETS else self.trigger_entry.get().strip()
        v = self._get_reply_text().strip()
        if target not in KEYWORD_EVENT_TARGETS and k in KEYWORD_EVENT_TARGETS.values():
            messagebox.showwarning("対象の確認", f"「{k}」は、お知らせの種類で反応するときの見出しです。\n"
                                             "「対象」でその種類を選んでください。")
            return
        if k and v:
            success, err = self.db.upsert_keyword(self.current_keyword_set_id, k, v, target=target)
            if success:
                self.refresh_keyword_listbox()
                self._set_trigger_entry("", editable=True)
                self._set_reply_text("")
                self.keyword_target_var.set(KEYWORD_TARGET_LABELS[KEYWORD_TARGET_ANY])
                set_name = self.keyword_set_var.get()
                note = "" if target == KEYWORD_TARGET_ANY else f"（対象: {KEYWORD_TARGET_LABELS[target]}）"
                self.append_log(f"✅ セット「{set_name}」にキーワードを保存しました:「{k}」➔「{v}」{note}")
            else:
                messagebox.showerror("保存エラー", f"キーワードの保存に失敗しました。\n\n詳細: {err}")
        else:
            messagebox.showwarning("入力不足", "検知ワードと返信ワードの両方を入力してください。")

    def delete_keyword(self):
        row = self._selected_keyword_row()
        if not row:
            messagebox.showinfo("未選択", "削除するペアを一覧から選択してください。")
            return
        k = row["trigger"]
        success, err = self.db.delete_keyword(self.current_keyword_set_id, k)
        if success:
            self.refresh_keyword_listbox()
            self.trigger_entry.delete(0, tk.END)
            self._set_reply_text("")
            self.append_log(f"🗑️ キーワードを削除しました:「{k}」")
        else:
            messagebox.showerror("削除エラー", f"キーワードの削除に失敗しました。\n\n詳細: {err}")

    # --- ログ ---
    def append_log(self, message):
        # ⚠️ AI API のキーらしい文字列は、画面にも出さない（設計書/06 の 7章）
        message = redact_secrets(message)

        def update_gui():
            if self.winfo_exists():
                self._add_to_unified(LOG_KIND_MAIN, message)
        # ⚠️ ワーカースレッドから after() を直接呼ばない。
        # mainloopが回っている間は通るが、起動直後や終了処理中は
        # RuntimeError("main thread is not in main loop") になり、
        # そのログ行は画面に出ないまま消える（DBには残るので気付きにくい）。
        # 監視スレッドはこの append_log を毎周回で呼ぶため、そちらは
        # _post_to_ui の伝言板を経由してメインスレッドで実行させる。
        #
        # ⚠️ メインスレッドからの分まで伝言板に回してはいけない。
        # 伝言板は120msごとにしか掃き出さないため、「ログを出した直後に
        # ログ欄を読む」処理（ログのコピー等）が古い内容を見てしまう。
        if self._on_main_thread() or getattr(self, "_ui_queue", None) is None:
            try:
                self.after(0, update_gui)
            except Exception:
                pass
            return
        try:
            self._post_to_ui(update_gui)
        except Exception:
            pass

    def _log_filter_kind(self):
        var = getattr(self, "log_filter_var", None)
        return LOG_FILTER_KINDS.get(var.get() if var is not None else "すべて")

    def _add_to_unified(self, kind, text):
        """ログを1つのため置き場に足し、今の絞り込みに合えばメインタブのログ欄にも出す（メインスレッドから）"""
        log = getattr(self, "unified_log", None)
        if log is None:
            self.unified_log = log = UnifiedLog()
        log.add(kind, text)
        shown = self._log_filter_kind()
        if getattr(self, "log_textbox", None) is not None and (shown is None or shown == kind):
            self._insert_log_line(text)

    def _insert_log_line(self, text):
        box = self.log_textbox
        box.configure(state="normal")
        box.insert("end", text + "\n")
        lines = int(box.index("end-1c").split(".")[0])
        if lines > LOG_VIEW_MAX_LINES:
            box.delete("1.0", f"{lines - LOG_VIEW_MAX_LINES}.0")
        box.configure(state="disabled")
        auto = getattr(self, "auto_scroll_var", None)
        if auto is None or auto.get():
            box.yview("end")

    def on_log_filter_changed(self, _value=None):
        """ログの表示（すべて・監視・送信・AI）を切り替えたら、ため置き場から出し直す"""
        lines = self.unified_log.lines(self._log_filter_kind())[-LOG_VIEW_MAX_LINES:]
        box = self.log_textbox
        box.configure(state="normal")
        box.delete("1.0", "end")
        if lines:
            box.insert("end", "\n".join(lines) + "\n")
        box.configure(state="disabled")
        box.yview("end")

    # --- ログのコピー ---
    def _log_inner_widget(self):
        """選択操作は内部のtk.Textに対して行う（CTkTextboxが全ての操作を中継しないため）"""
        return getattr(self.log_textbox, "_textbox", self.log_textbox)

    def _show_log_context_menu(self, event):
        self.log_context_menu.tk_popup(event.x_root, event.y_root)

    def select_all_log(self):
        widget = self._log_inner_widget()
        try:
            widget.tag_remove("sel", "1.0", "end")
            widget.tag_add("sel", "1.0", "end-1c")
            widget.focus_set()
        except tk.TclError:
            pass

    def _copy_text_to_clipboard(self, text, what):
        """
        文字列をクリップボードへ入れる。

        クリップボードの自動読み上げがONのとき、自分でコピーした内容まで
        ずんだもんが読み上げてしまわないよう、監視側にも「これは既知」と伝えておく。
        """
        if not text:
            self.append_log("ℹ️ コピーする内容がありません。")
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
        except tk.TclError:
            # Windowsのクリップボードは他アプリが掴んでいると一時的に失敗する
            self.append_log("⚠️ クリップボードを使用できませんでした。少し待ってからもう一度お試しください。")
            return
        # 自動読み上げの監視は前後の空白を落として比較しているので、こちらも同じ形で覚える。
        # 生のまま覚えるとログ末尾の改行だけで別物と判定され、ログ全体が読み上げられてしまう。
        self._clipboard_last_text = text.strip()
        self.append_log(f"📋 {what}をコピーしました（{len(text)}文字）。")

    def copy_log_selection(self):
        """選択部分をコピーする。選択が無ければログ全体をコピーする。"""
        widget = self._log_inner_widget()
        try:
            text = widget.get("sel.first", "sel.last")
        except tk.TclError:
            text = ""
        if text:
            self._copy_text_to_clipboard(text, "選択したログ")
        else:
            self.copy_all_log()

    def copy_all_log(self):
        widget = self._log_inner_widget()
        try:
            text = widget.get("1.0", "end-1c")
        except tk.TclError:
            text = ""
        self._copy_text_to_clipboard(text, "ログ全体")

    def clear_log_display(self):
        """画面のログ表示だけを消す（DBに保存された監視ログはそのまま）"""
        log = getattr(self, "unified_log", None)
        if log is not None:
            log.clear()
        widget = self._log_inner_widget()
        try:
            widget.configure(state="normal")
            widget.delete("1.0", tk.END)
            widget.configure(state="disabled")
        except tk.TclError:
            return
        self.append_log("🧹 ログの表示を消去しました。")

    # --- 監視制御 ---
    def start_monitoring(self, use_last=False, auto=False):
        # 停止直後はスレッドがまだ後片付け中のことがある。その状態で開始すると
        # 監視が二重に走って同じ返信が2回送られてしまうため、ここで弾く。
        if self.worker.is_running or self.worker.is_alive():
            self.append_log("⚠️ 前回の監視がまだ終了していません。数秒待ってからもう一度お試しください。")
            return
        # ⚠️ タスク・ルーレットの実行中に監視を始めると、2つの処理が同じ画面を操作して混ざる
        if self.task_worker.is_running or self.task_worker.is_alive():
            self.append_log("⚠️ GRAVITYのタスク・ルーレットを実行中のため、監視を始められません。"
                            "終わるのを待つか「■ 中止」を押してください。")
            return

        if auto:
            self.append_log("\n--- チャット欄で自動開始（範囲の選択なし） ---")
            self._begin_monitoring(None)
            return

        if use_last and self.last_coords:
            self.append_log("\n--- 前回と同じ範囲で開始 ---")
            self._begin_monitoring(self.last_coords)
            return

        self.append_log("\n--- 範囲選択モード ---")
        self.append_log("エミュレータの【監視したいチャットエリア】をマウスでドラッグして囲んでください。")
        self.append_log("💡 やめる場合は Esc キーを押してください。")

        # 以前はここでtime.sleepしており、その間UIが固まっていた。
        # ウインドウを隠した後の描画はafterで待ち、メインスレッドは止めない。
        self.withdraw()
        self.update_idletasks()
        self.after(300, self._open_screen_selector)

    def _open_screen_selector(self):
        selector = ScreenSelector(self)
        coords = selector.get_coordinates()  # wait_window（内部でイベントループが回るのでUIは固まらない）

        self.deiconify()
        self.lift()

        if not coords:
            self.append_log(selector.error_message or "❌ 範囲選択がキャンセルされました。")
            return

        self.last_coords = coords
        self._save_last_coords(coords)
        self.start_prev_btn.configure(state="normal")
        self._begin_monitoring(coords)

    def _begin_monitoring(self, coords):
        """coords が None なら範囲を選ばずに開始する（GRAVITYの音声ルームのチャット欄の枠を監視範囲にする）"""
        if coords is None:
            screen_x1 = screen_y1 = screen_x2 = screen_y2 = None
            self.append_log("✅ GRAVITYの音声ルームのチャット欄を自動で見つけて監視します。")
        else:
            screen_x1, screen_y1, screen_x2, screen_y2 = coords
            self.append_log(f"✅ 選択された画面座標: 左上({screen_x1}, {screen_y1}) -> 右下({screen_x2}, {screen_y2})")

        if not self.worker.start(screen_x1, screen_y1, screen_x2, screen_y2):
            self.append_log("⚠️ 前回の監視がまだ終了していないため、開始できませんでした。")
            return

        self.start_btn.configure(state="disabled")
        self.start_auto_btn.configure(state="disabled")
        self.start_prev_btn.configure(state="disabled")
        self.stop_btn.configure(state="normal")
        self._set_manual_send_enabled(True)
        self._watch_worker_state()

    def stop_monitoring(self):
        self.worker.stop()
        self.stop_btn.configure(state="disabled")

    def _watch_worker_state(self):
        # workerが自動停止（エラー等）した場合にボタン状態を復帰させる。
        # is_runningだけでなくスレッドの終了も待たないと、後片付け中に再開できてしまう。
        if not self.winfo_exists():
            return
        if self.worker.is_running or self.worker.is_alive():
            self.after(500, self._watch_worker_state)
        else:
            self.start_btn.configure(state="normal")
            self.start_auto_btn.configure(state="normal")
            self.start_prev_btn.configure(state="normal" if self.last_coords else "disabled")
            self.stop_btn.configure(state="disabled")
            self._set_manual_send_enabled(False)

    # ====================================================
    # 📋 GRAVITYのタスク・ルーレット
    # ====================================================
    def start_gravity_job(self, job, return_to_room=False):
        # ⚠️ 監視中に始めると、2つの処理が同じ画面を操作して混ざる（AutoReplyWorker の注意書き参照）
        if self.worker.is_running or self.worker.is_alive():
            self.append_log("⚠️ 自動返信の監視中は実行できません。「■ 停止」で監視を止めてから押してください。")
            return
        if self.task_worker.is_running or self.task_worker.is_alive():
            self.append_log("⚠️ まだ前の実行が終わっていません。数秒待ってからもう一度お試しください。")
            return
        name = GravityTaskWorker.JOB_NAMES.get(job, job)
        self.append_log(f"\n--- GRAVITYの{name} ---")
        if not self.task_worker.start_job(job, return_to_room=return_to_room):
            self.append_log("⚠️ 前の実行がまだ終わっていないため、始められませんでした。")
            return
        self._set_gravity_job_buttons(running=True)
        self._watch_gravity_job()

    def stop_gravity_job(self):
        self.task_worker.stop()
        self.gravity_job_stop_btn.configure(state="disabled")

    def _set_gravity_job_buttons(self, running):
        state = "disabled" if running else "normal"
        self.daily_task_btn.configure(state=state)
        self.roulette_btn.configure(state=state)
        self.gravity_job_stop_btn.configure(state="normal" if running else "disabled")

    def _watch_gravity_job(self):
        # スレッドの終了まで待ってからボタンを戻す（後片付け中に次を始めさせない）
        if not self.winfo_exists():
            return
        if self.task_worker.is_running or self.task_worker.is_alive():
            self.after(500, self._watch_gravity_job)
        else:
            self._set_gravity_job_buttons(running=False)
            if self._chat_tasks == "running":
                self._finish_tasks_from_chat()

    # --- オーナーにチャットで「タスクして」と頼まれたとき（2026-10-24 本人「チャットからタスクしてって言ったらこなしてくれるのかな」
    #     →「作る」「ルームに戻る」「なりすましは気にしない」） ---
    # 監視を止める → タスク（ルームは小さくする）→ 小さくしたルームに戻る → 監視を再開 → AI が結果を言う。
    # ⚠️ 監視とタスクは同じ画面を操作するので、同時には動かさない（監視が止まりきってからタスクを始める）
    CHAT_TASKS_STOP_WAIT_MS = 60_000
    # 頼まれたタスクの段階: None / "waiting"（監視が止まるのを待っている）/ "running"（タスクを始めた）。
    # ⚠️ 終わりの処理は "running" のときだけ（ボタンで始めたタスクの見張りが残っていると、始める前に「終わった」と受け取るため）
    _chat_tasks = None

    def _agent_tasks_ready(self):
        """AI から呼ばれる（AI のスレッド）。始められないわけ（始められるなら None）"""
        if self._chat_tasks or self.task_worker.is_running or self.task_worker.is_alive():
            return "もうタスクをこなしている途中だよ"
        if not self.worker.is_running:
            return "チャット欄を見ていないから"
        if not self.db.get_setting("mumu_target_package", ""):
            return "GRAVITYが選ばれていないから"
        return None

    def _agent_run_tasks(self):
        """AI から呼ばれる（AI のスレッド）。画面のスレッドで始める"""
        self._chat_tasks = "waiting"
        self._post_to_ui(self._start_tasks_from_chat)

    def _start_tasks_from_chat(self):
        self.append_log("\n--- 👑 オーナーに頼まれたので、監視を止めてタスクをこなします（終わったらルームに戻ります） ---")
        if self.worker.is_running:
            self.stop_monitoring()
        self._tasks_after_monitor_stopped(0)

    def _tasks_after_monitor_stopped(self, waited_ms):
        if self.worker.is_running or self.worker.is_alive():
            if waited_ms < self.CHAT_TASKS_STOP_WAIT_MS:
                self.after(500, lambda: self._tasks_after_monitor_stopped(waited_ms + 500))
                return
            self.append_log("⚠️ 監視が止まらないので、タスクは始めませんでした。")
            self._chat_tasks = None
            return
        self.start_gravity_job(GravityTaskWorker.JOB_TASKS, return_to_room=True)
        if self.task_worker.is_running or self.task_worker.is_alive():
            self._chat_tasks = "running"
        else:
            # 始められなかった（ルームはそのまま）。監視に戻る
            self._chat_tasks = None
            self.append_log("⚠️ タスクを始められなかったので、監視を再開します。")
            self.start_monitoring(auto=True)
            self._announce_tasks_result("not_started")

    def _finish_tasks_from_chat(self):
        self._chat_tasks = None
        if not self.task_worker.returned_to_room:
            message = ("タスクのあと、小さくした音声ルームに戻れなかったので、監視は再開していません。"
                       "MuMuの画面でルームに戻ってから「▶ チャット欄で自動開始」を押してください。")
            self.append_log(f"⚠️ {message}")
            self._show_gravity_notice("ルームに戻れませんでした", message)
            return
        self.append_log("✅ ルームに戻ったので、監視を再開します。")
        self.start_monitoring(auto=True)
        self._announce_tasks_result(self.task_worker.outcome or "stopped")

    def _announce_tasks_result(self, kind):
        runtime = getattr(self, "agent_runtime", None)
        if runtime is not None and runtime.running:
            runtime.announce_tasks_result(kind)

    def _notify_gravity_job(self, title, message):
        """
        タスク・ルーレットの実行役が、止まったとき・本人の番のときに呼ぶ。
        ⚠️ ワーカースレッドから呼ばれるので、Tkには直接触れず伝言板に回す。
        """
        self._post_to_ui(lambda: self._show_gravity_notice(title, message))

    def _show_gravity_notice(self, title, message):
        # 音は設定でON/OFF。鳴らす音はタイマータブで選んでいるアラーム音を使う（本人の指定「設定次第」）
        if self.db.get_setting("daily_task_notify_sound", "1") == "1":
            volume = self.get_alarm_volume()
            if volume > 0:
                def play():
                    wav_data, error = self._prepare_alarm_wav()
                    if error:
                        self.append_log(f"⚠️ {error}")
                    self._play_alarm_once(wav_data, volume)
                threading.Thread(target=play, daemon=True).start()

        dialog = ctk.CTkToplevel(self)
        self._apply_window_icon(dialog)
        dialog.title("GRAVITY")
        dialog.attributes("-topmost", True)
        ctk.CTkLabel(
            dialog, text=f"📋 {title}", font=ctk.CTkFont(size=15, weight="bold")
        ).pack(padx=20, pady=(18, 8), anchor="w")
        ctk.CTkLabel(
            dialog, text=message, justify="left", wraplength=460
        ).pack(padx=20, pady=(0, 12), anchor="w")
        ctk.CTkButton(dialog, text="OK", width=100, command=dialog.destroy).pack(pady=(0, 15))

    # ====================================================
    # 🔄 アップデート機能
    # ====================================================
    # --- 自動アップデート ---
    def is_auto_update_enabled(self):
        """自動アップデートがONか。UIより先に呼ばれる可能性があるためDBを正とする"""
        return self.db.get_setting("auto_update_enabled", "1") == "1"

    def _can_apply_update(self):
        """
        更新を実際に適用できる状態か。
        .pyで直接動かしている開発環境では差し替える対象のexeが無いため、
        ダウンロードしても無駄になる（＝自動アップデートは動かさない）。
        """
        return bool(getattr(sys, 'frozen', False))

    def _run_scheduled_update_check(self):
        """定期チェックの本体。実行後、必ず次回の予約を入れ直す（自動アップデートOFFでも継続）"""
        if getattr(self, "_closing", False):
            return
        try:
            if self.is_auto_update_enabled():
                self.check_for_updates(silent=True)
        finally:
            if not getattr(self, "_closing", False):
                interval_ms = AUTO_UPDATE_CHECK_INTERVAL_HOURS * 60 * 60 * 1000
                try:
                    self._auto_update_after_id = self.after(
                        interval_ms, self._run_scheduled_update_check)
                except tk.TclError:
                    pass

    def _stage_update_in_background(self, release_data):
        """新バージョンを裏でダウンロードし、終了時に適用できる状態にしておく"""
        latest_tag = release_data.get("tag_name", "")

        if not self._can_apply_update():
            self.append_log("ℹ️ 開発環境（.py実行）のため、自動ダウンロードは行いません。")
            return
        if self._update_staging_in_progress:
            return
        # 既に同じ（またはより新しい）バージョンを準備済みなら、同じものを再ダウンロードしない
        pending = self.updater.read_pending_update()
        if pending and not self.updater.is_newer(latest_tag, pending["version"]):
            return

        self._update_staging_in_progress = True
        self.append_log(f"⬇️ {latest_tag} をバックグラウンドでダウンロードしています...")

        def worker_task():
            success, err = self.updater.stage_update(release_data, os.path.basename(sys.executable))
            self.after(0, lambda: self._on_update_staged(latest_tag, success, err))

        threading.Thread(target=worker_task, daemon=True).start()

    def _on_update_staged(self, latest_tag, success, err):
        self._update_staging_in_progress = False
        if success:
            self.append_log(
                f"✅ {latest_tag} の準備が完了しました。アプリを終了するときに自動で適用されます。"
            )
        else:
            # 失敗しても作業の邪魔はしない。次回のチェックで再挑戦される。
            self.append_log(f"⚠️ 自動アップデートの準備に失敗しました: {err}")
        self._refresh_version_label()

    def _refresh_version_label(self):
        """バージョン表示に、適用待ちの更新があることを添える（ダイアログを出さない代わりの通知）"""
        pending = self.updater.read_pending_update()
        if pending:
            self.version_label.configure(
                text=f"バージョン: v{APP_VERSION} → 終了時に {pending['version']} を適用します",
                text_color="#4a9e4a"
            )
        else:
            self.version_label.configure(
                text=f"バージョン: v{APP_VERSION}", text_color="gray"
            )

    def _apply_pending_update_on_exit(self):
        """
        終了時に、準備済みの新バージョンがあれば差し替えスクリプトを起動する。
        戻り値: Trueなら更新処理を開始した（呼び出し側はdestroyせず、そのままプロセスを終える）
        """
        if not self.is_auto_update_enabled() or not self._can_apply_update():
            return False
        pending = self.updater.read_pending_update()
        if not pending:
            return False

        # バックアップのzip作成に数秒かかるため、固まったように見えないよう一言出しておく
        notice = ctk.CTkToplevel(self)
        self._apply_window_icon(notice)
        notice.title("アップデート")
        notice.geometry("380x90")
        notice.resizable(False, False)
        ctk.CTkLabel(
            notice, text=f"{pending['version']} を適用しています...\nこのまま少しお待ちください。"
        ).pack(expand=True, padx=20, pady=20)
        notice.update()

        backup_root_dir = os.path.join(os.path.expanduser("~"), "AutoReplyTool_Backups")
        self.updater.backup_current_installation(backup_root_dir)

        launched = self.updater.create_update_batch_and_launch(
            pending["source_dir"], BASE_DIR, sys.executable,
            cleanup_dirs=[PENDING_UPDATE_DIR], relaunch=False
        )
        if not launched:
            # スクリプトを起動できなかった場合は、準備物を残したまま普通に終了する
            # （次回の終了時にもう一度試せる）
            try:
                notice.destroy()
            except Exception:
                pass
            write_error_log("終了時アップデートの適用スクリプトを起動できませんでした。")
            return False

        # スクリプト側が現プロセスの終了を待っているため、少し待ってから終了する
        time.sleep(1)
        os._exit(0)

    def check_for_updates(self, silent=True):
        """
        GitHub Releasesを確認する。
        silent=True: 起動時・定期の自動チェック。新バージョンが無ければ何も表示しない。
        silent=False: 手動ボタンからの実行。結果を必ずダイアログ/ログで通知する。
        """
        if not silent:
            self.update_check_btn.configure(state="disabled", text="確認中...")
            self.append_log("🔄 アップデートを確認しています...")

        def worker_task():
            release_data = self.updater.fetch_latest_release()
            self.after(0, lambda: self._on_update_check_done(release_data, silent))

        threading.Thread(target=worker_task, daemon=True).start()

    def _on_update_check_done(self, release_data, silent):
        if not silent:
            self.update_check_btn.configure(state="normal", text="🔄 アップデート確認")

        if release_data is None:
            if not silent:
                messagebox.showwarning("アップデート確認", "アップデート情報の取得に失敗しました。\nネットワーク接続をご確認ください。")
            return

        latest_tag = release_data.get("tag_name", "")
        if not latest_tag:
            if not silent:
                messagebox.showinfo("アップデート確認", "リリース情報が見つかりませんでした。")
            return

        if self.updater.is_newer(latest_tag, APP_VERSION):
            self.append_log(f"🆕 新しいバージョンが見つかりました: {latest_tag} (現在: v{APP_VERSION})")
            # 自動アップデートがONの定期チェックでは、ダイアログで作業を止めずに
            # 裏でダウンロードだけ済ませておく。手動ボタンからのときは今すぐ適用したいはずなので、
            # 従来どおり確認ダイアログを出す。
            if silent and self.is_auto_update_enabled():
                self._stage_update_in_background(release_data)
            else:
                self._show_update_dialog(release_data)
        else:
            self.append_log(f"✅ 現在のバージョンは最新です (v{APP_VERSION})")
            if not silent:
                messagebox.showinfo("アップデート確認", f"現在のバージョン (v{APP_VERSION}) は最新です。")

    def _show_update_dialog(self, release_data):
        latest_tag = release_data.get("tag_name", "不明")
        release_notes = release_data.get("body", "").strip() or "(リリースノートはありません)"

        # リリースノートが長すぎる場合はダイアログが肥大化しないよう適度に切る
        if len(release_notes) > 1500:
            release_notes = release_notes[:1500] + "\n...(以下省略)"

        dialog = ctk.CTkToplevel(self)
        self._apply_window_icon(dialog)
        dialog.title("アップデートのお知らせ")
        dialog.geometry("500x400")
        dialog.grab_set()

        ctk.CTkLabel(
            dialog, text=f"新しいバージョン {latest_tag} が利用可能です。\n(現在: v{APP_VERSION})",
            font=ctk.CTkFont(weight="bold")
        ).pack(pady=(15, 10), padx=15)

        notes_box = ctk.CTkTextbox(dialog, width=460, height=220)
        notes_box.pack(padx=15, pady=5, fill="both", expand=True)
        notes_box.insert("1.0", release_notes)
        notes_box.configure(state="disabled")

        btn_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_frame.pack(pady=15)

        def on_update_click():
            dialog.destroy()
            self._start_update_process(release_data)

        def on_later_click():
            dialog.destroy()

        ctk.CTkButton(btn_frame, text="今すぐ更新する", fg_color="green", hover_color="darkgreen",
                      command=on_update_click, width=140).pack(side="left", padx=10)
        ctk.CTkButton(btn_frame, text="後で", fg_color="gray", hover_color="#444444",
                      command=on_later_click, width=100).pack(side="left", padx=10)

    def _start_update_process(self, release_data):
        if not getattr(sys, 'frozen', False):
            messagebox.showwarning(
                "アップデート不可",
                "現在は開発環境（.py実行）のため、自動アップデートは適用できません。\n"
                "exe化されたバージョンで実行してください。"
            )
            return

        asset = self.updater.find_zip_asset(release_data)
        if not asset:
            messagebox.showerror("アップデート失敗", "リリースにzipファイルが見つかりませんでした。")
            return

        download_url = asset.get("browser_download_url")
        if not download_url:
            messagebox.showerror("アップデート失敗", "ダウンロードURLが取得できませんでした。")
            return

        # 進捗表示用の簡易ダイアログ
        progress_dialog = ctk.CTkToplevel(self)
        self._apply_window_icon(progress_dialog)
        progress_dialog.title("アップデート中")
        progress_dialog.geometry("400x120")
        progress_dialog.grab_set()
        progress_dialog.protocol("WM_DELETE_WINDOW", lambda: None)  # 更新中は閉じさせない

        status_label = ctk.CTkLabel(progress_dialog, text="ダウンロードを準備しています...")
        status_label.pack(pady=(20, 10))
        progress_bar = ctk.CTkProgressBar(progress_dialog, width=320)
        progress_bar.pack(pady=10)
        progress_bar.set(0)

        self.update_check_btn.configure(state="disabled")

        def progress_callback(downloaded, total):
            ratio = downloaded / total if total else 0
            self.after(0, lambda: progress_bar.set(ratio))
            self.after(0, lambda: status_label.configure(text=f"ダウンロード中... {downloaded // 1024}KB / {total // 1024}KB"))

        def worker_task():
            try:
                tmp_dir = tempfile.mkdtemp(prefix="auto_reply_update_")
                zip_path = os.path.join(tmp_dir, asset.get("name", "update.zip"))

                self.after(0, lambda: self.append_log(f"⬇️ 新しいバージョンをダウンロードしています: {asset.get('name')}"))
                success, err = self.updater.download_asset(download_url, zip_path, progress_callback=progress_callback)

                if not success:
                    self.after(0, lambda: self._on_update_failed(progress_dialog, f"ダウンロードに失敗しました: {err}"))
                    return

                self._apply_update_from_zip(zip_path, tmp_dir, progress_dialog, status_label)

            except Exception as e:
                # eはexcept節を抜けると消えるため、lambdaに渡す前に文字列化しておく
                message = f"予期しないエラー: {e}"
                self.after(0, lambda: self._on_update_failed(progress_dialog, message))

        threading.Thread(target=worker_task, daemon=True).start()

    def _start_local_update(self):
        """
        ローカルのzipファイルを選択し、GitHubを経由せず直接アップデートを適用する（動作確認・デバッグ用）。
        """
        if not getattr(sys, 'frozen', False):
            messagebox.showwarning(
                "アップデート不可",
                "現在は開発環境（.py実行）のため、自動アップデートは適用できません。\n"
                "exe化されたバージョンで実行してください。"
            )
            return

        zip_path = filedialog.askopenfilename(
            title="アップデート用のzipファイルを選択",
            filetypes=[("ZIPファイル", "*.zip")]
        )
        if not zip_path:
            return

        if not messagebox.askyesno(
            "確認",
            f"以下のzipファイルでアップデートを適用します。よろしいですか？\n\n{zip_path}\n\n"
            "適用前に現在のアプリ一式は自動でバックアップされます。"
        ):
            return

        self.append_log(f"📂 ローカルzipからのアップデートを開始します: {zip_path}")

        progress_dialog = ctk.CTkToplevel(self)
        self._apply_window_icon(progress_dialog)
        progress_dialog.title("アップデート中")
        progress_dialog.geometry("400x120")
        progress_dialog.grab_set()
        progress_dialog.protocol("WM_DELETE_WINDOW", lambda: None)  # 更新中は閉じさせない

        status_label = ctk.CTkLabel(progress_dialog, text="準備しています...")
        status_label.pack(pady=(20, 10))
        progress_bar = ctk.CTkProgressBar(progress_dialog, width=320)
        progress_bar.pack(pady=10)
        progress_bar.set(1.0)  # ローカルファイルなのでダウンロード待ちが無く、即座に満タン表示

        def worker_task():
            try:
                tmp_dir = tempfile.mkdtemp(prefix="auto_reply_local_update_")
                self._apply_update_from_zip(zip_path, tmp_dir, progress_dialog, status_label)
            except Exception as e:
                # eはexcept節を抜けると消えるため、lambdaに渡す前に文字列化しておく
                message = f"予期しないエラー: {e}"
                self.after(0, lambda: self._on_update_failed(progress_dialog, message))

        threading.Thread(target=worker_task, daemon=True).start()

    def _apply_update_from_zip(self, zip_path, tmp_dir, progress_dialog, status_label):
        """
        zipファイル(zip_path)から、展開→exe検索→バックアップ→差し替え・再起動までを行う共通処理。
        GitHubからダウンロードした場合と、ローカルのzipを直接指定した場合の両方から呼ばれる。
        tmp_dirは、このアップデート処理で作った一時フォルダ（後片付け対象）。
        """
        self.after(0, lambda: status_label.configure(text="ファイルを展開しています..."))
        extract_dir = os.path.join(tmp_dir, "extracted")
        success, err = self.updater.extract_zip(zip_path, extract_dir)

        if not success:
            self.after(0, lambda: self._on_update_failed(progress_dialog, f"zipの展開に失敗しました: {err}"))
            return

        target_exe_path = sys.executable
        exe_name = os.path.basename(target_exe_path)
        source_dir = self.updater.find_exe_in_extracted(extract_dir, exe_name)

        if not source_dir:
            self.after(0, lambda: self._on_update_failed(
                progress_dialog,
                f"zip内に「{exe_name}」が見つかりませんでした。zipの中身をご確認ください。"
            ))
            return

        self.after(0, lambda: status_label.configure(text="バックアップを作成しています..."))
        backup_root_dir = os.path.join(os.path.expanduser("~"), "AutoReplyTool_Backups")
        self.updater.backup_current_installation(backup_root_dir)

        self.after(0, lambda: status_label.configure(text="再起動して更新を適用します..."))
        self.after(0, lambda: self.append_log("🔁 更新を適用するため、アプリを再起動します。"))

        target_dir = BASE_DIR
        launched = self.updater.create_update_batch_and_launch(
            source_dir, target_dir, target_exe_path, cleanup_dirs=[tmp_dir]
        )

        if not launched:
            self.after(0, lambda: self._on_update_failed(progress_dialog, "更新プロセスの起動に失敗しました。"))
            return

        # batファイル側が現プロセスの終了を待っているため、少し待ってから終了する
        time.sleep(1)
        self.after(0, lambda: os._exit(0))

    def _on_update_failed(self, progress_dialog, message):
        try:
            progress_dialog.destroy()
        except Exception:
            pass
        self.update_check_btn.configure(state="normal")
        self.append_log(f"❌ アップデートに失敗しました: {message}")
        messagebox.showerror("アップデート失敗", message)

    def on_closing(self):
        if self.worker.is_running or self.task_worker.is_running:
            if not messagebox.askokcancel("確認", "現在ツールが実行中です。\n終了してもよろしいですか？"):
                return
            if self.worker.is_running:
                self.worker.stop()
            if self.task_worker.is_running:
                self.task_worker.stop()
        # 待ち受けポートを掴んだままにしないよう、確実に閉じる
        self.phone_bridge.stop()
        # マイクの転送も止める。開いたままだと音声デバイスを掴み続けてしまう
        self.stop_input_passthrough()
        # 声を聞くのも止める（音声入力を掴んだまま閉じない）
        if getattr(self, "_voice_listener", None) is not None:
            self._stop_voice_listener()
        # AIを止める（新しい出来事を受け付けない）。喋っている途中の分は、次の読み上げの停止で止まる
        runtime = getattr(self, "agent_runtime", None)
        if runtime is not None:
            runtime.stop()
        # 読み上げも途中で止める（出力デバイスを掴んだまま閉じない。待つのは短く）
        self.speech_service.shutdown(timeout=0.5)
        if runtime is not None:
            runtime.join(timeout=1.0)
            self.agent_store.close()
        self._cancel_scheduled_jobs()
        self._check_thread_and_destroy()

    def _cancel_scheduled_jobs(self):
        """
        終了前に、繰り返し予約している処理を止める。
        止めないと、破棄済みのウィジェットに対して発火してTclエラーが出る。
        """
        self._closing = True
        for attr in ("_clipboard_after_id", "_auto_update_after_id", "_pump_after_id"):
            job_id = getattr(self, attr, None)
            if job_id is None:
                continue
            try:
                self.after_cancel(job_id)
            except Exception:
                pass
            setattr(self, attr, None)

    def _check_thread_and_destroy(self):
        if self.worker.is_alive() or self.task_worker.is_alive():
            self.after(100, self._check_thread_and_destroy)
            return
        # 監視スレッドが完全に止まってから更新を適用する。
        # 監視中にファイルを差し替えると、動いているコードと中身が食い違うことになる。
        if self._apply_pending_update_on_exit():
            return  # 適用処理側でプロセスを終了する
        self.destroy()


_ERROR_ALREADY_EXISTS = 183
_single_instance_handle = None


def acquire_single_instance(base_dir, wait_seconds=3.0):
    """
    同じフォルダのアプリを2つ同時に動かさない（2026-10-23 本人「ツールによる音声ルームの挙動がおかしい」。実物: 同じ auto_reply_app.py が
    前の日から動いたまま、もう1つ起動されていて、2つが同じ MuMu を見て判断・入力・送信し、シートや入力欄を取り合っていた）。
    フォルダごとの名前付きミューテックスを持てたら True。自動アップデートの入れ替え直後に前のアプリが閉じきっていないことに備えて、少し待つ。
    ⚠️ フォルダごとにする: リリースの確かめで、別のフォルダの配布版を本人のアプリの横で起動するため（MuMu は操作しない）
    """
    global _single_instance_handle
    if os.name != "nt":
        return True
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    name = "Local\\GraHojoTool_" + hashlib.sha1(os.path.normcase(os.path.abspath(base_dir)).encode("utf-8")).hexdigest()[:16]
    deadline = time.monotonic() + wait_seconds
    while True:
        handle = kernel32.CreateMutexW(None, False, name)
        already = kernel32.GetLastError() == _ERROR_ALREADY_EXISTS
        if handle and not already:
            _single_instance_handle = handle      # 終わるまで持ち続ける（閉じると、別のアプリが起動できてしまう）
            return True
        if handle:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.5)


def main():
    if not acquire_single_instance(BASE_DIR):
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(
            f"{APP_DISPLAY_NAME}",
            f"{APP_DISPLAY_NAME}は、もう起動しています。\n\n"
            "同じアプリを2つ同時に動かすと、同じMuMuを取り合って、ルームでの動きがおかしくなるため、2つ目は起動しません。\n"
            "タスクバーにある、起動中の画面を使ってください。")
        root.destroy()
        return
    app = App()
    app.mainloop()


if __name__ == "__main__":
    # exe(--windowed)では例外が起きても画面に何も出ずに終了してしまうため、
    # 内容をerror_log.txtに記録し、ダイアログでも通知する。
    try:
        main()
    except Exception:
        error_detail = traceback.format_exc()
        write_error_log("=== 起動時に予期しないエラーが発生しました ===")
        write_error_log(error_detail)
        try:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(
                "起動エラー",
                "アプリの起動中にエラーが発生しました。\n\n"
                f"{error_detail[-1000:]}\n\n"
                f"詳細は次のファイルに保存されました:\n{ERROR_LOG_FILE}"
            )
            root.destroy()
        except Exception:
            pass
        sys.exit(1)
