# jtalkDriver.py
# A part of NonVisual Desktop Access (NVDA)
# speech engine nvdajp_jtalk
# Copyright (C) 2010-2019 Takuya Nishimoto (nishimotz.com)
# Modified and extended for Kapamilya Voice by Shinji Sakiyama (2026) under GPL v2.

from logHandler import log
from typing import Any, cast
from collections.abc import Callable

import queue as Queue


import baseObject
import copy
import re
import nvwave
from pathlib import Path

from .jtalkCore import (
	libjt_initialize,
	libjt_load,
	libjt_refresh,
	libjt_set_alpha,
	libjt_set_beta,
	libjt_set_on_done,
	libjt_synthesis,
	libjt_version,
)
from .mecab import (
	mecab,
	Mecab_getFeature,
	Mecab_initialize,
	Mecab_print,
	Mecab_setFeature,
	Mecab_splitFeatures,
	Mecab_utf8_to_cp932,
	mecab_analyze_and_correct,
)
from .text2mecab import text2mecab
from . import jtalkPrepare
from ..jtalk._nvdajp_unicode import unicode_normalize
from ..jtalk import _bgthread
import config
from .jtalkDir import jtalk_dir, dic_dir, user_dics, resolve_dic_config
from .eng_dialect_engine import (
	ENG_DIC_MODES,
	apply_dialect_to_mecab_features,
	normalize_eng_mode,
	split_camelcase_identifiers,
)
from .multi_engine_bridge import (
	ENGINE_MODES,
	NATURAL_VOICE_MAP_EN,
	NATURAL_VOICE_MAP_JA,
	NATURAL_VOICE_MAP_LANG,
	UNICODE_ROUTER_MODES,
	normalize_engine_mode,
	normalize_unicode_router_mode,
	split_multilingual_segments,
	synthesize_espeak_pcm,
	synthesize_natural_voice_pcm,
	synthesize_onecore_pcm,
	warmup_natural_voice_ws,
	apply_philippine_austronesian_g2p,
)

DEBUG = False

eng_dic_mode: str = "en-AU"
force_native_english: bool = True
engine_mode: str = "jtalk"
unicode_router_mode: str = "off"
rate_boost_enabled: bool = False

RATE_BOOST_MULTIPLIER = 1.5

# math.log(150) = 5.0, math.log(350) = 5.9
_jtalk_voices = [
	{
		"id": "V1",
		"name": "m001",
		"lang": "ja",
		"samp_rate": 48000,
		"fperiod": 240,
		"lf0_base": 5.0,
		"pitch_bias": 0,
		"speaker_attenuation": 1.0,
		"htsvoice": str(jtalk_dir / "m001" / "m001.htsvoice"),
		"alpha": 0.55,
		"beta": 0.00,
	},
	{
		"id": "V2",
		"name": "mei",
		"lang": "ja",
		"samp_rate": 48000,
		"fperiod": 240,
		"lf0_base": 5.9,
		"pitch_bias": -25,
		"inflection_bias": -10,
		"speaker_attenuation": 0.8,
		"htsvoice": str(jtalk_dir / "mei" / "mei_happy.htsvoice"),
		"alpha": 0.60,  # 0.55,
		"beta": 0.00,
	},
	{
		"id": "V3",
		"name": "lite",
		"lang": "ja",
		"samp_rate": 16000,
		"fperiod": 80,
		"lf0_base": 5.0,
		"pitch_bias": 0,
		"speaker_attenuation": 1.0,
		"htsvoice": str(jtalk_dir / "lite" / "voice.htsvoice"),
		"alpha": 0.42,
		"beta": 0.00,
	},
	{
		"id": "V4",
		"name": "tohoku-f01",
		"lang": "ja",
		"samp_rate": 48000,
		"fperiod": 240,
		"fperiod_bias": 0.75,
		"lf0_base": 5.9,
		"pitch_bias": 0,
		"inflection_bias": 0,
		"speaker_attenuation": 0.8,
		"htsvoice": str(jtalk_dir / "tohokuf01" / "tohoku-f01-neutral.htsvoice"),
		"alpha": 0.54,
		"beta": 0.00,
	},
]
default_jtalk_voice = _jtalk_voices[3]  # V4
voice_args: dict[str, Any] | None = None


