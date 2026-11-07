# coding: utf-8
# multi_engine_bridge.py
#
# Multi-Engine & Multilingual Unicode Speech Synthesis Bridge for NVDA Japanese (nvdajp_jtalk)
# Supports seamless switching between:
#   1. Pure JTalk (`jtalk`) — Open JTalk + Google Research WikiPron 7-Dialect & Taglish Phonological Engine
#   2. Natural Voice (`natural` / `natural_en`) — Persistent WebSocket + Streaming PCM for Japanese (Nanami/Keita) & 7 English/Taglish Dialects
#   3. Windows OneCore (`onecore` / `onecore_en`) — Windows OneCore Voices for Japanese (Haruka/Ayumi/Ichiro/Sayaka) & English (Catherine/James/Hazel/Zira/David)
#   4. eSpeak-NG (`espeak` / `espeak_en`) — Explicit eSpeak-NG multi-language voice synthesis with Chinese (cmn/yue) + Japanese + English coexistence
#   5. Unicode Multilingual Auto-Router (`unicode_engine`) — Automatically detects Unicode scripts (Chinese Simplified/Traditional, Korean Hangul,
#      Cyrillic, Arabic, Devanagari, Thai, Hebrew, Greek, Vietnamese, Latin/English/Taglish) and routes non-Japanese segments to the user's chosen
#      engine (`off`, `natural`, `onecore`, or `espeak`)!
#
# Author: Shinji Sakiyama <shinjisakiyama@gmail.com>
# Copyright (C) 2026 Shinji Sakiyama <shinjisakiyama@gmail.com>
#
# Open-Source Attributions:
# - Edge Neural TTS DRM & WebSocket protocol adapted from `edge-tts` (https://github.com/rany2/edge-tts, LGPL-3.0)
#   and `NaturalVoiceSAPIAdapter` (https://github.com/gexgd0419/NaturalVoiceSAPIAdapter, MIT License).
# - eSpeak-NG (`jtalk_espeak.dll`, GPL-3.0-or-later).
# - Released under the GNU General Public License v2.0 or later (GPL-2.0-or-later).

from __future__ import annotations

import base64
from collections import OrderedDict
import ctypes
from ctypes import (
	CFUNCTYPE,
	POINTER,
	Structure,
	byref,
	c_int,
	c_short,
	c_size_t,
	c_uint16,
	c_uint32,
	c_void_p,
)
from datetime import datetime as dt
from datetime import timezone as tz
from functools import lru_cache
import os
import re
import secrets
import socket
import ssl
import struct
import threading
import time
from typing import Any, Callable
import uuid
from xml.sax.saxutils import escape

ENGINE_MODES: tuple[tuple[str, str], ...] = (
	("kokoro", "Kokoro-82M Studio Neural (ja/en/es) ＋ フィリピン語群カスタムG2P (Tagalog/Cebuano) [標準]"),
	("jtalk", "ピュア JTalk (日本語＋Google音韻8地域英語・タグリッシュ・セブアノ語)"),
	("natural", "Natural Voice (日本語 七海/圭太 ＋ 7地域英語・タグリッシュ＋多言語 Neural)"),
	("natural_en", "JTalk (日本語) ＋ Natural Voice (英語・タグリッシュ・外国語 Neural)"),
	("onecore", "Windows OneCore (日本語 Haruka/Ayumi/Ichiro ＋ 豪/英/米 OneCore)"),
	("onecore_en", "JTalk (日本語) ＋ Windows OneCore (英語・タグリッシュのみ)"),
	("espeak_en", "JTalk (日本語) ＋ eSpeak-NG (英語・中国語・多言語共存)"),
	("espeak", "eSpeak-NG (日本語＋中国語＋英語・多言語共存)"),
)

UNICODE_ROUTER_MODES: tuple[tuple[str, str], ...] = (
	("off", "オフ (メイン音声エンジン設定に従う)"),
	("natural", "Natural Voice (Unicode言語判定で自動Neural発音: 中国語・韓国語・英語・タグリッシュ・欧州言語等)"),
	("onecore", "Windows OneCore (Unicode言語判定で自動OneCore発音)"),
	("espeak", "eSpeak-NG (Unicode言語判定で自動eSpeak発音: 中国語・韓国語・ロシア語・アラビア語等)"),
)

NATURAL_VOICE_MAP_EN: dict[str, str] = {
	"en-au": "en-AU-NatashaNeural",
	"en-sg": "en-SG-LunaNeural",
	"en-ie": "en-IE-EmilyNeural",
	"en-nz": "en-NZ-MollyNeural",
	"en-gb": "en-GB-SoniaNeural",
	"en-us": "en-US-AriaNeural",
	"tl-ph": "fil-PH-BlessicaNeural",
	"ceb-ph": "fil-PH-BlessicaNeural",
	"cmudict": "en-US-AriaNeural",
	"bep": "en-AU-NatashaNeural",
}

NATURAL_VOICE_MAP_JA: dict[str, str] = {
	"V1": "ja-JP-KeitaNeural",   # m001 (Male) -> KeitaNeural
	"V2": "ja-JP-NanamiNeural",  # mei (Female) -> NanamiNeural
	"V3": "ja-JP-NanamiNeural",  # lite -> NanamiNeural
	"V4": "ja-JP-NanamiNeural",  # tohoku-f01 (Female) -> NanamiNeural
}

NATURAL_VOICE_MAP_LANG: dict[str, str] = {
	"zh-cn": "zh-CN-XiaoxiaoNeural",
	"zh-tw": "zh-TW-HsiaoChenNeural",
	"zh-hk": "zh-HK-HiuMaanNeural",
	"zh": "zh-CN-XiaoxiaoNeural",
	"ko": "ko-KR-SunHiNeural",
	"ru": "ru-RU-SvetlanaNeural",
	"ar": "ar-SA-ZariyahNeural",
	"hi": "hi-IN-SwaraNeural",
	"th": "th-TH-PremwadeeNeural",
	"vi": "vi-VN-HoaiMyNeural",
	"el": "el-GR-AthinaNeural",
	"he": "he-IL-HilaNeural",
	"es": "es-ES-ElviraNeural",
	"fr": "fr-FR-DeniseNeural",
	"de": "de-DE-KatjaNeural",
	"tl": "fil-PH-BlessicaNeural",
	"fil": "fil-PH-BlessicaNeural",
	"ceb": "fil-PH-BlessicaNeural",
}

ONECORE_VOICE_PREFS_JA: dict[str, list[str]] = {
	"V1": ["Ichiro", "Haruka", "Ayumi", "Sayaka"],
	"V2": ["Haruka", "Ayumi", "Sayaka", "Ichiro"],
	"V3": ["Sayaka", "Ayumi", "Haruka", "Ichiro"],
	"V4": ["Ayumi", "Haruka", "Sayaka", "Ichiro"],
}

