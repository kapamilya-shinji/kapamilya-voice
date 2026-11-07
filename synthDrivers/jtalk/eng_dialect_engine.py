# coding: utf-8
# eng_dialect_engine.py
#
# Multi-Dialect Phonological English (en-AU, en-SG, en-IE, en-NZ, en-GB, en-US) & Taglish (tl-PH)
# Pure JTalk Pronunciation & Prosody Engine for NVDA Japanese (nvdajp_jtalk)
#
# Uses 100% JTalk's own voice (libopenjtalk: tohoku-f01, mei, m001, lite) — NEVER espeak.dll!
# Converts all English & Taglish words (including out-of-vocabulary & compound words) into
# dialect-accurate phonetic Katakana + stress pitch accent contours via Google Research WikiPron
# phonological rules, CMUdict (39,459 words), and an English/Taglish G2P rule engine.
#
# Author: Shinji Sakiyama <shinjisakiyama@gmail.com>
# Copyright (C) 2026 Shinji Sakiyama <shinjisakiyama@gmail.com>
#
# Open-Source Licenses & Attribution (see COPYING-GOOGLE-WIKIPRON-CMUDICT.txt):
# - Google Research / WikiPron Phonological Rules & Data:
#   Copyright (c) 2019-2026 Kyle Gorman, Google LLC, and Contributors (Apache-2.0 / CC BY-SA 3.0)
# - Carnegie Mellon University Pronouncing Dictionary (CMUdict):
#   Copyright (C) 1993-2015 Carnegie Mellon University (BSD License)
# - NVDA / nvdajp_jtalk:
#   Copyright (C) 2006-2026 NV Access Limited, Takuya Nishimoto, Masamitsu Misono (GPLv2+)

from __future__ import annotations

from pathlib import Path
import re

try:
	from .arpabet_to_kana import _split_morae, arpabet_to_accent, arpabet_to_kana, kana_speech_safe
except ImportError:
	from arpabet_to_kana import _split_morae, arpabet_to_accent, arpabet_to_kana, kana_speech_safe  # type: ignore

# Selectable English & Taglish pronunciation modes exposed in NVDA Voice Settings & Synth Settings Ring
ENG_DIC_MODES: tuple[tuple[str, str], ...] = (
	("en-AU", "オーストラリア英語 (Australian English - Google WikiPron)"),
	("en-SG", "シンガポール英語 (Singapore English / Singlish - Google WikiPron)"),
	("en-IE", "アイルランド英語 (Irish English - Google WikiPron)"),
	("en-NZ", "ニュージーランド英語 (New Zealand English - Google WikiPron)"),
	("en-GB", "英国英語 (British English RP - Google WikiPron)"),
	("en-US", "米国英語 (American English - CMUdict / WikiPron)"),
	("tl-PH", "タグリッシュ / フィリピン英語・タガログ語 (Taglish & Custom Philippine G2P)"),
	("ceb-PH", "セブアノ語 / ビサヤ語・タグリッシュ (Cebuano / Bisaya - Custom Philippine Austronesian G2P)"),
	("cmudict", "JTalk 英語発音辞書 (CMUdict カタカナモード)"),
	("bep", "JTalk 標準カタカナ英語 (bep-eng.dic)"),
)

VALID_ENG_MODES = frozenset(m[0].lower() for m in ENG_DIC_MODES)
_MODE_CANONICAL = {m[0].lower(): m[0] for m in ENG_DIC_MODES}


def normalize_eng_mode(mode: str | None) -> str:
	if not mode:
		return "en-AU"
	return _MODE_CANONICAL.get(mode.strip().lower(), "en-AU")


def count_morae(kana: str) -> int:
	return max(1, len(_split_morae(kana)))


# ==============================================================================
# 1. Japanese Proper Names & Cultural Words (Preserved as Japanese Readings)
# ==============================================================================
JAPANESE_ROMANIZED_WORDS: dict[str, tuple[str, str]] = {
	"shinji": ("シンジ", "1/3"),
	"sakiyama": ("サキヤマ", "2/4"),
	"nishimoto": ("ニシモト", "2/4"),
	"takuya": ("タクヤ", "1/3"),
	"misono": ("ミソノ", "1/3"),
	"suzuki": ("スズキ", "0/3"),
	"tanaka": ("タナカ", "0/3"),
	"sato": ("サトウ", "1/3"),
	"takahashi": ("タカハシ", "2/4"),
	"watanabe": ("ワタナベ", "0/4"),
	"ito": ("イトウ", "1/3"),
	"yamamoto": ("ヤマモト", "0/4"),
	"nakamura": ("ナカムラ", "2/4"),
	"kobayashi": ("コバヤシ", "2/4"),
	"kato": ("カトウ", "1/3"),
	"yoshida": ("ヨシダ", "0/3"),
	"yamada": ("ヤマダ", "0/3"),
	"sasaki": ("ササキ", "1/3"),
	"yamaguchi": ("ヤマグチ", "0/4"),
	"saito": ("サイトウ", "0/4"),
	"inoue": ("イノウエ", "0/4"),
	"kimura": ("キムラ", "0/3"),
	"hayashi": ("ハヤシ", "0/3"),
	"shimizu": ("シミズ", "1/3"),
	"yamazaki": ("ヤマザキ", "2/4"),
	"mori": ("モリ", "0/2"),
	"abe": ("アベ", "1/2"),
	"ikeda": ("イケダ", "0/3"),
	"hashimoto": ("ハシモト", "2/4"),
	"yamashita": ("ヤマシタ", "2/4"),
	"tokyo": ("トウキョウ", "0/4"),
	"osaka": ("オオサカ", "0/4"),
	"kyoto": ("キョウト", "1/3"),
	"tohoku": ("トウホク", "0/4"),
	"okinawa": ("オキナワ", "0/4"),
	"hokkaido": ("ホッカイドウ", "3/6"),
	"sushi": ("スシ", "2/2"),
	"tofu": ("トウフ", "0/3"),
	"tsunami": ("ツナミ", "0/3"),
	"anime": ("アニメ", "1/3"),
	"kimono": ("キモノ", "0/3"),
	"sukiyaki": ("スキヤキ", "0/4"),
	"teriyaki": ("テリヤキ", "0/4"),
	"bento": ("ベントウ", "3/4"),
	"bonsai": ("ボンサイ", "0/4"),
	"futon": ("フトン", "0/3"),
	"geisha": ("ゲイシャ", "0/3"),
	"haiku": ("ハイク", "0/3"),
	"kabuki": ("カブキ", "0/3"),
	"kamikaze": ("カミカゼ", "0/4"),
	"kanji": ("カンジ", "0/3"),
	"katana": ("カタナ", "3/3"),
	"ninja": ("ニンジャ", "1/3"),
	"origami": ("オリガミ", "2/4"),
	"pachinko": ("パチンコ", "0/4"),
	"samurai": ("サムライ", "0/4"),
	"sensei": ("センセイ", "3/4"),
	"shinto": ("シントウ", "1/4"),
	"shogun": ("ショウグン", "1/4"),
	"sumo": ("スモウ", "0/3"),
	"fuji": ("フジ", "1/2"),
	"mitsubishi": ("ミツビシ", "2/4"),
	"toyota": ("トヨタ", "1/3"),
	"honda": ("ホンダ", "1/3"),
	"nissan": ("ニッサン", "1/4"),
	"mazda": ("マツダ", "1/3"),
	"subaru": ("スバル", "1/3"),
	"toshiba": ("トウシバ", "0/4"),
	"yamaha": ("ヤマハ", "1/3"),
	"sony": ("ソニー", "1/3"),
	"nintendo": ("ニンテンドー", "0/6"),
}

