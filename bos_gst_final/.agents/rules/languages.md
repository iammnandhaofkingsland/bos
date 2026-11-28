---
trigger: glob
globs: "backend/app/i18n/**, backend/app/nlu/**, shared/ui_strings.json"
description: Language and understanding code
---
- The rules engine must keep working with no network and no API key. Claude is an upgrade, not a dependency.
- Test new phrases in at least English, Hinglish (romanised Hindi) and one Dravidian script before finishing.
- Indic words carry case endings (ರಮೇಶ್‌ಗೆ, ரமேஷுக்கு): match on stems, never on exact whole words only.
- Add a test to `backend/tests/test_rules.py` for every sentence you teach the parser.
