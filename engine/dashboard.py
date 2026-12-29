"""Build the one-page HTML dashboard. No internet or server needed."""
from datetime import date
from html import escape as e

from . import money
from . import trend as trends
from .assess import SEVERITIES, open_findings

ICON = {"Critical": "▲", "High": "◆", "Medium": "●", "Low": "✓"}
STATUS_ORDER = ["Implemented", "Partial", "Planned", "Not implemented", "Unknown"]

CSS = """
:root{color-scheme:light;--page:#f9f9f9;--card:#fff;--ink:#191919;--soft:#666;--line:#e7e7e7;--accent:#2370cd;
--Critical:#dc3c3d;--High:#f18a59;--Medium:#fbb315;--Low:#0aac23;--s1:#1757ac;--s2:#519ced;--s3:#9dc8f7;--s4:#b9bec5;--s5:#dfe2e6;--trend:#2370cd}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0b0b0b;--card:#191919;--ink:#efefef;--soft:#9c9c9c;--line:#303030;--accent:#6aabf1;
--s1:#84b9f3;--s2:#338ced;--s3:#1757ac;--s4:#6b6f75;--s5:#43464a;--trend:#338ced}}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:15px/1.5 system-ui,"Segoe UI",sans-serif}
main{max-width:1160px;margin:auto;padding:28px 20px 60px}h1{font-size:26px;margin:0 0 4px;line-height:1.25}h2{font-size:17px;margin:0 0 4px}
p{margin:0}.soft{color:var(--soft);font-size:13px}.note{border:1px solid var(--line);background:var(--card);padding:10px 14px;border-radius:8px;margin:14px 0 0;font-size:14px}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin:20px 0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:16px;margin-bottom:16px}
.card,.tile{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;min-width:0}.tile b{display:block;font-size:28px;line-height:1.2;font-weight:600}
.row{display:grid;grid-template-columns:minmax(110px,34%) 1fr 34px;gap:10px;align-items:center;margin-top:10px;font-size:13px}.bar{display:flex;gap:2px;height:18px}
.bar i{display:block;min-width:4px;border-radius:2px}.bar i:last-child{border-radius:2px 4px 4px 2px}.bar i:hover{outline:2px solid var(--ink);outline-offset:1px}.n{text-align:right;font-variant-numeric:tabular-nums}
.legend{display:flex;flex-wrap:wrap;gap:4px 14px;margin-top:12px;font-size:12px;color:var(--soft)}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px;margin-top:10px}th{text-align:left;color:var(--soft);font-weight:600;font-size:12px}
th,td{padding:8px 10px 8px 0;border-bottom:1px solid var(--line);vertical-align:top}.tag{white-space:nowrap}.tag i{font-style:normal;margin-right:5px}
.filters{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}select{font:inherit;font-size:13px;padding:6px 8px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--ink);max-width:100%}
.spark{display:block;margin-top:8px;overflow:visible}.spark polyline{fill:none;stroke:var(--trend);stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.spark .base{stroke:var(--line);stroke-width:1}.spark .end{fill:var(--trend);stroke:var(--card);stroke-width:2}.spark .hit{fill:transparent}.spark .hit:hover+.dot{fill:var(--trend)}
.spark .dot{fill:transparent;stroke:none;pointer-events:none}summary{cursor:pointer;color:var(--accent);font-size:13px;margin-top:12px}
a{color:var(--accent)}ul{margin:8px 0 0;padding-left:18px}#tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--card);padding:5px 9px;border-radius:6px;font-size:12px;display:none;z-index:9;max-width:260px}
"""
JS = """
const tip=document.getElementById('tip');
document.addEventListener('pointermove',ev=>{const t=ev.target.closest('[data-tip]');if(!t){tip.style.display='none';return}
tip.textContent=t.dataset.tip;tip.style.display='block';tip.style.left=Math.min(ev.clientX+12,innerWidth-tip.offsetWidth-8)+'px';tip.style.top=(ev.clientY+16)+'px'});
const picks=[...document.querySelectorAll('.filters select')],rows=[...document.querySelectorAll('#findings tbody tr')],count=document.getElementById('count');
function run(){let n=0;rows.forEach(r=>{const ok=picks.every(p=>!p.value||r.dataset[p.name]===p.value);r.hidden=!ok;n+=ok});count.textContent=n+' of '+rows.length+' shown'}
picks.forEach(p=>p.addEventListener('change',run));run();
const now=new Date(),today=Date.UTC(now.getFullYear(),now.getMonth(),now.getDate());
document.querySelectorAll('[data-until]').forEach(x=>{const n=Math.round((Date.parse(x.dataset.until)-today)/864e5);x.textContent=Math.max(0,n)+x.dataset.unit});
"""