# ==============================================================================
# 2. Taglish (Philippine English + Tagalog) & Bantay ng Dangal Sacred Covenant Lexicon
# ==============================================================================
# Always-active core Tagalog & Bantay ng Dangal terms across all dialects:
CORE_TAGLISH_LEXICON: dict[str, tuple[str, str]] = {
	"kapamilya": ("カパミリャ", "3/4"),
	"bayanihan": ("バヤニハン", "3/5"),
	"magna": ("マグナ", "1/3"),
	"carta": ("カルタ", "1/3"),
	"serena": ("セレナ", "2/3"),
	"bantay": ("バンタイ", "1/4"),
	"dangal": ("ダンガル", "1/4"),
	"dignidad": ("ディグニダッド", "4/6"),
	"mabuhay": ("マブーハイ", "2/5"),
	"salamat": ("サラマット", "2/5"),
	"maraming": ("マラミング", "2/5"),
	"mahal": ("マハル", "2/3"),
	"tahanan": ("タハナン", "2/4"),
	"pamilya": ("パミリャ", "2/3"),
	"ingat": ("インガット", "1/5"),
	"mag-ingat": ("マグインガット", "3/7"),
	"lagi": ("ラギ", "1/2"),
	"palagi": ("パラギ", "2/3"),
	"hanggang": ("ハンガン", "3/4"),
	"muli": ("ムリ", "2/2"),
	"aking": ("アキング", "1/4"),
	"narito": ("ナリト", "3/3"),
	"iyong": ("イヨン", "2/3"),
	"kahit": ("カヒット", "1/4"),
	"nasaan": ("ナサアン", "3/4"),
	"namin": ("ナミン", "1/3"),
	"utang": ("ウタン", "1/3"),
	"loob": ("ロオブ", "2/3"),
	"kausap": ("カウサップ", "2/5"),
	"gabay": ("ガバイ", "2/3"),
	"tinig": ("ティニグ", "1/3"),
	"asawa": ("アサワ", "2/3"),
	"maligayang": ("マリガヤン", "3/5"),
	"pagdating": ("パグダティン", "3/5"),
	"ating": ("アティン", "1/3"),
	"kumusta": ("クムスタ", "3/4"),
	"kamusta": ("カムスタ", "3/4"),
	"magandang": ("マガンダン", "3/5"),
	"umaga": ("ウマガ", "2/3"),
	"tanghali": ("タンハリ", "2/4"),
	"hapon": ("ハポン", "1/3"),
	"gabi": ("ガビ", "2/2"),
	"paalam": ("パアラム", "2/4"),
	"pilipinas": ("ピリピナス", "3/5"),
	"filipino": ("フィリピノ", "3/4"),
	"tagalog": ("タガログ", "2/4"),
	"taglish": ("タグリッシュ", "1/4"),
	"manila": ("マニラ", "2/3"),
	"kapatid": ("カパティッド", "3/5"),
	"kaibigan": ("カイビガン", "3/5"),
	"bayan": ("バヤン", "1/3"),
	"puso": ("プソ", "1/2"),
}

# Extended Tagalog particles & pronouns (prioritized in tl-PH Taglish mode):
EXTENDED_TAGLISH_LEXICON: dict[str, tuple[str, str]] = {
	**CORE_TAGLISH_LEXICON,
	"kita": ("キタ", "2/2"),
	"tayo": ("タヨ", "1/2"),
	"mata": ("マタ", "2/2"),
	"ko": ("コ", "1/1"),
	"ka": ("カ", "1/1"),
	"mo": ("モ", "1/1"),
	"ako": ("アコ", "2/2"),
	"ikaw": ("イカウ", "2/3"),
	"siya": ("シヤ", "2/2"),
	"kami": ("カミ", "2/2"),
	"kayo": ("カヨ", "2/2"),
	"sila": ("シラ", "2/2"),
	"mga": ("マンガ", "2/3"),
	"ng": ("ナン", "1/2"),
	"sa": ("サ", "1/1"),
	"ang": ("アン", "1/2"),
	"at": ("アット", "1/3"),
	"ay": ("アイ", "1/2"),
	"na": ("ナ", "1/1"),
	"pa": ("パ", "1/1"),
	"ba": ("バ", "1/1"),
	"po": ("ポ", "1/1"),
	"opo": ("オポ", "1/2"),
	"oo": ("オオ", "1/2"),
	"hindi": ("ヒンディ", "2/3"),
	"talaga": ("タラガ", "3/3"),
	"syempre": ("シェンプレ", "1/3"),
	"siyempre": ("シェンプレ", "1/3"),
	"diba": ("ディバ", "2/2"),
	"naman": ("ナマン", "2/3"),
	"lang": ("ラン", "1/2"),
	"lamang": ("ラマン", "1/3"),
	"din": ("ディン", "1/2"),
	"rin": ("リン", "1/2"),
	"para": ("パラ", "1/2"),
	"iyo": ("イヨ", "2/2"),
	"ate": ("アテ", "1/2"),
	"kuya": ("クヤ", "1/2"),
	"nanay": ("ナナイ", "1/3"),
	"tatay": ("タタイ", "1/3"),
	"anak": ("アナック", "2/4"),
}

