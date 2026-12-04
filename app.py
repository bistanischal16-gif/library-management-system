
from flask import Flask, render_template, request, redirect
from database import get_db_connection, init_db
from datetime import date

app = Flask(__name__)

# Initialize database
init_db()


# ---------------- DASHBOARD ----------------

@app.route("/")
def index():
    conn = get_db_connection()

    total_books = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM books"
    ).fetchone()[0]

    total_students = conn.execute(
        "SELECT COUNT(*) FROM students"
    ).fetchone()[0]

    issued_books = conn.execute(
        "SELECT COUNT(*) FROM issues WHERE return_date IS NULL"
    ).fetchone()[0]

    conn.close()

    return render_template(
        "index.html",
        total_books=total_books,
        total_students=total_students,
        issued_books=issued_books
    )


# ---------------- BOOKS ----------------

@app.route("/books", methods=["GET", "POST"])
def books():
    conn = get_db_connection()

    if request.method == "POST":
        title = request.form["title"]
        author = request.form["author"]
        quantity = int(request.form["quantity"])

        conn.execute(
            "INSERT INTO books (title, author, quantity) VALUES (?, ?, ?)",
            (title, author, quantity)
        )
        conn.commit()

    search = request.args.get("search", "")

    book_list = conn.execute(
        "SELECT * FROM books WHERE title LIKE ? OR author LIKE ?",
        (f"%{search}%", f"%{search}%")
    ).fetchall()

    conn.close()

    return render_template("books.html", books=book_list)


# ---------------- DELETE BOOK ----------------

@app.route("/delete_book/<int:id>", methods=["POST"])
def delete_book(id):
    conn = get_db_connection()

    active_issue = conn.execute(
        "SELECT id FROM issues WHERE book_id = ? AND return_date IS NULL",
        (id,)
    ).fetchone()

    if not active_issue:
        conn.execute("DELETE FROM books WHERE id = ?", (id,))
        conn.commit()

    conn.close()
    return redirect("/books")


# ---------------- STUDENTS ----------------

@app.route("/students", methods=["GET", "POST"])
def students():
    conn = get_db_connection()

    if request.method == "POST":
        name = request.form["name"]
        roll_number = request.form["roll_number"]

        try:
            conn.execute(
                "INSERT INTO students (name, roll_number) VALUES (?, ?)",
                (name, roll_number)
            )
            conn.commit()
        except Exception as error:
            print("Student registration error:", error)

    student_list = conn.execute(
        "SELECT * FROM students"
    ).fetchall()

    conn.close()

    return render_template("students.html", students=student_list)


# ---------------- ISSUE BOOKS ----------------

@app.route("/issue", methods=["GET", "POST"])
def issue():
    conn = get_db_connection()

    if request.method == "POST":
        book_id = request.form["book_id"]
        student_id = request.form["student_id"]

        book = conn.execute(
            "SELECT quantity FROM books WHERE id = ?",
            (book_id,)
        ).fetchone()

        student = conn.execute(
            "SELECT id FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        if book and student and book["quantity"] > 0:
            conn.execute(
                """
                INSERT INTO issues (book_id, student_id, issue_date)
                VALUES (?, ?, ?)
                """,
                (book_id, student_id, str(date.today()))
            )

            conn.execute(
                "UPDATE books SET quantity = quantity - 1 WHERE id = ?",
                (book_id,)
            )

            conn.commit()

    book_list = conn.execute(
        "SELECT * FROM books WHERE quantity > 0"
    ).fetchall()

    student_list = conn.execute(
        "SELECT * FROM students"
    ).fetchall()

    issue_list = conn.execute("""
        SELECT
            issues.id,
            books.title,
            students.name,
            issues.issue_date
        FROM issues
        JOIN books ON issues.book_id = books.id
        JOIN students ON issues.student_id = students.id
        WHERE issues.return_date IS NULL
    """).fetchall()

    conn.close()

    return render_template(
        "issue.html",
        books=book_list,
        students=student_list,
        issues=issue_list
    )


# ---------------- RETURN BOOKS ----------------

@app.route("/return/<int:id>", methods=["POST"])
def return_book(id):
    conn = get_db_connection()

    issue_record = conn.execute(
        "SELECT book_id FROM issues WHERE id = ? AND return_date IS NULL",
        (id,)
    ).fetchone()

    if issue_record:
        conn.execute(
            "UPDATE issues SET return_date = ? WHERE id = ?",
            (str(date.today()), id)
        )

        conn.execute(
            "UPDATE books SET quantity = quantity + 1 WHERE id = ?",
            (issue_record["book_id"],)
        )

        conn.commit()

    conn.close()
    return redirect("/issue")


# ---------------- RUN APPLICATION ----------------

if __name__ == "__main__":
    app.run(debug=True, port=5002)
