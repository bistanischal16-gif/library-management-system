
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
    conn.execute("BEGIN IMMEDIATE")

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

    conn.execute("""
        CREATE TABLE IF NOT EXISTS book_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            book_id INTEGER NOT NULL REFERENCES books(id),
            kind TEXT NOT NULL CHECK (kind IN ('lost', 'stolen', 'damaged')),
            details TEXT NOT NULL CHECK (length(details) BETWEEN 1 AND 2000),
            reported_on TEXT NOT NULL,
            resolved_on TEXT
        )
    """)

    add_column_if_missing(conn, "issues", "stolen_report_id", "INTEGER REFERENCES book_reports(id)")
    add_column_if_missing(conn, "books", "book_number", "TEXT")
    add_column_if_missing(conn, "books", "archived", "INTEGER NOT NULL DEFAULT 0")
    add_column_if_missing(conn, "books", "category", "TEXT")

    # Available quantity is separate from total quantity.
    book_columns = [
        row["name"]
        for row in conn.execute("PRAGMA table_info(books)").fetchall()
    ]

    if "isbn" in book_columns:
        conn.execute("""
            UPDATE books SET book_number = isbn
            WHERE book_number IS NULL AND COALESCE(isbn, '') <> ''
        """)

    if "available" not in book_columns:
        conn.execute(
            "ALTER TABLE books ADD COLUMN available INTEGER NOT NULL DEFAULT 0"
        )

    # ADD STUDENT DETAILS
    add_column_if_missing(conn, "students", "department", "TEXT")
    add_column_if_missing(conn, "students", "email", "TEXT")

    add_column_if_missing(conn, "students", "archived", "INTEGER NOT NULL DEFAULT 0")

    conn.execute("CREATE INDEX IF NOT EXISTS issues_book_status ON issues (book_id, return_date)")
    conn.execute("CREATE INDEX IF NOT EXISTS issues_student_status ON issues (student_id, return_date)")
    # Older databases can contain counters that disagree with their loan records.
    conn.execute("""
        WITH outstanding AS (
            SELECT book_id, COUNT(*) AS copies FROM issues
            WHERE return_date IS NULL AND stolen_report_id IS NULL GROUP BY book_id
        ), stock AS (
            SELECT books.id, MAX(0, quantity - COALESCE(outstanding.copies, 0)) AS available
            FROM books LEFT JOIN outstanding ON outstanding.book_id = books.id
        )
        UPDATE books
        SET available = stock.available
        FROM stock
        WHERE books.id = stock.id AND books.available <> stock.available
    """)
    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Database initialized successfully!")
