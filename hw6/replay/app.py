"""Offline educational password-strength checker (standard library only).

Basic heuristic for learning purposes -- NOT a breach check and NOT a
security guarantee. Use made-up sample passwords, never real ones.

Usage:
    python app.py          # interactive, hidden input
    python app.py --demo   # fixed fake examples, no input needed
"""
import getpass
import re
import sys
import warnings

MAX_LEN = 256
MIN_STRONG = 15
MIN_MODERATE = 8

# Small built-in list (lowercase). No network lookup is ever made.
COMMON = {
    "password", "123456", "12345678", "123456789", "qwerty", "abc123",
    "letmein", "welcome", "admin", "iloveyou", "monkey", "dragon",
    "football", "baseball", "sunshine", "princess", "trustno1", "login",
    "master", "shadow", "passw0rd", "p@ssw0rd", "111111", "000000",
}
KEYBOARD_ROWS = ("qwertyuiop", "asdfghjkl", "zxcvbnm", "1234567890")

DISCLAIMER = (
    "Basic heuristic only: not a breach check or a security guarantee.\n"
    "Use a MADE-UP sample, never a real password. Python cannot guarantee\n"
    "the value is erased from memory after checking."
)


def validate(pw):
    """Return an error message, or None if the input is acceptable."""
    if not 1 <= len(pw) <= MAX_LEN:
        return f"Rejected: length must be 1 to {MAX_LEN} characters."
    if not pw.isprintable():  # catches \n, \t, \x00, ESC, other control chars
        return "Rejected: control or non-printable characters are not allowed."
    return None


def _has_sequence(pw, run=4):
    low = pw.lower()
    for row in KEYBOARD_ROWS:  # forward or backward keyboard runs
        for i in range(len(row) - run + 1):
            chunk = row[i:i + run]
            if chunk in low or chunk[::-1] in low:
                return True
    for i in range(len(low) - run + 1):  # abcd / 4321 style code-point runs
        diffs = {ord(low[j + 1]) - ord(low[j]) for j in range(i, i + run - 1)}
        if diffs in ({1}, {-1}) and low[i:i + run].isalnum():
            return True
    return False


def rate(pw):
    """Return (rating, tips). Input is treated purely as data."""
    low = pw.lower()
    base = re.sub(r"[\d\W_]+$", "", low)  # "Password123!" -> "password"
    tips = []
    if low in COMMON or base in COMMON:
        tips.append("Avoid common passwords, even with digits/symbols added.")
    if re.fullmatch(r"(.{1,2})\1+", pw, re.DOTALL):
        tips.append("Avoid repeating one or two characters.")
    if len(pw) < MIN_MODERATE:
        tips.append(f"Use at least {MIN_STRONG} characters.")
    if tips:
        return "Weak", tips + ["Try a long passphrase of unrelated words."]
    if _has_sequence(pw):
        tips.append("Avoid obvious sequences like 'abcd', '1234', 'qwerty'.")
    if len(pw) < MIN_STRONG:
        tips.append(f"Lengthen it to {MIN_STRONG}+ characters.")
    if tips:
        return "Moderate", tips
    return "Stronger candidate", [
        "Use a unique password per site and a password manager.",
        "Enable multi-factor authentication where possible.",
    ]


def report(pw):
    """Build output text. It never contains the password itself."""
    err = validate(pw)
    if err:
        return err
    rating, tips = rate(pw)
    return "Rating: " + rating + "".join("\n  - " + t for t in tips)


DEMO = [  # (label shown, fake sample) -- labels avoid printing long strings
    ("password123!", "password123!"),
    ("'a' x 20", "a" * 20),
    ("long passphrase", "violet-tractor-pebble-orbit-canyon"),
    ("'x' x 257 (overlength)", "x" * 257),
]


def run_demo(out):
    print(DISCLAIMER + "\n\nDemo with fake examples:", file=out)
    for label, sample in DEMO:
        print(f"\n[{label}]\n{report(sample)}", file=out)
    return 0


def run_interactive(out, stdin, ask):
    if not stdin.isatty():
        print("Refusing: interactive terminal required (no piped input).", file=out)
        return 1
    print(DISCLAIMER, file=out)
    while True:
        try:
            with warnings.catch_warnings():
                # getpass falls back to ECHOED input when it cannot hide
                # typing; turn that warning into an error and refuse.
                warnings.simplefilter("error", getpass.GetPassWarning)
                pw = ask("\nMade-up sample (hidden; Enter to quit): ")
        except getpass.GetPassWarning:
            print("\nRefusing: terminal cannot hide input.", file=out)
            return 1
        except (EOFError, KeyboardInterrupt):
            print("\nBye.", file=out)
            return 0
        if pw == "":
            print("Bye.", file=out)
            return 0
        print(report(pw), file=out)
        del pw  # drop our reference; memory erasure is NOT guaranteed


def main(argv=None, out=None, stdin=None, ask=getpass.getpass):
    argv = sys.argv[1:] if argv is None else argv
    out = out or sys.stdout
    stdin = stdin or sys.stdin
    if argv == ["--demo"]:
        return run_demo(out)
    if argv:
        # Never echo unknown arguments: one might be a password.
        print("Usage: python app.py [--demo]  (passwords are never "
              "accepted as arguments)", file=out)
        return 2
    return run_interactive(out, stdin, ask)


if __name__ == "__main__":
    sys.exit(main())
