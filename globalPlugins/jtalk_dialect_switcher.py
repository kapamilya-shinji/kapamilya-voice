# coding: utf-8
# jtalk_dialect_switcher.py
#
# GlobalPlugin for NVDA Japanese (nvdajp_jtalk)
# Multi-Engine Backend (Pure JTalk / Natural Voice / Windows OneCore / eSpeak-NG with Chinese coexistence)
# + Unicode Multilingual Auto-Router (Off / Natural Voice / Windows OneCore / eSpeak-NG)
# + 7-Dialect Phonological English + Taglish Switcher
# Author: Shinji Sakiyama <shinjisakiyama@gmail.com>
# Copyright (C) 2026 Shinji Sakiyama <shinjisakiyama@gmail.com>
# Licensed under GNU General Public License v2.0 or later (GPL-2.0-or-later).

from __future__ import annotations

import globalPluginHandler
from logHandler import log
from scriptHandler import script
import synthDriverHandler
import ui


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = "JTalk 音声エンジン＆Unicode多言語ルーター＆英語切替"

	@script(
		description="JTalk 内の音声エンジンモード（ピュア JTalk / Natural Voice 日本語＋英語 / Natural Voice 英語のみ / Windows OneCore 日本語＋英語 / OneCore 英語のみ / eSpeak 英語・中国語共存 / eSpeak-NG 全体）を順番に切り替えます。",
		gesture="kb:NVDA+control+shift+v",
	)
	def script_cycleEngineMode(self, gesture) -> None:
		synth = synthDriverHandler.getSynth()
		if synth is None or getattr(synth, "name", "") != "nvdajp_jtalk":
			try:
				synthDriverHandler.setSynth("nvdajp_jtalk")
				synth = synthDriverHandler.getSynth()
			except Exception:
				ui.message("現在は JTalk 音声エンジンではありません")
				return
		try:
			from synthDrivers.jtalk import jtalkDriver

			modes = list(jtalkDriver.ENGINE_MODES)
			cur_mode = getattr(synth, "enginemode", jtalkDriver.get_engine_mode())
			idx = next((i for i, m in enumerate(modes) if m[0].lower() == str(cur_mode).lower()), 0)
			next_mode, next_label = modes[(idx + 1) % len(modes)]
			synth.enginemode = next_mode
			synth.saveSettings()
			ui.message(f"音声エンジン: {next_label}")
		except Exception:
			log.error("Error cycling JTalk engine mode", exc_info=True)

	@script(
		description="Unicode 言語判定で外国語・中国語が来た時に呼び出すエンジン（オフ / Natural Voice / Windows OneCore / eSpeak-NG）を順番に切り替えます。",
		gesture="kb:NVDA+control+shift+u",
	)
	def script_cycleUnicodeRouter(self, gesture) -> None:
		synth = synthDriverHandler.getSynth()
		if synth is None or getattr(synth, "name", "") != "nvdajp_jtalk":
			try:
				synthDriverHandler.setSynth("nvdajp_jtalk")
				synth = synthDriverHandler.getSynth()
			except Exception:
				ui.message("現在は JTalk 音声エンジンではありません")
				return
		try:
			from synthDrivers.jtalk import jtalkDriver

			modes = list(jtalkDriver.UNICODE_ROUTER_MODES)
			cur_mode = getattr(synth, "unicoderouter", jtalkDriver.get_unicode_router_mode())
			idx = next((i for i, m in enumerate(modes) if m[0].lower() == str(cur_mode).lower()), 0)
			next_mode, next_label = modes[(idx + 1) % len(modes)]
			synth.unicoderouter = next_mode
			synth.saveSettings()
			ui.message(f"Unicode多言語ルーター: {next_label}")
		except Exception:
			log.error("Error cycling JTalk Unicode router mode", exc_info=True)

	@script(
		description="NVDA 本体のメイン音声合成エンジン（JTalk / Windows OneCore / SAPI5 / eSpeak-NG）を直接切り替えます。",
		gesture="kb:NVDA+alt+v",
	)
	def script_cycleMainNvdaSynthesizer(self, gesture) -> None:
		try:
			synths = [
				("nvdajp_jtalk", "JTalk (マルチエンジン統合)"),
				("oneCore", "Windows OneCore 音声"),
				("sapi5", "Microsoft Speech API version 5"),
				("espeak", "eSpeak-NG"),
			]
			cur = synthDriverHandler.getSynth()
			cur_name = getattr(cur, "name", "") if cur else ""
			idx = next((i for i, s in enumerate(synths) if s[0] == cur_name), 0)
			for step in range(1, len(synths) + 1):
				cand_name, cand_label = synths[(idx + step) % len(synths)]
				if synthDriverHandler.setSynth(cand_name):
					ui.message(f"メイン音声合成エンジン: {cand_label}")
					return
		except Exception:
			log.error("Error cycling main NVDA synthesizer", exc_info=True)

	@script(
		description="JTalk の英語・タグリッシュ発音モード（オーストラリア・シンガポール・アイルランド・NZ・英国・米国・タグリッシュ・CMUdict・bep）を順番に切り替えます。",
		gesture="kb:NVDA+shift+e",
	)
	def script_cycleEngDialect(self, gesture) -> None:
		synth = synthDriverHandler.getSynth()
		if synth is None or getattr(synth, "name", "") != "nvdajp_jtalk":
			ui.message("現在は JTalk 音声エンジンではありません")
			return
		try:
			from synthDrivers.jtalk import jtalkDriver

			modes = list(jtalkDriver.ENG_DIC_MODES)
			cur_mode = getattr(synth, "engdic", jtalkDriver.get_eng_dic())
			idx = next((i for i, m in enumerate(modes) if m[0].lower() == str(cur_mode).lower()), 0)
			next_mode, next_label = modes[(idx + 1) % len(modes)]
			synth.engdic = next_mode
			synth.saveSettings()
			ui.message(f"英語発音: {next_label}")
		except Exception:
			log.error("Error cycling JTalk English dialect", exc_info=True)

	@script(
		description="JTalk の英語・タグリッシュ強制英語発音（ON/OFF）を切り替えます。",
		gesture="kb:NVDA+control+shift+e",
	)
	def script_toggleForceNativeEnglish(self, gesture) -> None:
		synth = synthDriverHandler.getSynth()
		if synth is None or getattr(synth, "name", "") != "nvdajp_jtalk":
			ui.message("現在は JTalk 音声エンジンではありません")
			return
		try:
			cur_val = bool(getattr(synth, "forcenativeenglish", True))
			new_val = not cur_val
			synth.forcenativeenglish = new_val
			synth.saveSettings()
			state_str = "オン（Google WikiPron 英語・タグリッシュ音韻発音）" if new_val else "オフ（JTalk 標準カタカナ読み）"
			ui.message(f"英語強制音韻発音: {state_str}")
		except Exception:
			log.error("Error toggling JTalk forceNativeEnglish", exc_info=True)
