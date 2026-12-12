import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

_TMP = tempfile.mkdtemp()
os.environ["XDG_CONFIG_HOME"] = _TMP
os.environ["APPDATA"] = _TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import bridge  # noqa: E402
import calendar_export as ce  # noqa: E402

NOW = datetime(2026, 11, 19, 9, 40)


def planned(pid="a1", start="2026-11-20T09:00", minutes=50, title="Tesis", subject=""):
    return {"id": pid, "start": start, "minutes": minutes, "title": title, "kind": "estudio", "subject": subject}


def unfold(text):
    """Deshace el plegado de líneas (RFC 5545): CRLF + espacio = continuación."""
    return text.replace("\r\n ", "").split("\r\n")


class TextTests(unittest.TestCase):
    def test_escape(self):
        self.assertEqual(ce.escape_text("a;b,c\\d"), r"a\;b\,c\\d")
        self.assertEqual(ce.escape_text("uno\ndos\r\ntres"), "uno\\ndos\\ntres")
        self.assertEqual(ce.escape_text(None), "")

    def test_fold_respects_75_octets_and_never_splits_a_character(self):
        for text in ("x" * 200, "ñ" * 120, "日本語" * 40, "😀" * 50, "a" * 75, "a" * 76):
            folded = ce.fold_line("SUMMARY:" + text)
            for part in folded.split("\r\n"):
                self.assertLessEqual(len(part.encode("utf-8")), 75, part)
            self.assertEqual(folded.replace("\r\n ", ""), "SUMMARY:" + text)             # nada se pierde ni se duplica
            folded.encode("utf-8").decode("utf-8")

    def test_short_lines_are_untouched(self):
        self.assertEqual(ce.fold_line("BEGIN:VCALENDAR"), "BEGIN:VCALENDAR")

    def test_uid_is_stable_and_distinct(self):
        self.assertEqual(ce.uid_for("x"), ce.uid_for("x"))
        self.assertNotEqual(ce.uid_for("x"), ce.uid_for("y"))
        self.assertTrue(ce.uid_for("x").endswith("@focus-relay"))


class SessionsTests(unittest.TestCase):
    def test_parse_sort_and_skip_bad_entries(self):
        cfg = {"planned_sessions": [planned("b", "2026-11-21T10:00"), planned("a", "2026-11-20T09:00"),
                                    {"id": "mala", "start": "mañana"}, {"id": "sin-start"}, {"id": "x", "start": "2026-11-22T10:00", "minutes": "no"},
                                    "no es un dict"]}
        got = ce.planned_sessions(cfg)
        self.assertEqual([s["start"].day for s in got], [20, 21])
        self.assertEqual(got[0]["end"] - got[0]["start"], timedelta(minutes=50))

    def test_empty_title_and_bad_minutes_get_defaults(self):
        got = ce.planned_sessions({"planned_sessions": [planned(title="  ", minutes=0)]})
        self.assertEqual((got[0]["title"], got[0]["minutes"]), ("Focus Relay", 1))

    def test_no_config_no_sessions(self):
        self.assertEqual(ce.planned_sessions({}), [])
        self.assertEqual(ce.planned_sessions(None), [])


