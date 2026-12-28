"""Export in OSCAL 1.1.3, NIST's machine-readable format for controls and assessments.

- oscal/ai-grc-catalog.json: the control library as an OSCAL catalog, with each control's mappings.
- output/<company>/12_OSCAL_Assessment_Results.json: one assessment result per build. It records management's
  stated status, each automated check, and a satisfied / not-satisfied finding for every applicable control.

Both validate against the official OSCAL JSON schemas (see tests). UUIDs are derived from stable names, so the
same build always produces the same file. This is a readiness assessment, not an audit opinion or attestation.
"""
import hashlib
import json
import uuid
from datetime import date, datetime, timedelta, timezone

from .evidence import MAX_AGE_DAYS
from .facts import ROOT

VERSION = "1.1.3"
NS = "https://github.com/ara-5/AI-GRC-toolkit/ns/oscal"
SPACE = uuid.UUID("6f1c3d6e-2f0b-5a43-9d2e-4b9d1c0a7e11")
CATALOG = ROOT / "oscal" / "ai-grc-catalog.json"
RESULTS = "12_OSCAL_Assessment_Results.json"
REPO = "https://github.com/ara-5/AI-GRC-toolkit"


def _id(*parts):
    return str(uuid.uuid5(SPACE, "/".join(str(p) for p in parts)))


def _cid(control_id):
    return control_id.lower()                              # OSCAL ids are tokens: ctl-01


def _prop(name, value):
    return {"name": name, "ns": NS, "value": str(value)}


def _when(day):
    return f"{day:%Y-%m-%d}T00:00:00Z"


def catalog(knowledge, today):
    """The version is a fingerprint of the controls, so the file changes only when a control does."""
    version = hashlib.sha256(json.dumps(knowledge["controls"], sort_keys=True, default=str).encode()).hexdigest()[:12]
    groups = {}
    for c in knowledge["controls"]:
        props = [_prop("owner-role", c["owner_role"])]
        for key, label in (("nist", "nist-ai-rmf"), ("iso42001", "iso-42001"), ("iso27001", "iso-27001"), ("soc2", "soc2-tsc"), ("owasp", "owasp")):
            props += [_prop(label, ref) for ref in c.get(key) or []]
        if c.get("applies_when"):
            props.append(_prop("applies-when", c["applies_when"]))
        parts = [{"id": f"{_cid(c['id'])}_smt", "name": "statement", "prose": c["objective"]},
                 {"id": f"{_cid(c['id'])}_gdn", "name": "guidance", "prose": c["remediation"]},
                 {"id": f"{_cid(c['id'])}_asm", "name": "assessment-method", "prose": c["test"]},
                 {"id": f"{_cid(c['id'])}_evd", "name": "evidence", "ns": NS, "prose": c["evidence"]}]
        groups.setdefault(c["domain"], []).append({"id": _cid(c["id"]), "title": c["title"], "props": props, "parts": parts})
    return {"catalog": {
        "uuid": _id("catalog", version),
        "metadata": {"title": "AI GRC toolkit control library", "last-modified": _when(today), "version": version,
                     "oscal-version": VERSION, "links": [{"href": REPO, "rel": "source"}],
                     "remarks": "Our own controls and mappings. Framework references are paraphrased; this is not an official NIST, ISO or AICPA mapping."},
        "groups": [{"id": name.lower().replace(" ", "-"), "title": name, "controls": items} for name, items in groups.items()]}}


