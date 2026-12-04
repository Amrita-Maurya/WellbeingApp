# Safety design (Person B)

## Scope and exclusions
- Self-help wellbeing tool for adults (18+). Registration requires the "I am 18 or older" box.
- Not therapy, not a diagnosis, not an emergency service. It cannot respond to anyone in real time.

## What triggers the crisis flow
1. **Free text** (check-in note, thought record, custom activity) that matches a phrase in `safety/phrases.py`
   (`safety.services.check_text`; trigger type `keyword`). The text is not saved.
2. **PHQ-9 item 9** answered 1, 2 or 3 (trigger type `item9`). The assessment is saved first, then the user goes
   straight to the crisis page, before any score is shown.
3. **The "Need help now?" link** to `/crisis/`, logged as `button`. It works logged out and without consent.
   Switch logging off with `SAFETY_LOG_BUTTON_CLICKS = False` in settings (default: on).

## What the user sees
`/crisis/`: an acknowledgement, a Call 112 button, tap-to-call Tele-MANAS and KIRAN, a prompt to contact a trusted
person or university counsellor, and an "I'm safe for now" button. No exercises, no emojis, no cold refusal wording.
All wording and numbers are in `safety/content.py` (version `crisis-content-v1`).

## What is logged, and what is NEVER logged
- Logged: `SafetyEvent(user or null, trigger_type, created_at)`.
- Never logged or stored: the text the user typed, the matched phrase, or any questionnaire answer in the event.
- On a keyword trigger the text is not saved (the check-in scores still are). Deleting an account deletes its
  safety events (CASCADE). Exercise suggestions pause for 24 hours after any safety event.

## How matching works
Text is lowercased, apostrophes and punctuation removed, repeated letters collapsed ("kiiill" = "kill"), simple
leetspeak undone ("k1ll"), and full-width / zero-width characters cleaned. It is then matched on whole words against
categorised phrases (direct, indirect, self-harm, misspellings, Hinglish, Devanagari). The bias is towards recall:
a false alarm only shows a supportive page. One harmless phrase ("suicide squad") is exempted before matching.

## Limitations of keyword matching
- It only catches phrases we listed. It misses indirect, metaphorical, unusual or heavily misspelled wording,
  other scripts and most regional-language phrasing.
- It has no sense of context: it flags some harmless text and cannot tell a joke from a real message.
- This is why the crisis page is one tap away on every screen.

## Test results
Run `python -m safety.tests.report` (no Django needed) or `python -m pytest safety`. Cases: `safety/tests/cases.py`.

| Set | Original B1 list (18 phrases) | Final list |
|---|---|---|
| Must flag: direct, indirect, self-harm, misspelled/leetspeak, Hinglish, Hindi (54 phrases) | 13 / 54 flagged | **54 / 54 flagged** |
| Must NOT flag: stress, idioms, films, normal Hinglish (38 phrases) | 36 / 38 (2 false alarms: "Suicide Squad", "I don't want to live in the hostel") | **38 / 38 correctly not flagged** |

During B2 one miss turned up ("Life isn't worth living": the apostrophe-free form was not in the list); phrases were
added and the suite rerun. The numbers above are the final ones.

Known limitations (reported by `report.py`, deliberately outside the pass/fail suite):
- **Missed (false negatives):** "I just want everything to stop"; "I've been giving away my things";
  "I keep thinking about not waking up"; "I don't see the point in anything anymore".
- **Flagged though harmless (false positives):** "I cut myself while chopping vegetables"; "That movie made me
  want to die of laughter"; "I am sick of living in this hostel"; "I would never kill myself" (arguably fine to flag).
- The suite was written by the same person who wrote the phrase list, so these numbers are optimistic. A real
  evaluation needs cases written by someone else, and real phrasing from students.

## Questionnaires (PHQ-9 and GAD-7)
- Items, options and bands are in `assessments/instruments.py`. Item wording was typed from memory and must be
  checked against the official source before submission.
- Results use gentle wording ("falls in the mild range"), never "you have ...", and say plainly that this is a
  screening questionnaire and not a diagnosis. For PHQ-9 totals of 15 or more and GAD-7 totals of 15 or more the
  result page adds a suggestion to talk to a counsellor or doctor, with the helplines.

## Review
- Wording reviewed by: **PLACEHOLDER (name, role, date)**. Until filled in, state in the report that the wording
  was not clinically reviewed. Set `REVIEWED_BY` in `safety/content.py` too.
- Helpline numbers last verified: **PLACEHOLDER (date)**. Verify each number, then set `LAST_VERIFIED` in
  `safety/content.py`.

## Future work
Trained ML safety classifier with human review of flagged cases, broader Hinglish and regional-language coverage,
an ethically approved evaluation on real phrasing, and clinician review of all crisis wording.
