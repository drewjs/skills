---
name: ui-cleanup
description: Clean up a finished screen that looks generic, keeping the existing brand, tokens, and components.
disable-model-invocation: true
---

# ui-cleanup

Clean one finished screen that looks generic or templated. Keep this repository's brand, design tokens, components, and any locked visual direction.

1. Read design files, tokens, components, and agent instructions first. Stay inside the requested screen and the existing brand.
2. Keep the current colors, fonts, and visual direction. If the brand itself looks generic, say so in the report and leave the brand unchanged.
3. View the screen at desktop and mobile widths. Include loading, empty, error, and long-content states.
4. Remove decoration and text that carry no meaning: colored left stripes, gradients, emoji or sparkle icons, fake live dots, nested boxes, decorative numbers, and helper text that repeats a label.
5. Keep one primary action. Show badges only for exceptions. A normal row needs no status label.
6. Replace hype, vague button labels, and vague errors with specific wording. Remove invented facts or stats. Leave general prose editing to pstack's `unslop`.
7. Align content to shared edges. Reuse the repository's spacing, type scale, colors, and components.
8. Use one number format, one date format, and tabular numbers for amounts in a column.
9. Keep layout from shifting when content, images, or messages arrive. Use one loading pattern for the screen.
10. Make whole rows clickable where that fits, and keep nested controls working on their own. Persist filters in the URL. Keep private data out of the URL.
11. Leave motion and animation to dedicated animation skills.
12. Preserve user choices, useful information, features, keyboard behavior, and accessible names. Removing visible text must keep the accessible name.
13. Skip a rule when the element carries real meaning or is a deliberate brand choice. Color that encodes a calendar or status key stays.
14. Recheck the same widths and states. Confirm required data, actions, and links are still there.
15. Report what changed, what you left on purpose, and what you did not check.
16. If the same issue recurs and the repository already has a suitable linter, mention that linter. Do not add tooling unless asked.
17. Stay on the requested screen. Leave unrelated files unchanged.
18. Keep dates and amounts in the formats the data already uses.
19. After a cleanup, the screen should still do the same job with less noise.
20. Do not add a second filled button, a new type scale, or a new component set.
