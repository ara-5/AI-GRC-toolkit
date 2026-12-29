"""The local web page: it works, refuses forged forms and odd addresses, and only serves report files."""
import http.client
import io
import json
import shutil
import sys
import threading
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import grc
from engine import web
from engine.facts import ROOT, load_company, load_knowledge

TODAY = date(2026, 12, 18)
K = load_knowledge()


@pytest.fixture
def site(tmp_path):
    companies, output = tmp_path / "companies", tmp_path / "output"
    companies.mkdir()
    shutil.copy(ROOT / "companies" / "larkmoor.yaml", companies)
    (output / "larkmoor").mkdir(parents=True)
    (output / "larkmoor" / "10_AI_Risk_Dashboard.html").write_text("<p>dashboard</p>", encoding="utf-8")
    (output / "larkmoor" / "state.json").write_text(json.dumps({"built": "2026-12-18", "rules": {"A": 1, "B": 2},
        "findings": {"F1": ["x", "High", "Open", "2027-01-01"], "F2": ["y", "Low", "Closed", "2027-01-01"]},
        "files": {"10_AI_Risk_Dashboard.html": "abc"}}), encoding="utf-8")
    (tmp_path / "secret.txt").write_text("not for the web", encoding="utf-8")
    built = []
    tk = web.Toolkit(K, companies, output, build=lambda p: (built.append(p.stem), print(f"built {p.stem}")),
                     assess=lambda p: grc.assessed(p, K, TODAY), status=lambda: "# Status\n\n## Do now\n\n- Run `python grc.py update`.", today=lambda: TODAY)
    server = web.serve(tk, "127.0.0.1", 0, ready=lambda s: None)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield {"port": server.server_address[1], "token": server.token, "built": built, "companies": companies}
    server.shutdown()
    server.server_close()


