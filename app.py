from flask import Flask, render_template, request, redirect, url_for, flash, g
from database import get_db_connection, init_db
from datetime import date
from os import environ
from secrets import token_hex
from sqlite3 import IntegrityError

app = Flask(__name__)
app.secret_key = environ.get("SECRET_KEY") or token_hex(32)

init_db()

SQLITE_MAX_ID = 2**63 - 1


def request_db():
    if "db" not in g:
        g.db = get_db_connection()
    return g.db


@app.teardown_appcontext
def close_request_db(_error):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


# ================================
# DASHBOARD
# ================================

@app.route("/")
def index():
    conn = request_db()

    total_books = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM books WHERE archived = 0"
    ).fetchone()[0]

    available_books = conn.execute(
        "SELECT COALESCE(SUM(available), 0) FROM books WHERE archived = 0"
    ).fetchone()[0]

    total_students = conn.execute(
        "SELECT COUNT(*) FROM students WHERE archived = 0"
    ).fetchone()[0]

    active_issues = conn.execute(
        "SELECT COUNT(*) FROM issues WHERE return_date IS NULL AND stolen_report_id IS NULL"
    ).fetchone()[0]

    recent_issues = conn.execute("""
        SELECT
            issues.id,
            books.title AS book_title,
            students.name AS student_name,
            students.roll_number,
            issues.issue_date,
            issues.return_date,
            CASE
                WHEN issues.stolen_report_id IS NOT NULL THEN 'Stolen'
                WHEN issues.return_date IS NOT NULL THEN 'Returned'
                ELSE 'Issued'
            END AS status
        FROM issues
        JOIN books ON issues.book_id = books.id
        JOIN students ON issues.student_id = students.id
        ORDER BY issues.id DESC
        LIMIT 10
    """).fetchall()


    return render_template(
        "index.html",
        total_books=total_books,
        available_books=available_books,
        total_students=total_students,
        active_issues=active_issues,
        recent_issues=recent_issues
    )


# ================================
# BOOKS
# ================================

