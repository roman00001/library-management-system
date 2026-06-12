"""
Run this after app.py to populate demo data:
  python seed.py
"""
import sqlite3, random
from datetime import date, timedelta
from werkzeug.security import generate_password_hash

DB = 'library.db'

BOOKS = [
    ("The Great Gatsby", "F. Scott Fitzgerald", "Fiction", "9780743273565", "Scribner", 1925, "A story of the mysteriously wealthy Jay Gatsby and his love for Daisy Buchanan."),
    ("To Kill a Mockingbird", "Harper Lee", "Fiction", "9780061935466", "HarperCollins", 1960, "A powerful story of racial injustice and the loss of innocence."),
    ("1984", "George Orwell", "Fiction", "9780451524935", "Signet Classic", 1949, "A dystopian social science fiction novel about totalitarianism."),
    ("A Brief History of Time", "Stephen Hawking", "Science", "9780553380163", "Bantam Books", 1988, "An exploration of cosmology and the universe's origins."),
    ("Sapiens", "Yuval Noah Harari", "History", "9780062316097", "Harper", 2011, "A brief history of humankind from ancient times to the present."),
    ("The Lean Startup", "Eric Ries", "Technology", "9780307887894", "Crown Business", 2011, "How today's entrepreneurs use innovation for success."),
    ("Clean Code", "Robert C. Martin", "Technology", "9780132350884", "Prentice Hall", 2008, "A handbook of agile software craftsmanship."),
    ("Thinking, Fast and Slow", "Daniel Kahneman", "Non-Fiction", "9780374533557", "FSG", 2011, "How two systems drive the way we think."),
    ("The Alchemist", "Paulo Coelho", "Fiction", "9780062315007", "HarperOne", 1988, "A philosophical novel about following your dreams."),
    ("Educated", "Tara Westover", "Biography", "9780399590504", "Random House", 2018, "A memoir about growing up in a survivalist family."),
    ("Introduction to Algorithms", "Thomas H. Cormen", "Technology", "9780262046305", "MIT Press", 2022, "A comprehensive guide to algorithms and data structures."),
    ("The Selfish Gene", "Richard Dawkins", "Science", "9780198788607", "Oxford University Press", 1976, "A gene-centred view of evolution."),
    ("Pride and Prejudice", "Jane Austen", "Literature", "9780141439518", "Penguin Classics", 1813, "A romantic novel set in Georgian England."),
    ("Atomic Habits", "James Clear", "Non-Fiction", "9780735211292", "Avery", 2018, "An easy way to build good habits and break bad ones."),
    ("The Art of War", "Sun Tzu", "Philosophy", "9781590302255", "Shambhala", 500, "Ancient Chinese military treatise."),
    ("Python Crash Course", "Eric Matthes", "Technology", "9781718502703", "No Starch Press", 2023, "A hands-on introduction to programming."),
    ("Cosmos", "Carl Sagan", "Science", "9780345539434", "Ballantine Books", 1980, "A personal voyage through the universe."),
    ("The Power of Habit", "Charles Duhigg", "Non-Fiction", "9780812981605", "Random House", 2012, "Why we do what we do in life and business."),
    ("Meditations", "Marcus Aurelius", "Philosophy", "9780812968255", "Modern Library", 161, "Personal writings of the Roman Emperor."),
    ("The Hitchhiker's Guide to the Galaxy", "Douglas Adams", "Fiction", "9780345391803", "Del Rey", 1979, "A comedy science fiction adventure."),
]

STUDENTS = [
    ("Ayesha Rahman", "ayesha@student.edu"),
    ("Mohammad Hasan", "hasan@student.edu"),
    ("Fatima Begum", "fatima@student.edu"),
    ("Karim Ahmed", "karim@student.edu"),
    ("Nusrat Jahan", "nusrat@student.edu"),
    ("Tanvir Islam", "tanvir@student.edu"),
    ("Sharmin Akter", "sharmin@student.edu"),
]

db = sqlite3.connect(DB)
db.row_factory = sqlite3.Row
db.execute("PRAGMA foreign_keys = ON")

# Clear existing data (keep admin)
db.execute("DELETE FROM transactions")
db.execute("DELETE FROM books")
db.execute("DELETE FROM users WHERE role='student'")
db.commit()

# Insert books
book_ids = []
for title, author, cat, isbn, pub, year, desc in BOOKS:
    qty = random.randint(2, 5)
    cur = db.execute(
        "INSERT INTO books (title,author,category,isbn,publisher,year,description,quantity,available) VALUES (?,?,?,?,?,?,?,?,?)",
        (title, author, cat, isbn, pub, year, desc, qty, qty)
    )
    book_ids.append((cur.lastrowid, qty))
db.commit()
print(f"✅ {len(book_ids)} books inserted")

# Insert students
student_ids = []
for name, email in STUDENTS:
    cur = db.execute(
        "INSERT INTO users (name,email,password,role) VALUES (?,?,?,?)",
        (name, email, generate_password_hash('student123'), 'student')
    )
    student_ids.append(cur.lastrowid)
db.commit()
print(f"✅ {len(student_ids)} students inserted")

# Get admin id
admin = db.execute("SELECT id FROM users WHERE role='admin' LIMIT 1").fetchone()
admin_id = admin['id'] if admin else None

# Create transactions
tx_count = 0
for sid in student_ids:
    n = random.randint(1, 3)
    used = set()
    for _ in range(n):
        bid, qty = random.choice(book_ids)
        if bid in used:
            continue
        avail = db.execute("SELECT available FROM books WHERE id=?", (bid,)).fetchone()['available']
        if avail < 1:
            continue
        used.add(bid)
        issue = date.today() - timedelta(days=random.randint(5, 45))
        loan = random.choice([7, 14, 21])
        due = issue + timedelta(days=loan)
        if random.random() < 0.4:
            ret = issue + timedelta(days=random.randint(3, loan + 8))
            fine = max(0, (ret - due).days * 5) if ret > due else 0
            db.execute(
                "INSERT INTO transactions (user_id,book_id,issue_date,due_date,return_date,fine,fine_paid,status,issued_by) VALUES (?,?,?,?,?,?,?,?,?)",
                (sid, bid, issue.isoformat(), due.isoformat(), ret.isoformat(), fine, 1 if fine == 0 or random.random() > 0.5 else 0, 'returned', admin_id)
            )
        else:
            db.execute(
                "INSERT INTO transactions (user_id,book_id,issue_date,due_date,status,issued_by) VALUES (?,?,?,?,?,?)",
                (sid, bid, issue.isoformat(), due.isoformat(), 'issued', admin_id)
            )
            db.execute("UPDATE books SET available=MAX(0,available-1) WHERE id=?", (bid,))
        tx_count += 1

db.commit()
db.close()
print(f"✅ {tx_count} transactions created")
print("\n🎉 Demo data ready!")
print("   Admin : admin@library.com / admin123")
print("   Student: ayesha@student.edu / student123")
