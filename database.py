
import sqlite3

DATABASE = "smartats.db"


def create_database():
    conn = sqlite3.connect(DATABASE)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS resumes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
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
            role TEXT
        )
    """)

    columns = [
        row[1] for row in conn.execute(
            "PRAGMA table_info(resumes)"
        ).fetchall()
    ]

    if "user_id" not in columns:
        conn.execute(
            "ALTER TABLE resumes ADD COLUMN user_id INTEGER"
        )

    conn.commit()
    conn.close()


def create_user(name, email, password):
    conn = sqlite3.connect(DATABASE)

    try:
        cursor = conn.execute(
            "INSERT INTO users (name, email, password) VALUES (?, ?, ?)",
            (name, email, password)
        )
        user_id = cursor.lastrowid

        user_count = conn.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        if user_count == 1:
            conn.execute(
                "UPDATE resumes SET user_id = ? WHERE user_id IS NULL",
                (user_id,)
            )

        conn.commit()
        return user_id

    finally:
        conn.close()


def get_user_by_email(email):
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    user = conn.execute(
        "SELECT * FROM users WHERE email = ?", (email,)
    ).fetchone()

    conn.close()
    return user


def save_resume(data, user_id):
    conn = sqlite3.connect(DATABASE)

    fields = [
        "name", "email", "phone", "linkedin", "location",
        "objective", "degree", "college", "year", "skills",
        "project_name", "project_description", "company", "role"
    ]

    values = [data.get(field, "") for field in fields]

    conn.execute("""
        INSERT INTO resumes (
            name, email, phone, linkedin, location,
            objective, degree, college, year, skills,
            project_name, project_description, company, role, user_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, values + [user_id])

    conn.commit()
    conn.close()


def get_resumes(user_id):
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    resumes = conn.execute(
        "SELECT * FROM resumes WHERE user_id = ? ORDER BY id DESC",
        (user_id,)
    ).fetchall()

    conn.close()
    return resumes


def get_resume_by_id(resume_id, user_id):
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    resume = conn.execute(
        "SELECT * FROM resumes WHERE id = ? AND user_id = ?",
        (resume_id, user_id)
    ).fetchone()

    conn.close()
    return resume


def update_resume(resume_id, data, user_id):
    conn = sqlite3.connect(DATABASE)

    fields = [
        "name", "email", "phone", "linkedin", "location",
        "objective", "degree", "college", "year", "skills",
        "project_name", "project_description", "company", "role"
    ]

    values = [data.get(field, "") for field in fields]

    conn.execute("""
        UPDATE resumes SET
            name = ?, email = ?, phone = ?, linkedin = ?,
            location = ?, objective = ?, degree = ?, college = ?,
            year = ?, skills = ?, project_name = ?,
            project_description = ?, company = ?, role = ?
        WHERE id = ? AND user_id = ?
    """, values + [resume_id, user_id])

    conn.commit()
    conn.close()


def delete_resume(resume_id, user_id):
    conn = sqlite3.connect(DATABASE)

    conn.execute(
        "DELETE FROM resumes WHERE id = ? AND user_id = ?",
        (resume_id, user_id)
    )

    conn.commit()
    conn.close()