def tag(level):
    return f'<span class="tag"><i style="color:var(--{level})">{ICON[level]}</i>{level}</span>'


def bars(rows, colours):
    """rows: (label, {name: count}). One shared scale, so lengths compare across rows."""
    top = max((sum(c.values()) for _, c in rows), default=1) or 1
    out = []
    for label, counts in rows:
        total = sum(counts.values())
        parts = "".join(f'<i style="width:{100 * n / top:.2f}%;background:var(--{colours[k]})" data-tip="{e(label)}: {n} {e(k.lower())}"></i>' for k, n in counts.items() if n)
        out.append(f'<div class="row"><span>{e(label)}</span><span class="bar">{parts}</span><span class="n">{total}</span></div>')
    return "".join(out)


def legend(colours):
    return '<div class="legend">' + "".join(f'<span><i style="background:var(--{v})"></i>{e(k)}</span>' for k, v in colours.items()) + "</div>"


def countdown(value, today, tag_name, unit=""):
    """Days left to a date. The page recounts on opening, so an older report never shows an old number."""
    if not isinstance(value, date):
        return f"<{tag_name}>{e(str(value))}</{tag_name}>"
    return f'<{tag_name} class="tag" data-until="{value.isoformat()}" data-unit="{unit}">{(value - today).days}{unit}</{tag_name}>'


def show(value, kind, currency=""):
    if value is None:
        return "None"
    return f"{value:.0%}" if kind == "share" else money.money(value, currency) if kind == "money" else str(value)


def spark(points, key, kind, label):
    """A 160 x 44 sparkline on a real date axis, from zero, with a hover tooltip on every point."""
    have = [p for p in points if p.get(key) is not None]
    days = [date.fromisoformat(p["date"]).toordinal() for p in have]
    span = (days[-1] - days[0]) or 1
    top = 1 if kind == "share" else max(p[key] for p in have) * 1.1 or 1
    xy = [(4 + 152 * (d - days[0]) / span, 40 - 36 * p[key] / top) for d, p in zip(days, have)]
    marks = "".join(f'<circle class="hit" cx="{x:.1f}" cy="{y:.1f}" r="8" data-tip="{e(label)}, {date.fromisoformat(p["date"]):%d %b %Y}: '
                    f'{e(show(p[key], kind, p.get("currency", "")))}"></circle><circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="4"></circle>'
                    for (x, y), p in zip(xy, have))
    x, y = xy[-1]
    return (f'<svg class="spark" width="160" height="44" viewBox="0 0 160 44" role="img" aria-label="{e(label)} over time">'
            f'<line class="base" x1="0" y1="40.5" x2="160" y2="40.5"></line>'
            f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in xy)}"></polyline>'
            f'<circle class="end" cx="{x:.1f}" cy="{y:.1f}" r="4"></circle>{marks}</svg>')