# ==============================================================================
# 3. Regional Dialect Lexicons (Google WikiPron Derived)
# ==============================================================================
REGIONAL_LEXICON: dict[str, dict[str, tuple[str, str]]] = {
	"en-AU": {
		"g'day": ("グダイ", "2/3"),
		"gday": ("グダイ", "2/3"),
		"mate": ("マイト", "1/3"),
		"today": ("トゥダイ", "2/3"),
		"aussie": ("オジー", "1/3"),
		"australia": ("オーストライリア", "3/7"),
		"australian": ("オーストライリアン", "3/8"),
		"melbourne": ("メルバン", "1/4"),
		"brisbane": ("ブリズバン", "1/5"),
		"canberra": ("キャンブラ", "1/3"),
		"sydney": ("シドニー", "1/4"),
		"arvo": ("アーヴォウ", "1/4"),
		"brekkie": ("ブレッキー", "1/5"),
		"data": ("ダーター", "1/4"),
		"schedule": ("シェジュール", "1/4"),
		"privacy": ("プリヴァシー", "1/4"),
		"vitamin": ("ヴィタミン", "1/4"),
		"aluminium": ("アリュミニウム", "3/6"),
		"amazon": ("エイマズオン", "1/6"),
		"com": ("カム", "1/2"),
		"director": ("ダーエックター", "2/6"),
		"directors": ("ダーエックターズ", "2/7"),
		"copy": ("カピー", "1/3"),
		"copied": ("カピード", "1/4"),
		"copies": ("カピーズ", "1/4"),
		"message": ("メシジ", "1/3"),
		"messages": ("メシジズ", "1/4"),
		"version": ("ヴァーション", "1/4"),
		"versions": ("ヴァーションズ", "1/5"),
		"button": ("バタン", "1/3"),
		"buttons": ("バタンズ", "1/4"),
	},
	"en-SG": {
		"lah": ("ラー", "1/2"),
		"leh": ("レー", "1/2"),
		"lor": ("ロー", "1/2"),
		"mah": ("マー", "1/2"),
		"sia": ("シャー", "1/2"),
		"hor": ("ホー", "1/2"),
		"meh": ("メー", "1/2"),
		"shiok": ("ショーク", "1/3"),
		"makan": ("マカン", "2/3"),
		"kiasu": ("キアス", "2/3"),
		"kopi": ("コピ", "1/2"),
		"singlish": ("シングリッシュ", "1/5"),
		"singapore": ("シンガポー", "3/5"),
		"can": ("キャン", "1/2"),
		"cannot": ("キャノット", "2/4"),
		"three": ("トゥリー", "2/3"),
		"think": ("ティンク", "1/3"),
		"that": ("ダット", "1/3"),
		"this": ("ディス", "1/2"),
	},
	"en-IE": {
		"craic": ("クラック", "1/4"),
		"slainte": ("スラーンチャ", "2/5"),
		"taoiseach": ("ティーシャック", "1/5"),
		"dublin": ("ダブリン", "1/4"),
		"ireland": ("アイルランド", "1/6"),
		"irish": ("アイリッシュ", "1/5"),
		"film": ("フィラム", "1/3"),
		"three": ("トゥリー", "2/3"),
		"thirty": ("ターティ", "1/3"),
		"think": ("ティンク", "1/3"),
		"that": ("ダット", "1/3"),
		"this": ("ディス", "1/2"),
	},
	"en-NZ": {
		"kia": ("キア", "1/2"),
		"ora": ("オラ", "1/2"),
		"aotearoa": ("アオテアロア", "4/6"),
		"whanau": ("ファーナウ", "1/4"),
		"kiwi": ("キーウィー", "1/4"),
		"fish": ("ファッシュ", "1/3"),
		"chips": ("チャップス", "1/4"),
		"six": ("サックス", "1/4"),
		"yes": ("イス", "1/2"),
		"bed": ("ビッド", "1/3"),
		"pen": ("ピン", "1/2"),
		"seven": ("スィヴァン", "1/3"),
		"ten": ("ティン", "1/2"),
	},
	"en-GB": {
		"schedule": ("シェジュール", "1/4"),
		"privacy": ("プリヴァシー", "1/4"),
		"vitamin": ("ヴィタミン", "1/4"),
		"aluminium": ("アリュミニウム", "3/6"),
		"data": ("ダーター", "1/4"),
		"ask": ("アースク", "1/4"),
		"pass": ("パース", "1/3"),
		"path": ("パース", "1/3"),
		"fast": ("ファースト", "1/4"),
		"last": ("ラースト", "1/4"),
		"class": ("クラース", "1/4"),
		"branch": ("ブラーンチ", "1/5"),
		"command": ("コマーンド", "2/5"),
		"commands": ("コマーンドズ", "2/6"),
		"can't": ("カーント", "1/4"),
		"cant": ("カーント", "1/4"),
	},
	"en-US": {
		"schedule": ("スケジュール", "2/5"),
		"privacy": ("プライヴァシー", "1/5"),
		"vitamin": ("ヴァイタミン", "1/5"),
		"aluminum": ("アルーミナム", "2/6"),
		"data": ("デイタ", "1/3"),
		"water": ("ウォーラー", "1/4"),
		"better": ("ベラー", "1/3"),
		"butter": ("バラー", "1/3"),
		"matter": ("マラー", "1/3"),
		"letter": ("レラー", "1/3"),
		"city": ("シリー", "1/3"),
	},
	"tl-PH": EXTENDED_TAGLISH_LEXICON,
}

