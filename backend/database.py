import sqlite3
import os
import hashlib
from datetime import datetime, date, timedelta

DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "queens_town.db"))

def hash_password(password):
    return hashlib.sha256(password.strip().encode('utf-8')).hexdigest()

def get_db():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()

    # 1. Users table for authentication
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL, -- 'resident', 'warden', 'kitchen', 'admin'
        name TEXT NOT NULL,
        resident_id INTEGER,
        is_active INTEGER DEFAULT 1,
        approval_status TEXT DEFAULT 'approved', -- 'pending', 'approved', 'rejected'
        created_at TEXT NOT NULL,
        FOREIGN KEY (resident_id) REFERENCES residents(id)
    )
    """)

    # 2. Sessions table for tokens
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """)

    # 3. Residents table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS residents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        room_number TEXT NOT NULL,
        phone TEXT,
        emergency_contact TEXT,
        college_work TEXT,
        current_status TEXT DEFAULT 'inside',
        avatar_color TEXT DEFAULT '#4F46E5',
        is_active INTEGER DEFAULT 1,
        approval_status TEXT DEFAULT 'approved' -- 'pending', 'approved', 'rejected'
    )
    """)

    # Migrations for existing databases
    try:
        cursor.execute("ALTER TABLE residents ADD COLUMN is_active INTEGER DEFAULT 1")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE residents ADD COLUMN approval_status TEXT DEFAULT 'approved'")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE users ADD COLUMN approval_status TEXT DEFAULT 'approved'")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE residents ADD COLUMN vacate_date TEXT")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE residents ADD COLUMN vacate_reason TEXT")
    except sqlite3.OperationalError:
        pass

    try:
        cursor.execute("ALTER TABLE residents ADD COLUMN clearance_status TEXT DEFAULT 'Cleared'")
    except sqlite3.OperationalError:
        pass

    # 4. Meal bookings table (Opt-out model)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS meal_bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        resident_id INTEGER NOT NULL,
        date TEXT NOT NULL,
        breakfast INTEGER DEFAULT 1,
        lunch INTEGER DEFAULT 1,
        dinner INTEGER DEFAULT 1,
        lunch_pref TEXT DEFAULT 'non_veg',
        lunch_rice TEXT DEFAULT 'kerala_rice',
        dinner_pref TEXT DEFAULT 'non_veg',
        updated_at TEXT,
        UNIQUE(resident_id, date),
        FOREIGN KEY (resident_id) REFERENCES residents(id)
    )
    """)

    # 5. Movement logs (Digital Going-out & Return register + Overnight Absence)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS movement_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        resident_id INTEGER NOT NULL,
        type TEXT NOT NULL, -- 'day_exit' or 'overnight'
        departure_time TEXT NOT NULL,
        expected_return TEXT NOT NULL,
        actual_return TEXT,
        purpose TEXT NOT NULL,
        destination TEXT,
        notes TEXT,
        status TEXT DEFAULT 'active',
        created_at TEXT NOT NULL,
        FOREIGN KEY (resident_id) REFERENCES residents(id)
    )
    """)

    # 6. Weekly master menu template (0=Monday, ... 6=Sunday)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS menu_template (
        day_of_week INTEGER PRIMARY KEY,
        day_name TEXT NOT NULL,
        breakfast TEXT NOT NULL,
        lunch_veg TEXT NOT NULL,
        lunch_non_veg TEXT NOT NULL,
        lunch_has_rice_choice INTEGER DEFAULT 1,
        dinner_veg TEXT NOT NULL,
        dinner_non_veg TEXT NOT NULL
    )
    """)

    # 7. Date-specific menu overrides
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS menu_overrides (
        date TEXT PRIMARY KEY,
        breakfast TEXT,
        lunch_veg TEXT,
        lunch_non_veg TEXT,
        dinner_veg TEXT,
        dinner_non_veg TEXT,
        special_note TEXT,
        updated_at TEXT
    )
    """)

    # 8. Settings table (Cutoff time, hostel name, etc.)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS system_settings (
        setting_key TEXT PRIMARY KEY,
        setting_value TEXT NOT NULL,
        description TEXT
    )
    """)

    # 9. Notifications table (Cutoff reminders, announcements, movement alerts)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        resident_id INTEGER, -- NULL means broadcast to all residents
        title TEXT NOT NULL,
        message TEXT NOT NULL,
        type TEXT DEFAULT 'reminder', -- 'cutoff_warning', 'announcement', 'urgent'
        is_read INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        FOREIGN KEY (resident_id) REFERENCES residents(id)
    )
    """)

    # 10. Complaints & Maintenance Requests table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS complaints (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        resident_id INTEGER NOT NULL,
        category TEXT NOT NULL, -- 'Food & Mess', 'Room Maintenance', 'Water & Plumbing', 'Electricity', 'Wi-Fi & Facilities', 'Other'
        subject TEXT NOT NULL,
        description TEXT NOT NULL,
        status TEXT DEFAULT 'Open', -- 'Open', 'In Progress', 'Resolved'
        warden_remarks TEXT,
        created_at TEXT NOT NULL,
        resolved_at TEXT,
        FOREIGN KEY (resident_id) REFERENCES residents(id)
    )
    """)

    # 11. Audit log
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        timestamp TEXT NOT NULL,
        user_role TEXT NOT NULL,
        action TEXT NOT NULL,
        details TEXT
    )
    """)

    conn.commit()
    seed_initial_data(conn)
    conn.close()

def seed_initial_data(conn):
    cursor = conn.cursor()
    now_str = datetime.now().isoformat()

    # Seed System Settings
    cursor.execute("SELECT COUNT(*) FROM system_settings")
    if cursor.fetchone()[0] == 0:
        settings = [
            ('cutoff_hour', '13', 'Meal poll cutoff hour in 24-hr format (13 = 1:00 PM)'),
            ('hostel_name', 'Queens Town Premium Ladies Hostel', 'Hostel Display Name'),
            ('hostel_location', 'Kakkanad, Kochi', 'Location'),
            ('warden_phone', '9447111000', 'Hostel Warden Phone Line')
        ]
        cursor.executemany("INSERT INTO system_settings (setting_key, setting_value, description) VALUES (?, ?, ?)", settings)

    # Seed Menu Template
    cursor.execute("SELECT COUNT(*) FROM menu_template")
    if cursor.fetchone()[0] == 0:
        menu_items = [
            (0, 'Monday', 'Idli & Sambar + Tea', 'Kerala Meals (Veg Curry, Thoran, Moru)', 'Rice & Chicken Curry (Kerala / Small Rice)', 1, 'Kerala Veg Meals & Rasam', 'Veg Meals with Egg Roast'),
            (1, 'Tuesday', 'Upma & Banana + Tea', 'Ghee Rice & Veg Kurma', 'Ghee Rice & Chicken Roast', 0, 'Veg Meals & Semiya Payasam', 'Veg Meals & Payasam (Special)'),
            (2, 'Wednesday', 'Appam & Vegetable Stew + Tea', 'Kerala Veg Meals (Olan, Avial)', 'Meals with Fish Curry / Fish Fry (Kerala / Small Rice)', 1, 'Light Veg Meals with Dal', 'Meals with Fish Fry & Sambar'),
            (3, 'Thursday', 'Dosa & Coconut Chutney + Tea', 'Vegetable Dum Biriyani & Raita', 'Thalassery Chicken Biriyani & Pickle', 0, 'Rice, Dal Fry & Papad', 'Chappathi & Chicken Curry'),
            (4, 'Friday', 'Appam & Egg Stew / Kadala + Tea', 'Kerala Veg Meals with Sambar', 'Meals & Malabar Chicken Curry', 1, 'Vegetable Pulao & Raita', 'Veg Meals with Fish Fry Option'),
            (5, 'Saturday', 'Bread & Omelette / Veg Sandwich + Tea', 'Curd Rice & Pickle / Veg Thali', 'Rice, Fish Curry & Moru Curry', 1, 'Chapathi & Paneer Masala', 'Chappathi & Chicken Masala (Special)'),
            (6, 'Sunday', 'Crispy Dosa & Sambar + Tea', 'Special Kerala Sadya / Veg Feast', 'Sunday Special Chicken Dum Biriyani', 0, 'Porotta & Veg Kurma', 'Porotta & Chicken Roast / Veg Meals')
        ]
        cursor.executemany("""
        INSERT INTO menu_template (day_of_week, day_name, breakfast, lunch_veg, lunch_non_veg, lunch_has_rice_choice, dinner_veg, dinner_non_veg)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, menu_items)

    # Seed Residents
    cursor.execute("SELECT COUNT(*) FROM residents")
    if cursor.fetchone()[0] == 0:
        residents_data = [
            ('Ananya Ramesh', 'Room 204', '9847123450', '9447111222', 'Model Engineering College, Thrikkakara', 'inside', '#4F46E5'),
            ('Sneha Krishnan', 'Room 102', '9847234561', '9447222333', 'Infopark Kakkanad (Software Engineer)', 'outside', '#EC4899'),
            ('Fathima Noora', 'Room 301', '9847345672', '9447333444', 'Rajagiri College of Social Sciences', 'overnight', '#10B981'),
            ('Keerthi Menon', 'Room 205', '9847456783', '9447444555', 'CUSAT, Kalamassery', 'inside', '#F59E0B'),
            ('Devika Suresh', 'Room 108', '9847567894', '9447555666', 'Kakkanad IT Campus Intern', 'inside', '#8B5CF6'),
            ('Riya Thomas', 'Room 210', '9847678905', '9447666777', 'St. Teresa College, Ernakulam', 'outside', '#06B6D4'),
            ('Meera Nair', 'Room 305', '9847789016', '9447777888', 'Wipro Infopark', 'inside', '#14B8A6'),
            ('Sandra Mathew', 'Room 112', '9847890127', '9447888999', 'SCMS Cochin School of Business', 'inside', '#6366F1'),
            ('Parvathi Rajesh', 'Room 201', '9847901238', '9447999000', 'Cognizant Technology Solutions', 'inside', '#F43F5E'),
            ('Aiswarya Lakshmi', 'Room 304', '9847012349', '9447000111', 'Bharat Mata College, Thrikkakara', 'inside', '#84CC16')
        ]
        cursor.executemany("""
        INSERT INTO residents (name, room_number, phone, emergency_contact, college_work, current_status, avatar_color)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """, residents_data)

    # Seed Staff Users (Admin, Warden, Kitchen)
    cursor.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'")
    if cursor.fetchone()[0] == 0:
        staff_users = [
            ('admin', hash_password('admin123'), 'admin', 'System Administrator', None, now_str),
            ('warden', hash_password('warden123'), 'warden', 'Mary Warden', None, now_str),
            ('kitchen', hash_password('kitchen123'), 'kitchen', 'Chef Raju (Kitchen Head)', None, now_str)
        ]
        cursor.executemany("""
        INSERT INTO users (username, password_hash, role, name, resident_id, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """, staff_users)

    # Seed Resident Users (linked to residents)
    cursor.execute("SELECT id, name, room_number FROM residents")
    residents_list = cursor.fetchall()
    for res in residents_list:
        res_id, name, room_number = res[0], res[1], res[2]
        clean_user = room_number.lower().replace(" ", "") # e.g. 'room204'
        cursor.execute("SELECT id FROM users WHERE username = ?", (clean_user,))
        if not cursor.fetchone():
            cursor.execute("""
            INSERT INTO users (username, password_hash, role, name, resident_id, created_at)
            VALUES (?, ?, 'resident', ?, ?, ?)
            """, (clean_user, hash_password('pass123'), name, res_id, now_str))

    # Seed current active movement records if empty
    cursor.execute("SELECT COUNT(*) FROM movement_logs")
    if cursor.fetchone()[0] == 0:
        now = datetime.now()
        today_str = now.strftime("%Y-%m-%d")
        
        cursor.execute("""
        INSERT INTO movement_logs (resident_id, type, departure_time, expected_return, actual_return, purpose, destination, notes, status, created_at)
        VALUES (2, 'day_exit', ?, ?, NULL, 'Shopping & Library', NULL, 'Going to Lulu Mall & study circle', 'active', ?)
        """, (f"{today_str} 15:30:00", f"{today_str} 19:30", f"{today_str} 15:30:00"))

        cursor.execute("""
        INSERT INTO movement_logs (resident_id, type, departure_time, expected_return, actual_return, purpose, destination, notes, status, created_at)
        VALUES (6, 'day_exit', ?, ?, NULL, 'College Project Discussion', NULL, 'Discussion at campus lab', 'active', ?)
        """, (f"{today_str} 16:00:00", f"{today_str} 20:00", f"{today_str} 16:00:00"))

        dep_dt = (now - timedelta(days=1)).strftime("%Y-%m-%d 18:00:00")
        exp_dt = (now + timedelta(days=1)).strftime("%Y-%m-%d 20:00")
        cursor.execute("""
        INSERT INTO movement_logs (resident_id, type, departure_time, expected_return, actual_return, purpose, destination, notes, status, created_at)
        VALUES (3, 'overnight', ?, ?, NULL, 'Weekend Family Visit', 'Home (Kozhikode)', 'Will return Sunday night before roll-call', 'active', ?)
        """, (dep_dt, exp_dt, dep_dt))

    # Seed default meal bookings for Today & Tomorrow (Opt-out default)
    today = date.today()
    tomorrow = today + timedelta(days=1)
    
    cursor.execute("SELECT id FROM residents WHERE is_active = 1")
    resident_ids = [row[0] for row in cursor.fetchall()]

    for res_id in resident_ids:
        cursor.execute("SELECT id FROM meal_bookings WHERE resident_id = ? AND date = ?", (res_id, today.isoformat()))
        if not cursor.fetchone():
            dinner_val = 0 if res_id == 3 else 1
            cursor.execute("""
            INSERT INTO meal_bookings (resident_id, date, breakfast, lunch, dinner, lunch_pref, lunch_rice, dinner_pref, updated_at)
            VALUES (?, ?, 1, 1, ?, 'non_veg', 'kerala_rice', 'non_veg', ?)
            """, (res_id, today.isoformat(), dinner_val, now_str))

        cursor.execute("SELECT id FROM meal_bookings WHERE resident_id = ? AND date = ?", (res_id, tomorrow.isoformat()))
        if not cursor.fetchone():
            b_val = 0 if res_id == 3 else 1
            l_val = 0 if res_id == 3 else 1
            cursor.execute("""
            INSERT INTO meal_bookings (resident_id, date, breakfast, lunch, dinner, lunch_pref, lunch_rice, dinner_pref, updated_at)
            VALUES (?, ?, ?, ?, 1, 'non_veg', 'kerala_rice', 'non_veg', ?)
            """, (res_id, tomorrow.isoformat(), b_val, l_val, now_str))

    # Seed Notifications if empty
    cursor.execute("SELECT COUNT(*) FROM notifications")
    if cursor.fetchone()[0] == 0:
        sample_notifications = [
            (None, '⏰ 1:00 PM Cutoff Reminder', 'Daily meal poll for tomorrow closes at 1:00 PM today. Please adjust your breakfast, lunch (Veg/Non-Veg) or dinner choices before cutoff.', 'cutoff_warning', 0, now_str),
            (None, '🍲 Special Lunch Announcement', 'Tomorrow lunch includes Thalassery Biriyani with Veg Biriyani option. Default is opted-in.', 'announcement', 0, now_str),
            (1, '🚶‍♀️ Return Check-in Confirmed', 'Your return from College Lab Exam at 1:15 PM was recorded successfully.', 'movement_alert', 1, now_str)
        ]
        cursor.executemany("""
        INSERT INTO notifications (resident_id, title, message, type, is_read, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """, sample_notifications)

    # Seed Complaints if empty
    cursor.execute("SELECT COUNT(*) FROM complaints")
    if cursor.fetchone()[0] == 0:
        sample_complaints = [
            (1, 'Water & Plumbing', '2nd Floor Geyser Low Temperature', 'The hot water geyser in bathroom 2B is not heating properly in the early morning.', 'In Progress', 'Plumber scheduled for tomorrow morning.', now_str, None),
            (2, 'Wi-Fi & Facilities', 'Weak Wi-Fi Signal in Room 102', 'Wi-Fi keeps disconnecting intermittently near the study desk area.', 'Resolved', 'Wi-Fi range extender repositioned on 1st floor corridor.', now_str, now_str),
            (4, 'Food & Mess', 'Less Spice Option for Dinner Curry', 'Requesting a milder curry option for dinner.', 'Open', None, now_str, None)
        ]
        cursor.executemany("""
        INSERT INTO complaints (resident_id, category, subject, description, status, warden_remarks, created_at, resolved_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, sample_complaints)

    conn.commit()

if __name__ == '__main__':
    init_db()
    print("Database re-initialized with authentication and admin schema successfully.")
