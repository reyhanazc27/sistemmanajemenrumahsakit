import logging
import os
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from functools import wraps

from flask import Flask, abort, flash, g, redirect, render_template, request, session, url_for
from mysql.connector import Error as MySQLError

from database import (
    authenticate_user,
    cancel_patient_appointment,
    create_appointment,
    create_doctor,
    create_doctor_slot,
    create_patient,
    create_service,
    create_specialty,
    delete_doctor,
    delete_patient,
    get_all_appointments,
    get_available_slots,
    get_billings,
    get_doctor,
    get_doctor_appointments,
    get_doctor_for_user,
    get_doctor_slots,
    get_patient,
    get_patient_account,
    get_patient_appointments,
    get_patient_for_user,
    get_patients,
    get_service,
    get_specialty,
    get_stats,
    get_user_by_id,
    initialize_database,
    list_doctors,
    list_services,
    list_specialties,
    mark_billing_paid,
    set_doctor_active,
    set_service_active,
    update_patient,
    update_appointment_status,
    update_doctor,
    update_service,
    username_available,
)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY") or os.urandom(32)
app.config.update(
    TEMPLATES_AUTO_RELOAD=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

GENDERS = ("Laki-laki", "Perempuan")
BLOOD_TYPES = ("A", "B", "AB", "O", "Tidak diketahui")
STATUSES = ("Aktif", "Selesai")
PAYMENT_METHODS = ("Tunai", "Transfer", "Kartu")
APPOINTMENT_STATES = {
    "pending": "Menunggu konfirmasi",
    "confirmed": "Terkonfirmasi",
    "rejected": "Ditolak",
    "cancelled": "Dibatalkan",
    "completed": "Selesai",
}


@app.before_request
def load_user_and_check_csrf():
    g.current_user = None
    user_id = session.get("user_id")
    if user_id is not None:
        g.current_user = get_user_by_id(user_id)
        if g.current_user is None:
            session.clear()

    if request.method == "POST":
        submitted_token = request.form.get("csrf_token", "")
        session_token = session.get("_csrf_token", "")
        if not session_token or not submitted_token or not secrets_compare(submitted_token, session_token):
            abort(400)


def secrets_compare(left, right):
    import hmac

    return hmac.compare_digest(left, right)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.current_user is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.current_user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def patient_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.current_user["role"] != "patient":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


def doctor_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if g.current_user["role"] != "doctor":
            abort(403)
        return view(*args, **kwargs)

    return wrapped


@app.context_processor
def inject_template_helpers():
    def csrf_token():
        if "_csrf_token" not in session:
            import secrets

            session["_csrf_token"] = secrets.token_urlsafe(32)
        return session["_csrf_token"]

    return {"current_user": g.get("current_user"), "csrf_token": csrf_token}


@app.errorhandler(MySQLError)
def handle_database_error(error):
    app.logger.error("Database operation failed: %s", error)
    return render_template("database_error.html"), 503


@app.errorhandler(400)
def bad_request(_error):
    return render_template("error.html", title="Permintaan tidak valid", message="Formulir kedaluwarsa atau token keamanan tidak valid. Muat ulang halaman, lalu coba lagi."), 400


@app.errorhandler(403)
def forbidden(_error):
    return render_template("error.html", title="Akses ditolak", message="Akun Anda tidak memiliki izin untuk membuka halaman tersebut."), 403


def patient_form_values(form):
    return {
        "full_name": form.get("full_name", "").strip(),
        "gender": form.get("gender", ""),
        "birth_date": form.get("birth_date", ""),
        "phone": form.get("phone", "").strip(),
        "blood_type": form.get("blood_type", ""),
        "address": form.get("address", "").strip(),
        "status": form.get("status", "Aktif"),
    }


def validate_patient(values):
    errors = []
    if not values["full_name"]:
        errors.append("Nama pasien wajib diisi.")
    elif len(values["full_name"]) > 120:
        errors.append("Nama pasien maksimal 120 karakter.")

    if values["gender"] not in GENDERS:
        errors.append("Pilih jenis kelamin yang tersedia.")
    if values["blood_type"] not in BLOOD_TYPES:
        errors.append("Pilih golongan darah yang tersedia.")
    if values["status"] not in STATUSES:
        errors.append("Pilih status pasien yang tersedia.")
    if not values["phone"] or len(values["phone"]) > 30:
        errors.append("Nomor telepon wajib diisi dan maksimal 30 karakter.")
    if not values["address"] or len(values["address"]) > 500:
        errors.append("Alamat wajib diisi dan maksimal 500 karakter.")

    try:
        birth_date = date.fromisoformat(values["birth_date"])
        if birth_date > date.today():
            errors.append("Tanggal lahir tidak boleh di masa depan.")
    except ValueError:
        errors.append("Masukkan tanggal lahir yang valid.")

    return errors


def validate_patient_account(username, password, account, patient_id=None):
    errors = []
    username = username.strip()
    if not account and bool(username) != bool(password):
        errors.append("Isi username dan kata sandi untuk membuat akun pasien.")
    if username and not re.fullmatch(r"[A-Za-z0-9._-]{3,64}", username):
        errors.append("Username harus 3-64 karakter: huruf, angka, titik, garis bawah, atau tanda hubung.")
    if password and len(password) < 5:
        errors.append("Kata sandi akun pasien minimal 5 karakter.")
    if username and not username_available(username, patient_id):
        errors.append("Username tersebut sudah digunakan.")
    return errors, username


def validate_service_form(form):
    name = form.get("name", "").strip()
    description = form.get("description", "").strip()
    errors = []
    if not name or len(name) > 120:
        errors.append("Nama layanan wajib diisi dan maksimal 120 karakter.")
    if len(description) > 500:
        errors.append("Deskripsi layanan maksimal 500 karakter.")
    try:
        price = Decimal(form.get("price", "").strip())
        if not price.is_finite() or price <= 0 or price > Decimal("9999999999.99"):
            errors.append("Harga harus lebih dari 0 dan maksimal Rp 9.999.999.999,99.")
    except (InvalidOperation, ValueError):
        price = Decimal("0")
        errors.append("Masukkan harga layanan yang valid.")
    try:
        duration = int(form.get("duration_minutes", ""))
        if duration < 5 or duration > 480:
            errors.append("Durasi layanan harus antara 5 dan 480 menit.")
    except ValueError:
        duration = 0
        errors.append("Masukkan durasi layanan yang valid.")
    try:
        specialty_id = int(form.get("specialty_id", ""))
        if get_specialty(specialty_id) is None:
            errors.append("Pilih spesialisasi yang tersedia.")
    except ValueError:
        specialty_id = 0
        errors.append("Pilih spesialisasi layanan.")
    return errors, {
        "name": name,
        "description": description,
        "price": price,
        "duration_minutes": duration,
        "specialty_id": specialty_id,
    }


@app.get("/")
def index():
    if g.current_user is None:
        return redirect(url_for("login"))
    if g.current_user["role"] == "patient":
        return redirect(url_for("patient_portal"))
    if g.current_user["role"] == "doctor":
        return redirect(url_for("doctor_dashboard"))
    if g.current_user["role"] != "admin":
        abort(403)
    search = request.args.get("q", "").strip()
    patients = get_patients(search)
    stats = get_stats()
    return render_template("index.html", patients=patients, stats=stats, search=search)


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.current_user is not None:
        return redirect(url_for("index"))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = authenticate_user(username, password)
        if user is None:
            flash("Username atau kata sandi salah.", "error")
            return render_template("login.html", username=username), 401
        if user["role"] == "patient" and user["patient_id"] is None:
            flash("Akun pasien ini belum terhubung ke data pasien.", "error")
            return render_template("login.html", username=username), 401
        session.clear()
        session["user_id"] = user["id"]
        session["role"] = user["role"]
        return redirect(url_for("patient_portal" if user["role"] == "patient" else "index"))
    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.current_user is not None:
        return redirect(url_for("index"))
    values = patient_form_values(request.form) if request.method == "POST" else {
        "full_name": "",
        "gender": "",
        "birth_date": "",
        "phone": "",
        "blood_type": "",
        "address": "",
        "status": "Aktif",
    }
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    password_confirmation = request.form.get("password_confirmation", "")
    errors = []

    if request.method == "POST":
        values["status"] = "Aktif"
        errors = validate_patient(values)
        account_errors, username = validate_patient_account(username, password, account=None)
        errors.extend(account_errors)
        if password != password_confirmation:
            errors.append("Konfirmasi kata sandi tidak cocok.")
        if not errors:
            create_patient(values, username, password)
            flash("Pendaftaran berhasil. Silakan masuk dengan akun yang baru dibuat.", "success")
            return redirect(url_for("login"))

    return render_template(
        "register.html",
        values=values,
        username=username,
        errors=errors,
        genders=GENDERS,
        blood_types=BLOOD_TYPES,
    ), 400 if errors else 200


@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("Anda berhasil keluar.", "success")
    return redirect(url_for("login"))


@app.get("/portal")
@patient_required
def patient_portal():
    patient = get_patient_for_user(g.current_user["id"])
    if patient is None:
        abort(404)
    appointments = get_patient_appointments(patient["id"])
    return render_template(
        "patient_portal.html",
        patient=patient,
        appointments=appointments,
        appointment_states=APPOINTMENT_STATES,
    )


@app.route("/patients/new", methods=["GET", "POST"])
@admin_required
def new_patient():
    values = patient_form_values(request.form) if request.method == "POST" else {
        "full_name": "",
        "gender": "",
        "birth_date": "",
        "phone": "",
        "blood_type": "",
        "address": "",
        "status": "Aktif",
    }
    account_username = request.form.get("account_username", "").strip()
    account_password = request.form.get("account_password", "")
    errors = []

    if request.method == "POST":
        errors = validate_patient(values)
        account_errors, account_username = validate_patient_account(
            account_username, account_password, account=None
        )
        errors.extend(account_errors)
        if not errors:
            create_patient(values, account_username, account_password)
            flash(
                "Data pasien berhasil ditambahkan."
                + (" Akun portal dibuat; bagikan username dan kata sandi melalui saluran aman." if account_username else ""),
                "success",
            )
            return redirect(url_for("index"))

    return render_template(
        "patient_form.html",
        title="Tambah Pasien",
        values=values,
        errors=errors,
        genders=GENDERS,
        blood_types=BLOOD_TYPES,
        statuses=STATUSES,
        account_username=account_username,
        has_account=False,
    ), 400 if errors else 200


@app.route("/patients/<int:patient_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_patient(patient_id):
    patient = get_patient(patient_id)
    if patient is None:
        abort(404)
    account = get_patient_account(patient_id)
    values = patient_form_values(request.form) if request.method == "POST" else patient
    account_username = request.form.get(
        "account_username", account["username"] if account else ""
    ).strip()
    account_password = request.form.get("account_password", "")
    errors = []

    if request.method == "POST":
        errors = validate_patient(values)
        account_errors, account_username = validate_patient_account(
            account_username, account_password, account, patient_id
        )
        errors.extend(account_errors)
        if not errors:
            update_patient(patient_id, values, account_username, account_password)
            flash("Data pasien berhasil diperbarui.", "success")
            return redirect(url_for("index"))

    return render_template(
        "patient_form.html",
        title="Edit Pasien",
        values=values,
        errors=errors,
        genders=GENDERS,
        blood_types=BLOOD_TYPES,
        statuses=STATUSES,
        account_username=account_username,
        has_account=account is not None,
    ), 400 if errors else 200


@app.post("/patients/<int:patient_id>/delete")
@admin_required
def remove_patient(patient_id):
    if not delete_patient(patient_id):
        abort(404)
    flash("Data pasien berhasil dihapus.", "success")
    return redirect(url_for("index"))


@app.route("/admin/specialties", methods=["GET", "POST"])
@admin_required
def admin_specialties():
    name = request.form.get("name", "").strip()
    errors = []
    if request.method == "POST":
        if not name or len(name) > 100:
            errors.append("Nama spesialisasi wajib diisi dan maksimal 100 karakter.")
        if any(item["name"].casefold() == name.casefold() for item in list_specialties()):
            errors.append("Spesialisasi tersebut sudah tersedia.")
        if not errors:
            create_specialty(name)
            flash("Spesialisasi berhasil ditambahkan.", "success")
            return redirect(url_for("admin_specialties"))
    return render_template(
        "specialties.html",
        specialties=list_specialties(),
        name=name,
        errors=errors,
    ), 400 if errors else 200


@app.get("/admin/doctors")
@admin_required
def admin_doctors():
    return render_template("doctors.html", doctors=list_doctors())


@app.route("/admin/doctors/new", methods=["GET", "POST"])
@admin_required
def new_doctor():
    values = {
        "full_name": request.form.get("full_name", "").strip(),
        "specialty_id": request.form.get("specialty_id", ""),
        "username": request.form.get("username", "").strip(),
    }
    errors = []
    if request.method == "POST":
        password = request.form.get("password", "")
        if not values["full_name"] or len(values["full_name"]) > 120:
            errors.append("Nama dokter wajib diisi dan maksimal 120 karakter.")
        try:
            specialty_id = int(values["specialty_id"])
            if get_specialty(specialty_id) is None:
                errors.append("Pilih spesialisasi yang tersedia.")
        except ValueError:
            specialty_id = 0
            errors.append("Pilih spesialisasi dokter.")
        if not re.fullmatch(r"[A-Za-z0-9._-]{3,64}", values["username"]):
            errors.append("Username dokter harus 3-64 karakter.")
        elif not username_available(values["username"]):
            errors.append("Username tersebut sudah digunakan.")
        if len(password) < 5:
            errors.append("Kata sandi dokter minimal 5 karakter.")
        if not errors:
            create_doctor(values["full_name"], specialty_id, values["username"], password)
            flash("Akun dokter berhasil dibuat.", "success")
            return redirect(url_for("admin_doctors"))
    return render_template(
        "doctor_form.html",
        title="Tambah Dokter",
        values=values,
        errors=errors,
        specialties=list_specialties(),
    ), 400 if errors else 200


@app.route("/admin/doctors/<int:doctor_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_doctor(doctor_id):
    doctor = get_doctor(doctor_id)
    if doctor is None:
        abort(404)
    values = {
        "full_name": request.form.get("full_name", doctor["full_name"]).strip(),
        "specialty_id": request.form.get("specialty_id", str(doctor["specialty_id"])),
    }
    errors = []
    if request.method == "POST":
        if not values["full_name"] or len(values["full_name"]) > 120:
            errors.append("Nama dokter wajib diisi dan maksimal 120 karakter.")
        try:
            specialty_id = int(values["specialty_id"])
            if get_specialty(specialty_id) is None:
                errors.append("Pilih spesialisasi yang tersedia.")
        except ValueError:
            specialty_id = 0
            errors.append("Pilih spesialisasi dokter.")
        if not errors:
            update_doctor(doctor_id, values["full_name"], specialty_id)
            flash("Profil dokter berhasil diperbarui.", "success")
            return redirect(url_for("admin_doctors"))
    return render_template(
        "doctor_form.html",
        title="Edit Dokter",
        values=values,
        errors=errors,
        doctor=doctor,
        specialties=list_specialties(),
    ), 400 if errors else 200


@app.post("/admin/doctors/<int:doctor_id>/toggle")
@admin_required
def toggle_doctor(doctor_id):
    active_value = request.form.get("is_active", "")
    if active_value not in ("0", "1") or not set_doctor_active(doctor_id, active_value == "1"):
        abort(404)
    flash("Status dokter berhasil diperbarui.", "success")
    return redirect(url_for("admin_doctors"))


@app.post("/admin/doctors/<int:doctor_id>/delete")
@admin_required
def remove_doctor(doctor_id):
    result = delete_doctor(doctor_id)
    if result == "missing":
        abort(404)
    if result == "has_appointments":
        flash("Dokter memiliki riwayat janji temu dan tidak dapat dihapus. Nonaktifkan akun untuk menutup jadwal baru.", "error")
    else:
        flash("Akun dokter dan slot yang belum dipesan berhasil dihapus.", "success")
    return redirect(url_for("admin_doctors"))


@app.get("/admin/services")
@admin_required
def admin_services():
    return render_template("services.html", services=list_services(), specialties=list_specialties())


@app.route("/admin/services/new", methods=["GET", "POST"])
@admin_required
def new_service():
    values = {"name": "", "description": "", "price": "", "duration_minutes": 30, "specialty_id": ""}
    errors = []
    if request.method == "POST":
        errors, values = validate_service_form(request.form)
        if any(service["name"].casefold() == values["name"].casefold() for service in list_services()):
            errors.append("Nama layanan tersebut sudah digunakan.")
        if not errors:
            create_service(
                values["name"],
                values["description"],
                values["price"],
                values["duration_minutes"],
                values["specialty_id"],
            )
            flash("Jenis layanan berhasil ditambahkan.", "success")
            return redirect(url_for("admin_services"))
    return render_template(
        "service_form.html",
        title="Tambah Layanan",
        values=values,
        errors=errors,
        specialties=list_specialties(),
    ), 400 if errors else 200


@app.route("/admin/services/<int:service_id>/edit", methods=["GET", "POST"])
@admin_required
def edit_service(service_id):
    service = get_service(service_id)
    if service is None:
        abort(404)
    values = {
        "name": request.form.get("name", service["name"]).strip(),
        "description": request.form.get("description", service["description"]).strip(),
        "price": request.form.get("price", str(service["price"])),
        "duration_minutes": request.form.get("duration_minutes", service["duration_minutes"]),
        "specialty_id": request.form.get("specialty_id", str(service["specialty_id"])),
    }
    errors = []
    if request.method == "POST":
        errors, values = validate_service_form(request.form)
        if any(
            item["id"] != service_id and item["name"].casefold() == values["name"].casefold()
            for item in list_services()
        ):
            errors.append("Nama layanan tersebut sudah digunakan.")
        if not errors:
            update_service(
                service_id,
                values["name"],
                values["description"],
                values["price"],
                values["duration_minutes"],
                values["specialty_id"],
            )
            flash("Jenis layanan berhasil diperbarui.", "success")
            return redirect(url_for("admin_services"))
    return render_template(
        "service_form.html",
        title="Edit Layanan",
        values=values,
        errors=errors,
        specialties=list_specialties(),
    ), 400 if errors else 200


@app.post("/admin/services/<int:service_id>/toggle")
@admin_required
def toggle_service(service_id):
    active_value = request.form.get("is_active", "")
    if active_value not in ("0", "1") or not set_service_active(service_id, active_value == "1"):
        abort(404)
    flash("Status layanan berhasil diperbarui.", "success")
    return redirect(url_for("admin_services"))


@app.get("/doctor")
@doctor_required
def doctor_dashboard():
    doctor = get_doctor_for_user(g.current_user["id"])
    if doctor is None:
        abort(404)
    return render_template(
        "doctor_dashboard.html",
        doctor=doctor,
        services=list_services(active_only=True, specialty_id=doctor["specialty_id"]),
        slots=get_doctor_slots(doctor["id"]),
        appointments=get_doctor_appointments(doctor["id"]),
        appointment_states=APPOINTMENT_STATES,
        now_local=datetime.now().strftime("%Y-%m-%dT%H:%M"),
    )


@app.post("/doctor/slots")
@doctor_required
def add_doctor_slot():
    doctor = get_doctor_for_user(g.current_user["id"])
    if doctor is None:
        abort(404)
    try:
        service_id = int(request.form.get("service_id", ""))
        starts_at = datetime.fromisoformat(request.form.get("starts_at", ""))
        if starts_at <= datetime.now():
            raise ValueError
    except ValueError:
        flash("Pilih layanan dan waktu yang valid di masa depan.", "error")
        return redirect(url_for("doctor_dashboard"))
    if not create_doctor_slot(doctor["id"], service_id, starts_at):
        flash("Slot tidak dapat dibuat. Periksa layanan, status dokter, atau jadwal yang sudah ada.", "error")
    else:
        flash("Slot janji temu berhasil ditambahkan.", "success")
    return redirect(url_for("doctor_dashboard"))


@app.post("/doctor/appointments/<int:appointment_id>/status")
@doctor_required
def change_doctor_appointment(appointment_id):
    doctor = get_doctor_for_user(g.current_user["id"])
    new_status = request.form.get("status", "")
    if doctor is None or new_status not in ("confirmed", "rejected", "completed"):
        abort(400)
    if not update_appointment_status(appointment_id, doctor["id"], new_status):
        flash("Status janji temu tidak dapat diubah.", "error")
    elif new_status == "confirmed":
        flash("Janji dikonfirmasi dan tagihan dibuat.", "success")
    else:
        flash("Status janji temu berhasil diperbarui.", "success")
    return redirect(url_for("doctor_dashboard"))


@app.route("/appointments/new", methods=["GET", "POST"])
@patient_required
def new_appointment():
    patient = get_patient_for_user(g.current_user["id"])
    if patient is None:
        abort(404)
    if request.method == "POST":
        try:
            slot_id = int(request.form.get("slot_id", ""))
        except ValueError:
            slot_id = 0
        reason = request.form.get("reason", "").strip()
        if len(reason) > 500:
            flash("Catatan keluhan maksimal 500 karakter.", "error")
        else:
            appointment_id = create_appointment(patient["id"], slot_id, reason)
            if appointment_id is not None:
                flash("Permintaan janji temu terkirim. Tunggu konfirmasi dokter.", "success")
                return redirect(url_for("patient_appointments"))
            flash("Slot ini sudah tidak tersedia. Silakan pilih jadwal lain.", "error")
    doctor_filter = request.args.get("doctor_id", type=int)
    service_filter = request.args.get("service_id", type=int)
    selected_service = get_service(service_filter) if service_filter else None
    selected_doctor = get_doctor(doctor_filter) if doctor_filter else None
    doctors = list_doctors(
        active_only=True,
        specialty_id=selected_service["specialty_id"] if selected_service else None,
    )
    services = list_services(
        active_only=True,
        specialty_id=selected_doctor["specialty_id"] if selected_doctor else None,
    )
    return render_template(
        "appointment_form.html",
        doctors=doctors,
        services=services,
        slots=get_available_slots(doctor_filter, service_filter),
        doctor_filter=doctor_filter,
        service_filter=service_filter,
    )


@app.get("/appointments")
@patient_required
def patient_appointments():
    patient = get_patient_for_user(g.current_user["id"])
    if patient is None:
        abort(404)
    return render_template(
        "appointments.html",
        appointments=get_patient_appointments(patient["id"]),
        appointment_states=APPOINTMENT_STATES,
    )


@app.post("/appointments/<int:appointment_id>/cancel")
@patient_required
def cancel_appointment(appointment_id):
    patient = get_patient_for_user(g.current_user["id"])
    if patient is None:
        abort(404)
    if not cancel_patient_appointment(appointment_id, patient["id"]):
        flash("Hanya janji yang menunggu konfirmasi yang dapat dibatalkan.", "error")
    else:
        flash("Janji temu berhasil dibatalkan.", "success")
    return redirect(url_for("patient_appointments"))


@app.get("/admin/appointments")
@admin_required
def admin_appointments():
    return render_template(
        "admin_appointments.html",
        appointments=get_all_appointments(),
        appointment_states=APPOINTMENT_STATES,
    )


@app.get("/billing")
@login_required
def billing():
    if g.current_user["role"] == "admin":
        bills = get_billings()
    elif g.current_user["role"] == "doctor":
        doctor = get_doctor_for_user(g.current_user["id"])
        if doctor is None:
            abort(404)
        bills = get_billings(doctor["id"])
    else:
        abort(403)
    return render_template("billing.html", bills=bills, payment_methods=PAYMENT_METHODS)


@app.post("/billing/<int:billing_id>/pay")
@login_required
def pay_billing(billing_id):
    if g.current_user["role"] == "admin":
        doctor_id = None
    elif g.current_user["role"] == "doctor":
        doctor = get_doctor_for_user(g.current_user["id"])
        if doctor is None:
            abort(404)
        doctor_id = doctor["id"]
    else:
        abort(403)
    payment_method = request.form.get("payment_method", "")
    if payment_method not in PAYMENT_METHODS:
        abort(400)
    if not mark_billing_paid(billing_id, payment_method, doctor_id):
        flash("Tagihan tidak ditemukan atau sudah dibayar.", "error")
    else:
        flash("Pembayaran berhasil dicatat.", "success")
    return redirect(url_for("billing"))


@app.errorhandler(404)
def not_found(_error):
    return render_template("404.html"), 404


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        initial_password = initialize_database()
        app.logger.info("Database is ready.")
        if initial_password:
            username = os.environ.get("ADMIN_USERNAME", "admin")
            app.logger.warning(
                "Initial admin login: username=%s password=%s. Store it safely; it is only shown at first setup.",
                username,
                initial_password,
            )
    except (MySQLError, ValueError) as error:
        app.logger.warning("Database initialization failed: %s", error)
    app.run(host="127.0.0.1", port=int(os.environ.get("APP_PORT", "5000")), debug=False)