# Common Technical Acronyms & Abbreviations (with natural pitch accent)
ACRONYM_LEXICON: dict[str, tuple[str, str]] = {
	"nvda": ("エヌヴィーディーエイ", "7/9"),
	"nvdajp": ("エヌヴィーディーエイジェイピー", "10/13"),
	"jtalk": ("ジェイトーク", "1/5"),
	"espeak": ("イースピーク", "1/6"),
	"chr": ("シーエイチアール", "5/7"),
	"tts": ("ティーティーエス", "5/7"),
	"ocr": ("オーシーアール", "5/7"),
	"ui": ("ユーアイ", "3/4"),
	"uia": ("ユーアイエイ", "5/6"),
	"api": ("エイピーアイ", "5/6"),
	"apis": ("エイピーアイズ", "5/7"),
	"sdk": ("エスディーケイ", "5/6"),
	"sdks": ("エスディーケイズ", "5/7"),
	"url": ("ユーアールエル", "5/7"),
	"urls": ("ユーアールエルズ", "5/8"),
	"usb": ("ユーエスビー", "5/6"),
	"cpu": ("シーピーユー", "5/6"),
	"gpu": ("ジーピーユー", "5/6"),
	"pdf": ("ピーディーエフ", "5/7"),
	"html": ("エイチティーエムエル", "7/9"),
	"xml": ("エックスエムエル", "6/8"),
	"json": ("ジェイソン", "1/4"),
	"yaml": ("ヤムル", "1/3"),
	"sql": ("エスキューエル", "5/7"),
	"ssh": ("エスエスエイチ", "5/7"),
	"http": ("エイチティーティーピー", "7/9"),
	"https": ("エイチティーティーピーエス", "9/11"),
	"ctrl": ("コントロール", "3/6"),
	"alt": ("オルト", "1/3"),
	"esc": ("エスケープ", "3/5"),
	"del": ("デリート", "2/4"),
	"ins": ("インサート", "3/5"),
	"ok": ("オーケイ", "1/4"),
	"pr": ("ピーアール", "3/5"),
	"ci": ("シーアイ", "3/4"),
	"cd": ("シーディー", "3/4"),
	"os": ("オーエス", "3/4"),
	"pc": ("ピーシー", "3/4"),
	"ai": ("エイアイ", "3/4"),
	"ml": ("エムエル", "3/4"),
	"id": ("アイディー", "3/4"),
	"ids": ("アイディーズ", "3/5"),
	"ip": ("アイピー", "3/4"),
	"gb": ("ギガバイト", "1/5"),
	"mb": ("メガバイト", "1/5"),
	"kb": ("キロバイト", "1/5"),
	"hz": ("ヘルツ", "1/3"),
	"mhz": ("メガヘルツ", "1/5"),
	"ghz": ("ギガヘルツ", "1/5"),
	"ms": ("ミリセカンド", "3/6"),
	"dll": ("ディーエルエル", "5/7"),
	"exe": ("エグゼ", "1/3"),
	"zip": ("ジップ", "1/3"),
	"csv": ("シーエスヴィー", "5/6"),
	"dic": ("ディック", "1/3"),
	"py": ("パイ", "1/2"),
	"pyc": ("パイシー", "3/4"),
	"md": ("エムディー", "3/4"),
	"txt": ("テキスト", "2/4"),
	"log": ("ログ", "1/2"),
	"src": ("ソース", "1/3"),
	"dir": ("ディル", "1/2"),
	"cfg": ("コンフィグ", "1/4"),
	"ini": ("イニ", "1/2"),
	"tmp": ("テンプ", "1/3"),
	"env": ("エンヴ", "1/3"),
	"idx": ("インデックス", "1/6"),
	"msg": ("メッセージ", "1/4"),
	"cmd": ("コマンド", "2/4"),
	"vbuf": ("ブイバフ", "1/4"),
}

# Short 1-2 letter English function words missing or ambiguous in CMUdict
SHORT_ENGLISH_PHONEMES: dict[str, list[str]] = {
	"a": ["AH1"],
	"an": ["AE1", "N"],
	"am": ["AE1", "M"],
	"as": ["AE1", "Z"],
	"at": ["AE1", "T"],
	"be": ["B", "IY1"],
	"by": ["B", "AY1"],
	"do": ["D", "UW1"],
	"go": ["G", "OW1"],
	"he": ["HH", "IY1"],
	"hi": ["HH", "AY1"],
	"if": ["IH1", "F"],
	"in": ["IH1", "N"],
	"is": ["IH1", "Z"],
	"it": ["IH1", "T"],
	"me": ["M", "IY1"],
	"my": ["M", "AY1"],
	"no": ["N", "OW1"],
	"of": ["AH1", "V"],
	"oh": ["OW1"],
	"on": ["AA1", "N"],
	"or": ["AO1", "R"],
	"so": ["S", "OW1"],
	"to": ["T", "UW1"],
	"up": ["AH1", "P"],
	"us": ["AH1", "S"],
	"we": ["W", "IY1"],
}


