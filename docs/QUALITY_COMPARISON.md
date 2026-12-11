# Concept Desk: before and after

11 December 2026. Same five ideas. "Before" is the audit: one run each. "After" is two final rounds (c, d), plus three repeats (e, f) for runs that were cut short or went wrong. Two earlier trial rounds (a, b) were used to find mistakes and are not counted.

## Summary

| Measure | Before | After |
|---|---|---|
| Statements that something doesn't exist, presented as verified or inferred | 29 of 39 | 2 of 33. Both in the rainwater reports, both fixed since |
| Verified statements, checked by hand (excluding product descriptions and exact quotes) | 8: 3 supported, 2 partly, 3 wrong | 23: 16 supported, 6 partly, 1 wrong |
| Average tokens, normal run | 15,208 | 13,252 (13% fewer) |
| Average time, normal run | 38 s | 45 s (7 s slower, because it now reads full pages) |
| Tests | 144 backend, 5 frontend | 209 backend, 5 frontend, all passing |

"Normal" leaves out three of the 13 final runs. Two lost the reading step to AI rate limits (6,929 and 7,293 tokens). One had its writing step done by OpenRouter's backup model (25,815 tokens, 113 s). The two earlier trial rounds had a similar expensive case.

**Correction to the audit:** its "Time" column (58, 30, 42, 52, 33 s) was really the number of sources. The true times were 37, 37, 48, 32 and 38 s.

## Scores

Order: similarity, differentiation, feasibility, research, opportunity. A dash means not enough evidence.

| Idea | Before | Round c | Round d | Repeat |
|---|---|---|---|---|
| To-do and habit app | 71, 16, 90, 86, 55 | 90, 10, 70, 30, – | 90, 10, 50, 90, – (rate limited) | 90, 10, 50, 30, – |
| Vet drug compliance | 71, 8, 85, 32, 48 | 90, 10, 50, 50, – | 90, 30, 50, 50, 30 | |
| Rainwater study | 36, 50, 78, 95, 48 | 70, 50, 50, 90, 50 | 50, 70, 50, 50, 70 | |
| Helmet sensor | 58, 39, 68, 95, 48 | 70, 50, 30, 90, 30 | –, –, 30, 90, – (fault, fixed) | 70, 50, 30, 70, 30 |
| Hair compost tree | 38, 56, 85, 55, 66 | 70, 30, 50, 90, – (rate limited) | 70, 50, 50, 50, 50 | 30, 70, 30, 50, 30 |

The compost idea no longer scores 85 for feasibility. Scores still move between runs, because the searches and the AI's reading differ each time. Research and the compost idea move most.

## Competitors

| Idea | Before | After | Verdict |
|---|---|---|---|
| To-do | ActionList, FirstHabbit, To Do List Habit Tracker, three weaker ones | ActionList, TickTick, Levla, FirstHabbit, Habit Now, Streaks and others | Better |
| Vet | VetSnap, StableTrack, CS Logbook, Vet S8, PetChart, CSI-360 | VetSnap, Vet Controlled Substance Log, LogRx, CUBEX, RationalGo | Not better. Five earlier names were missed, different ones found |
| Helmet | Tocsen, plus a bike computer. Four found but thrown away | Tocsen, ABUS QUIN, ICEdot, Specialized ANGi | Better |
| Compost | Four loosely related | MemoriTree, Better Place, Clic Recycle, and some poor matches, such as Arbor Day Foundation marked "direct" | Still weak |

Round d of the helmet listed no competitors. The AI had written longer names than the pages use ("Tocsen Crash Sensor"), and the name check rejected them all. Replaying that same run on the fixed code gives Tocsen and ICEdot as direct, Garmin and ANGi as alternatives.

## Examples

- **To-do app.** Before: "automated reminders" was the unmet need, though three listed products offer reminders. After: that claim is removed if any product page mentions it. A test replays this.
- **Vet.** After, with a source quote: "Emergency care, on-call treatments, mobile services ... can further strain documentation". Labelled a documented need.
- **Rainwater.** Before: a Plotly dashboard and "market differentiation". After: rain collectors, FTIR microscopy and mixed-effects regression.
- **Compost.** Before: React, Node.js, Postgres, AWS. After: mail-in kits, small outdoor beds, a nursery partner and a pilot with 5 to 10 families. One website package was still suggested.

## Relevance

Better: products found in articles are kept, non-software ideas rarely get software advice, and GitHub is kept for firmware and simulations. Still noisy: a Spider-Man tracker appeared among the helmet's code projects, tutorial to-do apps under the to-do idea, and a paper on livestock keratin was quoted as a "need" for the compost idea.

## Remaining weaknesses

1. Claim checks match words. They cannot judge meaning: one verified statement gave the wrong year for a poll (2016, source says 2015).
2. A quoted need can be real but off-topic, or come from a seller's blog.
3. Competitor lists vary from run to run.
4. Gemini's stronger model had no quota all day, so Groq or OpenRouter wrote every report.
5. Semantic Scholar refused every request. Many sites block full-page reading.
6. Scores and confidence are rules of thumb.
7. The last fix (product names) was checked by replay and tests, not by another full live round.