class VoiceProperty(baseObject.AutoPropertyObject):
	def __init__(self):
		super().__init__()


# if samp_rate==16000: normal speed = 80samples period
fperiod: int = 240

# gain control
max_level: int = 32000
thres_level: int = 128
thres2_level: int = 128
speaker_attenuation: float = 1.0

logwrite: Callable[[str], None] = log.debug
lastIndex: int | None = None
currIndex: int | None = None
player: nvwave.WavePlayer | None = None
# 0: idle, 2: JTalk or silence. Value 1 belonged to the removed eSpeak
# bridge; 2 is kept as is so that log output stays comparable.
currentEngine: int = 0
indexReachedFunc: Callable[[int | None], None] | None = None


def isSpeaking() -> bool:
	return _bgthread.isSpeaking


def setSpeaking(b: bool) -> None:
	_bgthread.isSpeaking = b


def _japanese_to_kana_for_espeak(seg_text: str) -> str:
	"""Convert Japanese text (including numbers, counters, dates, and Kanji) to Katakana reading via MeCab
	so eSpeak-NG's `ja` voice reads all numbers and Kanji accurately in Japanese without saying 'Chinese letter'.
	"""
	try:
		conv_seg = jtalkPrepare.convert(seg_text)
		kana_tokens: list[str] = []
		for t in conv_seg.split():
			s = text2mecab(t)
			mf = mecab_analyze_and_correct(s, logwrite_=logwrite)
			node_readings: list[str] = []
			for i in range(mf.size):
				feat = Mecab_getFeature(mf, i, CODE_="utf-8")
				if not feat:
					continue
				parts = feat.split(",")
				surf = parts[0] if len(parts) > 0 else ""
				yomi = parts[8] if len(parts) > 8 else ""
				hatsuon = parts[9] if len(parts) > 9 else ""
				reading = hatsuon if (hatsuon and hatsuon != "*") else (yomi if (yomi and yomi != "*") else surf)
				reading = reading.replace("’", "")
				if reading:
					node_readings.append(reading)
			del mf
			if node_readings:
				kana_tokens.append("".join(node_readings))
		res = " ".join(kana_tokens).strip()
		return res if res else seg_text
	except Exception:
		return seg_text


def _jtalk_speak_tokens(
	text: str,
	fperiod_current: int,
	level: int,
	lo: float,
	la: float,
	lw: Callable[[str], None] | None,
	character_mode: bool = False,
) -> None:
	assert player is not None
	for t in text.split():
		if DEBUG:
			logwrite("unicode (%s)" % t)
		s = text2mecab(t)
		if DEBUG:
			logwrite("utf-8 (%s)" % s.decode("utf-8", "ignore"))
		if not isSpeaking():
			libjt_refresh()
			return
		mf = mecab_analyze_and_correct(s, logwrite_=logwrite)
		if not character_mode:
			apply_dialect_to_mecab_features(
				mf,
				dialect=eng_dic_mode,
				force_native=force_native_english,
				get_feature_fn=Mecab_getFeature,
				set_feature_fn=Mecab_setFeature,
				CODE_="utf-8",
			)
		if DEBUG:
			Mecab_print(mf, logwrite)
		ar = Mecab_splitFeatures(mf, CODE_="utf-8")
		for a in ar:
			if isSpeaking():
				if DEBUG:
					Mecab_print(a, logwrite, CODE_="utf-8")
				Mecab_utf8_to_cp932(a)
				if DEBUG:
					logwrite("Mecab_analysis done")
				libjt_synthesis(
					a.feature,
					a.size,
					fperiod_=fperiod_current,
					feed_func_=player.feed,
					is_speaking_func_=isSpeaking,
					begin_thres_=thres_level,
					end_thres_=thres2_level,
					level_=level,
					logwrite_=lw,
					lf0_offset_=lo,
					lf0_amp_=la,
				)
				libjt_refresh()
				if DEBUG:
					logwrite("libjt_synthesis done")
			del a
		del mf


