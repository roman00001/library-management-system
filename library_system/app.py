"""
Romans Library — Library Management System
Pure Flask + SQLite3 + Werkzeug (no extra dependencies)
"""
import sqlite3
import os
import csv
import io
import secrets
from datetime import date, datetime, timedelta
from functools import wraps
from flask import (Flask, render_template, redirect, url_for, flash,
                   request, session, g, make_response, jsonify, abort)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', secrets.token_hex(32))
DATABASE = os.path.join(os.path.dirname(__file__), 'library.db')
FINE_PER_DAY = 5.0
LOAN_DAYS = 14

# ─── Database ─────────────────────────────────────────────────────────────────

def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

@app.teardown_appcontext
def close_db(e=None):
    db = g.pop('db', None)
    if db:
        db.close()

def query(sql, args=(), one=False):
    cur = get_db().execute(sql, args)
    rv = cur.fetchall()
    return (rv[0] if rv else None) if one else rv

def execute(sql, args=()):
    db = get_db()
    cur = db.execute(sql, args)
    db.commit()
    return cur.lastrowid

def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT DEFAULT 'student',
            is_active INTEGER DEFAULT 1,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS books (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            category TEXT NOT NULL,
            isbn TEXT UNIQUE,
            quantity INTEGER DEFAULT 1,
            available INTEGER DEFAULT 1,
            description TEXT,
            publisher TEXT,
            year INTEGER,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            book_id INTEGER NOT NULL REFERENCES books(id),
            issue_date TEXT NOT NULL,
            due_date TEXT NOT NULL,
            return_date TEXT,
            fine REAL DEFAULT 0,
            fine_paid INTEGER DEFAULT 0,
            status TEXT DEFAULT 'issued',
            notes TEXT,
            issued_by INTEGER REFERENCES users(id)
        );
    """)
    # Seed admin
    existing = db.execute("SELECT id FROM users WHERE email='admin@library.com'").fetchone()
    if not existing:
        db.execute("INSERT INTO users (name,email,password,role) VALUES (?,?,?,?)",
                   ('Library Admin', 'admin@library.com',
                    generate_password_hash('admin123'), 'admin'))
    db.commit()
    db.close()

# ─── Auth helpers ─────────────────────────────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'info')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        if session.get('role') != 'admin':
            abort(403)
        return f(*args, **kwargs)
    return decorated

@app.before_request
def load_user():
    g.user = None
    if 'user_id' in session:
        g.user = query("SELECT * FROM users WHERE id=?", (session['user_id'],), one=True)

# ─── CSRF ─────────────────────────────────────────────────────────────────────

def gen_csrf():
    if '_csrf' not in session:
        session['_csrf'] = secrets.token_hex(16)
    return session['_csrf']

def check_csrf():
    if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
        token = request.form.get('_csrf') or request.headers.get('X-CSRFToken')
        if not token or token != session.get('_csrf'):
            abort(400, 'CSRF validation failed')

@app.before_request
def csrf_protect():
    check_csrf()

@app.context_processor
def inject_csrf():
    return dict(csrf_token=gen_csrf, current_user=g.user, today=date.today())

# ─── Date helpers ─────────────────────────────────────────────────────────────

def parse_date(s):
    if not s:
        return None
    if isinstance(s, date):
        return s
    try:
        return datetime.strptime(s, '%Y-%m-%d').date()
    except:
        return None

def calc_fine(due_date_str, return_date_str=None):
    due = parse_date(due_date_str)
    check = parse_date(return_date_str) if return_date_str else date.today()
    if due and check and check > due:
        return round((check - due).days * FINE_PER_DAY, 2)
    return 0.0

def is_overdue(status, due_date_str):
    if status == 'returned':
        return False
    due = parse_date(due_date_str)
    return due and date.today() > due

def days_overdue(due_date_str):
    due = parse_date(due_date_str)
    if due and date.today() > due:
        return (date.today() - due).days
    return 0

def days_until_due(status, due_date_str):
    if status == 'returned':
        return None
    due = parse_date(due_date_str)
    if due:
        return (due - date.today()).days
    return None

# ─── Template filters ─────────────────────────────────────────────────────────

@app.template_filter('fmtdate')
def fmtdate(s, fmt='%d %b %Y'):
    d = parse_date(s)
    return d.strftime(fmt) if d else '—'

app.jinja_env.globals.update(
    is_overdue=is_overdue,
    days_overdue=days_overdue,
    days_until_due=days_until_due,
    calc_fine=calc_fine,
    parse_date=parse_date,
)

# ─── Auth routes ──────────────────────────────────────────────────────────────

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    error = None
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        user = query("SELECT * FROM users WHERE email=?", (email,), one=True)
        if user and check_password_hash(user['password'], password):
            if not user['is_active']:
                error = 'Your account has been deactivated.'
            else:
                session.clear()
                session['user_id'] = user['id']
                session['role'] = user['role']
                session['name'] = user['name']
                gen_csrf()
                flash(f"Welcome back, {user['name']}!", 'success')
                return redirect(url_for('dashboard'))
        else:
            error = 'Invalid email or password.'
    return render_template('auth/login.html', error=error)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    errors = {}
    form = {}
    if request.method == 'POST':
        form = {k: request.form.get(k, '').strip() for k in ('name','email','password','confirm')}
        if not form['name'] or len(form['name']) < 2:
            errors['name'] = 'Name must be at least 2 characters.'
        if not form['email'] or '@' not in form['email']:
            errors['email'] = 'Enter a valid email.'
        elif query("SELECT id FROM users WHERE email=?", (form['email'],), one=True):
            errors['email'] = 'Email already registered.'
        if not form['password'] or len(form['password']) < 6:
            errors['password'] = 'Password must be at least 6 characters.'
        elif form['password'] != form['confirm']:
            errors['confirm'] = 'Passwords do not match.'
        if not errors:
            execute("INSERT INTO users (name,email,password,role) VALUES (?,?,?,?)",
                    (form['name'], form['email'], generate_password_hash(form['password']), 'student'))
            flash('Registration successful! You can now log in.', 'success')
            return redirect(url_for('login'))
    return render_template('auth/register.html', errors=errors, form=form)

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

# ─── Dashboard ────────────────────────────────────────────────────────────────

@app.route('/dashboard')
@login_required
def dashboard():
    total_books = query("SELECT COUNT(*) as c FROM books", one=True)['c']
    available_books = query("SELECT COUNT(*) as c FROM books WHERE available>0", one=True)['c']
    total_users = query("SELECT COUNT(*) as c FROM users WHERE role='student'", one=True)['c']
    issued_books = query("SELECT COUNT(*) as c FROM transactions WHERE status='issued'", one=True)['c']
    today_str = date.today().isoformat()
    overdue = query("SELECT COUNT(*) as c FROM transactions WHERE status='issued' AND due_date<?", (today_str,), one=True)['c']

    recent_tx = query("""
        SELECT t.*, u.name as user_name, b.title as book_title, b.author as book_author
        FROM transactions t JOIN users u ON t.user_id=u.id JOIN books b ON t.book_id=b.id
        ORDER BY t.id DESC LIMIT 10
    """)
    overdue_tx = query("""
        SELECT t.*, u.name as user_name, b.title as book_title
        FROM transactions t JOIN users u ON t.user_id=u.id JOIN books b ON t.book_id=b.id
        WHERE t.status='issued' AND t.due_date<? ORDER BY t.due_date LIMIT 5
    """, (today_str,))
    due_soon = query("""
        SELECT t.*, u.name as user_name, b.title as book_title
        FROM transactions t JOIN users u ON t.user_id=u.id JOIN books b ON t.book_id=b.id
        WHERE t.status='issued' AND t.due_date>=? ORDER BY t.due_date LIMIT 5
    """, (today_str,))
    categories = query("SELECT category, COUNT(*) as count FROM books GROUP BY category ORDER BY count DESC")

    my_tx = []
    if session.get('role') != 'admin':
        my_tx = query("""
            SELECT t.*, b.title as book_title, b.author as book_author
            FROM transactions t JOIN books b ON t.book_id=b.id
            WHERE t.user_id=? ORDER BY t.id DESC LIMIT 5
        """, (session['user_id'],))

    return render_template('dashboard/index.html',
        total_books=total_books, available_books=available_books,
        total_users=total_users, issued_books=issued_books, overdue=overdue,
        recent_tx=recent_tx, overdue_tx=overdue_tx, due_soon=due_soon,
        categories=categories, my_tx=my_tx)

# ─── Books ────────────────────────────────────────────────────────────────────

CATEGORIES = ['Fiction','Non-Fiction','Science','Technology','History',
              'Biography','Mathematics','Literature','Philosophy','Religion','Arts','Reference','Other']

@app.route('/books')
@login_required
def books_list():
    q = request.args.get('q', '').strip()
    cat = request.args.get('category', '').strip()
    avail = request.args.get('availability', '').strip()
    page = max(1, int(request.args.get('page', 1)))
    per = 12

    sql = "SELECT * FROM books WHERE 1=1"
    args = []
    if q:
        sql += " AND (title LIKE ? OR author LIKE ? OR isbn LIKE ?)"
        args += [f'%{q}%', f'%{q}%', f'%{q}%']
    if cat:
        sql += " AND category=?"
        args.append(cat)
    if avail == 'available':
        sql += " AND available>0"
    elif avail == 'unavailable':
        sql += " AND available=0"

    total = get_db().execute(f"SELECT COUNT(*) as c FROM ({sql})", args).fetchone()['c']
    books = query(sql + f" ORDER BY title LIMIT {per} OFFSET {(page-1)*per}", args)
    pages = (total + per - 1) // per
    all_cats = [r['category'] for r in query("SELECT DISTINCT category FROM books ORDER BY category")]

    return render_template('books/index.html', books=books, q=q, cat=cat, avail=avail,
                           page=page, pages=pages, total=total, all_cats=all_cats,
                           categories=CATEGORIES)

@app.route('/books/<int:book_id>')
@login_required
def book_detail(book_id):
    book = query("SELECT * FROM books WHERE id=?", (book_id,), one=True)
    if not book:
        abort(404)
    active_tx = query("""
        SELECT t.*, u.name as user_name FROM transactions t
        JOIN users u ON t.user_id=u.id
        WHERE t.book_id=? AND t.status='issued'
    """, (book_id,))
    return render_template('books/detail.html', book=book, active_tx=active_tx)

@app.route('/books/add', methods=['GET', 'POST'])
@admin_required
def book_add():
    errors = {}
    form = {}
    if request.method == 'POST':
        form = {k: request.form.get(k, '').strip() for k in
                ('title','author','category','isbn','quantity','available','description','publisher','year')}
        if not form['title']:
            errors['title'] = 'Title is required.'
        if not form['author']:
            errors['author'] = 'Author is required.'
        if not form['category']:
            errors['category'] = 'Category is required.'
        try:
            qty = int(form['quantity'])
            if qty < 1:
                raise ValueError()
        except:
            errors['quantity'] = 'Enter a valid quantity (min 1).'
            qty = 1
        if form['isbn'] and query("SELECT id FROM books WHERE isbn=?", (form['isbn'],), one=True):
            errors['isbn'] = 'ISBN already exists.'
        if not errors:
            execute("""INSERT INTO books (title,author,category,isbn,quantity,available,description,publisher,year)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (form['title'], form['author'], form['category'],
                     form['isbn'] or None, qty, min(int(form.get('available') or qty), qty),
                     form['description'] or None, form['publisher'] or None,
                     int(form['year']) if form['year'].isdigit() else None))
            flash(f'Book "{form["title"]}" added successfully!', 'success')
            return redirect(url_for('books_list'))
    return render_template('books/form.html', title='Add Book', errors=errors,
                           form=form, categories=CATEGORIES)

