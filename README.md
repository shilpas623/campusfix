# CampusFix – Campus Facility Maintenance & Issue Tracking System

A full-stack, database-driven web application built with **Python 3.12+, Django 6.1, SQLite, HTML5, CSS3, and JavaScript** for reporting, tracking, assigning, and resolving campus facility maintenance issues.

## Key Features
- **Strict 3NF 7-Table Relational Schema:** `UserProfile`, `Building`, `Category`, `TechnicianSkill` (M:N junction table), `MaintenanceIssue`, `IssueAssignment`, and `MaintenanceLog`.
- **Database Constraints:** Primary Keys, Foreign Keys, `UNIQUE`, `NOT NULL`, SQL-level `DEFAULT` (`db_default`), and `CHECK` constraints (`urgency` 1–5, `estimated_cost >= 0`, `floors >= 1`, `sla_hours >= 1`).
- **Full CRUD & Conditional Retrieval:** Django `ModelForm` creation and editing with whitespace trimming and duplicate prevention, conditional database search/filter (`Q` lookups), Staff master-data CRUD (`/manage/`), Fetch API asynchronous resolution, and cascade-safe deletion.
- **Authentication & RBAC:** Student-only self-registration, Staff promotion via Admin, CSRF-protected `POST` logout, server-side `@role_required` access control, file upload/download, and session/cookie state management.

## Demo Login Credentials (Synthetic Seed Data)
- **Staff Account 1:** `staff_alex` / `StaffPass@2026`
- **Staff Account 2:** `staff_sam` / `StaffPass@2026`
- **Student Account 1:** `student_maya` / `StudentPass@2026`
- **Student Account 2:** `student_liam` / `StudentPass@2026`

## Local Setup Instructions (Requires Python 3.12+)
1. Open a terminal inside the `campusfix_project` folder.
2. Create and activate a virtual environment, install dependencies, apply migrations, and start the server:
   ```bash
   python -m venv venv
   venv\Scripts\activate        # Mac/Linux: source venv/bin/activate
   pip install -r requirements.txt
   python manage.py migrate
   python manage.py runserver
   ```
   