def _jtalk_speak(msg: str, index: int | None = None, prop: Any = None, lang: str = "ja") -> None:
	global currIndex
	global currentEngine
	global lastIndex
	global voice_args
	global player
	# log.info("index %r msg(%s) start" % (index, msg))
	if prop is None:
		return
	assert voice_args is not None  # Type narrowing for type checkers
	assert player is not None  # Type narrowing for type checkers
	currIndex = index
	if prop.characterMode:
		fperiod_current = voice_args["fperiod"]
	else:
		fperiod_current = fperiod
	msg = unicode_normalize(msg)
	lw = None
	if DEBUG:
		lw = logwrite
	setSpeaking(True)
	currentEngine = 2
	if DEBUG:
		logwrite("p:%d i:%d msg:%s" % (prop.pitch, prop.inflection, msg))
	level = int(max_level * speaker_attenuation)
	la = 0.020 * (prop.inflection + voice_args.get("inflection_bias", 0))  # 50 = original range
	ls = 0.015 * (prop.pitch - 50.0 + voice_args["pitch_bias"])  # 50 = no shift
	lo = ls + voice_args["lf0_base"] * (1 - la)
	if DEBUG:
		logwrite("lo:%f la:%f" % (lo, la))
	lastIndex = currIndex
	currIndex = None

	if not prop.characterMode and (force_native_english or eng_dic_mode != "bep"):
		msg = split_camelcase_identifiers(msg)

	active_engine = normalize_engine_mode(engine_mode)
	active_router = normalize_unicode_router_mode(unicode_router_mode)
	if not prop.characterMode and (active_engine != "jtalk" or active_router != "off"):
		samp_rate = int(voice_args["samp_rate"])
		voice_id = str(voice_args.get("id", "V4"))
		eff_rate = min(100, int(rate_percent * 1.35)) if rate_boost_enabled else int(rate_percent)
		eff_attenuation = (max_level / 32767.0) * speaker_attenuation
		segments = split_multilingual_segments(msg, hint_lang=lang)
		if not segments:
			segments = [("ja", msg)]
		for seg_lang, seg_text in segments:
			if not isSpeaking():
				break
			is_non_jp = not seg_lang.startswith("ja")
			is_unicode_foreign = is_non_jp and seg_lang != "en"
			# Determine which backend handles this segment:
			target_backend = "jtalk"
			if is_unicode_foreign and active_router != "off":
				target_backend = active_router
			elif active_engine == "kokoro":
				target_backend = "natural"
			elif active_engine in ("natural", "onecore", "espeak"):
				target_backend = active_engine
			elif active_engine == "natural_en" and is_non_jp:
				target_backend = "natural"
			elif active_engine == "onecore_en" and is_non_jp:
				target_backend = "onecore"
			elif active_engine == "espeak_en" and is_non_jp:
				target_backend = "espeak"

			pcm_data = b""
			if target_backend != "jtalk":
				if is_non_jp:
					seg_text = seg_text.replace("、", ", ").replace("。", ". ").replace("（", "(").replace("）", ")")
					# Prevent English voices from turning Tagalog 'Kapamilya' into dark-L 'kapamulya'
					if seg_lang == "en" and eng_dic_mode.lower() != "tl-ph":
						seg_text = re.sub(r"\bkapamilya\b", "Kah-pah-meel-yah", seg_text, flags=re.IGNORECASE)
						seg_text = re.sub(r"\bbayanihan\b", "Bah-yah-nee-hahn", seg_text, flags=re.IGNORECASE)
						seg_text = re.sub(r"\bmabuhay\b", "Mah-boo-high", seg_text, flags=re.IGNORECASE)
				try:
					if seg_lang in ("tl", "fil", "ceb") or eng_dic_mode.lower() in ("tl-ph", "ceb-ph"):
						seg_text = apply_philippine_austronesian_g2p(seg_text, seg_lang)
					if target_backend == "natural":
						if seg_lang.startswith("ja"):
							v_short = NATURAL_VOICE_MAP_JA.get(voice_id, "ja-JP-NanamiNeural")
						elif seg_lang == "en":
							v_short = NATURAL_VOICE_MAP_EN.get(eng_dic_mode.lower(), "en-AU-NatashaNeural")
						else:
							v_short = NATURAL_VOICE_MAP_LANG.get(
								seg_lang.lower(),
								NATURAL_VOICE_MAP_EN.get(eng_dic_mode.lower(), "en-AU-NatashaNeural"),
							)
						pcm_data = synthesize_natural_voice_pcm(
							seg_text,
							v_short,
							samp_rate,
							rate_percent=eff_rate,
							pitch_percent=int(prop.pitch),
							attenuation=eff_attenuation,
							is_speaking_fn=isSpeaking,
						)
					elif target_backend == "onecore":
						pcm_data = synthesize_onecore_pcm(
							seg_text,
							lang_code=seg_lang,
							jtalk_voice_id=voice_id,
							dialect=eng_dic_mode,
							target_samp_rate=samp_rate,
							rate_percent=eff_rate,
							pitch_percent=int(prop.pitch),
							attenuation=eff_attenuation,
						)
					elif target_backend == "espeak":
						espeak_input = _japanese_to_kana_for_espeak(seg_text) if seg_lang.startswith("ja") else seg_text
						pcm_data = synthesize_espeak_pcm(
							espeak_input,
							lang_code=seg_lang,
							dialect=eng_dic_mode,
							target_samp_rate=samp_rate,
							rate_percent=eff_rate,
							pitch_percent=int(prop.pitch),
							attenuation=eff_attenuation,
						)
				except Exception:
					log.debugWarning("Multi-engine synthesis fallback to JTalk", exc_info=True)
					pcm_data = b""

			if pcm_data and isSpeaking():
				chunk_size = samp_rate // 5 * 2
				for offset in range(0, len(pcm_data), chunk_size):
					if not isSpeaking():
						break
					player.feed(pcm_data[offset : offset + chunk_size])
				onJtalkDone()
			elif isSpeaking():
				conv_seg = jtalkPrepare.convert(seg_text)
				_jtalk_speak_tokens(
					conv_seg,
					fperiod_current,
					level,
					lo,
					la,
					lw,
					character_mode=False,
				)
	else:
		msg = jtalkPrepare.convert(msg)
		_jtalk_speak_tokens(
			msg,
			fperiod_current,
			level,
			lo,
			la,
			lw,
			character_mode=bool(prop.characterMode),
		)

	player.idle()
	# log.info('player.idle done. lastIndex %r' % lastIndex)
	setSpeaking(False)
	currentEngine = 0