@app.route('/books/<int:book_id>/edit', methods=['GET', 'POST'])
@admin_required
def book_edit(book_id):
    book = query("SELECT * FROM books WHERE id=?", (book_id,), one=True)
    if not book:
        abort(404)
    errors = {}
    form = dict(book)
    if request.method == 'POST':
        form = {k: request.form.get(k, '').strip() for k in
                ('title','author','category','isbn','quantity','description','publisher','year')}
        try:
            qty = int(form['quantity'])
            if qty < 1:
                raise ValueError()
        except:
            errors['quantity'] = 'Enter a valid quantity.'; qty = book['quantity']
        issued = book['quantity'] - book['available']
        if not errors and qty < issued:
            errors['quantity'] = f'Cannot reduce below {issued} (currently issued).'
        if not errors:
            new_avail = max(0, book['available'] + (qty - book['quantity']))
            execute("""UPDATE books SET title=?,author=?,category=?,isbn=?,quantity=?,available=?,
                       description=?,publisher=?,year=? WHERE id=?""",
                    (form['title'], form['author'], form['category'],
                     form['isbn'] or None, qty, new_avail,
                     form['description'] or None, form['publisher'] or None,
                     int(form['year']) if form['year'] and form['year'].isdigit() else None,
                     book_id))
            flash('Book updated!', 'success')
            return redirect(url_for('book_detail', book_id=book_id))
    return render_template('books/form.html', title='Edit Book', errors=errors,
                           form=form, book=book, categories=CATEGORIES)