ONECORE_VOICE_PREFS_EN: dict[str, list[str]] = {
	"en-au": ["Catherine", "James", "Hazel", "Zira", "David"],
	"en-sg": ["Catherine", "Hazel", "Zira", "David"],
	"en-ie": ["Hazel", "Susan", "George", "Catherine", "Zira"],
	"en-nz": ["Catherine", "James", "Hazel", "Zira"],
	"en-gb": ["Hazel", "George", "Susan", "Catherine", "Zira"],
	"en-us": ["Zira", "David", "Mark", "Catherine", "Hazel"],
	"tl-ph": ["Zira", "Catherine", "David", "Hazel"],
	"ceb-ph": ["Zira", "Catherine", "David", "Hazel"],
	"cmudict": ["Zira", "David", "Mark"],
	"bep": ["Catherine", "Zira", "David"],
}

ESPEAK_VOICE_MAP: dict[str, str] = {
	"en-au": "gmw/en",
	"en-sg": "en-GB-x-rp",
	"en-ie": "gmw/en",
	"en-nz": "gmw/en",
	"en-gb": "en-GB-x-rp",
	"en-us": "en-US",
	"tl-ph": "en-US",
	"ceb-ph": "en-US",
	"ceb": "en-US",
	"cmudict": "en-US",
	"bep": "en",
	"zh": "cmn",
	"zh-cn": "cmn",
	"zh-tw": "cmn",
	"zh-hk": "yue",
	"ko": "ko",
	"ru": "ru",
	"ar": "ar",
	"hi": "hi",
	"th": "th",
	"vi": "vi",
	"el": "el",
	"he": "he",
	"es": "es",
	"fr": "fr",
	"de": "de",
	"ja": "ja",
}


def normalize_engine_mode(mode: str | None) -> str:
	if not mode:
		return "jtalk"
	m = str(mode).strip().lower()
	for valid_id, _ in ENGINE_MODES:
		if m == valid_id:
			return valid_id
	return "jtalk"


def normalize_unicode_router_mode(mode: str | None) -> str:
	if not mode:
		return "off"
	m = str(mode).strip().lower()
	for valid_id, _ in UNICODE_ROUTER_MODES:
		if m == valid_id:
			return valid_id
	return "off"


# =====================================================================
# 1. Unicode Language & Chinese Coexistence Detector
# =====================================================================

# Strictly Chinese-only pronouns/particles that happen to exist in JIS Level 2 but are never used in Japanese text
_CHINESE_GRAMMAR_CHARS = set("你您她它咱吗嗎")


def _is_non_japanese_chinese_char(ch: str) -> bool:
	"""Return True if CJK ideograph `ch` does not exist in Japanese JIS X 0208 (euc_jp)
	or is an exclusively Chinese pronoun/question particle.
	Guarantees that no standard Japanese Kanji (個, 間, 時, 分, 年, 月, 日, 進, 開, 閉, etc.) or number is ever misclassified as Chinese.
	"""
	if ch in _CHINESE_GRAMMAR_CHARS:
		return True
	cp = ord(ch)
	if not ((0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF)):
		return False
	try:
		ch.encode("euc_jp")
		return False
	except UnicodeEncodeError:
		return True


_VIETNAMESE_CHARS = set(
	"ăâđêôơưĂÂĐÊÔƠƯ"
	"àảãáạằẳẵắặầẩẫấậèẻẽéẹềểễếệìỉĩíịòỏõóọồổỗốộờởỡớợùủũúụừửữứựỳỷỹýỵ"
	"ÀẢÃÁẠẰẲẴẮẶẦẨẪẤẬÈẺẼÉẸỀỂỄẾỆÌỈĨÍỊÒỎÕÓỌỒỔỖỐỘỜỞỠỚỢÙỦŨÚỤỪỬỮỨỰỲỶỸÝỴ"
)


def _has_japanese_kana(text: str) -> bool:
	for ch in text:
		cp = ord(ch)
		# Hiragana (3040-309F), Katakana (30A0-30FF), Halfwidth Katakana (FF66-FF9F)
		if (0x3040 <= cp <= 0x30FF) or (0xFF66 <= cp <= 0xFF9F):
			return True
	return False



_CEBUANO_CORE_WORDS = frozenset({
	"maayong", "buntag", "udto", "gabii", "daghang", "kaayo", "unsa", "unsay",
	"ngano", "kanus-a", "kinsa", "giunsa", "dili", "walay", "naa", "ania",
	"kini", "kana", "kadto", "nako", "imong", "atong", "akong", "ug", "nga",
	"apan", "aron", "bisan", "tungod", "gyud", "gayud", "pod", "pud", "diay",
	"palihog", "panimalay", "karon", "ugma", "gahapon", "kanunay", "pinulongan",
	"bisaya", "cebuano", "binisaya", "sugbo", "amping", "mabuhi",
})

_TAGALOG_CORE_WORDS = frozenset({
	"ang", "mga", "nang", "opo", "po", "ko", "mo", "ako", "ikaw", "siya",
	"kami", "tayo", "kayo", "sila", "ito", "iyan", "iyon", "ano", "sino",
	"saan", "kailan", "bakit", "paano", "hindi", "huwag", "wala", "meron",
	"mayroon", "pwede", "kailangan", "dapat", "gusto", "mahal", "salamat",
	"maraming", "mabuhay", "ingat", "magandang", "umaga", "tanghali", "hapon",
	"gabi", "araw", "bahay", "tahanan", "pamilya", "kapamilya", "bayanihan",
	"maligayang", "pagdating", "hanggang", "muli", "narito", "nandito",
})


def is_cebuano_text(text: str) -> bool:
	words = re.findall(r"[A-Za-z\u00C0-\u024F']+(?:-[A-Za-z\u00C0-\u024F']+)?", text.lower())
	score = sum(2 if w in ("ug", "nga", "dili", "unsa", "maayong", "daghang", "gyud", "palihog", "cebuano", "bisaya") else 1 for w in words if w in _CEBUANO_CORE_WORDS)
	return score >= 2


def is_tagalog_text(text: str) -> bool:
	words = re.findall(r"[A-Za-z\u00C0-\u024F']+(?:-[A-Za-z\u00C0-\u024F']+)?", text.lower())
	score = sum(1 for w in words if w in _TAGALOG_CORE_WORDS)
	return score >= 2


