# Queens Town Smart PG Management System (Kakkanad)

A secure, mobile-friendly web application for **Queens Town Premium Ladies Hostel, Kakkanad** featuring role-based authentication, an Admin Management Panel, digital registers, an automated meal booking system, Warden vacate & clearance controls, and an in-app maintenance & complaints desk.

---

## Brand Theme & Styling

The application is styled with a premium, elegant aesthetic suited for a premier ladies hostel:
- **Primary Color:** `#1a433e` (Deep Forest Teal)
- **Accent Color:** `#e6e4d1` (Warm Parchment Cream)
- **Background:** `#f2f0e4` (Soft Linen Cream)
- **Typography & Clean UI:** Unwanted/tacky emojis removed in favor of crisp typography, clean status badges, and refined SVG indicators.

---

## Login Credentials & Role Separation

The portal features a unified Home Screen with **Sign In** and **New Resident Registration** tabs.

### New Resident Registration with Warden Approval Workflow
To prevent unauthorized sign-ups or misleading information, a strict verification workflow is enforced:
1. **Student Registration:** New residents register with their Name, Room Number, Mobile, Parent/Emergency Phone, College/Workplace, and password.
2. **Pending State:** Upon submission, the account is created in `pending` status (`is_active = 0`). The student is informed that their room allocation is being verified. Login attempts before approval are safely blocked.
3. **Head Warden Verification:** 
   - A **`Pending Approvals`** tab appears on Warden Mary's dashboard with an alert count badge showing pending registrations.
   - Includes WhatsApp and direct phone links to confirm room allocation with the student or parent.
4. **Activation:** Once Warden Mary clicks **`[Approve & Activate]`**, the account is activated, default opt-in meals are scheduled, and the resident can log in immediately.

### Existing Accounts & One-Click Demo Access

| Role | Username | Password | Purpose & Privileges |
| :--- | :--- | :--- | :--- |
| **Resident** (e.g. Ananya) | `room204` | `pass123` | Personal meal preferences, 1-click day exit & return check-in, overnight leave request, complaints desk. |
| **Resident** (e.g. Sneha) | `room102` | `pass123` | Resident account for Room 102. |
| **Head Warden** | `warden` | `warden123` | Real-time occupancy monitor, overdue return alerts, approvals, complaints desk, vacate & clearance control. |
| **Kitchen Staff** | `kitchen` | `kitchen123` | High-visibility portion counters (Veg vs Non-Veg, Kerala Red Rice vs Small White Rice), searchable room checklist, 1-click print-ready sheet. |
| **System Admin** | `admin` | `admin123` | Full Admin Panel: Add new residents, edit resident room/phone info, reset passwords, vacate management, edit 7-day recurring menu template, and change cutoff hours. |

---

## Resident Complaints & Maintenance Request Desk

Residents can raise repair and maintenance issues directly through their portal:
1. **Resident Submission:**
   - Categories: Plumbing & Washroom, Electrical & Lights/Fan, Room Furniture & Maintenance, Food & Mess Quality, WiFi & Internet, Housekeeping & Cleanliness, Hostel Amenities & Security, Other.
   - Resident enters subject and detailed description.
   - Instant in-app notification is delivered to Head Warden Mary.
2. **Warden Resolution:**
   - Head Warden Mary has a dedicated **`Resident Complaints`** tab with an active badge counter for open tickets.
   - Warden can update status to **Open**, **In Progress**, or **Resolved** and add official remarks (e.g., "Plumber visited, tap washer replaced.").
   - Resolving or updating the status triggers an instant notification on the resident's device.

---

## Warden Vacate & Clearance Management

When a resident completes their course, semester, or shifts out:
1. **Clearance Verification Checklist:**
   - Keys handed over (room key and cupboard keys).
   - Room furniture & electrical fixtures inspected and verified intact.
   - Mess bill & monthly rent dues settled.
   - Caution deposit refund status (Refunded / Adjusted / Pending).
2. **Automated Deactivation & Meal Cancellation:**
   - Setting a resident to **Vacated** automatically revokes active login sessions and marks their status as `vacated` (`is_active = 0`).
   - All upcoming meal bookings from the effective vacate date are automatically cancelled to `0`, preventing food wastage.
   - An entry is logged in the permanent hostel audit trail.
3. **Vacated Archive & Reinstatement:**
   - An archive table displays all past vacated residents, reasons, and clearance status.
   - If a student returns for an internship or next semester, the warden can click **`[Reinstate Resident]`** to immediately restore active status.

---

## Automated Resident Cutoff Notification System

To ensure no resident misses the meal poll cutoff while at college or work, a multi-tier notification system is active:

1. **Native Browser & Mobile Push Alerts:**
   - Hostellers click `[Enable Push Alert]` on their portal.
   - Triggers native desktop & mobile push notifications at key milestones (**60 mins, 30 mins, 15 mins, and 5 mins** before the 1:00 PM cutoff).
   - Accompanied by a synthesized pleasant dual-tone chime sound (`[Test Chime]`).
2. **Interactive Notification Bell in Header:**
   - Displays real-time unread count badges.
   - Click the bell to open the notification tray listing cutoff warnings, complaint updates, special meal announcements, and movement alerts.
   - Includes 1-click `[Mark read]`.
3. **Dynamic Visual Urgency Bar:**
   - Displays time remaining for tomorrow's 1:00 PM cutoff.
   - Turns amber when less than 1 hour remains.
   - Turns red when less than 15 minutes remain with urgent countdown timer.
4. **Warden WhatsApp Group Reminder:**
   - From the Warden Dashboard (`Cutoff Alerts & WhatsApp` tab), the warden can click **`[Open WhatsApp with Pre-filled Message]`** to blast a formatted alert into the Queens Town WhatsApp group with 1 tap.
5. **Instant In-App Broadcast:**
   - The warden can send an instant in-app alert to all residents directly from their dashboard.

---

## Core Features & Problem Solutions

1. **WhatsApp Meal Poll Replacement (Opt-Out Model):**
   - Every resident is pre-booked for breakfast, lunch, and dinner.
   - Hostellers only toggle off meals they want to skip before the 1:00 PM cutoff.
   - Custom choices for Veg vs Non-Veg and Kerala Red Rice (*കുത്തരി*) vs Small White Rice.
2. **Digital Going-Out Register:**
   - Replaces physical paper registers.
   - Server-side authoritative departure timestamps and 1-tap return check-in.
   - Prevents duplicate open exits.
3. **Overnight / Home Register:**
   - Logs destination, purpose, departure, and expected return date.
   - Optional automatic opt-out of meals during absence dates.
4. **Kitchen Dashboard & Print Sheet:**
   - Real-time aggregation of meal portions with instant breakdowns.
   - Clean printable sheet formatted for kitchen cooks.
5. **Warden Overdue Alert System:**
   - Automatically highlights any resident whose declared expected return time has passed with direct phone links.

---

## How to Run

1. Double-click **`start.bat`** (or run `python run.py` in PowerShell/Terminal).
2. Open your web browser at:
   ```
   http://localhost:8080
   ```