def call(site, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", site["port"], timeout=60)
    head = {"Host": f"127.0.0.1:{site['port']}", **(headers or {})}
    if isinstance(body, dict):
        body = urlencode(body, doseq=True)
        head["Content-Type"] = "application/x-www-form-urlencoded"
    conn.request(method, path, body=body, headers=head)
    r = conn.getresponse()
    data = r.read()
    conn.close()
    return r.status, data, dict(r.getheaders())


def test_home_page_lists_companies_and_what_needs_attention(site):
    status, body, _ = call(site, "GET", "/")
    page = body.decode()
    assert status == 200 and "Larkmoor" in page and "1 (1 high or critical)" in page
    assert "<code>python grc.py update</code>" in page and site["token"] in page


def test_forms_need_the_page_token_and_a_local_address(site):
    assert call(site, "POST", "/build", {"company": "larkmoor"})[0] == 403
    assert call(site, "POST", "/build", {"company": "larkmoor", "token": "guess"})[0] == 403
    assert call(site, "GET", "/", headers={"Host": "evil.example:80"})[0] == 403      # a renamed address (DNS rebinding)
    assert site["built"] == []
    status, body, _ = call(site, "POST", "/build", {"company": "larkmoor", "token": site["token"]})
    assert status == 200 and site["built"] == ["larkmoor"] and "built larkmoor" in body.decode()


def test_only_report_files_are_served(site):
    assert call(site, "GET", "/files/larkmoor/10_AI_Risk_Dashboard.html")[1] == b"<p>dashboard</p>"
    for path in ["/files/larkmoor/state.json", "/files/larkmoor/../../secret.txt", "/files/larkmoor/..%2f..%2fsecret.txt",
                 "/files/../secret.txt", "/files/nobody/10_AI_Risk_Dashboard.html", "/files/larkmoor/10_missing.html"]:
        status, body, _ = call(site, "GET", path)
        assert status == 404 and b"not for the web" not in body, path


def form(**extra):
    v = {"name": "Web Test Co", "fictional": "yes", "industry": "Software", "headquarters": "Leeds, UK", "employees": "1,200",
         "description": "Makes software.", "s1_name": "Helper", "s1_purpose": "Answers staff questions", "s1_owner": "Head of IT",
         "s1_role": "deployer", "s1_vendor": "ModelCo", "s1_regions": ["UK", "EU"], "s1_domain": "employment", "s1_decision_role": "none",
         "s1_generative": "yes", "s1_personal": "yes", "s1_profiling": "unsure", "fact_dora_entity": "no", "fact_rbi_regulated": "yes"}
    v.update(extra)
    return v


def test_set_up_form_saves_a_company_that_checks(site):
    status, body, _ = call(site, "POST", "/new", {**form(), "token": site["token"]})
    assert status == 200 and "Company saved" in body.decode() and "recorded as &#x27;supports&#x27;" in body.decode()
    path = site["companies"] / "web-test-co.yaml"
    company = load_company(path, K)                     # passes the same checks as any company file
    s = company["systems"][0]
    assert s["regions"] == ["UK", "EU"] and s["decision_role"] == "supports" and s["vendors"] == ["VEN-001"]
    assert "generative" in s["features"] and "profiling" in s["unknown"] and "human_facing" in s["unknown"]
    facts = company["company"]["facts"]
    assert facts["dora_entity"] is False and "rbi_regulated" not in facts       # India was not picked, so its questions are left out
    assert company["company"]["employees"] == 1200 and company["roles"]["executive_sponsor"] == "Chief Executive Officer"


def test_set_up_form_keeps_answers_and_explains_problems(site):
    status, body, _ = call(site, "POST", "/new", {**form(s1_regions=[], s1_owner=""), "token": site["token"]})
    page = body.decode()
    assert status == 200 and "Not saved yet" in page and "pick at least one place" in page and "who owns it" in page
    assert 'value="Answers staff questions"' in page                # nothing typed is lost
    assert not (site["companies"] / "web-test-co.yaml").exists()
    page = call(site, "POST", "/new", {**form(name="Larkmoor"), "token": site["token"]})[1].decode()
    assert "already exists" in page


def test_questionnaire_upload_returns_draft_answers(site):
    boundary = "----toolkit"
    csv = b"Question\nDo you test your AI systems for bias?\nWhere is your car park?\n"
    parts = [f'--{boundary}\r\nContent-Disposition: form-data; name="token"\r\n\r\n{site["token"]}\r\n'.encode(),
             f'--{boundary}\r\nContent-Disposition: form-data; name="company"\r\n\r\nlarkmoor\r\n'.encode(),
             f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="survey.csv"\r\nContent-Type: text/csv\r\n\r\n'.encode() + csv + b"\r\n",
             f"--{boundary}--\r\n".encode()]
    status, body, headers = call(site, "POST", "/answer", b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={boundary}"})
    assert status == 200 and "survey_answered_larkmoor.xlsx" in headers["Content-Disposition"]
    ws = load_workbook(io.BytesIO(body))["Answers"]
    rows = list(ws.iter_rows(values_only=True))
    assert rows[1][0] == "Do you test your AI systems for bias?" and rows[1][2] in ("High", "Medium", "Low") and rows[2][2] == "Low"


def test_set_up_form_asks_the_korean_questions_only_for_korea(site):
    extra = {"s2_name": "Seoul helper", "s2_purpose": "Answers customers in Korea", "s2_owner": "Head of Support", "s2_regions": ["KR"],
             "s2_kr_high_impact": "no", "s2_difc_high_risk": "yes", "fact_kr_domestic_rep": "unsure"}
    assert "Company saved" in call(site, "POST", "/new", {**form(**extra), "token": site["token"]})[1].decode()
    company = load_company(site["companies"] / "web-test-co.yaml", K)
    helper, first = company["systems"][1], company["systems"][0]
    assert helper["kr_high_impact"] is False and "difc_high_risk" not in helper and "kr_high_impact" not in first
    assert "kr_domestic_rep" in company["company"]["facts"] and company["company"]["facts"]["kr_domestic_rep"] is None