def apply_philippine_austronesian_g2p(text: str, lang_code: str = "tl") -> str:
	"""Custom Philippine Austronesian G2P (Tagalog fil-PH & Cebuano ceb-PH):
	Normalizes particle abbreviations ('mga' -> 'manga', 'ng' -> 'nang', Cebuano 'ug' -> 'oog', 'gyud' -> 'gyood')
	and preserves glottal stops (impit/paiwa) across hyphenated vowels.
	"""
	s = re.sub(r"\bmga\b", "manga", text, flags=re.IGNORECASE)
	s = re.sub(r"\bng\b", "nang", s, flags=re.IGNORECASE)
	if lang_code.startswith("ceb") or is_cebuano_text(s):
		s = re.sub(r"\bug\b", "oog", s, flags=re.IGNORECASE)
		s = re.sub(r"\bgyud\b", "gyood", s, flags=re.IGNORECASE)
		s = re.sub(r"\bpud\b", "pood", s, flags=re.IGNORECASE)
		s = re.sub(r"\bmaayong\b", "ma-ah-yong", s, flags=re.IGNORECASE)
	s = re.sub(r"([A-Za-z])-([aeiouAEIOU])", r"\1' \2", s)
	return s


def detect_segment_language(seg_text: str, hint_lang: str = "ja") -> str:
	"""Detect language of a segment using Unicode blocks and Chinese/Japanese heuristics.
	Returns language code: 'ja', 'en', 'zh-cn', 'zh-tw', 'ko', 'ru', 'ar', 'hi', 'th', 'he', 'el', 'vi', etc.
	"""
	hl = (hint_lang or "ja").lower().replace("_", "-")
	if hl.startswith("zh"):
		return "zh-tw" if ("tw" in hl or "hk" in hl or "hant" in hl) else "zh-cn"
	if hl.startswith(("ko", "ru", "ar", "hi", "th", "he", "el", "vi", "es", "fr", "de", "tl", "fil", "ceb")):
		return hl.split("-")[0]

	has_kana = False
	has_hangul = False
	has_cyrillic = False
	has_arabic = False
	has_devanagari = False
	has_thai = False
	has_hebrew = False
	has_greek = False
	has_viet = False
	has_latin = False
	cjk_count = 0
	zh_marker_count = 0

	for ch in seg_text:
		cp = ord(ch)
		if (0x3040 <= cp <= 0x30FF) or (0xFF66 <= cp <= 0xFF9F):
			has_kana = True
		elif (0xAC00 <= cp <= 0xD7AF) or (0x1100 <= cp <= 0x11FF) or (0x3130 <= cp <= 0x318F):
			has_hangul = True
		elif 0x0400 <= cp <= 0x052F:
			has_cyrillic = True
		elif (0x0600 <= cp <= 0x06FF) or (0x0750 <= cp <= 0x077F):
			has_arabic = True
		elif 0x0900 <= cp <= 0x097F:
			has_devanagari = True
		elif 0x0E00 <= cp <= 0x0E7F:
			has_thai = True
		elif 0x0590 <= cp <= 0x05FF:
			has_hebrew = True
		elif 0x0370 <= cp <= 0x03FF:
			has_greek = True
		elif ch in _VIETNAMESE_CHARS:
			has_viet = True
		elif (0x0041 <= cp <= 0x005A) or (0x0061 <= cp <= 0x007A) or (0x00C0 <= cp <= 0x024F):
			has_latin = True
		elif (0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF):
			cjk_count += 1
			if _is_non_japanese_chinese_char(ch):
				zh_marker_count += 1

	if has_hangul:
		return "ko"
	if has_cyrillic:
		return "ru"
	if has_arabic:
		return "ar"
	if has_devanagari:
		return "hi"
	if has_thai:
		return "th"
	if has_hebrew:
		return "he"
	if has_greek:
		return "el"
	if has_viet:
		return "vi"
	if has_kana:
		return "ja"
	if cjk_count > 0:
		# If there is no Japanese Kana and it contains Chinese-specific characters/grammar
		if zh_marker_count >= 1:
			return "zh-cn"
		return "ja"
	if has_latin:
		if is_cebuano_text(seg_text):
			return "ceb"
		if is_tagalog_text(seg_text):
			return "tl"
		return "en"
	return "ja"


_TOKEN_SPLIT_RE = re.compile(
	r"([A-Za-z\u00C0-\u024F][A-Za-z0-9\u00C0-\u024F'\-\+\*&_=@#\s,\.\!\?\:;\(\)/]*[A-Za-z0-9\u00C0-\u024F\.\!\?]"
	r"|[A-Za-z\u00C0-\u024F]{2,}"
	r"|[\uAC00-\uD7AF\u1100-\u11FF\u3130-\u318F]+"
	r"|[\u0400-\u052F]+"
	r"|[\u0600-\u06FF\u0750-\u077F]+"
	r"|[\u0900-\u097F]+"
	r"|[\u0E00-\u0E7F]+"
	r"|[\u0590-\u05FF]+"
	r"|[\u0370-\u03FF]+"
	r"|[、。，！？；：\n]+)"
)

_SHORTCUT_RE = re.compile(
	r"^(?:(?:Alt|Ctrl|Control|Shift|Win|NVDA|Insert|CapsLock)\s*\+\s*)+[A-Za-z0-9\+\-\s]+$",
	re.IGNORECASE,
)


def _has_alnum_or_cjk(s: str) -> bool:
	for ch in s:
		if (
			ch.isalnum()
			or (0x3040 <= ord(ch) <= 0x9FFF)
			or (0x3400 <= ord(ch) <= 0x4DBF)
			or (0xAC00 <= ord(ch) <= 0xD7AF)
		):
			return True
	return False


def split_multilingual_segments(text: str, hint_lang: str = "ja") -> list[tuple[str, str]]:
	"""Split text into list of (lang_code, segment_text)."""
	if not text:
		return []
	utterance_has_kana = _has_japanese_kana(text)
	parts = _TOKEN_SPLIT_RE.split(text)
	results: list[tuple[str, str]] = []
	for part in parts:
		s = part.strip()
		if not s:
			continue
		# Punctuation-only fragments (e.g. '、', ')', '+') attach to the previous segment
		if not _has_alnum_or_cjk(s):
			if results:
				results[-1] = (results[-1][0], results[-1][1] + s)
			continue
		lang_code = detect_segment_language(s, hint_lang=hint_lang)
		# Keep keyboard shortcuts (e.g., Alt+v) inside Japanese UI announcements together with Japanese
		if utterance_has_kana and lang_code == "en" and _SHORTCUT_RE.match(s):
			lang_code = "ja"
		if results and results[-1][0] == lang_code:
			sep = "" if (lang_code == "ja" or results[-1][1].endswith(("、", "。", "，", "(", "（"))) else " "
			results[-1] = (lang_code, results[-1][1] + sep + s)
		else:
			results.append((lang_code, s))
	return results


# =====================================================================
# 2. Windows ACM In-Memory MP3 Decoder & PCM Resampler (msacm32.dll)
# =====================================================================

_msacm32 = ctypes.windll.msacm32


class WAVEFORMATEX(Structure):
	_pack_ = 1
	_fields_ = [
		("wFormatTag", c_uint16),
		("nChannels", c_uint16),
		("nSamplesPerSec", c_uint32),
		("nAvgBytesPerSec", c_uint32),
		("nBlockAlign", c_uint16),
		("wBitsPerSample", c_uint16),
		("cbSize", c_uint16),
	]


