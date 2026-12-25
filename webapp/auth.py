"""Accounts (Amazon Cognito) and subscriptions (Stripe). Passwords and cards never reach this app."""
import base64, functools, hashlib, hmac, html, json, os, secrets, time, urllib.parse, urllib.request

from flask import Blueprint, abort, g, jsonify, redirect, request

bp = Blueprint("auth", __name__)
SESSION_SECONDS = 8 * 3600
ACTIVE = {"active", "trialing"}
PUBLIC = {"auth.login", "auth.callback", "auth.logout", "auth.webhook", "healthz"}
UNPAID = {"auth.subscribe", "auth.billing"}


@functools.lru_cache
def _load(raw, param):
    if raw:
        return json.loads(raw)
    import boto3
    value = boto3.client("ssm").get_parameter(Name=param, WithDecryption=True)
    return json.loads(value["Parameter"]["Value"])


def config():
    raw, param = os.environ.get("AUTH_CONFIG"), os.environ.get("AUTH_CONFIG_PARAM")
    if raw or param:
        return _load(raw, param)
    if "AWS_LAMBDA_FUNCTION_NAME" in os.environ:
        abort(503, "Sign-in is not configured.")  # never run open on Lambda
    return None  # local development: no accounts


def table():
    import boto3
    return boto3.resource("dynamodb").Table(config()["table"])


def load_user(sub):
    return table().get_item(Key={"sub": sub}).get("Item") or {}


def save_user(item):
    table().put_item(Item=item)


def seal(data, seconds):
    body = base64.urlsafe_b64encode(json.dumps({**data, "exp": int(time.time()) + seconds}).encode()).decode()
    return body + "." + hmac.new(config()["session_secret"].encode(), body.encode(), hashlib.sha256).hexdigest()


def unseal(value):
    body, _, signature = (value or "").partition(".")
    good = hmac.new(config()["session_secret"].encode(), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature.encode(), good.encode()):
        return None
    data = json.loads(base64.urlsafe_b64decode(body))
    return data if data["exp"] > time.time() else None


def cookie(response, name, value, seconds):
    response.set_cookie(name, value, max_age=seconds, httponly=True, samesite="Lax",
                        secure=config()["base_url"].startswith("https"))


@bp.before_app_request
def require_subscription():
    if not config() or request.endpoint in PUBLIC:
        return None
    g.user = unseal(request.cookies.get("session"))
    api = request.path.startswith("/api/")
    if not g.user:
        return (jsonify(error="Your session has ended. Reload the page and sign in."), 401) if api else redirect("/login")
    if request.endpoint in UNPAID:
        return None
    # "subscribers" is a Cognito group for access you grant by hand.
    if "subscribers" in g.user["groups"] or load_user(g.user["sub"]).get("status") in ACTIVE:
        return None
    return (jsonify(error="A subscription is needed."), 402) if api else redirect("/subscribe")


@bp.get("/login")
def login():
    c = config()
    if not c:
        return redirect("/")
    state = secrets.token_urlsafe(24)
    query = urllib.parse.urlencode({"response_type": "code", "client_id": c["client_id"], "state": state,
                                    "redirect_uri": c["base_url"] + "callback", "scope": "openid email"})
    response = redirect(f"{c['auth_domain']}/oauth2/authorize?{query}")  # includes "Sign up"
    cookie(response, "state", seal({"state": state}, 600), 600)
    return response


def exchange(code):
    """Trades the code for the ID token's claims. The token comes straight from Cognito over TLS."""
    c = config()
    basic = base64.b64encode(f"{c['client_id']}:{c['client_secret']}".encode()).decode()
    body = urllib.parse.urlencode({"grant_type": "authorization_code", "code": code,
                                   "redirect_uri": c["base_url"] + "callback"}).encode()
    req = urllib.request.Request(c["auth_domain"] + "/oauth2/token", body, {"Authorization": "Basic " + basic})
    with urllib.request.urlopen(req, timeout=10) as r:
        payload = json.load(r)["id_token"].split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    if claims["aud"] != c["client_id"] or claims["iss"] != c["issuer"] or claims["exp"] < time.time():
        abort(401)
    return claims