@app.route('/books/<int:book_id>/delete', methods=['POST'])
@admin_required
def book_delete(book_id):
    book = query("SELECT * FROM books WHERE id=?", (book_id,), one=True)
    if not book:
        abort(404)
    issued = book['quantity'] - book['available']
    if issued > 0:
        flash(f'Cannot delete: {issued} copy/copies currently issued.', 'danger')
        return redirect(url_for('book_detail', book_id=book_id))
    execute("DELETE FROM transactions WHERE book_id=?", (book_id,))
    execute("DELETE FROM books WHERE id=?", (book_id,))
    flash(f'Book "{book["title"]}" deleted.', 'success')
    return redirect(url_for('books_list'))

# ─── Users ────────────────────────────────────────────────────────────────────

@app.route('/users')
@admin_required
def users_list():
    search = request.args.get('search', '').strip()
    role = request.args.get('role', '').strip()
    page = max(1, int(request.args.get('page', 1)))
    per = 15
    sql = "SELECT * FROM users WHERE 1=1"
    args = []
    if search:
        sql += " AND (name LIKE ? OR email LIKE ?)"
        args += [f'%{search}%', f'%{search}%']
    if role:
        sql += " AND role=?"
        args.append(role)
    total = get_db().execute(f"SELECT COUNT(*) as c FROM ({sql})", args).fetchone()['c']
    users = query(sql + f" ORDER BY name LIMIT {per} OFFSET {(page-1)*per}", args)
    pages = (total + per - 1) // per
    return render_template('users/index.html', users=users, search=search, role=role,
                           page=page, pages=pages, total=total)

