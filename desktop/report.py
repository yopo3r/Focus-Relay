"""Informe por proyecto: tiempo de enfoque de un período agrupado por proyecto y, dentro de cada uno, por tarea.

Un proyecto se marca en la etiqueta con una barra: «Tesis / Capítulo 2» es la tarea «Capítulo 2» del proyecto «Tesis».
Una etiqueta sin barra es un proyecto sin desglose. Son funciones puras (sin interfaz) para poder probarlas;
el CSV y el HTML se generan en el equipo y se guardan donde el usuario elija."""
import csv
import html
import io
from datetime import date, datetime

import insights
import stats

SEP = "/"


def split_label(label):
    """('Tesis / Capítulo 2') -> ('Tesis', 'Capítulo 2'); ('Tesis') -> ('Tesis', ''); ('') -> ('', '').
    Solo cuenta la primera barra: «A/B/C» es la tarea «B/C» del proyecto «A»."""
    text = (label or "").strip()
    if SEP in text:
        head, _, tail = text.partition(SEP)
        return head.strip(), tail.strip()
    return text, ""


def _key(name):
    return " ".join(name.split()).casefold()


def _pick_name(spellings):
    """De las grafías de un mismo nombre («tesis», «Tesis») queda la que más tiempo suma."""
    return max(spellings.items(), key=lambda kv: (kv[1], kv[0]))[0]


def build(log, start, end):
    """Informe de las sesiones de enfoque (no descansos) con fecha entre `start` y `end` (date, ambas inclusive).

    Devuelve {"start", "end", "seconds", "sessions", "projects": [...]} con cada proyecto como
    {"name", "seconds", "sessions", "share" (0..1), "tasks": [{"name", "seconds", "sessions"}]}. El nombre vacío es «sin
    etiqueta» (proyecto) o «sin subetiqueta» (tarea). Mayúsculas y espacios de más no separan un mismo nombre."""
    acc = {}
    total_s = total_n = 0
    for s in log:
        if not insights.is_focus(s) or not (start <= stats.session_date(s) <= end):
            continue
        secs = max(0, int(s.get("duracion_seg", 0) or 0))
        proj, task = split_label(s.get("actividad"))
        p = acc.setdefault(_key(proj), {"names": {}, "seconds": 0, "sessions": 0, "tasks": {}})
        p["names"][proj] = p["names"].get(proj, 0) + secs
        p["seconds"] += secs
        p["sessions"] += 1
        tk_ = p["tasks"].setdefault(_key(task), {"names": {}, "seconds": 0, "sessions": 0})
        tk_["names"][task] = tk_["names"].get(task, 0) + secs
        tk_["seconds"] += secs
        tk_["sessions"] += 1
        total_s += secs
        total_n += 1
    projects = []
    for p in acc.values():
        tasks = [{"name": _pick_name(x["names"]), "seconds": x["seconds"], "sessions": x["sessions"]}
                 for x in p["tasks"].values()]
        if len(tasks) == 1 and not tasks[0]["name"]:
            tasks = []                                   # sin subetiquetas: no hay desglose que mostrar
        tasks.sort(key=lambda x: (-x["seconds"], x["name"].casefold()))
        projects.append({"name": _pick_name(p["names"]), "seconds": p["seconds"], "sessions": p["sessions"],
                         "share": (p["seconds"] / total_s) if total_s else 0.0, "tasks": tasks})
    projects.sort(key=lambda x: (-x["seconds"], x["name"].casefold()))
    return {"start": start, "end": end, "seconds": total_s, "sessions": total_n, "projects": projects}


def _pct(part, whole):
    return round(100.0 * part / whole, 1) if whole else 0.0


def rows(report, no_project="", no_task=""):
    """Filas planas (una por proyecto y tarea) para tablas y CSV: (proyecto, tarea, sesiones, segundos, porcentaje).
    Un proyecto sin desglose es una sola fila con la tarea vacía."""
    out = []
    total = report["seconds"]
    for p in report["projects"]:
        name = p["name"] or no_project
        if not p["tasks"]:
            out.append((name, "", p["sessions"], p["seconds"], _pct(p["seconds"], total)))
            continue
        for tk_ in p["tasks"]:
            out.append((name, tk_["name"] or no_task, tk_["sessions"], tk_["seconds"], _pct(tk_["seconds"], total)))
    return out