# call from BgThread
def _speak(arg: tuple[str, str, int | None, Any]) -> None:
	msg, lang, index, prop = arg
	if DEBUG:
		logwrite("[" + lang + "]" + str(msg))
	if DEBUG:
		logwrite("_speak(%s)" % str(msg))
	_jtalk_speak(str(msg), index, prop, lang=str(lang))


def _break(time_ms: int) -> None:
	"""Feed silence for time_ms milliseconds (runs in background thread)."""
	global currentEngine
	global player
	global voice_args
	if player is None or voice_args is None:
		return
	if time_ms <= 0:
		return
	setSpeaking(True)
	currentEngine = 2
	# 16-bit mono: 2 bytes per sample
	samp_rate = voice_args["samp_rate"]
	num_samples = int(time_ms / 1000.0 * samp_rate)
	silence = (b"\x00\x00") * num_samples
	player.feed(silence)
	player.idle()
	setSpeaking(False)
	currentEngine = 0


indexCommands: list[int] = []
lastIndexCommand: int | None = None


def _processIndexReached() -> None:
	global indexCommands
	flag = False
	indexCommandsNew = []
	for item in indexCommands:
		if indexReachedFunc and (lastIndex is None or item <= lastIndex):
			indexReachedFunc(item)
			flag = True
		else:
			indexCommandsNew.append(item)
	if flag:
		indexCommands = indexCommandsNew
		# log.info("lastIndex %r indexCommands %r" % (lastIndex, indexCommands))


