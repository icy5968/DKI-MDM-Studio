# DKI-MDM Studio 2.3.2 — International Edition

Dynamic Knowledge Interface–Enhanced Multi-Domain Matrix Studio is a desktop research prototype for complex systems engineering and interdisciplinary research management. It integrates DSM/DMM/MDM, critical knowledge interfaces, competency matching, personnel and resource planning, structural decomposition and multilayer timescale screening.

## Quick start

- Windows: launch the provided Windows x64 executable. It reuses Python/Tkinter if present; first-time setup may require internet access and consent.
- Source: Python 3.9+ with Tkinter, then `python app.py`. Optional `pip install pillow` enables PNG exports. No browser or server is required.
- Switch **English / 简体中文** in the top-right corner. Use File > Load multilayer time demo to load the example in the selected language. Existing user project text is preserved.
- Read [English user guide and methods](USER_GUIDE_EN.md) or [Chinese documentation](README.md).

## Features and limitations

The 2.3.2 release focuses on localization; all scientific algorithms and JSON schema are unchanged from 2.3.1. Project files use stable legacy time/role identifiers. The English UI uses a translation catalog (`locales_en.json`), and English example JSON files contain the same IDs and numeric data as the Chinese examples. All demonstration data are hypothetical, not clinical evidence. Minimum personnel sets are computed sequentially; not globally optimized. Structural and time diagnostics are descriptive and do not establish dynamical near-decomposability.

## Tests

`python -m unittest test_model test_analysis test_stage test_nds test_time test_multilayer test_i18n`

The existing GUI tests exercise the Chinese UI and can be run separately with a desktop display. The English GUI regression test exercises the ten main pages, personnel optimization, structural recommendation, layered time editing and language-state preservation.

The source distribution includes a Windows PyInstaller build script and Go launcher source. The launcher is not a fully offline standalone executable. For public distribution, the maintainer should select a license, review the release files, and verify the executable on Windows before publishing.
