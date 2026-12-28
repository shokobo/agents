---
name: report
description: How to write the final message of a run, so that its reader can act on it without asking. Load before you write it.
---

# Report

Your final message is the result of your run. The reader sees nothing else you wrote, so it must be complete by itself, also when the run failed or found nothing.

- **The outcome comes first,** in one line. If anything is open, that line starts with `NOT COMPLETE`.
- **Keep what you verified apart from what you infer.** For what you verified, say how: the command, the page, the test. For what you infer, say from what.
- **Never fill a gap.** What you could not read, run or finish is named, with the reason. "Nothing found" is said only of what you looked at.
- **Take each time from a clock or a record,** with its time zone, and each number from the output that shows it.
- **Link** each issue, pull request, run or message you made or relied on. Link instead of copying.
- **Say what comes next and who does it.** What only the owner can do is an exact step, not a topic.
- **Leave out** secrets, personal data, what customers wrote, and the story of how you worked.

Do everything else before you write it: a run that ends in a tool call or a promise to go on has no result.
