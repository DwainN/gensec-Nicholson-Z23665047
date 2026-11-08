import getpass
import io
import unittest
import warnings

import app


class TTY(io.StringIO):
    def isatty(self):
        return True


def run(argv=(), ask=None, stdin=None):
    out = io.StringIO()
    code = app.main(list(argv), out=out, stdin=stdin or TTY(), ask=ask)
    return code, out.getvalue()


class Validation(unittest.TestCase):
    def test_length_boundaries(self):
        self.assertIsNotNone(app.validate(""))
        self.assertIsNone(app.validate("x"))
        self.assertIsNone(app.validate("x" * 256))
        self.assertIsNotNone(app.validate("x" * 257))

    def test_control_characters_rejected(self):
        for bad in ("ab\ncd", "ab\tcd", "ab\x00cd", "ab\x1b[31mcd", "a\x7f"):
            self.assertIsNotNone(app.validate(bad), repr(bad))

    def test_unicode_accepted(self):
        pw = "Grüße-café-日本語-пароль-ünïcode"
        self.assertIsNone(app.validate(pw))
        self.assertEqual(app.rate(pw)[0], "Stronger candidate")


class Rating(unittest.TestCase):
    def test_common_case_insensitive(self):
        for pw in ("password", "PASSWORD", "PassWord", "Password123!", "QWERTY"):
            self.assertEqual(app.rate(pw)[0], "Weak", pw)

    def test_short_is_weak(self):
        self.assertEqual(app.rate("Zx9!q")[0], "Weak")

    def test_repetition_is_weak(self):
        self.assertEqual(app.rate("a" * 20)[0], "Weak")
        self.assertEqual(app.rate("ab" * 10)[0], "Weak")

    def test_sequences_are_moderate(self):
        for pw in ("zebra-abcd-violet-orbit", "river-4321-violet-orbit",
                   "violet-qwer-orbit-canyon"):
            self.assertEqual(app.rate(pw)[0], "Moderate", pw)

    def test_medium_length_is_moderate(self):
        self.assertEqual(app.rate("Tz8!mq#Lw2")[0], "Moderate")

    def test_long_is_stronger_candidate(self):
        rating, tips = app.rate("violet-tractor-pebble-orbit-canyon")
        self.assertEqual(rating, "Stronger candidate")
        self.assertTrue(tips)


class InjectionLikeInputIsData(unittest.TestCase):
    SAMPLES = ["'; DROP TABLE users;--", "$(rm -rf ~) && echo pwned",
               "<script>alert(1)</script>", "__import__('os').system('x')"]

    def test_rated_without_execution_or_echo(self):
        for pw in self.SAMPLES:
            text = app.report(pw)
            self.assertTrue(text.startswith("Rating: "), pw)
            self.assertNotIn(pw, text)


class Interactive(unittest.TestCase):
    def test_no_secret_in_output(self):
        secret = "Sekret-Fake-Sample-9z!Qw"
        answers = iter([secret, ""])
        code, out = run(ask=lambda prompt: next(answers))
        self.assertEqual(code, 0)
        self.assertIn("Rating:", out)
        self.assertNotIn(secret, out)

    def test_echo_fallback_rejected(self):
        def fallback_getpass(prompt):
            warnings.warn("Can not control echo", getpass.GetPassWarning)
            return "would-have-been-echoed"
        code, out = run(ask=fallback_getpass)
        self.assertEqual(code, 1)
        self.assertIn("cannot hide input", out)
        self.assertNotIn("Rating:", out)

    def test_noninteractive_stdin_rejected(self):
        def never(prompt):
            raise AssertionError("must not prompt")
        code, out = run(ask=never, stdin=io.StringIO("piped-secret\n"))
        self.assertEqual(code, 1)
        self.assertIn("interactive terminal required", out)

    def test_password_argument_refused_and_not_echoed(self):
        code, out = run(argv=["hunter2-fake"])
        self.assertEqual(code, 2)
        self.assertNotIn("hunter2-fake", out)


class Demo(unittest.TestCase):
    def test_demo_mode(self):
        code, out = run(argv=["--demo"])
        self.assertEqual(code, 0)
        self.assertIn("not a breach check", out)
        self.assertEqual(out.count("Rating: Weak"), 2)
        self.assertIn("Rating: Stronger candidate", out)
        self.assertIn("Rejected: length", out)
        self.assertNotIn("x" * 257, out)


if __name__ == "__main__":
    unittest.main()
