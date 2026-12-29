"""A small web page on your own computer, for people who would rather not use the command line.

    python grc.py serve                  then open http://127.0.0.1:8000

It can set up a company (the same questions as `python grc.py new`), build the reports, open them,
show what needs attention, and draft answers to a customer questionnaire. It uses only Python's
standard library, listens on this computer only unless told otherwise, and has no logins: anyone who
can reach the address can use it, so do not expose it to a network you do not trust.
"""
import contextlib
import io
import ipaddress
import json
import mimetypes
import os
import re
import secrets
import tempfile
from email.parser import BytesParser
from email.policy import HTTP
from html import escape as e
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import interview as iv
from .dashboard import CSS
from .facts import read_yaml

REPORT = re.compile(r"^(?:[01][0-9]_[\w.-]+|CHANGES\.md)$")
MAX_UPLOAD = 5 * 1024 * 1024
SYSTEMS = 3
STYLE = CSS + """
form .q{margin:12px 0 0}label{display:block;font-size:14px}input[type=text],input[type=number],textarea{font:inherit;font-size:14px;width:100%;
padding:7px 9px;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--ink)}textarea{min-height:60px}
fieldset{border:1px solid var(--line);border-radius:10px;padding:12px 16px 16px;margin:16px 0 0;background:var(--card)}legend{font-weight:600;padding:0 6px}
.checks{display:flex;flex-wrap:wrap;gap:4px 16px;margin-top:4px}.checks label{font-size:13px}button{font:inherit;font-size:14px;padding:8px 16px;border-radius:8px;
border:1px solid var(--accent);background:var(--accent);color:#fff;cursor:pointer;margin-top:14px}button.plain{background:var(--card);color:var(--accent)}
.bad{border:1px solid var(--Critical);border-radius:8px;padding:10px 14px;margin-top:14px;background:var(--card)}nav{display:flex;gap:16px;margin:0 0 18px;font-size:14px}
pre{white-space:pre-wrap;font-size:13px;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 14px}code{font-size:13px}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:0 18px}
"""
ANSWERS = [("unsure", "Not sure"), ("yes", "Yes"), ("no", "No")]


class Toolkit:
    """What the page can do. grc.py supplies the real functions; the tests supply stand-ins."""

    def __init__(self, knowledge, companies, output, build, assess, status, today):
        self.knowledge, self.companies, self.output = knowledge, Path(companies), Path(output)
        self.build, self.assess, self.status, self.today = build, assess, status, today

    def files(self):
        return sorted(p for p in self.companies.glob("*.yaml") if not p.stem.startswith("_"))

    def slugs(self):
        return [p.stem for p in self.files()]


# ---------- building blocks ----------

def page(title, body):
    links = '<nav><a href="/">Home</a><a href="/new">Set up a company</a><a href="/answer">Answer a questionnaire</a></nav>'
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{e(title)} · AI GRC toolkit</title><style>{STYLE}</style></head><body><main>{links}<h1>{e(title)}</h1>{body}</main></body></html>")


def hidden(token):
    return f'<input type="hidden" name="token" value="{e(token)}">'


def one(values, name, default=""):
    return (values.get(name) or [default])[0]


def text(name, label, values, default="", kind="text", hint=""):
    tag = (f'<textarea name="{name}" id="{name}">{e(one(values, name, default))}</textarea>' if kind == "area" else
           f'<input type="{kind}" name="{name}" id="{name}" value="{e(one(values, name, default))}"{" min=0" if kind == "number" else ""}>')
    return f'<div class="q"><label for="{name}">{e(label)}</label>{tag}{f"<p class=soft>{e(hint)}</p>" if hint else ""}</div>'


def select(name, label, choices, values, default=""):
    picked = one(values, name, default)
    options = "".join(f'<option value="{e(k)}"{" selected" if k == picked else ""}>{e(v)}</option>' for k, v in choices)
    return f'<div class="q"><label for="{name}">{e(label)}</label><select name="{name}" id="{name}">{options}</select></div>'