# call from BgThread
def _updateSpeakIndex(index: int) -> None:
	global currIndex
	global lastIndex
	assert indexReachedFunc is not None  # Type narrowing for type checkers
	lastIndex = currIndex = index
	# log.info("lastIndex %r" % lastIndex)
	_processIndexReached()
	if not indexCommands:
		indexReachedFunc(None)


# call from nvdajp_jtalk.py
def updateIndex(index: int) -> None:
	global lastIndex, indexCommands
	lastIndex = index
	indexCommands.append(index)
	# log.info("index %r indexCommands %r" % (index, indexCommands))


def onJtalkDone() -> None:
	# log.info("onJtalkDone")
	_processIndexReached()


def speak(msg: str, lang: str, index: int | None = None, voiceProperty_: Any = None) -> None:
	# log.info("index(%r) msg(%s) lang(%s)" % (index, msg, lang))
	# if msg is None and lang is None:
	# 	import tones
	# 	tones.beep(440, 10)
	# 	_bgthread.execWhenDone(_updateSpeakIndex, index, mustBeAsync=True)
	# 	return
	msg = msg.strip()
	if len(msg) == 0:
		return
	if voiceProperty_ is None:
		return
	arg = [msg, lang, index, copy.deepcopy(voiceProperty_)]
	_bgthread.execWhenDone(_speak, arg, mustBeAsync=True)


def updateSpeakIndexWhenDone(index: int) -> None:
	# import tones
	# tones.beep(440, 10)
	_bgthread.execWhenDone(_updateSpeakIndex, index, mustBeAsync=True)


def speak_break(time_ms: int) -> None:
	"""Queue a break (silence) of time_ms milliseconds. Called from nvdajp_jtalk."""
	if time_ms <= 0:
		return
	# Clamp to a reasonable range (0–5 seconds)
	time_ms = min(max(time_ms, 0), 5000)
	_bgthread.execWhenDone(_break, time_ms, mustBeAsync=True)


def stop() -> None:
	global currentEngine, indexCommands, lastIndex
	# Need player and queue to drain and stop JTalk.
	if player is None or _bgthread.bgQueue is None:
		return
	if indexReachedFunc:
		for item in indexCommands:
			indexReachedFunc(item)

		indexCommands.clear()

		indexReachedFunc(None)
	# Kill all speech from now.
	# We still want parameter changes to occur, so requeue them.
	params = []
	stop_task_count = 0  # for log.info()
	try:
		while True:
			item = _bgthread.bgQueue.get_nowait()  # [func, args, kwargs]
			if item[0] not in (_speak, _break):
				params.append(item)
			else:
				stop_task_count = stop_task_count + 1
			_bgthread.bgQueue.task_done()
	except Queue.Empty:
		# Let the exception break us out of this loop, as queue.empty() is not reliable anyway.
		pass
	for item in params:
		_bgthread.bgQueue.put(item)
	setSpeaking(False)
	if DEBUG:
		logwrite("stop: %d task(s) stopping" % stop_task_count)
	player.stop()
	lastIndex = None


def pause(switch: bool) -> None:
	if currentEngine == 2 and player is not None:
		player.pause(switch)


