import io, sys
from pathlib import Path
import pytest
ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT / "cv-generator/scripts"), str(ROOT / "webapp")]
from cvcore import *
from app import app

SAMPLE = ROOT / "cv-generator/assets/sample.xls"

@pytest.mark.parametrize("template", TEMPLATES)
def test_every_template_makes_a_pdf(template):
    html = render_html(apply(parse(SAMPLE)[0], {}), template)
    assert ">nan<" not in html
    assert render_pdf(html).startswith(b"%PDF")

def test_selection():
    data = parse(SAMPLE)[0]
    assert apply(data, {"include": {"skills": []}})["skills"] == []
    with pytest.raises(CVError):
        apply(data, {"include": {"skills": ["99"]}})

def test_web():
    c = app.test_client()
    post = lambda url: c.post(url, data={"workbook": (io.BytesIO(SAMPLE.read_bytes()), "a.xls")})
    assert post("/api/workbook").status_code == 200
    assert post("/api/render/pdf").data.startswith(b"%PDF")
    assert c.post("/api/workbook").status_code == 400

def test_editable_exports():
    import docx
    from cvcore.export import render_docx, render_latex
    cv = apply(parse(SAMPLE)[0], {})
    cv["personal"]["name"] = r"A & B_{100%} \input{x}"
    tex = render_latex(cv)
    assert r"\input{x}" not in tex and r"A \& B\_\{100\%\}" in tex
    assert docx.Document(io.BytesIO(render_docx(cv))).paragraphs[0].text == cv["personal"]["name"]
    c = app.test_client()
    for kind in ("docx", "tex"):
        r = c.post(f"/api/render/{kind}", data={"workbook": (io.BytesIO(SAMPLE.read_bytes()), "a.xls")})
        assert r.status_code == 200


def test_accounts(monkeypatch):
    import hashlib, hmac, json, time, types, auth, stripe
    cfg = {"base_url": "http://localhost/", "session_secret": "s" * 40, "client_id": "cid",
           "auth_domain": "https://auth.example", "stripe_secret_key": "sk_test",
           "stripe_webhook_secret": "whsec_test", "stripe_price_id": "price"}
    monkeypatch.setenv("AUTH_CONFIG", json.dumps(cfg))
    users = {}
    monkeypatch.setattr(auth, "load_user", lambda sub: users.get(sub, {}))
    monkeypatch.setattr(auth, "save_user", lambda item: users.update({item["sub"]: item}))
    monkeypatch.setattr(auth, "exchange", lambda code: {"sub": "u1", "email": "a@example.org"})
    c = app.test_client()
    assert c.get("/").headers["Location"] == "/login"
    assert c.post("/api/workbook").status_code == 401
    state = c.get("/login").headers["Location"].split("state=")[1].split("&")[0]
    assert c.get("/callback?code=x&state=wrong").headers["Location"] == "/login"
    c.get(f"/callback?code=x&state={state}")
    assert c.get("/").headers["Location"] == "/subscribe"
    assert c.post("/api/workbook").status_code == 402

    def send(status, secret="whsec_test"):
        monkeypatch.setattr(stripe.Subscription, "retrieve", lambda *a, **k: types.SimpleNamespace(
            id="sub_1", status=status, customer="cus_1", metadata=types.SimpleNamespace(sub="u1")))
        body = json.dumps({"id": "evt", "object": "event", "type": "customer.subscription.updated",
                           "data": {"object": {"id": "sub_1"}}})
        t = int(time.time())
        sig = hmac.new(secret.encode(), f"{t}.{body}".encode(), hashlib.sha256).hexdigest()
        return c.post("/stripe/webhook", data=body, headers={"Stripe-Signature": f"t={t},v1={sig}"}).status_code

    assert send("active", "forged") == 400 and not users
    assert send("active") == 200
    assert c.get("/").status_code == 200
    assert send("canceled") == 200
    assert c.get("/").headers["Location"] == "/subscribe"
    c.set_cookie("session", "forged.value")
    assert c.get("/").headers["Location"] == "/login"
