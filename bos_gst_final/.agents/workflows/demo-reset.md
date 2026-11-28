---
description: Reset the local database and reseed the nine demo businesses before a rehearsal
---
1. If BOS is running in a terminal, stop it (press Ctrl+C in that terminal, or close the terminal).
2. Show the user the command `python bos.py reset`, explain that it wipes local data only, and wait for a yes.
3. Run `python bos.py reset`.
4. Start `python bos.py run` in a new terminal and wait until http://localhost:8080/readyz answers `"ok": true`.
5. Run `python bos.py demo`. It signs in as the demo owner and opens the nine demo businesses.
6. Open http://localhost:8080/app for the user and read out the opening line from docs/DEMO_SCRIPT.md.
