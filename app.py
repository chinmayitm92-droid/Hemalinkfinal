"""HemaLink AI - Flask + SQLite backend. Run: python app.py"""
import math, os, secrets, sqlite3
from datetime import date, timedelta
from functools import wraps
from flask import Flask, g, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

GROUPS = ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"]
AREAS = {
    "Bengaluru": {"Electronic City": (12.845, 77.66), "Whitefield": (12.97, 77.75), "HSR Layout": (12.912, 77.645),
                  "Koramangala": (12.935, 77.624), "Indiranagar": (12.978, 77.64), "Jayanagar": (12.925, 77.584)},
    "Delhi": {"Saket": (28.524, 77.206), "Dwarka": (28.592, 77.046), "Rohini": (28.738, 77.117)},
    "Mumbai": {"Andheri": (19.12, 72.847), "Dadar": (19.018, 72.843), "Powai": (19.118, 72.906)},
}
GAP_DAYS = 90  # screening rule for this prototype only

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, password TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS donors(id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE NOT NULL REFERENCES users(id), blood_group TEXT NOT NULL,
  city TEXT NOT NULL, area TEXT NOT NULL, phone TEXT NOT NULL, last_donation TEXT, available INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS requests(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), patient_group TEXT NOT NULL,
  city TEXT NOT NULL, area TEXT NOT NULL, hospital TEXT NOT NULL, units INTEGER NOT NULL, phone TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'active', created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS matches(id INTEGER PRIMARY KEY, request_id INTEGER NOT NULL REFERENCES requests(id),
  donor_id INTEGER NOT NULL REFERENCES donors(id), response TEXT NOT NULL DEFAULT 'pending', UNIQUE(request_id, donor_id));
CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), message TEXT NOT NULL,
  is_read INTEGER NOT NULL DEFAULT 0, created TEXT DEFAULT CURRENT_TIMESTAMP);
