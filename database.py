
import sqlite3
import os
from datetime import datetime, timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "smartats.db")


def get_connection():
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def create_database():
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT,
            email TEXT,
            phone TEXT,
            linkedin TEXT,
            location TEXT,
            objective TEXT,
            degree TEXT,
            college TEXT,
            year TEXT,
            skills TEXT,
            project_name TEXT,
            project_description TEXT,
            company TEXT,
            role TEXT,
            template TEXT DEFAULT 'modern',
            github TEXT,
            experience TEXT,
            achievements TEXT,
            certifications TEXT,
            languages TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER UNIQUE NOT NULL,
            resume_count INTEGER DEFAULT 0,
            analysis_count INTEGER DEFAULT 0,
            plan_name TEXT DEFAULT 'Free',
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            plan_name TEXT NOT NULL,
            price REAL DEFAULT 0,
            resume_limit INTEGER DEFAULT 1,
            analysis_limit INTEGER DEFAULT 2,
            start_date TEXT,
            end_date TEXT,
            status TEXT DEFAULT 'Active',
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS payments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            plan_name TEXT,
            amount REAL,
            payment_status TEXT DEFAULT 'demo_success',
            payment_date TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    conn.commit()
    conn.close()


def row_to_dict(row):
    return dict(row) if row else None


def create_user(name, email, password):
    conn = get_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO users (name, email, password)
            VALUES (?, ?, ?)
        """, (name, email, password))

        user_id = cursor.lastrowid

        cursor.execute("""
            INSERT INTO user_usage
            (user_id, resume_count, analysis_count, plan_name)
            VALUES (?, 0, 0, 'Free')
        """, (user_id,))

        conn.commit()
        return user_id

    except sqlite3.IntegrityError:
        return None

    finally:
        conn.close()


def get_user_by_email(email):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM users WHERE email = ?",
        (email,)
    )

    user = row_to_dict(cursor.fetchone())
    conn.close()
    return user


def get_user_usage(user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM user_usage WHERE user_id = ?
    """, (user_id,))

    usage = row_to_dict(cursor.fetchone())

    if not usage:
        cursor.execute("""
            INSERT INTO user_usage (user_id)
            VALUES (?)
        """, (user_id,))
        conn.commit()

        cursor.execute("""
            SELECT * FROM user_usage WHERE user_id = ?
        """, (user_id,))
        usage = row_to_dict(cursor.fetchone())

    conn.close()
    return usage


def record_analysis(user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE user_usage
        SET analysis_count = analysis_count + 1
        WHERE user_id = ?
    """, (user_id,))

    conn.commit()
    conn.close()


def reset_usage(user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE user_usage
        SET resume_count = 0, analysis_count = 0
        WHERE user_id = ?
    """, (user_id,))

    conn.commit()
    conn.close()


RESUME_FIELDS = [
    "name", "email", "phone", "linkedin", "location",
    "objective", "degree", "college", "year", "skills",
    "project_name", "project_description", "company",
    "role", "template", "github", "experience",
    "achievements", "certifications", "languages"
]


def save_resume(data, user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT resume_count, plan_name
        FROM user_usage WHERE user_id = ?
    """, (user_id,))

    usage = cursor.fetchone()

    if not usage:
        cursor.execute("""
            INSERT INTO user_usage (user_id)
            VALUES (?)
        """, (user_id,))
        resume_count = 0
        plan_name = "Free"
    else:
        resume_count = usage["resume_count"]
        plan_name = usage["plan_name"]

    limits = {
        "Free": 1,
        "Basic": 5,
        "Advanced": 20
    }

    limit = limits.get(plan_name, 1)

    if resume_count >= limit:
        conn.close()
        return False

    values = [data.get(field, "") for field in RESUME_FIELDS]
    columns = ", ".join(RESUME_FIELDS)
    placeholders = ", ".join(["?"] * len(RESUME_FIELDS))

    cursor.execute(
        f"INSERT INTO resumes (user_id, {columns}) VALUES (?, {placeholders})",
        [user_id] + values
    )

    cursor.execute("""
        UPDATE user_usage
        SET resume_count = resume_count + 1
        WHERE user_id = ?
    """, (user_id,))

    conn.commit()
    conn.close()
    return True


def get_resumes(user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM resumes
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,))

    resumes = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return resumes


def get_resume_by_id(resume_id, user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM resumes
        WHERE id = ? AND user_id = ?
    """, (resume_id, user_id))

    resume = row_to_dict(cursor.fetchone())
    conn.close()
    return resume


def update_resume(resume_id, user_id, data):
    conn = get_connection()
    cursor = conn.cursor()

    fields = [field for field in RESUME_FIELDS if field in data]

    if not fields:
        conn.close()
        return False

    assignments = ", ".join([f"{field} = ?" for field in fields])
    values = [data.get(field, "") for field in fields]

    cursor.execute(
        f"UPDATE resumes SET {assignments} WHERE id = ? AND user_id = ?",
        values + [resume_id, user_id]
    )

    success = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return success


def delete_resume(resume_id, user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        DELETE FROM resumes
        WHERE id = ? AND user_id = ?
    """, (resume_id, user_id))

    deleted = cursor.rowcount > 0

    if deleted:
        cursor.execute("""
            UPDATE user_usage
            SET resume_count = CASE
                WHEN resume_count > 0 THEN resume_count - 1
                ELSE 0
            END
            WHERE user_id = ?
        """, (user_id,))

    conn.commit()
    conn.close()
    return deleted


def upgrade_user_plan(user_id, plan_name):
    plans = {
        "Free": (0, 1, 2),
        "Basic": (99, 5, 10),
        "Advanced": (199, 20, 50)
    }

    if plan_name not in plans:
        return False

    price, resume_limit, analysis_limit = plans[plan_name]

    conn = get_connection()
    cursor = conn.cursor()

    start_date = datetime.now()
    end_date = start_date + timedelta(days=30)

    cursor.execute("""
        UPDATE user_usage
        SET plan_name = ?, resume_count = 0, analysis_count = 0
        WHERE user_id = ?
    """, (plan_name, user_id))

    cursor.execute("""
        INSERT INTO subscriptions
        (user_id, plan_name, price, resume_limit,
         analysis_limit, start_date, end_date, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, 'Active')
    """, (
        user_id,
        plan_name,
        price,
        resume_limit,
        analysis_limit,
        start_date.isoformat(),
        end_date.isoformat()
    ))

    conn.commit()
    conn.close()
    return True


def get_subscription(user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM subscriptions
        WHERE user_id = ?
        ORDER BY id DESC LIMIT 1
    """, (user_id,))

    subscription = row_to_dict(cursor.fetchone())
    conn.close()
    return subscription


def record_payment(user_id, plan_name, amount):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO payments
        (user_id, plan_name, amount, payment_status)
        VALUES (?, ?, ?, 'demo_success')
    """, (user_id, plan_name, amount))

    conn.commit()
    conn.close()


def get_payment_history(user_id):
    conn = get_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT * FROM payments
        WHERE user_id = ?
        ORDER BY id DESC
    """, (user_id,))

    payments = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return payments
