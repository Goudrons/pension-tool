from flask import Flask, request, render_template, render_template_string, redirect, url_for, session, send_from_directory
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.middleware.proxy_fix import ProxyFix
import sqlite3
import json
import os
import re
import secrets
from datetime import date, datetime
import calendar

app = Flask(__name__)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

@app.template_filter('tausend')
def tausend_filter(value):
    try:
        return f"{int(value):,}".replace(",", "'")
    except:
        return value

# Brute-Force Schutz (SQLite, Multi-Worker-sicher)
import time
MAX_ATTEMPTS = 5
LOCKOUT_TIME = 900  # 15 Minuten

def _bf_conn():
    c = sqlite3.connect(DB_PATH)
    c.execute("CREATE TABLE IF NOT EXISTS login_attempts (ip TEXT NOT NULL, ts REAL NOT NULL)")
    return c

def is_locked_out(ip):
    now = time.time()
    c = _bf_conn()
    c.execute("DELETE FROM login_attempts WHERE ts < ?", (now - LOCKOUT_TIME,))
    cnt = c.execute("SELECT COUNT(*) FROM login_attempts WHERE ip = ?", (ip,)).fetchone()[0]
    c.commit()
    c.close()
    return cnt >= MAX_ATTEMPTS

def record_attempt(ip):
    c = _bf_conn()
    c.execute("INSERT INTO login_attempts (ip, ts) VALUES (?, ?)", (ip, time.time()))
    c.commit()
    c.close()

def clear_attempts(ip):
    c = _bf_conn()
    c.execute("DELETE FROM login_attempts WHERE ip = ?", (ip,))
    c.commit()
    c.close()

app.permanent_session_lifetime = __import__('datetime').timedelta(minutes=60)

@app.context_processor
def inject_now():
    from datetime import datetime
    return {"now": datetime.now().strftime("%d.%m.%Y")}
def _load_secret_key():
    env_key = os.environ.get("SECRET_KEY", "").strip()
    if env_key:
        return env_key
    key_file = "/opt/pension-app/.secret_key"
    try:
        if os.path.exists(key_file):
            with open(key_file, "r", encoding="utf-8") as kf:
                stored = kf.read().strip()
                if stored:
                    return stored
        generated = secrets.token_hex(32)
        with open(key_file, "w", encoding="utf-8") as kf:
            kf.write(generated)
        os.chmod(key_file, 0o600)
        return generated
    except Exception:
        return secrets.token_hex(32)

app.secret_key = _load_secret_key()
DB_PATH = os.environ.get("PENSION_DB_PATH", os.path.expanduser("~/Library/Application Support/PensionTool/pension.db"))

DEFAULTS = {
    "name": "Standard Szenario",

    "birth_date": "1979-01-01",
    "pension_date": "2045-01-01",
    "target_years": 0,
    "expenses": 0,
    "ahv": 0,
    "ahv_incomes_json": "{}",
    "tax_json": "{}",


    "pk_capital_today_manual": 0,
    "pk_capital": 0,
    "pk_payout_tax_rate": 0,
    "pk_rate": 0,
    "pk_mode": "rente",
    "pk_capital_share": 50,

    "pk2_capital_today_manual": 0,
    "pk2_capital": 0,
    "pk2_payout_tax_rate": 0,
    "pk2_rate": 0,
    "pk2_mode": "rente",
    "pk2_capital_share": 50,

    "pillar3a_1": 0,
    "pillar3a_2": 0,
    "pillar3a_3": 0,
    "pillar3a_4": 0,
    "pillar3a_5": 0,
    "saving_3a_5": 0,
    "saving_3a_frequency_5": "monthly",
    "pillar3a_return_rate": 0,
    "pillar3a_payout_tax_rate": 0,
    "saving_3a_1": 0,
    "saving_3a_frequency_1": "monthly",
    "saving_3a_2": 0,
    "saving_3a_frequency_2": "monthly",
    "saving_3a_3": 0,
    "saving_3a_frequency_3": "monthly",
    "saving_3a_4": 0,
    "saving_3a_frequency_4": "monthly",
    "pillar3a_return_rate_1": 0,
    "pillar3a_payout_tax_rate_1": 0,
    "pillar3a_return_rate_2": 0,
    "pillar3a_payout_tax_rate_2": 0,
    "pillar3a_return_rate_3": 0,
    "pillar3a_payout_tax_rate_3": 0,
    "pillar3a_return_rate_4": 0,
    "pillar3a_payout_tax_rate_4": 0,
    "pillar3a_return_rate_5": 0,
    "pillar3a_payout_tax_rate_5": 0,

    "pillar3b": 0,
    "saving_3b": 0,
    "pillar3b_return_rate": 0,

    "investments": 0,
    "saving_investments": 0,
    "investments_return_rate": 0,

    "savings_account": 0,
    "saving_savings_account": 0,
    "savings_account_return_rate": 0,

    "real_estate_value": 0,
    "mortgage": 0,
    "other_debt": 0,

    "real_estate_growth_rate": 0,
    "mortgage_amortization_yearly": 0,
    "sell_property_at_retirement": 0,
    "paerchen_id1": "",
    "paerchen_id2": "",
    "notes": "",
}

STYLE = "<link rel=\"stylesheet\" href=\"/static/style.css\">"

SHARED_JS = '<script>\ndocument.addEventListener("DOMContentLoaded", function () {\n  function isMoneyField(input) {\n    const name = input.name || "";\n    return [\n      "expenses","ahv",\n      "pk_capital","pk2_capital",\n      "pillar3a_1","pillar3a_2","pillar3a_3","pillar3a_4","pillar3a_5",\n      "saving_3a_1","saving_3a_2","saving_3a_3","saving_3a_4","saving_3a_5",\n      "pillar3b","saving_3b",\n      "investments","saving_investments",\n      "pk_capital_today_manual","pk2_capital_today_manual",\n      "savings_account","real_estate_value","mortgage","partner_ahv"\n    ].includes(name) || name.startsWith("income_");\n  }\n\n  function cleanNumber(value) {\n    return String(value || "").replace(/\'/g, "").replace(/\\s/g, "").replace(",", ".");\n  }\n\n  function formatMoney(input) {\n    let raw = cleanNumber(input.value);\n    if (raw === "" || isNaN(Number(raw))) return;\n    let num = Math.round(Number(raw));\n    input.value = num.toString().replace(/\\B(?=(\\d{3})+(?!\\d))/g, "\'");\n  }\n\n  document.querySelectorAll("input[type=\'text\']").forEach(function (input) {\n    if (!isMoneyField(input)) return;\n    formatMoney(input);\n    input.addEventListener("blur", function () { formatMoney(input); });\n    input.addEventListener("focus", function () { input.value = cleanNumber(input.value); });\n  });\n\n  document.querySelectorAll("form").forEach(function (form) {\n    form.addEventListener("submit", function () {\n      form.querySelectorAll("input[type=\'text\']").forEach(function (input) {\n        if (isMoneyField(input)) input.value = cleanNumber(input.value);\n      });\n    });\n  });\n});\n</script>'

LOGIN_HTML = """
<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no"><link rel="icon" type="image/png" href="/favicon.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Swiss Pension Tool">
<link rel="apple-touch-icon" href="/favicon.png">
<title>Login</title>""" + STYLE + """</head>
<body><div class="wrap"><div class="loginbox card">
<div style="text-align:center;margin-bottom:20px"><img src="/favicon.png" style="width:80px;height:80px;border-radius:18px;background:none"></div>
<h1>Schweizer Pension Tool</h1><div class="card-subtitle">Login — Deine Pension wartet. Leider auch das Alter. 😅</div>
{% if error %}<div style="background:rgba(239,68,68,.1);border:1px solid rgba(239,68,68,.3);border-radius:10px;padding:10px 14px;color:#fca5a5;font-size:13px;margin-bottom:16px">⚠ {{ error }}</div>{% endif %}
<form method="post">
<div class="field"><label>Benutzername</label><input name="username" autofocus></div><br>
<div class="field"><label>Passwort</label><input name="password" type="password"></div>
<button type="submit" class="mt" style="width:100%">Los geht's 🚀</button>
</form>
</div></div>

<div class="footer-version">Version 3.0 · Weil die AHV alleine nicht reicht · Stand {{ now }}</div>

""" + SHARED_JS + """

</body></html>
"""

USERS_HTML = """
<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no"><link rel="icon" type="image/png" href="/favicon.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Swiss Pension Tool">
<link rel="apple-touch-icon" href="/favicon.png">
<title>Benutzer</title>""" + STYLE + """</head>
<body>
<div class="wrap">
<div class="header"><div><h1>Benutzer (die Crew 👥)</h1><div class="subtitle">Nur Admin-ID 1 darf Benutzer verwalten.</div></div>
<div class="topnav"><a class="btn gray" href="/{% if scenario_id %}?id={{ scenario_id }}{% endif %}">Zurück</a><a class="btn red" href="/logout" onclick="return confirm('Tschüss! Denk dran — die Pension plant sich nicht von selbst! 😄')">Feierabend 🏖️</a></div></div>

<div class="card">
<form method="post">
<div class="grid">
<div class="field"><label>Neuer Benutzername</label><input name="username"></div>
<div class="field"><label>Passwort</label><input name="password" type="password"></div>
</div>
<button type="submit" class="mt">Benutzer erstellen</button>
</form>
</div>

<div class="card mt">
<div class="card-title">Vorhandene Benutzer</div>
<table>
<tr><th>Benutzer</th><th>Rolle</th><th>Zuletzt online</th><th>Aktion</th></tr>
{% for u in users %}
<tr>

<td>{{ u.username }}</td>
<td>{% if u.id == 1 %}Admin{% else %}Benutzer{% endif %}</td>
        <td>{% if u.last_seen %}{{ u.last_seen }}{% else %}Noch nie{% endif %}</td>
<td>
{% if u.id != 1 %}
<a class="btn red" style="padding:7px 10px;font-size:12px" href="/users?delete={{ u.id }}" onclick="return confirm('Benutzer wirklich löschen? Szenarien dieses Benutzers werden ebenfalls gelöscht.')">Löschen</a>
{% else %}
-
{% endif %}
</td>
</tr>
{% endfor %}
</table>
</div>
</div><div class="footer-version">Version 3.0 · Weil die AHV alleine nicht reicht · Stand {{ now }}</div>
""" + SHARED_JS + """

</body></html>
"""

# Template ausgelagert nach templates/index.html

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def parse_date(value, fallback):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except Exception:
        return datetime.strptime(fallback, "%Y-%m-%d").date()

def years_between(start, end):
    days = (end - start).days
    return max(0, days / 365.25)

def date_at_age(birth, age):
    try:
        return birth.replace(year=birth.year + age)
    except ValueError:
        return birth.replace(year=birth.year + age, day=28)

def ordinary_pension_date(birth):
    d = date_at_age(birth, 65)
    last_day = calendar.monthrange(d.year, d.month)[1]
    return date(d.year, d.month, last_day)