"""


class ApiError(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status


def can_donate(donor, patient):
    """Red cell ABO/Rh screening rule. Not a substitute for lab cross-matching."""
    abo = lambda x: set(x[:-1].replace("O", ""))
    return abo(donor) <= abo(patient) and (donor.endswith("-") or patient.endswith("+"))


def interval_ok(last):
    return not last or date.today() - date.fromisoformat(last) >= timedelta(days=GAP_DAYS)


def rank(rows, group, city, area):
    """Transparent rule-based score (not a trained model)."""
    here, out = AREAS[city][area], []
    for r in rows:
        if r["city"] != city or not r["available"] or not can_donate(r["blood_group"], group) or not interval_ok(r["last_donation"]):
            continue
        p = AREAS[city][r["area"]]
        km = math.hypot((here[0] - p[0]) * 111, (here[1] - p[1]) * 108)
        exact = r["blood_group"] == group
        out.append({"donor_id": r["id"], "blood_group": r["blood_group"], "area": r["area"], "city": city,
                    "distance_km": round(km, 1), "exact": exact, "score": round((50 if exact else 30) + max(0, 50 - km * 2))})
    return sorted(out, key=lambda d: (-d["score"], d["distance_km"]))


def create_app(db_path=None):
    app = Flask(__name__)
    base = os.path.dirname(os.path.abspath(__file__))
    db_path = db_path or os.path.join(base, "hemalink.db")
    app.config.update(SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=20_000)
    with sqlite3.connect(db_path) as con:
        con.executescript(SCHEMA)

    def db():
        if "db" not in g:
            g.db = sqlite3.connect(db_path)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys=ON")
        return g.db

    @app.teardown_appcontext
    def close(_):
        if "db" in g:
            g.db.close()

    def ok(data=None, status=200):
        return jsonify(success=True, data=data), status

    @app.errorhandler(ApiError)
    def api_error(e):
        return jsonify(success=False, error=e.message), e.status

    @app.before_request
    def json_only():
        # Requiring a JSON content type blocks cross-site form posts.
        if request.method == "POST" and not request.is_json:
            raise ApiError("Send JSON", 415)

    def body():
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            raise ApiError("Invalid JSON")
        return data

    def text(d, key, maximum=60):
        value = str(d.get(key) or "").strip()
        if not value or len(value) > maximum:
            raise ApiError(f"{key.replace('_', ' ').capitalize()} is required (max {maximum} characters)")
        return value

    def place(d):
        city, area = d.get("city"), d.get("area")
        if city not in AREAS or area not in AREAS[city]:
            raise ApiError("Choose a valid city and area")
        return city, area

    def group(d, key="blood_group"):
        if d.get(key) not in GROUPS:
            raise ApiError("Choose a valid blood group")
        return d[key]

    def phone(d):
        p = text(d, "phone", 16)
        if not (p.lstrip("+").isdigit() and 10 <= len(p.lstrip("+")) <= 15):
            raise ApiError("Enter a valid phone number (10 to 15 digits)")
        return p

    def login_required(f):
        @wraps(f)
        def wrapper(*a, **k):
            if not db().execute("SELECT 1 FROM users WHERE id=?", (session.get("uid"),)).fetchone():
                raise ApiError("Please log in first", 401)
            return f(*a, **k)
        return wrapper

    def notify(user_id, message):
        db().execute("INSERT INTO notifications(user_id,message) VALUES(?,?)", (user_id, message))

    @app.get("/")
    def home():
        return render_template("index.html")

    @app.get("/api/options")
    def options():
        return ok({"groups": GROUPS, "areas": {c: list(a) for c, a in AREAS.items()}})

    @app.post("/api/auth/signup")
    def signup():
        d = body()
        name, email, pw = text(d, "name"), text(d, "email", 120).lower(), str(d.get("password") or "")
        if "@" not in email:
            raise ApiError("Enter a valid email")
        if not 8 <= len(pw) <= 128:
            raise ApiError("Password must be 8 to 128 characters")
        try:
            cur = db().execute("INSERT INTO users(name,email,password) VALUES(?,?,?)", (name, email, generate_password_hash(pw)))
        except sqlite3.IntegrityError:
            raise ApiError("That email is already registered", 409)
        db().commit()
        session.clear()
        session["uid"] = cur.lastrowid
        return ok({"name": name}, 201)

    @app.post("/api/auth/login")
    def login():
        d = body()
        u = db().execute("SELECT * FROM users WHERE email=?", (str(d.get("email") or "").strip().lower(),)).fetchone()
        if not u or not check_password_hash(u["password"], str(d.get("password") or "")):
            raise ApiError("Wrong email or password", 401)
        session.clear()
        session["uid"] = u["id"]
        return ok({"name": u["name"]})

    @app.post("/api/auth/logout")
    def logout():
        session.clear()
        return ok()

    @app.get("/api/auth/me")
    def me():
        u = db().execute("SELECT name,email FROM users WHERE id=?", (session.get("uid"),)).fetchone()
        return ok(dict(u) if u else None)

    @app.post("/api/donors")
    @login_required
    def save_donor():
        d = body()
        city, area = place(d)
        last = d.get("last_donation") or None
        if last:
            try:
                if date.fromisoformat(str(last)) > date.today():
                    raise ValueError
            except ValueError:
                raise ApiError("Last donation must be a past date")
        if d.get("consent") is not True:
            raise ApiError("Consent is required")
        db().execute("""INSERT INTO donors(user_id,blood_group,city,area,phone,last_donation,available) VALUES(?,?,?,?,?,?,?)
          ON CONFLICT(user_id) DO UPDATE SET blood_group=excluded.blood_group,city=excluded.city,area=excluded.area,
          phone=excluded.phone,last_donation=excluded.last_donation,available=excluded.available""",
                     (session["uid"], group(d), city, area, phone(d), last, int(bool(d.get("available")))))
        db().commit()
        return ok(status=201)

    def all_donors(exclude=None):
        return db().execute("SELECT * FROM donors WHERE user_id IS NOT ?", (exclude,)).fetchall()

    @app.get("/api/donors/search")
    def search():
        a = request.args
        city, area = place(a)
        return ok(rank(all_donors(session.get("uid")), group(a), city, area))

    @app.post("/api/requests")
    @login_required
    def create_request():
        d = body()
        city, area = place(d)
        patient = group(d, "patient_group")
        try:
            units = int(d.get("units"))
        except (TypeError, ValueError):
            units = 0
        if not 1 <= units <= 10:
            raise ApiError("Units must be between 1 and 10")
        hospital, contact = text(d, "hospital", 100), phone(d)
        rid = db().execute("INSERT INTO requests(user_id,patient_group,city,area,hospital,units,phone) VALUES(?,?,?,?,?,?,?)",
                           (session["uid"], patient, city, area, hospital, units, contact)).lastrowid
        found = rank(all_donors(session["uid"]), patient, city, area)[:10]
        for m in found:
            db().execute("INSERT INTO matches(request_id,donor_id) VALUES(?,?)", (rid, m["donor_id"]))
            uid = db().execute("SELECT user_id FROM donors WHERE id=?", (m["donor_id"],)).fetchone()[0]
            notify(uid, f"{patient} blood needed at {hospital}, {area}. Open your dashboard to respond.")
        db().commit()
        return ok({"request_id": rid, "notified": len(found)}, 201)

    @app.post("/api/matches/<int:match_id>/respond")
    @login_required
    def respond(match_id):
        answer = body().get("response")
        if answer not in ("accepted", "declined"):
            raise ApiError("Response must be accepted or declined")
        m = db().execute("""SELECT m.response, r.user_id owner, r.hospital, r.status, u.name, d.phone FROM matches m
          JOIN donors d ON d.id=m.donor_id JOIN users u ON u.id=d.user_id JOIN requests r ON r.id=m.request_id
          WHERE m.id=? AND d.user_id=?""", (match_id, session["uid"])).fetchone()
        if not m:
            raise ApiError("Match not found", 404)
        if m["status"] != "active" or m["response"] != "pending":
            raise ApiError("This request can no longer be answered", 409)
        db().execute("UPDATE matches SET response=? WHERE id=?", (answer, match_id))
        if answer == "accepted":
            notify(m["owner"], f"{m['name']} can help at {m['hospital']}. Phone: {m['phone']}")
        db().commit()
        return ok()

    @app.post("/api/requests/<int:request_id>/close")
    @login_required
    def close_request(request_id):
        status = body().get("status")
        if status not in ("fulfilled", "cancelled"):
            raise ApiError("Status must be fulfilled or cancelled")
        if status == "fulfilled" and not db().execute(
                "SELECT 1 FROM matches WHERE request_id=? AND response='accepted'", (request_id,)).fetchone():
            raise ApiError("No donor has accepted yet. Cancel the request instead.", 409)
        cur = db().execute("UPDATE requests SET status=? WHERE id=? AND user_id=? AND status='active'",
                           (status, request_id, session["uid"]))
        if not cur.rowcount:
            raise ApiError("Active request not found", 404)
        db().commit()
        return ok()

    @app.get("/api/stats")
    def stats():
        one = lambda q: db().execute(q).fetchone()[0]
        return ok({"donors": one("SELECT COUNT(*) FROM donors"),
                   "active_requests": one("SELECT COUNT(*) FROM requests WHERE status='active'"),
                   "connections": one("SELECT COUNT(*) FROM matches WHERE response='accepted'"),
                   "fulfilled": one("SELECT COUNT(*) FROM requests WHERE status='fulfilled'")})

    @app.get("/api/dashboard")
    @login_required
    def dashboard():
        uid = session["uid"]
        q = lambda sql: [dict(r) for r in db().execute(sql, (uid,))]
        donor = q("SELECT blood_group,city,area,phone,last_donation,available FROM donors WHERE user_id=?")
        return ok({"donor": donor[0] if donor else None,
                   "requests": q("""SELECT r.id,patient_group,hospital,area,units,status,
                       (SELECT COUNT(*) FROM matches WHERE request_id=r.id AND response='accepted') accepted
                       FROM requests r WHERE user_id=? ORDER BY id DESC"""),
                   "matches": q("""SELECT m.id,m.response,r.patient_group,r.hospital,r.area,r.units,r.status FROM matches m
                       JOIN donors d ON d.id=m.donor_id JOIN requests r ON r.id=m.request_id WHERE d.user_id=? ORDER BY m.id DESC"""),
                   "notifications": q("SELECT message,is_read,created FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 20")})

    @app.post("/api/notifications/read")
    @login_required
    def read_notifications():
        db().execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (session["uid"],))
        db().commit()
        return ok()

    return app


if __name__ == "__main__":
    create_app().run(port=5000)