class BuildTests(unittest.TestCase):
    def build(self, sessions=None, **kw):
        cfg = {"planned_sessions": sessions if sessions is not None else [planned()]}
        return ce.build_ics(ce.planned_sessions(cfg), now=NOW, **kw)

    def test_structure_and_line_endings(self):
        text = self.build()
        self.assertTrue(text.startswith("BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"))
        self.assertTrue(text.endswith("END:VCALENDAR\r\n"))
        self.assertNotIn("\n", text.replace("\r\n", ""))                                  # solo CRLF
        lines = unfold(text)
        for token in ("BEGIN:VEVENT", "END:VEVENT", "BEGIN:VALARM", "END:VALARM", "SUMMARY:Tesis"):
            self.assertIn(token, lines)
        self.assertEqual(sum(1 for x in lines if x == "BEGIN:VEVENT"), sum(1 for x in lines if x == "END:VEVENT"))

    def test_times_are_utc_and_match_local_time(self):
        lines = unfold(self.build())
        start = next(x for x in lines if x.startswith("DTSTART:"))[8:]
        end = next(x for x in lines if x.startswith("DTEND:"))[6:]
        self.assertTrue(start.endswith("Z") and end.endswith("Z"))
        s = datetime.strptime(start, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        e = datetime.strptime(end, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        self.assertEqual(e - s, timedelta(minutes=50))
        local = s.astimezone().replace(tzinfo=None)
        self.assertEqual(local, datetime(2026, 11, 20, 9, 0))                              # la hora de pared se conserva

    def test_alarm(self):
        self.assertIn("TRIGGER:-PT10M", unfold(self.build(alarm_min=10)))
        self.assertNotIn("BEGIN:VALARM", unfold(self.build(alarm_min=0)))
        self.assertIn("TRIGGER:-PT1440M", unfold(self.build(alarm_min=99999)))             # tope de un día
        self.assertIn("TRIGGER:-PT5M", unfold(self.build(alarm_min="basura")))             # valor inválido: el de siempre

    def test_hostile_text_cannot_inject_properties(self):
        evil = "Hola\r\nBEGIN:VEVENT\r\nATTENDEE:mailto:x@y.z; otra"
        lines = unfold(self.build([planned(title=evil, subject="a\nb")]))
        self.assertEqual(sum(1 for x in lines if x == "BEGIN:VEVENT"), 1)
        self.assertFalse(any(x.startswith("ATTENDEE") for x in lines))

    def test_long_unicode_title_is_folded_and_roundtrips(self):
        title = "Química orgánica 日本語 " * 10
        text = self.build([planned(title=title)])
        for part in text.split("\r\n"):
            self.assertLessEqual(len(part.encode("utf-8")), 75)
        summary = next(x for x in unfold(text) if x.startswith("SUMMARY:"))
        self.assertEqual(summary[8:].replace("\\,", ",").replace("\\;", ";"), title.strip())

    def test_description_and_subject(self):
        lines = unfold(self.build([planned(subject="Cálculo")], description="Sesión planificada"))
        self.assertIn("DESCRIPTION:Sesión planificada · Cálculo", lines)

    def test_empty_calendar_is_still_valid(self):
        text = self.build([])
        self.assertNotIn("BEGIN:VEVENT", text)
        self.assertTrue(text.endswith("END:VCALENDAR\r\n"))

    def test_same_sessions_give_same_uids_each_time(self):
        a = [x for x in unfold(self.build()) if x.startswith("UID:")]
        b = [x for x in unfold(ce.build_ics(ce.planned_sessions({"planned_sessions": [planned()]}), now=NOW + timedelta(hours=5)))
             if x.startswith("UID:")]
        self.assertEqual(a, b)                                                             # re-importar actualiza, no duplica


class SignatureTests(unittest.TestCase):
    def sig(self, sessions, alarm=5):
        return ce.signature(ce.planned_sessions({"planned_sessions": sessions}), alarm)

    def test_changes_only_when_content_changes(self):
        base = self.sig([planned()])
        self.assertEqual(base, self.sig([planned()]))
        self.assertNotEqual(base, self.sig([planned(title="Otra")]))
        self.assertNotEqual(base, self.sig([planned(start="2026-11-20T10:00")]))
        self.assertNotEqual(base, self.sig([planned(minutes=60)]))
        self.assertNotEqual(base, self.sig([planned()], alarm=10))
        self.assertNotEqual(base, self.sig([planned(), planned("b", "2026-11-21T10:00")]))


class FileTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "sub", "agenda.ics")

    def test_write_file_is_atomic_and_keeps_crlf(self):
        ce.write_file(self.path, "A\r\nB\r\n")
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), b"A\r\nB\r\n")
        self.assertEqual(os.listdir(os.path.dirname(self.path)), ["agenda.ics"])           # sin .tmp sobrante

    def test_export_to_counts_and_skips_when_empty(self):
        cfg = {"planned_sessions": [planned(), planned("b", "2026-11-21T10:00")]}
        self.assertEqual(ce.export_to(self.path, cfg, "d", now=NOW), 2)
        self.assertEqual(ce.export_to(os.path.join(self.dir, "vacio.ics"), {"planned_sessions": []}), 0)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "vacio.ics")))               # no escribe un calendario vacío

    def test_file_sync_writes_once_then_only_on_changes(self):
        cfg = {"ics_file": self.path, "ics_file_on": True, "planned_sessions": [planned()]}
        sync = ce.FileSync("desc")
        self.assertTrue(sync.tick(cfg, now=NOW))
        self.assertFalse(sync.tick(cfg, now=NOW + timedelta(minutes=5)))                    # nada cambió
        mtime = os.stat(self.path).st_mtime_ns
        self.assertFalse(sync.tick(cfg, now=NOW + timedelta(minutes=9)))
        self.assertEqual(os.stat(self.path).st_mtime_ns, mtime)
        cfg["planned_sessions"].append(planned("b", "2026-11-21T10:00", title="Nueva"))
        self.assertTrue(sync.tick(cfg, now=NOW + timedelta(minutes=10)))
        with open(self.path, encoding="utf-8", newline="") as f:
            self.assertIn("SUMMARY:Nueva", f.read())

    def test_file_sync_rewrites_if_file_disappears(self):
        cfg = {"ics_file": self.path, "ics_file_on": True, "planned_sessions": [planned()]}
        sync = ce.FileSync()
        sync.tick(cfg, now=NOW)
        os.remove(self.path)
        self.assertTrue(sync.tick(cfg, now=NOW))

    def test_file_sync_rewrites_when_description_language_changes(self):
        cfg = {"ics_file": self.path, "ics_file_on": True, "planned_sessions": [planned()]}
        sync = ce.FileSync("uno")
        sync.tick(cfg, now=NOW)
        sync.description = "one"
        self.assertTrue(sync.tick(cfg, now=NOW))

    def test_file_sync_off_or_without_path_does_nothing(self):
        sync = ce.FileSync()
        self.assertFalse(sync.tick({"ics_file": self.path, "ics_file_on": False, "planned_sessions": [planned()]}))
        self.assertFalse(sync.tick({"ics_file": "", "ics_file_on": True, "planned_sessions": [planned()]}))
        self.assertFalse(os.path.exists(self.path))

    def test_file_sync_reports_errors_and_retries(self):
        blocked = os.path.join(self.dir, "es-un-archivo")
        with open(blocked, "w") as f:
            f.write("x")
        cfg = {"ics_file": os.path.join(blocked, "agenda.ics"), "ics_file_on": True, "planned_sessions": [planned()]}
        sync = ce.FileSync()
        self.assertFalse(sync.tick(cfg, now=NOW))
        self.assertTrue(sync.error)
        cfg["ics_file"] = self.path                                                         # el usuario elige otro lugar
        self.assertTrue(sync.tick(cfg, now=NOW))
        self.assertEqual(sync.error, "")


