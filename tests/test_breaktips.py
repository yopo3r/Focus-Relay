import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import breaktips  # noqa: E402
import i18n  # noqa: E402

BREAK = {"ejecutando": True, "modo": "P", "fase": "D", "idArranque": 123456, "sesionesTrabajoCompletadas": 2}
TIPS = ["a", "b", "c", "d", "e"]


class BreakTipsTests(unittest.TestCase):
    def test_only_the_pomodoro_break_counts(self):
        self.assertTrue(breaktips.is_break(BREAK))
        self.assertFalse(breaktips.is_break({**BREAK, "fase": "W"}))
        self.assertFalse(breaktips.is_break({**BREAK, "modo": "T"}))
        self.assertFalse(breaktips.is_break({**BREAK, "ejecutando": False}))
        self.assertFalse(breaktips.is_break(None))

    def test_tip_is_stable_during_one_break(self):
        day = date(2026, 11, 19)
        first = breaktips.tip_for(BREAK, TIPS, day)
        for secs in (300, 200, 1):                       # el reloj cambia, la idea no
            self.assertEqual(breaktips.tip_for({**BREAK, "segundos": secs}, TIPS, day), first)

    def test_tip_changes_from_one_break_to_the_next(self):
        day = date(2026, 11, 19)
        seen = {breaktips.tip_for({**BREAK, "sesionesTrabajoCompletadas": n}, TIPS, day) for n in range(1, 6)}
        self.assertEqual(len(seen), len(TIPS))           # cinco pausas seguidas, cinco ideas distintas

    def test_missing_or_bad_numbers_do_not_crash(self):
        self.assertIn(breaktips.tip_for({"idArranque": None, "sesionesTrabajoCompletadas": "x"}, TIPS), TIPS)
        self.assertEqual(breaktips.tip_for(BREAK, []), "")

    def test_next_tip_cycles_and_recovers(self):
        self.assertEqual(breaktips.next_tip("a", TIPS), "b")
        self.assertEqual(breaktips.next_tip("e", TIPS), "a")
        self.assertEqual(breaktips.next_tip("desconocida", TIPS), "a")
        self.assertEqual(breaktips.next_tip("a", []), "")

    def test_wanted_defaults_on(self):
        self.assertTrue(breaktips.wanted({}))
        self.assertTrue(breaktips.wanted(None))
        self.assertFalse(breaktips.wanted({"break_tips": False}))

    def test_notice_tip_matches_the_panel_and_respects_the_setting(self):
        i18n.set_language("es")
        panel = breaktips.tip_for(BREAK)
        self.assertEqual(breaktips.notice_tip({}, BREAK), panel)                  # aviso y Panel muestran la misma idea
        self.assertEqual(breaktips.notice_tip({"break_tips": False}, BREAK), "")
        self.assertEqual(breaktips.notice_tip({}, {**BREAK, "fase": "W"}), "")    # fuera de la pausa no hay idea
        self.assertEqual(breaktips.notice_tip({}, None), "")

    def test_every_language_has_the_same_number_of_ideas(self):
        counts = set()
        for code, _name in i18n.LANGS:
            tips = i18n.get("descansoSugerencias", code)
            self.assertIsInstance(tips, list, code)
            self.assertTrue(all(isinstance(x, str) and x.strip() for x in tips), code)
            counts.add(len(tips))
        self.assertEqual(len(counts), 1)
        self.assertGreaterEqual(counts.pop(), 10)

    def test_all_tips_use_the_active_language(self):
        i18n.set_language("en")
        try:
            self.assertEqual(breaktips.all_tips(), i18n.get("descansoSugerencias", "en"))
            self.assertNotEqual(breaktips.all_tips(), i18n.get("descansoSugerencias", "es"))
        finally:
            i18n.set_language("es")


if __name__ == "__main__":
    unittest.main()