def boxes(name, label, choices, values):
    picked = set(values.get(name, []))
    items = "".join(f'<label><input type="checkbox" name="{name}" value="{e(k)}"{" checked" if k in picked else ""}> {e(v)}</label>' for k, v in choices)
    return f'<div class="q"><span>{e(label)}</span><div class="checks">{items}</div></div>'


def markdown(md):
    """Enough Markdown for the status list: headings, bullets, paragraphs and `code`."""
    out, items = [], []
    for line in md.splitlines():
        html = re.sub(r"`([^`]+)`", r"<code>\1</code>", e(line))
        if line.startswith("- "):
            items.append(f"<li>{html[2:]}</li>")
            continue
        if items:
            out.append("<ul>" + "".join(items) + "</ul>")
            items = []
        if line.startswith("## "):
            out.append(f"<h2 style='margin-top:18px'>{html[3:]}</h2>")
        elif line.startswith("# "):
            out.append(f"<p class=soft>{html[2:]}</p>")
        elif line.strip():
            out.append(f"<p>{html}</p>")
    if items:
        out.append("<ul>" + "".join(items) + "</ul>")
    return "".join(out)


# ---------- the pages ----------

def summary(tk, slug):
    state = tk.output / slug / "state.json"
    if not state.exists():
        return None
    s = json.loads(state.read_text(encoding="utf-8"))
    found = [f for f in s.get("findings", {}).values() if f[2] in ("Open", "In progress")]
    return {"built": s.get("built", ""), "rules": len(s.get("rules", {})), "open": len(found),
            "serious": sum(f[1] in ("Critical", "High") for f in found), "files": sorted(s.get("files", {}))}


def home(tk, token, message=""):
    rows = []
    for path in tk.files():
        s, slug = summary(tk, path.stem), path.stem
        name = e(str((read_yaml(path).get("company") or {}).get("name") or slug))
        if s:
            files = " · ".join(f'<a href="/files/{slug}/{e(f)}">{e(f.split("_", 1)[1].rsplit(".", 1)[0].replace("_", " "))}</a>' for f in s["files"])
            rows.append(f'<tr><td><a href="/files/{slug}/10_AI_Risk_Dashboard.html"><b>{name}</b></a><br><span class=soft>{files} · '
                        f'<a href="/files/{slug}/CHANGES.md">changes</a></span></td><td>{e(s["built"])}</td><td class=n>{s["rules"]}</td>'
                        f'<td class=n>{s["open"]} ({s["serious"]} high or critical)</td></tr>')
        else:
            rows.append(f"<tr><td><b>{name}</b></td><td>Not built yet</td><td></td><td></td></tr>")
    options = [("", "All companies")] + [(s, s) for s in tk.slugs()]
    body = (f"{f'<pre>{e(message)}</pre>' if message else ''}"
            '<p class=soft>Reports for each company. Click a name to open its dashboard.</p><div class="card scroll" style="margin-top:12px"><table>'
            "<thead><tr><th>Company and reports</th><th>Built</th><th>Requirement matches</th><th>Open findings</th></tr></thead>"
            f"<tbody>{''.join(rows) or '<tr><td colspan=4>No companies yet. Set one up first.</td></tr>'}</tbody></table>"
            f'<form method="post" action="/build">{hidden(token)}{select("company", "Build the reports for", options, {})}'
            '<button>Build</button> <span class=soft>Takes a few seconds for each company.</span></form></div>'
            f'<div class="card" style="margin-top:16px">{markdown(tk.status())}</div>')
    return page("AI GRC toolkit", body)