@app.route("/books", methods=["GET", "POST"])
def books():
    conn = request_db()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        book_number = request.form.get("book_number", "").strip()
        category = request.form.get("category", "").strip()

        try:
            quantity = int(request.form.get("quantity", 0))
        except ValueError:
            quantity = 0

        if not title or not author or not 1 <= quantity <= 2_147_483_647:
            flash("Please enter valid book details.", "error")
        else:
            conn.execute("""
                INSERT INTO books
                (title, author, book_number, category, quantity, available)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (title, author, book_number, category, quantity, quantity))

            conn.commit()
            flash("Book added successfully!", "success")

        return redirect(url_for("books"))

    search_query = request.args.get("search", "").strip()

    book_list = conn.execute("""
        SELECT * FROM books
        WHERE archived = 0
          AND (title LIKE ? OR author LIKE ? OR book_number LIKE ? OR category LIKE ?)
        ORDER BY id DESC
    """, (f"%{search_query}%",) * 4).fetchall()


    return render_template(
        "books.html",
        books=book_list,
        search_query=search_query
    )


# ================================
# EDIT BOOK
# ================================

@app.route(f"/edit_book/<int(min=1,max={SQLITE_MAX_ID}):book_id>", methods=["GET", "POST"])
def edit_book(book_id):
    conn = request_db()

    if request.method == "POST":
        conn.execute("BEGIN IMMEDIATE")

    book = conn.execute(
        """
        SELECT books.*, (
            SELECT COUNT(*) FROM issues WHERE book_id = books.id AND return_date IS NULL AND stolen_report_id IS NULL
        ) AS issued_count
        FROM books WHERE id = ? AND archived = 0
        """, (book_id,)
    ).fetchone()

    if not book:
        flash("Book not found.", "error")
        return redirect(url_for("books"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        book_number = request.form.get("book_number", "").strip()
        category = request.form.get("category", "").strip()

        try:
            quantity = int(request.form.get("quantity", ""))
        except ValueError:
            quantity = -1

        issued_count = book["issued_count"]

        if not title or not author or not issued_count <= quantity <= 2_147_483_647:
            flash("Enter a title, author and a valid quantity that covers all outstanding loans.", "error")
            return render_template("edit_book.html", book={**dict(book), "title": title, "author": author,
                                         "book_number": book_number, "category": category,
                                         "quantity": request.form.get("quantity", "")},
                                   minimum_quantity=issued_count), 400
        else:
            available = quantity - issued_count

            conn.execute("""
                UPDATE books
                SET title = ?, author = ?, book_number = ?,
                    category = ?, quantity = ?, available = ?
                WHERE id = ?
            """, (title, author, book_number, category, quantity, available, book_id))

            conn.commit()
            flash("Book updated successfully!", "success")

        return redirect(url_for("books"))

    return render_template(
        "edit_book.html", book=book,
        minimum_quantity=book["issued_count"]
    )


# ================================
# DELETE BOOK
# ================================

@app.route(f"/delete_book/<int(min=1,max={SQLITE_MAX_ID}):book_id>", methods=["POST"])
def delete_book(book_id):
    conn = request_db()

    conn.execute("BEGIN IMMEDIATE")
    active_issue = conn.execute(
        "SELECT 1 FROM issues WHERE book_id = ? AND return_date IS NULL AND stolen_report_id IS NULL", (book_id,)
    ).fetchone()

    if active_issue:
        flash("Return all outstanding copies before archiving this book.", "error")
    elif conn.execute(
        "UPDATE books SET archived = 1 WHERE id = ? AND archived = 0", (book_id,)
    ).rowcount:
        conn.commit()
        flash("Book archived. Its borrowing history is still available.", "success")
    else:
        flash("Book not found.", "error")

    return redirect(url_for("books"))


# ================================
# STUDENTS
# ================================

@app.route("/students", methods=["GET", "POST"])
def students():
    conn = request_db()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        roll_number = request.form.get("roll_number", "").strip()
        department = request.form.get("department", "").strip()
        email = request.form.get("email", "").strip()

        if not name or not roll_number:
            flash("Name and roll number are required.", "error")
        else:
            try:
                result = conn.execute("""
                    INSERT INTO students (name, roll_number, department, email)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(roll_number) DO UPDATE SET
                        name = excluded.name, department = excluded.department,
                        email = excluded.email, archived = 0
                    WHERE students.archived = 1
                """, (name, roll_number, department, email))

                if result.rowcount:
                    conn.commit()
                    flash("Student registered successfully.", "success")
                else:
                    flash("This roll number is already registered.", "error")

            except IntegrityError:
                flash("This roll number is already registered.", "error")

        return redirect(url_for("students"))

    search_query = request.args.get("search", "").strip()
    student_list = conn.execute("""
        SELECT * FROM students
        WHERE archived = 0 AND (name LIKE ? OR roll_number LIKE ? OR department LIKE ?)
        ORDER BY id DESC
    """, (f"%{search_query}%",) * 3).fetchall()

    return render_template("students.html", students=student_list, search_query=search_query)


# ================================
# DELETE STUDENT
# ================================

@app.route(f"/delete_student/<int(min=1,max={SQLITE_MAX_ID}):student_id>", methods=["POST"])
def delete_student(student_id):
    conn = request_db()

    conn.execute("BEGIN IMMEDIATE")
    active_issue = conn.execute(
        "SELECT 1 FROM issues WHERE student_id = ? AND return_date IS NULL AND stolen_report_id IS NULL", (student_id,)
    ).fetchone()

    if active_issue:
        flash("This student must return all outstanding books before archiving.", "error")
    elif conn.execute(
        "UPDATE students SET archived = 1 WHERE id = ? AND archived = 0", (student_id,)
    ).rowcount:
        conn.commit()
        flash("Student archived. Their borrowing history is still available.", "success")
    else:
        flash("Student not found.", "error")

    return redirect(url_for("students"))


# ================================
# ISSUE AND RETURN
# ================================

@app.route("/issue", methods=["GET", "POST"])
def issue():
    conn = request_db()

    if request.method == "POST":
        book_id = request.form.get("book_id", type=int)
        student_id = request.form.get("student_id", type=int)

        if any(value is None or not 1 <= value <= SQLITE_MAX_ID for value in (book_id, student_id)):
            flash("Select an available book and a registered student.", "error")
            return redirect(url_for("issue"))

        conn.execute("BEGIN IMMEDIATE")
        book = conn.execute(
            "SELECT * FROM books WHERE id = ? AND archived = 0", (book_id,)
        ).fetchone()

        student = conn.execute(
            "SELECT * FROM students WHERE id = ? AND archived = 0", (student_id,)
        ).fetchone()

        if book and student and book["available"] > 0:
            conn.execute("""
                INSERT INTO issues (book_id, student_id, issue_date)
                VALUES (?, ?, ?)
            """, (book_id, student_id, str(date.today())))

            conn.execute("""
                UPDATE books
                SET available = available - 1
                WHERE id = ?
            """, (book_id,))

            conn.commit()
            flash("Book issued successfully!", "success")
        else:
            flash("Invalid student or book unavailable.", "error")

        return redirect(url_for("issue"))

    book_list = conn.execute("""
        SELECT * FROM books WHERE available > 0 AND archived = 0
        ORDER BY title
    """).fetchall()

    student_list = conn.execute("""
        SELECT * FROM students WHERE archived = 0 ORDER BY name
    """).fetchall()

    records = conn.execute("""
        SELECT
            issues.id,
            books.title AS book_title,
            books.book_number,
            issues.stolen_report_id,
            students.name AS student_name,
            students.roll_number,
            issues.issue_date,
            issues.return_date,
            CASE
                WHEN issues.stolen_report_id IS NOT NULL THEN 'Stolen'
                WHEN issues.return_date IS NOT NULL THEN 'Returned'
                ELSE 'Issued'
            END AS status
        FROM issues
        JOIN books ON issues.book_id = books.id
        JOIN students ON issues.student_id = students.id
        ORDER BY issues.id DESC
    """).fetchall()


    return render_template(
        "issue.html",
        books=book_list,
        students=student_list,
        records=records
    )


# ================================
# RETURN BOOK
# ================================

@app.route(f"/return/<int(min=1,max={SQLITE_MAX_ID}):issue_id>", methods=["POST"])
def return_book(issue_id):
    conn = request_db()

    conn.execute("BEGIN IMMEDIATE")
    issue_record = conn.execute("""
        SELECT book_id FROM issues
        WHERE id = ? AND return_date IS NULL AND stolen_report_id IS NULL
    """, (issue_id,)).fetchone()

    if issue_record:
        conn.execute("""
            UPDATE issues
            SET return_date = ?
            WHERE id = ?
        """, (str(date.today()), issue_id))

        conn.execute("""
            UPDATE books
            SET available = MAX(0, quantity - (
                SELECT COUNT(*) FROM issues WHERE book_id = books.id AND return_date IS NULL AND stolen_report_id IS NULL
            ))
            WHERE id = ?
        """, (issue_record["book_id"],))

        conn.commit()
        flash("Book returned successfully!", "success")
    else:
        flash("This borrowing record is no longer open.", "error")

    return redirect(url_for("issue"))


@app.post(f"/issue/<int(min=1,max={SQLITE_MAX_ID}):issue_id>/stolen")
def report_stolen(issue_id):
    conn = request_db()
    conn.execute("BEGIN IMMEDIATE")
    issue_record = conn.execute("""
        SELECT book_id FROM issues
        WHERE id = ? AND return_date IS NULL AND stolen_report_id IS NULL
    """, (issue_id,)).fetchone()

    if issue_record is None:
        flash("This borrowing record is no longer open.", "error")
        return redirect(url_for("issue"))

    book_id = issue_record["book_id"]
    report = conn.execute("""
        INSERT INTO book_reports (book_id, kind, details, reported_on)
        VALUES (?, 'stolen', ?, ?)
    """, (book_id, f"Borrowed copy reported stolen (loan #{issue_id}).", date.today().isoformat()))
    conn.execute(
        "UPDATE issues SET stolen_report_id = ? WHERE id = ?",
        (report.lastrowid, issue_id)
    )
    conn.execute(
        "UPDATE books SET quantity = MAX(0, quantity - 1) WHERE id = ?",
        (book_id,)
    )
    conn.commit()
    flash("Book reported stolen. The loan was closed and inventory was updated.", "success")
    return redirect(url_for("issue"))


@app.route("/support", methods=["GET", "POST"])
def support():
    conn = request_db()
    report_types = {"lost": "Lost", "stolen": "Stolen", "damaged": "Damaged"}
    form = {"book_id": None, "kind": "", "details": ""}
    status = 200

    if request.method == "POST":
        form = {
            "book_id": request.form.get("book_id", type=int),
            "kind": request.form.get("kind", ""),
            "details": request.form.get("details", "").strip(),
        }
        book_id = form["book_id"]
        if book_id is None or not 1 <= book_id <= SQLITE_MAX_ID:
            flash("Select a book from the catalog.", "error")
        elif form["kind"] not in report_types:
            flash("Select Lost, Stolen, or Damaged.", "error")
        elif not 1 <= len(form["details"]) <= 2000:
            flash("Enter a description of up to 2,000 characters.", "error")
        else:
            result = conn.execute("""
                INSERT INTO book_reports (book_id, kind, details, reported_on)
                SELECT id, ?, ?, ? FROM books WHERE id = ? AND archived = 0
            """, (form["kind"], form["details"], date.today().isoformat(), book_id))
            if result.rowcount:
                conn.commit()
                flash("Book report submitted.", "success")
                return redirect(url_for("support"))
            conn.rollback()
            flash("Select a book from the catalog.", "error")
        status = 400

    catalog = conn.execute("""
        SELECT id, title, author, book_number FROM books
        WHERE archived = 0 ORDER BY title COLLATE NOCASE, id
    """).fetchall()
    reports = conn.execute("""
        SELECT book_reports.*, books.title, books.book_number
        FROM book_reports JOIN books ON books.id = book_reports.book_id
        ORDER BY book_reports.resolved_on IS NOT NULL, book_reports.id DESC
    """).fetchall()
    return render_template(
        "support.html", catalog=catalog, reports=reports, report_types=report_types, form=form
    ), status


@app.post(f"/support/<int(min=1,max={SQLITE_MAX_ID}):report_id>/resolve")
def resolve_report(report_id):
    conn = request_db()
    result = conn.execute("""
        UPDATE book_reports SET resolved_on = ?
        WHERE id = ? AND resolved_on IS NULL
    """, (date.today().isoformat(), report_id))
    conn.commit()
    if result.rowcount:
        flash("Book report marked resolved.", "success")
    else:
        flash("This report is already resolved or could not be found.", "error")
    return redirect(url_for("support"))


# ================================
# RUN APPLICATION
# ================================

if __name__ == "__main__":
    app.run(port=5002)