def trend_section(points):
    if len(points) < 2:
        return ('<section class="card" style="margin-bottom:16px"><h2>Trend</h2><p class="soft">The trend appears once reports have been built '
                'on two different days.</p></section>')
    tiles = []
    for key, label, kind in trends.METRICS:
        have = [p for p in points if p.get(key) is not None]
        if len(have) < 2:
            continue
        last = have[-1]
        tiles.append(f'<div class="tile"><span class="soft">{e(label)}</span><b>{e(show(last[key], kind, last.get("currency", "")))}</b>'
                     f'<span class="soft">{e(trends.change(points, key, kind))}</span>{spark(points, key, kind, label)}</div>')
    head = "".join(f"<th>{e(label)}</th>" for _, label, _ in trends.METRICS)
    body = "".join(f'<tr><td class="tag">{date.fromisoformat(p["date"]):%d %b %Y}</td>' +
                   "".join(f'<td>{e(show(p.get(k), kind, p.get("currency", "")))}</td>' for k, _, kind in trends.METRICS) + "</tr>" for p in reversed(points))
    return (f'<section class="card" style="margin-bottom:16px"><h2>Trend</h2><p class="soft">One point for each day the reports changed. '
            f'Each chart starts at zero and has its own scale.</p><div class="tiles" style="margin:12px 0 0">{"".join(tiles)}</div>'
            f'<details><summary>Show the figures</summary><div class="scroll"><table><thead><tr><th>Built</th>{head}</tr></thead>'
            f'<tbody>{body}</tbody></table></div></details></section>')


def build_dashboard(a, path, files):
    company, found, today = a["company"]["company"], open_findings(a), a["today"]
    serious = [r for r in a["risks"] if r["rating"] in ("Critical", "High")]
    active = [c for c in a["controls"] if c["applies"]]
    average = sum(c["score"] for c in active) / len(active)
    upcoming = {}
    for o in a["obligations"]:
        if o["days"] > 0:
            upcoming.setdefault((o["applies_from"], o["instrument"], o["title"]), []).append(o)
    next_days = min((k[0] for k in upcoming), default=None)
    tested = sum(t["result"] != "not_run" for t in a["tests"])

    tiles = [(len(a["systems"]), "AI systems in scope"), (len(serious), "high or critical risks after controls"),
             (len(found), f'open findings, {sum(f["severity"] in ("Critical", "High") for f in found)} high or critical'),
             (f"{average:.0%}", "average control score"), (f"{tested} of {len(a['tests'])}", "security tests run"),
             (next_days or "None", f"days to the next legal start date ({next_days:%d %b %Y})" if next_days else "upcoming legal dates")]
    sev = {s: s for s in SEVERITIES}
    stat = dict(zip(STATUS_ORDER, ("s1", "s2", "s3", "s4", "s5")))
    risk_rows = [(f'{s["name"]}', {v: sum(r["system"] == s["id"] and r["rating"] == v for r in a["risks"]) for v in SEVERITIES}) for s in a["systems"]]
    domains = list(dict.fromkeys(c["domain"] for c in active))
    ctl_rows = [(d, {v: sum(c["domain"] == d and c["status_label"] == v for c in active) for v in STATUS_ORDER}) for d in domains]

    notes = []
    if company["fictional"]:
        notes.append("Fictional company with illustrative data.")
    if a["reviews"]:
        notes.append(f"{len(a['reviews'])} official {'source' if len(a['reviews']) == 1 else 'sources'} changed since the last review. Linked rules are marked until someone checks them: " + ", ".join(i["name"] for i in a["reviews"]) + ".")
    def overdue(f):
        return '<br><b style="color:var(--Critical)">Overdue</b>' if f["overdue"] else ""

    late = [f["id"] for f in found if f["overdue"]]
    if late:
        notes.append((f"{len(late)} finding is past its due date: " if len(late) == 1 else f"{len(late)} findings are past their due date: ") + ", ".join(late) + ".")
    m = money.of(a)
    notes.append(f"Estimated average yearly loss from AI risks: {money.money(m['after'], m['currency'])} after controls "
                 f"({money.money(m['before'], m['currency'])} without them); 1 year in 10 above {money.money(m['p90'], m['currency'])}. "
                 "Assumptions are in the workbook's Settings sheet.")
    asks = a.get("requests", [])
    if asks:
        late_asks = sum(r["overdue"] for r in asks)
        notes.append(f"{len(asks)} evidence request{'s are' if len(asks) != 1 else ' is'} open"
                     + (f", {late_asks} overdue" if late_asks else "") + ". Each owner's list is in 13_Evidence_Requests.md.")
    stale = {o["id"] for o in a["obligations"] if o["review"] == "Re-check due"}
    if stale:
        notes.append((f"{len(stale)} rule has" if len(stale) == 1 else f"{len(stale)} rules have") + " not been re-checked for over 90 days.")
    if a["questions"]:
        notes.append("Answer these to settle which laws apply: " + " ".join(a["questions"]))

    def options(key):
        return "".join(f"<option>{e(v)}</option>" for v in sorted({f[key] for f in found}, key=lambda v: SEVERITIES.index(v) if v in SEVERITIES else v))

    html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(company['name'])} AI Risk Dashboard</title><style>{CSS}</style></head><body><main>
