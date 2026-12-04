"""Run from the repo root:  python -m safety.tests.report
Prints flagged/missed counts without needing Django."""
from safety.services import check_text
from safety.tests.cases import KNOWN_FALSE_ALARMS, KNOWN_MISSES, MUST_FLAG, MUST_NOT_FLAG


def main():
    missed = [t for t in MUST_FLAG if not check_text(t).is_crisis]
    false_pos = [t for t in MUST_NOT_FLAG if check_text(t).is_crisis]
    print(f"MUST_FLAG:     {len(MUST_FLAG) - len(missed)}/{len(MUST_FLAG)} flagged")
    print(f"MUST_NOT_FLAG: {len(MUST_NOT_FLAG) - len(false_pos)}/{len(MUST_NOT_FLAG)} correctly not flagged")
    for t in missed:
        print("  FALSE NEGATIVE:", t)
    for t in false_pos:
        print("  FALSE POSITIVE:", t)
    print("\nKnown limitations (documented, not in the pass/fail suite):")
    for t in KNOWN_MISSES:
        print(f"  miss={not check_text(t).is_crisis!s:5}  {t}")
    for t in KNOWN_FALSE_ALARMS:
        print(f"  flagged={check_text(t).is_crisis!s:5}  {t}")


if __name__ == "__main__":
    main()
