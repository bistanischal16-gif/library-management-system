
import sqlite3
from pathlib import Path

# Keep the database in the project folder
DATABASE = Path(__file__).resolve().parent / "library.db"


def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def add_column_if_missing(conn, table, column, definition):
    columns = [
        row["name"]
        for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
    ]

    if column not in columns:
        conn.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
        )


def init_db():
    conn = get_db_connection()

    # BOOKS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            quantity INTEGER NOT NULL DEFAULT 0
        )
    """)

    # STUDENTS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            roll_number TEXT UNIQUE NOT NULL
        )
    """)

    # ISSUES TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS issues (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            issue_date TEXT NOT NULL,
            return_date TEXT,
            FOREIGN KEY(book_id) REFERENCES books(id),
            FOREIGN KEY(student_id) REFERENCES students(id)
        )
    """)

    # ADD BOOK NUMBER AND CATEGORY
    add_column_if_missing(conn, "books", "book_number", "TEXT")
    add_column_if_missing(conn, "books", "category", "TEXT")

    # Available quantity is separate from total quantity.
    book_columns = [
        row["name"]
        for row in conn.execute("PRAGMA table_info(books)").fetchall()
    ]

    if "available" not in book_columns:
        conn.execute(
            "ALTER TABLE books ADD COLUMN available INTEGER NOT NULL DEFAULT 0"
        )

        conn.execute(
            "UPDATE books SET available = quantity"
        )

    # ADD STUDENT DETAILS
    add_column_if_missing(conn, "students", "department", "TEXT")
    add_column_if_missing(conn, "students", "email", "TEXT")

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully!")