def new_form(tk, token, values=None, problems=()):
    v = values or {}
    parts = [f'<div class="bad"><b>Not saved yet. Please fix:</b><ul>{"".join(f"<li>{e(p)}</li>" for p in problems)}</ul></div>' if problems else "",
             '<p class=soft>The same questions as <code>python grc.py new</code>. "Not sure" is a fine answer: it is saved as unknown and the '
             "reports turn it into a question. You can edit the file later.</p>",
             f'<form method="post" action="/new">{hidden(token)}<fieldset><legend>The company</legend><div class="two">',
             text("name", "Company name", v), select("fictional", "Is this a fictional or example company?", [("no", "No"), ("yes", "Yes")], v, "no"),
             text("industry", "Industry, for example 'online lending' or 'HR software'", v), text("headquarters", "Headquarters (city, country)", v),
             text("employees", "Number of employees (optional)", v, kind="number"), "</div>",
             text("description", "In one or two sentences, what does the company do?", v, kind="area"), "</fieldset>"]
    for n in range(1, SYSTEMS + 1):
        p = f"s{n}_"
        parts += [f"<fieldset><legend>AI system {n}{' (leave the name empty to skip)' if n > 1 else ''}</legend><div class='two'>",
                  text(p + "name", "Name of the system", v), text(p + "owner", "Who owns it (job title)?", v), "</div>",
                  text(p + "purpose", "What is it used for?", v),
                  select(p + "role", "Who built it?", [("deployer", "Bought or licensed from a vendor; we use it"),
                                                       ("provider", "We built it and supply it to others"), ("both", "We built it and also use it ourselves")], v),
                  "<div class='two'>", text(p + "vendor", "Vendor or model supplier, if any", v), text(p + "service", "What does the vendor provide?", v, "AI model or service"),
                  text(p + "model", "What kind of model is it? (optional)", v), select(p + "status", "Is it in use?", iv.STATUS_CHOICES, v, "production"), "</div>",
                  boxes(p + "regions", "Where are the people it affects? (pick all that apply)", iv.REGION_CHOICES, v),
                  "<div class='two'>", select(p + "domain", "Is it used for any of these?", iv.DOMAIN_CHOICES, v, "none"),
                  select(p + "decision_role", "What part does it play in decisions about people?", iv.DECISION_CHOICES, v, "none"), "</div><div class='two'>"]
        parts += [select(p + key, question, ANSWERS, v, "unsure") for key, question in iv.FEATURE_QUESTIONS + iv.DATA_QUESTIONS]
        parts += [select(p + "difc_high_risk", "Only for the DIFC: does it use new technology in a way that raises the risk to people?", ANSWERS, v, "unsure"),
                  select(p + "kr_high_impact", "Only for South Korea: " + iv.KR_QUESTION, ANSWERS, v, "unsure"),
                  "</div><div class='two'>", text(p + "data_sources", "Where does its data come from? (optional)", v),
                  text(p + "affected_people", "Who is affected by it? (optional)", v), text(p + "environment", "Where does it run? (optional)", v), "</div></fieldset>"]
    parts.append("<fieldset><legend>About the company</legend><p class=soft>Only the questions for the regions you picked above are saved.</p><div class='two'>")
    parts.append(select("fact_public_service", "Is it a public body, or a private provider of public services?", ANSWERS, v, "unsure"))
    names = {"EU": "European Union", "US": "United States", "UK": "United Kingdom", "INDIA": "India", "KR": "South Korea", "UAE": "UAE"}
    for group, questions in iv.FACTS_BY_REGION.items():
        parts += [select(f"fact_{key}", f"{names[group]}: {question}", ANSWERS, v, "unsure") for key, question in questions]
    parts.append("</div></fieldset><fieldset><legend>Who holds these roles? A job title is enough.</legend><div class='two'>")
    parts += [text(f"role_{key}", question, v, default) for key, question, default in iv.ROLE_QUESTIONS]
    parts.append("</div></fieldset><button>Check and save</button></form>")
    return page("Set up a company", "".join(parts))


def answer_of(value):
    return {"yes": True, "no": False}.get(value)


