# Qualitative DUS rubric

Match each group to its paragraphs and Java snippets by `group_id`. Judge the supplied prose and examples. Use 0, 0.5, or 1. Use null and give a specific reason when a criterion has no matching rule.

## Text groups

- **Intent**. Score 1 for a clear local reason to use the component, action, or example. Score 0.5 for a mechanical description or a stated purpose that becomes a line-by-line translation. Score 0 for pure translation, a dump, or an unexplained snippet.
- **Code frequency**. Score 1 when the ratio is at most 0.75 and the group clearly describes one or two snippets. Score 0.5 when the ratio is above 0.75 and comments provide the explanation inside the code. Score 0 when the ratio is at least 0.9 and the snippet lacks a description.

## Paragraphs

- **Voice**. Score 1 for direct active or imperative prose, 0.5 for a mix with passive or wordy language, and 0 for predominantly passive or convoluted prose.
- **Density**. Score 1 for distinct, precise information, 0.5 for minor repetition, and 0 for substantial tautology or redundancy.

## Code snippets

Use the supplied line count, token count, complexity, and syntax or style findings. The ideal example is useful and usually 5–25 lines. Complexity 2–10 is preferred. Complexity 1 fits a short example with at least four tokens. Very short, long, or high-complexity examples warrant scrutiny. Score 1 for an illustrative example with at most one style error, 0.5 for a borderline example or two style errors, and 0 for a dump, trivial example, a serious syntax error, or three or more style errors.