def results(a):
    slug, today = a["company"]["slug"], a["today"]
    built = _when(today)
    method = _id(slug, "method")
    observations, findings = [], []
    raised = {f["control"]: f for f in a["findings"]}
    ev = a.get("evidence")
    for c in [c for c in a["controls"] if c["applies"]]:
        stated = {"uuid": _id(slug, today, "stated", c["id"]), "title": f"{c['id']} stated status",
                  "description": f"Management reports {c['title'].lower()} as {c['stated'].lower()}.",
                  "props": [_prop("stated-status", c["stated"]), _prop("score", f"{c['score']:g}")],
                  "methods": ["EXAMINE"], "types": ["control-objective"], "collected": built}
        if c["evidence_ref"]:
            stated["relevant-evidence"] = [{"description": c["evidence_ref"]}]
        observations.append(stated)
        related = [stated["uuid"]]
        for x in c["checks"]:
            seen = datetime.fromisoformat(ev["collected"]).astimezone(timezone.utc)
            o = {"uuid": _id(slug, ev["collected"], x["id"]), "title": f"{x['id']} {x['title']}",
                 "description": f"Expected: {x['expected']}. Observed: {x['observed']}. Does not prove: {x['does_not_prove']}",
                 "props": [_prop("check-id", x["id"]), _prop("result", x["result"].replace("_", "-"))],
                 "methods": ["TEST"], "types": ["finding"], "collected": seen.isoformat(timespec="seconds").replace("+00:00", "Z"),
                 "expires": (seen + timedelta(days=MAX_AGE_DAYS)).isoformat(timespec="seconds").replace("+00:00", "Z"),
                 "relevant-evidence": [{"href": f"{REPO}/blob/main/{ev['file']}", "description": f"Read-only API record {ev['file']}"}]}
            observations.append(o)
            related.append(o["uuid"])
        f = raised.get(c["id"])
        finding = {"uuid": _id(slug, today, "finding", c["id"]), "title": f"{c['id']} {c['title']}",
                   "description": f"{f['detail']} Action: {f['action']}" if f else "Control reported as implemented with evidence; no automated check contradicts it.",
                   "target": {"type": "objective-id", "target-id": f"{_cid(c['id'])}_smt",
                              "status": {"state": "not-satisfied" if f else "satisfied", "reason": "fail" if f else "pass"}},
                   "related-observations": [{"observation-uuid": u} for u in related]}
        if f:
            finding["props"] = [_prop("finding-id", f["id"]), _prop("severity", f["severity"]), _prop("status", f["status"]),
                                _prop("owner", f["owner"]), _prop("due", f["due"].isoformat()), _prop("first-found", f["opened"].isoformat())]
        findings.append(finding)
    return {"assessment-results": {
        "uuid": _id(slug, today, "results"),
        "metadata": {"title": f"{a['company']['company']['name']}: AI governance readiness assessment", "last-modified": built,
                     "version": today.isoformat(), "oscal-version": VERSION,
                     "props": [_prop("fictional", str(bool(a["company"]["company"].get("fictional"))).lower())],
                     "remarks": "Generated by the AI GRC toolkit. A screening and readiness assessment, not legal advice, an audit opinion or an attestation."},
        "import-ap": {"href": f"#{method}", "remarks": "The assessment method is the toolkit's published rules, listed in back-matter."},
        "results": [{"uuid": _id(slug, today, "result"), "title": "Automated AI governance assessment",
                     "description": f"Rules applied to the company file on {today:%d %B %Y}" + (f", with automated evidence collected {ev['collected'][:10]}." if ev else "."),
                     "start": built,
                     "reviewed-controls": {"control-selections": [{"include-controls": [{"control-id": _cid(c["id"])} for c in a["controls"] if c["applies"]]}]},
                     "observations": observations, "findings": findings}],
        "back-matter": {"resources": [{"uuid": method, "title": "Assessment method: AI GRC toolkit rules and control library",
                                       "rlinks": [{"href": REPO}, {"href": f"{REPO}/blob/main/oscal/ai-grc-catalog.json"}]}]}}}


def write_catalog(knowledge, today, path=CATALOG):
    """Rewrite the catalog only when the control library changed."""
    data = catalog(knowledge, today)
    if path.exists() and json.loads(path.read_text(encoding="utf-8"))["catalog"]["metadata"]["version"] == data["catalog"]["metadata"]["version"]:
        return path
    write(data, path)
    return path


def write(data, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return path.name