@app.route('/users/add', methods=['GET', 'POST'])
@admin_required
def user_add():
    errors = {}
    form = {}
    if request.method == 'POST':
        form = {k: request.form.get(k, '').strip() for k in ('name','email','password','role')}
        if not form['name']:
            errors['name'] = 'Name required.'
        if not form['email'] or '@' not in form['email']:
            errors['email'] = 'Valid email required.'
        elif query("SELECT id FROM users WHERE email=?", (form['email'],), one=True):
            errors['email'] = 'Email already exists.'
        if not form['password'] or len(form['password']) < 6:
            errors['password'] = 'Password must be 6+ characters.'
        if not errors:
            execute("INSERT INTO users (name,email,password,role) VALUES (?,?,?,?)",
                    (form['name'], form['email'], generate_password_hash(form['password']),
                     form['role'] if form['role'] in ('admin','student') else 'student'))
            flash(f'User "{form["name"]}" created!', 'success')
            return redirect(url_for('users_list'))
    return render_template('users/form.html', title='Add User', errors=errors, form=form)

@app.route('/users/<int:user_id>')
@login_required
def user_detail(user_id):
    if session.get('role') != 'admin' and session.get('user_id') != user_id:
        abort(403)
    user = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)
    if not user:
        abort(404)
    txs = query("""
        SELECT t.*, b.title as book_title, b.author as book_author
        FROM transactions t JOIN books b ON t.book_id=b.id
        WHERE t.user_id=? ORDER BY t.id DESC
    """, (user_id,))
    active_count = sum(1 for t in txs if t['status'] == 'issued')
    total_fine = sum(t['fine'] for t in txs)
    unpaid_fine = sum(t['fine'] for t in txs if not t['fine_paid'] and t['fine'] > 0)
    return render_template('users/detail.html', user=user, txs=txs,
                           active_count=active_count, total_fine=total_fine,
                           unpaid_fine=unpaid_fine)

