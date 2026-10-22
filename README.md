# Kapamilya Voice for NVDA (`kapamilyaVoice`)

**Bayanihan • Magna Carta • Kapamilya**
**Author & Maintainer**: Shinji Sakiyama (`shinjisakiyama@gmail.com` / `@shinji5683`)
**License**: GNU General Public License v2.0 (GPL v2)

> **Independence Notice / 免責事項**:
> **Kapamilya Voice (`kapamilyaVoice`)** is an independent, open-source accessibility project created by Shinji Sakiyama. It is not affiliated with, sponsored by, or endorsed by Microsoft Corporation or Google LLC. Microsoft, Windows, OneCore, and Edge are trademarks of Microsoft Corporation.

---

## Overview (概要)

**Kapamilya Voice for NVDA** is a blazing-fast, multi-engine, multilingual speech synthesizer and global switcher add-on for NVDA:

1. **Multi-Engine Synthesis Mode (`NVDA+Ctrl+Shift+V`)**:
   - **JTalk (Japanese & 7-Dialect Kana)**: Pure Open JTalk synthesis with 7-dialect English & Taglish phonology.
   - **eSpeak-NG (English Only) / eSpeak-NG (All Languages + Chinese Coexistence)**: Uses eSpeak-NG 1.52.0 with automatic coexistence between Mandarin (`cmn`), Cantonese (`yue`), Japanese (`ja`), and 7-dialect English.
   - **Windows OneCore (English Only / All Languages)**: Direct in-memory synthesis via Windows OneCore SAPI (`SpMemoryStream`).
   - **Natural Voice (English Only / All Languages)**: Ultra-natural neural speech with persistent low-latency WebSocket streaming, UI string coalescing, and in-memory LRU audio caching (~6ms response on cached UI controls).
2. **Unicode Multilingual Auto-Router (`NVDA+Ctrl+Shift+U`)**:
   - Automatically detects non-Japanese Unicode scripts (Simplified/Traditional Chinese, Korean Hangul, Russian Cyrillic, Arabic, Hindi Devanagari, Thai, Hebrew, Greek, Vietnamese, and Latin/English/Taglish) and routes them to your choice of:
     - **Off (Follow Main Engine Mode)**
     - **Natural Voice**
     - **Windows OneCore**
     - **eSpeak-NG**
3. **7-Dialect Regional English & Taglish Lexicon (`NVDA+Shift+E`)**:
   - Switch instantly between **Australian (`en-AU`)**, **Singaporean (`en-SG`)**, **Irish (`en-IE`)**, **New Zealand (`en-NZ`)**, **British (`en-GB`)**, **American (`en-US`)**, **Philippines Taglish (`tl-PH` — Kapamilya, Bayanihan, Mabuhay, Magna Carta, etc.)**, **CMUdict**, and **Classic BEP**.
4. **Direct Main Synthesizer Switcher (`NVDA+Alt+V`)**:
   - Cycle between Kapamilya Voice / JTalk, Windows OneCore, and eSpeak-NG at any time.

---

## Keyboard Shortcuts (ショートカットキー)

| Shortcut | Action |
| :--- | :--- |
| **`NVDA + Ctrl + Shift + V`** | Cycle Synthesis Engine Mode (JTalk / eSpeak / OneCore / Natural Voice) |
| **`NVDA + Ctrl + Shift + U`** | Cycle Unicode Multilingual Auto-Router (Off / Natural Voice / OneCore / eSpeak-NG) |
| **`NVDA + Shift + E`** | Cycle 7-Dialect English & Taglish Pronunciation Mode |
| **`NVDA + Alt + V`** | Cycle Main NVDA Synthesizer |

---

## Third-Party Open Source Licenses

See [`THIRDPARTY_LICENSES.txt`](THIRDPARTY_LICENSES.txt) and [`LICENSE`](LICENSE) for full open-source attributions (GNU GPL v2, Modified BSD License for Open JTalk / MeCab / HTS Engine, Public Domain CMU Pronouncing Dictionary, CC-BY-SA Wiktionary / Wiktextract, and GPLv2+ eSpeak-NG).
