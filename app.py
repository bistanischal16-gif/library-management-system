
from flask import Flask, render_template, request, redirect, url_for, flash
from database import get_db_connection, init_db
from datetime import date

app = Flask(__name__)
app.secret_key = "library-management-secret-key"

init_db()


# ================================
# DASHBOARD
# ================================

@app.route("/")
def index():
    conn = get_db_connection()

    total_books = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM books"
    ).fetchone()[0]

    available_books = conn.execute(
        "SELECT COALESCE(SUM(available), 0) FROM books"
    ).fetchone()[0]

    total_students = conn.execute(
        "SELECT COUNT(*) FROM students"
    ).fetchone()[0]

    active_issues = conn.execute(
        "SELECT COUNT(*) FROM issues WHERE return_date IS NULL"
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
                WHEN issues.return_date IS NULL THEN 'Issued'
                ELSE 'Returned'
            END AS status
        FROM issues
        JOIN books ON issues.book_id = books.id
        JOIN students ON issues.student_id = students.id
        ORDER BY issues.id DESC
        LIMIT 10
    """).fetchall()

    conn.close()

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
    conn = get_db_connection()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        book_number = request.form.get("book_number", "").strip()
        category = request.form.get("category", "").strip()

        try:
            quantity = int(request.form.get("quantity", 0))
        except ValueError:
            quantity = 0

        if not title or not author or quantity < 1:
            flash("Please enter valid book details.", "error")
        else:
            conn.execute("""
                INSERT INTO books
                (title, author, book_number, category, quantity, available)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (title, author, book_number, category, quantity, quantity))

            conn.commit()
            flash("Book added successfully!", "success")

        conn.close()
        return redirect(url_for("books"))

    search_query = request.args.get("search", "").strip()

    book_list = conn.execute("""
        SELECT * FROM books
        WHERE title LIKE ? OR author LIKE ?
        ORDER BY id DESC
    """, (f"%{search_query}%", f"%{search_query}%")).fetchall()

    conn.close()

    return render_template(
        "books.html",
        books=book_list,
        search_query=search_query
    )


# ================================
# EDIT BOOK
# ================================