def company_from_form(v):
    """The same data `interview.interview` collects, from the form. Returns (data, problems, notes)."""
    get = lambda name, default="": one(v, name, default).strip()
    problems, notes = [], []
    company = {"name": get("name"), "fictional": get("fictional") == "yes", "industry": get("industry"), "headquarters": get("headquarters")}
    employees = get("employees").replace(",", "")
    if employees:
        if employees.isdigit():
            company["employees"] = int(employees)
        else:
            problems.append("Number of employees: please type a whole number, or leave it empty.")
    company["description"] = get("description")
    for key, label in (("name", "Company name"), ("industry", "Industry"), ("headquarters", "Headquarters"), ("description", "What the company does")):
        if not company[key]:
            problems.append(f"{label}: please answer, or type a short placeholder you can change later.")
    systems, vendors = [], {}
    for n in range(1, SYSTEMS + 1):
        p = f"s{n}_"
        if not get(p + "name"):
            if n == 1:
                problems.append("AI system 1: please name at least one AI system.")
            continue
        s = {"id": f"SYS-{len(systems) + 1:03d}", "name": get(p + "name"), "purpose": get(p + "purpose"), "owner": get(p + "owner"),
             "role": get(p + "role", "deployer")}
        for key, label in (("purpose", "what it is used for"), ("owner", "who owns it")):
            if not s[key]:
                problems.append(f"AI system {n} ({s['name']}): please say {label}.")
        vendor = get(p + "vendor")
        if vendor:
            vid = next((k for k, x in vendors.items() if x["name"].lower() == vendor.lower()), f"VEN-{len(vendors) + 1:03d}")
            vendors.setdefault(vid, {"id": vid, "name": vendor, "service": get(p + "service") or "AI model or service"})
            s["vendors"] = [vid]
        else:
            s["vendors"] = []
        iv.optional(s, "model", get(p + "model"))
        s["regions"] = [r for r in v.get(p + "regions", []) if r in dict(iv.REGION_CHOICES)]
        if not s["regions"]:
            problems.append(f"AI system {n} ({s['name']}): pick at least one place where the people it affects are.")
        s["domain"], s["decision_role"] = get(p + "domain", "none"), get(p + "decision_role", "none")
        if s["domain"] != "none" and s["decision_role"] == "none":
            notes.append(f"{s['name']}: a system used for that purpose plays some part in decisions, so this is recorded as 'supports'.")
            s["decision_role"] = "supports"
        features, data, unknown = [], [], []
        for keys, into in ((iv.FEATURE_QUESTIONS, features), (iv.DATA_QUESTIONS, data)):
            for key, _ in keys:
                answer = answer_of(get(p + key, "unsure"))
                (into if answer else unknown if answer is None else []).append(key)
        s.update({"features": features, "data": data, "unknown": unknown})
        for key in ("data_sources", "affected_people", "environment"):
            iv.optional(s, key, get(p + key))
        s.update({"status": get(p + "status", "production"), "prohibited_practice": False, "annex_iii_exemption": False})
        if "UAE-DIFC" in s["regions"]:
            s["difc_high_risk"] = answer_of(get(p + "difc_high_risk", "unsure"))
        if "KR" in s["regions"]:
            iv.optional(s, "kr_high_impact", answer_of(get(p + "kr_high_impact", "unsure")))
        systems.append(s)
    groups = iv.region_groups({r for s in systems for r in s["regions"]})
    facts = {"public_service": answer_of(get("fact_public_service", "unsure"))}
    for group, questions in iv.FACTS_BY_REGION.items():
        for key, _ in questions if group in groups else []:
            facts[key] = answer_of(get(f"fact_{key}", "unsure"))
    company["facts"] = facts
    roles = {key: get(f"role_{key}") or default for key, _, default in iv.ROLE_QUESTIONS}
    data = {"company": company, "roles": roles, "systems": systems, "vendors": list(vendors.values()),
            "controls": {}, "evidence_sources": [], "security_tests": {}, "findings": {}}
    return data, problems, notes


