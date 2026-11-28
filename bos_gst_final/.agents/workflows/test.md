---
description: Run the backend test suite and the linter, and report the result
---
1. Run `python bos.py doctor`. If it reports a FAIL, show the "How to fix" line to the user and stop.
// turbo
2. Run `python bos.py lint`.
// turbo
3. Run `python bos.py test`.
4. Report how many tests passed. If anything failed, show the failing test name and the first error line, then
   propose a fix. Do not change a test to make it pass.
