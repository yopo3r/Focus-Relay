import csv
import io
import os
import sys
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import report  # noqa: E402


def ts(day, hour=10):
    return datetime(2026, 11, day, hour).timestamp()


def sess(label, minutes, day=10, mode="T", hour=10):
    return {"actividad": label, "duracion_seg": minutes * 60, "modo": mode, "epoch": ts(day, hour), "completada": True}


LOG = [
    sess("Tesis / Capítulo 2", 50, 10),
    sess("tesis / capítulo 2", 25, 11),                  # mismo proyecto y tarea con otra grafía
    sess("Tesis / Bibliografía", 30, 11),
    sess("Tesis", 10, 12),                               # proyecto sin tarea
    sess("EL5030", 60, 12),
    sess("EL5030", 5, 12, mode="D"),                     # un descanso no cuenta como enfoque
    sess("", 20, 12),
    sess("Fuera de rango", 99, 1),                       # antes del período
]
START, END = date(2026, 11, 9), date(2026, 11, 15)


class SplitTests(unittest.TestCase):
    def test_split_label(self):
        self.assertEqual(report.split_label("Tesis / Capítulo 2"), ("Tesis", "Capítulo 2"))
        self.assertEqual(report.split_label("Tesis"), ("Tesis", ""))
        self.assertEqual(report.split_label(""), ("", ""))
        self.assertEqual(report.split_label(None), ("", ""))
        self.assertEqual(report.split_label("A/B/C"), ("A", "B/C"))      # solo la primera barra separa
        self.assertEqual(report.split_label("  Tesis  /  Cap 1 "), ("Tesis", "Cap 1"))


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.rep = report.build(LOG, START, END)
        self.by = {p["name"]: p for p in self.rep["projects"]}

    def test_totals_only_count_focus_inside_the_period(self):
        self.assertEqual(self.rep["seconds"], (50 + 25 + 30 + 10 + 60 + 20) * 60)
        self.assertEqual(self.rep["sessions"], 6)
        self.assertEqual(sum(p["seconds"] for p in self.rep["projects"]), self.rep["seconds"])
        self.assertAlmostEqual(sum(p["share"] for p in self.rep["projects"]), 1.0)

    def test_case_and_spacing_do_not_split_a_project(self):
        self.assertIn("Tesis", self.by)
        self.assertNotIn("tesis", self.by)
        tesis = self.by["Tesis"]
        self.assertEqual(tesis["sessions"], 4)
        self.assertEqual(tesis["seconds"], (50 + 25 + 30 + 10) * 60)

    def test_tasks_group_and_sort_by_time(self):
        names = [x["name"] for x in self.by["Tesis"]["tasks"]]
        self.assertEqual(names[0], "Capítulo 2")                          # 75 min, la que más tiempo suma
        chapter = self.by["Tesis"]["tasks"][0]
        self.assertEqual((chapter["seconds"], chapter["sessions"]), (75 * 60, 2))
        self.assertIn("", names)                                          # la sesión «Tesis» sin tarea

    def test_project_without_subtasks_has_no_breakdown(self):
        self.assertEqual(self.by["EL5030"]["tasks"], [])
        self.assertEqual(self.by[""]["tasks"], [])                        # sin etiqueta

    def test_projects_are_sorted_by_time(self):
        secs = [p["seconds"] for p in self.rep["projects"]]
        self.assertEqual(secs, sorted(secs, reverse=True))

    def test_empty_period(self):
        rep = report.build(LOG, date(2027, 1, 1), date(2027, 1, 7))
        self.assertEqual((rep["seconds"], rep["sessions"], rep["projects"]), (0, 0, []))

    def test_bad_durations_are_ignored(self):
        log = [{"actividad": "X", "duracion_seg": None, "modo": "T", "epoch": ts(10)},
               {"actividad": "X", "duracion_seg": -5, "modo": "T", "epoch": ts(10)}]
        rep = report.build(log, START, END)
        self.assertEqual(rep["seconds"], 0)


class RowsAndCsvTests(unittest.TestCase):
    def test_rows_use_names_for_empty_labels(self):
        rep = report.build(LOG, START, END)
        rows = report.rows(rep, "(sin proyecto)", "(sin tarea)")
        self.assertIn(("(sin proyecto)", "", 1, 20 * 60, round(100 * 20 / 195, 1)), rows)
        self.assertIn(("Tesis", "(sin tarea)", 1, 10 * 60, round(100 * 10 / 195, 1)), rows)
        self.assertEqual(sum(r[3] for r in rows), rep["seconds"])

    def test_csv_is_parseable_and_sums(self):
        rep = report.build(LOG, START, END)
        text = report.to_csv(rep, "proyecto,tarea,sesiones,minutos,horas,porcentaje", "(sin proyecto)", "(sin tarea)")
        lines = list(csv.reader(io.StringIO(text)))
        self.assertEqual(lines[0], ["proyecto", "tarea", "sesiones", "minutos", "horas", "porcentaje"])
        self.assertEqual(sum(int(r[3]) for r in lines[1:]), round(rep["seconds"] / 60))
        self.assertEqual(sum(int(r[2]) for r in lines[1:]), rep["sessions"])

    def test_csv_neutralizes_formulas(self):
        log = [sess("=CMD() / +x", 10), sess("@SUM(A1) / -tarea", 10)]
        text = report.to_csv(report.build(log, START, END), "h")
        cells = [c for row in csv.reader(io.StringIO(text.split("\n", 1)[1])) for c in row[:2]]
        self.assertTrue(all(not c.startswith(("=", "+", "-", "@")) for c in cells), cells)


class HtmlTests(unittest.TestCase):
    LABELS = {"title": "Informe", "period": "Período", "project": "Proyecto", "task": "Tarea", "sessions": "Sesiones",
              "time": "Tiempo", "share": "%", "total": "Total", "none": "(sin proyecto)", "no_task": "(sin tarea)",
              "empty": "Nada", "generated": "Generado", "lang": "es"}

    def test_page_is_self_contained_and_complete(self):
        rep = report.build(LOG, START, END)
        page = report.to_html(rep, self.LABELS, now=datetime(2026, 11, 19, 9, 40))
        self.assertTrue(page.startswith("<!doctype html>"))
        for needle in ("Tesis", "Capítulo 2", "EL5030", "(sin proyecto)", "2026-11-09", "2026-11-15", "2026-11-19 09:40", "Total"):
            self.assertIn(needle, page)
        self.assertNotIn("<script", page)
        self.assertNotIn("http://", page)                                  # nada se carga de fuera

    def test_everything_from_labels_is_escaped(self):
        log = [sess('<script>alert(1)</script> / "x" & <img src=x onerror=y>', 10)]
        page = report.to_html(report.build(log, START, END), {**self.LABELS, "title": "<b>T</b>"})
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<img src=x", page)
        self.assertNotIn("<b>T</b>", page)
        self.assertIn("&lt;script&gt;", page)

    def test_empty_report_says_so(self):
        page = report.to_html(report.build([], START, END), self.LABELS)
        self.assertIn("Nada", page)
        self.assertIn("0.0%", page)


if __name__ == "__main__":
    unittest.main()
