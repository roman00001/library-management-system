# Romans Library — Library Management System

A full-stack Library Management System built with **Flask + SQLite3**.  
Zero extra dependencies — only Flask and Werkzeug required.

---

## 🚀 Quick Start

### 1. Install Flask (if not already installed)
```bash
pip install flask werkzeug
```

### 2. Run the app
```bash
python app.py
```

Open: **http://localhost:5000**

### 3. Load demo data (optional)
```bash
python seed.py
```
Seeds 20 books, 7 students, and sample transactions.

---

## 🔐 Login Credentials

| Role    | Email                  | Password   |
|---------|------------------------|------------|
| Admin   | admin@library.com      | admin123   |
| Student | ayesha@student.edu     | student123 |
| Student | hasan@student.edu      | student123 |

---

## 📁 Project Structure

```
library_system/
├── app.py              ← Entire backend (Flask + SQLite3)
├── seed.py             ← Demo data seeder
├── library.db          ← SQLite database (auto-created)
└── templates/
    ├── base.html       ← Sidebar layout + shared styles
    ├── auth/
    │   ├── login.html
    │   └── register.html
    ├── dashboard/
    │   └── index.html
    ├── books/
    │   ├── index.html
    │   ├── detail.html
    │   └── form.html
    ├── users/
    │   ├── index.html
    │   ├── detail.html
    │   ├── form.html
    │   └── profile.html
    ├── transactions/
    │   ├── index.html
    │   ├── issue.html
    │   ├── return.html
    │   └── detail.html
    └── errors/
        ├── 403.html
        └── 404.html
```

---

## ✨ Features

### Authentication
- Login / Register with secure password hashing (Werkzeug)
- Role-based access: **Admin** and **Student**
- CSRF protection on all forms
- Session-based authentication

### Book Management (Admin only)
- Add, edit, delete books
- Search by title, author, ISBN
- Filter by category and availability
- Per-copy quantity tracking

### User Management (Admin only)
- View and search all users
- Add/edit users with role assignment
- Activate / deactivate accounts
- Per-user transaction history

### Issue & Return System
- Issue books to students with custom due dates
- Quick preset: 7 / 14 / 21 / 30 days
- Real-time availability check (AJAX)
- Return with automatic fine calculation (৳5/day)
- Mark fines as paid

### Dashboard
- Stats: total books, available, issued, overdue, users
- Recent transactions table
- Overdue alerts with live fine preview
- Due-soon notifications  
- Category distribution bar chart
- Student view: personal borrowing summary

### Reports
- Export transactions as CSV
- Export book inventory as CSV

---

## 🗄️ Database Schema

**users** — id, name, email, password (hashed), role, is_active, created_at  
**books** — id, title, author, category, isbn, quantity, available, description, publisher, year  
**transactions** — id, user_id→users, book_id→books, issue_date, due_date, return_date, fine, fine_paid, status, notes, issued_by→users  

---

## 🔧 Configuration

```bash
export SECRET_KEY="your-secret-key"   # optional, auto-generated if not set
```

To use MySQL instead of SQLite, replace `sqlite3` calls in `app.py` with a MySQL connector — the SQL is standard-compatible.

---

## 🌐 Routes

| Method | Path | Description |
|--------|------|-------------|
| GET/POST | /login | Login |
| GET/POST | /register | Register |
| GET | /logout | Logout |
| GET | /dashboard | Dashboard |
| GET | /books | Book list |
| GET/POST | /books/add | Add book |
| GET | /books/\<id\> | Book detail |
| GET/POST | /books/\<id\>/edit | Edit book |
| POST | /books/\<id\>/delete | Delete book |
| GET | /users | User list |
| GET/POST | /users/add | Add user |
| GET | /users/\<id\> | User detail |
| GET/POST | /users/\<id\>/edit | Edit user |
| POST | /users/\<id\>/toggle | Toggle active status |
| GET | /profile | My profile |
| GET | /transactions | Transaction list |
| GET/POST | /transactions/issue | Issue book |
| GET/POST | /transactions/\<id\>/return | Return book |
| GET | /transactions/\<id\> | Transaction detail |
| POST | /transactions/\<id\>/mark-paid | Mark fine paid |
| GET | /export/transactions | CSV export |
| GET | /export/books | CSV export |
| GET | /api/book/\<id\>/availability | JSON API |