def init_db():
    conn = db()
    conn.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, last_seen TEXT DEFAULT NULL, first_login INTEGER DEFAULT 1, must_change_password INTEGER DEFAULT 0)")
    try:
        conn.execute("ALTER TABLE users ADD COLUMN first_login INTEGER DEFAULT 1")
    except:
        pass
    try:
        conn.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER DEFAULT 0")
    except:
        pass
    try:
        conn.execute("ALTER TABLE users ADD COLUMN last_seen TEXT DEFAULT NULL")
    except:
        pass
    conn.execute("CREATE TABLE IF NOT EXISTS scenarios (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL)")

    if not conn.execute("SELECT id FROM users WHERE id=1").fetchone():
        conn.execute("INSERT INTO users (id, username, password_hash, must_change_password) VALUES (?, ?, ?, 1)", (1, "admin", generate_password_hash("admin123")))

    columns = {
        "user_id": "INTEGER DEFAULT 1",
        "birth_date": "TEXT DEFAULT '1980-01-01'",
        "pension_date": "TEXT DEFAULT '2045-01-01'",
        "target_years": "REAL DEFAULT 25",
        "expenses": "REAL DEFAULT 5500",
        "ahv": "REAL DEFAULT 0",
        "ahv_incomes_json": "TEXT DEFAULT '{}'",
        "tax_json": "TEXT DEFAULT '{}'",


        "pk_capital_today_manual": "REAL DEFAULT 0",
        "pk2_capital_today_manual": "REAL DEFAULT 0",
        "paerchen_id1": "TEXT DEFAULT ''",
        "paerchen_id2": "TEXT DEFAULT ''",
        "notes": "TEXT DEFAULT ''",
        "pk_capital": "REAL DEFAULT 0",
        "pk_payout_tax_rate": "REAL DEFAULT 8",
        "pk_rate": "REAL DEFAULT 5.2",
        "pk_mode": "TEXT DEFAULT 'rente'",
        "pk_capital_share": "REAL DEFAULT 50",

        "pk2_capital": "REAL DEFAULT 0",
        "pk2_payout_tax_rate": "REAL DEFAULT 8",
        "pk2_rate": "REAL DEFAULT 5.20",
        "pk2_mode": "TEXT DEFAULT 'rente'",
        "pk2_capital_share": "REAL DEFAULT 50",

        "pillar3a_1": "REAL DEFAULT 0",
        "pillar3a_2": "REAL DEFAULT 0",
        "pillar3a_3": "REAL DEFAULT 0",
        "pillar3a_4": "REAL DEFAULT 0",
        "pillar3a_5": "REAL DEFAULT 0",
        "saving_3a": "REAL DEFAULT 0",
        "saving_3a_5": "REAL DEFAULT 0",
        "saving_3a_frequency_5": "TEXT DEFAULT 'monthly'",
        "pillar3a_return_rate": "REAL DEFAULT 4",
        "pillar3a_payout_tax_rate": "REAL DEFAULT 8",
        "saving_3a_1": "REAL DEFAULT 0",
        "saving_3a_frequency_1": "TEXT DEFAULT 'monthly'",
        "saving_3a_2": "REAL DEFAULT 0",
        "saving_3a_frequency_2": "TEXT DEFAULT 'monthly'",
        "saving_3a_3": "REAL DEFAULT 0",
        "saving_3a_frequency_3": "TEXT DEFAULT 'monthly'",
        "saving_3a_4": "REAL DEFAULT 0",
        "saving_3a_frequency_4": "TEXT DEFAULT 'monthly'",
        "pillar3a_return_rate_1": "REAL DEFAULT 0",
        "pillar3a_payout_tax_rate_1": "REAL DEFAULT 0",
        "pillar3a_return_rate_2": "REAL DEFAULT 0",
        "pillar3a_payout_tax_rate_2": "REAL DEFAULT 0",
        "pillar3a_return_rate_3": "REAL DEFAULT 0",
        "pillar3a_payout_tax_rate_3": "REAL DEFAULT 0",
        "pillar3a_return_rate_4": "REAL DEFAULT 0",
        "pillar3a_payout_tax_rate_4": "REAL DEFAULT 0",
        "pillar3a_return_rate_5": "REAL DEFAULT 0",
        "pillar3a_payout_tax_rate_5": "REAL DEFAULT 0",

        "pillar3b": "REAL DEFAULT 0",
        "saving_3b": "REAL DEFAULT 0",
        "pillar3b_return_rate": "REAL DEFAULT 4",

        "investments": "REAL DEFAULT 0",
        "saving_investments": "REAL DEFAULT 0",
        "investments_return_rate": "REAL DEFAULT 5",

        "savings_account": "REAL DEFAULT 0",
        "saving_savings_account": "REAL DEFAULT 0",
        "savings_account_return_rate": "REAL DEFAULT 0",

        "real_estate_value": "REAL DEFAULT 0",
        "mortgage": "REAL DEFAULT 0",
        "other_debt": "REAL DEFAULT 0",
        "real_estate_growth_rate": "REAL DEFAULT 0",
        "mortgage_amortization_yearly": "REAL DEFAULT 0",
        "sell_property_at_retirement": "INTEGER DEFAULT 0",
    }

    existing = [row["name"] for row in conn.execute("PRAGMA table_info(scenarios)").fetchall()]
    for col, typ in columns.items():
        if col not in existing:
            conn.execute(f"ALTER TABLE scenarios ADD COLUMN {col} {typ}")

    conn.commit()
    conn.close()

def require_login():
    uid = session.get("user_id")
    if uid:
        try:
            conn = db()
            conn.execute("UPDATE users SET last_seen=? WHERE id=?", (datetime.now().strftime("%d.%m.%Y %H:%M"), uid))
            conn.commit()
            conn.close()
        except:
            pass
    return "user_id" in session

def current_user_id():
    return session.get("user_id")

def is_admin():
    return current_user_id() == 1

def round_chf(value):
    return round(float(value) * 20) / 20

def chf(value):
    value = round_chf(value)
    return f"{round(value):,}".replace(",", "'")

def parse_number(value, fallback=0):
    try:
        txt = str(value).strip().replace("'", "").replace(" ", "").replace(",", ".")
        if txt == "":
            return fallback
        return float(txt)
    except Exception:
        return fallback