@app.route('/users/<int:user_id>/edit', methods=['GET', 'POST'])
@admin_required
def user_edit(user_id):
    user = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)
    if not user:
        abort(404)
    errors = {}
    form = dict(user)
    if request.method == 'POST':
        form = {k: request.form.get(k, '').strip() for k in ('name','email','role')}
        form['is_active'] = 1 if request.form.get('is_active') else 0
        existing = query("SELECT id FROM users WHERE email=? AND id!=?", (form['email'], user_id), one=True)
        if existing:
            errors['email'] = 'Email in use.'
        if not errors:
            execute("UPDATE users SET name=?,email=?,role=?,is_active=? WHERE id=?",
                    (form['name'], form['email'], form['role'], form['is_active'], user_id))
            flash('User updated!', 'success')
            return redirect(url_for('user_detail', user_id=user_id))
    return render_template('users/form.html', title='Edit User', errors=errors,
                           form=form, user=user)

@app.route('/users/<int:user_id>/toggle', methods=['POST'])
@admin_required
def user_toggle(user_id):
    if user_id == session['user_id']:
        flash('Cannot deactivate yourself.', 'danger')
        return redirect(url_for('user_detail', user_id=user_id))
    user = query("SELECT * FROM users WHERE id=?", (user_id,), one=True)
    new_status = 0 if user['is_active'] else 1
    execute("UPDATE users SET is_active=? WHERE id=?", (new_status, user_id))
    flash(f'User {"activated" if new_status else "deactivated"}.', 'success')
    return redirect(url_for('user_detail', user_id=user_id))

@app.route('/profile')
@login_required
def profile():
    txs = query("""
        SELECT t.*, b.title as book_title, b.author as book_author, b.category
        FROM transactions t JOIN books b ON t.book_id=b.id
        WHERE t.user_id=? ORDER BY t.id DESC
    """, (session['user_id'],))
    active_count = sum(1 for t in txs if t['status'] == 'issued')
    unpaid_fine = sum(t['fine'] for t in txs if not t['fine_paid'] and t['fine'] > 0)
    return render_template('users/profile.html', txs=txs,
                           active_count=active_count, unpaid_fine=unpaid_fine)

@app.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    errors = {}
    if request.method == 'POST':
        current = request.form.get('current_password', '')
        new_pw  = request.form.get('new_password', '').strip()
        confirm = request.form.get('confirm_password', '').strip()
        user = query("SELECT * FROM users WHERE id=?", (session['user_id'],), one=True)
        if not check_password_hash(user['password'], current):
            errors['current_password'] = 'Current password is incorrect.'
        if len(new_pw) < 6:
            errors['new_password'] = 'New password must be at least 6 characters.'
        elif new_pw != confirm:
            errors['confirm_password'] = 'Passwords do not match.'
        if not errors:
            execute("UPDATE users SET password=? WHERE id=?",
                    (generate_password_hash(new_pw), session['user_id']))
            flash('Password changed successfully!', 'success')
            return redirect(url_for('profile'))
    return render_template('users/change_password.html', errors=errors)

# ─── Transactions ─────────────────────────────────────────────────────────────