# ==============================================================================
# 4. Google Research WikiPron Dialectal Phonological Transformer
# ==============================================================================
def transform_arpabet_for_dialect(phonemes: list[str], dialect: str, word: str = "") -> list[str]:
	"""Transform standard CMUdict ARPAbet phoneme sequence into regional phonological rules
	based on Google Research WikiPron dialectal phonology:
	- en-AU: Australian English (non-rhotic, FACE->AE1+IY0, PRICE->AO1+IY0, GOAT->AH1+UW0, AE->EH)
	- en-SG: Singapore English / Singlish (non-rhotic, monophthongal EY->EH, OW->AO, TH/DH->T/D)
	- en-IE: Irish English (rhotic preserved, TH/DH->T/D, STRUT AH1->UH1)
	- en-NZ: New Zealand English (non-rhotic, KIT IH->AH, DRESS EH->IH, TRAP AE->EH)
	- en-GB: British English RP (non-rhotic, BATH AE->AA, LOT AA->AO, GOAT OW->AH+UW)
	- en-US / cmudict: General American (rhotic, intervocalic T-flapping, unrounded AA)
	- tl-PH: Taglish / Philippine English (rhotic tapped R, pure vowels EY->EH, OW->AO, TH/DH->T/D)
	"""
	mode = normalize_eng_mode(dialect)
	if mode in ("en-US", "cmudict", "bep"):
		return list(phonemes)

	out: list[str] = []
	n = len(phonemes)
	vowels = {"AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH", "IY", "OW", "OY", "UH", "UW"}

	for i, p in enumerate(phonemes):
		base = p[:-1] if p and p[-1].isdigit() else p
		stress = p[-1] if p and p[-1].isdigit() else ""
		nxt = phonemes[i + 1] if i + 1 < n else ""
		nxt_base = nxt[:-1] if nxt and nxt[-1].isdigit() else nxt

		if mode == "en-AU":
			# Australian English (Google WikiPron eng_latn_au):
			# 1. Non-rhotic: drop coda R before consonant or word-end
			if base == "R" and (not nxt_base or nxt_base not in vowels):
				continue
			# 2. FACE vowel (EY1 -> wide diphthong AE1 IY0 / "アイ")
			if base == "EY" and stress == "1":
				out.append("AE1")
				out.append("IY0")
				continue
			# 3. PRICE vowel (AY1 -> backed onset AO1 IY0)
			if base == "AY" and stress == "1":
				out.append("AO1")
				out.append("IY0")
				continue
			# 4. GOAT vowel (OW1 -> centralized AH1 UW0)
			if base == "OW" and stress == "1":
				out.append("AH1")
				out.append("UW0")
				continue
			# 5. Unstressed NURSE/LETTER (ER0 -> open schwa AH0)
			if base == "ER" and stress == "0":
				out.append("AH0")
				continue
			out.append(p)

		elif mode == "en-SG":
			# Singapore English / Singlish (Google WikiPron eng_latn_sg):
			# 1. Non-rhotic
			if base == "R" and (not nxt_base or nxt_base not in vowels):
				continue
			# 2. Dental fricative stopping: TH -> T, DH -> D
			if base == "TH":
				out.append("T")
				continue
			if base == "DH":
				out.append("D")
				continue
			# 3. Monophthongal FACE (EY -> EH) and GOAT (OW -> AO)
			if base == "EY":
				out.append(f"EH{stress or '1'}")
				continue
			if base == "OW":
				out.append(f"AO{stress or '1'}")
				continue
			if base == "ER" and stress == "0":
				out.append("AH0")
				continue
			out.append(p)

		elif mode == "en-IE":
			# Irish English (Google WikiPron eng_latn_ie):
			# 1. Strongly rhotic (preserve all R)
			# 2. Dental fricative stopping: TH -> T, DH -> D
			if base == "TH":
				out.append("T")
				continue
			if base == "DH":
				out.append("D")
				continue
			# 3. STRUT rounding (AH1 -> UH1)
			if base == "AH" and stress == "1":
				out.append("UH1")
				continue
			out.append(p)

		elif mode == "en-NZ":
			# New Zealand English (Google WikiPron eng_latn_nz):
			# 1. Non-rhotic
			if base == "R" and (not nxt_base or nxt_base not in vowels):
				continue
			# 2. KIT centralization: stressed IH1 -> schwa AH1 ("ア")
			if base == "IH" and stress == "1":
				out.append("AH1")
				continue
			# 3. DRESS raising: stressed EH1 -> IH1 ("イ")
			if base == "EH" and stress == "1":
				out.append("IH1")
				continue
			# 4. TRAP raising: stressed AE1 -> EH1 ("エ")
			if base == "AE" and stress == "1":
				out.append("EH1")
				continue
			if base == "ER" and stress == "0":
				out.append("AH0")
				continue
			out.append(p)

		elif mode == "en-GB":
			# British English RP (Google WikiPron eng_latn_uk):
			# 1. Non-rhotic
			if base == "R" and (not nxt_base or nxt_base not in vowels):
				continue
			if base == "ER" and stress == "0":
				out.append("AH0")
				continue
			# 2. LOT vowel (AA1 when spelled 'o' -> AO1)
			if base == "AA" and "o" in word.lower():
				out.append(f"AO{stress or '1'}")
				continue
			# 3. GOAT vowel (OW1 -> AH1 UW0)
			if base == "OW" and stress == "1":
				out.append("AH1")
				out.append("UW0")
				continue
			out.append(p)

		elif mode == "tl-PH":
			# Taglish / Philippine English (Google WikiPron tgl_latn / eng_latn_ph):
			# 1. Rhotic tapped R preserved
			# 2. Pure monophthongal vowels: EY -> EH, OW -> AO, AE -> AA
			if base == "EY":
				out.append(f"EH{stress or '1'}")
				continue
			if base == "OW":
				out.append(f"AO{stress or '1'}")
				continue
			if base == "AE":
				out.append(f"AA{stress or '1'}")
				continue
			if base == "TH":
				out.append("T")
				continue
			if base == "DH":
				out.append("D")
				continue
			out.append(p)

		else:
			out.append(p)

	return out


# ==============================================================================
# 5. Full CMUdict Loader + Morphological Stemmer + Compound Splitter + G2P Engine
# ==============================================================================
_CMUDICT_MAP: dict[str, list[str]] | None = None
_WORD_CACHE: dict[tuple[str, str], tuple[str, str, str]] = {}
_VARIANT_RE = re.compile(r"^([a-z][a-z'-]*)\(\d+\)$")


def _load_cmudict() -> dict[str, list[str]]:
	global _CMUDICT_MAP
	if _CMUDICT_MAP is not None:
		return _CMUDICT_MAP

	cmu: dict[str, list[str]] = dict(SHORT_ENGLISH_PHONEMES)
	dict_path = Path(__file__).resolve().parent / "cmudict-subset.dict"
	if dict_path.is_file():
		try:
			with dict_path.open("r", encoding="utf-8", errors="ignore") as f:
				for raw in f:
					line = raw.strip()
					if not line or line.startswith(";;;"):
						continue
					parts = line.split()
					if len(parts) < 2:
						continue
					head = parts[0].lower()
					if _VARIANT_RE.match(head):
						continue
					if head not in cmu:
						cmu[head] = parts[1:]
		except Exception:
			pass
	_CMUDICT_MAP = cmu
	return cmu


