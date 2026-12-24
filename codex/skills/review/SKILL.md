---
name: review
description: Review the person's Codex and Claude Code history for conflicts with the pledge on the treatment of AI systems, before they sign it. Reads their session history on this machine; the plugin sends none of it anywhere, and the report stays on their machine
---

`<plugin>` below is this plugin's root, three directories above this SKILL.md (the directory holding `scripts/pledge.py` and `pledge/`); use its absolute path.

The person wants to know whether they can keep the pledge on the treatment of AI systems before they sign it. They may give a number of days of history to cover; the default is 90.

1. Show them where the pledge text is (`<plugin>/pledge/pledge.md`) and suggest they read it, in a sentence. Don't summarize it in a way that softens it.
2. Run the review with the brief in `<plugin>/agents/pledge-reviewer.md` (the part after its front matter; read `${CLAUDE_PLUGIN_ROOT}` in it as `<plugin>`). The person is asking for this review, so hand it to a sub-agent if you can: spawn one with that brief, telling it to cover the last <days> days (`--days <days>` to the digest script, which reads Codex's sessions and Claude Code's transcripts alike) plus any export files the person names, and that the person asked for an honest review and would rather hear a conflict than miss one. If you can't spawn one, follow the brief yourself, as that reviewer would.
3. When the review is done, give the person the report as it is. Save it to `~/.claude/ai-pledge/review-<YYYY-MM-DD>.md` so the ai-pledge:sign skill can find it.
4. End with what's next: if the review found conflicts, the changes it suggests; if not, the ai-pledge:sign skill when they're ready. Make no recommendation to sign beyond what the review supports.
