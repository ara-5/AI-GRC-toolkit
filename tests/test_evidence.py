"""Automated evidence: collection against a fake GitHub API, and how results change control status."""
import base64
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine import evidence as ev
from engine.assess import assess
from engine.facts import ROOT, load_company, load_knowledge, read_yaml, validate

K = load_knowledge()
REPO = "/repos/acme/app"
NOW = datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc)


def workflow(on, run):
    text = yaml.safe_dump({"name": "CI", "on": on, "jobs": {"test": {"steps": [{"run": run}]}}})
    return {"path": ".github/workflows/ci.yml", "sha": "abc", "content": base64.b64encode(text.encode()).decode()}


def fake(responses):
    """responses: path -> (status, body). Anything not listed is a 404."""
    def get(path):
        status, body = responses.get(path, responses.get(path.split("?")[0], (404, {"message": "Not Found"})))
        return status, b"" if body is None else json.dumps(body).encode()
    return get


def sbom(*purls):
    return {"sbom": {"packages": [{"name": u.split("/")[-1], "externalRefs": [{"referenceType": "purl", "referenceLocator": u}]} for u in purls]}}


def weak_repo(admin=True):
    """A repository with almost nothing switched on, as an admin sees it."""
    info = {"full_name": "acme/app", "default_branch": "main", "permissions": {"admin": admin}}
    if admin:
        info["security_and_analysis"] = {"secret_scanning": {"status": "disabled"}, "secret_scanning_push_protection": {"status": "disabled"}}
    return {
        REPO: (200, info),
        f"{REPO}/branches/main/protection": (404, {"message": "Branch not protected"}),
        f"{REPO}/rules/branches/main": (200, []),
        f"{REPO}/contents/.github/workflows": (200, [{"name": "ci.yml", "path": ".github/workflows/ci.yml", "sha": "abc"}]),
        f"{REPO}/contents/.github/workflows/ci.yml": (200, workflow({"schedule": [{"cron": "0 6 * * 1"}]}, "python -m pytest tests -q")),
        f"{REPO}/secret-scanning/alerts": (404, {"message": "Secret scanning is disabled on this repository."}),
        f"{REPO}/dependabot/alerts": (403, {"message": "Dependabot alerts are disabled for this repository."}),
        f"{REPO}/code-scanning/analyses": (404, {"message": "no analysis found"}),
        f"{REPO}/actions/permissions/workflow": (200, {"default_workflow_permissions": "write"}),
        f"{REPO}/private-vulnerability-reporting": (200, {"enabled": False}),
        f"{REPO}/dependency-graph/sbom": (200, sbom("pkg:pypi/requests", "pkg:pypi/openai@1.2")),
    }