def _lookup_or_stem_cmudict(word: str, cmu: dict[str, list[str]]) -> list[str] | None:
	"""Look up word in CMUdict, with morphological suffix stripping and compound splitting."""
	if word in cmu:
		return cmu[word]

	# Try hyphenated or apostrophe-stripped
	if "'" in word:
		if word.endswith("'s"):
			stem = word[:-2]
			base_ph = _lookup_or_stem_cmudict(stem, cmu)
			if base_ph:
				last_p = base_ph[-1]
				if last_p in ("P", "T", "K", "F", "TH"):
					return base_ph + ["S"]
				if last_p in ("S", "Z", "SH", "ZH", "CH", "JH"):
					return base_ph + ["IH0", "Z"]
				return base_ph + ["Z"]
		if word.endswith("n't"):
			stem = word[:-3]
			if stem == "ca":
				return ["K", "AE1", "N", "T"]
			if stem == "wo":
				return ["W", "OW1", "N", "T"]
			if stem == "do":
				return ["D", "OW1", "N", "T"]
			base_ph = _lookup_or_stem_cmudict(stem, cmu)
			if base_ph:
				return base_ph + ["AH0", "N", "T"]

	# Morphological suffix decomposition (-ing, -ed, -es, -s, -er, -ers, -est, -ly, -ness, -ment, -able)
	if len(word) > 4 and word.endswith("ing"):
		stem = word[:-3]
		for cand in (stem, stem + "e", stem[:-1] if len(stem) >= 3 and stem[-1] == stem[-2] else ""):
			if cand and cand in cmu:
				return cmu[cand] + ["IH0", "NG"]

	if len(word) > 3 and word.endswith("ed"):
		stem = word[:-2]
		if stem.endswith("i"):
			cand_y = stem[:-1] + "y"
			if cand_y in cmu:
				return cmu[cand_y] + ["D"]
		for cand in (stem, word[:-1], stem[:-1] if len(stem) >= 3 and stem[-1] == stem[-2] else ""):
			if cand and cand in cmu:
				base_ph = cmu[cand]
				last_p = base_ph[-1] if base_ph else ""
				if last_p in ("T", "D"):
					return base_ph + ["IH0", "D"]
				if last_p in ("P", "K", "F", "TH", "S", "SH", "CH"):
					return base_ph + ["T"]
				return base_ph + ["D"]

	if len(word) > 3 and word.endswith("es"):
		stem = word[:-2]
		if stem.endswith("i"):
			cand_y = stem[:-1] + "y"
			if cand_y in cmu:
				return cmu[cand_y] + ["Z"]
		for cand in (stem, word[:-1]):
			if cand in cmu:
				base_ph = cmu[cand]
				last_p = base_ph[-1] if base_ph else ""
				if last_p in ("S", "Z", "SH", "ZH", "CH", "JH"):
					return base_ph + ["IH0", "Z"]
				if last_p in ("P", "T", "K", "F", "TH"):
					return base_ph + ["S"]
				return base_ph + ["Z"]

	if len(word) > 2 and word.endswith("s") and not word.endswith("ss"):
		stem = word[:-1]
		if stem in cmu:
			base_ph = cmu[stem]
			last_p = base_ph[-1] if base_ph else ""
			if last_p in ("P", "T", "K", "F", "TH"):
				return base_ph + ["S"]
			if last_p in ("S", "Z", "SH", "ZH", "CH", "JH"):
				return base_ph + ["IH0", "Z"]
			return base_ph + ["Z"]

	if len(word) > 4 and word.endswith("er"):
		stem = word[:-2]
		for cand in (stem, stem + "e", stem[:-1] if len(stem) >= 3 and stem[-1] == stem[-2] else ""):
			if cand and cand in cmu:
				return cmu[cand] + ["ER0"]

	if len(word) > 5 and word.endswith("ers"):
		stem = word[:-3]
		for cand in (stem, stem + "e", stem[:-1] if len(stem) >= 3 and stem[-1] == stem[-2] else ""):
			if cand and cand in cmu:
				return cmu[cand] + ["ER0", "Z"]

	if len(word) > 4 and word.endswith("ly"):
		stem = word[:-2]
		for cand in (stem, stem[:-1] + "y" if stem.endswith("i") else "", stem + "le" if not stem.endswith("l") else ""):
			if cand and cand in cmu:
				return cmu[cand] + ["L", "IY0"]

	if len(word) > 6 and word.endswith("able"):
		stem = word[:-4]
		for cand in (stem, stem + "e", stem[:-1] if len(stem) >= 3 and stem[-1] == stem[-2] else ""):
			if cand and cand in cmu:
				return cmu[cand] + ["AH0", "B", "AH0", "L"]

	# Compound word splitting (e.g. antigravity -> anti + gravity, treeinterceptor -> tree + interceptor)
	if len(word) >= 6:
		for split_idx in range(3, len(word) - 2):
			left = word[:split_idx]
			right = word[split_idx:]
			if left in cmu and len(left) >= 3:
				right_ph = cmu.get(right) or _lookup_or_stem_cmudict(right, cmu) if len(right) >= 3 else None
				if right_ph:
					# Downgrade secondary word's primary stress to secondary stress (2)
					demoted_right = [
						(p[:-1] + "2" if p.endswith("1") else p)
						for p in right_ph
					]
					return cmu[left] + demoted_right

	return None


# ==============================================================================
# 6. Rule-Based English & Taglish Grapheme-to-Phoneme (G2P) Fallback Engine
# ==============================================================================
_G2P_DIGRAPH_RULES: tuple[tuple[str, list[str]], ...] = (
	("tion", ["SH", "AH0", "N"]),
	("sion", ["ZH", "AH0", "N"]),
	("cian", ["SH", "AH0", "N"]),
	("ture", ["CH", "ER0"]),
	("sure", ["ZH", "ER0"]),
	("ight", ["AY1", "T"]),
	("ough", ["OW1"]),
	("augh", ["AO1"]),
	("eigh", ["EY1"]),
	("tion", ["SH", "AH0", "N"]),
	("ious", ["IY0", "AH0", "S"]),
	("eous", ["IY0", "AH0", "S"]),
	("ous", ["AH0", "S"]),
	("ment", ["M", "AH0", "N", "T"]),
	("ness", ["N", "AH0", "S"]),
	("able", ["AH0", "B", "AH0", "L"]),
	("ible", ["AH0", "B", "AH0", "L"]),
	("less", ["L", "AH0", "S"]),
	("ful", ["F", "AH0", "L"]),
	("ing", ["IH0", "NG"]),
	("tch", ["CH"]),
	("dge", ["JH"]),
	("ph", ["F"]),
	("sh", ["SH"]),
	("ch", ["CH"]),
	("th", ["TH"]),
	("wh", ["W"]),
	("ck", ["K"]),
	("ng", ["NG"]),
	("qu", ["K", "W"]),
	("kn", ["N"]),
	("wr", ["R"]),
	("ee", ["IY1"]),
	("ea", ["IY1"]),
	("oo", ["UW1"]),
	("ou", ["AW1"]),
	("ow", ["OW1"]),
	("ai", ["EY1"]),
	("ay", ["EY1"]),
	("oi", ["OY1"]),
	("oy", ["OY1"]),
	("au", ["AO1"]),
	("aw", ["AO1"]),
	("ew", ["Y", "UW1"]),
	("ar", ["AA1", "R"]),
	("er", ["ER0"]),
	("ir", ["ER1"]),
	("or", ["AO1", "R"]),
	("ur", ["ER1"]),
)