class MPEGLAYER3WAVEFORMAT(Structure):
	_pack_ = 1
	_fields_ = [
		("wfx", WAVEFORMATEX),
		("wID", c_uint16),
		("fdwFlags", c_uint32),
		("nBlockSize", c_uint16),
		("nFramesPerBlock", c_uint16),
		("nCodecDelay", c_uint16),
	]


class ACMSTREAMHEADER(Structure):
	_fields_ = [
		("cbStruct", c_uint32),
		("fdwStatus", c_uint32),
		("dwUser", c_size_t),
		("pbSrc", c_void_p),
		("cbSrcLength", c_uint32),
		("cbSrcLengthUsed", c_uint32),
		("dwSrcUser", c_size_t),
		("pbDst", c_void_p),
		("cbDstLength", c_uint32),
		("cbDstLengthUsed", c_uint32),
		("dwDstUser", c_size_t),
		("dwReservedDriver", c_uint32 * 15),
	]


def acm_resample_pcm16_mono(pcm_bytes: bytes, src_rate: int, dst_rate: int) -> bytes:
	"""Resample 16-bit mono PCM from src_rate to dst_rate using Windows msacm32.dll."""
	if src_rate == dst_rate or not pcm_bytes:
		return pcm_bytes
	src_fmt = WAVEFORMATEX(1, 1, src_rate, src_rate * 2, 2, 16, 0)
	dst_fmt = WAVEFORMATEX(1, 1, dst_rate, dst_rate * 2, 2, 16, 0)
	has = c_void_p()
	res = _msacm32.acmStreamOpen(byref(has), None, byref(src_fmt), byref(dst_fmt), None, 0, 0, 0)
	if res != 0:
		return pcm_bytes
	src_buf = ctypes.create_string_buffer(pcm_bytes, len(pcm_bytes))
	dst_cap = int(len(pcm_bytes) * (dst_rate / float(src_rate)) * 1.25) + 4096
	dst_cap += dst_cap % 2
	dst_buf = ctypes.create_string_buffer(dst_cap)
	ash = ACMSTREAMHEADER()
	ash.cbStruct = ctypes.sizeof(ACMSTREAMHEADER)
	ash.pbSrc = ctypes.cast(src_buf, c_void_p)
	ash.cbSrcLength = len(pcm_bytes)
	ash.pbDst = ctypes.cast(dst_buf, c_void_p)
	ash.cbDstLength = dst_cap
	_msacm32.acmStreamPrepareHeader(has, byref(ash), 0)
	_msacm32.acmStreamConvert(has, byref(ash), 0)
	out = dst_buf.raw[: ash.cbDstLengthUsed]
	_msacm32.acmStreamUnprepareHeader(has, byref(ash), 0)
	_msacm32.acmStreamClose(has, 0)
	return out


def decode_mp3_24k_to_pcm16_mono(mp3_bytes: bytes, target_samp_rate: int) -> bytes:
	"""Decode 24kHz 48kbps mono MP3 into 16-bit mono PCM at target_samp_rate."""
	if not mp3_bytes:
		return b""
	src_fmt = MPEGLAYER3WAVEFORMAT()
	src_fmt.wfx.wFormatTag = 0x0055  # WAVE_FORMAT_MPEGLAYER3
	src_fmt.wfx.nChannels = 1
	src_fmt.wfx.nSamplesPerSec = 24000
	src_fmt.wfx.nAvgBytesPerSec = 48000 // 8
	src_fmt.wfx.nBlockAlign = 1
	src_fmt.wfx.wBitsPerSample = 0
	src_fmt.wfx.cbSize = 12
	src_fmt.wID = 1  # MPEGLAYER3_ID_MPEG
	src_fmt.fdwFlags = 0
	src_fmt.nBlockSize = 144 * 48000 // 24000
	src_fmt.nFramesPerBlock = 1
	src_fmt.nCodecDelay = 0

	dst_fmt = WAVEFORMATEX(1, 1, 24000, 24000 * 2, 2, 16, 0)
	has = c_void_p()
	res = _msacm32.acmStreamOpen(byref(has), None, byref(src_fmt), byref(dst_fmt), None, 0, 0, 0)
	if res != 0:
		return b""
	src_buf = ctypes.create_string_buffer(mp3_bytes, len(mp3_bytes))
	dst_cap = len(mp3_bytes) * 10 + 48000
	dst_cap += dst_cap % 2
	dst_buf = ctypes.create_string_buffer(dst_cap)
	ash = ACMSTREAMHEADER()
	ash.cbStruct = ctypes.sizeof(ACMSTREAMHEADER)
	ash.pbSrc = ctypes.cast(src_buf, c_void_p)
	ash.cbSrcLength = len(mp3_bytes)
	ash.pbDst = ctypes.cast(dst_buf, c_void_p)
	ash.cbDstLength = dst_cap
	_msacm32.acmStreamPrepareHeader(has, byref(ash), 0)
	_msacm32.acmStreamConvert(has, byref(ash), 0)
	pcm_24k = dst_buf.raw[: ash.cbDstLengthUsed]
	_msacm32.acmStreamUnprepareHeader(has, byref(ash), 0)
	_msacm32.acmStreamClose(has, 0)
	if target_samp_rate != 24000:
		return acm_resample_pcm16_mono(pcm_24k, 24000, target_samp_rate)
	return pcm_24k


def apply_pcm_volume_attenuation(pcm_bytes: bytes, attenuation: float) -> bytes:
	"""Scale 16-bit signed mono PCM samples by attenuation (0.0 .. 1.0)."""
	if not pcm_bytes or attenuation >= 0.99:
		return pcm_bytes
	if attenuation <= 0.001:
		return b"\x00" * len(pcm_bytes)
	count = len(pcm_bytes) // 2
	samples = struct.unpack(f"<{count}h", pcm_bytes[: count * 2])
	scaled = [max(-32768, min(32767, int(s * attenuation))) for s in samples]
	return struct.pack(f"<{count}h", *scaled)


# =====================================================================
# 3. Persistent WebSocket Edge Neural TTS Client + LRU Audio Cache
# =====================================================================

_TRUSTED_CLIENT_TOKEN = "6A5AA1D4EAFF4E9FB37E23D68491D6F4"
_CHROMIUM_FULL_VERSION = "143.0.3650.75"
_CHROMIUM_MAJOR_VERSION = "143"
_SEC_MS_GEC_VERSION = f"2-{_CHROMIUM_FULL_VERSION}"
_USER_AGENT = (
	"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
	f"(KHTML, like Gecko) Chrome/{_CHROMIUM_MAJOR_VERSION}.0.0.0 Safari/537.36 "
	f"Edg/{_CHROMIUM_MAJOR_VERSION}.0.0.0"
)
_WIN_EPOCH = 11644473600
_S_TO_NS = 1e9
_U32_MASK = 0xFFFFFFFF