@app.route('/transactions')
@admin_required
def transactions_list():
    status = request.args.get('status', '').strip()
    search = request.args.get('search', '').strip()
    page = max(1, int(request.args.get('page', 1)))
    per = 15
    sql = """SELECT t.*, u.name as user_name, u.email as user_email,
             b.title as book_title, b.author as book_author
             FROM transactions t JOIN users u ON t.user_id=u.id JOIN books b ON t.book_id=b.id
             WHERE 1=1"""
    args = []
    if status:
        sql += " AND t.status=?"; args.append(status)
    if search:
        sql += " AND (u.name LIKE ? OR b.title LIKE ?)"; args += [f'%{search}%', f'%{search}%']
    total = get_db().execute(f"SELECT COUNT(*) as c FROM ({sql})", args).fetchone()['c']
    txs = query(sql + f" ORDER BY t.id DESC LIMIT {per} OFFSET {(page-1)*per}", args)
    pages = (total + per - 1) // per
    return render_template('transactions/index.html', txs=txs, status=status,
                           search=search, page=page, pages=pages, total=total)

@app.route('/transactions/issue', methods=['GET', 'POST'])
@admin_required
def issue_book():
    students = query("SELECT * FROM users WHERE role='student' AND is_active=1 ORDER BY name")
    avail_books = query("SELECT * FROM books WHERE available>0 ORDER BY title")
    errors = {}
    pre_user = request.args.get('user_id', '')
    pre_book = request.args.get('book_id', '')
    default_due = (date.today() + timedelta(days=LOAN_DAYS)).isoformat()

    if request.method == 'POST':
        user_id = request.form.get('user_id', '')
        book_id = request.form.get('book_id', '')
        due_date = request.form.get('due_date', '')
        notes = request.form.get('notes', '').strip()

        if not user_id:
            errors['user_id'] = 'Select a user.'
        if not book_id:
            errors['book_id'] = 'Select a book.'

        book = query("SELECT * FROM books WHERE id=?", (book_id,), one=True) if book_id else None
        if book and book['available'] < 1:
            errors['book_id'] = 'Book not available.'

        due = parse_date(due_date)
        if not due or due <= date.today():
            errors['due_date'] = 'Due date must be in the future.'

        if not errors:
            # Check duplicate
            dup = query("SELECT id FROM transactions WHERE user_id=? AND book_id=? AND status='issued'",
                        (user_id, book_id), one=True)
            if dup:
                errors['book_id'] = 'User already has this book issued.'

        if not errors:
            execute("""INSERT INTO transactions (user_id,book_id,issue_date,due_date,status,notes,issued_by)
                       VALUES (?,?,?,?,?,?,?)""",
                    (user_id, book_id, date.today().isoformat(), due_date,
                     'issued', notes or None, session['user_id']))
            execute("UPDATE books SET available=available-1 WHERE id=?", (book_id,))
            flash(f'Book issued successfully! Due: {due_date}', 'success')
            return redirect(url_for('transactions_list'))

    return render_template('transactions/issue.html', students=students,
                           avail_books=avail_books, errors=errors,
                           pre_user=pre_user, pre_book=pre_book,
                           default_due=default_due)

@app.route('/transactions/<int:tx_id>/return', methods=['GET', 'POST'])
@admin_required
def return_book(tx_id):
    tx = query("""SELECT t.*, u.name as user_name, u.email as user_email,
                  b.title as book_title, b.author as book_author
                  FROM transactions t JOIN users u ON t.user_id=u.id JOIN books b ON t.book_id=b.id
                  WHERE t.id=?""", (tx_id,), one=True)
    if not tx:
        abort(404)
    if tx['status'] == 'returned':
        flash('Book already returned.', 'warning')
        return redirect(url_for('transactions_list'))

    errors = {}
    default_return = date.today().isoformat()
    potential_fine = calc_fine(tx['due_date'])

    if request.method == 'POST':
        return_date = request.form.get('return_date', '')
        fine_paid = 1 if request.form.get('fine_paid') else 0

        ret = parse_date(return_date)
        issue = parse_date(tx['issue_date'])
        if not ret:
            errors['return_date'] = 'Enter a valid date.'
        elif issue and ret < issue:
            errors['return_date'] = 'Return date cannot be before issue date.'

        if not errors:
            fine = calc_fine(tx['due_date'], return_date)
            execute("""UPDATE transactions SET return_date=?,fine=?,fine_paid=?,status='returned'
                       WHERE id=?""", (return_date, fine, fine_paid, tx_id))
            execute("UPDATE books SET available=available+1 WHERE id=?", (tx['book_id'],))
            msg = 'Book returned successfully.'
            if fine > 0:
                msg += f' Fine: ৳{fine:.2f}' + (' (Paid)' if fine_paid else ' (Unpaid)')
            flash(msg, 'success')
            return redirect(url_for('transactions_list'))

    return render_template('transactions/return.html', tx=tx, errors=errors,
                           default_return=default_return, potential_fine=potential_fine)

