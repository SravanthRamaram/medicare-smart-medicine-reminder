
import os
import joblib

from datetime import date, datetime

from flask import (
    Flask, render_template, request, redirect,
    url_for, flash, jsonify
)

from flask_login import (
    LoginManager, login_user, login_required,
    logout_user, current_user
)

from werkzeug.security import generate_password_hash, check_password_hash

from models import db, User, Medicine, DoseLog


# Flask application
app = Flask(__name__)

# Application configuration
app.config["SECRET_KEY"] = os.environ.get(
    "SECRET_KEY", "change-this-development-secret"
)

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///medicine.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

db.init_app(app)


# Login configuration
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"


# Create database tables
with app.app_context():
    db.create_all()


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# Get logged-in user's medicines
def get_user_medicines():
    return Medicine.query.filter_by(
        user_id=current_user.id
    ).all()


# Get medicine logs
def get_logs(medicine_ids):
    if not medicine_ids:
        return []

    return DoseLog.query.filter(
        DoseLog.medicine_id.in_(medicine_ids)
    ).all()


# Calculate adherence statistics
def get_adherence_stats():

    medicines = get_user_medicines()
    ids = [m.id for m in medicines]
    logs = get_logs(ids)

    taken = sum(x.status == "taken" for x in logs)
    missed = sum(x.status == "missed" for x in logs)
    total = taken + missed

    adherence = round(
        (taken / total) * 100, 1
    ) if total else 0

    return {
        "taken": taken,
        "missed": missed,
        "total": total,
        "adherence": adherence
    }


# Machine Learning risk prediction
def predict_risk(medicine):

    model_path = os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        "model.pkl"
    )

    if not os.path.exists(model_path):
        return None

    model = joblib.load(model_path)

    ids = [m.id for m in get_user_medicines()]
    logs = get_logs(ids)

    taken = sum(x.status == "taken" for x in logs)
    missed = sum(x.status == "missed" for x in logs)
    total = taken + missed

    adherence = taken / total if total else 0.5

    try:
        hour = int(
            medicine.times.split(",")[0].split(":")[0]
        )
    except (ValueError, IndexError):
        hour = 12

    features = [[
        missed,
        taken,
        adherence,
        hour,
        date.today().weekday()
    ]]

    probability = model.predict_proba(features)[0][1]

    return round(float(probability) * 100, 1)


# Home page
@app.route("/")
def home():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


# Registration
@app.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or len(password) < 8:
            flash(
                "Enter valid details. Password must be at least 8 characters."
            )
            return redirect(url_for("register"))

        if User.query.filter_by(email=email).first():
            flash("Email already registered.")
            return redirect(url_for("register"))

        user = User(
            name=name,
            email=email,
            password=generate_password_hash(password)
        )

        db.session.add(user)
        db.session.commit()

        flash("Registration successful. Please log in.")

        return redirect(url_for("login"))

    return render_template("register.html")


# Login
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.")

    return render_template("login.html")


# Logout
@app.route("/logout")
@login_required
def logout():

    logout_user()

    return redirect(url_for("login"))


# Dashboard
@app.route("/dashboard")
@login_required
def dashboard():

    medicines = get_user_medicines()
    stats = get_adherence_stats()

    today = date.today()

    active = [
        m for m in medicines
        if m.start_date <= today <= m.end_date
    ]

    today_items = []

    for medicine in active:

        for time in medicine.times.split(","):

            log = DoseLog.query.filter_by(
                medicine_id=medicine.id,
                scheduled_date=today,
                scheduled_time=time
            ).first()

            today_items.append({
                "medicine": medicine,
                "time": time,
                "status": log.status if log else "pending"
            })

    today_items.sort(key=lambda x: x["time"])

    return render_template(
        "dashboard.html",
        medicines=medicines,
        today_items=today_items,
        stats=stats
    )


# Add medicine
@app.route("/add_medicine", methods=["GET", "POST"])
@login_required
def add_medicine():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        dosage = request.form.get("dosage", "").strip()
        times_raw = request.form.get("times", "")
        start_raw = request.form.get("start_date", "")
        end_raw = request.form.get("end_date", "")

        try:

            times = sorted(set(
                datetime.strptime(
                    t.strip(), "%H:%M"
                ).strftime("%H:%M")
                for t in times_raw.split(",")
                if t.strip()
            ))

            start = date.fromisoformat(start_raw)
            end = date.fromisoformat(end_raw)

            if not name or not dosage or not times or end < start:
                raise ValueError()

        except ValueError:

            flash("Please enter valid medicine details and schedule.")

            return redirect(url_for("add_medicine"))

        medicine = Medicine(
            user_id=current_user.id,
            name=name,
            dosage=dosage,
            times=",".join(times),
            start_date=start,
            end_date=end
        )

        db.session.add(medicine)
        db.session.commit()

        flash("Medicine added successfully!")

        return redirect(url_for("dashboard"))

    return render_template("add_medicine.html")


