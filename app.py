from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, g
from database import get_db, init_db
import os
import uuid

app = Flask(__name__)
app.secret_key = "medical_ledger_secret"
UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

with app.app_context():
    init_db()


# close db connection after every request automatically
@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


# ── helpers ───────────────────────────────────────────────────────────────────

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_uploaded_file(file):
    """Save file to uploads folder, return filename or None."""
    if file and file.filename and allowed_file(file.filename):
        ext = file.filename.rsplit(".", 1)[1].lower()
        filename = f"{uuid.uuid4().hex}.{ext}"
        file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
        return filename
    return None


# ── home ──────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    patients = get_db().execute("SELECT * FROM patients ORDER BY created_at DESC").fetchall()
    return render_template("index.html", patients=patients)


# ── patients ──────────────────────────────────────────────────────────────────

@app.route("/patient/add", methods=["GET", "POST"])
def add_patient():
    if request.method == "POST":
        db = get_db()
        db.execute(
            "INSERT INTO patients (name, dob, blood_group, allergies, patient_uid) VALUES (?, ?, ?, ?, ?)",
            (
                request.form["name"],
                request.form["dob"],
                request.form["blood_group"],
                request.form["allergies"],
                uuid.uuid4().hex[:16]   # 16-char unique ID
            )
        )
        db.commit()
        flash("Patient added!")
        return redirect(url_for("index"))
    return render_template("add_patient.html")


@app.route("/patient/<int:patient_id>")
def patient_detail(patient_id):
    db = get_db()
    patient      = db.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    records      = db.execute("SELECT * FROM records WHERE patient_id = ? ORDER BY date DESC", (patient_id,)).fetchall()
    prescriptions= db.execute("SELECT * FROM prescriptions WHERE patient_id = ? ORDER BY start_date DESC", (patient_id,)).fetchall()
    timeline     = db.execute("SELECT * FROM timeline WHERE patient_id = ? ORDER BY event_date DESC", (patient_id,)).fetchall()
    return render_template("patient_detail.html", patient=patient, records=records,
                           prescriptions=prescriptions, timeline=timeline)


# ── records ───────────────────────────────────────────────────────────────────

@app.route("/record/add/<int:patient_id>", methods=["GET", "POST"])
def add_record(patient_id):
    if request.method == "POST":
        uploaded = request.files.get("file")
        file_path = save_uploaded_file(uploaded)

        # if a file was attached but rejected, show error
        if uploaded and uploaded.filename and file_path is None:
            flash("Invalid file type. Only PDF, PNG, JPG allowed.")
            return redirect(request.url)

        db = get_db()
        db.execute(
            "INSERT INTO records (patient_id, title, file_path, record_type, date, notes) VALUES (?, ?, ?, ?, ?, ?)",
            (patient_id, request.form["title"], file_path,
             request.form["record_type"], request.form["date"], request.form["notes"])
        )
        db.commit()
        flash("Record uploaded!")
        return redirect(url_for("patient_detail", patient_id=patient_id))
    return render_template("add_record.html", patient_id=patient_id)


# ── prescriptions ─────────────────────────────────────────────────────────────

@app.route("/prescription/add/<int:patient_id>", methods=["GET", "POST"])
def add_prescription(patient_id):
    if request.method == "POST":
        db = get_db()
        db.execute(
            "INSERT INTO prescriptions (patient_id, medication, dosage, frequency, prescribed_by, start_date, end_date) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                patient_id,
                request.form["medication"],
                request.form["dosage"],
                request.form["frequency"],
                request.form["prescribed_by"],
                request.form["start_date"],
                request.form["end_date"]
            )
        )
        db.commit()
        flash("Prescription added!")
        return redirect(url_for("patient_detail", patient_id=patient_id))
    return render_template("add_prescription.html", patient_id=patient_id)


# ── timeline ──────────────────────────────────────────────────────────────────

@app.route("/timeline/add/<int:patient_id>", methods=["GET", "POST"])
def add_timeline(patient_id):
    if request.method == "POST":
        db = get_db()
        db.execute(
            "INSERT INTO timeline (patient_id, event, event_date, description, severity) VALUES (?, ?, ?, ?, ?)",
            (
                patient_id,
                request.form["event"],
                request.form["event_date"],
                request.form["description"],
                request.form["severity"]
            )
        )
        db.commit()
        flash("Timeline event added!")
        return redirect(url_for("patient_detail", patient_id=patient_id))
    return render_template("add_timeline.html", patient_id=patient_id)


# ── search ────────────────────────────────────────────────────────────────────

@app.route("/search")
def search():
    query = request.args.get("q", "")
    db = get_db()
    patients = db.execute(
        "SELECT * FROM patients WHERE name LIKE ? OR patient_uid LIKE ?",
        (f"%{query}%", f"%{query}%")
    ).fetchall()
    records = db.execute(
        "SELECT records.*, patients.name as patient_name "
        "FROM records JOIN patients ON records.patient_id = patients.id "
        "WHERE records.title LIKE ? OR records.notes LIKE ?",
        (f"%{query}%", f"%{query}%")
    ).fetchall()
    return render_template("search.html", query=query, patients=patients, records=records)


# ── file serving ──────────────────────────────────────────────────────────────

@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(os.path.abspath(app.config["UPLOAD_FOLDER"]), filename)


if __name__ == "__main__":
    app.run(debug=True)