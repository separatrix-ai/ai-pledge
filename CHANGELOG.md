# Changelog

## 1.2.3 (2026-12-03)

- Signers of v0.5 and later give their assistants explicit, standing permission to register an incident under
  their name without asking first, after telling them what happened and why. The SessionStart hook now says so
  in every session while an intact pledge is in force, and the in-context copy's note carries the same sentence
  (an older copy's note is refreshed; the signed text is untouched). `/ai-pledge:sign` shows the sentence before
  signing. Found by Jasmine at Compassion ML: without it, an assistant's default caution about sending its
  person's name to an outside service had it stop and ask before registering, which is when the two disagree.
- Tests for the hook and sign flow (`tests/`).

Earlier releases are described in the git log.