def to_csv(report, header, no_project="", no_task=""):
    """CSV de hojas de cálculo: una fila por proyecto y tarea (sin subtotales, para poder sumar o hacer tablas dinámicas).
    Columnas: proyecto, tarea, sesiones, minutos, horas, porcentaje del período."""
    out = io.StringIO()
    out.write(header + "\n")
    w = csv.writer(out, quoting=csv.QUOTE_MINIMAL, lineterminator="\n")
    for proj, task, n, secs, pct in rows(report, no_project, no_task):
        w.writerow([stats._safe_cell(proj), stats._safe_cell(task), n, round(secs / 60), f"{secs / 3600:.2f}", f"{pct:.1f}"])
    return out.getvalue()


def _fmt_day(d):
    return d.strftime("%Y-%m-%d") if isinstance(d, (date, datetime)) else str(d)


def to_html(report, labels, now=None):
    """Página HTML autónoma, pensada para imprimirla o guardarla como PDF desde el navegador. Todo texto que viene de
    etiquetas o del idioma se escapa. `labels`: title, period, project, task, sessions, time, share, total, none, no_task, empty, generated, lang (opcional)."""
    now = now or datetime.now()
    esc = html.escape
    total = report["seconds"]
    body = []
    for p in report["projects"]:
        pct = _pct(p["seconds"], total)
        body.append(
            f'<tr class="proj"><td>{esc(p["name"] or labels["none"])}</td><td></td><td class="n">{p["sessions"]}</td>'
            f'<td class="n">{esc(stats.fmt_long(p["seconds"]))}</td>'
            f'<td class="n">{pct:.1f}%<div class="bar"><span style="width:{max(0.0, min(100.0, pct)):.1f}%"></span></div></td></tr>')
        for tk_ in p["tasks"]:
            tp = _pct(tk_["seconds"], total)
            body.append(
                f'<tr class="task"><td></td><td>{esc(tk_["name"] or labels["no_task"])}</td><td class="n">{tk_["sessions"]}</td>'
                f'<td class="n">{esc(stats.fmt_long(tk_["seconds"]))}</td><td class="n">{tp:.1f}%</td></tr>')
    if not body:
        body.append(f'<tr><td colspan="5" class="empty">{esc(labels["empty"])}</td></tr>')
    period = f'{_fmt_day(report["start"])} → {_fmt_day(report["end"])}'
    return f"""<!doctype html>
<html lang="{esc(labels.get('lang', 'es'))}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(labels["title"])} · {esc(period)}</title>
<style>
body{{font:15px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#1d2433;margin:32px auto;max-width:860px;padding:0 20px}}
h1{{font-size:24px;margin:0 0 4px}} .sub{{color:#5b6475;margin:0 0 22px}}
table{{border-collapse:collapse;width:100%}} th,td{{padding:8px 10px;text-align:left;border-bottom:1px solid #e3e6ee;vertical-align:top}}
th{{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:#5b6475;border-bottom:2px solid #c9cedb}}
td.n,th.n{{text-align:right;white-space:nowrap}} tr.proj td{{font-weight:600;background:#f6f7fb}} tr.task td{{color:#394255}}
.bar{{height:6px;background:#e8ebf3;border-radius:3px;margin-top:4px;min-width:80px}} .bar span{{display:block;height:6px;background:#5b5bd6;border-radius:3px}}
tfoot td{{font-weight:700;border-top:2px solid #c9cedb;border-bottom:0}} .empty{{color:#5b6475;text-align:center;padding:28px}}
.foot{{color:#8a93a6;font-size:12px;margin-top:22px}}
@media print{{body{{margin:0;max-width:none}} tr{{break-inside:avoid}} .bar span,tr.proj td{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}}}
</style></head><body>
<h1>{esc(labels["title"])}</h1>
<p class="sub">{esc(labels["period"])}: {esc(period)}</p>
<table><thead><tr><th>{esc(labels["project"])}</th><th>{esc(labels["task"])}</th><th class="n">{esc(labels["sessions"])}</th><th class="n">{esc(labels["time"])}</th><th class="n">{esc(labels["share"])}</th></tr></thead>
<tbody>
{chr(10).join(body)}
</tbody>
<tfoot><tr><td>{esc(labels["total"])}</td><td></td><td class="n">{report["sessions"]}</td><td class="n">{esc(stats.fmt_long(total))}</td><td class="n">{'100.0%' if total else '0.0%'}</td></tr></tfoot></table>
<p class="foot">{esc(labels["generated"])} {esc(now.strftime("%Y-%m-%d %H:%M"))} · Focus Relay</p>
</body></html>
"""