_SHA256_INITIAL = (
	0x6A09E667, 0xBB67AE85, 0x3C6EF372, 0xA54FF53A,
	0x510E527F, 0x9B05688C, 0x1F83D9AB, 0x5BE0CD19,
)
_SHA256_STATE = (
	0xFD9FBEA2, 0x91243CE7, 0xBE499094, 0xCD2E1E0A,
	0x6C006F49, 0x04BD35AB, 0xFEB0A7E4, 0x03EFFBD2,
)
_SHA256_SCHEDULE = (
	0xEB24BF9E, 0x1558691F, 0xA0C09EE2, 0x0CFA32BA,
	0xA622EE8C, 0xD1DD9491, 0xC0DD25A0, 0xF9E70AB6,
	0xF0C31573, 0x7058CE4E, 0x7188E606, 0x00E5AB33,
	0xD258B060, 0x72766564,
)
_SHA256_ROUND_CONSTANTS = (
	0x428A2F98, 0x71374491, 0xB5C0FBCF, 0xE9B5DBA5, 0x3956C25B, 0x59F111F1, 0x923F82A4, 0xAB1C5ED5,
	0xD807AA98, 0x12835B01, 0x243185BE, 0x550C7DC3, 0x72BE5D74, 0x80DEB1FE, 0x9BDC06A7, 0xC19BF174,
	0xE49B69C1, 0xEFBE4786, 0x0FC19DC6, 0x240CA1CC, 0x2DE92C6F, 0x4A7484AA, 0x5CB0A9DC, 0x76F988DA,
	0x983E5152, 0xA831C66D, 0xB00327C8, 0xBF597FC7, 0xC6E00BF3, 0xD5A79147, 0x06CA6351, 0x14292967,
	0x27B70A85, 0x2E1B2138, 0x4D2C6DFC, 0x53380D13, 0x650A7354, 0x766A0ABB, 0x81C2C92E, 0x92722C85,
	0xA2BFE8A1, 0xA81A664B, 0xC24B8B70, 0xC76C51A3, 0xD192E819, 0xD6990624, 0xF40E3585, 0x106AA070,
	0x19A4C116, 0x1E376C08, 0x2748774C, 0x34B0BCB5, 0x391C0CB3, 0x4ED8AA4A, 0x5B9CCA4F, 0x682E6FF3,
	0x748F82EE, 0x78A5636F, 0x84C87814, 0x8CC70208, 0x90BEFFFA, 0xA4506CEB, 0xBEF9A3F7, 0xC67178F2,
)
_SHA256_ADJUSTMENT = 0xC9DC06A7
_SHA256_BLOCK_CONSTANTS = (
	_SHA256_ROUND_CONSTANTS[:14] + (_SHA256_ADJUSTMENT,) + _SHA256_ROUND_CONSTANTS[15:]
)
_SHA256_SIGMA0_ADJUSTMENT = 0x059C0B80
_SHA256_SIGMA1_ADJUSTMENT = 0x000B92C0
_CS64_COEFFICIENTS = (
	(0xE82E91B1, 0xB32700D0), (0x44DE24C6, 0x88DFF51D), (0x3BEB65BC, 0x29514038),
	(0xC89C5933, 0xB328CBDF), (0x8D1EC211, 0xD405B4D5), (0x314EF5D5, 0x26E55F3C),
	(0xE92491B1, 0x607801C6), (0xF0A5B9D5, 0x82B2C1FB), (0x06064CF3, 0xFA51A3DA),
	(0xDA79FA60, 0x207CC464), (0xBED20560, 0x3C3C74F3), (0x89F9C9F8, 0xD2D14B61),
	(0x35FA38C6, 0xBB04A2C1), (0xCB49E3C6, 0xC5626167),
)
_CS64_FACTOR = 0x82893933
_CS64_ADJUSTMENT0 = 0xF2F90B1A
_CS64_ADJUSTMENT1 = 0x0B1A0000


def _rol16(value: int) -> int:
	value &= _U32_MASK
	return ((value << 16) | (value >> 16)) & _U32_MASK


def _words_le4_even(data: bytes) -> list[int]:
	padded = data + b"\x00" * ((-len(data)) % 4)
	if not padded:
		return []
	words = list(struct.unpack(f"<{len(padded) // 4}I", padded))
	if len(words) % 2:
		words.append(0)
	return words


def _sigma0(value: int) -> int:
	return ((value >> 7) ^ (value << 25) ^ (value >> 18) ^ (value << 14) ^ (value >> 3)) & _U32_MASK


def _sigma1(value: int) -> int:
	return ((value >> 17) ^ (value << 15) ^ (value >> 19) ^ (value << 13) ^ (value >> 10)) & _U32_MASK


def _sha256_rounds(state: tuple[int, ...], words: list[int], first_round: int = 0) -> tuple[int, ...]:
	a, b, c, d, e, f, g, h = state
	mask = _U32_MASK
	constants = _SHA256_BLOCK_CONSTANTS if first_round == 14 else _SHA256_ROUND_CONSTANTS
	for index in range(first_round, 64):
		rot_e = e * 0x100000001
		rot_a = a * 0x100000001
		t1 = (
			h
			+ ((rot_e >> 6) ^ (rot_e >> 11) ^ (rot_e >> 25))
			+ (g ^ (e & (f ^ g)))
			+ constants[index]
			+ words[index]
		)
		t2 = ((rot_a >> 2) ^ (rot_a >> 13) ^ (rot_a >> 22)) + ((a & b) | (c & (a | b)))
		a, b, c, d, e, f, g, h = (t1 + t2) & mask, a, b, c, (d + t1) & mask, e, f, g
	return a, b, c, d, e, f, g, h


def _expand_sha256_schedule(words: list[int], first_word: int = 16) -> None:
	mask = _U32_MASK
	for index in range(first_word, 64):
		x, y = words[index - 2], words[index - 15]
		sigma1 = (x >> 17) ^ (x << 15) ^ (x >> 19) ^ (x << 13) ^ (x >> 10)
		sigma0 = (y >> 7) ^ (y << 25) ^ (y >> 18) ^ (y << 14) ^ (y >> 3)
		words.append((sigma1 + words[index - 7] + sigma0 + words[index - 16]) & mask)


@lru_cache(maxsize=2)
def _sha256_init(data: bytes) -> tuple[int, ...]:
	mask = _U32_MASK
	words = [0] * 14 + [int.from_bytes(data[:3], "big")]
	words.append(int.from_bytes(data[3:7], "big"))
	for index in range(16, 30):
		value = _SHA256_SCHEDULE[index - 16]
		if index - 2 >= 14:
			value += (_sigma1(words[index - 2]) ^ _SHA256_SIGMA1_ADJUSTMENT) if index == 16 else _sigma1(words[index - 2])
		if index - 7 >= 14:
			value += words[index - 7]
		if index - 15 >= 14:
			value += (_sigma0(words[index - 15]) ^ _SHA256_SIGMA0_ADJUSTMENT) if index == 29 else _sigma0(words[index - 15])
		words.append(value & mask)
	words.append(
		(
			_sigma1(words[28])
			+ words[23]
			+ _sigma0(words[15])
			+ words[14]
			+ _SHA256_ADJUSTMENT
			- _SHA256_ROUND_CONSTANTS[14]
		)
		& mask
	)
	_expand_sha256_schedule(words, 31)
	working = _sha256_rounds(_SHA256_STATE, words, 14)
	return tuple((x + y) & mask for x, y in zip(_SHA256_INITIAL, working))


