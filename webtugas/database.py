import os
import re
import secrets

import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash

DEFAULT_SPECIALTIES = (
    "Dokter Umum",
    "Anak",
    "Bedah Umum",
    "Gigi",
    "Jantung dan Pembuluh Darah",
    "Kebidanan dan Kandungan",
    "Kulit dan Kelamin",
    "Mata",
    "Penyakit Dalam",
    "Saraf",
    "THT",
    "Orthopedi",
    "Paru",
    "Psikiatri",
    "Radiologi",
    "Urologi",
    "Rehabilitasi Medik",
)


def _settings():
    database_name = os.environ.get("DB_NAME", "rumah_sakit")
    if not re.fullmatch(r"[A-Za-z0-9_]+", database_name):
        raise ValueError("DB_NAME hanya boleh berisi huruf, angka, dan garis bawah.")
    return {
        "host": os.environ.get("DB_HOST", "127.0.0.1"),
        "port": int(os.environ.get("DB_PORT", "3306")),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("DB_PASSWORD", ""),
        "database": database_name,
    }


def get_connection():
    return mysql.connector.connect(**_settings())


def initialize_database():
    settings = _settings()
    connection = mysql.connector.connect(
        host=settings["host"],
        port=settings["port"],
        user=settings["user"],
        password=settings["password"],
    )
    try:
        cursor = connection.cursor()
        cursor.execute(
            f"CREATE DATABASE IF NOT EXISTS `{settings['database']}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        )
        cursor.close()
    finally:
        connection.close()

    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS patients (
                id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                full_name VARCHAR(120) NOT NULL,
                gender VARCHAR(16) NOT NULL,
                birth_date DATE NOT NULL,
                phone VARCHAR(30) NOT NULL,
                blood_type VARCHAR(20) NOT NULL,
                address VARCHAR(500) NOT NULL,
                status VARCHAR(16) NOT NULL DEFAULT 'Aktif',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_patients_name (full_name),
                INDEX idx_patients_phone (phone)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                username VARCHAR(64) NOT NULL UNIQUE,
                password_hash VARCHAR(255) NOT NULL,
                role VARCHAR(16) NOT NULL,
                patient_id INT UNSIGNED NULL UNIQUE,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_users_patient FOREIGN KEY (patient_id)
                    REFERENCES patients (id) ON DELETE CASCADE,
                INDEX idx_users_role (role)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS specialties (
                id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(100) NOT NULL UNIQUE,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS doctors (
                id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                user_id INT UNSIGNED NOT NULL UNIQUE,
                full_name VARCHAR(120) NOT NULL,
                specialty VARCHAR(100) NOT NULL,
                specialty_id INT UNSIGNED NULL,
                is_active TINYINT(1) NOT NULL DEFAULT 1,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_doctors_user FOREIGN KEY (user_id)
                    REFERENCES users (id) ON DELETE CASCADE
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS services (
                id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(120) NOT NULL UNIQUE,
                description VARCHAR(500) NOT NULL DEFAULT '',
                price DECIMAL(12,2) NOT NULL,
                duration_minutes SMALLINT UNSIGNED NOT NULL DEFAULT 30,
                specialty_id INT UNSIGNED NULL,
                is_active TINYINT(1) NOT NULL DEFAULT 1,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
        for table_name in ("doctors", "services"):
            cursor.execute(f"SHOW COLUMNS FROM `{table_name}`")
            columns = {row[0] for row in cursor.fetchall()}
            if "specialty_id" not in columns:
                cursor.execute(
                    f"ALTER TABLE `{table_name}` ADD COLUMN specialty_id INT UNSIGNED NULL"
                )
        cursor.execute("UPDATE doctors SET specialty = 'Umum' WHERE TRIM(specialty) = ''")
        cursor.execute(
            """
            INSERT IGNORE INTO specialties (name)
            SELECT DISTINCT TRIM(specialty) FROM doctors WHERE TRIM(specialty) <> ''
            """
        )
        cursor.execute("INSERT IGNORE INTO specialties (name) VALUES ('Umum')")
        cursor.executemany(
            "INSERT IGNORE INTO specialties (name) VALUES (%s)",
            [(name,) for name in DEFAULT_SPECIALTIES],
        )
        cursor.execute(
            """
            UPDATE doctors d
            JOIN specialties s ON s.name = d.specialty
            SET d.specialty_id = s.id
            WHERE d.specialty_id IS NULL
            """
        )
        cursor.execute(
            """
            UPDATE services
            SET specialty_id = (SELECT id FROM specialties WHERE name = 'Umum' LIMIT 1)
            WHERE specialty_id IS NULL
            """
        )
        cursor.execute("ALTER TABLE doctors MODIFY specialty_id INT UNSIGNED NOT NULL")
        cursor.execute("ALTER TABLE services MODIFY specialty_id INT UNSIGNED NOT NULL")
        for table_name, constraint_name in (
            ("doctors", "fk_doctors_specialty"),
            ("services", "fk_services_specialty"),
        ):
            cursor.execute(
                """
                SELECT COUNT(*) FROM information_schema.KEY_COLUMN_USAGE
                WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s
                  AND COLUMN_NAME = 'specialty_id' AND REFERENCED_TABLE_NAME = 'specialties'
                """,
                (table_name,),
            )
            if cursor.fetchone()[0] == 0:
                cursor.execute(
                    f"ALTER TABLE `{table_name}` ADD CONSTRAINT `{constraint_name}` "
                    "FOREIGN KEY (specialty_id) REFERENCES specialties (id) ON DELETE RESTRICT"
                )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS appointment_slots (
                id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                doctor_id INT UNSIGNED NOT NULL,
                service_id INT UNSIGNED NOT NULL,
                starts_at DATETIME NOT NULL,
                is_available TINYINT(1) NOT NULL DEFAULT 1,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE KEY uq_doctor_slot_time (doctor_id, starts_at),
                CONSTRAINT fk_slots_doctor FOREIGN KEY (doctor_id)
                    REFERENCES doctors (id) ON DELETE RESTRICT,
                CONSTRAINT fk_slots_service FOREIGN KEY (service_id)
                    REFERENCES services (id) ON DELETE RESTRICT,
                INDEX idx_slots_available (is_available, starts_at)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS appointments (
                id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                patient_id INT UNSIGNED NOT NULL,
                doctor_id INT UNSIGNED NOT NULL,
                service_id INT UNSIGNED NOT NULL,
                slot_id INT UNSIGNED NOT NULL,
                reason VARCHAR(500) NOT NULL DEFAULT '',
                status VARCHAR(16) NOT NULL DEFAULT 'pending',
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_appointments_patient FOREIGN KEY (patient_id)
                    REFERENCES patients (id) ON DELETE CASCADE,
                CONSTRAINT fk_appointments_doctor FOREIGN KEY (doctor_id)
                    REFERENCES doctors (id) ON DELETE RESTRICT,
                CONSTRAINT fk_appointments_service FOREIGN KEY (service_id)
                    REFERENCES services (id) ON DELETE RESTRICT,
                CONSTRAINT fk_appointments_slot FOREIGN KEY (slot_id)
                    REFERENCES appointment_slots (id) ON DELETE RESTRICT,
                INDEX idx_appointments_patient (patient_id, created_at),
                INDEX idx_appointments_doctor (doctor_id, status)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
        cursor.execute("SHOW INDEX FROM appointments")
        appointment_indexes = cursor.fetchall()
        slot_unique_indexes = {
            row[2]
            for row in appointment_indexes
            if row[1] == 0 and row[2] != "PRIMARY" and row[4] == "slot_id"
        }
        index_names = {row[2] for row in appointment_indexes}
        if slot_unique_indexes and "idx_appointments_slot" not in index_names:
            cursor.execute("ALTER TABLE appointments ADD INDEX idx_appointments_slot (slot_id)")
        for index_name in slot_unique_indexes:
            cursor.execute(f"ALTER TABLE appointments DROP INDEX `{index_name}`")
        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS billings (
                id INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                appointment_id INT UNSIGNED NOT NULL UNIQUE,
                amount DECIMAL(12,2) NOT NULL,
                status VARCHAR(16) NOT NULL DEFAULT 'unpaid',
                payment_method VARCHAR(24) NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                paid_at DATETIME NULL,
                CONSTRAINT fk_billings_appointment FOREIGN KEY (appointment_id)
                    REFERENCES appointments (id) ON DELETE CASCADE,
                INDEX idx_billings_status (status, created_at)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """
        )
        cursor.execute("SELECT id FROM users WHERE role = 'admin' LIMIT 1")
        admin_exists = cursor.fetchone() is not None
        initial_password = None
        if not admin_exists:
            username = os.environ.get("ADMIN_USERNAME", "admin").strip()
            if not re.fullmatch(r"[A-Za-z0-9._-]{3,64}", username):
                raise ValueError("ADMIN_USERNAME harus terdiri dari 3-64 huruf, angka, titik, garis bawah, atau tanda hubung.")
            configured_password = os.environ.get("ADMIN_PASSWORD")
            password = configured_password or secrets.token_urlsafe(18)
            initial_password = None if configured_password else password
            if len(password) < 5:
                raise ValueError("ADMIN_PASSWORD minimal 5 karakter.")
            cursor.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, 'admin')",
                (username, generate_password_hash(password)),
            )
        connection.commit()
        cursor.close()
    finally:
        connection.close()
    return initial_password


def get_patients(search=""):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        if search:
            pattern = f"%{search}%"
            cursor.execute(
                """
                SELECT id, full_name, gender, birth_date, phone, blood_type, address, status, created_at
                FROM patients
                WHERE full_name LIKE %s OR phone LIKE %s
                ORDER BY created_at DESC, id DESC
                """,
                (pattern, pattern),
            )
        else:
            cursor.execute(
                """
                SELECT id, full_name, gender, birth_date, phone, blood_type, address, status, created_at
                FROM patients
                ORDER BY created_at DESC, id DESC
                """
            )
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_stats():
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT COUNT(*) AS total,
                   COALESCE(SUM(status = 'Aktif'), 0) AS active,
                   COALESCE(SUM(status = 'Selesai'), 0) AS completed
            FROM patients
            """
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def get_patient(patient_id):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT id, full_name, gender, birth_date, phone, blood_type, address, status
            FROM patients WHERE id = %s
            """,
            (patient_id,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def create_patient(values, account_username="", account_password=""):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            INSERT INTO patients (full_name, gender, birth_date, phone, blood_type, address, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                values["full_name"],
                values["gender"],
                values["birth_date"],
                values["phone"],
                values["blood_type"],
                values["address"],
                values["status"],
            ),
        )
        patient_id = cursor.lastrowid
        if account_username and account_password:
            cursor.execute(
                "INSERT INTO users (username, password_hash, role, patient_id) VALUES (%s, %s, 'patient', %s)",
                (account_username, generate_password_hash(account_password), patient_id),
            )
        connection.commit()
        return patient_id
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def update_patient(patient_id, values, account_username="", account_password=""):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE patients
            SET full_name = %s, gender = %s, birth_date = %s, phone = %s,
                blood_type = %s, address = %s, status = %s
            WHERE id = %s
            """,
            (
                values["full_name"],
                values["gender"],
                values["birth_date"],
                values["phone"],
                values["blood_type"],
                values["address"],
                values["status"],
                patient_id,
            ),
        )
        cursor.execute("SELECT id, username FROM users WHERE patient_id = %s AND role = 'patient'", (patient_id,))
        account = cursor.fetchone()
        if account:
            username = account_username or account[1]
            password_hash = generate_password_hash(account_password) if account_password else None
            if password_hash:
                cursor.execute(
                    "UPDATE users SET username = %s, password_hash = %s WHERE id = %s",
                    (username, password_hash, account[0]),
                )
            elif account_username:
                cursor.execute("UPDATE users SET username = %s WHERE id = %s", (username, account[0]))
        elif account_username and account_password:
            cursor.execute(
                "INSERT INTO users (username, password_hash, role, patient_id) VALUES (%s, %s, 'patient', %s)",
                (account_username, generate_password_hash(account_password), patient_id),
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def delete_patient(patient_id):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("DELETE FROM patients WHERE id = %s", (patient_id,))
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def get_user_by_id(user_id):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT id, username, role, patient_id FROM users WHERE id = %s", (user_id,))
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def authenticate_user(username, password):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, username, password_hash, role, patient_id FROM users WHERE username = %s",
            (username,),
        )
        user = cursor.fetchone()
        if user and check_password_hash(user["password_hash"], password):
            user.pop("password_hash")
            return user
        return None
    finally:
        cursor.close()
        connection.close()


def get_patient_account(patient_id):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            "SELECT username FROM users WHERE patient_id = %s AND role = 'patient'",
            (patient_id,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def username_available(username, patient_id=None):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        if patient_id is None:
            cursor.execute("SELECT id FROM users WHERE username = %s LIMIT 1", (username,))
        else:
            cursor.execute(
                "SELECT id FROM users WHERE username = %s AND (patient_id IS NULL OR patient_id != %s) LIMIT 1",
                (username, patient_id),
            )
        return cursor.fetchone() is None
    finally:
        cursor.close()
        connection.close()


def get_patient_for_user(user_id):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT p.id, p.full_name, p.gender, p.birth_date, p.phone, p.blood_type,
                   p.address, p.status, p.created_at
            FROM users u
            JOIN patients p ON p.id = u.patient_id
            WHERE u.id = %s AND u.role = 'patient'
            """,
            (user_id,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def list_specialties():
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT id, name FROM specialties ORDER BY name")
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_specialty(specialty_id):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("SELECT id, name FROM specialties WHERE id = %s", (specialty_id,))
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def create_specialty(name):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("INSERT INTO specialties (name) VALUES (%s)", (name,))
        connection.commit()
        return cursor.lastrowid
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def list_doctors(active_only=False, specialty_id=None):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        query = """
            SELECT d.id, d.full_name, d.specialty_id, sp.name AS specialty,
                   d.is_active, u.username,
                   COUNT(DISTINCT s.id) AS slot_count,
                   COUNT(DISTINCT a.id) AS appointment_count
            FROM doctors d
            JOIN users u ON u.id = d.user_id
            JOIN specialties sp ON sp.id = d.specialty_id
            LEFT JOIN appointment_slots s
                ON s.doctor_id = d.id AND s.is_available = 1 AND s.starts_at > NOW()
            LEFT JOIN appointments a ON a.doctor_id = d.id
        """
        conditions = []
        if active_only:
            conditions.append("d.is_active = 1")
        if specialty_id is not None:
            conditions.append("d.specialty_id = %s")
        params = ()
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        if specialty_id is not None:
            params = (specialty_id,)
        query += " GROUP BY d.id, d.full_name, d.specialty_id, sp.name, d.is_active, u.username ORDER BY d.full_name"
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_doctor(doctor_id):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT d.id, d.full_name, d.specialty_id, sp.name AS specialty, d.is_active, u.username
            FROM doctors d
            JOIN users u ON u.id = d.user_id
            JOIN specialties sp ON sp.id = d.specialty_id
            WHERE d.id = %s
            """,
            (doctor_id,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def get_doctor_for_user(user_id):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT d.id, d.full_name, d.specialty_id, sp.name AS specialty, d.is_active
            FROM doctors d
            JOIN users u ON u.id = d.user_id
            JOIN specialties sp ON sp.id = d.specialty_id
            WHERE u.id = %s AND u.role = 'doctor'
            """,
            (user_id,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def create_doctor(full_name, specialty_id, username, password):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT name FROM specialties WHERE id = %s", (specialty_id,))
        specialty = cursor.fetchone()
        if specialty is None:
            raise ValueError("Pilih spesialisasi dokter yang tersedia.")
        cursor.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, 'doctor')",
            (username, generate_password_hash(password)),
        )
        user_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO doctors (user_id, full_name, specialty, specialty_id) VALUES (%s, %s, %s, %s)",
            (user_id, full_name, specialty[0], specialty_id),
        )
        connection.commit()
        return cursor.lastrowid
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def update_doctor(doctor_id, full_name, specialty_id):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT name FROM specialties WHERE id = %s", (specialty_id,))
        specialty = cursor.fetchone()
        if specialty is None:
            raise ValueError("Pilih spesialisasi dokter yang tersedia.")
        cursor.execute(
            "UPDATE doctors SET full_name = %s, specialty = %s, specialty_id = %s WHERE id = %s",
            (full_name, specialty[0], specialty_id, doctor_id),
        )
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def delete_doctor(doctor_id):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("SELECT user_id FROM doctors WHERE id = %s FOR UPDATE", (doctor_id,))
        doctor = cursor.fetchone()
        if doctor is None:
            connection.rollback()
            return "missing"
        user_id = doctor[0]
        cursor.execute("SELECT COUNT(*) FROM appointments WHERE doctor_id = %s", (doctor_id,))
        if cursor.fetchone()[0] > 0:
            connection.rollback()
            return "has_appointments"
        cursor.execute("DELETE FROM appointment_slots WHERE doctor_id = %s", (doctor_id,))
        cursor.execute("DELETE FROM doctors WHERE id = %s", (doctor_id,))
        cursor.execute("DELETE FROM users WHERE id = %s AND role = 'doctor'", (user_id,))
        connection.commit()
        return "deleted"
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def set_doctor_active(doctor_id, is_active):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("UPDATE doctors SET is_active = %s WHERE id = %s", (is_active, doctor_id))
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def list_services(active_only=False, specialty_id=None):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        query = """
            SELECT v.id, v.name, v.description, v.price, v.duration_minutes,
                   v.is_active, v.specialty_id, sp.name AS specialty
            FROM services v JOIN specialties sp ON sp.id = v.specialty_id
        """
        conditions = []
        if active_only:
            conditions.append("v.is_active = 1")
        if specialty_id is not None:
            conditions.append("v.specialty_id = %s")
        params = ()
        if conditions:
            query += " WHERE " + " AND ".join(conditions)
        if specialty_id is not None:
            params = (specialty_id,)
        query += " ORDER BY v.name"
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_service(service_id):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT v.id, v.name, v.description, v.price, v.duration_minutes,
                   v.is_active, v.specialty_id, sp.name AS specialty
            FROM services v JOIN specialties sp ON sp.id = v.specialty_id
            WHERE v.id = %s
            """,
            (service_id,),
        )
        return cursor.fetchone()
    finally:
        cursor.close()
        connection.close()


def create_service(name, description, price, duration_minutes, specialty_id):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            "INSERT INTO services (name, description, price, duration_minutes, specialty_id) VALUES (%s, %s, %s, %s, %s)",
            (name, description, price, duration_minutes, specialty_id),
        )
        connection.commit()
        return cursor.lastrowid
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def update_service(service_id, name, description, price, duration_minutes, specialty_id):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            UPDATE services SET name = %s, description = %s, price = %s,
                duration_minutes = %s, specialty_id = %s WHERE id = %s
            """,
            (name, description, price, duration_minutes, specialty_id, service_id),
        )
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def set_service_active(service_id, is_active):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute("UPDATE services SET is_active = %s WHERE id = %s", (is_active, service_id))
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def get_available_slots(doctor_id=None, service_id=None):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        query = """
            SELECT s.id, s.starts_at, d.id AS doctor_id, d.full_name AS doctor_name,
                   ds.name AS specialty, v.id AS service_id, v.name AS service_name,
                   v.price, v.duration_minutes
            FROM appointment_slots s
            JOIN doctors d ON d.id = s.doctor_id AND d.is_active = 1
            JOIN services v ON v.id = s.service_id AND v.is_active = 1
            JOIN specialties ds ON ds.id = d.specialty_id
            JOIN specialties vs ON vs.id = v.specialty_id AND ds.id = vs.id
            WHERE s.is_available = 1 AND s.starts_at > NOW()
        """
        params = []
        if doctor_id:
            query += " AND d.id = %s"
            params.append(doctor_id)
        if service_id:
            query += " AND v.id = %s"
            params.append(service_id)
        query += " ORDER BY s.starts_at, d.full_name"
        cursor.execute(query, tuple(params))
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def create_doctor_slot(doctor_id, service_id, starts_at):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT d.id FROM doctors d JOIN services v ON v.id = %s
            WHERE d.id = %s AND d.is_active = 1 AND v.is_active = 1
              AND d.specialty_id = v.specialty_id AND %s > NOW()
            """,
            (service_id, doctor_id, starts_at),
        )
        if cursor.fetchone() is None:
            connection.rollback()
            return False
        cursor.execute(
            "INSERT INTO appointment_slots (doctor_id, service_id, starts_at) VALUES (%s, %s, %s)",
            (doctor_id, service_id, starts_at),
        )
        connection.commit()
        return True
    except mysql.connector.IntegrityError as error:
        connection.rollback()
        if error.errno == 1062:
            return False
        raise
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def get_doctor_slots(doctor_id):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT s.id, s.starts_at, s.is_available, v.name AS service_name,
                   v.duration_minutes
            FROM appointment_slots s JOIN services v ON v.id = s.service_id
            WHERE s.doctor_id = %s AND s.starts_at > NOW()
            ORDER BY s.starts_at
            """,
            (doctor_id,),
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def create_appointment(patient_id, slot_id, reason):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT s.id, s.doctor_id, s.service_id
            FROM appointment_slots s
            JOIN doctors d ON d.id = s.doctor_id AND d.is_active = 1
            JOIN services v ON v.id = s.service_id AND v.is_active = 1
            WHERE d.specialty_id = v.specialty_id
              AND s.id = %s AND s.is_available = 1 AND s.starts_at > NOW()
            FOR UPDATE
            """,
            (slot_id,),
        )
        slot = cursor.fetchone()
        if slot is None:
            connection.rollback()
            return None
        cursor.execute(
            """
            INSERT INTO appointments (patient_id, doctor_id, service_id, slot_id, reason)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (patient_id, slot["doctor_id"], slot["service_id"], slot_id, reason),
        )
        appointment_id = cursor.lastrowid
        cursor.execute("UPDATE appointment_slots SET is_available = 0 WHERE id = %s", (slot_id,))
        connection.commit()
        return appointment_id
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def get_patient_appointments(patient_id):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT a.id, a.status, a.reason, a.created_at, s.starts_at,
                   d.full_name AS doctor_name, d.specialty, v.name AS service_name,
                   b.id AS billing_id, b.amount, b.status AS billing_status,
                   b.payment_method
            FROM appointments a
            JOIN doctors d ON d.id = a.doctor_id
            JOIN services v ON v.id = a.service_id
            JOIN appointment_slots s ON s.id = a.slot_id
            LEFT JOIN billings b ON b.appointment_id = a.id
            WHERE a.patient_id = %s
            ORDER BY s.starts_at DESC, a.id DESC
            """,
            (patient_id,),
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_doctor_appointments(doctor_id):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT a.id, a.status, a.reason, a.created_at, s.starts_at,
                   p.full_name AS patient_name, p.phone AS patient_phone,
                   v.name AS service_name, v.price,
                   b.id AS billing_id, b.amount, b.status AS billing_status,
                   b.payment_method
            FROM appointments a
            JOIN patients p ON p.id = a.patient_id
            JOIN services v ON v.id = a.service_id
            JOIN appointment_slots s ON s.id = a.slot_id
            LEFT JOIN billings b ON b.appointment_id = a.id
            WHERE a.doctor_id = %s
            ORDER BY s.starts_at, a.id
            """,
            (doctor_id,),
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def get_all_appointments():
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT a.id, a.status, a.reason, a.created_at, s.starts_at,
                   p.full_name AS patient_name, d.full_name AS doctor_name,
                   v.name AS service_name, v.price,
                   b.id AS billing_id, b.amount, b.status AS billing_status
            FROM appointments a
            JOIN patients p ON p.id = a.patient_id
            JOIN doctors d ON d.id = a.doctor_id
            JOIN services v ON v.id = a.service_id
            JOIN appointment_slots s ON s.id = a.slot_id
            LEFT JOIN billings b ON b.appointment_id = a.id
            ORDER BY s.starts_at DESC, a.id DESC
            """
        )
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def update_appointment_status(appointment_id, doctor_id, new_status):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT a.status, a.slot_id, v.price
            FROM appointments a JOIN services v ON v.id = a.service_id
            WHERE a.id = %s AND a.doctor_id = %s
            FOR UPDATE
            """,
            (appointment_id, doctor_id),
        )
        appointment = cursor.fetchone()
        if appointment is None:
            connection.rollback()
            return False

        if appointment["status"] == "pending" and new_status in ("confirmed", "rejected"):
            cursor.execute("UPDATE appointments SET status = %s WHERE id = %s", (new_status, appointment_id))
            if new_status == "confirmed":
                cursor.execute(
                    "INSERT INTO billings (appointment_id, amount) VALUES (%s, %s)",
                    (appointment_id, appointment["price"]),
                )
            else:
                cursor.execute(
                    "UPDATE appointment_slots SET is_available = 1 WHERE id = %s",
                    (appointment["slot_id"],),
                )
        elif appointment["status"] == "confirmed" and new_status == "completed":
            cursor.execute("UPDATE appointments SET status = 'completed' WHERE id = %s", (appointment_id,))
        else:
            connection.rollback()
            return False
        connection.commit()
        return True
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def cancel_patient_appointment(appointment_id, patient_id):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT slot_id FROM appointments
            WHERE id = %s AND patient_id = %s AND status = 'pending'
            FOR UPDATE
            """,
            (appointment_id, patient_id),
        )
        appointment = cursor.fetchone()
        if appointment is None:
            connection.rollback()
            return False
        cursor.execute("UPDATE appointments SET status = 'cancelled' WHERE id = %s", (appointment_id,))
        cursor.execute("UPDATE appointment_slots SET is_available = 1 WHERE id = %s", (appointment[0],))
        connection.commit()
        return True
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()


def get_billings(doctor_id=None):
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        query = """
            SELECT b.id, b.amount, b.status, b.payment_method, b.created_at, b.paid_at,
                   a.id AS appointment_id, a.doctor_id, s.starts_at,
                   p.full_name AS patient_name, d.full_name AS doctor_name,
                   v.name AS service_name
            FROM billings b
            JOIN appointments a ON a.id = b.appointment_id
            JOIN patients p ON p.id = a.patient_id
            JOIN doctors d ON d.id = a.doctor_id
            JOIN services v ON v.id = a.service_id
            JOIN appointment_slots s ON s.id = a.slot_id
        """
        params = ()
        if doctor_id is not None:
            query += " WHERE a.doctor_id = %s"
            params = (doctor_id,)
        query += " ORDER BY b.created_at DESC, b.id DESC"
        cursor.execute(query, params)
        return cursor.fetchall()
    finally:
        cursor.close()
        connection.close()


def mark_billing_paid(billing_id, payment_method, doctor_id=None):
    connection = get_connection()
    try:
        cursor = connection.cursor()
        query = """
            SELECT b.status FROM billings b
            JOIN appointments a ON a.id = b.appointment_id
            WHERE b.id = %s
        """
        params = [billing_id]
        if doctor_id is not None:
            query += " AND a.doctor_id = %s"
            params.append(doctor_id)
        query += " FOR UPDATE"
        cursor.execute(query, tuple(params))
        billing = cursor.fetchone()
        if billing is None or billing[0] != "unpaid":
            connection.rollback()
            return False
        cursor.execute(
            """
            UPDATE billings SET status = 'paid', payment_method = %s, paid_at = NOW()
            WHERE id = %s
            """,
            (payment_method, billing_id),
        )
        connection.commit()
        return True
    except Exception:
        connection.rollback()
        raise
    finally:
        cursor.close()
        connection.close()