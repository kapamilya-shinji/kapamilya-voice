# Kapamilya Voice for NVDA (`kapamilyaVoice`)

**Author & Creator of Kapamilya Voice Extensions**: **Shinji Sakiyama (崎山真治 / `shinjisakiyama@gmail.com`)**  
**Official Website**: [https://kapamilya.gitlab.io/](https://kapamilya.gitlab.io/)  
**License**: GNU General Public License v2.0 (GPL v2)

> **Important Attribution & Independence Notice**  
> **Kapamilya Voice** (`kapamilyaVoice`) is an independent open-source NVDA add-on created and maintained by **Shinji Sakiyama**. It is **not** affiliated with or endorsed by the NVDA Japanese Team.  
> All Multi-Engine integration (`multi_engine_bridge.py`), Unicode Multilingual Auto-Routing, eSpeak-NG Chinese/English/Japanese coexistence, 7-Dialect Native English & Taglish phonological engines (`eng_dialect_engine.py`), and Global Switcher shortcuts (`jtalk_dialect_switcher.py`) were designed and written solely by **Shinji Sakiyama**.  
> For seamless out-of-the-box compatibility on standard NVDA installations, this add-on bundles the base Open JTalk / MeCab Japanese driver derived from `nvdajp_jtalk` (Copyright (C) 2010–2021 Takuya Nishimoto, Masamitsu Misono, and NVDA Contributors) under the terms of the **GNU General Public License v2 (GPL v2)**, as well as Open JTalk, MeCab, HTS Engine API, and NAIST Japanese Dictionary under their respective BSD 3-Clause licenses.

---

## Key Features Created by Shinji Sakiyama

1. **Multi-Engine Speech Synthesizer Bridge (`NVDA+Ctrl+Shift+V`)**:
   - Seamlessly switch or combine:
     - Pure Open JTalk (`jtalk`)
     - Edge Neural Natural Voices (`natural_both` / `natural_en`) with persistent WebSocket streaming & LRU cache
     - Windows OneCore Voices (`onecore_both` / `onecore_en`)
     - eSpeak-NG Chinese (Mandarin & Cantonese) + English + Japanese Open JTalk coexistence (`espeak_en` / `espeak_both`)
2. **Unicode Multilingual Auto-Router (`NVDA+Ctrl+Shift+U`)**:
   - Automatically detects Unicode script blocks (Cyrillic, Arabic, Hangul, Devanagari, Thai, Hebrew, Greek, etc.) and routes non-Japanese/English segments to the appropriate multilingual voice.
3. **Global NVDA Synthesizer Switcher (`NVDA+Alt+V`)**:
   - 1-keystroke instant switching across main NVDA synthesizers (`JTalk`, `Windows OneCore`, `SAPI5`, `eSpeak-NG`).
4. **7-Dialect Native English & Taglish Phonological Engine (`NVDA+Shift+E` & `NVDA+Ctrl+Shift+E`)**:
   - Dialect-accurate phonological conversion and pitch-accent modeling for Philippine English & Taglish (`tl-PH`), Australian (`en-AU`), Singaporean (`en-SG`), Irish (`en-IE`), New Zealand (`en-NZ`), British (`en-GB`), and American (`en-US`) English.

## About the name "Kapamilya"

"Kapamilya" here is the personal brand of Shinji Sakiyama, named for his family (kapamilya = family). This project is not affiliated with ABS-CBN Corporation or any of its services. All Kapamilya-branded software in this repository is authored by Shinji Sakiyama.