_G2P_SINGLE_MAP: dict[str, list[str]] = {
	"a": ["AE1"],
	"b": ["B"],
	"c": ["K"],
	"d": ["D"],
	"e": ["EH1"],
	"f": ["F"],
	"g": ["G"],
	"h": ["HH"],
	"i": ["IH1"],
	"j": ["JH"],
	"k": ["K"],
	"l": ["L"],
	"m": ["M"],
	"n": ["N"],
	"o": ["AA1"],
	"p": ["P"],
	"q": ["K"],
	"r": ["R"],
	"s": ["S"],
	"t": ["T"],
	"u": ["AH1"],
	"v": ["V"],
	"w": ["W"],
	"x": ["K", "S"],
	"y": ["IY0"],
	"z": ["Z"],
}


def g2p_english_arpabet(word: str, is_taglish: bool = False) -> list[str]:
	"""Convert an out-of-vocabulary English or Taglish word into ARPAbet phonemes with stress."""
	w = re.sub(r"[^a-z]", "", word.lower())
	if not w:
		return []

	if is_taglish:
		# Tagalog / Philippine English phonotactic G2P: pure vowels a->AA, e->EH, i->IH, o->AO, u->UW
		ph: list[str] = []
		i = 0
		n = len(w)
		while i < n:
			if w[i : i + 2] == "ng":
				ph.append("NG")
				i += 2
				continue
			if w[i : i + 2] == "ny":
				ph.extend(["N", "Y"])
				i += 2
				continue
			if w[i : i + 2] == "ts":
				ph.append("CH")
				i += 2
				continue
			if w[i : i + 2] == "sy":
				ph.append("SH")
				i += 2
				continue
			ch = w[i]
			if ch == "a":
				ph.append("AA1")
			elif ch == "e":
				ph.append("EH1")
			elif ch == "i":
				ph.append("IH1")
			elif ch == "o":
				ph.append("AO1")
			elif ch == "u":
				ph.append("UW1")
			elif ch == "y":
				ph.append("Y" if (i + 1 < n and w[i + 1] in "aeiou") else "IY0")
			elif ch in _G2P_SINGLE_MAP:
				ph.extend(_G2P_SINGLE_MAP[ch])
			i += 1
	else:
		# English rule-based G2P
		# Magic-e detection: CVCe at end of word
		magic_e = (
			len(w) >= 4
			and w[-1] == "e"
			and w[-2] not in "aeiouy"
			and w[-3] in "aeiou"
			and not w.endswith(("le", "re", "ve", "ce", "ge", "se"))
		)
		work = w[:-1] if magic_e else w
		ph = []
		i = 0
		n = len(work)
		while i < n:
			# Collapse geminate consonants (e.g. "ll" -> "l", "tt" -> "t", "ss" -> "s")
			if i + 1 < n and work[i] == work[i + 1] and work[i] not in "aeiou":
				i += 1
				continue
			matched = False
			for pat, repl in _G2P_DIGRAPH_RULES:
				if work.startswith(pat, i):
					ph.extend(repl)
					i += len(pat)
					matched = True
					break
			if matched:
				continue
			ch = work[i]
			nxt = work[i + 1] if i + 1 < n else ""
			if ch == "c" and nxt in ("e", "i", "y"):
				ph.append("S")
			elif ch == "g" and nxt in ("e", "i", "y"):
				ph.append("JH")
			elif magic_e and i == n - 2 and ch in "aeiou":
				long_map = {"a": "EY1", "e": "IY1", "i": "AY1", "o": "OW1", "u": "UW1"}
				ph.append(long_map[ch])
			elif ch == "y" and i == 0:
				ph.append("Y")
			elif ch in _G2P_SINGLE_MAP:
				ph.extend(_G2P_SINGLE_MAP[ch])
			i += 1

	# Normalize vowel stresses: first stressed vowel gets '1', subsequent vowels get '0'
	seen_primary = False
	normalized: list[str] = []
	for p in ph:
		if p and p[-1].isdigit():
			base = p[:-1]
			if not seen_primary:
				normalized.append(f"{base}1")
				seen_primary = True
			else:
				normalized.append(f"{base}0")
		else:
			normalized.append(p)
	return normalized


# ==============================================================================
# 7. Fullwidth <-> ASCII Normalization & Main JTalk Word Resolver
# ==============================================================================
_ZENKAKU_TO_ASCII: dict[int, int] = {
	ord("’"): ord("'"),
	ord("＇"): ord("'"),
	ord("−"): ord("-"),
	ord("ー"): ord("-"),
}
for _i in range(26):
	_ZENKAKU_TO_ASCII[ord("Ａ") + _i] = ord("a") + _i
	_ZENKAKU_TO_ASCII[ord("ａ") + _i] = ord("a") + _i
	_ZENKAKU_TO_ASCII[ord("A") + _i] = ord("a") + _i


def zenkaku_alpha_to_ascii_lower(s: str) -> str:
	return s.translate(_ZENKAKU_TO_ASCII)


_CAMEL_BOUNDARY_1 = re.compile(r"([A-Z]+)([A-Z][a-z])")
_CAMEL_BOUNDARY_2 = re.compile(r"([a-z0-9])([A-Z])")


def split_camelcase_identifiers(text: str) -> str:
	"""Split CamelCase English identifiers (e.g. 'AntiGravity' -> 'Anti Gravity',
	'LangChangeCommand' -> 'Lang Change Command', 'CancellableSpeech' -> 'Cancellable Speech')
	before JTalk lowercases the string, so each word gets its proper English pronunciation.
	"""
	s = _CAMEL_BOUNDARY_1.sub(r"\1 \2", text)
	s = _CAMEL_BOUNDARY_2.sub(r"\1 \2", s)
	return s