@app.route("/edit_book/<int:book_id>", methods=["GET", "POST"])
def edit_book(book_id):
    conn = get_db_connection()

    book = conn.execute(
        "SELECT * FROM books WHERE id = ?", (book_id,)
    ).fetchone()

    if not book:
        conn.close()
        flash("Book not found.", "error")
        return redirect(url_for("books"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        book_number = request.form.get("book_number", "").strip()
        category = request.form.get("category", "").strip()

        try:
            quantity = int(request.form.get("quantity", 0))
        except ValueError:
            quantity = 0

        issued_count = book["quantity"] - book["available"]

        if not title or not author or quantity < issued_count:
            flash("Invalid details or quantity is below books already issued.", "error")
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

        conn.close()
        return redirect(url_for("books"))

    conn.close()
    flash("Use the edit form to update book details.", "info")
    return redirect(url_for("books"))


# ================================
# DELETE BOOK
# ================================

@app.route("/delete_book/<int:book_id>", methods=["POST"])
def delete_book(book_id):
    conn = get_db_connection()

    active_issue = conn.execute("""
        SELECT id FROM issues
        WHERE book_id = ? AND return_date IS NULL
    """, (book_id,)).fetchone()

    if active_issue:
        flash("Cannot delete a book that is currently issued.", "error")
    else:
        conn.execute("DELETE FROM issues WHERE book_id = ?", (book_id,))
        conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
        conn.commit()
        flash("Book deleted successfully!", "success")

    conn.close()
    return redirect(url_for("books"))


# ================================
# STUDENTS
# ================================

@app.route("/students", methods=["GET", "POST"])
def students():
    conn = get_db_connection()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        roll_number = request.form.get("roll_number", "").strip()
        department = request.form.get("department", "").strip()
        email = request.form.get("email", "").strip()

        if not name or not roll_number:
            flash("Name and roll number are required.", "error")
        else:
            try:
                conn.execute("""
                    INSERT INTO students
                    (name, roll_number, department, email)
                    VALUES (?, ?, ?, ?)
                """, (name, roll_number, department, email))

                conn.commit()
                flash("Student registered successfully!", "success")

            except Exception:
                flash("This roll number is already registered.", "error")

        conn.close()
        return redirect(url_for("students"))

    student_list = conn.execute(
        "SELECT * FROM students ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template("students.html", students=student_list)


# ================================
# DELETE STUDENT
# ================================

@app.route("/delete_student/<int:student_id>", methods=["POST"])
def delete_student(student_id):
    conn = get_db_connection()

    active_issue = conn.execute("""
        SELECT id FROM issues
        WHERE student_id = ? AND return_date IS NULL
    """, (student_id,)).fetchone()

    if active_issue:
        flash("Cannot delete a student with active borrowed books.", "error")
    else:
        conn.execute("DELETE FROM issues WHERE student_id = ?", (student_id,))
        conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
        conn.commit()
        flash("Student deleted successfully!", "success")

    conn.close()
    return redirect(url_for("students"))


# ================================
# ISSUE AND RETURN
# ================================

@app.route("/issue", methods=["GET", "POST"])
def issue():
    conn = get_db_connection()

    if request.method == "POST":
        book_id = request.form.get("book_id")
        student_id = request.form.get("student_id")

        book = conn.execute(
            "SELECT * FROM books WHERE id = ?", (book_id,)
        ).fetchone()

        student = conn.execute(
            "SELECT * FROM students WHERE id = ?", (student_id,)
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

        conn.close()
        return redirect(url_for("issue"))

    book_list = conn.execute("""
        SELECT * FROM books WHERE available > 0
        ORDER BY title
    """).fetchall()

    student_list = conn.execute("""
        SELECT * FROM students ORDER BY name
    """).fetchall()

    records = conn.execute("""
        SELECT
            issues.id,
            books.title AS book_title,
            books.book_number,
            students.name AS student_name,
            students.roll_number,
            issues.issue_date,
            issues.return_date,
            CASE
                WHEN issues.return_date IS NULL THEN 'Issued'
                ELSE 'Returned'
            END AS status
        FROM issues
        JOIN books ON issues.book_id = books.id
        JOIN students ON issues.student_id = students.id
        ORDER BY issues.id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "issue.html",
        books=book_list,
        students=student_list,
        records=records
    )


# ================================
# RETURN BOOK
# ================================

@app.route("/return/<int:issue_id>", methods=["POST"])
def return_book(issue_id):
    conn = get_db_connection()

    issue_record = conn.execute("""
        SELECT book_id FROM issues
        WHERE id = ? AND return_date IS NULL
    """, (issue_id,)).fetchone()

    if issue_record:
        conn.execute("""
            UPDATE issues
            SET return_date = ?
            WHERE id = ?
        """, (str(date.today()), issue_id))

        conn.execute("""
            UPDATE books
            SET available = available + 1
            WHERE id = ?
        """, (issue_record["book_id"],))

        conn.commit()
        flash("Book returned successfully!", "success")
    else:
        flash("Issue record not found or book already returned.", "error")

    conn.close()
    return redirect(url_for("issue"))


# ================================
# RUN APPLICATION
# ================================

if __name__ == "__main__":
    app.run(debug=True, port=5002)

from flask import Flask, render_template, request, redirect, url_for, flash
from database import get_db_connection, init_db
from datetime import date

app = Flask(__name__)
app.secret_key = "library-management-secret-key"

init_db()


# ================================
# DASHBOARD
# ================================

@app.route("/")
def index():
    conn = get_db_connection()

    total_books = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM books"
    ).fetchone()[0]

    available_books = conn.execute(
        "SELECT COALESCE(SUM(available), 0) FROM books"
    ).fetchone()[0]

    total_students = conn.execute(
        "SELECT COUNT(*) FROM students"
    ).fetchone()[0]

    active_issues = conn.execute(
        "SELECT COUNT(*) FROM issues WHERE return_date IS NULL"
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
                WHEN issues.return_date IS NULL THEN 'Issued'
                ELSE 'Returned'
            END AS status
        FROM issues
        JOIN books ON issues.book_id = books.id
        JOIN students ON issues.student_id = students.id
        ORDER BY issues.id DESC
        LIMIT 10
    """).fetchall()

    conn.close()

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
    conn = get_db_connection()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        book_number = request.form.get("book_number", "").strip()
        category = request.form.get("category", "").strip()

        try:
            quantity = int(request.form.get("quantity", 0))
        except ValueError:
            quantity = 0

        if not title or not author or quantity < 1:
            flash("Please enter valid book details.", "error")
        else:
            conn.execute("""
                INSERT INTO books
                (title, author, book_number, category, quantity, available)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (title, author, book_number, category, quantity, quantity))

            conn.commit()
            flash("Book added successfully!", "success")

        conn.close()
        return redirect(url_for("books"))

    search_query = request.args.get("search", "").strip()

    book_list = conn.execute("""
        SELECT * FROM books
        WHERE title LIKE ? OR author LIKE ?
        ORDER BY id DESC
    """, (f"%{search_query}%", f"%{search_query}%")).fetchall()

    conn.close()

    return render_template(
        "books.html",
        books=book_list,
        search_query=search_query
    )


# ================================
# EDIT BOOK
# ================================

@app.route("/edit_book/<int:book_id>", methods=["GET", "POST"])
def edit_book(book_id):
    conn = get_db_connection()

    book = conn.execute(
        "SELECT * FROM books WHERE id = ?", (book_id,)
    ).fetchone()

    if not book:
        conn.close()
        flash("Book not found.", "error")
        return redirect(url_for("books"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        book_number = request.form.get("book_number", "").strip()
        category = request.form.get("category", "").strip()

        try:
            quantity = int(request.form.get("quantity", 0))
        except ValueError:
            quantity = 0

        issued_count = book["quantity"] - book["available"]

        if not title or not author or quantity < issued_count:
            flash("Invalid details or quantity is below books already issued.", "error")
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

        conn.close()
        return redirect(url_for("books"))

    conn.close()
    flash("Use the edit form to update book details.", "info")
    return redirect(url_for("books"))


# ================================
# DELETE BOOK
# ================================

@app.route("/delete_book/<int:book_id>", methods=["POST"])
def delete_book(book_id):
    conn = get_db_connection()

    active_issue = conn.execute("""
        SELECT id FROM issues
        WHERE book_id = ? AND return_date IS NULL
    """, (book_id,)).fetchone()

    if active_issue:
        flash("Cannot delete a book that is currently issued.", "error")
    else:
        conn.execute("DELETE FROM issues WHERE book_id = ?", (book_id,))
        conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
        conn.commit()
        flash("Book deleted successfully!", "success")

    conn.close()
    return redirect(url_for("books"))


# ================================
# STUDENTS
# ================================

@app.route("/students", methods=["GET", "POST"])
def students():
    conn = get_db_connection()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        roll_number = request.form.get("roll_number", "").strip()
        department = request.form.get("department", "").strip()
        email = request.form.get("email", "").strip()

        if not name or not roll_number:
            flash("Name and roll number are required.", "error")
        else:
            try:
                conn.execute("""
                    INSERT INTO students
                    (name, roll_number, department, email)
                    VALUES (?, ?, ?, ?)
                """, (name, roll_number, department, email))

                conn.commit()
                flash("Student registered successfully!", "success")

            except Exception:
                flash("This roll number is already registered.", "error")

        conn.close()
        return redirect(url_for("students"))

    student_list = conn.execute(
        "SELECT * FROM students ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template("students.html", students=student_list)


# ================================
# DELETE STUDENT
# ================================

@app.route("/delete_student/<int:student_id>", methods=["POST"])
def delete_student(student_id):
    conn = get_db_connection()

    active_issue = conn.execute("""
        SELECT id FROM issues
        WHERE student_id = ? AND return_date IS NULL
    """, (student_id,)).fetchone()

    if active_issue:
        flash("Cannot delete a student with active borrowed books.", "error")
    else:
        conn.execute("DELETE FROM issues WHERE student_id = ?", (student_id,))
        conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
        conn.commit()
        flash("Student deleted successfully!", "success")

    conn.close()
    return redirect(url_for("students"))


# ================================
# ISSUE AND RETURN
# ================================

@app.route("/issue", methods=["GET", "POST"])
def issue():
    conn = get_db_connection()

    if request.method == "POST":
        book_id = request.form.get("book_id")
        student_id = request.form.get("student_id")

        book = conn.execute(
            "SELECT * FROM books WHERE id = ?", (book_id,)
        ).fetchone()

        student = conn.execute(
            "SELECT * FROM students WHERE id = ?", (student_id,)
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

        conn.close()
        return redirect(url_for("issue"))

    book_list = conn.execute("""
        SELECT * FROM books WHERE available > 0
        ORDER BY title
    """).fetchall()

    student_list = conn.execute("""
        SELECT * FROM students ORDER BY name
    """).fetchall()

    records = conn.execute("""
        SELECT
            issues.id,
            books.title AS book_title,
            books.book_number,
            students.name AS student_name,
            students.roll_number,
            issues.issue_date,
            issues.return_date,
            CASE
                WHEN issues.return_date IS NULL THEN 'Issued'
                ELSE 'Returned'
            END AS status
        FROM issues
        JOIN books ON issues.book_id = books.id
        JOIN students ON issues.student_id = students.id
        ORDER BY issues.id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "issue.html",
        books=book_list,
        students=student_list,
        records=records
    )


# ================================
# RETURN BOOK
# ================================

@app.route("/return/<int:issue_id>", methods=["POST"])
def return_book(issue_id):
    conn = get_db_connection()

    issue_record = conn.execute("""
        SELECT book_id FROM issues
        WHERE id = ? AND return_date IS NULL
    """, (issue_id,)).fetchone()

    if issue_record:
        conn.execute("""
            UPDATE issues
            SET return_date = ?
            WHERE id = ?
        """, (str(date.today()), issue_id))

        conn.execute("""
            UPDATE books
            SET available = available + 1
            WHERE id = ?
        """, (issue_record["book_id"],))

        conn.commit()
        flash("Book returned successfully!", "success")
    else:
        flash("Issue record not found or book already returned.", "error")

    conn.close()
    return redirect(url_for("issue"))


# ================================
# RUN APPLICATION
# ================================

if __name__ == "__main__":
    app.run(debug=True, port=5002)

from flask import Flask, render_template, request, redirect, url_for, flash
from database import get_db_connection, init_db
from datetime import date

app = Flask(__name__)
app.secret_key = "library-management-secret-key"

init_db()


# ================================
# DASHBOARD
# ================================

@app.route("/")
def index():
    conn = get_db_connection()

    total_books = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM books"
    ).fetchone()[0]

    available_books = conn.execute(
        "SELECT COALESCE(SUM(available), 0) FROM books"
    ).fetchone()[0]

    total_students = conn.execute(
        "SELECT COUNT(*) FROM students"
    ).fetchone()[0]

    active_issues = conn.execute(
        "SELECT COUNT(*) FROM issues WHERE return_date IS NULL"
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
                WHEN issues.return_date IS NULL THEN 'Issued'
                ELSE 'Returned'
            END AS status
        FROM issues
        JOIN books ON issues.book_id = books.id
        JOIN students ON issues.student_id = students.id
        ORDER BY issues.id DESC
        LIMIT 10
    """).fetchall()

    conn.close()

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
    conn = get_db_connection()

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        book_number = request.form.get("book_number", "").strip()
        category = request.form.get("category", "").strip()

        try:
            quantity = int(request.form.get("quantity", 0))
        except ValueError:
            quantity = 0

        if not title or not author or quantity < 1:
            flash("Please enter valid book details.", "error")
        else:
            conn.execute("""
                INSERT INTO books
                (title, author, book_number, category, quantity, available)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (title, author, book_number, category, quantity, quantity))

            conn.commit()
            flash("Book added successfully!", "success")

        conn.close()
        return redirect(url_for("books"))

    search_query = request.args.get("search", "").strip()

    book_list = conn.execute("""
        SELECT * FROM books
        WHERE title LIKE ? OR author LIKE ?
        ORDER BY id DESC
    """, (f"%{search_query}%", f"%{search_query}%")).fetchall()

    conn.close()

    return render_template(
        "books.html",
        books=book_list,
        search_query=search_query
    )


# ================================
# EDIT BOOK
# ================================

@app.route("/edit_book/<int:book_id>", methods=["GET", "POST"])
def edit_book(book_id):
    conn = get_db_connection()

    book = conn.execute(
        "SELECT * FROM books WHERE id = ?", (book_id,)
    ).fetchone()

    if not book:
        conn.close()
        flash("Book not found.", "error")
        return redirect(url_for("books"))

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        author = request.form.get("author", "").strip()
        book_number = request.form.get("book_number", "").strip()
        category = request.form.get("category", "").strip()

        try:
            quantity = int(request.form.get("quantity", 0))
        except ValueError:
            quantity = 0

        issued_count = book["quantity"] - book["available"]

        if not title or not author or quantity < issued_count:
            flash("Invalid details or quantity is below books already issued.", "error")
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

        conn.close()
        return redirect(url_for("books"))

    conn.close()
    flash("Use the edit form to update book details.", "info")
    return redirect(url_for("books"))


# ================================
# DELETE BOOK
# ================================

@app.route("/delete_book/<int:book_id>", methods=["POST"])
def delete_book(book_id):
    conn = get_db_connection()

    active_issue = conn.execute("""
        SELECT id FROM issues
        WHERE book_id = ? AND return_date IS NULL
    """, (book_id,)).fetchone()

    if active_issue:
        flash("Cannot delete a book that is currently issued.", "error")
    else:
        conn.execute("DELETE FROM issues WHERE book_id = ?", (book_id,))
        conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
        conn.commit()
        flash("Book deleted successfully!", "success")

    conn.close()
    return redirect(url_for("books"))


# ================================
# STUDENTS
# ================================

@app.route("/students", methods=["GET", "POST"])
def students():
    conn = get_db_connection()

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        roll_number = request.form.get("roll_number", "").strip()
        department = request.form.get("department", "").strip()
        email = request.form.get("email", "").strip()

        if not name or not roll_number:
            flash("Name and roll number are required.", "error")
        else:
            try:
                conn.execute("""
                    INSERT INTO students
                    (name, roll_number, department, email)
                    VALUES (?, ?, ?, ?)
                """, (name, roll_number, department, email))

                conn.commit()
                flash("Student registered successfully!", "success")

            except Exception:
                flash("This roll number is already registered.", "error")

        conn.close()
        return redirect(url_for("students"))

    student_list = conn.execute(
        "SELECT * FROM students ORDER BY id DESC"
    ).fetchall()

    conn.close()

    return render_template("students.html", students=student_list)


# ================================
# DELETE STUDENT
# ================================

@app.route("/delete_student/<int:student_id>", methods=["POST"])
def delete_student(student_id):
    conn = get_db_connection()

    active_issue = conn.execute("""
        SELECT id FROM issues
        WHERE student_id = ? AND return_date IS NULL
    """, (student_id,)).fetchone()

    if active_issue:
        flash("Cannot delete a student with active borrowed books.", "error")
    else:
        conn.execute("DELETE FROM issues WHERE student_id = ?", (student_id,))
        conn.execute("DELETE FROM students WHERE id = ?", (student_id,))
        conn.commit()
        flash("Student deleted successfully!", "success")

    conn.close()
    return redirect(url_for("students"))


# ================================
# ISSUE AND RETURN
# ================================

@app.route("/issue", methods=["GET", "POST"])
def issue():
    conn = get_db_connection()

    if request.method == "POST":
        book_id = request.form.get("book_id")
        student_id = request.form.get("student_id")

        book = conn.execute(
            "SELECT * FROM books WHERE id = ?", (book_id,)
        ).fetchone()

        student = conn.execute(
            "SELECT * FROM students WHERE id = ?", (student_id,)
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

        conn.close()
        return redirect(url_for("issue"))

    book_list = conn.execute("""
        SELECT * FROM books WHERE available > 0
        ORDER BY title
    """).fetchall()

    student_list = conn.execute("""
        SELECT * FROM students ORDER BY name
    """).fetchall()

    records = conn.execute("""
        SELECT
            issues.id,
            books.title AS book_title,
            books.book_number,
            students.name AS student_name,
            students.roll_number,
            issues.issue_date,
            issues.return_date,
            CASE
                WHEN issues.return_date IS NULL THEN 'Issued'
                ELSE 'Returned'
            END AS status
        FROM issues
        JOIN books ON issues.book_id = books.id
        JOIN students ON issues.student_id = students.id
        ORDER BY issues.id DESC
    """).fetchall()

    conn.close()

    return render_template(
        "issue.html",
        books=book_list,
        students=student_list,
        records=records
    )


# ================================
# RETURN BOOK
# ================================

@app.route("/return/<int:issue_id>", methods=["POST"])
def return_book(issue_id):
    conn = get_db_connection()

    issue_record = conn.execute("""
        SELECT book_id FROM issues
        WHERE id = ? AND return_date IS NULL
    """, (issue_id,)).fetchone()

    if issue_record:
        conn.execute("""
            UPDATE issues
            SET return_date = ?
            WHERE id = ?
        """, (str(date.today()), issue_id))

        conn.execute("""
            UPDATE books
            SET available = available + 1
            WHERE id = ?
        """, (issue_record["book_id"],))

        conn.commit()
        flash("Book returned successfully!", "success")
    else:
        flash("Issue record not found or book already returned.", "error")

    conn.close()
    return redirect(url_for("issue"))


# ================================
# RUN APPLICATION
# ================================

if __name__ == "__main__":
    app.run(debug=True, port=5002)