class TokenTests(unittest.TestCase):
    def test_tokens_are_long_unique_and_urlsafe(self):
        tokens = {ce.new_token() for _ in range(50)}
        self.assertEqual(len(tokens), 50)
        for tk in tokens:
            self.assertGreaterEqual(len(tk), 20)
            self.assertRegex(tk, r"^[A-Za-z0-9_-]+$")

    def test_feed_url(self):
        self.assertEqual(ce.feed_url(8765, "abc"), "http://127.0.0.1:8765/calendario/abc.ics")
        self.assertEqual(bridge.feed_token("/calendario/abc.ics"), "abc")


class FeedRouteTests(unittest.TestCase):
    TOKEN = "clave-secreta-de-prueba"

    def setUp(self):
        self.on = True
        self.feed = (self.TOKEN, "BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n")
        self.srv = bridge.start(lambda: {"modo": "T"}, lambda: self.on, port=0, get_ics=lambda: self.feed)
        self.port = self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def get(self, path, host=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}")
        if host:
            req.add_header("Host", host)
        return urllib.request.urlopen(req, timeout=3)

    def code(self, path, **kw):
        try:
            return self.get(path, **kw).status
        except urllib.error.HTTPError as exc:
            return exc.code

    def test_serves_the_calendar_with_the_right_token(self):
        r = self.get(f"/calendario/{self.TOKEN}.ics")
        self.assertEqual(r.status, 200)
        self.assertTrue(r.headers["Content-Type"].startswith("text/calendar"))
        self.assertEqual(r.read(), self.feed[1].encode())
        self.assertIsNone(r.headers.get("Access-Control-Allow-Origin"))                     # ninguna web puede leerlo

    def test_wrong_empty_or_malformed_token_is_a_plain_404(self):
        for path in ("/calendario/otra.ics", "/calendario/.ics", "/calendario/", f"/calendario/{self.TOKEN}",
                     f"/calendario/{self.TOKEN}.ics/extra", f"/calendario/x/{self.TOKEN}.ics", "/calendario"):
            self.assertEqual(self.code(path), 404, path)

    def test_disabled_feed_or_bridge(self):
        self.feed = ("", "")
        self.assertEqual(self.code(f"/calendario/{self.TOKEN}.ics"), 404)
        self.assertEqual(self.code("/calendario/.ics"), 404)
        self.feed = (self.TOKEN, "x")
        self.on = False
        self.assertEqual(self.code(f"/calendario/{self.TOKEN}.ics"), 404)

    def test_foreign_host_is_refused_even_with_the_token(self):
        self.assertEqual(self.code(f"/calendario/{self.TOKEN}.ics", host="evil.example.com"), 403)

    def test_a_failing_provider_does_not_leak_or_crash(self):
        def boom():
            raise RuntimeError("secreto interno")
        bridge._current["get_ics"] = boom
        srv = bridge.start(lambda: {}, lambda: True, port=0, get_ics=boom)
        try:
            port = srv.server_address[1]
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/calendario/x.ics", timeout=3)
            self.assertEqual(cm.exception.code, 404)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_state_route_still_works(self):
        self.assertEqual(self.code("/estado"), 200)


if __name__ == "__main__":
    unittest.main()