def slug_of(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def save_new(tk, values):
    """Returns (path or None, problems, notes)."""
    data, problems, notes = company_from_form(values)
    slug = slug_of(data["company"]["name"])
    if data["company"]["name"] and not slug:
        problems.append("Company name: please use some letters or numbers.")
    path = tk.companies / f"{slug}.yaml"
    if slug and path.exists():
        problems.append(f"companies/{path.name} already exists. Choose another name, or edit that file instead.")
    if problems:
        return None, problems, notes
    problems = iv.save(data, tk.knowledge, path)
    return (None if problems else path), problems, notes


def answer_form(tk, token, problem=""):
    options = [(s, s) for s in tk.slugs()]
    body = (f"{f'<div class=bad>{e(problem)}</div>' if problem else ''}"
            "<p class=soft>Upload a customer's AI questionnaire (.csv or .xlsx with a column headed 'Question'). You get back a spreadsheet of draft "
            "answers drawn from the company file, each with a confidence level and the controls behind it. Read every answer before sending it.</p>"
            f'<form method="post" action="/answer" enctype="multipart/form-data" class="card" style="margin-top:12px">{hidden(token)}'
            f'{select("company", "Answer as", options, {})}<div class="q"><label for="file">Questionnaire file</label>'
            '<input type="file" name="file" id="file" accept=".csv,.xlsx" required></div><button>Draft the answers</button></form>')
    return page("Answer a questionnaire", body)


# ---------- the server ----------

def make_handler(tk, token, local=True):
    class Handler(BaseHTTPRequestHandler):
        server_version = "AI-GRC-toolkit"

        def log_message(self, fmt, *args):            # keep the terminal quiet apart from errors
            if not str(args[1] if len(args) > 1 else "").startswith(("2", "3")):
                super().log_message(fmt, *args)

        def send(self, status, body, kind="text/html; charset=utf-8", extra=()):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(status)
            for k, x in [("Content-Type", kind), ("Content-Length", str(len(data))), ("X-Content-Type-Options", "nosniff"),
                         ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY"), *extra]:
                self.send_header(k, x)
            self.end_headers()
            self.wfile.write(data)

        def refuse(self, status, why):
            self.send(status, page("Not allowed" if status == 403 else "Not found", f"<p>{e(why)}</p>"))

        def trusted_host(self):
            """Only answer requests addressed to this computer, so a web page elsewhere cannot reach it through a renamed address."""
            if not local:
                return True
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            if host == "localhost":
                return True
            domain = os.environ.get("GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN")   # a Codespace's own forwarded address, private to its owner
            if domain and host.endswith("." + domain.lower()):
                return True
            try:
                return ipaddress.ip_address(host).is_loopback
            except ValueError:
                return False

        def do_GET(self):
            if not self.trusted_host():
                return self.refuse(403, "This page only answers requests to 127.0.0.1 or localhost.")
            path = unquote(urlsplit(self.path).path)
            if path == "/":
                return self.send(200, home(tk, token))
            if path == "/new":
                return self.send(200, new_form(tk, token))
            if path == "/answer":
                return self.send(200, answer_form(tk, token))
            if path.startswith("/files/"):
                return self.report(path[len("/files/"):])
            return self.refuse(404, "There is no such page.")

        def report(self, rest):
            slug, _, name = rest.partition("/")
            folder = (tk.output / slug).resolve()
            target = (folder / name).resolve()
            if slug not in tk.slugs() or not REPORT.match(name) or target.parent != folder or not target.is_file():
                return self.refuse(404, "There is no such report. Build the company first.")
            kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            if target.suffix in (".md", ".json"):
                kind = "text/plain"
            if kind.startswith("text/"):
                kind += "; charset=utf-8"
            inline = target.suffix in (".html", ".md", ".json")
            self.send(200, target.read_bytes(), kind, [("Content-Disposition", f'{"inline" if inline else "attachment"}; filename="{target.name}"')])

        def form(self):
            size = int(self.headers.get("Content-Length") or 0)
            if size > MAX_UPLOAD:
                return None
            body = self.rfile.read(size)
            kind = self.headers.get("Content-Type", "")
            if kind.startswith("multipart/form-data"):
                msg = BytesParser(policy=HTTP).parsebytes(f"Content-Type: {kind}\r\n\r\n".encode() + body)
                values, files = {}, {}
                for part in msg.iter_parts():
                    name = part.get_param("name", header="content-disposition")
                    if part.get_filename() is not None:
                        files[name] = (part.get_filename(), part.get_payload(decode=True) or b"")
                    elif name:
                        values.setdefault(name, []).append(part.get_content().strip())
                return values, files
            return parse_qs(body.decode("utf-8"), keep_blank_values=True), {}

        def do_POST(self):
            if not self.trusted_host():
                return self.refuse(403, "This page only answers requests to 127.0.0.1 or localhost.")
            got = self.form()
            if got is None:
                return self.refuse(403, "That upload is too large (the limit is 5 MB).")
            values, files = got
            if not secrets.compare_digest(one(values, "token"), token):
                return self.refuse(403, "This form has expired, or came from another site. Go back, reload the page and try again.")
            path = urlsplit(self.path).path
            if path == "/build":
                return self.do_build(one(values, "company"))
            if path == "/new":
                saved, problems, notes = save_new(tk, values)
                if not saved:
                    return self.send(200, new_form(tk, token, values, problems))
                body = (f"<p>Saved <code>companies/{e(saved.name)}</code>. {' '.join(e(x) for x in notes)}</p>"
                        f'<form method="post" action="/build">{hidden(token)}<input type="hidden" name="company" value="{e(saved.stem)}">'
                        "<button>Build its reports now</button></form><p class=soft style='margin-top:14px'>Then record each control's status and evidence in "
                        "the file (the notes at its end say how) and build again.</p>")
                return self.send(200, page("Company saved", body))
            if path == "/answer":
                return self.do_answer(one(values, "company"), files.get("file"))
            return self.refuse(404, "There is no such page.")

        def do_build(self, slug):
            paths = [p for p in tk.files() if not slug or p.stem == slug]
            if slug and not paths:
                return self.refuse(404, "There is no such company.")
            log = io.StringIO()
            with contextlib.redirect_stdout(log):
                for p in paths:
                    try:
                        tk.build(p)
                    except (ValueError, PermissionError) as error:
                        print(f"{p.name}: not built\n{error}")
            self.send(200, home(tk, token, log.getvalue().strip() or "Nothing to build."))

        def do_answer(self, slug, upload):
            if slug not in tk.slugs():
                return self.send(200, answer_form(tk, token, "Choose a company."))
            if not upload or Path(upload[0]).suffix.lower() not in (".csv", ".xlsx") or not upload[1]:
                return self.send(200, answer_form(tk, token, "Choose a .csv or .xlsx file with a column headed 'Question'."))
            from . import questionnaire
            with tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp) / f"questions{Path(upload[0]).suffix.lower()}"
                source.write_bytes(upload[1])
                target = Path(tmp) / "answers.xlsx"
                try:
                    questionnaire.write(tk.assess(tk.companies / f"{slug}.yaml"), source, target)
                except Exception as error:               # a damaged or unexpected file: say so instead of failing silently
                    return self.send(200, answer_form(tk, token, f"Could not read that file ({type(error).__name__}: {error})."))
                name = f"{Path(upload[0]).stem}_answered_{slug}.xlsx".replace('"', "")
                self.send(200, target.read_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                          [("Content-Disposition", f'attachment; filename="{name}"')])

    return Handler


def serve(tk, host="127.0.0.1", port=8000, ready=None):
    """Run until stopped. `ready`, if given, is called with the server once it listens (the tests use it)."""
    token = secrets.token_urlsafe(24)
    try:
        local = ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = host == "localhost"
    server = HTTPServer((host, port), make_handler(tk, token, local))
    server.token = token
    if ready:
        ready(server)
        return server
    shown = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    print(f"The toolkit page is at http://{shown}:{server.server_address[1]}  (press Ctrl+C to stop)", flush=True)
    if not local:
        print("  Warning: it has no logins and is reachable from other computers on this network.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
    return server
