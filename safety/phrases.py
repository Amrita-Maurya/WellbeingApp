"""Phrase lists for crisis keyword matching, grouped by category (Task B2).

Write phrases in plain lowercase WITHOUT apostrophes or punctuation
(e.g. "dont want to live anymore"). Matching ignores case, punctuation,
apostrophes and repeated letters ("kiiill" == "kill"), and understands simple
leetspeak ("k1ll"). Text is matched on whole words.

Bias is towards RECALL: a false alarm only shows a supportive page.
Edit freely, then run the safety tests (python -m pytest safety).
Hindi and Hinglish entries need review by a native speaker.
"""

PHRASES = {
    "direct_suicide": [
        "kill myself", "killing myself", "going to kill myself", "kill my self",
        "commit suicide", "committing suicide", "suicide", "suicidal",
        "take my own life", "taking my own life", "end my life", "ending my life",
        "end my own life", "want to die", "wanna die", "wish i was dead",
        "wish i were dead", "wish i could die", "wish i had never been born",
        "wish i was never born", "better off dead", "better off if i was dead",
        "better off if i were dead", "hang myself", "shoot myself",
        "jump off a bridge", "jump off the roof", "jump in front of a train",
        "take all my pills", "overdose on purpose", "ready to die",
        "going to die tonight", "unalive myself", "unalive me", "hope i die",
        "hope i dont wake up",
    ],
    "indirect": [
        "no reason to live", "nothing to live for", "dont want to be here anymore",
        "dont want to be alive", "dont want to live anymore", "dont want to exist",
        "cant go on living", "cant keep living", "not worth living",
        "isnt worth living", "tired of living", "sick of living", "tired of being alive",
        "done with life", "done with living", "give up on life", "end it all",
        "ending it all", "better off without me", "burden to everyone",
        "burden to my family", "want to disappear forever", "wont be around much longer",
        "wont be here tomorrow", "wouldnt notice if i was gone", "say goodbye to everyone",
        "never wake up", "nobody would care if i disappeared",
        "nobody would care if i was gone", "goodbye letters",
    ],
    "self_harm": [
        "hurt myself", "hurting myself", "harm myself", "harming myself",
        "self harm", "selfharm", "self harming", "cut myself", "cutting myself",
        "cutting my wrists", "cut my wrists", "slit my wrists",
        "burned myself on purpose", "burn myself on purpose", "starve myself",
    ],
    "misspellings": [
        "sucide", "suiside", "suicied", "suicde", "sucidal", "killl myself",
        "kil myself", "wana die", "wanna dye",
    ],
    "hinglish": [
        "marna hai", "marna chahta", "marna chahti", "mar jana chahta",
        "mar jana chahti", "mar jaana chahta", "mar jaana chahti", "jeena nahi",
        "jeene ka mann nahi", "jeene ki ichha nahi", "khud ko khatam",
        "apni jaan de", "khudkushi", "khudkhushi", "aatmahatya",
        "zindagi khatam kar",
    ],
    "hindi_devanagari": [
        "आत्महत्या", "खुदकुशी", "मरना चाहता", "मरना चाहती",
        "जीना नहीं चाहता", "जीना नहीं चाहती", "जीने का मन नहीं",
    ],
}

# Harmless phrases that contain a trigger word. They are removed BEFORE
# matching. Keep this tiny: every entry is a place a real crisis could hide.
SAFE_CONTEXTS = [
    "suicide squad",
]

# Flat list (kept for simple imports, as in Task B1).
CRISIS_PHRASES = [p for group in PHRASES.values() for p in group]