def _sha256_digest(data: bytes) -> bytes:
	mask = _U32_MASK
	length = 57 + len(data)
	padded = data[7:] + b"\x80" + b"\x00" * ((55 - length) % 64)
	padded += struct.pack(">Q", length * 8)
	state = _sha256_init(data[:7])
	for offset in range(0, len(padded), 64):
		words = list(struct.unpack(">16I", padded[offset : offset + 64]))
		_expand_sha256_schedule(words)
		working = _sha256_rounds(state, words)
		state = tuple((x + y) & mask for x, y in zip(state, working))
	return struct.pack(">8I", *state)


def _cs64_digest(data: bytes, digest: bytes) -> tuple[int, int]:
	mask = _U32_MASK
	key_a, key_b = struct.unpack_from("<II", digest)
	key_a |= 1
	key_b |= 1
	factors = ((key_a * _CS64_FACTOR) & mask, (key_b * _CS64_FACTOR) & mask)
	terms = [(coeff * factors[idx % 2]) & mask for idx, (coeff, _) in enumerate(_CS64_COEFFICIENTS)]
	offsets = [off for _, off in _CS64_COEFFICIENTS]
	for idx, word in enumerate(_words_le4_even(b"\x00" + data)):
		term = word * (key_a if idx % 2 == 0 else key_b)
		offset = _rol16(word) * (0xEF0569FB if idx % 2 == 0 else 0xC31713DB)
		if idx == 0:
			term += _CS64_ADJUSTMENT0 * factors[0]
			offset += _CS64_ADJUSTMENT1
		terms.append(term & mask)
		offsets.append(offset & mask)
	swap_acc = swap_last = state = acc = 0
	for idx in range(0, len(terms), 2):
		x, y = terms[idx], terms[idx + 1]
		t = _rol16((offsets[idx] + x) & mask)
		q = (t * 0x76F50F34) & mask
		swap_acc += (_rol16(q) * 0xC3EFEA97 + q) & mask
		t = _rol16((offsets[idx + 1] + y) & mask)
		q = (t * 0x1881CE3C) & mask
		swap_last = (_rol16(q) * 0x35BD1EC9 + q) & mask
		swap_acc = (swap_acc + swap_last) & mask

		state = (state * key_a + x) & mask
		state = (_rol16(state) * 0xCF98B111) & mask
		state = (_rol16(state) * 0x87085B9F) & mask
		state = (_rol16(state) * 0x12CEB96D) & mask
		state = (_rol16(state) * 0x257E1D83) & mask
		acc += state
		t = (state * key_b + y) & mask
		t = (_rol16(t) * 0xA27416F5) & mask
		t = (_rol16(t) * 0xD38396FF) & mask
		state = (_rol16((_rol16(t) * 0x7C932B89) & mask) * 0xBFA49F69) & mask
		acc = (acc + state) & mask
	return swap_last ^ state, swap_acc ^ acc


def _generate_sec_ms_gec() -> str:
	ticks = dt.now(tz.utc).timestamp() + _WIN_EPOCH
	ticks -= ticks % 300
	ticks *= _S_TO_NS / 100
	str_to_hash = f"{ticks:.0f}{_TRUSTED_CLIENT_TOKEN}".encode("ascii")
	digest = _sha256_digest(str_to_hash)
	cs64 = struct.pack("<II", *_cs64_digest(str_to_hash, digest)).hex().upper()
	return f"{cs64}-{digest.hex().upper()}"


_ws_lock = threading.Lock()
_ws_sock: ssl.SSLSocket | None = None
_ws_last_used: float = 0.0
_mp3_cache: OrderedDict[tuple[str, str, str, str], bytes] = OrderedDict()
_MP3_CACHE_MAX = 256


def _close_ws_unlocked() -> None:
	global _ws_sock
	if _ws_sock is not None:
		try:
			_ws_sock.close()
		except Exception:
			pass
		_ws_sock = None


def _send_ws_text_frame(sock: ssl.SSLSocket, msg_str: str) -> None:
	payload = msg_str.encode("utf-8")
	mask_key = os.urandom(4)
	header = bytearray([0x81])
	length = len(payload)
	if length < 126:
		header.append(0x80 | length)
	elif length < 65536:
		header.append(0x80 | 126)
		header.extend(struct.pack(">H", length))
	else:
		header.append(0x80 | 127)
		header.extend(struct.pack(">Q", length))
	header.extend(mask_key)
	masked = bytearray(b ^ mask_key[i % 4] for i, b in enumerate(payload))
	sock.sendall(header + masked)


def _recv_exact_from_sock(sock: ssl.SSLSocket, n: int) -> bytes:
	buf = bytearray()
	while len(buf) < n:
		c = sock.recv(n - len(buf))
		if not c:
			break
		buf.extend(c)
	return bytes(buf)


def _recv_ws_frame_from_sock(sock: ssl.SSLSocket) -> tuple[int | None, bytes]:
	b12 = _recv_exact_from_sock(sock, 2)
	if len(b12) < 2:
		return None, b""
	opcode = b12[0] & 0x0F
	length = b12[1] & 0x7F
	if length == 126:
		length = struct.unpack(">H", _recv_exact_from_sock(sock, 2))[0]
	elif length == 127:
		length = struct.unpack(">Q", _recv_exact_from_sock(sock, 8))[0]
	return opcode, _recv_exact_from_sock(sock, length)