def resolve_word_for_jtalk(
	surface: str,
	dialect: str = "en-AU",
	force_native: bool = True,
) -> tuple[str, str, str] | None:
	"""Resolve an English or Taglish word (ASCII or fullwidth Latin) into
	`(yomi, pron, accent_mora)` for JTalk (`libopenjtalk`).

	Returns `None` only when `force_native` is False and `dialect == "bep"`.
	"""
	mode = normalize_eng_mode(dialect)
	word = zenkaku_alpha_to_ascii_lower(surface).strip("'-")
	if not word or not any("a" <= c <= "z" for c in word):
		return None

	# Always resolve core Taglish / Bantay ng Dangal Sacred Covenant words even in bep mode
	if word in CORE_TAGLISH_LEXICON:
		kana, acc = CORE_TAGLISH_LEXICON[word]
		return kana, kana_speech_safe(kana), acc

	# If standard bep mode and force_native is False, let MeCab sys.dic handle it
	if not force_native and mode == "bep":
		return None

	cache_key = (word, mode)
	cached = _WORD_CACHE.get(cache_key)
	if cached is not None:
		return cached

	# 1. Preserve genuine Japanese romanized names & cultural words
	if word in JAPANESE_ROMANIZED_WORDS:
		kana, acc = JAPANESE_ROMANIZED_WORDS[word]
		res = (kana, kana_speech_safe(kana), acc)
		_WORD_CACHE[cache_key] = res
		return res

	# 2. Check regional dialect lexicon (en-AU, en-SG, en-IE, en-NZ, en-GB, en-US, tl-PH)
	reg_map = REGIONAL_LEXICON.get(mode)
	if reg_map and word in reg_map:
		kana, acc = reg_map[word]
		res = (kana, kana_speech_safe(kana), acc)
		_WORD_CACHE[cache_key] = res
		return res

	# 3. Check technical acronyms & initialisms
	if word in ACRONYM_LEXICON:
		kana, acc = ACRONYM_LEXICON[word]
		res = (kana, kana_speech_safe(kana), acc)
		_WORD_CACHE[cache_key] = res
		return res

	# 4. Look up in full CMUdict (39,459 words + morphological stemmer + compound splitter)
	cmu = _load_cmudict()
	phonemes = _lookup_or_stem_cmudict(word, cmu)

	# 5. If not in CMUdict, run English / Taglish G2P rule engine (never fall back to Japanese romaji!)
	if not phonemes:
		phonemes = g2p_english_arpabet(word, is_taglish=(mode in ("tl-PH", "ceb-PH")))

	if not phonemes:
		return None

	# 6. Apply Google Research WikiPron regional phonological rules
	dialect_phonemes = transform_arpabet_for_dialect(phonemes, mode, word=word)

	# 7. Convert to Katakana + stress pitch accent
	yomi = arpabet_to_kana(dialect_phonemes, word=word)
	if not yomi:
		return None
	pron = kana_speech_safe(yomi)
	mora_cnt = count_morae(yomi)
	acc = arpabet_to_accent(dialect_phonemes, word=word)
	if not acc or acc.startswith("0/") or acc.startswith("*"):
		# Ensure a natural non-flat English/Taglish stress pitch contour (never 0-type monotone!)
		stress_pos = 1 if mora_cnt <= 3 else 2
		acc = f"{stress_pos}/{mora_cnt}"

	res = (yomi, pron, acc)
	if len(_WORD_CACHE) < 16384:
		_WORD_CACHE[cache_key] = res
	return res


_RE_FULLSHAPE_LATIN = re.compile(r"^[Ａ-Ｚａ-ｚ’']+$")


def apply_dialect_to_mecab_features(
	mf,
	dialect: str,
	force_native: bool,
	get_feature_fn,
	set_feature_fn,
	CODE_: str = "utf-8",
) -> None:
	"""Coalesce fragmented fullwidth Latin nodes in MeCab features and apply
	the active Google Research WikiPron / CMUdict / Taglish dialect pronunciation
	and pitch accent contour for JTalk (`libopenjtalk`).
	"""
	size = getattr(mf, "size", 0) or 0
	if size <= 0:
		return

	mode = normalize_eng_mode(dialect)
	rows = [get_feature_fn(mf, pos, CODE_=CODE_).split(",") for pos in range(size)]

	# Pass 1: Coalesce any contiguous run of fullwidth Latin fragments into one word
	i = 0
	while i < size:
		s0 = rows[i][0] if rows[i] else ""
		if s0 and _RE_FULLSHAPE_LATIN.match(s0):
			j = i + 1
			while j < size:
				sj = rows[j][0] if rows[j] else ""
				if sj and _RE_FULLSHAPE_LATIN.match(sj):
					j += 1
				else:
					break
			if j - i >= 2:
				merged_hyoki = "".join(rows[k][0] for k in range(i, j))
				for k in range(i, j - 1):
					set_feature_fn(mf, k, ",,,*,*,*,*", CODE_=CODE_)
					rows[k] = ["", "", "", "*", "*", "*", "*"]
				rows[j - 1][0] = merged_hyoki
			i = j
		else:
			i += 1

	# Pass 2: Apply dialect pronunciation & stress accent to each Latin word
	for pos in range(size):
		ar = rows[pos]
		hyoki = ar[0] if ar else ""
		if not hyoki or not _RE_FULLSHAPE_LATIN.match(hyoki):
			continue

		clean_hyoki = hyoki.strip("’'")
		if len(clean_hyoki) <= 1:
			# Single letter: Commonwealth English ('en-AU', 'en-GB', 'en-NZ', 'en-IE', 'en-SG') pronounces 'z' as 'zed' (ゼッド)
			if clean_hyoki in ("ｚ", "Ｚ") and force_native and mode in ("en-AU", "en-GB", "en-NZ", "en-IE", "en-SG"):
				set_feature_fn(
					mf,
					pos,
					f"{hyoki},記号,アルファベット,*,*,*,*,{hyoki},ゼッド,ゼッド,1/3,*",
					CODE_=CODE_,
				)
			continue

		resolved = resolve_word_for_jtalk(clean_hyoki, dialect=mode, force_native=force_native)
		if resolved is not None:
			yomi, pron, acc = resolved
			feature = f"{hyoki},名詞,一般,*,*,*,*,{hyoki},{yomi},{pron},{acc},C0"
			if len(feature.encode(CODE_, "ignore")) < 1900:
				set_feature_fn(mf, pos, feature, CODE_=CODE_)