def format_date_ch(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%d.%m.%Y")
    except:
        return value

def input_value(value):
    try:
        return str(int(round(float(value))))
    except Exception:
        return value

def percent_value(value):
    try:
        return f"{float(value):.1f}"
    except Exception:
        return value

def percent2_value(value):
    try:
        return f"{float(value):.2f}"
    except Exception:
        return value

def data_keys():
    return list(DEFAULTS.keys())

def get_scenarios():
    conn = db()
    rows = conn.execute("SELECT * FROM scenarios WHERE user_id=? ORDER BY id DESC", (current_user_id(),)).fetchall()
    conn.close()
    return rows

def get_scenario(sid):
    conn = db()
    row = conn.execute("SELECT * FROM scenarios WHERE id=? AND user_id=?", (sid, current_user_id())).fetchone()
    conn.close()
    return row

def normalize_row(row):
    data = DEFAULTS.copy()
    if row:
        r = dict(row)
        for key in data:
            if key in r and r[key] is not None:
                data[key] = r[key]
        data["id"] = r.get("id")
        birth_tmp = parse_date(data["birth_date"], DEFAULTS["birth_date"])
        data["pension_date"] = ordinary_pension_date(birth_tmp).isoformat()
    else:
        data["id"] = None
    return data

def form_data():
    data = DEFAULTS.copy()
    sid = request.form.get("scenario_id") or None
    data["id"] = int(sid) if sid else None

    existing = None
    existing_ahv_json = "{}"
    if sid:
        existing = get_scenario(sid)
        if existing and "ahv_incomes_json" in existing.keys():
            existing_ahv_json = existing["ahv_incomes_json"] or "{}"
    data["ahv_incomes_json"] = existing_ahv_json
    existing_tax_json = "{}"
    if existing and "tax_json" in existing.keys():
        existing_tax_json = existing["tax_json"] or "{}"
    data["tax_json"] = existing_tax_json
    if sid:
        existing = get_scenario(sid)
        if existing:
            data["paerchen_id1"] = existing["paerchen_id1"] or ""
            data["paerchen_id2"] = existing["paerchen_id2"] or ""
    data["name"] = request.form.get("name", data["name"])
    data["birth_date"] = request.form.get("birth_date", data["birth_date"])
    birth_tmp = parse_date(data["birth_date"], DEFAULTS["birth_date"])
    data["pension_date"] = ordinary_pension_date(birth_tmp).isoformat()
    data["pk_mode"] = request.form.get("pk_mode", data["pk_mode"])
    data["pk2_mode"] = request.form.get("pk2_mode", data["pk2_mode"])

    for key in DEFAULTS:
        if key in ["name", "birth_date", "pension_date", "pk_mode", "pk2_mode", "ahv_incomes_json", "tax_json", "paerchen_id1", "paerchen_id2"]:
            continue
        if key.startswith("saving_3a_frequency_"):
            data[key] = request.form.get(key, data[key])
            continue
        raw_value = request.form.get(key, data[key])
        data[key] = parse_number(raw_value, data.get(key, 0))

    return data

def save_scenario(data):
    conn = db()
    fields = data_keys()
    values = [data[k] for k in fields]

    saved_id = data.get("id")

    if data.get("id"):
        existing = conn.execute(
            "SELECT name FROM scenarios WHERE id=? AND user_id=?",
            (data["id"], current_user_id())
        ).fetchone()

        if existing and existing["name"] == data["name"]:
            set_clause = ", ".join([f"{k}=?" for k in fields])
            conn.execute(
                f"UPDATE scenarios SET {set_clause} WHERE id=? AND user_id=?",
                values + [data["id"], current_user_id()]
            )
            saved_id = data["id"]
        else:
            db_fields = ", ".join(["user_id"] + fields)
            placeholders = ", ".join(["?"] * (len(fields) + 1))
            cur = conn.execute(
                f"INSERT INTO scenarios ({db_fields}) VALUES ({placeholders})",
                [current_user_id()] + values
            )
            saved_id = cur.lastrowid
    else:
        db_fields = ", ".join(["user_id"] + fields)
        placeholders = ", ".join(["?"] * (len(fields) + 1))
        cur = conn.execute(
            f"INSERT INTO scenarios ({db_fields}) VALUES ({placeholders})",
            [current_user_id()] + values
        )
        saved_id = cur.lastrowid

    conn.commit()
    conn.close()
    return saved_id

def grow(value, payment, annual_return, frequency="monthly"):
    saving = payment * 12 if frequency == "monthly" else payment
    base = value + saving
    return base + (base * annual_return)

def grow_with_frequency(value, payment, frequency, annual_return):
    return grow(value, payment, annual_return, frequency)

def calculate(data):
    birth = parse_date(data["birth_date"], DEFAULTS["birth_date"])
    pension = ordinary_pension_date(birth)
    # Alle Eingabewerte gelten per 01.01. des aktuellen Jahres
    real_today = date.today()
    today = date(real_today.year, 1, 1)

    months_to_retire = max(0, (pension.year - today.year) * 12 + (pension.month - today.month) + 1)
    years_to_retire = months_to_retire / 12
    pension_age = years_between(birth, pension)

    pk_capital = data["pk_capital"]
    pk_tax_rate = data["pk_payout_tax_rate"] / 100

    pk2_capital = data["pk2_capital"]
    pk2_tax_rate = data["pk2_payout_tax_rate"] / 100

    pillar3a_return = data["pillar3a_return_rate"] / 100
    pillar3a_tax_rate = data["pillar3a_payout_tax_rate"] / 100

    pillar3a_accounts = [
        {
            "name": f"Säule 3a Konto {i}",
            "value": data.get(f"pillar3a_{i}", 0) or 0,
            "saving": data.get(f"saving_3a_{i}", 0) or 0,
            "freq": data.get(f"saving_3a_frequency_{i}", "monthly") or "monthly",
            "return_rate": (data.get(f"pillar3a_return_rate_{i}", data["pillar3a_return_rate"]) or 0) / 100,
            "tax_rate": (data.get(f"pillar3a_payout_tax_rate_{i}", data["pillar3a_payout_tax_rate"]) or 0) / 100,
            "years_before_pension": 6 - i,
            "paid": False,
            "gross": 0,
            "tax": 0,
            "net": 0,
        }
        for i in range(1, 6)
    ]

    pillar3b = data["pillar3b"]
    pillar3b_return = data["pillar3b_return_rate"] / 100

    investments = data["investments"]
    investments_return = data["investments_return_rate"] / 100

    savings_account = data["savings_account"]
    savings_account_return = data["savings_account_return_rate"] / 100

    warnings = []

    if data["ahv"] <= 0:
        warnings.append("🤔 AHV ist 0 — hast du vergessen einzuzahlen oder lebst du von Luft?")
    elif 0 < data["ahv"] < 1280:
        warnings.append("AHV liegt unter der Minimalrente 2027 (CHF 1'280). Bitte prüfen.")

    if data["expenses"] <= 0:
        warnings.append("💭 Wunschrente ist 0 — von was willst du leben? Luft und Liebe?")

    if data["target_years"] < 10:
        warnings.append("Kapital-Zeitraum ist sehr kurz. Bitte prüfen.")
    elif data["target_years"] > 40:
        warnings.append("Kapital-Zeitraum ist sehr lang. Bitte prüfen.")

    if pk_tax_rate > 0.20 or pk2_tax_rate > 0.20:
        warnings.append("Kapitalbezugssteuer wirkt sehr hoch. Bitte prüfen.")

    if data["pk_rate"] > 7.5 or data["pk2_rate"] > 7.5:
        warnings.append("Umwandlungssatz wirkt sehr hoch. Bitte prüfen.")

    if pillar3a_tax_rate > 0.20:
        warnings.append("3a-Auszahlungssteuer wirkt sehr hoch. Bitte prüfen.")

    if data["pillar3a_return_rate"] > 8:
        warnings.append("3a-Renditeannahme wirkt sehr optimistisch. Bitte prüfen.")

    if data["pillar3b_return_rate"] > 8:
        warnings.append("3b-Renditeannahme wirkt sehr optimistisch. Bitte prüfen.")

    if data["investments_return_rate"] > 8:
        warnings.append("Rendite wirkt sehr optimistisch. Bitte prüfen.")
    if pension <= date.today():
        warnings.append("Pensionsdatum liegt in der Vergangenheit. Bitte prüfen.")
    if data["pk_capital"] > 0 and data["pk_capital_today_manual"] > data["pk_capital"]:
        warnings.append("PK-Kapital bei Pension ist kleiner als heute — negative Rendite? Bitte prüfen.")
    if data["expenses"] > 20000:
        warnings.append("✈️ Wunschrente über CHF 20'000/Monat — hast du auch einen Privatjet eingeplant?")
    if birth.year > date.today().year - 20 or birth.year < date.today().year - 80:
        warnings.append("Geburtsdatum scheint unrealistisch. Bitte prüfen.")

    full_years = months_to_retire // 12
    rest_months = months_to_retire % 12

    # Volle Jahre: alte Excel-kompatible Jahreslogik verwenden
    for year in range(full_years):
        sim_year = today.year + year

        # PK/Kader-PK werden nicht mehr hochgerechnet.
        # Eingabe ist direkt das Kapital bei Alter 65 gemäss PK-Ausweis.

        for a in pillar3a_accounts:
            if not a["paid"]:
                a["value"] = grow_with_frequency(a["value"], a["saving"], a["freq"], a.get("return_rate", pillar3a_return))

                payout_year = pension.year - a["years_before_pension"]
                if sim_year == payout_year:
                    # Auszahlung am Ende des Auszahlungsjahres:
                    # Jahresrendite wurde oben bereits gerechnet.
                    a["gross"] = a["value"]
                    a["tax"] = round_chf(a["gross"] * a.get("tax_rate", pillar3a_tax_rate))
                    a["net"] = round_chf(a["gross"] - a["tax"])
                    a["payout_year"] = payout_year
                    a["value"] = 0
                    a["paid"] = True

        pillar3b = grow(pillar3b, data["saving_3b"], pillar3b_return)
        investments = grow(investments, data["saving_investments"], investments_return)
        savings_account = grow(
            savings_account,
            data["saving_savings_account"],
            savings_account_return
        )

    # Restmonate bis Pension: anteilige Excel-Logik
    # Zins nur auf Anfangskapital der Restperiode, Einzahlung danach
    rest_factor = rest_months / 12

    # PK/Kader-PK bleiben unverändert, da sie direkt aus dem PK-Ausweis stammen.

    for a in pillar3a_accounts:
        if not a["paid"]:
            saving_rest = 0
            if a["freq"] == "monthly":
                saving_rest = a["saving"] * rest_months
            elif a["freq"] == "yearly":
                # Jahreszahlung nur, wenn Dezember in der Restperiode enthalten ist
                if rest_months >= 12:
                    saving_rest = a["saving"]

            base = a["value"] + saving_rest
            a["value"] = base + (base * a.get("return_rate", pillar3a_return) * rest_factor)

    base_3b = pillar3b + (data["saving_3b"] * rest_months)
    pillar3b = base_3b + (base_3b * pillar3b_return * rest_factor)

    base_investments = investments + (data["saving_investments"] * rest_months)
    investments = base_investments + (base_investments * investments_return * rest_factor)

    base_savings = savings_account + (data["saving_savings_account"] * rest_months)
    savings_account = base_savings + (base_savings * savings_account_return * rest_factor)

    for a in pillar3a_accounts:
        if not a["paid"]:
            a["gross"] = a["value"]
            a["tax"] = round_chf(a["gross"] * a.get("tax_rate", pillar3a_tax_rate))
            a["net"] = round_chf(a["gross"] - a["tax"])
            a["payout_year"] = pension.year
            a["value"] = 0
            a["paid"] = True

    pk_gross = pk_capital
    pk2_gross = pk2_capital
    pk_breakdown_gross = pk_gross
    pk2_breakdown_gross = pk2_gross
    total_3a_gross = sum(a["gross"] for a in pillar3a_accounts)
    total_3a_net = round_chf(sum(a["net"] for a in pillar3a_accounts))
    tax_3a = round_chf(sum(a["tax"] for a in pillar3a_accounts))

    pillar3b_gross = pillar3b
    investments_gross = investments
    savings_account_gross = savings_account

    pillar3b_net = round_chf(pillar3b_gross)

    capital_at_retirement = (
        total_3a_net
        + pillar3b_net
    )

    if data["pk_mode"] == "kapital":
        tax_pk = round_chf(pk_gross * pk_tax_rate)
        pk_net = round_chf(pk_gross - tax_pk)
        pk_month = 0
        pk_mode_label = "Kapital"
        pk_usable_net = pk_net
        pk_note = "Kapitalbezug, Steuer abgezogen"
        capital_at_retirement += pk_net
    elif data["pk_mode"] == "misch":
        pk_share = max(0, min(100, data.get("pk_capital_share", 50))) / 100
        pk_capital_part = pk_gross * pk_share
        pk_rent_part = pk_gross - pk_capital_part
        pk_breakdown_gross = pk_capital_part
        tax_pk = round_chf(pk_capital_part * pk_tax_rate)
        pk_net = round_chf(pk_capital_part - tax_pk)
        pk_month = (pk_rent_part * (data["pk_rate"] / 100)) / 12
        pk_mode_label = "Mischvariante"
        pk_usable_net = pk_net
        pk_note = f"Mischvariante: {round(pk_share * 100)}% Kapital, Rest Rente"
        capital_at_retirement += pk_net
    else:
        tax_pk = 0
        pk_net = 0
        pk_breakdown_gross = 0
        pk_month = (pk_gross * (data["pk_rate"] / 100)) / 12
        pk_mode_label = "Rente"
        pk_usable_net = 0
        pk_note = "Wird als Monatsrente vor Einkommenssteuer gerechnet"

    if data["pk2_mode"] == "kapital":
        tax_pk2 = round_chf(pk2_gross * pk2_tax_rate)
        pk2_net = round_chf(pk2_gross - tax_pk2)
        pk2_month = 0
        pk2_usable_net = pk2_net
        pk2_note = "Kapitalbezug, Steuer abgezogen"
        capital_at_retirement += pk2_net
    elif data["pk2_mode"] == "misch":
        pk2_share = max(0, min(100, data.get("pk2_capital_share", 50))) / 100
        pk2_capital_part = pk2_gross * pk2_share
        pk2_rent_part = pk2_gross - pk2_capital_part
        pk2_breakdown_gross = pk2_capital_part
        tax_pk2 = round_chf(pk2_capital_part * pk2_tax_rate)
        pk2_net = round_chf(pk2_capital_part - tax_pk2)
        pk2_month = (pk2_rent_part * (data["pk2_rate"] / 100)) / 12
        pk2_usable_net = pk2_net
        pk2_note = f"Mischvariante: {round(pk2_share * 100)}% Kapital, Rest Rente"
        capital_at_retirement += pk2_net
    else:
        tax_pk2 = 0
        pk2_net = 0
        pk2_breakdown_gross = 0
        pk2_month = (pk2_gross * (data["pk2_rate"] / 100)) / 12
        pk2_usable_net = 0
        pk2_note = "Wird als Monatsrente vor Einkommenssteuer gerechnet"

    total_tax = round_chf(tax_3a + tax_pk + tax_pk2)

    net_worth_today = (
        + data.get("investments", 0)
        + data.get("savings_account", 0)
        + data.get("real_estate_value", 0)
        - data.get("mortgage", 0)
        
    )

    net_worth_retirement = 0

    total_3a_today = (
        data.get("pillar3a_1",0)
        + data.get("pillar3a_2",0)
        + data.get("pillar3a_3",0)
        + data.get("pillar3a_4",0)
        + data.get("pillar3a_5",0)
    )

    total_pension_assets = (
        data.get("pk_capital_today_manual",0)
        + data.get("pk2_capital_today_manual",0)
        + total_3a_today
        + data.get("pillar3b",0)
    )

    total_pension_assets_pension = (
        pk_gross
        + pk2_gross
        + total_3a_gross
        + pillar3b_gross
    )

    real_estate_equity = (
        data.get("real_estate_value",0)
        - data.get("mortgage",0)
    )

    real_estate_future = data.get("real_estate_value", 0)
    mortgage_future = data.get("mortgage", 0)

    growth_rate = data.get("real_estate_growth_rate", 0) / 100
    amortization = data.get("mortgage_amortization_yearly", 0)

    for _ in range(full_years):
        real_estate_future *= (1 + growth_rate)
        mortgage_future = max(0, mortgage_future - amortization)
    if rest_months > 0:
        real_estate_future *= (1 + growth_rate * rest_factor)
        mortgage_future = max(0, mortgage_future - amortization * rest_factor)

    real_estate_equity_future = (
        real_estate_future - mortgage_future
    )

    net_worth_retirement = (
        investments_gross
        + savings_account_gross
        + real_estate_equity_future
        
    )

    real_estate_gain = real_estate_future - data.get("real_estate_value", 0)
    mortgage_change = mortgage_future - data.get("mortgage", 0)
    equity_gain = real_estate_equity_future - real_estate_equity

    investments_gain = investments_gross - data.get("investments", 0)
    savings_account_gain = savings_account_gross - data.get("savings_account", 0)

    net_worth_gain = (
        net_worth_retirement - net_worth_today
    )

    # Gesamtvermögen bei Pension BRUTTO:
    # keine Kapitalbezugssteuern abziehen, damit es mit "Gesamtvermögen heute" vergleichbar bleibt.
    # Die Netto-/Steuerlogik für Monatsrente bleibt unten unverändert über capital_at_retirement.
    if data.get("sell_property_at_retirement", 0):
        capital_at_retirement += real_estate_equity_future

    fixed_income_month = round_chf(data["ahv"] + pk_month + pk2_month)

    target_months = max(1, int(data["target_years"] * 12))
    capital_monthly_income = round_chf(capital_at_retirement / target_months)
    total_available_month = round_chf(fixed_income_month + capital_monthly_income)

    monthly_gap = data["expenses"] - total_available_month
    monthly_gap_text = f"-{chf(monthly_gap)}" if monthly_gap > 0 else f"+{chf(abs(monthly_gap))}"

    wunschrente_pct = 0
    if data["expenses"] > 0:
        wunschrente_pct = round(
            ((total_available_month - data["expenses"]) / data["expenses"]) * 100,
            1
        )

    wunschrente_compare = f"{monthly_gap_text} ({wunschrente_pct:+.1f}%)"


    yearly_gap = max(0, (data["expenses"] - fixed_income_month) * 12)
    last_age = int(round(pension_age))
    remaining = capital_at_retirement

    if yearly_gap <= 0:
        last_age = 100
    else:
        while remaining > 0 and last_age < 100:
            remaining -= yearly_gap
            last_age += 1

    pension_breakdown = [
        {"name": "Pensionskasse", "gross": chf(pk_breakdown_gross), "tax": chf(tax_pk), "net": chf(pk_usable_net), "note": pk_note},
        {"name": "Pensionskasse Kader", "gross": chf(pk2_breakdown_gross), "tax": chf(tax_pk2), "net": chf(pk2_usable_net), "note": pk2_note},
        *[
            {
                "name": a["name"],
                "gross": chf(a["gross"]),
                "tax": chf(a["tax"]),
                "net": chf(a["net"]),
                "note": f"Auszahlung {a.get('payout_year', '')}, Steuer abgezogen"
            }
            for a in pillar3a_accounts
        ],
        {"name": "Säule 3b", "gross": chf(pillar3b_gross), "tax": chf(0), "net": chf(pillar3b_net), "note": "Keine Kapitalbezugssteuer"},
    ]

    # Leere Null-Zeilen ausblenden
    pension_breakdown = [
        row for row in pension_breakdown
        if not (row["gross"] == chf(0) and row["tax"] == chf(0) and row["net"] == chf(0))
    ]

    pillar3a_growth = total_3a_gross - total_3a_today
    pillar3b_growth = pillar3b_gross - data.get("pillar3b",0)

    total_pension_growth = (
        (data.get("pk_capital",0) - data.get("pk_capital_today_manual",0))
        + (data.get("pk2_capital",0) - data.get("pk2_capital_today_manual",0))
        + pillar3a_growth
        + pillar3b_growth
    )

    pk_pension = pk_gross
    pk2_pension = pk2_gross


    return {
        "pension_age": round(pension_age, 1),
        "pension_date_formatted": pension.strftime("%d.%m.%Y"),
        "days_to_pension": max(0, (pension - date.today()).days),
        "total_at_retirement": chf(capital_at_retirement),
        "net_worth_today": chf(net_worth_today),
        "real_estate_value": chf(data.get("real_estate_value",0)),
        "mortgage": chf(data.get("mortgage",0)),
        "real_estate_equity": chf(real_estate_equity),
        "pk_capital_today_manual": chf(data.get("pk_capital_today_manual",0)),
        "pk2_capital_today_manual": chf(data.get("pk2_capital_today_manual",0)),

        "pk_growth": chf(data.get("pk_capital",0) - data.get("pk_capital_today_manual",0)),
        "pk2_growth": chf(data.get("pk2_capital",0) - data.get("pk2_capital_today_manual",0)),
        "pillar3a_growth": chf(pillar3a_growth),
        "pillar3b_growth": chf(pillar3b_growth),
        "total_pension_growth": chf(total_pension_growth),

        "pk_pension": chf(pk_pension),
        "pk_tax": chf(tax_pk),
        "pk_net": chf(pk_net),

        "pk2_tax": chf(tax_pk2),
        "pk2_net": chf(pk2_net),

        "tax_3a": chf(tax_3a),
        "pillar3a_net": chf(total_3a_net),
        "pk2_pension": chf(pk2_pension),
        "pillar3a_today": chf(total_3a_today),
        "pillar3b_today": chf(data.get("pillar3b",0)),
        "pillar3a_pension_gross": chf(total_3a_gross),
        "pillar3a_rows": [
            {
                "name": a["name"],
                "today": chf(float(data.get(f"pillar3a_{idx}", 0) or 0)),
                "growth": chf(a["gross"] - float(data.get(f"pillar3a_{idx}", 0) or 0)),
                "gross": chf(a["gross"]),
                "tax": chf(a["tax"]),
                "net": chf(a["net"]),
                "gross_raw": float(a["gross"]),
                "years_before_pension": a.get("years_before_pension", 0),
            }
            for idx, a in enumerate(pillar3a_accounts, start=1)
            if not (float(data.get(f"pillar3a_{idx}", 0) or 0) == 0 and a["gross"] == 0 and a["tax"] == 0 and a["net"] == 0)
        ],
        "pillar3b_pension_gross": chf(pillar3b_gross),
        "total_pension_assets": chf(total_pension_assets),
        "total_pension_assets_pension": chf(total_pension_assets_pension),
        "investments_today": chf(data.get("investments",0)),
        "savings_account_today": chf(data.get("savings_account",0)),
        "investments_pension": chf(investments_gross),
        "savings_account_pension": chf(savings_account_gross),

        "real_estate_gain": chf(real_estate_gain),
        "mortgage_change": chf(mortgage_change),
        "equity_gain": chf(equity_gain),

        "investments_gain": chf(investments_gain),
        "savings_account_gain": chf(savings_account_gain),

        "net_worth_gain": chf(net_worth_gain),
        "net_worth_retirement": chf(net_worth_retirement),
        "real_estate_future": chf(real_estate_future),
        "mortgage_future": chf(mortgage_future),
        "real_estate_equity_future": chf(real_estate_equity_future),
        "total_tax": chf(total_tax),
        "fixed_income_month": chf(fixed_income_month),
        "capital_monthly_income": chf(capital_monthly_income),
        "total_available_month": chf(total_available_month),
        "wunschrente_compare": wunschrente_compare,
        "monthly_gap": monthly_gap,
        "monthly_gap_text": monthly_gap_text,
        "fun_message": (
            "🥳 Du kannst dir sogar einen Butler leisten!" if monthly_gap <= -2000 else
            "🎉 Perfekt! Die Pension wird grossartig!" if monthly_gap <= 0 else
            "😬 Vielleicht doch noch ein paar Jahre länger arbeiten..." if monthly_gap <= 1000 else
            "🚨 Alarm! Der Kühlschrank wird teurer als die Rente!" if monthly_gap <= 3000 else
            "😱 Vielleicht doch Lotto spielen?"
        ),
        "last_age": last_age,
        "target_age": int(round(pension_age + data["target_years"])),
        "warnings": warnings,
        "warning_fields": {
            "ahv": data["ahv"] <= 0,
            "expenses": data["expenses"] <= 0,
            "target_years": data["target_years"] < 10 or data["target_years"] > 40,
            "pk_rate": data["pk_rate"] > 7.5,
            "pk2_rate": data["pk2_rate"] > 7.5,
            "payout_tax_rate": pk_tax_rate > 0.20 or pk2_tax_rate > 0.20 or pillar3a_tax_rate > 0.20,
            "return_3a": data["pillar3a_return_rate"] > 8,
            "return_3b": data["pillar3b_return_rate"] > 8,
            "return_inv": data["investments_return_rate"] > 8,
            "pension_date": pension <= date.today(),
            "pk_capital": data["pk_capital"] > 0 and data["pk_capital_today_manual"] > data["pk_capital"],
            "expenses_high": data["expenses"] > 20000,
            "birth_date": birth.year > date.today().year - 20 or birth.year < date.today().year - 80,
        },
        "pk_mode_label": pk_mode_label,
        "breakdown": pension_breakdown,
        "breakdown_total_gross": chf(pk_breakdown_gross + pk2_breakdown_gross + total_3a_gross + pillar3b_gross),
        "breakdown_total_net": chf(pk_usable_net + pk2_usable_net + total_3a_net + pillar3b_net),
    }


HELP_HTML = """
<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no"><link rel="icon" type="image/png" href="/favicon.png"><title>Hilfe</title>""" + STYLE + """</head>
<body><div class="wrap">
<div class="header">
  <div><h1>Hilfe</h1><div class="subtitle">Weil Pension komplizierter ist als gedacht 🤯</div></div>
  <div class="topnav"><a class="btn gray" href="/{% if scenario_id %}?id={{ scenario_id }}{% endif %}">Zurück</a><a class="btn red" href="/logout" onclick="return confirm('Tschüss! Denk dran — die Pension plant sich nicht von selbst! 😄')">Feierabend 🏖️</a></div>
</div>

<div class="card">
  <div class="card-title">Schnellstart 🎯</div>
  <ul>
    <li><b>1. Grunddaten:</b> Geburtsdatum und Wunschrente eintragen.</li>
    <li><b>2. AHV ermitteln:</b> AHV-Rechner nutzen, Einkommen eintragen, Ergebnis ins Szenario übernehmen.</li>
    <li><b>3. Vorsorgeausweise eintragen:</b> PK-Ausweis, Säule 3a Konten einzeln erfassen.</li>
    <li><b>4. Vermögen eintragen:</b> Depots, Sparkonto, Immobilien — dann Berechnen.</li>
    <li><b>5. Szenarien vergleichen:</b> Verschiedene Varianten speichern, PDF exportieren.</li>
  </ul>
</div>

<div class="card">
  <div class="card-title">Felder erklärt 📝</div>
  <table>
    <colgroup><col style="width:22%"><col style="width:78%"></colgroup>
    <tr><th>Feld</th><th>Bedeutung</th></tr>
    <tr><td>Wunschrente</td><td>Gewünschter monatlicher Nettobetrag im Rentenalter.</td></tr>
    <tr><td>AHV/Monat</td><td>Voraussichtliche AHV-Rente inkl. 13. Rente (Jahresrente ÷ 12). Empfehlung: AHV-Rechner verwenden.</td></tr>
    <tr><td>Pensionskasse</td><td>Altersguthaben und Umwandlungssatz gemäss PK-Ausweis.</td></tr>
    <tr><td>Kader-PK</td><td>Nur ausfüllen wenn eine separate Kader-PK vorhanden ist.</td></tr>
    <tr><td>Variante</td><td>Rente = monatliche Rente. Kapital = Einmalauszahlung minus Steuern. Mischvariante = beides kombiniert.</td></tr>
    <tr><td>Säule 3a</td><td>Jedes Konto separat erfassen. Auszahlung automatisch auf 5 Jahre gestaffelt. Einzahlungen nur auf Konto 5. Maximalbetrag prüfen: <a href="https://www.raiffeisen.ch/rch/de/privatkunden/vorsorgen-absichern/maximalbetrag.html" target="_blank" rel="noopener" style="color:#60a5fa">raiffeisen.ch</a></td></tr>
    <tr><td>Säule 3b</td><td>Freie Vorsorge ausserhalb der Säule 3a. Keine Kapitalbezugssteuer.</td></tr>
    <tr><td>Depots</td><td>ETF, Aktien, Fonds. Keine Kapitalbezugssteuer.</td></tr>
    <tr><td>Sparkonto</td><td>Liquide Mittel auf Spar- oder Kontokorrentkonten.</td></tr>
    <tr><td>Immobilien</td><td>Marktwert minus Hypothek = Eigenkapital.</td></tr>
  </table>
</div>

<div class="card">
  <div class="card-title">AHV-Rechner 🧮</div>
  <ul>
    <li>44 Beitragsjahre werden automatisch aus dem Geburtsdatum berechnet.</li>
    <li>Einkommen jahresweise eintragen. Leere Folgejahre werden mit dem letzten Lohn weitergeführt.</li>
    <li>Lückenjahre (Einkommen unter CHF 5'000) beeinflussen die Rentenberechnung.</li>
    <li>Beitragslücken können rückwirkend für die letzten 5 Jahre nachgezahlt werden. Ältere Lücken sind verloren.</li>
    <li>Ab 2026: 13. AHV-Rente — bereits im Jahresbetrag enthalten.</li>
    <li>Kontoauszug bestellen: <a href="https://www.ahv-iv.ch/de/Formulare/Bestellung-Kontoauszug/Schweiz" target="_blank" rel="noopener" style="color:#60a5fa">ahv-iv.ch</a></li>
  </ul>
</div>

<div class="card">
  <div class="card-title">Wichtige Hinweise 🔍</div>
  <table>
    <tr><th>Kennzahl</th><th>Bedeutung</th></tr>
    <tr><td>Total Rente/Monat</td><td>AHV + PK-Renten + monatlicher Kapitalverbrauch.</td></tr>
    <tr><td>Vergleich Wunschrente</td><td>Positiv = Überdeckung, Negativ = Lücke.</td></tr>
    <tr><td>Aus Kapital/Monat</td><td>Kapitalverzehr über die gewünschte Bezugsdauer.</td></tr>
    <tr><td>Vorsorgevermögen</td><td>PK + Säule 3a nach Steuern.</td></tr>
    <tr><td>Nettovermögen</td><td>Depots, Sparkonto, Immobilien zum Pensionszeitpunkt.</td></tr>
  </table>
  <ul style="margin-top:14px">
    <li>Planungs- und Vergleichshilfe — keine Steuer-, Rechts- oder Finanzberatung.</li>
    <li>AHV-Renten und Umwandlungssätze können sich ändern.</li>
    <li>Alle Beträge in CHF, ohne Inflationsanpassung.</li>
  </ul>
</div>

</div><div class="footer-version">Version 3.0 · Weil die AHV alleine nicht reicht · Stand {{ now }}</div>
""" + SHARED_JS + """

</body></html>
"""


init_db()  # Einmalig beim Serverstart


@app.route("/help")
def help_page():
    if not require_login():
        return redirect(url_for("login"))
    scenario_id = request.args.get("id")
    return render_template_string(HELP_HTML, scenario_id=scenario_id)


AHV_DEFAULT_INCOMES = """2025=136148
2024=134800
2023=132450
2022=122500
2021=127982
2020=115550
2019=106705
2018=106200
2017=108422
2016=109927
2015=103316
2014=98071
2013=101391
2012=114422
2011=118797
2010=105277
2009=85726
2008=98379
2007=79642
2006=67713
2005=63291
2004=63660
2003=59778
2002=51311
2001=22968"""

# Skala 44 gültig ab 1. Januar 2027 (BSV 318.117.1 df 8.26)
AHV_SKALA_44 = [
    (92160, 2560), (90624, 2540), (89088, 2519), (87552, 2499),
    (86016, 2478), (84480, 2458), (82944, 2437), (81408, 2417),
    (79872, 2396), (78336, 2376), (76800, 2355), (75264, 2335),
    (73728, 2314), (72192, 2294), (70656, 2273), (69120, 2253),
    (67584, 2232), (66048, 2212), (64512, 2191), (62976, 2171),
    (61440, 2150), (59904, 2130), (58368, 2109), (56832, 2089),
    (55296, 2068), (53760, 2048), (52224, 2028), (50688, 2007),
    (49152, 1987), (47616, 1966), (46080, 1946), (44544, 1912),
    (43008, 1879), (41472, 1846), (39936, 1812), (38400, 1779),
    (36864, 1746), (35328, 1713), (33792, 1679), (32256, 1646),
    (30720, 1613), (29184, 1580), (27648, 1546), (26112, 1513),
    (24576, 1480), (23040, 1446), (21504, 1413), (19968, 1380),
    (18432, 1347), (16896, 1313), (15360, 1280),
]

def ahv_years_for_birth(birth_date):
    birth = parse_date(birth_date, DEFAULTS["birth_date"])
    pension = ordinary_pension_date(birth)
    last_year = pension.year - 1
    first_year = last_year - 43
    return list(range(first_year, last_year + 1))


def calc_ahv_result(birth_date, incomes):
    birth = parse_date(birth_date, DEFAULTS["birth_date"])
    pension = ordinary_pension_date(birth)
    years = ahv_years_for_birth(birth_date)

    clean = {}
    last_income = 0
    for y in years:
        raw = str(incomes.get(y, "")).strip()
        if raw != "":
            last_income = parse_number(raw, last_income)
        clean[y] = last_income

    total_income = sum(clean.values())
    average_income = total_income / 44

    gap_years = sum(1 for value in clean.values() if value < 5000)

    pension_month_base = AHV_SKALA_44[0][1]
    for threshold, pension_value in AHV_SKALA_44:
        if average_income <= threshold:
            pension_month_base = pension_value
        else:
            break

    pension_month = pension_month_base * max(0, 44 - gap_years) / 44

    table_rows = [(y, chf(clean[y])) for y in sorted(years, reverse=True)]
    filled_income_by_year = {y: chf(clean[y]) for y in years}

    return {
        "filled_income_by_year": filled_income_by_year,
        "pension_date": pension.strftime("%d.%m.%Y"),
        "average_income": chf(average_income),
        "gap_years": gap_years,
        "ahv_month": chf(pension_month),
        "ahv_month_raw": round(pension_month * 13 / 12),
        "ahv_year": chf(pension_month * 13),
        "pension_year": pension.year,
        "table_rows": table_rows,
    }

AHV_HTML = """
<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no"><link rel="icon" type="image/png" href="/favicon.png"><title>AHV-Rechner</title>""" + STYLE + """</head>
<body><div class="wrap">
<div class="header">
  <div><h1>AHV-Rechner</h1><div class="subtitle">Spoiler: Es wird nicht viel sein. 😅</div></div>
  <div class="topnav"><a class="btn gray" href="/{% if scenario_id %}?id={{ scenario_id }}{% endif %}">Zurück</a><a class="btn gray" target="_blank" rel="noopener" href="https://www.ahv-iv.ch/de/Formulare/Bestellung-Kontoauszug/Schweiz">Kontoauszug bestellen</a><a class="btn gray" href="/ahv">Von vorne anfangen 🙈</a><a class="btn red" href="/logout" onclick="return confirm('Tschüss! Denk dran — die Pension plant sich nicht von selbst! 😄')">Feierabend 🏖️</a></div>
</div>

<div class="card" style="border-color:#2563eb">
  <div class="card-title">AHV-Hinweis</div>
  <div class="card-subtitle">Der AHV-Rechner speichert die Eingaben im aktuellen Szenario. Das Ergebnis wird bewusst nicht automatisch ins Haupttool übernommen.</div>
</div>

{% if result %}
<div class="card" style="border-color:#22c55e;margin-top:18px">
  <div class="card-title">AHV-Ergebnis (die Ernüchterung) 😬</div>
  <div class="grid">
    <div class="field"><label>Pensionierungsdatum</label><input type="text" value="{{ result.pension_date }}" readonly></div>
    <div class="field"><label>Durchschnittliches Einkommen</label><input type="text" value="{{ result.average_income }}" readonly></div>
    <div class="field"><label>Beitragslücken</label><input type="text" value="{{ result.gap_years }}" readonly></div>
    <div class="field"><label>AHV Rente pro Monat</label><input type="text" value="{{ result.ahv_month }}" readonly></div>
    <div class="field"><label>AHV Rente pro Jahr (x13)</label><input type="text" value="{{ result.ahv_year }}" readonly></div>
  </div>
  {% if (request.form.get("married") or saved_married) and (request.form.get("partner_ahv") or saved_partner_ahv) %}
  {% set own = result.ahv_month | replace("'", "") | float %}
  {% set partner = (request.form.get("partner_ahv") or saved_partner_ahv) | replace("'", "") | float %}
  {% set total = own + partner %}
  {% set plafond = 3840 %}
  {% if total > plafond %}
  {% set own_plaf = (own * plafond / total) | round(0) | int %}
  {% set partner_plaf = (partner * plafond / total) | round(0) | int %}
  <div style="background:rgba(239,68,68,.08);border:2px solid #ef4444;border-radius:12px;padding:14px;margin-top:14px">
    <div style="font-size:13px;font-weight:700;color:#ef4444;margin-bottom:10px">⚠ Plafonierung bei Verheirateten (max. CHF 3'840/Monat) — der Staat gönnt euch nicht mehr. Typisch!</div>
    <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px">
      <div style="text-align:center;background:rgba(239,68,68,.1);border-radius:8px;padding:10px">
        <div style="font-size:11px;color:#64748b;margin-bottom:4px">Deine Rente</div>
        <div style="font-size:18px;font-weight:900;color:#ef4444">{{ own_plaf | tausend }}</div>
      </div>
      <div style="text-align:center;background:rgba(239,68,68,.1);border-radius:8px;padding:10px">
        <div style="font-size:11px;color:#64748b;margin-bottom:4px">Partner/in</div>
        <div style="font-size:18px;font-weight:900;color:#ef4444">{{ partner_plaf | tausend }}</div>
      </div>
      <div style="text-align:center;background:rgba(239,68,68,.1);border-radius:8px;padding:10px">
        <div style="font-size:11px;color:#64748b;margin-bottom:4px">Total</div>
        <div style="font-size:18px;font-weight:900;color:#ef4444">{{ plafond | tausend }}</div>
      </div>
    </div>
    <div style="font-size:12px;color:#64748b;margin-top:10px">Bitte plafonierte Rente manuell ins Haupttool übertragen.</div>
  </div>
  {% else %}
  <div style="background:rgba(34,197,94,.08);border:2px solid #22c55e;border-radius:12px;padding:14px;margin-top:14px">
    <div style="font-size:13px;font-weight:700;color:#22c55e">✓ Keine Plafonierung — Total CHF {{ total | int }}/Monat unter dem Limit</div>
  </div>
  {% endif %}
  {% endif %}
  {% if scenario_id %}
  <form method="post" action="/ahv_transfer" style="margin-top:14px">
    <input type="hidden" name="scenario_id" value="{{ scenario_id }}">
    {% if (request.form.get("married") or saved_married) and (request.form.get("partner_ahv") or saved_partner_ahv) %}
    {% set own = result.ahv_month | replace("'", "") | float %}
    {% set partner = (request.form.get("partner_ahv") or saved_partner_ahv) | replace("'", "") | float %}
    {% set total = own + partner %}
    {% if total > 3840 %}
    <input type="hidden" name="ahv_month_raw" value="{{ ((own * 3840 / total) * 13 / 12) | round(0) | int }}">
    {% else %}
    <input type="hidden" name="ahv_month_raw" value="{{ result.ahv_month_raw }}">
    {% endif %}
    {% else %}
    <input type="hidden" name="ahv_month_raw" value="{{ result.ahv_month_raw }}">
    {% endif %}
    <button type="submit" style="background:#1a6b5a;border:0;border-radius:12px;color:white;padding:10px 18px;font-size:14px;font-weight:700;cursor:pointer">AHV-Rente ins Haupttool übernehmen</button>
  </form>
  {% endif %}
</div>
{% endif %}

<form method="post">
<div class="card">
  <div class="card-title">Eingaben</div>
  <div class="grid">
    <div class="field"><label>Geburtsdatum<span class="tooltip-wrap"><span class="tooltip-icon" onclick="var b=this.nextElementSibling;var was=b.style.display==='block';document.querySelectorAll('.tooltip-box').forEach(function(x){x.style.display='none'});b.style.display=was?'none':'block'">i</span><span class="tooltip-box">Dein Geburtsdatum. Bestimmt das Pensionierungsdatum (Ende Monat nach 65. Geburtstag).</span></span></label><input name="birth_date" type="date" value="{{ birth_date }}"></div>
    <div class="field"><label>Verheiratet / eingetragene Partnerschaft<span class="tooltip-wrap"><span class="tooltip-icon" onclick="var b=this.nextElementSibling;var was=b.style.display==='block';document.querySelectorAll('.tooltip-box').forEach(function(x){x.style.display='none'});b.style.display=was?'none':'block'">i</span><span class="tooltip-box">Bei Verheirateten werden beide AHV-Renten proportional auf max. CHF 3'840/Monat plafoniert.</span></span></label>
      <div style="display:flex;align-items:center;gap:12px;margin-top:8px">
        <input type="checkbox" name="married" id="married" value="1" {% if request.form.get("married") or saved_married %}checked{% endif %} style="width:20px;height:20px;min-height:0;cursor:pointer" onchange="document.getElementById('partner-field').style.display=this.checked?'block':'none'">
        <label for="married" style="margin:0;font-size:14px;cursor:pointer">Ja, ich bin verheiratet</label>
      </div>
    </div>
    <div class="field" id="partner-field" style="display:{% if request.form.get('married') or saved_married %}block{% else %}none{% endif %}">
      <label>AHV-Rente Partner/in pro Monat (ohne 13. Rente)<span class="tooltip-wrap"><span class="tooltip-icon" onclick="var b=this.nextElementSibling;var was=b.style.display==='block';document.querySelectorAll('.tooltip-box').forEach(function(x){x.style.display='none'});b.style.display=was?'none':'block'">i</span><span class="tooltip-box">Monatliche AHV-Rente des Partners/der Partnerin gemäss AHV-Ausweis. Wird für die Plafonierungsberechnung verwendet.</span></span></label>
      <input name="partner_ahv" type="text" inputmode="decimal" id="partner_ahv" value="{{ request.form.get('partner_ahv', saved_partner_ahv) }}" placeholder="z.B. 2'200">
    </div>
  </div>
  <div class="card mt">
    <table>
      <tr>
        <th colspan="3" style="font-size:18px;text-align:left;border-right:4px solid #64748b">AHV-pflichtige Einkommen</th>
        <th colspan="2" style="font-size:18px;text-align:right;padding-right:18px">Skala 44</th>
      </tr>
      <tr>
        <th>Jahr</th>
        <th class="num" style="width:180px">Lohn manuell</th>
        <th class="num" style="border-right:4px solid #64748b">Lohn gerechnet</th>
        <th class="num">Ø Einkommen</th>
        <th class="num">AHV/Monat</th>
      </tr>

      {% for row in ahv_table_rows %}
      <tr>
        <td>{{ row.year if row.year }}</td>
        <td class="num">
          {% if row.year %}
          <input name="income_{{ row.year }}" type="text" inputmode="decimal" style="max-width:160px" value="{{ input_value(row.manual) if row.manual else "" }}">
          {% endif %}
        </td>
        <td class="num" style="border-right:4px solid #64748b">{{ row.filled }}</td>
        
        <td class="num">{{ row.scale_income }}</td>
        <td class="num">{{ row.scale_pension }}</td>
      </tr>
      {% endfor %}
    </table>
  </div>
  <button type="submit" class="mt">AHV berechnen</button>
</div>
</form>


</div><div class="footer-version">Version 3.0 · Weil die AHV alleine nicht reicht · Stand {{ now }}</div>
""" + SHARED_JS + """

</body></html>
"""

def save_ahv_to_scenario(scenario_id, incomes):
    if not scenario_id:
        return

    conn = db()
    conn.execute(
        "UPDATE scenarios SET ahv_incomes_json=? WHERE id=? AND user_id=?",
        (json.dumps(incomes), scenario_id, current_user_id())
    )
    conn.commit()
    conn.close()

def load_ahv_from_scenario(scenario_id):
    if not scenario_id:
        return {}

    row = get_scenario(scenario_id)
    if not row or "ahv_incomes_json" not in row.keys():
        return {}

    try:
        raw = row["ahv_incomes_json"] or "{}"
        data = json.loads(raw)
        result = {}
        for k, v in data.items():
            if str(k).startswith("__"):
                result[k] = v
            else:
                try:
                    result[int(k)] = v
                except (ValueError, TypeError):
                    pass
        return result
    except Exception:
        return {}


@app.route("/ahv", methods=["GET", "POST"])
def ahv_page():
    if not require_login():
        return redirect(url_for("login"))

    scenario_id = request.args.get("id")
    scenario = normalize_row(get_scenario(scenario_id)) if scenario_id and get_scenario(scenario_id) else None

    birth_date = scenario["birth_date"] if scenario else DEFAULTS["birth_date"]
    result = None

    if request.args.get("reset") == "1":
        save_ahv_to_scenario(scenario_id, {})

    default_incomes = load_ahv_from_scenario(scenario_id)
    saved_married = str(default_incomes.pop("__married__", ""))
    saved_partner_ahv = str(default_incomes.pop("__partner_ahv__", ""))

    if request.method == "POST":
        saved_married = request.form.get("married", "")
        saved_partner_ahv = request.form.get("partner_ahv", "")
        birth_date = request.form.get("birth_date", birth_date)
    years = ahv_years_for_birth(birth_date)
    incomes = {}
    for y in years:
        if request.method == "POST":
            incomes[y] = request.form.get(f"income_{y}", "")
        else:
            incomes[y] = default_incomes.get(y, "")

    if request.method == "POST":
        incomes["__married__"] = saved_married
        incomes["__partner_ahv__"] = saved_partner_ahv
        save_ahv_to_scenario(scenario_id, incomes)
        result = calc_ahv_result(birth_date, incomes)
    elif any(str(v).strip() for v in incomes.values()):
        result = calc_ahv_result(birth_date, incomes)

    scale_rows = [(chf(threshold), chf(pension)) for threshold, pension in AHV_SKALA_44]
    years_desc = sorted(years, reverse=True)
    max_rows = max(len(years_desc), len(scale_rows))

    ahv_table_rows = []
    for i in range(max_rows):
        y = years_desc[i] if i < len(years_desc) else None
        scale_income, scale_pension = scale_rows[i] if i < len(scale_rows) else ("", "")

        ahv_table_rows.append({
            "year": y,
            "manual": chf(parse_number(incomes.get(y, ""),0)) if incomes.get(y,"") not in ["",None] and y else "",
            "filled": result["filled_income_by_year"].get(y, "") if result and y else "",
            "scale_income": scale_income,
            "scale_pension": scale_pension,
        })

    return render_template_string(
        AHV_HTML,
        birth_date=birth_date,
        ahv_table_rows=ahv_table_rows,
        result=result,
        scenario_id=scenario_id,
        input_value=input_value,
        saved_married=saved_married,
        saved_partner_ahv=saved_partner_ahv
    )



CHANGE_PW_HTML = """
<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" type="image/png" href="/favicon.png"><title>Passwort ändern</title>""" + STYLE + """</head>
<body>
<div style="min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:20px">
  <div style="width:100%;max-width:420px">
    <div style="text-align:center;margin-bottom:24px">
      <div style="font-size:48px;margin-bottom:12px">🔐</div>
      <h1 style="margin:0 0 8px;font-size:24px">Passwort ändern (hoffentlich was Besseres als 1234) 🔐</h1>
      <p style="color:#94a3b8;margin:0;font-size:14px;line-height:1.5">Du musst dein Initialpasswort ändern bevor du fortfahren kannst.</p>
    </div>
    <div class="card" style="padding:28px">
      {% if error %}<div style="background:rgba(239,68,68,.1);border:1px solid rgba(239,68,68,.3);border-radius:10px;padding:10px 14px;color:#fca5a5;font-size:13px;margin-bottom:16px">{{ error }}</div>{% endif %}
      <form method="post">
        <div class="field" style="margin-bottom:14px">
          <label>Neues Passwort</label>
          <input name="password" type="password" id="pw-input" oninput="checkPw(this.value)" autocomplete="new-password">
          <div id="pw-strength" style="margin-top:6px;height:4px;border-radius:99px;background:#e2e8f0;overflow:hidden"><div id="pw-bar" style="height:100%;width:0%;transition:.3s;border-radius:99px"></div></div>
          <div id="pw-label" style="font-size:11px;color:#64748b;margin-top:4px"></div>
        </div>
        <div class="field" style="margin-bottom:20px">
          <label>Passwort bestätigen</label>
          <input name="confirm_password" type="password" autocomplete="new-password">
        </div>
        <div style="background:#f1f5f9;border-radius:10px;padding:12px;margin-bottom:16px;font-size:12px">
          <b style="color:#e5e7eb;display:block;margin-bottom:6px">Anforderungen:</b>
          <div id="req-len" style="color:#ef4444">✗ Mindestens 10 Zeichen</div>
          <div id="req-upper" style="color:#ef4444">✗ Mindestens ein Grossbuchstabe</div>
          <div id="req-num" style="color:#ef4444">✗ Mindestens eine Zahl</div>
          <div id="req-special" style="color:#ef4444">✗ Mindestens ein Sonderzeichen (!@#$%...)</div>
        </div>
        <button type="submit" style="width:100%;background:linear-gradient(135deg,#2563eb,#0ea5e9);border:0;border-radius:14px;color:white;font-size:16px;font-weight:700;padding:14px;cursor:pointer">Passwort speichern</button>
      </form>
    </div>
  </div>
</div>
<script>
function checkPw(val) {
  var bar = document.getElementById('pw-bar');
  var label = document.getElementById('pw-label');
  if (!bar) return;
  var score = 0;
  if (val.length >= 10) score++;
  if (val.length >= 14) score++;
  if (/[A-Z]/.test(val)) score++;
  if (/[0-9]/.test(val)) score++;
  if (/[^A-Za-z0-9]/.test(val)) score++;
  var colors = ['#ef4444','#f97316','#eab308','#22c55e','#10b981'];
  var labels = ['Sehr schwach','Schwach','Mittel','Stark','Sehr stark'];
  bar.style.width = (score * 20) + '%';
  bar.style.background = colors[Math.max(0,score-1)];
  label.textContent = val.length > 0 ? (labels[score-1] || 'Sehr stark') : '';
  label.style.color = colors[Math.max(0,score-1)];
  // Anforderungen farbig
  function setReq(id, ok) {
    var el = document.getElementById(id);
    if (!el) return;
    el.style.color = ok ? '#22c55e' : '#ef4444';
    el.textContent = (ok ? '✓' : '✗') + el.textContent.substring(1);
  }
  setReq('req-len', val.length >= 10);
  setReq('req-upper', /[A-Z]/.test(val));
  setReq('req-num', /[0-9]/.test(val));
  setReq('req-special', /[^A-Za-z0-9]/.test(val));
}
</script>
</body></html>
"""

PAERCHEN_HTML = """
<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><link rel="icon" type="image/png" href="/favicon.png"><title>Pärchen-Übersicht</title>""" + STYLE + """</head>
<body><div class="wrap">
<div class="header">
  <div><h1>Pärchen-Übersicht</h1><div class="subtitle">Doppelt hält besser — auch bei der Altersvorsorge! 👫</div></div>
  <div class="topnav"><a class="btn gray" href="/{% if scenario_id %}?id={{ scenario_id }}{% endif %}">Zurück</a><a class="btn red" href="/logout" onclick="return confirm('Tschüss! Denk dran — die Pension plant sich nicht von selbst! 😄')">Feierabend 🏖️</a></div>
</div>

<div class="card">
  <div class="card-title">Szenarien auswählen</div>
  <form method="post">
    <div class="grid">
      <div class="field"><label>Person 1</label>
        <select name="id1">
          <option value="">— auswählen —</option>
          {% for s in scenarios %}<option value="{{ s.id }}" {% if s.id|string == id1 %}selected{% endif %}>{{ s.name }}</option>{% endfor %}
        </select>
      </div>
      <div class="field"><label>Person 2</label>
        <select name="id2">
          <option value="">— auswählen —</option>
          {% for s in scenarios %}<option value="{{ s.id }}" {% if s.id|string == id2 %}selected{% endif %}>{{ s.name }}</option>{% endfor %}
        </select>
      </div>
    </div>
    <button type="submit" class="mt">Gemeinsam rechnen 🧮</button>
  </form>
</div>

{% if r1 and r2 %}
<div class="print-title" style="display:block;border-bottom:2px solid #334155;padding-bottom:10px;margin-bottom:18px">
  <h1 style="color:var(--text)">{{ name1 }} &amp; {{ name2 }}</h1>
  <div>Pärchen-Übersicht · Gemeinsame Pensionsplanung</div>
</div>

<div class="kpis">
  <div class="kpi main" style="border-color:#22c55e;box-shadow:0 18px 50px rgba(34,197,94,.15)">
    <div class="kpi-label">Total Rente pro Monat</div>
    <div class="kpi-value ok">{{ total_available_month }}</div>
  </div>
  <div class="kpi main">
    <div class="kpi-label">AHV + PK-Rente pro Monat</div>
    <div class="kpi-value">{{ total_fixed_income }}</div>
  </div>
  <div class="kpi main">
    <div class="kpi-label">Aus Kapital pro Monat</div>
    <div class="kpi-value">{{ total_capital_income }}</div>
  </div>
  <div class="kpi main">
    <div class="kpi-label">Wunschrente Total</div>
    <div class="kpi-value">{{ total_wunschrente }}</div>
  </div>
  <div class="kpi sub">
    <div class="kpi-label">Vorsorgevermögen bei Pension nach Steuern</div>
    <div class="kpi-value">{{ total_at_retirement }}</div>
  </div>
  <div class="kpi sub">
    <div class="kpi-label">Nettovermögen bei Pension (ohne Vorsorge)</div>
    <div class="kpi-value">{{ total_net_worth }}</div>
  </div>
</div>

<div class="card" style="margin-top:18px">
  <div class="card-title">Vergleich</div>
  <table>
    <colgroup><col style="width:34%"><col style="width:22%"><col style="width:22%"><col style="width:22%"></colgroup>
    <tr><th>Kennzahl</th><th class="num">{{ name1 }}</th><th class="num">{{ name2 }}</th><th class="num">Total</th></tr>
    <tr><td>AHV + PK-Rente/Monat</td><td class="num">{{ r1.fixed_income_month }}</td><td class="num">{{ r2.fixed_income_month }}</td><td class="num">{{ total_fixed_income }}</td></tr>
    <tr><td>Aus Kapital/Monat</td><td class="num">{{ r1.capital_monthly_income }}</td><td class="num">{{ r2.capital_monthly_income }}</td><td class="num">{{ total_capital_income }}</td></tr>
    <tr><td><b>Total Rente/Monat</b></td><td class="num"><b>{{ r1.total_available_month }}</b></td><td class="num"><b>{{ r2.total_available_month }}</b></td><td class="num"><b>{{ total_available_month }}</b></td></tr>
    <tr><td>Vorsorgevermögen nach Steuern</td><td class="num">{{ r1.total_at_retirement }}</td><td class="num">{{ r2.total_at_retirement }}</td><td class="num">{{ total_at_retirement }}</td></tr>
    <tr><td>Nettovermögen bei Pension</td><td class="num">{{ r1.net_worth_retirement }}</td><td class="num">{{ r2.net_worth_retirement }}</td><td class="num">{{ total_net_worth }}</td></tr>
  </table>
</div>
{% endif %}

</div><div class="footer-version">Version 3.0 · Weil die AHV alleine nicht reicht · Stand {{ now }}</div>
""" + SHARED_JS + """
<script>
function handleTooltip(e){
  var icon=e.target.closest(".tooltip-icon");
  if(icon){
    e.preventDefault();
    e.stopPropagation();
    var wrap=icon.closest(".tooltip-wrap");
    var was=wrap.classList.contains("active");
    document.querySelectorAll(".tooltip-wrap").forEach(function(w){w.classList.remove("active");});
    if(!was)wrap.classList.add("active");
  } else {
    document.querySelectorAll(".tooltip-wrap").forEach(function(w){w.classList.remove("active");});
  }
}
document.addEventListener("click",handleTooltip);
document.addEventListener("touchend",handleTooltip);
</script>
</body></html>
"""

# Template ausgelagert nach templates/report.html


@app.route("/ahv_transfer", methods=["POST"])
def ahv_transfer():
    if not require_login():
        return redirect(url_for("login"))
    scenario_id = request.form.get("scenario_id")
    ahv_month_raw = request.form.get("ahv_month_raw", "0") or "0"
    if scenario_id:
        try:
            ahv_val = float(ahv_month_raw)
        except:
            ahv_val = 0
        conn = db()
        conn.execute(
            "UPDATE scenarios SET ahv=? WHERE id=? AND user_id=?",
            (ahv_val, scenario_id, current_user_id())
        )
        conn.commit()
        conn.close()
    return redirect(url_for("home", id=scenario_id))


@app.route("/paerchen", methods=["GET", "POST"])
def paerchen():
    if not require_login():
        return redirect(url_for("login"))
    scenario_id = request.args.get("id")
    scenarios = get_scenarios()
    saved = normalize_row(get_scenario(scenario_id)) if scenario_id and get_scenario(scenario_id) else {}
    if request.method == "POST":
        id1 = request.form.get("id1", "")
        id2 = request.form.get("id2", "")
    else:
        id1 = str(saved.get("paerchen_id1", "") or session.get("paerchen_id1", ""))
        id2 = str(saved.get("paerchen_id2", "") or session.get("paerchen_id2", ""))
    r1 = r2 = None
    name1 = name2 = ""
    total_available_month = total_fixed_income = total_capital_income = ""
    total_at_retirement = total_net_worth = total_wunschrente = ""

    if request.method == "POST":
        if id1 and id2:
            session["paerchen_id1"] = id1
            session["paerchen_id2"] = id2
        else:
            session.pop("paerchen_id1", None)
            session.pop("paerchen_id2", None)
        if scenario_id:
            conn = db()
            conn.execute("UPDATE scenarios SET paerchen_id1=?, paerchen_id2=? WHERE id=? AND user_id=?",
                (id1, id2, scenario_id, current_user_id()))
            conn.commit()
            conn.close()
    if id1 and id2 and id1 != id2:
        row1 = get_scenario(id1)
        row2 = get_scenario(id2)
        if row1 and row2:
            d1 = normalize_row(row1)
            d2 = normalize_row(row2)
            r1 = calculate(d1)
            r2 = calculate(d2)
            name1 = d1["name"]
            name2 = d2["name"]

            def pc(v):
                try:
                    return float(str(v).replace("'","").replace(" ","").strip() or 0)
                except:
                    return 0

            total_available_month = chf(pc(r1["total_available_month"]) + pc(r2["total_available_month"]))
            total_fixed_income = chf(pc(r1["fixed_income_month"]) + pc(r2["fixed_income_month"]))
            total_capital_income = chf(pc(r1["capital_monthly_income"]) + pc(r2["capital_monthly_income"]))
            total_at_retirement = chf(pc(r1["total_at_retirement"]) + pc(r2["total_at_retirement"]))
            total_net_worth = chf(pc(r1["net_worth_retirement"]) + pc(r2["net_worth_retirement"]))
            total_wunschrente = chf(d1["expenses"] + d2["expenses"])

    return render_template_string(
        PAERCHEN_HTML,
        scenarios=scenarios,
        scenario_id=scenario_id,
        id1=id1, id2=id2,
        r1=r1, r2=r2,
        name1=name1, name2=name2,
        total_available_month=total_available_month,
        total_fixed_income=total_fixed_income,
        total_capital_income=total_capital_income,
        total_at_retirement=total_at_retirement,
        total_net_worth=total_net_worth,
        total_wunschrente=total_wunschrente,
    )


@app.route("/report")
def report():
    if not require_login():
        return redirect(url_for("login"))

    sid = request.args.get("id")
    if not sid:
        return redirect(url_for("home"))

    row = get_scenario(sid)
    if not row:
        return redirect(url_for("home"))

    data = normalize_row(row)
    for k, default_val in DEFAULTS.items():
        if isinstance(default_val, (int, float)):
            data[k] = parse_number(data.get(k), default_val)
    result = calculate(data)
    created = datetime.now().strftime("%d.%m.%Y")

    if data["pk_mode"] == "kapital":
        pk1_month, pk1_rent_cap = 0, 0
        pk1_note, pk1_rent_info = "100% Kapitalbezug", "Kapitalbezug gewählt"
    elif data["pk_mode"] == "misch":
        sh1 = max(0, min(100, data.get("pk_capital_share", 50))) / 100
        pk1_rent_cap = data["pk_capital"] * (1 - sh1)
        pk1_month = (pk1_rent_cap * (data["pk_rate"] / 100)) / 12
        pk1_note = f"Misch: {round(sh1 * 100)}% Kap. / {round((1 - sh1) * 100)}% Rente"
        pk1_rent_info = f"UWS {percent2_value(data['pk_rate'])}% auf {round((1 - sh1) * 100)}%"
    else:
        pk1_rent_cap = data["pk_capital"]
        pk1_month = (data["pk_capital"] * (data["pk_rate"] / 100)) / 12
        pk1_note, pk1_rent_info = "100% Verrentung", f"UWS {percent2_value(data['pk_rate'])}%"

    if data["pk2_mode"] == "kapital":
        pk2_month, pk2_rent_cap = 0, 0
        pk2_note, pk2_rent_info = "100% Kapitalbezug", "Kapitalbezug gewählt"
    elif data["pk2_mode"] == "misch":
        sh2 = max(0, min(100, data.get("pk2_capital_share", 50))) / 100
        pk2_rent_cap = data["pk2_capital"] * (1 - sh2)
        pk2_month = (pk2_rent_cap * (data["pk2_rate"] / 100)) / 12
        pk2_note = f"Misch: {round(sh2 * 100)}% Kap. / {round((1 - sh2) * 100)}% Rente"
        pk2_rent_info = f"UWS {percent2_value(data['pk2_rate'])}% auf {round((1 - sh2) * 100)}%"
    else:
        pk2_rent_cap = data["pk2_capital"]
        pk2_month = (data["pk2_capital"] * (data["pk2_rate"] / 100)) / 12
        pk2_note, pk2_rent_info = "100% Verrentung", f"UWS {percent2_value(data['pk2_rate'])}%"

    cap_month_num = parse_number(result["capital_monthly_income"], 0)
    total_month_num = parse_number(result["total_available_month"], 0)

    if total_month_num > 0:
        pct_ahv = round(data["ahv"] / total_month_num * 100)
        pct_pk1 = round(pk1_month / total_month_num * 100)
        pct_pk2 = round(pk2_month / total_month_num * 100)
        pct_cap = max(0, 100 - pct_ahv - pct_pk1 - pct_pk2)
    else:
        pct_ahv = pct_pk1 = pct_pk2 = pct_cap = 0

    return render_template("report.html",
        data=data,
        result=result,
        created=created,
        chf=chf,
        format_date_ch=format_date_ch,
        percent_value=percent_value,
        percent2_value=percent2_value,
        pk1_month=pk1_month,
        pk2_month=pk2_month,
        pk1_note=pk1_note,
        pk2_note=pk2_note,
        pk1_rent_info=pk1_rent_info,
        pk2_rent_info=pk2_rent_info,
        pk_rent_capital_total=pk1_rent_cap + pk2_rent_cap,
        cap_month_num=cap_month_num,
        total_month_num=total_month_num,
        pct_ahv=pct_ahv,
        pct_pk1=pct_pk1,
        pct_pk2=pct_pk2,
        pct_cap=pct_cap,
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        conn = db()
        user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        conn.close()
        ip = request.remote_addr
        if is_locked_out(ip):
            error = "Zu viele fehlgeschlagene Versuche. Bitte 15 Minuten warten."
        elif not username or not password:
            error = "Bitte Benutzername und Passwort eingeben."
        elif not user:
            record_attempt(ip)
            error = "Benutzername nicht gefunden."
        elif not check_password_hash(user["password_hash"], password):
            record_attempt(ip)
            error = "Passwort falsch."
        if user and check_password_hash(user["password_hash"], password) and not is_locked_out(ip):
            clear_attempts(ip)
            session.permanent = True
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            conn2 = db()
            conn2.execute("UPDATE users SET last_seen=? WHERE id=?", (datetime.now().strftime("%d.%m.%Y %H:%M"), user["id"]))
            last = conn2.execute("SELECT id FROM scenarios WHERE user_id=? ORDER BY id DESC LIMIT 1", (user["id"],)).fetchone()
            must_change = conn2.execute("SELECT must_change_password FROM users WHERE id=?", (user["id"],)).fetchone()
            is_first = conn2.execute("SELECT first_login FROM users WHERE id=?", (user["id"],)).fetchone()
            if is_first and is_first[0]:
                conn2.execute("UPDATE users SET first_login=0 WHERE id=?", (user["id"],))
            conn2.commit()
            conn2.close()
            if must_change and must_change[0]:
                if is_first and is_first[0]:
                    return redirect(url_for("change_password_forced") + "?tour=1")
                return redirect(url_for("change_password_forced"))
            if is_first and is_first[0]:
                return redirect(url_for("home") + "?tour=1")
            if last:
                return redirect(url_for("home", id=last["id"]))
            return redirect(url_for("home"))

    return render_template_string(LOGIN_HTML, error=error)

def validate_password_strength(pw):
    if not pw or len(pw) < 10:
        return "Passwort muss mindestens 10 Zeichen haben."
    if not (re.search(r"[A-Z]", pw) and re.search(r"[0-9]", pw) and re.search(r"[^A-Za-z0-9]", pw)):
        return "Passwort muss Grossbuchstaben, Zahlen und Sonderzeichen enthalten."
    return None

@app.route("/change_password_forced", methods=["GET", "POST"])
def change_password_forced():
    if not require_login():
        return redirect(url_for("login"))
    error = None
    if request.method == "POST":
        new_pw = request.form.get("password", "")
        confirm_pw = request.form.get("confirm_password", "")
        pw_err = validate_password_strength(new_pw)
        if pw_err:
            error = pw_err
        elif new_pw != confirm_pw:
            error = "Passwörter stimmen nicht überein."
        else:
            conn = db()
            conn.execute(
                "UPDATE users SET password_hash=?, must_change_password=0 WHERE id=?",
                (generate_password_hash(new_pw), current_user_id())
            )
            conn.commit()
            conn.close()
            return redirect(url_for("home"))
    return render_template_string(CHANGE_PW_HTML, error=error)


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

ACCOUNT_HTML = """
<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no"><link rel="icon" type="image/png" href="/favicon.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="Swiss Pension Tool">
<link rel="apple-touch-icon" href="/favicon.png">
<title>Mein Konto</title>""" + STYLE + """</head>
<body><div class="wrap">
<div class="header">
  <div><h1>Mein Konto (wer bin ich und was will ich?) 🤔</h1><div class="subtitle">Benutzername und Passwort ändern.</div></div>
  <div class="topnav"><a class="btn gray" href="/{% if scenario_id %}?id={{ scenario_id }}{% endif %}">Zurück</a><a class="btn red" href="/logout" onclick="return confirm('Tschüss! Denk dran — die Pension plant sich nicht von selbst! 😄')">Feierabend 🏖️</a></div>
</div>

{% if message %}<div class="card mb"><div class="card-title">{{ message }}</div></div>{% endif %}
{% if error %}<div class="card mb"><div class="card-title bad">{{ error }}</div></div>{% endif %}

<div class="card">
<form method="post">
  <div class="grid">
    <div class="field">
      <label>Benutzername</label>
      <input name="username" value="{{ username }}">
    </div>
    <div class="field">
      <label>Neues Passwort leer lassen, wenn unverändert</label>
      <input name="password" type="password" id="pw-input" oninput="checkPw(this.value)">
      <div id="pw-strength" style="margin-top:6px;height:4px;border-radius:99px;background:#e2e8f0;overflow:hidden"><div id="pw-bar" style="height:100%;width:0%;transition:.3s;border-radius:99px"></div></div>
      <div id="pw-label" style="font-size:11px;color:#64748b;margin-top:4px"></div>
    </div>
    <div style="background:#f1f5f9;border-radius:10px;padding:12px;margin-bottom:16px;font-size:12px">
      <b style="color:#e5e7eb;display:block;margin-bottom:6px">Anforderungen:</b>
      <div id="req-len" style="color:#ef4444">✗ Mindestens 10 Zeichen</div>
      <div id="req-upper" style="color:#ef4444">✗ Mindestens ein Grossbuchstabe</div>
      <div id="req-num" style="color:#ef4444">✗ Mindestens eine Zahl</div>
      <div id="req-special" style="color:#ef4444">✗ Mindestens ein Sonderzeichen (!@#$%...)</div>
    </div>
  </div>
  <button type="submit" class="mt">Speichern</button>
</form>
</div>
</div><div class="footer-version">Version 3.0 · Weil die AHV alleine nicht reicht · Stand {{ now }}</div>
""" + SHARED_JS + """
<script>
function checkPw(val) {
  var bar = document.getElementById('pw-bar');
  var label = document.getElementById('pw-label');
  if (!bar) return;
  var score = 0;
  if (val.length >= 10) score++;
  if (val.length >= 14) score++;
  if (/[A-Z]/.test(val)) score++;
  if (/[0-9]/.test(val)) score++;
  if (/[^A-Za-z0-9]/.test(val)) score++;
  var colors = ['#ef4444','#f97316','#eab308','#22c55e','#10b981'];
  var labels = ['Sehr schwach','Schwach','Mittel','Stark','Sehr stark'];
  bar.style.width = (score * 20) + '%';
  bar.style.background = colors[Math.max(0,score-1)];
  label.textContent = val.length > 0 ? (labels[score-1] || 'Sehr stark') : '';
  label.style.color = colors[Math.max(0,score-1)];
  // Anforderungen farbig
  function setReq(id, ok) {
    var el = document.getElementById(id);
    if (!el) return;
    el.style.color = ok ? '#22c55e' : '#ef4444';
    el.textContent = (ok ? '✓' : '✗') + el.textContent.substring(1);
  }
  setReq('req-len', val.length >= 10);
  setReq('req-upper', /[A-Z]/.test(val));
  setReq('req-num', /[0-9]/.test(val));
  setReq('req-special', /[^A-Za-z0-9]/.test(val));
}
</script>

</body></html>
"""

@app.route("/account", methods=["GET", "POST"])
def account():
    if not require_login():
        return redirect(url_for("login"))

    message = None
    error = None
    conn = db()
    user = conn.execute(
        "SELECT id, username FROM users WHERE id=?",
        (current_user_id(),)
    ).fetchone()


    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if not username:
            error = "Benutzername darf nicht leer sein."
        elif password and validate_password_strength(password):
            error = validate_password_strength(password)
        else:
            try:
                if password:
                    conn.execute(
                        "UPDATE users SET username=?, password_hash=? WHERE id=?",
                        (username, generate_password_hash(password), current_user_id())
                    )
                else:
                    conn.execute(
                        "UPDATE users SET username=? WHERE id=?",
                        (username, current_user_id())
                    )

                conn.commit()
                session["username"] = username
                message = "Konto aktualisiert."
                user = conn.execute(
                    "SELECT id, username FROM users WHERE id=?",
                    (current_user_id(),)
                ).fetchone()
            except sqlite3.IntegrityError:
                error = "Dieser Benutzername existiert bereits."

    conn.close()
    return render_template_string(
        ACCOUNT_HTML,
        username=user["username"] if user else "",
        message=message,
        error=error,
        scenario_id=request.args.get("id")
    )

@app.route("/users", methods=["GET", "POST"])
def users():
    if not require_login():
        return redirect(url_for("login"))
    if not is_admin():
        return redirect(url_for("home"))
    scenario_id = request.args.get("id")

    delete_user_id = request.args.get("delete")
    if delete_user_id:
        uid = int(delete_user_id)
        if uid != 1:
            conn = db()
            conn.execute("DELETE FROM scenarios WHERE user_id=?", (uid,))
            conn.execute("DELETE FROM users WHERE id=?", (uid,))
            conn.commit()
            conn.close()
        return redirect(url_for("users"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if username and password and not validate_password_strength(password):
            conn = db()
            try:
                conn.execute(
                    "INSERT INTO users (username, password_hash, must_change_password) VALUES (?, ?, 1)",
                    (username, generate_password_hash(password))
                )
                conn.commit()
            except sqlite3.IntegrityError:
                pass
            conn.close()

        return redirect(url_for("users"))

    conn = db()
    all_users = conn.execute("SELECT id, username, last_seen FROM users ORDER BY id").fetchall()
    conn.close()
    return render_template_string(USERS_HTML, users=all_users, scenario_id=scenario_id)

@app.route("/", methods=["GET", "POST"])
def home():
    if not require_login():
        return redirect(url_for("login"))

    scenarios = get_scenarios()
    result = None
    data = DEFAULTS.copy()
    birth_tmp = parse_date(data["birth_date"], DEFAULTS["birth_date"])
    data["pension_date"] = ordinary_pension_date(birth_tmp).isoformat()
    data["id"] = None

    sid = request.args.get("id")
    new_scenario = request.args.get("new")
    if not sid and not new_scenario:
        # Letztes Szenario automatisch laden
        last = next(iter(get_scenarios()), None)
        if last:
            sid = str(last["id"])
    if sid:
        row = get_scenario(sid)
        if row:
            data = normalize_row(row)
            result = calculate(data)

    if request.method == "POST":
        data = form_data()
        action = request.form.get("action")

        if action == "save":
            saved_id = save_scenario(data)
            return redirect(url_for("home", id=saved_id, saved=1))

        result = calculate(data)

    # Effektiven Steuersatz je Auszahlungsjahr aus tax_json in Säule 3a (1..5) übernehmen
    try:
        _tj = _estv_json.loads(data.get("tax_json") or "{}")
        _by_year = {
            int(r["year"]): round(float(r["rate"]), 2)
            for r in (_tj.get("tax_result", {}).get("by_year") or [])
            if "year" in r and "rate" in r
        }
        _items = _tj.get("items") or {}
        _p_year = int(str(data.get("pension_date") or "2044")[:4])
        for _i in range(1, 6):
            _yr = None
            _it = _items.get(f"3a_{_i}") or _items.get(f"p3a_{_i}") or _items.get(f"pillar3a_{_i}")
            if isinstance(_it, dict) and _it.get("year"):
                _yr = int(_it["year"])
            else:
                _yr = _p_year - (6 - _i)
            if _yr in _by_year:
                data[f"pillar3a_payout_tax_rate_{_i}"] = _by_year[_yr]
        # PK & Kader-PK ebenfalls aus by_year übernehmen
        for _pk_field, _keys in [
            ("pk_payout_tax_rate", ("pk", "pk1", "pk_capital")),
            ("pk2_payout_tax_rate", ("pk2", "pk2_capital", "kader")),
        ]:
            _yr = _p_year
            for _k in _keys:
                _it = _items.get(_k)
                if isinstance(_it, dict) and _it.get("year"):
                    _yr = int(_it["year"])
                    break
            if _yr in _by_year:
                data[_pk_field] = _by_year[_yr]
    except Exception:
        pass

    return render_template("index.html",
        data=data,
        result=result,
        scenarios=scenarios,
        username=session.get("username"),
        input_value=input_value,
        percent_value=percent_value,
        percent2_value=percent2_value,
        format_date_ch=format_date_ch,
        is_admin=is_admin()
    )





@app.route("/duplicate/<int:sid>", methods=["POST"])
def duplicate(sid):
    if not require_login():
        return redirect(url_for("login"))
    row = get_scenario(sid)
    if not row:
        return redirect(url_for("home"))
    data = normalize_row(row)
    data["name"] = data["name"] + " (Kopie)"
    data["id"] = None
    new_id = save_scenario(data)
    return redirect(url_for("home", id=new_id))


@app.route("/rename/<int:sid>", methods=["POST"])
def rename(sid):
    if not require_login():
        return redirect(url_for("login"))
    name = request.form.get("name", "").strip()
    if name:
        conn = db()
        conn.execute(
            "UPDATE scenarios SET name=? WHERE id=? AND user_id=?",
            (name, sid, current_user_id())
        )
        conn.commit()
        conn.close()
    return redirect(url_for("home", id=sid))


@app.route("/delete/<int:sid>", methods=["POST"])
def delete(sid):
    if not require_login():
        return redirect(url_for("login"))

    conn = db()
    conn.execute("DELETE FROM scenarios WHERE id=? AND user_id=?", (sid, current_user_id()))
    conn.commit()
    conn.close()
    return redirect(url_for("home"))

@app.route('/favicon.png')
def favicon_png():
    return send_from_directory('/opt/pension-app', 'favicon.png', mimetype='image/png')

# __main__ Block ans Dateiende verschoben


# --- ESTV Kapitalbezugssteuer (/kapitalsteuer) ---
import urllib.request as _urllib_req
import json as _estv_json

ESTV_BASE_URL = "https://swisstaxcalculator.estv.admin.ch/delegate/ost-integration/v1/lg-proxy/operation/c3b67379_ESTV"

def _estv_post(endpoint, payload, timeout=10):
    url = f"{ESTV_BASE_URL}/{endpoint}"
    body = _estv_json.dumps(payload).encode("utf-8")
    req = _urllib_req.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Mozilla/5.0 (compatible; PensionTool/2027.1)",
        },
        method="POST",
    )
    with _urllib_req.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    parsed = _estv_json.loads(raw)
    return parsed.get("response")

def estv_search_location(query, tax_year=2027):
    q = str(query or "").strip()
    if not q:
        return None, "Bitte Gemeinde oder PLZ eingeben."
    try:
        resp = _estv_post("API_searchLocation", {"Search": q, "Language": 1, "TaxYear": int(tax_year)})
    except Exception as e:
        return None, f"ESTV-Ortssuche nicht erreichbar: {e}"
    if not resp or not isinstance(resp, list):
        return None, f"Keine Gemeinde gefunden fuer '{q}'."
    loc = resp[0]
    return {
        "id": loc.get("TaxLocationID"),
        "zip": loc.get("ZipCode", ""),
        "city": loc.get("City", ""),
        "canton": loc.get("Canton", ""),
    }, None

def estv_calc_capital_tax(tax_location_id, capital_amount, tax_year=2027, relationship=1, confession1=5, age=65):
    payload = {
        "TaxYear": int(tax_year),
        "TaxGroupID": int(tax_location_id),
        "Relationship": int(relationship),
        "Confession1": int(confession1),
        "Confession2": int(confession1) if int(relationship) == 2 else 0,
        "NumberOfChildren": 0,
        "Gender": 1,
        "AgeAtPayment": int(age),
        "Capital": int(round(float(capital_amount))),
    }
    try:
        resp = _estv_post("API_calculateManyCapitalTaxes", payload)
    except Exception as e:
        return None, f"ESTV-Berechnung fehlgeschlagen: {e}"
    if isinstance(resp, list) and resp:
        resp = resp[0]
    if not resp or not isinstance(resp, dict):
        return None, "Unerwartete Antwort von der ESTV-API."
    fed = float(resp.get("TaxFed", 0) or resp.get("IncomeSimpleTaxFed", 0) or 0)
    canton = float(resp.get("TaxCanton", 0) or 0)
    city = float(resp.get("TaxCity", 0) or 0)
    church = float(resp.get("TaxChurch", 0) or 0)
    total = float(resp.get("TaxTotal", 0) or (fed + canton + city + church))
    return {
        "fed": fed,
        "canton": canton,
        "city": city,
        "church": church,
        "total": total,
        "raw": resp,
    }, None



def sync_estv_rates_to_scenario(scenario_id, tax_payload):
    """Schreibt die berechneten ESTV-Jahressätze sofort in die Szenario-Spalten."""
    if not scenario_id or not isinstance(tax_payload, dict):
        return
    try:
        by_year = {
            int(r["year"]): round(float(r["rate"]), 2)
            for r in (tax_payload.get("tax_result", {}).get("by_year") or [])
            if "year" in r and "rate" in r
        }
        if not by_year:
            return
        items = tax_payload.get("items") or {}
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        row = conn.execute("SELECT pension_date FROM scenarios WHERE id=? AND user_id=?", (scenario_id, current_user_id())).fetchone()
        if not row:
            conn.close()
            return
        p_year = int(str(row["pension_date"] or "2044")[:4])
        updates = {}
        for i in range(1, 6):
            it = items.get(f"3a_{i}") or items.get(f"p3a_{i}") or items.get(f"pillar3a_{i}")
            yr = int(it["year"]) if isinstance(it, dict) and it.get("year") else (p_year - (6 - i))
            if yr in by_year:
                updates[f"pillar3a_payout_tax_rate_{i}"] = by_year[yr]
        for pk_field, keys in [
            ("pk_payout_tax_rate", ("pk", "pk1", "pk_capital")),
            ("pk2_payout_tax_rate", ("pk2", "pk2_capital", "kader")),
        ]:
            yr = p_year
            for k in keys:
                it = items.get(k)
                if isinstance(it, dict) and it.get("year"):
                    yr = int(it["year"])
                    break
            if yr in by_year:
                updates[pk_field] = by_year[yr]
        if updates:
            set_clause = ", ".join(f"{k}=?" for k in updates.keys())
            conn.execute(
                f"UPDATE scenarios SET {set_clause} WHERE id=? AND user_id=?",
                (*updates.values(), scenario_id, current_user_id()),
            )
            conn.commit()
        conn.close()
    except Exception:
        pass

def save_tax_to_scenario(scenario_id, payload):
    if not scenario_id:
        return
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "UPDATE scenarios SET tax_json=? WHERE id=? AND user_id=?",
        (_estv_json.dumps(payload, ensure_ascii=False), scenario_id, current_user_id()),
    )
    conn.commit()
    sync_estv_rates_to_scenario(scenario_id, payload)
    conn.close()

def load_tax_from_scenario(scenario_id):
    if not scenario_id:
        return {}
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT tax_json FROM scenarios WHERE id=?", (scenario_id,)).fetchone()
    conn.close()
    if not row or "tax_json" not in row.keys():
        return {}
    try:
        return _estv_json.loads(row["tax_json"] or "{}")
    except Exception:
        return {}

@app.route("/kapitalsteuer", methods=["GET", "POST"])
def kapitalsteuer_page():
    if not require_login():
        return redirect(url_for("login"))
    scenario_id = request.args.get("id") or request.form.get("scenario_id")
    scenario = get_scenario(scenario_id) if scenario_id else None
    if not scenario:
        scenarios = get_scenarios()
        if scenarios:
            scenario = get_scenario(scenarios[0]["id"])
            scenario_id = scenario["id"] if scenario else None

    data = dict(DEFAULTS)
    if scenario:
        for k in data.keys():
            if k in scenario.keys() and scenario[k] is not None:
                data[k] = scenario[k]

    birth = parse_date(data["birth_date"], DEFAULTS["birth_date"])
    pension = ordinary_pension_date(birth)
    p_year = pension.year
    p_age = int(round(years_between(birth, pension)))

    calc_res = calculate(data)
    p3a_map = {r["name"]: r for r in calc_res.get("pillar3a_rows", [])}
    default_items = [
        {"key": "pk", "label": "Pensionskasse (Säule 2)", "year": p_year, "amount": float(data.get("pk_capital", 0) or 0), "checked": float(data.get("pk_capital", 0) or 0) > 0},
        {"key": "pk2", "label": "Kader-Pensionskasse", "year": p_year, "amount": float(data.get("pk2_capital", 0) or 0), "checked": float(data.get("pk2_capital", 0) or 0) > 0},
        {"key": "3a_1", "label": "Säule 3a Konto 1", "year": p_year - 5, "amount": float(p3a_map.get("Säule 3a Konto 1", {}).get("gross_raw", data.get("pillar3a_1", 0) or 0)), "checked": float(p3a_map.get("Säule 3a Konto 1", {}).get("gross_raw", data.get("pillar3a_1", 0) or 0)) > 0},
        {"key": "3a_2", "label": "Säule 3a Konto 2", "year": p_year - 4, "amount": float(p3a_map.get("Säule 3a Konto 2", {}).get("gross_raw", data.get("pillar3a_2", 0) or 0)), "checked": float(p3a_map.get("Säule 3a Konto 2", {}).get("gross_raw", data.get("pillar3a_2", 0) or 0)) > 0},
        {"key": "3a_3", "label": "Säule 3a Konto 3", "year": p_year - 3, "amount": float(p3a_map.get("Säule 3a Konto 3", {}).get("gross_raw", data.get("pillar3a_3", 0) or 0)), "checked": float(p3a_map.get("Säule 3a Konto 3", {}).get("gross_raw", data.get("pillar3a_3", 0) or 0)) > 0},
        {"key": "3a_4", "label": "Säule 3a Konto 4", "year": p_year - 2, "amount": float(p3a_map.get("Säule 3a Konto 4", {}).get("gross_raw", data.get("pillar3a_4", 0) or 0)), "checked": float(p3a_map.get("Säule 3a Konto 4", {}).get("gross_raw", data.get("pillar3a_4", 0) or 0)) > 0},
        {"key": "3a_5", "label": "Säule 3a Konto 5", "year": p_year - 1, "amount": float(p3a_map.get("Säule 3a Konto 5", {}).get("gross_raw", data.get("pillar3a_5", 0) or 0)), "checked": float(p3a_map.get("Säule 3a Konto 5", {}).get("gross_raw", data.get("pillar3a_5", 0) or 0)) > 0},
    ]

    saved_tax = load_tax_from_scenario(scenario_id) if scenario_id else {}
    saved_form = saved_tax.get("form", {}) if isinstance(saved_tax, dict) else {}
    saved_items = saved_tax.get("items", {}) if isinstance(saved_tax, dict) else {}

    if request.method == "GET" and saved_items:
        for it in default_items:
            st = saved_items.get(it["key"])
            if isinstance(st, dict):
                if "year" in st:
                    it["year"] = st["year"]
                if "checked" in st:
                    it["checked"] = bool(st["checked"])

    form_state = {
        "gemeinde": request.form.get("gemeinde", "").strip() if request.method == "POST" else saved_form.get("gemeinde", ""),
        "tax_year": request.form.get("tax_year", saved_form.get("tax_year", "2027")),
        "relationship": request.form.get("relationship", saved_form.get("relationship", "1")),
        "confession1": request.form.get("confession1", saved_form.get("confession1", "5")),
        "age": request.form.get("age", saved_form.get("age", str(p_age))),
    }

    error = None
    location = saved_tax.get("location") if request.method == "GET" else None
    tax_result = saved_tax.get("tax_result") if request.method == "GET" else None

    if request.method == "POST":
        updated_items = []
        grouped = {}
        total_cap = 0.0
        for it in default_items:
            k = it["key"]
            checked = request.form.get(f"inc_{k}") == "1"
            try:
                yr = int(request.form.get(f"yr_{k}", it["year"]))
            except ValueError:
                yr = it["year"]
            amt = float(it["amount"] or 0)
            updated_items.append({"key": k, "label": it["label"], "year": yr, "amount": amt, "checked": checked})
            if checked and amt > 0:
                grouped[yr] = grouped.get(yr, 0.0) + amt
                total_cap += amt
        default_items = updated_items

        loc, loc_err = estv_search_location(form_state["gemeinde"], form_state["tax_year"])
        if loc_err:
            error = loc_err
        elif not grouped:
            error = "Bitte mindestens eine Säule mit einem Betrag > 0 auswählen."
        else:
            location = loc
            sum_fed = sum_canton = sum_city = sum_church = sum_total = 0.0
            by_year = []
            for yr in sorted(grouped.keys()):
                cap_yr = grouped[yr]
                res, calc_err = estv_calc_capital_tax(
                    loc["id"],
                    cap_yr,
                    tax_year=form_state["tax_year"],
                    relationship=form_state["relationship"],
                    confession1=form_state["confession1"],
                    age=form_state["age"],
                )
                if calc_err:
                    error = calc_err
                    break
                sum_fed += res["fed"]
                sum_canton += res["canton"]
                sum_city += res["city"]
                sum_church += res["church"]
                sum_total += res["total"]
                by_year.append({
                    "year": yr,
                    "amount": cap_yr,
                    "total": res["total"],
                    "rate": (res["total"] / cap_yr * 100.0) if cap_yr > 0 else 0.0,
                })
            if not error:
                tax_result = {
                    "fed": sum_fed,
                    "canton": sum_canton,
                    "city": sum_city,
                    "church": sum_church,
                    "total": sum_total,
                    "rate": (sum_total / total_cap * 100.0) if total_cap > 0 else 0.0,
                    "by_year": by_year,
                }

    if request.method == "POST" and not error and tax_result and scenario_id:
        save_tax_to_scenario(scenario_id, {
            "form": form_state,
            "location": location,
            "tax_result": tax_result,
            "items": {
                it["key"]: {"year": it["year"], "checked": it["checked"]}
                for it in default_items
            },
        })

    return render_template(
        "kapitalsteuer.html",
        scenario_id=scenario_id,
        form=form_state,
        items=default_items,
        location=location,
        tax_result=tax_result,
        error=error,
        chf=chf,
    )

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000)