def _get_or_connect_ws_unlocked() -> ssl.SSLSocket:
	global _ws_sock, _ws_last_used
	now = time.time()
	if _ws_sock is not None and (now - _ws_last_used) < 45.0:
		return _ws_sock
	_close_ws_unlocked()

	host = "speech.platform.bing.com"
	port = 443
	conn_id = uuid.uuid4().hex
	gec = _generate_sec_ms_gec()
	path = (
		f"/consumer/speech/synthesize/readaloud/edge/v1"
		f"?TrustedClientToken={_TRUSTED_CLIENT_TOKEN}"
		f"&ConnectionId={conn_id}"
		f"&Sec-MS-GEC={gec}"
		f"&Sec-MS-GEC-Version={_SEC_MS_GEC_VERSION}"
	)
	ctx = ssl.create_default_context()
	raw_sock = socket.create_connection((host, port), timeout=4.0)
	raw_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
	sock = ctx.wrap_socket(raw_sock, server_hostname=host)
	ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
	muid = secrets.token_hex(16).upper()
	req = (
		f"GET {path} HTTP/1.1\r\n"
		f"Host: {host}\r\n"
		"Upgrade: websocket\r\n"
		"Connection: Upgrade\r\n"
		f"Sec-WebSocket-Key: {ws_key}\r\n"
		"Sec-WebSocket-Version: 13\r\n"
		f"User-Agent: {_USER_AGENT}\r\n"
		"Origin: chrome-extension://jdiccldimpdaibmpdkjnbmckianbfold\r\n"
		f"Cookie: muid={muid};\r\n\r\n"
	)
	sock.sendall(req.encode("utf-8"))
	resp = b""
	while b"\r\n\r\n" not in resp:
		chunk = sock.recv(1024)
		if not chunk:
			break
		resp += chunk

	ts = time.strftime("%a %b %d %Y %H:%M:%S GMT+0000 (Coordinated Universal Time)", time.gmtime())
	cfg_msg = (
		f"X-Timestamp:{ts}\r\n"
		"Content-Type:application/json; charset=utf-8\r\n"
		"Path:speech.config\r\n\r\n"
		'{"context":{"synthesis":{"audio":{"metadataoptions":{'
		'"sentenceBoundaryEnabled":"true","wordBoundaryEnabled":"false"'
		'},"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}\r\n'
	)
	_send_ws_text_frame(sock, cfg_msg)
	_ws_sock = sock
	_ws_last_used = time.time()
	return sock


def warmup_natural_voice_ws() -> None:
	"""Pre-warm the persistent Edge TTS WebSocket connection in a background daemon thread."""
	def _worker() -> None:
		try:
			with _ws_lock:
				_get_or_connect_ws_unlocked()
		except Exception:
			pass

	threading.Thread(target=_worker, daemon=True).start()


def synthesize_natural_voice_pcm(
	text: str,
	voice_short: str,
	target_samp_rate: int,
	rate_percent: int = 50,
	pitch_percent: int = 50,
	attenuation: float = 1.0,
	is_speaking_fn: Callable[[], bool] | None = None,
) -> bytes:
	"""Synthesize text using Microsoft Edge Neural Natural Voice into 16-bit mono PCM with persistent socket & LRU cache."""
	global _ws_last_used
	clean_text = "".join(
		" " if (0 <= ord(ch) <= 8 or 11 <= ord(ch) <= 12 or 14 <= ord(ch) <= 31) else ch
		for ch in text
	).strip()
	if not clean_text:
		return b""

	parts = voice_short.split("-")
	if len(parts) >= 3:
		voice_full = f"Microsoft Server Speech Text to Speech Voice ({parts[0]}-{parts[1]}, {'-'.join(parts[2:])})"
	else:
		voice_full = voice_short

	rate_delta = int((rate_percent - 50) * 1.6)
	rate_str = f"{rate_delta:+d}%"
	pitch_delta = int((pitch_percent - 50) * 0.8)
	pitch_str = f"{pitch_delta:+d}Hz"

	cache_key = (clean_text, voice_full, rate_str, pitch_str)
	if cache_key in _mp3_cache:
		mp3_data = _mp3_cache[cache_key]
		_mp3_cache.move_to_end(cache_key)
		pcm = decode_mp3_24k_to_pcm16_mono(mp3_data, target_samp_rate)
		return apply_pcm_volume_attenuation(pcm, attenuation)

	mp3_bytes = bytearray()
	with _ws_lock:
		for attempt in range(2):
			try:
				sock = _get_or_connect_ws_unlocked()
				ts = time.strftime("%a %b %d %Y %H:%M:%S GMT+0000 (Coordinated Universal Time)", time.gmtime())
				ssml = (
					"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='en-US'>"
					f"<voice name='{voice_full}'>"
					f"<prosody pitch='{pitch_str}' rate='{rate_str}' volume='+0%'>"
					f"{escape(clean_text)}"
					"</prosody></voice></speak>"
				)
				ssml_msg = (
					f"X-RequestId:{uuid.uuid4().hex}\r\n"
					"Content-Type:application/ssml+xml\r\n"
					f"X-Timestamp:{ts}Z\r\n"
					f"Path:ssml\r\n\r\n{ssml}"
				)
				_send_ws_text_frame(sock, ssml_msg)

				mp3_bytes.clear()
				aborted = False
				while True:
					if is_speaking_fn is not None and not is_speaking_fn():
						aborted = True
						break
					opcode, data = _recv_ws_frame_from_sock(sock)
					if opcode == 2:
						if len(data) >= 2:
							hdr_len = int.from_bytes(data[:2], "big")
							hdr = data[2 : 2 + hdr_len]
							if b"Path:audio" in hdr:
								mp3_bytes.extend(data[2 + hdr_len :])
					elif opcode == 9:  # Ping
						# Send Pong
						pong_hdr = bytearray([0x8A, 0x80 | len(data)]) + os.urandom(4)
						sock.sendall(pong_hdr)
					elif opcode == 1 and b"turn.end" in data:
						_ws_last_used = time.time()
						break
					elif opcode is None or opcode == 8:
						_close_ws_unlocked()
						break
				if aborted:
					# Socket still has unread frames for this turn; close so next turn gets a clean socket
					_close_ws_unlocked()
					return b""
				if mp3_bytes:
					break
			except Exception:
				_close_ws_unlocked()

	if not mp3_bytes:
		return b""

	mp3_raw = bytes(mp3_bytes)
	if len(clean_text) <= 120:
		_mp3_cache[cache_key] = mp3_raw
		if len(_mp3_cache) > _MP3_CACHE_MAX:
			_mp3_cache.popitem(last=False)

	pcm = decode_mp3_24k_to_pcm16_mono(mp3_raw, target_samp_rate)
	return apply_pcm_volume_attenuation(pcm, attenuation)


# =====================================================================
# 4. Windows OneCore Engine Bridge (SAPI.SpObjectTokenCategory + SpMemoryStream)
# =====================================================================

_SAPI_FORMAT_BY_RATE: dict[int, int] = {
	16000: 18,  # SAFT16kHz16BitMono
	22050: 22,  # SAFT22kHz16BitMono
	24000: 26,  # SAFT24kHz16BitMono
	32000: 30,  # SAFT32kHz16BitMono
	44100: 34,  # SAFT44kHz16BitMono
	48000: 38,  # SAFT48kHz16BitMono
}


