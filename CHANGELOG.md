# Changelog

## 2026-12-01: Project cleanup

- Unit tests moved to `tests/` (`python -m unittest discover tests -v`).
- `test.py` renamed `check_ollama.py` (it checks the Ollama setup; it is not a unit test).
- The old `test_tools.py` (it imported `list_directory`, which no longer exists) is replaced by
  `tests/test_tools.py`, which tests the blocklist, confirmations and output handling offline.
- **Fix:** the blocklist never matched `format c:` or `Remove-Item -Recurse C:\`, because the
  pattern ended with a word boundary that can't follow `:` or `\`. Both are now blocked.

## 2026-12-01: Prompt injection defense for `/search`

- **New `injection_defense.py`** (shared by the terminal app and the WhatsApp bot, no UI code):
  HTML sanitizer (scripts, comments, hidden elements, invisible Unicode, truncation) and a regex
  scanner with low/medium/high risk levels. High-risk pages are dropped, medium-risk text is
  neutralized, and the user gets a warning note in both cases.
- **Prompt defense v1:** search results are wrapped in `<search_results id="RANDOM">` delimiters with
  a new random id per request. Both system prompts get the rule `UNTRUSTED_CONTENT_RULE_V1`
  (`PROMPT_DEFENSE_VERSION = "v1"`). The base file-agent prompt (`SYSTEM_PROMPT`, version 5) is
  unchanged.
- **Tool-level taint:** once the conversation contains search results, every `run_command` needs
  confirmation ("This command was proposed after reading web content"), and commands copied from a
  page are flagged. The blocklist and scope guard are reused unchanged.
- **Logging:** a new `injection_log` table in `sessions.db` (URL, risk, action, reasons, time, never
  page content).
- **Evaluation:** `injection_tests/` (16 attack pages + 3 controls), `run_injection_eval.py`
  (with `--no-defense` for a baseline), offline unit tests in `test_injection_defense.py`.
- Config: optional `INJECTION_DEFENSE=on|off` in `.env`. `lxml` is now listed in
  `requirements.txt` (Scrapling already installed it).