def initialize(
	voice: dict[str, Any] = default_jtalk_voice,
	onIndexReached: Callable[[int | None], None] | None = None,
) -> None:
	global player, voice_args
	global speaker_attenuation
	global indexReachedFunc
	indexReachedFunc = onIndexReached
	voice_args = voice
	assert voice_args is not None  # Type narrowing for type checkers
	speaker_attenuation = voice_args["speaker_attenuation"]
	if not player:
		audio_config = cast(dict[str, Any], config.conf["audio"])
		player = nvwave.WavePlayer(
			channels=1,
			samplesPerSec=voice_args["samp_rate"],
			bitsPerSample=16,
			outputDevice=str(audio_config["outputDevice"]),
		)
	if not _bgthread.bgThread:
		_bgthread.initialize()
	active_dic_dir, active_user_dics = resolve_dic_config(eng_dic_mode)
	Mecab_initialize(logwrite, jtalk_dir, active_dic_dir, active_user_dics)
	jtalkPrepare.setup()

	jt_dll = str(jtalk_dir / "libopenjtalk.dll")
	log.debug("jt_dll %s" % jt_dll)
	libjt_initialize(jt_dll)
	libjt_set_on_done(onJtalkDone)
	log.debug(libjt_version())

	if Path(voice_args["htsvoice"]).is_file():
		libjt_load(voice_args["htsvoice"])
		# log.info("loaded " + voice_args['htsvoice'])
	else:
		log.error("load error " + voice_args["htsvoice"])
	libjt_set_alpha(voice_args["alpha"])
	libjt_set_beta(voice_args["beta"])


def terminate() -> None:
	global player
	stop()
	# Ensure playback stops and queue is drained so _bgthread.terminate() does not hang:
	# stop() may have returned early when player/bgQueue was None; the background
	# thread might still be in _speak() or have items in the queue. We must stop playback
	# and drain _speak items before joining the thread.
	if _bgthread.bgQueue is not None:
		params = []
		try:
			while True:
				item = _bgthread.bgQueue.get_nowait()
				if item[0] not in (_speak, _break):
					params.append(item)
				_bgthread.bgQueue.task_done()
		except Queue.Empty:
			pass
		for item in params:
			_bgthread.bgQueue.put(item)
	if player is not None:
		player.stop()
	_bgthread.terminate()
	if player is not None:
		player.close()
		player = None


rate_percent: int = 50


def get_rate(rateBoost: bool) -> int:
	return rate_percent


def set_rate(rate: int, rateBoost: bool) -> None:
	global fperiod, rate_percent, rate_boost_enabled
	global voice_args
	assert voice_args is not None  # Type narrowing for type checkers
	rate_percent = rate
	rate_boost_enabled = bool(rateBoost)
	if voice_args["samp_rate"] == 16000:
		fperiod = int(80 - int(rate) / 2)  # 80..30
	if voice_args["samp_rate"] == 48000:
		fperiod = int(240 - 1.5 * int(rate))  # 240..90
	if not rateBoost:
		fperiod = int(fperiod * RATE_BOOST_MULTIPLIER)
	fperiod = int(fperiod * voice_args.get("fperiod_bias", 1))


def set_volume(vol: int) -> None:
	global max_level, thres_level, thres2_level
	max_level = int(326.67 * int(vol) + 100)  # 100..32767
	thres_level = 128
	thres2_level = 128


def get_eng_dic() -> str:
	return eng_dic_mode


def set_eng_dic(mode: str) -> None:
	global eng_dic_mode
	normalized = normalize_eng_mode(mode)
	if normalized == eng_dic_mode and mecab is not None:
		return
	eng_dic_mode = normalized
	active_dic_dir, active_user_dics = resolve_dic_config(eng_dic_mode)
	Mecab_initialize(logwrite, jtalk_dir, active_dic_dir, active_user_dics)


def get_force_native_english() -> bool:
	return force_native_english


def set_force_native_english(enable: bool) -> None:
	global force_native_english
	force_native_english = bool(enable)


def get_engine_mode() -> str:
	return engine_mode


def set_engine_mode(mode: str) -> None:
	global engine_mode
	engine_mode = normalize_engine_mode(mode)
	if engine_mode in ("kokoro", "natural", "natural_en"):
		warmup_natural_voice_ws()


def get_unicode_router_mode() -> str:
	return unicode_router_mode


def set_unicode_router_mode(mode: str) -> None:
	global unicode_router_mode
	unicode_router_mode = normalize_unicode_router_mode(mode)
	if unicode_router_mode == "natural":
		warmup_natural_voice_ws()