def synthesize_onecore_pcm(
	text: str,
	lang_code: str,
	jtalk_voice_id: str,
	dialect: str,
	target_samp_rate: int,
	rate_percent: int = 50,
	pitch_percent: int = 50,
	attenuation: float = 1.0,
) -> bytes:
	"""Synthesize text using Windows OneCore voices into 16-bit mono PCM at target_samp_rate."""
	clean_text = text.strip()
	if not clean_text:
		return b""
	try:
		import comtypes
		import comtypes.client

		comtypes.CoInitialize()
		cat = comtypes.client.CreateObject("SAPI.SpObjectTokenCategory")
		cat.SetId(r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices", False)
		tokens = cat.EnumerateTokens()

		is_japanese = lang_code.startswith("ja")
		prefs = (
			ONECORE_VOICE_PREFS_JA.get(jtalk_voice_id, ["Haruka", "Ayumi", "Ichiro", "Sayaka"])
			if is_japanese
			else ONECORE_VOICE_PREFS_EN.get(dialect.lower(), ["Catherine", "Zira", "Hazel", "David"])
		)

		selected_token = None
		token_list = []
		for i in range(tokens.Count):
			t = tokens.Item(i)
			desc = str(t.GetDescription())
			token_list.append((t, desc))

		for pref_name in prefs:
			for t, desc in token_list:
				if pref_name.lower() in desc.lower():
					selected_token = t
					break
			if selected_token is not None:
				break

		if selected_token is None and token_list:
			selected_token = token_list[0][0]
		if selected_token is None:
			return b""

		voice = comtypes.client.CreateObject("SAPI.SpVoice")
		voice.Voice = selected_token
		sapi_rate = max(-10, min(10, int((rate_percent - 50) / 5)))
		voice.Rate = sapi_rate
		voice.Volume = max(0, min(100, int(attenuation * 100)))

		stream = comtypes.client.CreateObject("SAPI.SpMemoryStream")
		sapi_fmt = _SAPI_FORMAT_BY_RATE.get(target_samp_rate, 38)
		stream.Format.Type = sapi_fmt
		voice.AudioOutputStream = stream

		pitch_xml = max(-10, min(10, int((pitch_percent - 50) / 5)))
		xml_text = f'<pitch absmiddle="{pitch_xml}">{escape(clean_text)}</pitch>'
		voice.Speak(xml_text, 8)
		data = stream.GetData()
		if not data:
			return b""
		raw_pcm = bytes(data)
		if target_samp_rate not in _SAPI_FORMAT_BY_RATE:
			return acm_resample_pcm16_mono(raw_pcm, 48000, target_samp_rate)
		return raw_pcm
	except Exception:
		return b""


# =====================================================================
# 5. Explicit eSpeak-NG Engine Bridge with Chinese Coexistence (jtalk_espeak.dll)
# =====================================================================

_espeak_lock = threading.Lock()
_espeak_lib: Any = None
_espeak_samp_rate: int = 22050
_espeak_pcm_buf = bytearray()
_espeak_cb_ref: Any = None


def _ensure_espeak_initialized() -> bool:
	global _espeak_lib, _espeak_samp_rate, _espeak_cb_ref
	if _espeak_lib is not None:
		return True
	try:
		import shutil
		import sys

		nvda_dir = os.path.dirname(os.path.abspath(sys.executable))
		if not os.path.isdir(os.path.join(nvda_dir, "synthDrivers")):
			nvda_dir = r"C:\Program Files\NVDA"
		synth_dir = os.path.join(nvda_dir, "synthDrivers")
		if os.path.isdir(nvda_dir):
			os.add_dll_directory(nvda_dir)
		if os.path.isdir(synth_dir):
			os.add_dll_directory(synth_dir)
		here = os.path.dirname(os.path.abspath(__file__))
		dll_path = os.path.join(here, "jtalk_espeak.dll")
		src_espeak = os.path.join(synth_dir, "espeak.dll")
		if not os.path.isfile(dll_path) and os.path.isfile(src_espeak):
			try:
				shutil.copy2(src_espeak, dll_path)
			except Exception:
				dll_path = src_espeak
		elif not os.path.isfile(dll_path):
			dll_path = src_espeak
		lib = ctypes.cdll.LoadLibrary(dll_path)
		sr = lib.espeak_Initialize(2, 300, synth_dir.encode("utf-8"), 0)
		if sr > 0:
			_espeak_samp_rate = sr

		SYNTH_CB = CFUNCTYPE(c_int, POINTER(c_short), c_int, c_void_p)

		def _cb(wav, numsamples, events):
			if wav and numsamples > 0:
				_espeak_pcm_buf.extend(ctypes.string_at(wav, numsamples * 2))
			return 0

		_espeak_cb_ref = SYNTH_CB(_cb)
		lib.espeak_SetSynthCallback(_espeak_cb_ref)
		_espeak_lib = lib
		return True
	except Exception:
		return False


def synthesize_espeak_pcm(
	text: str,
	lang_code: str,
	dialect: str,
	target_samp_rate: int,
	rate_percent: int = 50,
	pitch_percent: int = 50,
	attenuation: float = 1.0,
) -> bytes:
	"""Synthesize text using eSpeak-NG into 16-bit mono PCM at target_samp_rate.
	Coexists with Chinese (`cmn` / `yue`), Japanese (`ja`), English dialects, and Unicode scripts!
	"""
	clean_text = text.strip()
	if not clean_text:
		return b""
	with _espeak_lock:
		if not _ensure_espeak_initialized() or _espeak_lib is None:
			return b""
		_espeak_pcm_buf.clear()
		lc = lang_code.lower()
		if lc == "en":
			voice_name = ESPEAK_VOICE_MAP.get(dialect.lower(), "gmw/en")
		elif lc.startswith("zh"):
			voice_name = ESPEAK_VOICE_MAP.get(lc, "cmn")
		elif lc == "ja":
			voice_name = "ja"
		else:
			voice_name = ESPEAK_VOICE_MAP.get(lc, "gmw/en")

		rv = _espeak_lib.espeak_SetVoiceByName(voice_name.encode("ascii"))
		if rv != 0:
			# Fallback so eSpeak NEVER stays stuck on a previous voice (such as 'cmn' Chinese)!
			fallback_voice = b"ja" if lc == "ja" else (b"cmn" if lc.startswith("zh") else b"en")
			if _espeak_lib.espeak_SetVoiceByName(fallback_voice) != 0:
				_espeak_lib.espeak_SetVoiceByName(b"en-US")
		wpm = int(80 + (rate_percent / 100.0) * 320)
		vol = max(0, min(200, int(attenuation * 100)))
		_espeak_lib.espeak_SetParameter(1, wpm, 0)
		_espeak_lib.espeak_SetParameter(2, vol, 0)
		_espeak_lib.espeak_SetParameter(3, int(pitch_percent), 0)
		utf8_bytes = clean_text.encode("utf-8")
		_espeak_lib.espeak_Synth(utf8_bytes, len(utf8_bytes) + 1, 0, 0, 0, 1, None, None)
		raw_pcm = bytes(_espeak_pcm_buf)
		_espeak_pcm_buf.clear()
	if not raw_pcm:
		return b""
	return acm_resample_pcm16_mono(raw_pcm, _espeak_samp_rate, target_samp_rate)