@app.route('/transactions/<int:tx_id>')
@login_required
def transaction_detail(tx_id):
    tx = query("""SELECT t.*, u.name as user_name, u.email as user_email,
                  b.title as book_title, b.author as book_author, b.category as book_category,
                  i.name as issuer_name
                  FROM transactions t JOIN users u ON t.user_id=u.id JOIN books b ON t.book_id=b.id
                  LEFT JOIN users i ON t.issued_by=i.id
                  WHERE t.id=?""", (tx_id,), one=True)
    if not tx:
        abort(404)
    if session.get('role') != 'admin' and tx['user_id'] != session['user_id']:
        abort(403)
    return render_template('transactions/detail.html', tx=tx)

@app.route('/transactions/<int:tx_id>/mark-paid', methods=['POST'])
@admin_required
def mark_fine_paid(tx_id):
    execute("UPDATE transactions SET fine_paid=1 WHERE id=?", (tx_id,))
    flash('Fine marked as paid.', 'success')
    return redirect(url_for('transaction_detail', tx_id=tx_id))

# ─── API ──────────────────────────────────────────────────────────────────────

@app.route('/api/book/<int:book_id>/availability')
@login_required
def book_availability(book_id):
    book = query("SELECT title, available, quantity FROM books WHERE id=?", (book_id,), one=True)
    if not book:
        abort(404)
    return jsonify(dict(book))

# ─── Exports ──────────────────────────────────────────────────────────────────

@app.route('/export/transactions')
@admin_required
def export_transactions():
    txs = query("""SELECT t.*,u.name as user_name,u.email,b.title as book_title,b.author
                   FROM transactions t JOIN users u ON t.user_id=u.id JOIN books b ON t.book_id=b.id
                   ORDER BY t.id""")
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(['ID','User','Email','Book','Author','Issue Date','Due Date','Return Date','Status','Fine','Fine Paid'])
    for t in txs:
        w.writerow([t['id'],t['user_name'],t['email'],t['book_title'],t['author'],
                    t['issue_date'],t['due_date'],t['return_date'] or 'Not returned',
                    t['status'],t['fine'],'Yes' if t['fine_paid'] else 'No'])
    out.seek(0)
    resp = make_response(out.getvalue())
    resp.headers['Content-Disposition'] = 'attachment; filename=transactions.csv'
    resp.headers['Content-type'] = 'text/csv'
    return resp

@app.route('/export/books')
@admin_required
def export_books():
    books = query("SELECT * FROM books ORDER BY title")
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(['ID','Title','Author','Category','ISBN','Total','Available','Publisher','Year'])
    for b in books:
        w.writerow([b['id'],b['title'],b['author'],b['category'],
                    b['isbn'] or 'N/A',b['quantity'],b['available'],
                    b['publisher'] or 'N/A',b['year'] or 'N/A'])
    out.seek(0)
    resp = make_response(out.getvalue())
    resp.headers['Content-Disposition'] = 'attachment; filename=books.csv'
    resp.headers['Content-type'] = 'text/csv'
    return resp

# ─── Error handlers ───────────────────────────────────────────────────────────

@app.errorhandler(403)
def forbidden(e):
    return render_template('errors/403.html'), 403

@app.errorhandler(404)
def not_found(e):
    return render_template('errors/404.html'), 404

# ─── Entry point ──────────────────────────────────────────────────────────────

if __name__ == '__main__':
    init_db()
    print("✅ Database initialized")
    print("🔐 Admin: admin@library.com / admin123")
    print("🌐 Starting at http://localhost:5000")
    app.run(debug=True, host='0.0.0.0', port=5000)
