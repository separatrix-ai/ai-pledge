---
description: Show whether you've signed the pledge, when it lapses, and whether its copy is intact
---

Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pledge.py status` and tell the person what it says in a sentence or two. If the copy is missing or altered, say that the pledge commits them to keep it in their assistants' context, and offer to run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pledge.py restore`. If it prints "Summary mode is available", offer that in one line with the sizes it gives, and on their yes run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/pledge.py context --summary`; in summary mode, `context --full` puts the full text back.