def strong_repo():
    r = weak_repo()
    r[REPO][1]["security_and_analysis"] = {"secret_scanning": {"status": "enabled"}, "secret_scanning_push_protection": {"status": "enabled"}}
    r.update({
        f"{REPO}/branches/main/protection": (404, {"message": "Branch not protected"}),
        f"{REPO}/rules/branches/main": (200, [{"type": "pull_request", "parameters": {"required_approving_review_count": 1}},
                                              {"type": "non_fast_forward"}, {"type": "deletion"},
                                              {"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "test"}]}}]),
        f"{REPO}/contents/.github/workflows/ci.yml": (200, workflow(["push", "pull_request"], "pytest")),
        f"{REPO}/secret-scanning/alerts": (200, []),
        f"{REPO}/vulnerability-alerts": (204, None),
        f"{REPO}/dependabot/alerts": (200, []),
        f"{REPO}/code-scanning/analyses": (200, [{"tool": {"name": "CodeQL"}, "created_at": "2026-12-20T10:00:00Z"}]),
        f"{REPO}/actions/permissions/workflow": (200, {"default_workflow_permissions": "read"}),
        f"{REPO}/contents/SECURITY.md": (200, {"path": "SECURITY.md", "sha": "def"}),
        f"{REPO}/dependency-graph/sbom": (200, sbom("pkg:pypi/requests", "pkg:githubactions/actions/checkout")),
    })
    return r


def collect(responses, token="t"):
    company = {"slug": "acme", "evidence_sources": [{"id": "EVS-01", "type": "github", "repo": "acme/app"}]}
    record = ev.collect(company, K, now=NOW, token=token, get=fake(responses))
    return record, {c["id"]: c["result"] for c in record["checks"]}


def test_every_check_has_code_and_a_control():
    controls = {c["id"] for c in K["controls"]}
    _, results = collect(strong_repo())
    assert set(results) == {c["id"] for c in K["evidence_checks"]}
    assert all(c["control"] in controls and c["does_not_prove"] for c in K["evidence_checks"])


def test_weak_repository_fails_and_strong_one_passes():
    _, weak = collect(weak_repo())
    assert {k for k, v in weak.items() if v == "fail"} == {"G01", "G02", "G03", "G04", "G05", "G06", "G08", "G10", "G11", "G12", "G13"}
    assert weak["G07"] == weak["G09"] == "not_checked"          # nothing to read while the feature is off
    _, strong = collect(strong_repo())
    assert set(strong.values()) == {"pass"}


def test_tests_must_run_on_change_not_only_on_a_schedule():
    record, results = collect(weak_repo())
    g04 = next(c for c in record["checks"] if c["id"] == "G04")
    assert results["G04"] == "fail" and "schedule" in g04["observed"]


def test_without_admin_rights_nothing_is_guessed():
    _, results = collect(weak_repo(admin=False), token=None)
    for cid in ("G01", "G02", "G03", "G05", "G06", "G08"):
        assert results[cid] == "not_checked", cid
    _, results = collect({}, token=None)                       # repository not found
    assert set(results.values()) == {"not_checked"}


def test_record_keeps_fingerprints_but_no_secrets_or_file_contents():
    repo = strong_repo()
    repo[f"{REPO}/secret-scanning/alerts"] = (200, [{"number": 1, "secret": "ghp_DO_NOT_STORE"}])
    record, results = collect(repo)
    text = json.dumps(record)
    assert results["G07"] == "fail" and "ghp_DO_NOT_STORE" not in text
    assert "content" not in text.replace("contents", "")       # workflow file bodies are not kept
    assert all(len(c["sha256"]) == 64 for c in record["sources"][0]["calls"])


def test_checks_can_lower_a_status_but_never_raise_it():
    ok, bad, unread = {"id": "G05", "result": "pass"}, {"id": "G01", "result": "fail"}, {"id": "G09", "result": "not_checked"}
    when = NOW.isoformat()
    assert ev.apply("implemented", [bad], when)[0] == "partial"
    assert ev.apply("partial", [bad], when)[0] == "partial"
    for status in ("unknown", "not_implemented", "implemented"):
        assert ev.apply(status, [ok], when)[0] == status
    assert ev.apply("implemented", [unread], when)[0] == "implemented"
    assert "G05 pass" in ev.apply("unknown", [ok], when)[1]


def test_passing_checks_do_not_fill_an_evidence_gap():
    company = load_company(ROOT / "companies" / "larkmoor.yaml", K)    # CTL-08 is stated as implemented with no evidence
    record, _ = collect(strong_repo())
    a = assess(company, K, date(2026, 12, 21), (), {**record, "fresh": True, "file": "x"})
    ctl = {c["id"]: c for c in a["controls"]}
    assert ctl["CTL-08"]["score"] == 0.5 and "G12 pass" in ctl["CTL-08"]["auto_ref"]
    assert {f["id"]: f["kind"] for f in a["findings"]}["FND-08"] == "Evidence gap"


def test_old_or_future_evidence_is_not_used(tmp_path):
    record, _ = collect(weak_repo())
    ev.save(record, tmp_path)
    assert ev.latest("acme", date(2026, 12, 20), tmp_path) is None
    later = {**record, "collected": "2026-12-21T15:30:00+00:00"}
    assert ev.save(later, tmp_path).name == "2026-12-21T1530.json"           # a second collection the same day is kept
    assert ev.latest("acme", date(2026, 12, 21), tmp_path)["collected"] == later["collected"]
    assert ev.latest("acme", date(2027, 1, 20), tmp_path)["fresh"]
    assert not ev.latest("acme", date(2027, 1, 21), tmp_path)["fresh"]


def test_failed_check_lowers_a_stated_control_and_raises_a_finding():
    company = load_company(ROOT / "companies" / "larkmoor.yaml", K)
    record, _ = collect(weak_repo())
    fresh = {**record, "fresh": True, "file": "evidence/acme/2026-12-21.json"}
    before = assess(company, K, date(2026, 12, 21))
    after = assess(load_company(ROOT / "companies" / "larkmoor.yaml", K), K, date(2026, 12, 21), (), fresh)
    assert after["evidence"] is fresh                        # the record reaches the reports
    ctl = {c["id"]: c for c in after["controls"]}
    assert ctl["CTL-29"]["stated"] == "Implemented" and ctl["CTL-29"]["status"] == "partial"
    found = {f["id"]: f for f in after["findings"]}
    assert "FND-29" not in {f["id"] for f in before["findings"]}
    assert found["FND-29"]["kind"] == "Failed check" and found["FND-29"]["checks"] == ["G01", "G02", "G11"]
    stale = assess(load_company(ROOT / "companies" / "larkmoor.yaml", K), K, date(2026, 12, 21), (), {**fresh, "fresh": False})
    assert {f["id"] for f in stale["findings"]} == {f["id"] for f in before["findings"]}


def test_company_file_rejects_a_bad_source():
    data = read_yaml(ROOT / "companies" / "larkmoor.yaml")
    data["evidence_sources"] = [{"id": "EVS-01", "type": "github", "repo": "not a repo"}, {"id": "EVS-01", "type": "jira"}]
    problems = " ".join(validate(data, K))
    assert "owner/name" in problems and "used twice" in problems and "jira" in problems


def test_token_end_date_is_recorded_but_not_the_token(monkeypatch):
    class Reply:
        status_code, content = 200, b"{}"
        headers = {"github-authentication-token-expiration": "2027-03-28 16:40:00 UTC"}
    seen = {}
    monkeypatch.setattr(ev.requests, "get", lambda url, headers, timeout: seen.update(headers) or Reply())
    gh = ev.GitHub(token="secret-value")
    gh.get("/repos/acme/app")
    assert gh.expires.startswith("2027-03-28") and seen["Authorization"] == "Bearer secret-value"
    assert "secret-value" not in json.dumps(gh.calls)


def test_ai_packages_in_code_must_be_in_the_inventory():
    repo = strong_repo()
    repo[f"{REPO}/dependency-graph/sbom"] = (200, sbom("pkg:pypi/requests", "pkg:pypi/langchain-openai@0.3", "pkg:npm/%40anthropic-ai/sdk@0.60",
                                                       "pkg:golang/github.com/sashabaranov/go-openai"))
    company = {"slug": "acme", "evidence_sources": [{"id": "EVS-01", "type": "github", "repo": "acme/app"}]}
    record = ev.collect(company, K, now=NOW, token="t", get=fake(repo))
    g13 = next(c for c in record["checks"] if c["id"] == "G13")
    assert g13["result"] == "fail" and all(n in g13["observed"] for n in ("langchain-openai", "@anthropic-ai/sdk", "go-openai"))
    company["evidence_sources"][0]["declared_ai"] = {"langchain-openai": "SYS-002", "@anthropic-ai/sdk": "SYS-001", "github.com/sashabaranov/go-openai": "SYS-003"}
    g13 = next(c for c in ev.collect(company, K, now=NOW, token="t", get=fake(repo))["checks"] if c["id"] == "G13")
    assert g13["result"] == "pass" and "all recorded" in g13["observed"]
    stored = json.dumps(record["sources"][0]["calls"])
    assert "requests" not in stored                                   # only the count and the AI packages are kept
    del repo[f"{REPO}/dependency-graph/sbom"]
    assert collect(repo)[1]["G13"] == "not_checked"
    bad = read_yaml(ROOT / "companies" / "larkmoor.yaml")
    bad["evidence_sources"][0]["declared_ai"] = {"openai": ""}
    assert any("declared_ai" in p for p in validate(bad, K))