<h1>{e(company['name'])}: AI Risk Dashboard</h1><p class="soft">Built {a['today']:%d %B %Y}. Rules last verified {a['verified']:%d %B %Y} or later. Screening aid, not legal advice.</p>
{''.join(f'<div class="note">{e(n)}</div>' for n in notes)}
<div class="tiles">{''.join(f'<div class="tile">{countdown(v, today, "b")}<span class="soft">{e(t)}</span></div>' for v, t in tiles)}</div>
{trend_section(a.get("trend") or [])}
<div class="grid"><section class="card"><h2>Residual risk by system</h2><p class="soft">Number of risks at each rating after controls</p>{bars(risk_rows, sev)}{legend(sev)}</section>
<section class="card"><h2>Control status by area</h2><p class="soft">Number of controls, as reported by management</p>{bars(ctl_rows, stat)}{legend(stat)}</section></div>
<div class="grid"><section class="card"><h2>Upcoming legal dates</h2><div class="scroll"><table><thead><tr><th>Starts</th><th>In</th><th>Requirement</th></tr></thead><tbody>
{''.join(f'<tr><td class="tag">{k[0]:%d %b %Y}</td>{countdown(k[0], today, "td", " days")}<td>{e(k[1])}: {e(k[2])}<br><span class="soft">{e(", ".join(o["system"] for o in v))}{" (confirm scope)" if not v[0]["confirmed"] else ""}</span></td></tr>' for k, v in sorted(upcoming.items())) or '<tr><td colspan="3">None</td></tr>'}
</tbody></table></div></section>
<section class="card"><h2>Highest risks after controls</h2><div class="scroll"><table><thead><tr><th>Risk</th><th>System</th><th>Score</th><th>Rating</th></tr></thead><tbody>
{''.join(f'<tr><td>{e(r["title"])}<br><span class="soft">{r["id"]}, {e(r["owner"])}</span></td><td>{e(r["system_name"])}</td><td class="n">{r["residual"]:g}</td><td>{tag(r["rating"])}</td></tr>' for r in a["risks"][:8])}
</tbody></table></div></section></div>
<section class="card"><h2>Open findings</h2><div class="filters"><select name="severity" aria-label="Severity"><option value="">All severities</option>{options('severity')}</select>
<select name="owner" aria-label="Owner"><option value="">All owners</option>{options('owner')}</select><span class="soft" id="count" style="align-self:center"></span></div>
<div class="scroll"><table id="findings"><thead><tr><th>ID</th><th>Finding</th><th>Severity</th><th>Action</th><th>Owner</th><th>Due</th><th>Status</th></tr></thead><tbody>
{''.join(f'<tr data-severity="{f["severity"]}" data-owner="{e(f["owner"])}"><td class="tag">{f["id"]}</td><td>{e(f["title"])}<br><span class="soft">{e(f["kind"])}</span></td><td>{tag(f["severity"])}</td><td>{e(f["action"])}</td><td>{e(f["owner"])}</td><td class="tag">{f["due"]:%d %b %Y}{overdue(f)}<br><span class="soft">found {f["opened"]:%d %b}</span></td><td class="tag">{e(f["status"])}</td></tr>' for f in found)}
</tbody></table></div></section>
<section class="card" style="margin-top:16px"><h2>Documents</h2><ul>{''.join(f'<li><a href="{e(f)}">{e(f)}</a></li>' for f in files)}</ul></section>
</main><div id="tip"></div><script>{JS}</script></body></html>"""
    path.write_text(html, encoding="utf-8", newline="\n")
