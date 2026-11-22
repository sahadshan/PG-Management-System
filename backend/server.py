import http.server
import socketserver
import json
import urllib.parse
import os
import sys
import secrets
from datetime import datetime, date, timedelta
from database import get_db, init_db, hash_password

PORT = 8080
STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")

class QueensTownAPIHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=STATIC_DIR, **kwargs)

    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, DELETE, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-Requested-With')
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def send_json(self, data, status=200):
        response_bytes = json.dumps(data, default=str).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(response_bytes)))
        self.end_headers()
        self.wfile.write(response_bytes)

    def read_json_body(self):
        try:
            content_length = int(self.headers.get('Content-Length', 0))
            if content_length > 0:
                raw_data = self.rfile.read(content_length).decode('utf-8')
                return json.loads(raw_data)
        except Exception as e:
            print("Error parsing JSON body:", e)
        return {}

    def get_token_from_request(self, query):
        auth_header = self.headers.get('Authorization', '')
        if auth_header.startswith('Bearer '):
            return auth_header[7:].strip()
        if 'token' in query and len(query['token']) > 0:
            return query['token'][0]
        return None

    def get_authenticated_user(self, query=None):
        query = query or {}
        token = self.get_token_from_request(query)
        if not token:
            return None

        conn = get_db()
        cursor = conn.cursor()
        now_str = datetime.now().isoformat()
        cursor.execute("""
        SELECT u.id, u.username, u.role, u.name, u.resident_id, u.is_active,
               r.room_number, r.phone, r.current_status, r.avatar_color
        FROM sessions s
        JOIN users u ON s.user_id = u.id
        LEFT JOIN residents r ON u.resident_id = r.id
        WHERE s.token = ? AND s.expires_at > ? AND u.is_active = 1
        """, (token, now_str))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path.rstrip('/')
        query = urllib.parse.parse_qs(parsed_url.query)

        if path.startswith('/api'):
            try:
                self.handle_api_get(path, query)
            except Exception as e:
                print("API GET Error on", path, ":", e)
                self.send_json({"error": str(e)}, 500)
            return

        # SPA Routing
        file_path = os.path.join(STATIC_DIR, path.lstrip('/'))
        if path == '' or not os.path.exists(file_path):
            self.path = '/index.html'

        return super().do_GET()

    def do_POST(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path.rstrip('/')
        query = urllib.parse.parse_qs(parsed_url.query)
        body = self.read_json_body()

        if path.startswith('/api'):
            try:
                self.handle_api_post(path, query, body)
            except Exception as e:
                print("API POST Error on", path, ":", e)
                self.send_json({"error": str(e)}, 500)
            return

        self.send_json({"error": "Not Found"}, 404)

    def do_PUT(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path.rstrip('/')
        query = urllib.parse.parse_qs(parsed_url.query)
        body = self.read_json_body()

        if path.startswith('/api'):
            try:
                self.handle_api_put(path, query, body)
            except Exception as e:
                print("API PUT Error on", path, ":", e)
                self.send_json({"error": str(e)}, 500)
            return

        self.send_json({"error": "Not Found"}, 404)

    def do_DELETE(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path.rstrip('/')
        query = urllib.parse.parse_qs(parsed_url.query)
        body = self.read_json_body()

        if path.startswith('/api'):
            try:
                self.handle_api_delete(path, query, body)
            except Exception as e:
                print("API DELETE Error on", path, ":", e)
                self.send_json({"error": str(e)}, 500)
            return

        self.send_json({"error": "Not Found"}, 404)

    # ------------------ API GET HANDLERS ------------------
    def handle_api_get(self, path, query):
        conn = get_db()
        cursor = conn.cursor()

        if path in ('/api/auth/me', '/api/me'):
            user = self.get_authenticated_user(query)
            if not user:
                conn.close()
                self.send_json({"error": "Not authenticated"}, 401)
                return
            conn.close()
            self.send_json({"user": user})
            return

        elif path in ('/api/residents', '/api/resident', '/api/admin/residents'):
            cursor.execute("SELECT * FROM residents WHERE is_active = 1 AND approval_status = 'approved' ORDER BY room_number")
            rows = [dict(row) for row in cursor.fetchall()]
            conn.close()
            self.send_json({"residents": rows})
            return

        elif path in ('/api/warden/pending-residents', '/api/admin/pending-residents'):
            user = self.get_authenticated_user(query)
            if user and user['role'] not in ('warden', 'admin'):
                conn.close()
                self.send_json({"error": "Access denied: Warden or Admin only"}, 403)
                return

            cursor.execute("""
            SELECT r.*, u.username, u.created_at as registered_at
            FROM residents r
            JOIN users u ON u.resident_id = r.id
            WHERE r.approval_status = 'pending'
            ORDER BY r.id DESC
            """)
            pending = [dict(row) for row in cursor.fetchall()]
            conn.close()
            self.send_json({"pending_residents": pending, "count": len(pending)})
            return

        elif path == '/api/menu':
            target_date_str = query.get('date', [date.today().isoformat()])[0]
            try:
                target_date = datetime.strptime(target_date_str, "%Y-%m-%d").date()
            except ValueError:
                target_date = date.today()
                target_date_str = target_date.isoformat()

            day_of_week = target_date.weekday()

            cursor.execute("SELECT * FROM menu_overrides WHERE date = ?", (target_date_str,))
            override = cursor.fetchone()

            cursor.execute("SELECT * FROM menu_template WHERE day_of_week = ?", (day_of_week,))
            template = cursor.fetchone()

            if override:
                menu_data = {
                    "date": target_date_str,
                    "day_name": target_date.strftime("%A"),
                    "breakfast": override['breakfast'] or (template['breakfast'] if template else ''),
                    "lunch_veg": override['lunch_veg'] or (template['lunch_veg'] if template else ''),
                    "lunch_non_veg": override['lunch_non_veg'] or (template['lunch_non_veg'] if template else ''),
                    "lunch_has_rice_choice": template['lunch_has_rice_choice'] if template else 1,
                    "dinner_veg": override['dinner_veg'] or (template['dinner_veg'] if template else ''),
                    "dinner_non_veg": override['dinner_non_veg'] or (template['dinner_non_veg'] if template else ''),
                    "special_note": override['special_note'] or "Special menu update",
                    "is_override": True
                }
            elif template:
                menu_data = {
                    "date": target_date_str,
                    "day_name": template['day_name'],
                    "breakfast": template['breakfast'],
                    "lunch_veg": template['lunch_veg'],
                    "lunch_non_veg": template['lunch_non_veg'],
                    "lunch_has_rice_choice": template['lunch_has_rice_choice'],
                    "dinner_veg": template['dinner_veg'],
                    "dinner_non_veg": template['dinner_non_veg'],
                    "special_note": None,
                    "is_override": False
                }
            else:
                menu_data = {
                    "date": target_date_str,
                    "day_name": target_date.strftime("%A"),
                    "breakfast": "Hostel Breakfast",
                    "lunch_veg": "Kerala Veg Meals",
                    "lunch_non_veg": "Kerala Non-veg Meals",
                    "lunch_has_rice_choice": 1,
                    "dinner_veg": "Dinner Veg",
                    "dinner_non_veg": "Dinner Non-veg",
                    "special_note": None,
                    "is_override": False
                }

            conn.close()
            self.send_json({"menu": menu_data})
            return

        elif path in ('/api/weekly-menu', '/api/admin/menu/template', '/api/menu/template'):
            cursor.execute("SELECT * FROM menu_template ORDER BY day_of_week")
            rows = [dict(row) for row in cursor.fetchall()]
            conn.close()
            self.send_json({"weekly_menu": rows})
            return

        elif path in ('/api/meals/resident', '/api/meals', '/api/meal'):
            user = self.get_authenticated_user(query)
            res_id = query.get('resident_id', [None])[0]

            if user and user['role'] == 'resident' and str(user['resident_id']) != str(res_id):
                res_id = user['resident_id']

            if not res_id:
                conn.close()
                self.send_json({"error": "resident_id is required"}, 400)
                return

            date_str = query.get('date', [date.today().isoformat()])[0]
            cursor.execute("SELECT * FROM meal_bookings WHERE resident_id = ? AND date = ?", (res_id, date_str))
            row = cursor.fetchone()

            if not row:
                now_str = datetime.now().isoformat()
                cursor.execute("""
                INSERT OR IGNORE INTO meal_bookings (resident_id, date, breakfast, lunch, dinner, lunch_pref, lunch_rice, dinner_pref, updated_at)
                VALUES (?, ?, 1, 1, 1, 'non_veg', 'kerala_rice', 'non_veg', ?)
                """, (res_id, date_str, now_str))
                conn.commit()
                cursor.execute("SELECT * FROM meal_bookings WHERE resident_id = ? AND date = ?", (res_id, date_str))
                row = cursor.fetchone()

            booking = dict(row) if row else {}
            conn.close()
            self.send_json({"booking": booking})
            return

        elif path in ('/api/meals/kitchen', '/api/kitchen/meals'):
            user = self.get_authenticated_user(query)
            if user and user['role'] == 'resident':
                conn.close()
                self.send_json({"error": "Access denied: Kitchen staff, Warden, or Admin only"}, 403)
                return

            date_str = query.get('date', [date.today().isoformat()])[0]

            cursor.execute("""
            SELECT r.id, r.name, r.room_number, r.current_status,
                   b.breakfast, b.lunch, b.dinner, b.lunch_pref, b.lunch_rice, b.dinner_pref, b.updated_at
            FROM residents r
            LEFT JOIN meal_bookings b ON r.id = b.resident_id AND b.date = ?
            WHERE r.is_active = 1
            ORDER BY r.room_number
            """, (date_str,))
            records = [dict(r) for r in cursor.fetchall()]

            breakfast_count = 0
            lunch_veg_kerala = 0
            lunch_veg_small = 0
            lunch_nonveg_kerala = 0
            lunch_nonveg_small = 0
            dinner_veg = 0
            dinner_nonveg = 0

            for rec in records:
                b_in = rec['breakfast'] if rec['breakfast'] is not None else 1
                l_in = rec['lunch'] if rec['lunch'] is not None else 1
                d_in = rec['dinner'] if rec['dinner'] is not None else 1

                rec['computed_breakfast'] = b_in
                rec['computed_lunch'] = l_in
                rec['computed_dinner'] = d_in

                if b_in == 1:
                    breakfast_count += 1

                if l_in == 1:
                    l_pref = rec['lunch_pref'] or 'non_veg'
                    l_rice = rec['lunch_rice'] or 'kerala_rice'
                    if l_pref == 'veg':
                        if l_rice == 'small_rice':
                            lunch_veg_small += 1
                        else:
                            lunch_veg_kerala += 1
                    else:
                        if l_rice == 'small_rice':
                            lunch_nonveg_small += 1
                        else:
                            lunch_nonveg_kerala += 1

                if d_in == 1:
                    d_pref = rec['dinner_pref'] or 'non_veg'
                    if d_pref == 'veg':
                        dinner_veg += 1
                    else:
                        dinner_nonveg += 1

            summary = {
                "date": date_str,
                "total_residents": len(records),
                "breakfast": {
                    "total": breakfast_count,
                    "opted_out": len(records) - breakfast_count
                },
                "lunch": {
                    "total": (lunch_veg_kerala + lunch_veg_small + lunch_nonveg_kerala + lunch_nonveg_small),
                    "opted_out": len(records) - (lunch_veg_kerala + lunch_veg_small + lunch_nonveg_kerala + lunch_nonveg_small),
                    "veg_total": lunch_veg_kerala + lunch_veg_small,
                    "non_veg_total": lunch_nonveg_kerala + lunch_nonveg_small,
                    "veg_kerala_rice": lunch_veg_kerala,
                    "veg_small_rice": lunch_veg_small,
                    "non_veg_kerala_rice": lunch_nonveg_kerala,
                    "non_veg_small_rice": lunch_nonveg_small,
                },
                "dinner": {
                    "total": dinner_veg + dinner_nonveg,
                    "opted_out": len(records) - (dinner_veg + dinner_nonveg),
                    "veg": dinner_veg,
                    "non_veg": dinner_nonveg
                },
                "records": records
            }

            conn.close()
            self.send_json(summary)
            return

        elif path in ('/api/movement/status', '/api/movement'):
            cursor.execute("SELECT current_status, COUNT(*) as count FROM residents WHERE is_active = 1 GROUP BY current_status")
            status_counts = {"inside": 0, "outside": 0, "overnight": 0}
            for row in cursor.fetchall():
                status_counts[row['current_status']] = row['count']

            cursor.execute("""
            SELECT m.*, r.name, r.room_number, r.phone, r.college_work
            FROM movement_logs m
            JOIN residents r ON m.resident_id = r.id
            WHERE m.status = 'active' AND m.type = 'day_exit' AND r.is_active = 1
            ORDER BY m.departure_time DESC
            """)
            active_exits = [dict(row) for row in cursor.fetchall()]

            cursor.execute("""
            SELECT m.*, r.name, r.room_number, r.phone, r.emergency_contact
            FROM movement_logs m
            JOIN residents r ON m.resident_id = r.id
            WHERE m.status = 'active' AND m.type = 'overnight' AND r.is_active = 1
            ORDER BY m.departure_time DESC
            """)
            active_overnight = [dict(row) for row in cursor.fetchall()]

            now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
            overdue_list = []
            for item in active_exits + active_overnight:
                if item['expected_return'] and item['expected_return'] < now_str:
                    item['is_overdue'] = True
                    overdue_list.append(item)
                else:
                    item['is_overdue'] = False

            conn.close()
            self.send_json({
                "counts": status_counts,
                "overdue_count": len(overdue_list),
                "active_exits": active_exits,
                "active_overnight": active_overnight,
                "overdue_list": overdue_list
            })
            return

        elif path in ('/api/movement/history', '/api/history'):
            user = self.get_authenticated_user(query)
            res_id = query.get('resident_id', [None])[0]

            if user and user['role'] == 'resident':
                res_id = user['resident_id']

            if res_id:
                cursor.execute("""
                SELECT m.*, r.name, r.room_number
                FROM movement_logs m
                JOIN residents r ON m.resident_id = r.id
                WHERE m.resident_id = ?
                ORDER BY m.id DESC LIMIT 50
                """, (res_id,))
            else:
                cursor.execute("""
                SELECT m.*, r.name, r.room_number
                FROM movement_logs m
                JOIN residents r ON m.resident_id = r.id
                ORDER BY m.id DESC LIMIT 100
                """)
            logs = [dict(row) for row in cursor.fetchall()]
            conn.close()
            self.send_json({"history": logs})
            return

        elif path in ('/api/admin/settings', '/api/settings'):
            cursor.execute("SELECT setting_key, setting_value, description FROM system_settings")
            settings = {row['setting_key']: row['setting_value'] for row in cursor.fetchall()}
            conn.close()
            self.send_json({"settings": settings})
            return

        elif path in ('/api/audit-logs', '/api/admin/audit-logs'):
            cursor.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 50")
            rows = [dict(row) for row in cursor.fetchall()]
            conn.close()
            self.send_json({"audit_logs": rows})
            return

        elif path in ('/api/complaints', '/api/complaint'):
            user = self.get_authenticated_user(query)
            if not user:
                conn.close()
                self.send_json({"error": "Authentication required"}, 401)
                return

            if user['role'] == 'resident':
                cursor.execute("""
                SELECT c.*, r.name as resident_name, r.room_number
                FROM complaints c
                JOIN residents r ON c.resident_id = r.id
                WHERE c.resident_id = ?
                ORDER BY c.id DESC
                """, (user['resident_id'],))
            else:
                cursor.execute("""
                SELECT c.*, r.name as resident_name, r.room_number, r.phone as resident_phone
                FROM complaints c
                JOIN residents r ON c.resident_id = r.id
                ORDER BY CASE c.status WHEN 'Open' THEN 1 WHEN 'In Progress' THEN 2 ELSE 3 END, c.id DESC
                """)
            rows = [dict(r) for r in cursor.fetchall()]
            conn.close()
            self.send_json({"complaints": rows})
            return

        elif path in ('/api/warden/vacated-residents', '/api/admin/vacated-residents'):
            user = self.get_authenticated_user(query)
            if user and user['role'] not in ('warden', 'admin'):
                conn.close()
                self.send_json({"error": "Access denied: Warden or Admin only"}, 403)
                return

            cursor.execute("""
            SELECT r.*, u.username
            FROM residents r
            LEFT JOIN users u ON u.resident_id = r.id
            WHERE r.is_active = 0 AND r.current_status = 'vacated'
            ORDER BY r.vacate_date DESC, r.id DESC
            """)
            rows = [dict(r) for r in cursor.fetchall()]
            conn.close()
            self.send_json({"vacated_residents": rows, "count": len(rows)})
            return

        elif path in ('/api/notifications', '/api/notification'):
            user = self.get_authenticated_user(query)
            res_id = user['resident_id'] if user and user['role'] == 'resident' else None

            # Automatic cutoff check: if current time is approaching cutoff today
            now = datetime.now()
            today_str = now.strftime("%Y-%m-%d")
            cursor.execute("SELECT setting_value FROM system_settings WHERE setting_key = 'cutoff_hour'")
            s_row = cursor.fetchone()
            cutoff_hour = int(s_row['setting_value']) if s_row else 13

            # If today before cutoff and within 3 hours of cutoff:
            if now.hour < cutoff_hour and (cutoff_hour - now.hour) <= 3:
                cursor.execute("SELECT id FROM notifications WHERE type = 'cutoff_warning' AND created_at LIKE ?", (f"{today_str}%",))
                if not cursor.fetchone():
                    now_str = now.isoformat()
                    mins_left = (cutoff_hour - now.hour) * 60 - now.minute
                    cursor.execute("""
                    INSERT INTO notifications (resident_id, title, message, type, is_read, created_at)
                    VALUES (NULL, '⏰ Urgent Cutoff Reminder', ?, 'cutoff_warning', 0, ?)
                    """, (f"Tomorrow's meal poll closes at {cutoff_hour}:00 today (approx {mins_left} minutes remaining). Please finalize your choices!", now_str))
                    conn.commit()

            if res_id:
                cursor.execute("""
                SELECT * FROM notifications
                WHERE resident_id IS NULL OR resident_id = ?
                ORDER BY id DESC LIMIT 30
                """, (res_id,))
            else:
                cursor.execute("SELECT * FROM notifications ORDER BY id DESC LIMIT 30")

            rows = [dict(r) for r in cursor.fetchall()]
            unread_count = sum(1 for r in rows if r['is_read'] == 0)
            conn.close()
            self.send_json({"notifications": rows, "unread_count": unread_count})
            return

        conn.close()
        self.send_json({"error": f"Unknown GET endpoint: {path}"}, 404)

    # ------------------ API POST HANDLERS ------------------
    def handle_api_post(self, path, query, body):
        conn = get_db()
        cursor = conn.cursor()

        # 1. Login
        if path in ('/api/auth/login', '/api/login'):
            username = body.get('username', '').strip().lower()
            password = body.get('password', '')

            if not username or not password:
                conn.close()
                self.send_json({"error": "Please provide username and password"}, 400)
                return

            pw_hash = hash_password(password)
            cursor.execute("""
            SELECT u.id, u.username, u.role, u.name, u.resident_id, u.is_active, u.approval_status,
                   r.room_number, r.phone, r.current_status, r.avatar_color
            FROM users u
            LEFT JOIN residents r ON u.resident_id = r.id
            WHERE LOWER(u.username) = ? AND u.password_hash = ?
            """, (username, pw_hash))
            user_row = cursor.fetchone()

            if not user_row:
                conn.close()
                self.send_json({"error": "Invalid username or password"}, 401)
                return

            user = dict(user_row)

            # Check approval status before issuing token
            if user.get('approval_status') == 'pending':
                conn.close()
                self.send_json({
                    "error": f"Your registration for {user.get('room_number') or 'Queens Town'} is currently PENDING APPROVAL by Head Warden Mary. You will be able to log in once the warden verifies your room details.",
                    "status": "pending"
                }, 403)
                return

            if user.get('approval_status') == 'rejected' or user.get('is_active') == 0:
                conn.close()
                self.send_json({
                    "error": "This resident account is inactive or was declined. Please contact Head Warden Mary directly.",
                    "status": "rejected"
                }, 403)
                return

            token = secrets.token_hex(24)
            expires_at = (datetime.now() + timedelta(days=7)).isoformat()
            now_str = datetime.now().isoformat()

            cursor.execute("""
            INSERT INTO sessions (token, user_id, created_at, expires_at)
            VALUES (?, ?, ?, ?)
            """, (token, user['id'], now_str, expires_at))

            cursor.execute("""
            INSERT INTO audit_logs (timestamp, user_role, action, details)
            VALUES (?, ?, 'User Login', ?)
            """, (now_str, user['role'].capitalize(), f"User '{user['username']}' logged in successfully"))

            conn.commit()
            conn.close()
            self.send_json({
                "success": True,
                "token": token,
                "user": user,
                "message": f"Welcome back, {user['name']}!"
            })
            return

        # 1b. Public Resident Self-Registration (Pending Warden Approval)
        elif path in ('/api/auth/register', '/api/register'):
            name = body.get('name', '').strip()
            room_number = body.get('room_number', '').strip()
            phone = body.get('phone', '').strip()
            emergency_contact = body.get('emergency_contact', '').strip()
            college_work = body.get('college_work', '').strip()
            username = body.get('username', '').strip().lower()
            password = body.get('password', '').strip()

            if not name or not room_number or not password:
                conn.close()
                self.send_json({"error": "Name, Room Number, and Password are required"}, 400)
                return

            if not room_number.lower().startswith('room'):
                room_number = f"Room {room_number}"

            if not username:
                username = room_number.lower().replace(" ", "")

            cursor.execute("SELECT id FROM users WHERE LOWER(username) = ?", (username,))
            if cursor.fetchone():
                conn.close()
                self.send_json({"error": f"The username '{username}' is already registered. Please choose another username or sign in."}, 400)
                return

            now_str = datetime.now().isoformat()
            colors = ['#4F46E5', '#EC4899', '#10B981', '#F59E0B', '#8B5CF6', '#06B6D4', '#14B8A6']
            avatar_color = secrets.choice(colors)

            # Insert as PENDING approval (is_active = 0)
            cursor.execute("""
            INSERT INTO residents (name, room_number, phone, emergency_contact, college_work, current_status, avatar_color, is_active, approval_status)
            VALUES (?, ?, ?, ?, ?, 'inside', ?, 0, 'pending')
            """, (name, room_number, phone, emergency_contact, college_work, avatar_color))
            res_id = cursor.lastrowid

            cursor.execute("""
            INSERT INTO users (username, password_hash, role, name, resident_id, created_at, is_active, approval_status)
            VALUES (?, ?, 'resident', ?, ?, ?, 0, 'pending')
            """, (username, hash_password(password), name, res_id, now_str))

            # Send Notification to Head Warden Mary
            cursor.execute("""
            INSERT INTO notifications (resident_id, title, message, type, is_read, created_at)
            VALUES (NULL, '📝 New Resident Awaiting Approval', ?, 'approval_request', 0, ?)
            """, (f"Student '{name}' registered for {room_number} (Mobile: {phone}). Warden verification required.", now_str))

            cursor.execute("""
            INSERT INTO audit_logs (timestamp, user_role, action, details)
            VALUES (?, 'Resident', 'Registration Submitted', ?)
            """, (now_str, f"Student '{name}' registered for {room_number} (Username: {username}). Status: Pending Approval."))

            conn.commit()
            conn.close()

            self.send_json({
                "success": True,
                "pending": True,
                "message": f"Registration submitted for {name} ({room_number})! Your details have been sent to Head Warden Mary for verification. Once approved, you can log in."
            })
            return

        # 2. Logout
        elif path in ('/api/auth/logout', '/api/logout'):
            token = self.get_token_from_request(query)
            if token:
                cursor.execute("DELETE FROM sessions WHERE token = ?", (token,))
                conn.commit()
            conn.close()
            self.send_json({"success": True, "message": "Logged out successfully"})
            return

        # 3. Resident Meal Preferences
        elif path in ('/api/meals/resident', '/api/meals', '/api/meal'):
            user = self.get_authenticated_user(query)
            res_id = body.get('resident_id')
            date_str = body.get('date')

            if user and user['role'] == 'resident':
                res_id = user['resident_id']

            b_val = 1 if body.get('breakfast') else 0
            l_val = 1 if body.get('lunch') else 0
            d_val = 1 if body.get('dinner') else 0
            l_pref = body.get('lunch_pref', 'non_veg')
            l_rice = body.get('lunch_rice', 'kerala_rice')
            d_pref = body.get('dinner_pref', 'non_veg')
            is_warden = (user and user['role'] in ('warden', 'admin')) or body.get('is_warden', False)

            if not res_id or not date_str:
                conn.close()
                self.send_json({"error": "Missing resident_id or date"}, 400)
                return

            cursor.execute("SELECT setting_value FROM system_settings WHERE setting_key = 'cutoff_hour'")
            setting_row = cursor.fetchone()
            cutoff_hour = int(setting_row['setting_value']) if setting_row else 13

            today = date.today()
            target_dt = datetime.strptime(date_str, "%Y-%m-%d").date()
            now = datetime.now()

            if not is_warden and target_dt == (today + timedelta(days=1)):
                if now.hour >= cutoff_hour:
                    conn.close()
                    self.send_json({
                        "error": f"The {cutoff_hour}:00 cutoff for tomorrow's meal poll has passed! Please contact Warden Mary directly for any emergency meal adjustments.",
                        "cutoff_passed": True
                    }, 403)
                    return

            now_str = datetime.now().isoformat()
            cursor.execute("""
            INSERT INTO meal_bookings (resident_id, date, breakfast, lunch, dinner, lunch_pref, lunch_rice, dinner_pref, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(resident_id, date) DO UPDATE SET
                breakfast = excluded.breakfast,
                lunch = excluded.lunch,
                dinner = excluded.dinner,
                lunch_pref = excluded.lunch_pref,
                lunch_rice = excluded.lunch_rice,
                dinner_pref = excluded.dinner_pref,
                updated_at = excluded.updated_at
            """, (res_id, date_str, b_val, l_val, d_val, l_pref, l_rice, d_pref, now_str))

            if is_warden:
                actor = user['name'] if user else 'Warden'
                cursor.execute("""
                INSERT INTO audit_logs (timestamp, user_role, action, details)
                VALUES (?, 'Warden', 'Meal Override', ?)
                """, (now_str, f"{actor} adjusted meal booking for resident #{res_id} on {date_str}"))

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": "Meal preferences saved successfully!"})
            return

        # 4. Movement: Exit
        elif path in ('/api/movement/exit', '/api/exit'):
            user = self.get_authenticated_user(query)
            res_id = body.get('resident_id')
            if user and user['role'] == 'resident':
                res_id = user['resident_id']

            purpose = body.get('purpose', 'College / Work')
            expected_return = body.get('expected_return')
            notes = body.get('notes', '')

            if not res_id or not expected_return:
                conn.close()
                self.send_json({"error": "resident_id and expected_return are required"}, 400)
                return

            cursor.execute("SELECT id FROM movement_logs WHERE resident_id = ? AND status = 'active'", (res_id,))
            if cursor.fetchone():
                conn.close()
                self.send_json({"error": "You already have an active exit open. Please confirm your return first!"}, 400)
                return

            now = datetime.now()
            dep_time = now.strftime("%Y-%m-%d %H:%M:%S")

            cursor.execute("""
            INSERT INTO movement_logs (resident_id, type, departure_time, expected_return, actual_return, purpose, destination, notes, status, created_at)
            VALUES (?, 'day_exit', ?, ?, NULL, ?, NULL, ?, 'active', ?)
            """, (res_id, dep_time, expected_return, purpose, notes, dep_time))

            cursor.execute("UPDATE residents SET current_status = 'outside' WHERE id = ?", (res_id,))
            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": "Exit registered successfully. Stay safe!", "departure_time": dep_time})
            return

        # 5. Movement: Return / Check-in
        elif path in ('/api/movement/return', '/api/return', '/api/checkin'):
            user = self.get_authenticated_user(query)
            res_id = body.get('resident_id')
            if user and user['role'] == 'resident':
                res_id = user['resident_id']

            if not res_id:
                conn.close()
                self.send_json({"error": "resident_id is required"}, 400)
                return

            now = datetime.now()
            ret_time = now.strftime("%Y-%m-%d %H:%M:%S")

            cursor.execute("""
            SELECT id, type FROM movement_logs
            WHERE resident_id = ? AND status = 'active'
            ORDER BY id DESC LIMIT 1
            """, (res_id,))
            active_rec = cursor.fetchone()

            if not active_rec:
                cursor.execute("UPDATE residents SET current_status = 'inside' WHERE id = ?", (res_id,))
                conn.commit()
                conn.close()
                self.send_json({"success": True, "message": "Resident status marked Inside."})
                return

            cursor.execute("UPDATE movement_logs SET actual_return = ?, status = 'returned' WHERE id = ?", (ret_time, active_rec['id']))
            cursor.execute("UPDATE residents SET current_status = 'inside' WHERE id = ?", (res_id,))
            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": "Welcome back! Return check-in recorded.", "return_time": ret_time})
            return

        # 6. Movement: Overnight
        elif path in ('/api/movement/overnight', '/api/overnight'):
            user = self.get_authenticated_user(query)
            res_id = body.get('resident_id')
            if user and user['role'] == 'resident':
                res_id = user['resident_id']

            destination = body.get('destination', 'Home')
            purpose = body.get('purpose', 'Family Visit')
            departure_datetime = body.get('departure_datetime')
            expected_return = body.get('expected_return')
            notes = body.get('notes', '')

            if not res_id or not expected_return:
                conn.close()
                self.send_json({"error": "Missing required fields"}, 400)
                return

            now = datetime.now()
            dep_time = departure_datetime or now.strftime("%Y-%m-%d %H:%M:%S")

            cursor.execute("""
            INSERT INTO movement_logs (resident_id, type, departure_time, expected_return, actual_return, purpose, destination, notes, status, created_at)
            VALUES (?, 'overnight', ?, ?, NULL, ?, ?, ?, 'active', ?)
            """, (res_id, dep_time, expected_return, purpose, destination, notes, now.strftime("%Y-%m-%d %H:%M:%S")))

            cursor.execute("UPDATE residents SET current_status = 'overnight' WHERE id = ?", (res_id,))

            if body.get('opt_out_meals', True):
                try:
                    start_date = datetime.strptime(dep_time.split()[0], "%Y-%m-%d").date()
                    end_date = datetime.strptime(expected_return.split()[0], "%Y-%m-%d").date()
                    curr = start_date
                    while curr <= end_date:
                        cursor.execute("""
                        INSERT INTO meal_bookings (resident_id, date, breakfast, lunch, dinner, updated_at)
                        VALUES (?, ?, 0, 0, 0, ?)
                        ON CONFLICT(resident_id, date) DO UPDATE SET
                            breakfast = 0, lunch = 0, dinner = 0, updated_at = excluded.updated_at
                        """, (res_id, curr.isoformat(), now.isoformat()))
                        curr += timedelta(days=1)
                except Exception as ex:
                    print("Could not auto opt-out meals:", ex)

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": "Overnight absence registered. Safe journey!"})
            return

        # 7. Menu Override
        elif path in ('/api/menu/override', '/api/menu'):
            user = self.get_authenticated_user(query)
            if user and user['role'] not in ('warden', 'admin'):
                conn.close()
                self.send_json({"error": "Access denied: Warden or Admin only"}, 403)
                return

            date_str = body.get('date')
            b_dish = body.get('breakfast')
            l_veg = body.get('lunch_veg')
            l_nonveg = body.get('lunch_non_veg')
            d_veg = body.get('dinner_veg')
            d_nonveg = body.get('dinner_non_veg')
            note = body.get('special_note', 'Menu modified')

            if not date_str:
                conn.close()
                self.send_json({"error": "date is required"}, 400)
                return

            now_str = datetime.now().isoformat()
            cursor.execute("""
            INSERT INTO menu_overrides (date, breakfast, lunch_veg, lunch_non_veg, dinner_veg, dinner_non_veg, special_note, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(date) DO UPDATE SET
                breakfast = excluded.breakfast,
                lunch_veg = excluded.lunch_veg,
                lunch_non_veg = excluded.lunch_non_veg,
                dinner_veg = excluded.dinner_veg,
                dinner_non_veg = excluded.dinner_non_veg,
                special_note = excluded.special_note,
                updated_at = excluded.updated_at
            """, (date_str, b_dish, l_veg, l_nonveg, d_veg, d_nonveg, note, now_str))

            actor = user['name'] if user else 'Warden'
            cursor.execute("""
            INSERT INTO audit_logs (timestamp, user_role, action, details)
            VALUES (?, 'Warden', 'Menu Override', ?)
            """, (now_str, f"{actor} updated menu for date {date_str}: {note}"))

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": f"Menu for {date_str} successfully updated!"})
            return

        # 8. Admin: Resident CRUD via POST (Add, Update, Delete)
        elif path in ('/api/admin/residents', '/api/admin/resident', '/api/admin/residents/add'):
            # Also handle Update/Delete via POST if requested
            action = body.get('action') or body.get('_method', '').upper()
            if action == 'DELETE' or path.endswith('/delete') or path.endswith('/vacate'):
                conn.close()
                return self.handle_api_delete(path, query, body)
            if action in ('PUT', 'UPDATE') or (body.get('id') and not body.get('username')):
                conn.close()
                return self.handle_api_put(path, query, body)

            user = self.get_authenticated_user(query)
            if user and user['role'] != 'admin':
                conn.close()
                self.send_json({"error": "Access denied: Admin role required"}, 403)
                return

            name = body.get('name', '').strip()
            room_number = body.get('room_number', '').strip()
            phone = body.get('phone', '').strip()
            emergency_contact = body.get('emergency_contact', '').strip()
            college_work = body.get('college_work', '').strip()
            username = body.get('username', '').strip().lower() or room_number.lower().replace(" ", "")
            password = body.get('password', 'pass123').strip()

            if not name or not room_number:
                conn.close()
                self.send_json({"error": "Name and Room Number are required"}, 400)
                return

            cursor.execute("SELECT id FROM users WHERE LOWER(username) = ?", (username,))
            if cursor.fetchone():
                conn.close()
                self.send_json({"error": f"Username '{username}' is already taken. Please choose another username."}, 400)
                return

            now_str = datetime.now().isoformat()
            colors = ['#4F46E5', '#EC4899', '#10B981', '#F59E0B', '#8B5CF6', '#06B6D4', '#14B8A6']
            avatar_color = secrets.choice(colors)

            cursor.execute("""
            INSERT INTO residents (name, room_number, phone, emergency_contact, college_work, current_status, avatar_color, is_active)
            VALUES (?, ?, ?, ?, ?, 'inside', ?, 1)
            """, (name, room_number, phone, emergency_contact, college_work, avatar_color))
            res_id = cursor.lastrowid

            cursor.execute("""
            INSERT INTO users (username, password_hash, role, name, resident_id, created_at, is_active)
            VALUES (?, ?, 'resident', ?, ?, ?, 1)
            """, (username, hash_password(password), name, res_id, now_str))

            today = date.today()
            tomorrow = today + timedelta(days=1)
            for d in (today, tomorrow):
                cursor.execute("""
                INSERT OR IGNORE INTO meal_bookings (resident_id, date, breakfast, lunch, dinner, lunch_pref, lunch_rice, dinner_pref, updated_at)
                VALUES (?, ?, 1, 1, 1, 'non_veg', 'kerala_rice', 'non_veg', ?)
                """, (res_id, d.isoformat(), now_str))

            actor = user['name'] if user else 'Admin'
            cursor.execute("""
            INSERT INTO audit_logs (timestamp, user_role, action, details)
            VALUES (?, 'Admin', 'Resident Added', ?)
            """, (now_str, f"{actor} added new resident '{name}' in {room_number} (Username: {username})"))

            conn.commit()
            conn.close()
            self.send_json({
                "success": True,
                "message": f"Resident {name} ({room_number}) added successfully! Login username: '{username}'",
                "resident_id": res_id
            })
            return

        # 9. Admin: Update Settings
        elif path in ('/api/admin/settings', '/api/settings'):
            user = self.get_authenticated_user(query)
            if user and user['role'] != 'admin':
                conn.close()
                self.send_json({"error": "Access denied: Admin role required"}, 403)
                return

            settings = body.get('settings', {})
            for key, val in settings.items():
                cursor.execute("""
                INSERT INTO system_settings (setting_key, setting_value)
                VALUES (?, ?)
                ON CONFLICT(setting_key) DO UPDATE SET setting_value = excluded.setting_value
                """, (key, str(val)))

            now_str = datetime.now().isoformat()
            cursor.execute("""
            INSERT INTO audit_logs (timestamp, user_role, action, details)
            VALUES (?, 'Admin', 'Settings Updated', ?)
            """, (now_str, f"Admin updated system settings: {json.dumps(settings)}"))

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": "System settings updated successfully!"})
            return

        # 10. Admin: Master Menu Template
        elif path in ('/api/admin/menu/template', '/api/menu/template'):
            user = self.get_authenticated_user(query)
            if user and user['role'] not in ('admin', 'warden'):
                conn.close()
                self.send_json({"error": "Access denied: Admin or Warden required"}, 403)
                return

            day_of_week = int(body.get('day_of_week', 0))
            b_dish = body.get('breakfast')
            l_veg = body.get('lunch_veg')
            l_nonveg = body.get('lunch_non_veg')
            d_veg = body.get('dinner_veg')
            d_nonveg = body.get('dinner_non_veg')

            cursor.execute("""
            UPDATE menu_template
            SET breakfast = ?, lunch_veg = ?, lunch_non_veg = ?, dinner_veg = ?, dinner_non_veg = ?
            WHERE day_of_week = ?
            """, (b_dish, l_veg, l_nonveg, d_veg, d_nonveg, day_of_week))

            now_str = datetime.now().isoformat()
            cursor.execute("""
            INSERT INTO audit_logs (timestamp, user_role, action, details)
            VALUES (?, 'Admin', 'Master Menu Template Updated', ?)
            """, (now_str, f"Master weekly template updated for day {day_of_week}"))

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": "Master weekly menu template updated!"})
            return

        # 11. Notifications: Mark Read
        elif path in ('/api/notifications/mark-read', '/api/notifications/read'):
            notif_id = body.get('id')
            mark_all = body.get('all', False)
            user = self.get_authenticated_user(query)

            if mark_all:
                if user and user['role'] == 'resident' and user['resident_id']:
                    cursor.execute("UPDATE notifications SET is_read = 1 WHERE resident_id = ? OR resident_id IS NULL", (user['resident_id'],))
                else:
                    cursor.execute("UPDATE notifications SET is_read = 1")
            elif notif_id:
                cursor.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))

            conn.commit()
            conn.close()
            self.send_json({"success": True})
            return

        # 12. Notifications: Broadcast Alert (Warden / Admin)
        elif path in ('/api/notifications/broadcast', '/api/notifications/send'):
            user = self.get_authenticated_user(query)
            if user and user['role'] not in ('warden', 'admin'):
                conn.close()
                self.send_json({"error": "Access denied: Warden or Admin only"}, 403)
                return

            title = body.get('title', '⏰ 1:00 PM Cutoff Reminder').strip()
            message = body.get('message', '').strip()
            notif_type = body.get('type', 'cutoff_warning')

            if not message:
                message = "Attention Queens Town Residents: The 1:00 PM daily meal cutoff is approaching! Please review your meal bookings for tomorrow."

            now_str = datetime.now().isoformat()
            cursor.execute("""
            INSERT INTO notifications (resident_id, title, message, type, is_read, created_at)
            VALUES (NULL, ?, ?, ?, 0, ?)
            """, (title, message, notif_type, now_str))

            actor = user['name'] if user else 'Warden'
            cursor.execute("""
            INSERT INTO audit_logs (timestamp, user_role, action, details)
            VALUES (?, ?, 'Notification Broadcast', ?)
            """, (now_str, user['role'].capitalize() if user else 'Warden', f"{actor} broadcasted: '{title}'"))

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": "Notification broadcasted to all residents!"})
            return

        # 13. Warden Resident Approval / Rejection
        elif path in ('/api/warden/approve-resident', '/api/admin/approve-resident'):
            user = self.get_authenticated_user(query)
            if user and user['role'] not in ('warden', 'admin'):
                conn.close()
                self.send_json({"error": "Access denied: Warden or Admin only"}, 403)
                return

            res_id = body.get('resident_id')
            action = body.get('action', 'approve').lower()
            actor = user['name'] if user else 'Head Warden Mary'
            now_str = datetime.now().isoformat()

            if not res_id:
                conn.close()
                self.send_json({"error": "resident_id is required"}, 400)
                return

            cursor.execute("SELECT * FROM residents WHERE id = ?", (res_id,))
            res_row = cursor.fetchone()
            if not res_row:
                conn.close()
                self.send_json({"error": "Resident not found"}, 404)
                return

            res_name = res_row['name']
            room_num = res_row['room_number']

            if action == 'approve':
                cursor.execute("UPDATE residents SET approval_status = 'approved', is_active = 1 WHERE id = ?", (res_id,))
                cursor.execute("UPDATE users SET approval_status = 'approved', is_active = 1 WHERE resident_id = ?", (res_id,))

                today = date.today()
                tomorrow = today + timedelta(days=1)
                for d in (today, tomorrow):
                    cursor.execute("""
                    INSERT OR IGNORE INTO meal_bookings (resident_id, date, breakfast, lunch, dinner, lunch_pref, lunch_rice, dinner_pref, updated_at)
                    VALUES (?, ?, 1, 1, 1, 'non_veg', 'kerala_rice', 'non_veg', ?)
                    """, (res_id, d.isoformat(), now_str))

                cursor.execute("""
                INSERT INTO audit_logs (timestamp, user_role, action, details)
                VALUES (?, 'Warden', 'Resident Approved', ?)
                """, (now_str, f"{actor} approved registration of {res_name} in {room_num}"))

                cursor.execute("""
                INSERT INTO notifications (resident_id, title, message, type, is_read, created_at)
                VALUES (?, '🎉 Account Approved', ?, 'announcement', 0, ?)
                """, (res_id, f"Welcome to Queens Town! Head Warden Mary has verified your room and approved your account.", now_str))

                conn.commit()
                conn.close()
                self.send_json({
                    "success": True,
                    "message": f"Resident {res_name} ({room_num}) has been APPROVED and activated! Default meals are now scheduled."
                })
                return

            elif action == 'reject':
                cursor.execute("UPDATE residents SET approval_status = 'rejected', is_active = 0 WHERE id = ?", (res_id,))
                cursor.execute("UPDATE users SET approval_status = 'rejected', is_active = 0 WHERE resident_id = ?", (res_id,))

                cursor.execute("""
                INSERT INTO audit_logs (timestamp, user_role, action, details)
                VALUES (?, 'Warden', 'Resident Declined', ?)
                """, (now_str, f"{actor} declined registration of {res_name} in {room_num}"))

                conn.commit()
                conn.close()
                self.send_json({
                    "success": True,
                    "message": f"Registration for {res_name} has been rejected."
                })
                return

        # 14. Complaints: Submit New
        elif path in ('/api/complaints', '/api/complaint', '/api/complaints/new'):
            user = self.get_authenticated_user(query)
            if not user:
                conn.close()
                self.send_json({"error": "Authentication required"}, 401)
                return

            res_id = user['resident_id'] if user['role'] == 'resident' else body.get('resident_id')
            category = body.get('category', 'Room Maintenance').strip()
            subject = body.get('subject', '').strip()
            description = body.get('description', '').strip()

            if not res_id or not subject or not description:
                conn.close()
                self.send_json({"error": "Subject and description are required"}, 400)
                return

            now_str = datetime.now().isoformat()
            cursor.execute("""
            INSERT INTO complaints (resident_id, category, subject, description, status, created_at)
            VALUES (?, ?, ?, ?, 'Open', ?)
            """, (res_id, category, subject, description, now_str))
            comp_id = cursor.lastrowid

            cursor.execute("SELECT name, room_number FROM residents WHERE id = ?", (res_id,))
            res_row = cursor.fetchone()
            r_name = res_row['name'] if res_row else 'Resident'
            r_room = res_row['room_number'] if res_row else ''

            cursor.execute("""
            INSERT INTO notifications (resident_id, title, message, type, is_read, created_at)
            VALUES (NULL, 'New Resident Complaint', ?, 'complaint_alert', 0, ?)
            """, (f"{r_name} ({r_room}) submitted a complaint: '{subject}' ({category})", now_str))

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": "Complaint submitted successfully. Head Warden Mary has been notified.", "id": comp_id})
            return

        # 15. Complaints: Update Status (Warden/Admin)
        elif path in ('/api/complaints/update', '/api/complaints/resolve'):
            user = self.get_authenticated_user(query)
            if user and user['role'] not in ('warden', 'admin'):
                conn.close()
                self.send_json({"error": "Access denied: Warden or Admin only"}, 403)
                return

            comp_id = body.get('complaint_id') or body.get('id')
            new_status = body.get('status', 'In Progress')
            warden_remarks = body.get('warden_remarks', '').strip()

            if not comp_id:
                conn.close()
                self.send_json({"error": "complaint_id is required"}, 400)
                return

            now_str = datetime.now().isoformat()
            resolved_at = now_str if new_status == 'Resolved' else None

            cursor.execute("""
            UPDATE complaints
            SET status = ?, warden_remarks = ?, resolved_at = COALESCE(?, resolved_at)
            WHERE id = ?
            """, (new_status, warden_remarks, resolved_at, comp_id))

            cursor.execute("SELECT resident_id, subject FROM complaints WHERE id = ?", (comp_id,))
            c_row = cursor.fetchone()
            if c_row and c_row['resident_id']:
                cursor.execute("""
                INSERT INTO notifications (resident_id, title, message, type, is_read, created_at)
                VALUES (?, 'Complaint Status Update', ?, 'announcement', 0, ?)
                """, (c_row['resident_id'], f"Your complaint '{c_row['subject']}' status is now: {new_status}. Remarks: {warden_remarks or 'None'}", now_str))

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": f"Complaint #{comp_id} updated to {new_status}."})
            return

        # 16. Vacate Resident (Warden/Admin)
        elif path in ('/api/warden/vacate-resident', '/api/admin/vacate-resident'):
            user = self.get_authenticated_user(query)
            if user and user['role'] not in ('warden', 'admin'):
                conn.close()
                self.send_json({"error": "Access denied: Warden or Admin only"}, 403)
                return

            res_id = body.get('resident_id')
            vacate_date = body.get('vacate_date') or date.today().isoformat()
            vacate_reason = body.get('vacate_reason', 'Course Completed / Relocated').strip()
            clearance_status = body.get('clearance_status', 'Cleared').strip()
            actor = user['name'] if user else 'Warden Mary'

            if not res_id:
                conn.close()
                self.send_json({"error": "resident_id is required"}, 400)
                return

            cursor.execute("SELECT name, room_number FROM residents WHERE id = ?", (res_id,))
            res_row = cursor.fetchone()
            if not res_row:
                conn.close()
                self.send_json({"error": "Resident not found"}, 404)
                return

            res_name = res_row['name']
            room_num = res_row['room_number']
            now_str = datetime.now().isoformat()

            cursor.execute("""
            UPDATE residents
            SET is_active = 0, current_status = 'vacated', vacate_date = ?, vacate_reason = ?, clearance_status = ?
            WHERE id = ?
            """, (vacate_date, vacate_reason, clearance_status, res_id))

            cursor.execute("UPDATE users SET is_active = 0 WHERE resident_id = ?", (res_id,))
            cursor.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE resident_id = ?)", (res_id,))

            cursor.execute("""
            UPDATE meal_bookings
            SET breakfast = 0, lunch = 0, dinner = 0, updated_at = ?
            WHERE resident_id = ? AND date >= ?
            """, (now_str, res_id, vacate_date))

            cursor.execute("""
            INSERT INTO audit_logs (timestamp, user_role, action, details)
            VALUES (?, 'Warden', 'Resident Vacated', ?)
            """, (now_str, f"{actor} vacated {res_name} from {room_num}. Clearance: {clearance_status}, Reason: {vacate_reason}"))

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": f"Resident {res_name} ({room_num}) marked as vacated. Room is now available."})
            return

        # 17. Reinstate Resident (Warden/Admin)
        elif path in ('/api/warden/reinstate-resident', '/api/admin/reinstate-resident'):
            user = self.get_authenticated_user(query)
            if user and user['role'] not in ('warden', 'admin'):
                conn.close()
                self.send_json({"error": "Access denied: Warden or Admin only"}, 403)
                return

            res_id = body.get('resident_id')
            actor = user['name'] if user else 'Warden Mary'

            if not res_id:
                conn.close()
                self.send_json({"error": "resident_id is required"}, 400)
                return

            now_str = datetime.now().isoformat()
            cursor.execute("""
            UPDATE residents
            SET is_active = 1, current_status = 'inside', vacate_date = NULL, vacate_reason = NULL
            WHERE id = ?
            """, (res_id,))
            cursor.execute("UPDATE users SET is_active = 1 WHERE resident_id = ?", (res_id,))

            cursor.execute("SELECT name, room_number FROM residents WHERE id = ?", (res_id,))
            r_info = cursor.fetchone()
            res_name = r_info['name'] if r_info else 'Resident'

            cursor.execute("""
            INSERT INTO audit_logs (timestamp, user_role, action, details)
            VALUES (?, 'Warden', 'Resident Reinstated', ?)
            """, (now_str, f"{actor} reinstated {res_name} to active status"))

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": f"Resident {res_name} has been reinstated and activated."})
            return

        print(f"[404] Unknown POST endpoint requested: {path}, query: {query}, body: {body}")
        conn.close()
        self.send_json({"error": f"Unknown POST endpoint: {path}. Please restart server if you recently updated code."}, 404)

    # ------------------ API PUT HANDLERS ------------------
    def handle_api_put(self, path, query, body):
        conn = get_db()
        cursor = conn.cursor()

        if path in ('/api/admin/residents', '/api/admin/resident'):
            user = self.get_authenticated_user(query)
            if user and user['role'] != 'admin':
                conn.close()
                self.send_json({"error": "Access denied: Admin role required"}, 403)
                return

            res_id = body.get('id')
            name = body.get('name')
            room_number = body.get('room_number')
            phone = body.get('phone')
            emergency_contact = body.get('emergency_contact')
            college_work = body.get('college_work')
            password = body.get('password')

            if not res_id or not name or not room_number:
                conn.close()
                self.send_json({"error": "id, name, and room_number are required"}, 400)
                return

            cursor.execute("""
            UPDATE residents
            SET name = ?, room_number = ?, phone = ?, emergency_contact = ?, college_work = ?
            WHERE id = ?
            """, (name, room_number, phone, emergency_contact, college_work, res_id))

            cursor.execute("UPDATE users SET name = ? WHERE resident_id = ?", (name, res_id))

            if password and password.strip():
                pw_hash = hash_password(password.strip())
                cursor.execute("UPDATE users SET password_hash = ? WHERE resident_id = ?", (pw_hash, res_id))

            now_str = datetime.now().isoformat()
            cursor.execute("""
            INSERT INTO audit_logs (timestamp, user_role, action, details)
            VALUES (?, 'Admin', 'Resident Updated', ?)
            """, (now_str, f"Resident #{res_id} ({name}, {room_number}) details updated"))

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": f"Resident {name} updated successfully!"})
            return

        conn.close()
        self.send_json({"error": f"Unknown PUT endpoint: {path}"}, 404)

    # ------------------ API DELETE HANDLERS ------------------
    def handle_api_delete(self, path, query, body):
        conn = get_db()
        cursor = conn.cursor()

        if path in ('/api/admin/residents', '/api/admin/resident') or path.endswith('/delete') or path.endswith('/vacate'):
            user = self.get_authenticated_user(query)
            if user and user['role'] != 'admin':
                conn.close()
                self.send_json({"error": "Access denied: Admin role required"}, 403)
                return

            res_id = body.get('id') or query.get('id', [None])[0]
            if not res_id:
                conn.close()
                self.send_json({"error": "resident id is required"}, 400)
                return

            cursor.execute("UPDATE residents SET is_active = 0 WHERE id = ?", (res_id,))
            cursor.execute("UPDATE users SET is_active = 0 WHERE resident_id = ?", (res_id,))
            cursor.execute("DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE resident_id = ?)", (res_id,))

            now_str = datetime.now().isoformat()
            cursor.execute("""
            INSERT INTO audit_logs (timestamp, user_role, action, details)
            VALUES (?, 'Admin', 'Resident Deactivated', ?)
            """, (now_str, f"Resident #{res_id} vacated/deactivated"))

            conn.commit()
            conn.close()
            self.send_json({"success": True, "message": "Resident vacated and deactivated successfully."})
            return

        conn.close()
        self.send_json({"error": f"Unknown DELETE endpoint: {path}"}, 404)

class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True

def run_server(port=PORT):
    init_db()
    server_address = ('', port)
    httpd = ThreadedHTTPServer(server_address, QueensTownAPIHandler)
    print(f"Queens Town Smart PG Management System running at http://localhost:{port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server.")
        httpd.server_close()

if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    run_server(port)