# Delete medicine
@app.route("/delete_medicine/<int:medicine_id>", methods=["POST"])
@login_required
def delete_medicine(medicine_id):

    medicine = Medicine.query.filter_by(
        id=medicine_id,
        user_id=current_user.id
    ).first_or_404()

    db.session.delete(medicine)
    db.session.commit()

    flash("Medicine deleted.")

    return redirect(url_for("dashboard"))


# Get due medicines for reminders
@app.route("/api/due")
@login_required
def due_medicines():

    today = date.today()
    current_time = datetime.now().strftime("%H:%M")

    medicines = Medicine.query.filter(
        Medicine.user_id == current_user.id,
        Medicine.start_date <= today,
        Medicine.end_date >= today
    ).all()

    due_list = []

    for medicine in medicines:

        times = [
            t.strip()
            for t in medicine.times.split(",")
            if t.strip()
        ]

        for medicine_time in times:

            try:
                datetime.strptime(medicine_time, "%H:%M")
            except ValueError:
                continue

            # Ignore future doses
            if medicine_time > current_time:
                continue

            # Check whether dose is already taken or missed
            log = DoseLog.query.filter_by(
                medicine_id=medicine.id,
                scheduled_date=today,
                scheduled_time=medicine_time
            ).first()

            if log is not None:
                continue

            due_list.append({
                "id": medicine.id,
                "name": medicine.name,
                "dosage": medicine.dosage,
                "time": medicine_time
            })

    return jsonify(due_list)


# Mark dose as taken or missed
@app.route("/api/mark", methods=["POST"])
@login_required
def mark_dose():

    data = request.get_json(silent=True) or {}

    try:

        medicine_id = int(data.get("medicine_id"))

        time = datetime.strptime(
            data.get("time", "").strip(),
            "%H:%M"
        ).strftime("%H:%M")

        status = data.get("status")

        if status not in ["taken", "missed"]:

            return jsonify({
                "success": False,
                "error": "Invalid status"
            }), 400

    except (ValueError, TypeError, AttributeError):

        return jsonify({
            "success": False,
            "error": "Invalid medicine ID or time"
        }), 400

    # Check medicine belongs to logged-in user
    medicine = Medicine.query.filter_by(
        id=medicine_id,
        user_id=current_user.id
    ).first()

    if not medicine:

        return jsonify({
            "success": False,
            "error": "Medicine not found"
        }), 404

    # Validate medicine time
    medicine_times = [
        t.strip() for t in medicine.times.split(",")
    ]

    if time not in medicine_times:

        return jsonify({
            "success": False,
            "error": "Invalid scheduled time"
        }), 400

    try:

        log = DoseLog.query.filter_by(
            medicine_id=medicine.id,
            scheduled_date=date.today(),
            scheduled_time=time
        ).first()

        if log is None:

            log = DoseLog(
                medicine_id=medicine.id,
                scheduled_date=date.today(),
                scheduled_time=time,
                status=status
            )

            db.session.add(log)

        else:

            log.status = status
            log.updated_at = datetime.utcnow()

        db.session.commit()

        return jsonify({
            "success": True,
            "status": status,
            "message": "Dose updated successfully"
        })

    except Exception as error:

        db.session.rollback()

        print("Dose update error:", error)

        return jsonify({
            "success": False,
            "error": "Unable to update dose"
        }), 500


# Medicine history
@app.route("/history")
@login_required
def history():

    ids = [m.id for m in get_user_medicines()]

    logs = DoseLog.query.filter(
        DoseLog.medicine_id.in_(ids)
    ).order_by(
        DoseLog.scheduled_date.desc()
    ).all() if ids else []

    return render_template(
        "history.html",
        logs=logs
    )


# AI Insights
@app.route("/insights")
@login_required
def insights():

    stats = get_adherence_stats()
    medicines = get_user_medicines()

    predictions = []

    for medicine in medicines:

        risk = predict_risk(medicine)

        predictions.append({
            "name": medicine.name,
            "risk": risk
        })

    return render_template(
        "insights.html",
        stats=stats,
        predictions=predictions
    )


# Run locally
if __name__ == "__main__":
    app.run(debug=False)