@bp.get("/callback")
def callback():
    expected = unseal(request.cookies.get("state"))
    if not expected or request.args.get("state") != expected["state"] or "code" not in request.args:
        return redirect("/login")
    claims = exchange(request.args["code"])
    user = {"sub": claims["sub"], "email": claims["email"], "groups": claims.get("cognito:groups", [])}
    response = redirect("/")
    cookie(response, "session", seal(user, SESSION_SECONDS), SESSION_SECONDS)
    response.delete_cookie("state")
    return response


@bp.get("/logout")
def logout():
    c = config()
    if not c:
        return redirect("/")
    query = urllib.parse.urlencode({"client_id": c["client_id"], "logout_uri": c["base_url"]})
    response = redirect(f"{c['auth_domain']}/logout?{query}")
    response.delete_cookie("session")
    return response


def page(body):
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width, initial-scale=1"><title>Subscription</title>'
            '<style>:root{color-scheme:light dark}body{font:16px system-ui;max-width:28rem;margin:15vh auto;'
            'padding:0 1rem}button{font:inherit;padding:8px 16px}</style><h1>Subscription</h1>'
            f'{body}<p><a href="/logout">Sign out</a></p></html>')


@bp.route("/subscribe", methods=["GET", "POST"])
def subscribe():
    c, record = config(), None
    if not c:
        return redirect("/")
    record = load_user(g.user["sub"])
    if record.get("status") in ACTIVE:
        return redirect("/")
    who = f"<p>Signed in as {html.escape(g.user['email'])}.</p>"
    if not c.get("stripe_secret_key"):
        return page(who + "<p>Your account has no access yet. Contact the site owner.</p>")
    if request.method == "GET":
        if request.args.get("paid"):
            return page('<meta http-equiv="refresh" content="3"><p>Confirming your payment…</p>')
        return page(who + '<form method="post"><button>Subscribe</button></form>')
    import stripe
    customer = {"customer": record["customer"]} if record.get("customer") else {"customer_email": g.user["email"]}
    session = stripe.checkout.Session.create(
        api_key=c["stripe_secret_key"], mode="subscription",
        line_items=[{"price": c["stripe_price_id"], "quantity": 1}],
        subscription_data={"metadata": {"sub": g.user["sub"]}},
        success_url=c["base_url"] + "subscribe?paid=1", cancel_url=c["base_url"] + "subscribe", **customer)
    return redirect(session.url, 303)


@bp.get("/billing")
def billing():
    """Stripe's portal: change card, see invoices, cancel."""
    c = config()
    if not c or not c.get("stripe_secret_key"):
        return redirect("/")
    customer = load_user(g.user["sub"]).get("customer")
    if not customer:
        return redirect("/subscribe")
    import stripe
    portal = stripe.billing_portal.Session.create(api_key=c["stripe_secret_key"], customer=customer,
                                                  return_url=c["base_url"])
    return redirect(portal.url, 303)


@bp.post("/stripe/webhook")
def webhook():
    import stripe
    c = config()
    if not c or not c.get("stripe_webhook_secret"):
        abort(404)
    try:
        event = stripe.Webhook.construct_event(request.get_data(), request.headers.get("Stripe-Signature", ""),
                                               c["stripe_webhook_secret"])
    except (ValueError, stripe.SignatureVerificationError):
        abort(400)
    if event["type"].startswith("customer.subscription."):
        # Ask Stripe for the current state, because events can arrive out of order.
        s = stripe.Subscription.retrieve(event["data"]["object"]["id"], api_key=c["stripe_secret_key"])
        sub = getattr(s.metadata, "sub", None)
        if sub:
            old = load_user(sub)
            # An old, ended subscription must not overwrite a newer active one.
            if s.status in ACTIVE or old.get("subscription") in (None, s.id) or old.get("status") not in ACTIVE:
                save_user({"sub": sub, "status": s.status, "subscription": s.id, "customer": s.customer})
    return "ok"
