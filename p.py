import os
import sys
from datetime import date, datetime, timedelta

import psycopg2
import psycopg2.extras
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker


# =====================================================================
# CONFIG
# =====================================================================
DB_CONFIG = {
    "host": "localhost",
    "port": "5432",
    "dbname": "tgk_aquaforge_hrms",
    "user": "postgres",
    "password": "jeevan123",
}

COMPANY_NAME = "TGK AquaForge Pvt Ltd"
NOTICE_PERIOD_DAYS = 45
CHART_FOLDER = "charts"
WIDTH = 72

CHART_COLORS = {
    "primary": "#1F4E79", "secondary": "#2E8B57", "accent": "#C0504D",
    "gold": "#C9A227", "purple": "#6A4C93", "grid": "#DADFE3", "text": "#2B2B2B",
}
CHART_PALETTE = [CHART_COLORS["primary"], CHART_COLORS["secondary"], CHART_COLORS["gold"],
                 CHART_COLORS["purple"], CHART_COLORS["accent"], "#5B8FA8"]

# Thresholds used across health scoring, alerts and insights.
# Kept in one place so business rules are easy to tune.
ATTRITION_WATCH_PERCENT = 10
ATTRITION_CRITICAL_PERCENT = 20
NOTICE_PERIOD_ALERT_COUNT = 3
PAYROLL_SPIKE_GROWTH_PERCENT = 25
MANAGEMENT_SPAN_WIDE = 12
MANAGEMENT_SPAN_NARROW = 4


# =====================================================================
# DB HELPERS
# =====================================================================
def get_connection():
    return psycopg2.connect(**DB_CONFIG)


def get_dict_cursor(conn):
    return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)


############################################################
# TERMINAL HELPERS
############################################################
def header(title, subtitle=None):
    """Top-level screen banner. Keeps every screen visually consistent."""
    print()
    print("=" * WIDTH)
    print(title.center(WIDTH))
    if subtitle:
        print(subtitle.center(WIDTH))
    print("=" * WIDTH)


def section(title):
    """A labelled sub-block inside a screen (Company, Workforce, etc.)."""
    print(f"\n  {title.upper()}")
    print("  " + "-" * (WIDTH - 2))


def rule():
    print("-" * WIDTH)


def kv(label, value, w=24):
    print(f"  {label:<{w}}: {value}")


def bullet(text, marker="-"):
    print(f"   {marker} {text}")


def pause():
    input("\nPress Enter to continue...")


def ask_yes_no(prompt):
    return input(prompt).strip().lower() in ("y", "yes")


def read_int(prompt, allow_blank=False):
    while True:
        v = input(prompt).strip()
        if allow_blank and v == "":
            return None
        try:
            return int(v)
        except ValueError:
            print("Please enter a valid whole number.")


def read_float(prompt, allow_blank=False):
    while True:
        v = input(prompt).strip()
        if allow_blank and v == "":
            return None
        try:
            return float(v)
        except ValueError:
            print("Please enter a valid number.")


def read_date(prompt, allow_blank=False, default_today=False):
    while True:
        v = input(prompt).strip()
        if v == "" and allow_blank:
            return None
        if v == "" and default_today:
            return date.today()
        try:
            return datetime.strptime(v, "%Y-%m-%d").date()
        except ValueError:
            print("Please enter the date as YYYY-MM-DD.")


def add_working_days(start_date, working_days):
    current, added = start_date, 0
    while added < working_days:
        current += timedelta(days=1)
        if current.weekday() < 5:
            added += 1
    return current


def working_days_between(start_date, end_date):
    if end_date <= start_date:
        return 0
    count, current = 0, start_date
    while current < end_date:
        current += timedelta(days=1)
        if current.weekday() < 5:
            count += 1
    return count



def format_indian_number(number, decimals=0):
    if number is None:
        return "-"

    negative = number < 0
    number = abs(number)

    whole_part = int(number)
    grouped_digits = str(whole_part)

    if len(grouped_digits) > 3:
        last_three = grouped_digits[-3:]
        remaining = grouped_digits[:-3]
        groups = []
        while len(remaining) > 2:
            groups.insert(0, remaining[-2:])
            remaining = remaining[:-2]
        if remaining:
            groups.insert(0, remaining)
        grouped_digits = ",".join(groups) + "," + last_three

    result = grouped_digits
    if decimals > 0:
        fraction = round((number - whole_part) * (10 ** decimals))
        result += "." + str(fraction).zfill(decimals)

    return "-" + result if negative else result


def format_currency(amount):
    """Full rupee value using Indian comma grouping, e.g. Rs. 4,25,252.00"""
    if amount is None:
        return "-"
    return "Rs. " + format_indian_number(amount, decimals=2)


def format_currency_short(amount):
    """Compact rupee value using Lakh / Crore, e.g. Rs. 1.25 Cr, Rs. 8.40 L"""
    if amount is None:
        return "-"
    if abs(amount) >= 1_00_00_000:
        return f"Rs. {format_indian_number(amount / 1_00_00_000, decimals=2)} Cr"
    if abs(amount) >= 1_00_000:
        return f"Rs. {format_indian_number(amount / 1_00_000, decimals=2)} L"
    return "Rs. " + format_indian_number(amount, decimals=0)


def format_percent(value):
    return "-" if value is None else f"{value:.1f}%"


# =====================================================================
# LOOKUPS
# =====================================================================
def get_departments(conn):
    cur = get_dict_cursor(conn)
    cur.execute("SELECT department_id, department_name FROM departments ORDER BY department_name;")
    rows = cur.fetchall()
    cur.close()
    return rows


def choose_department(conn):
    departments = get_departments(conn)
    print("\nDepartments:")
    for d in departments:
        print(f"  {d['department_id']}. {d['department_name']}")
    return read_int("Choose department number: ")


def choose_org_level():
    levels = ["CEO", "Department Head", "Manager", "Team Lead", "Employee"]
    print("\nOrganization Levels:")
    for i, lvl in enumerate(levels, start=1):
        print(f"  {i}. {lvl}")
    choice = read_int("Choose level number: ")
    return levels[choice - 1] if choice and 1 <= choice <= len(levels) else None


def get_employee_by_id(conn, employee_id):
    cur = get_dict_cursor(conn)
    cur.execute("SELECT * FROM employees WHERE employee_id = %s;", (employee_id,))
    row = cur.fetchone()
    cur.close()
    return row


def get_department_name(conn, department_id):
    cur = get_dict_cursor(conn)
    cur.execute("SELECT department_name FROM departments WHERE department_id = %s;", (department_id,))
    row = cur.fetchone()
    cur.close()
    return row["department_name"] if row else "Unknown"


def get_manager_name(conn, manager_id):
    if manager_id is None:
        return "None (Top of hierarchy)"
    m = get_employee_by_id(conn, manager_id)
    return f"{m['first_name']} {m['last_name']} ({m['designation']})" if m else "Unknown"


def get_salary_history(conn, employee_id):
    cur = get_dict_cursor(conn)
    cur.execute(
        "SELECT salary_year, annual_salary, effective_date FROM salary_history "
        "WHERE employee_id = %s ORDER BY salary_year;", (employee_id,),
    )
    rows = cur.fetchall()
    cur.close()
    return rows


def get_resignation_details(conn, employee_id):
    cur = get_dict_cursor(conn)
    cur.execute("SELECT * FROM resignations WHERE employee_id = %s;", (employee_id,))
    row = cur.fetchone()
    cur.close()
    return row


# =====================================================================
# COMPANY METRICS
# =====================================================================
def get_company_snapshot(conn):
    cur = get_dict_cursor(conn)
    cur.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM departments)                                        AS dept_count,
            (SELECT COUNT(*) FROM employees)                                           AS total_employees,
            (SELECT COUNT(*) FROM employees WHERE employment_status = 'Active')        AS active_count,
            (SELECT COUNT(*) FROM employees WHERE employment_status = 'Notice Period') AS notice_count,
            (SELECT COUNT(*) FROM employees WHERE employment_status = 'Resigned')      AS resigned_count,
            (SELECT COALESCE(SUM(base_salary), 0) FROM employees
                WHERE employment_status != 'Resigned')                                 AS total_payroll,
            (SELECT COALESCE(AVG(base_salary), 0) FROM employees
                WHERE employment_status != 'Resigned')                                 AS avg_salary;
        """
    )
    s = cur.fetchone()
    cur.close()
    total = s["total_employees"] or 1
    s["attrition_rate"] = s["resigned_count"] / total * 100
    s["retention_rate"] = 100 - s["attrition_rate"]
    return s


def get_largest_department(conn):
    cur = get_dict_cursor(conn)
    cur.execute(
        "SELECT d.department_name, COUNT(e.employee_id) AS headcount FROM departments d "
        "JOIN employees e ON e.department_id = d.department_id GROUP BY d.department_name "
        "ORDER BY headcount DESC LIMIT 1;"
    )
    row = cur.fetchone()
    cur.close()
    return row


def get_costliest_department(conn):
    cur = get_dict_cursor(conn)
    cur.execute(
        "SELECT d.department_name, SUM(e.base_salary) AS total_cost FROM departments d "
        "JOIN employees e ON e.department_id = d.department_id WHERE e.employment_status != 'Resigned' "
        "GROUP BY d.department_name ORDER BY total_cost DESC LIMIT 1;"
    )
    row = cur.fetchone()
    cur.close()
    return row


def get_payroll_year_range(conn):
    cur = get_dict_cursor(conn)
    cur.execute("SELECT MIN(salary_year) AS first_year, MAX(salary_year) AS last_year FROM salary_history;")
    yr = cur.fetchone()
    cur.execute("SELECT SUM(annual_salary) AS total FROM salary_history WHERE salary_year = %s;", (yr["first_year"],))
    first_total = cur.fetchone()["total"] or 0
    cur.execute("SELECT SUM(annual_salary) AS total FROM salary_history WHERE salary_year = %s;", (yr["last_year"],))
    last_total = cur.fetchone()["total"] or 0
    cur.close()
    growth = ((last_total - first_total) / first_total * 100) if first_total > 0 else 0
    return {"first_year": yr["first_year"], "last_year": yr["last_year"],
            "first_year_total": first_total, "last_year_total": last_total, "growth_percent": growth}


def get_org_level_breakdown(conn):
    cur = get_dict_cursor(conn)
    cur.execute(
        """
        SELECT org_level, COUNT(*) AS total FROM employees GROUP BY org_level
        ORDER BY CASE org_level
            WHEN 'CEO' THEN 1 WHEN 'Department Head' THEN 2 WHEN 'Manager' THEN 3
            WHEN 'Team Lead' THEN 4 WHEN 'Employee' THEN 5 END;
        """
    )
    rows = cur.fetchall()
    cur.close()
    return rows


def get_department_stats(conn):
    """Headcount, payroll cost, and department head for every department."""
    cur = get_dict_cursor(conn)
    stats = []
    for d in get_departments(conn):
        cur.execute(
            "SELECT first_name, last_name FROM employees "
            "WHERE department_id = %s AND org_level = 'Department Head';", (d["department_id"],),
        )
        head = cur.fetchone()
        head_name = f"{head['first_name']} {head['last_name']}" if head else "Not assigned"
        cur.execute("SELECT COUNT(*) AS c FROM employees WHERE department_id = %s;", (d["department_id"],))
        headcount = cur.fetchone()["c"]
        cur.execute(
            "SELECT COALESCE(SUM(base_salary), 0) AS s FROM employees "
            "WHERE department_id = %s AND employment_status != 'Resigned';", (d["department_id"],),
        )
        cost = cur.fetchone()["s"]
        cur.execute(
            "SELECT COUNT(*) AS c FROM employees WHERE department_id = %s AND employment_status = 'Resigned';",
            (d["department_id"],),
        )
        resigned = cur.fetchone()["c"]
        stats.append({
            "name": d["department_name"], "head": head_name, "headcount": headcount,
            "cost": cost, "resigned": resigned,
            "attrition": (resigned / headcount * 100) if headcount else 0,
        })
    cur.close()
    return stats


############################################################
# COMPANY HEALTH SCORE

############################################################
def get_company_health(conn, snapshot, payroll, department_stats):
    # Retention Weight - out of 40
    retention_weight = (snapshot["retention_rate"] / 100) * 40

    # Payroll Stability Weight - out of 30
    # Ideal growth band is 0% to 25%. Outside that band, points taper off.
    growth = payroll["growth_percent"]
    if growth < 0:
        payroll_weight = 10  # shrinking payroll is a warning sign, not a bonus
    elif growth <= PAYROLL_SPIKE_GROWTH_PERCENT:
        payroll_weight = 30
    else:
        # every 10% of growth beyond the healthy band costs 5 points
        excess = growth - PAYROLL_SPIKE_GROWTH_PERCENT
        payroll_weight = max(10, 30 - (excess / 10) * 5)

    # Workforce Stability Weight - out of 30
    total_employees = snapshot["total_employees"] or 1
    notice_ratio = snapshot["notice_count"] / total_employees
    departments_without_head = sum(1 for d in department_stats if d["head"] == "Not assigned")
    total_departments = len(department_stats) or 1

    workforce_weight = 30
    workforce_weight -= min(15, notice_ratio * 100)  # notice period pressure
    workforce_weight -= (departments_without_head / total_departments) * 15  # org gaps
    workforce_weight = max(0, workforce_weight)

    score = retention_weight + payroll_weight + workforce_weight
    score = round(max(0, min(100, score)), 1)

    if score >= 85:
        rating = "Excellent"
    elif score >= 70:
        rating = "Healthy"
    elif score >= 55:
        rating = "Stable"
    elif score >= 40:
        rating = "Watch"
    else:
        rating = "Critical"

    return {
        "score": score,
        "rating": rating,
        "retention_weight": round(retention_weight, 1),
        "payroll_weight": round(payroll_weight, 1),
        "workforce_weight": round(workforce_weight, 1),
        "departments_without_head": departments_without_head,
    }


############################################################
# INSIGHTS, ALERTS AND RECOMMENDATIONS

############################################################
def generate_insights(conn, snapshot, payroll, largest_dept, costliest_dept, department_stats):
    insights = []

    insights.append(
        f"Payroll has grown {payroll['growth_percent']:.1f}% since {payroll['first_year']}, "
        f"now at {format_currency_short(payroll['last_year_total'])}."
    )
    insights.append(
        f"{largest_dept['department_name']} is the largest team with {largest_dept['headcount']} employees."
    )
    insights.append(
        f"{costliest_dept['department_name']} carries the highest payroll cost "
        f"at {format_currency_short(costliest_dept['total_cost'])}."
    )

    if department_stats:
        best_retention = min(department_stats, key=lambda d: d["attrition"])
        insights.append(
            f"{best_retention['name']} has the lowest attrition among all departments "
            f"({best_retention['attrition']:.1f}%)."
        )

    if snapshot["attrition_rate"] < ATTRITION_WATCH_PERCENT:
        insights.append(f"Attrition remains healthy at {format_percent(snapshot['attrition_rate'])}.")

    return insights


def generate_alerts(conn, snapshot, payroll, department_stats):
    alerts = []

    if snapshot["notice_count"] >= NOTICE_PERIOD_ALERT_COUNT:
        alerts.append(f"{snapshot['notice_count']} employees are currently serving notice period.")

    if snapshot["attrition_rate"] >= ATTRITION_CRITICAL_PERCENT:
        alerts.append(f"Attrition is critical at {format_percent(snapshot['attrition_rate'])}.")
    elif snapshot["attrition_rate"] >= ATTRITION_WATCH_PERCENT:
        alerts.append(f"Attrition is trending high at {format_percent(snapshot['attrition_rate'])}.")

    unheaded = [d["name"] for d in department_stats if d["head"] == "Not assigned"]
    if unheaded:
        alerts.append(f"No Department Head assigned for: {', '.join(unheaded)}.")

    if payroll["growth_percent"] >= PAYROLL_SPIKE_GROWTH_PERCENT:
        alerts.append(f"Payroll spike detected: {payroll['growth_percent']:.1f}% growth since {payroll['first_year']}.")

    high_attrition_depts = [d["name"] for d in department_stats if d["attrition"] >= ATTRITION_CRITICAL_PERCENT]
    if high_attrition_depts:
        alerts.append(f"High departmental attrition in: {', '.join(high_attrition_depts)}.")

    return alerts


def generate_recommendations(conn, snapshot, payroll, department_stats, health):
    recommendations = []

    if health["rating"] in ("Watch", "Critical"):
        recommendations.append("Schedule a leadership review of workforce health this week.")

    if snapshot["attrition_rate"] >= ATTRITION_WATCH_PERCENT:
        recommendations.append("Launch a targeted retention plan for at-risk departments.")

    if health["departments_without_head"] > 0:
        recommendations.append("Appoint Department Heads for unstaffed leadership positions.")

    if payroll["growth_percent"] >= PAYROLL_SPIKE_GROWTH_PERCENT:
        recommendations.append("Review the highest-cost department's payroll for efficiency opportunities.")

    if snapshot["notice_count"] >= NOTICE_PERIOD_ALERT_COUNT:
        recommendations.append("Plan hiring or internal backfills ahead of upcoming relieving dates.")

    if not recommendations:
        recommendations.append("No urgent action required. Continue routine monitoring.")

    return recommendations


# =====================================================================
# DASHBOARD - Executive Snapshot
# =====================================================================
def show_dashboard(conn):
    s = get_company_snapshot(conn)
    largest = get_largest_department(conn)
    costliest = get_costliest_department(conn)
    payroll = get_payroll_year_range(conn)
    department_stats = get_department_stats(conn)
    health = get_company_health(conn, s, payroll, department_stats)

    insights = generate_insights(conn, s, payroll, largest, costliest, department_stats)
    alerts = generate_alerts(conn, s, payroll, department_stats)
    recommendations = generate_recommendations(conn, s, payroll, department_stats, health)

    header(COMPANY_NAME, f"Executive Dashboard  |  {datetime.now():%d %b %Y, %I:%M %p}")

    section("Company Health")
    kv("Health Score", f"{health['score']} / 100")
    kv("Rating", health["rating"])
    kv("Risk Level", "Low" if health["rating"] in ("Excellent", "Healthy")
       else "Elevated" if health["rating"] == "Stable"
       else "High" if health["rating"] == "Watch" else "Critical")

    section("Workforce Summary")
    kv("Total Employees", s["total_employees"])
    kv("Active / Notice / Resigned", f"{s['active_count']} / {s['notice_count']} / {s['resigned_count']}")
    kv("Retention Rate", format_percent(s["retention_rate"]))

    section("Payroll Summary")
    kv("Total Payroll", format_currency_short(s["total_payroll"]))
    kv("Payroll Growth", f"{payroll['growth_percent']:.1f}% since {payroll['first_year']}")

    section("Organization Summary")
    kv("Departments", s["dept_count"])
    kv("Largest Department", f"{largest['department_name']} ({largest['headcount']})")

    section("Top Insights")
    for line in insights[:4]:
        bullet(line)

    if alerts:
        section("Attention Required")
        for line in alerts:
            bullet(line, marker="!")

    section("Recommendations")
    for line in recommendations[:3]:
        bullet(line)

    rule()


# =====================================================================
# WORKFORCE
# =====================================================================
def workforce_menu(conn):
    while True:
        header("Workforce")
        s = get_company_snapshot(conn)
        section("Summary")
        kv("Active", s["active_count"])
        kv("Notice Period", s["notice_count"])
        kv("Resigned", s["resigned_count"])
        print("\n  1. List All Employees\n  2. Add Employee\n  3. Update Employee\n  4. Remove Employee"
              "\n  5. Search Employee\n  6. Record Resignation\n  7. Mark Relieved\n  8. Back\n")
        choice = input("  Select option: ").strip()
        actions = {"1": list_all_employees, "2": add_employee, "3": update_employee,
                   "4": remove_employee, "5": search_employee_menu,
                   "6": record_resignation, "7": mark_relieved}
        if choice == "8":
            break
        elif choice in actions:
            actions[choice](conn)
        else:
            print("Invalid option.")
            pause()


def list_all_employees(conn):
    cur = get_dict_cursor(conn)
    cur.execute(
        "SELECT e.employee_id, e.employee_code, e.first_name, e.last_name, d.department_name, "
        "e.designation, e.employment_status FROM employees e "
        "JOIN departments d ON d.department_id = e.department_id ORDER BY e.employee_id;"
    )
    rows = cur.fetchall()
    cur.close()

    header("Employee List")
    active = sum(1 for r in rows if r["employment_status"] == "Active")
    dept_counts = {}
    for r in rows:
        dept_counts[r["department_name"]] = dept_counts.get(r["department_name"], 0) + 1
    top_dept = max(dept_counts, key=dept_counts.get) if dept_counts else "-"

    section("Summary")
    kv("Total Employees", len(rows))
    kv("Active", active)
    kv("Largest Department", f"{top_dept} ({dept_counts.get(top_dept, 0)})")

    if ask_yes_no("\n  Show full list? (yes/no): "):
        section("Details")
        print(f"  {'ID':<5}{'Code':<10}{'Name':<22}{'Department':<16}{'Status':<14}")
        rule()
        for r in rows:
            print(f"  {r['employee_id']:<5}{r['employee_code']:<10}{r['first_name']+' '+r['last_name']:<22}"
                  f"{r['department_name']:<16}{r['employment_status']:<14}")
    rule()
    pause()


def add_employee(conn):
    header("Add Employee")
    first_name = input("First name: ").strip()
    last_name = input("Last name: ").strip()
    email = input("Email: ").strip()
    mobile_number = input("Mobile number: ").strip()
    department_id = choose_department(conn)
    designation = input("Designation: ").strip()
    org_level = choose_org_level()
    if org_level is None:
        print("Invalid organization level. Aborting.")
        pause()
        return
    manager_id = None if org_level == "CEO" else read_int("Manager's Employee ID: ")
    joining_date = read_date("Joining date (YYYY-MM-DD), blank for today: ", default_today=True)
    base_salary = read_float("Annual base salary: ")

    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO employees (employee_code, first_name, last_name, email, mobile_number, "
            "department_id, designation, org_level, manager_id, joining_date, base_salary, employment_status) "
            "VALUES ('TEMP0000', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'Active') RETURNING employee_id;",
            (first_name, last_name, email, mobile_number, department_id, designation,
             org_level, manager_id, joining_date, base_salary),
        )
        new_id = cur.fetchone()[0]
        new_code = f"EMP{new_id:04d}"
        cur.execute("UPDATE employees SET employee_code = %s WHERE employee_id = %s;", (new_code, new_id))
        cur.execute(
            "INSERT INTO salary_history (employee_id, salary_year, annual_salary, effective_date) "
            "VALUES (%s, %s, %s, %s);", (new_id, date.today().year, base_salary, joining_date),
        )
        conn.commit()
        cur.close()
        section("Result")
        kv("Employee ID", new_id)
        kv("Employee Code", new_code)
        print("  Employee added successfully.")
    except psycopg2.Error as error:
        conn.rollback()
        print(f"\nCould not add employee: {error}")
    pause()


def update_employee(conn):
    header("Update Employee")
    employee_id = read_int("Employee ID to update: ")
    e = get_employee_by_id(conn, employee_id)
    if e is None:
        print("No employee found.")
        pause()
        return
    print(f"\nUpdating: {e['first_name']} {e['last_name']} ({e['designation']}). Blank keeps current value.\n")
    first_name = input(f"First name [{e['first_name']}]: ").strip() or e["first_name"]
    last_name = input(f"Last name [{e['last_name']}]: ").strip() or e["last_name"]
    email = input(f"Email [{e['email']}]: ").strip() or e["email"]
    mobile_number = input(f"Mobile [{e['mobile_number']}]: ").strip() or e["mobile_number"]
    designation = input(f"Designation [{e['designation']}]: ").strip() or e["designation"]
    salary_in = input(f"Base salary [{e['base_salary']}]: ").strip()
    base_salary = float(salary_in) if salary_in else e["base_salary"]

    try:
        cur = conn.cursor()
        cur.execute(
            "UPDATE employees SET first_name=%s, last_name=%s, email=%s, mobile_number=%s, "
            "designation=%s, base_salary=%s WHERE employee_id=%s;",
            (first_name, last_name, email, mobile_number, designation, base_salary, employee_id),
        )
        conn.commit()
        cur.close()
        print("\nUpdated successfully.")
    except psycopg2.Error as error:
        conn.rollback()
        print(f"\nCould not update employee: {error}")
    pause()


def remove_employee(conn):
    header("Remove Employee")
    employee_id = read_int("Employee ID to remove: ")
    e = get_employee_by_id(conn, employee_id)
    if e is None:
        print("No employee found.")
        pause()
        return
    if not ask_yes_no(f"Remove {e['first_name']} {e['last_name']}? (yes/no): "):
        print("Cancelled.")
        pause()
        return
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM employees WHERE employee_id = %s;", (employee_id,))
        conn.commit()
        cur.close()
        print("\nRemoved successfully.")
    except psycopg2.Error as error:
        conn.rollback()
        print("\nCould not remove employee - they may be a manager for others. Reassign first.")
        print(f"Details: {error}")
    pause()


def search_employee_menu(conn):
    header("Search Employee")
    print("\n  1. By Employee ID\n  2. By Email\n  3. By Mobile Number\n")
    choice = input("  Select option: ").strip()
    employee = None
    cur = get_dict_cursor(conn)
    if choice == "1":
        employee = get_employee_by_id(conn, read_int("Employee ID: "))
    elif choice == "2":
        cur.execute("SELECT * FROM employees WHERE email = %s;", (input("Email: ").strip(),))
        employee = cur.fetchone()
    elif choice == "3":
        cur.execute("SELECT * FROM employees WHERE mobile_number = %s;", (input("Mobile: ").strip(),))
        employee = cur.fetchone()
    else:
        print("Invalid option.")
    cur.close()
    if employee is None:
        print("\nNo matching employee found.")
        pause()
        return
    show_employee_profile(conn, employee["employee_id"])


def record_resignation(conn):
    header("Record Resignation")
    employee_id = read_int("Employee ID: ")
    e = get_employee_by_id(conn, employee_id)
    if e is None:
        print("No employee found.")
        pause()
        return
    if e["employment_status"] != "Active":
        print(f"Already marked as '{e['employment_status']}'.")
        pause()
        return
    resignation_date = read_date("Resignation date (YYYY-MM-DD), blank for today: ", default_today=True)
    relieving_date = add_working_days(resignation_date, NOTICE_PERIOD_DAYS)
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO resignations (employee_id, resignation_date, notice_period_days, "
            "expected_relieving_date, status) VALUES (%s, %s, %s, %s, 'Pending');",
            (employee_id, resignation_date, NOTICE_PERIOD_DAYS, relieving_date),
        )
        cur.execute("UPDATE employees SET employment_status = 'Notice Period' WHERE employee_id = %s;", (employee_id,))
        conn.commit()
        cur.close()
        print(f"\nRecorded. Expected relieving date: {relieving_date}")
    except psycopg2.Error as error:
        conn.rollback()
        print(f"\nCould not record resignation: {error}")
    pause()


def mark_relieved(conn):
    header("Mark Relieved")
    employee_id = read_int("Employee ID: ")
    if get_resignation_details(conn, employee_id) is None:
        print("No resignation record found.")
        pause()
        return
    try:
        cur = conn.cursor()
        cur.execute("UPDATE resignations SET status = 'Relieved' WHERE employee_id = %s;", (employee_id,))
        cur.execute("UPDATE employees SET employment_status = 'Resigned' WHERE employee_id = %s;", (employee_id,))
        conn.commit()
        cur.close()
        print("\nMarked as relieved.")
    except psycopg2.Error as error:
        conn.rollback()
        print(f"\nCould not update record: {error}")
    pause()


def show_employee_profile(conn, employee_id):
    """
    Progressive disclosure profile view.
    Order: Executive Summary -> Quick Information -> Quick Actions -> Full Details (on request).
    """
    e = get_employee_by_id(conn, employee_id)
    if e is None:
        print("\nNo employee found.")
        pause()
        return
    dept = get_department_name(conn, e["department_id"])
    manager = get_manager_name(conn, e["manager_id"])
    salary_history = get_salary_history(conn, employee_id)
    resignation = get_resignation_details(conn, employee_id)

    header(f"Employee Profile - {e['employee_code']}", f"{e['first_name']} {e['last_name']}")

    section("Executive Summary")
    print(f"  {e['first_name']} {e['last_name']} is a {e['designation']} in {dept}, "
          f"currently {e['employment_status']}.")
    if salary_history:
        kv("Current Annual Salary", format_currency(salary_history[-1]["annual_salary"]))

    section("Quick Information")
    kv("Department", dept)
    kv("Level", e["org_level"])
    kv("Manager", manager)
    kv("Joined", e["joining_date"])

    if e["employment_status"] in ("Notice Period", "Resigned") and resignation is not None:
        kv("Resignation Status", resignation["status"])
        if resignation["status"] == "Pending":
            kv("Days Remaining", working_days_between(date.today(), resignation["expected_relieving_date"]))

    section("Quick Actions")
    print("  Use Workforce -> Update Employee / Record Resignation / Mark Relieved for actions on this record.")

    if ask_yes_no("\n  Show full details (contact info, salary journey)? (yes/no): "):
        section("Contact")
        kv("Email", e["email"])
        kv("Mobile", e["mobile_number"])

        section("Salary Journey")
        for r in salary_history:
            print(f"    {r['salary_year']}  {format_currency(r['annual_salary']):<22}{r['effective_date']}")
        if len(salary_history) >= 2 and salary_history[0]["annual_salary"]:
            growth = ((salary_history[-1]["annual_salary"] - salary_history[0]["annual_salary"])
                      / salary_history[0]["annual_salary"] * 100)
            print(f"    Growth since {salary_history[0]['salary_year']}: {format_percent(growth)}")

        if e["employment_status"] in ("Notice Period", "Resigned") and resignation is not None:
            section("Notice Period Details")
            kv("Resigned on", resignation["resignation_date"])
            kv("Relieving date", resignation["expected_relieving_date"])

    rule()
    pause()


# =====================================================================
# PAYROLL
# =====================================================================
def payroll_menu(conn):
    while True:
        header("Payroll")
        print("\n  1. Salary History for an Employee\n  2. Company Payroll Summary\n"
              "  3. Apply Annual 10% Increment\n  4. Back\n")
        choice = input("  Select option: ").strip()
        if choice == "1":
            view_salary_history_for_employee(conn)
        elif choice == "2":
            view_company_payroll_summary(conn)
        elif choice == "3":
            apply_annual_increment(conn)
        elif choice == "4":
            break
        else:
            print("Invalid option.")
            pause()


def view_salary_history_for_employee(conn):
    e = get_employee_by_id(conn, read_int("Employee ID: "))
    if e is None:
        print("No employee found.")
        pause()
        return
    header(f"Salary History - {e['first_name']} {e['last_name']}")
    for r in get_salary_history(conn, e["employee_id"]):
        print(f"  {r['salary_year']}  {format_currency(r['annual_salary']):<22}{r['effective_date']}")
    pause()


def view_company_payroll_summary(conn):
    header("Company Payroll Summary")
    cur = get_dict_cursor(conn)
    cur.execute(
        "SELECT salary_year, SUM(annual_salary) AS total, AVG(annual_salary) AS avg "
        "FROM salary_history GROUP BY salary_year ORDER BY salary_year;"
    )
    rows = cur.fetchall()
    cur.close()
    section("Payroll by Year")
    print(f"  {'Year':<8}{'Total':<24}{'Average':<20}")
    rule()
    for r in rows:
        print(f"  {r['salary_year']:<8}{format_currency(r['total']):<24}{format_currency(r['avg']):<20}")
    pause()


def apply_annual_increment(conn):
    header("Apply Annual Increment")
    cur = get_dict_cursor(conn)
    cur.execute("SELECT MAX(salary_year) AS latest FROM salary_history;")
    next_year = cur.fetchone()["latest"] + 1
    if not ask_yes_no(f"Apply 10% increment for {next_year}? (yes/no): "):
        print("Cancelled.")
        pause()
        return
    cur.execute(
        "SELECT DISTINCT ON (sh.employee_id) sh.employee_id, sh.annual_salary FROM salary_history sh "
        "JOIN employees e ON e.employee_id = sh.employee_id WHERE e.employment_status = 'Active' "
        "ORDER BY sh.employee_id, sh.salary_year DESC;"
    )
    rows = cur.fetchall()
    cur.close()

    count = 0
    try:
        cur = conn.cursor()
        for r in rows:
            new_salary = round(float(r["annual_salary"]) * 1.10, 2)
            cur.execute(
                "INSERT INTO salary_history (employee_id, salary_year, annual_salary, effective_date) "
                "VALUES (%s, %s, %s, %s) ON CONFLICT (employee_id, salary_year) DO NOTHING;",
                (r["employee_id"], next_year, new_salary, date(next_year, 4, 1)),
            )
            cur.execute("UPDATE employees SET base_salary = %s WHERE employee_id = %s;", (new_salary, r["employee_id"]))
            count += 1
        conn.commit()
        cur.close()
        print(f"\nIncrement applied for {count} employees for {next_year}.")
    except psycopg2.Error as error:
        conn.rollback()
        print(f"\nCould not apply increment: {error}")
    pause()


# =====================================================================
# ORGANIZATION - Executive Organization Summary
# =====================================================================
def organization_menu(conn):
    while True:
        header("Organization")
        print("\n  1. Department Portfolio\n  2. Executive Organization Summary\n  3. Back\n")
        choice = input("  Select option: ").strip()
        if choice == "1":
            show_department_portfolio(conn)
        elif choice == "2":
            show_organization_summary(conn)
        elif choice == "3":
            break
        else:
            print("Invalid option.")
            pause()


def show_department_portfolio(conn):
    header("Department Portfolio")
    stats = get_department_stats(conn)
    for s in stats:
        print(f"\n  {s['name']}")
        kv("Head", s["head"])
        kv("Employees", s["headcount"])
        kv("Payroll cost", format_currency(s["cost"]))
    largest = max(stats, key=lambda x: x["headcount"])
    costliest = max(stats, key=lambda x: x["cost"])
    section("Insight")
    print(f"  {largest['name']} has the largest headcount; {costliest['name']} carries the highest payroll cost.")
    rule()
    pause()


def show_organization_summary(conn):
    header("Executive Organization Summary")
    levels = get_org_level_breakdown(conn)
    total = sum(r["total"] for r in levels) or 1

    section("Organization Levels & Headcount")
    for r in levels:
        pct = r["total"] / total * 100
        print(f"  {r['org_level']:<18}{r['total']:>4}   ({pct:4.1f}%)")

    cur = get_dict_cursor(conn)
    cur.execute("SELECT first_name, last_name, department_id FROM employees WHERE org_level='Department Head' ORDER BY department_id;")
    heads = cur.fetchall()
    cur.execute("SELECT COUNT(*) AS c FROM employees WHERE org_level='Manager';")
    managers = cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) AS c FROM employees WHERE org_level='Team Lead';")
    leads = cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) AS c FROM employees WHERE org_level='Employee';")
    staff = cur.fetchone()["c"]
    cur.close()

    section("Department Heads")
    if heads:
        for h in heads:
            dept_name = get_department_name(conn, h["department_id"])
            print(f"  {h['first_name']} {h['last_name']:<15} - {dept_name}")
    else:
        print("  No department heads currently assigned.")

    section("Leadership Layer")
    kv("Managers", managers)
    kv("Team Leads", leads)
    kv("Employees", staff)

    span = staff / managers if managers else 0
    if span == 0:
        insight = "No managers in place to support frontline employees."
    elif span > MANAGEMENT_SPAN_WIDE:
        insight = f"Management span is wide (~{span:.0f} per manager); consider adding leadership depth."
    elif span < MANAGEMENT_SPAN_NARROW:
        insight = f"Management span is narrow (~{span:.0f} per manager); structure is leadership-heavy."
    else:
        insight = f"Management span (~{span:.0f} per manager) is healthy."

    section("Organization Insight")
    print(f"  {insight}")
    rule()
    pause()


# =====================================================================
# ANALYTICS - Executive Business Intelligence Reports (Power BI style)
# =====================================================================

REPORT_SOURCE = "PostgreSQL HRMS Database"


# ---------------------------------------------------------------------
ANALYTICS_COLORS = {
    "blue": "#1F4E79",     # Workforce
    "green": "#2E8B57",    # Positive
    "red": "#C0504D",      # Attrition / Risk
    "orange": "#C9A227",   # Payroll
    "purple": "#6A4C93",   # Organization
    "gray": "#8C8C8C",     # Neutral
    "grid": "#DADFE3",
    "text": "#2B2B2B",
    "subtext": "#666666",
}

# Categorical palette used ONLY when bars represent distinct categories
# (e.g. one bar per department). Departments must look the same way
# in every report, so the same ordered palette is reused everywhere.
ANALYTICS_PALETTE = [
    ANALYTICS_COLORS["blue"], ANALYTICS_COLORS["purple"], ANALYTICS_COLORS["orange"],
    ANALYTICS_COLORS["green"], ANALYTICS_COLORS["gray"], "#5B8FA8",
]


############################################################
# SHARED REPORT BUILDING BLOCKS

############################################################
def get_financial_year_label(payroll):
    return f"FY {payroll['first_year']}-{payroll['last_year']}"


def style_subplot(ax):
    """Common soft-grid, no-border look applied to every chart panel."""
    ax.set_facecolor("white")
    ax.grid(axis="y", color=ANALYTICS_COLORS["grid"], linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.tick_params(labelsize=8.5)
    ax.title.set_fontsize(11)


def add_report_header(fig, title, subtitle, payroll):
    """
    Title + subtitle + reporting period / generated date / source line.
    Placed identically at the top of every grouped report page.
    """
    period_text = (
        f"Reporting Period: {payroll['first_year']} - {payroll['last_year']}   |   "
        f"Generated: {datetime.now():%d %b %Y, %I:%M %p}   |   Source: {REPORT_SOURCE}"
    )
    fig.text(0.5, 0.975, title, ha="center", fontsize=17, fontweight="bold", color=ANALYTICS_COLORS["text"])
    fig.text(0.5, 0.951, subtitle, ha="center", fontsize=10.5, color=ANALYTICS_COLORS["subtext"])
    fig.text(0.5, 0.932, period_text, ha="center", fontsize=8, color="#888888")


def add_report_footer(fig, payroll):
    """Company name, financial year and data source. Same on every page."""
    footer = f"Generated from {REPORT_SOURCE}   |   {COMPANY_NAME}   |   {get_financial_year_label(payroll)}"
    fig.text(0.5, 0.012, footer, ha="center", fontsize=7.5, color="#999999")


def add_kpi_strip(fig, kpis, top=0.905, height=0.075):
    """
    A single row of KPI tiles placed under the header and above the
    chart grid, e.g. Employees | Attrition | Payroll | Avg Salary.
    Only the KPIs relevant to that specific report are passed in.
    """
    ax = fig.add_axes([0.05, top - height, 0.90, height])
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.axis("off")

    n = len(kpis)
    for i, (label, value, color) in enumerate(kpis):
        cx = (i + 0.5) / n
        ax.text(cx, 0.62, str(value), ha="center", va="center",
                fontsize=16, fontweight="bold", color=color, transform=ax.transAxes)
        ax.text(cx, 0.12, label.upper(), ha="center", va="center",
                fontsize=8.5, color=ANALYTICS_COLORS["subtext"], transform=ax.transAxes)
        if i > 0:
            ax.axvline(i / n, ymin=0.05, ymax=0.95, color=ANALYTICS_COLORS["grid"], linewidth=1)
    return ax


def save_report(fig, filename):
    os.makedirs(CHART_FOLDER, exist_ok=True)
    path = os.path.join(CHART_FOLDER, filename)
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"  Saved: {path}")
    return path


def add_bar_value_and_percent(ax, bars, values, total, value_formatter=lambda v: f"{v:.0f}"):
    """
    Requirement: every bar must show its actual value AND its share of
    the total as a percentage, e.g.  Rs. 1.25 Cr  /  31%
    """
    total = total or 1
    y_span = ax.get_ylim()[1] or 1
    for bar, value in zip(bars, values):
        percent = value / total * 100
        ax.text(
            bar.get_x() + bar.get_width() / 2, bar.get_height() + y_span * 0.015,
            f"{value_formatter(value)}\n{percent:.0f}%",
            ha="center", va="bottom", fontsize=7.5, color=ANALYTICS_COLORS["text"],
        )


def print_report_explanation(business_question, why_it_matters, insights, recommendations):
    """
    The short business-language block printed below every grouped
    report: what the report is for, what it shows, and what to do
    about it. Kept concise on purpose - executives, not analysts.
    """
    print(f"\n  Business Question : {business_question}")
    print(f"  Why It Matters     : {why_it_matters}")
    print("  Top Insights       :")
    for line in insights[:5]:
        bullet(line)
    print("  Recommendations    :")
    for line in recommendations[:3]:
        bullet(line)
    rule()


############################################################
# REPORT 1 - EXECUTIVE SUMMARY 
############################################################
def show_executive_summary_report(conn):
    s = get_company_snapshot(conn)
    payroll = get_payroll_year_range(conn)
    department_stats = get_department_stats(conn)
    health = get_company_health(conn, s, payroll, department_stats)
    largest = get_largest_department(conn)
    costliest = get_costliest_department(conn)

    insights = generate_insights(conn, s, payroll, largest, costliest, department_stats)
    alerts = generate_alerts(conn, s, payroll, department_stats)
    recommendations = generate_recommendations(conn, s, payroll, department_stats, health)

    header("Executive Summary", get_financial_year_label(payroll))

    section("Company Health")
    kv("Health Score", f"{health['score']} / 100")
    kv("Rating", health["rating"])

    section("Executive KPIs")
    kv("Total Payroll", format_currency_short(s["total_payroll"]))
    kv("Payroll Growth", f"{payroll['growth_percent']:.1f}% since {payroll['first_year']}")
    kv("Retention Rate", format_percent(s["retention_rate"]))
    kv("Attrition Rate", format_percent(s["attrition_rate"]))
    kv("Employees on Notice", s["notice_count"])

    section("Top Insights")
    for line in insights[:5]:
        bullet(line)

    section("Business Risks")
    if alerts:
        for line in alerts:
            bullet(line, marker="!")
    else:
        bullet("No material business risks detected at this time.")

    section("Recommendations")
    for line in recommendations[:4]:
        bullet(line)

    rule()
    pause()


############################################################
# REPORT 2 - WORKFORCE INTELLIGENCE (single dashboard image)

############################################################
def build_workforce_intelligence_report(conn):
    s = get_company_snapshot(conn)
    payroll = get_payroll_year_range(conn)
    department_stats = get_department_stats(conn)

    tenure_df = pd.read_sql(
        "SELECT e.joining_date, COALESCE(r.resignation_date, CURRENT_DATE) AS end_date "
        "FROM employees e LEFT JOIN resignations r ON r.employee_id = e.employee_id;", conn,
    )
    tenure_df["tenure_years"] = (
        pd.to_datetime(tenure_df["end_date"]) - pd.to_datetime(tenure_df["joining_date"])
    ).dt.days / 365.25
    tenure_df["joining_year"] = pd.to_datetime(tenure_df["joining_date"]).dt.year

    joins = pd.read_sql("SELECT EXTRACT(YEAR FROM joining_date)::int AS yr, COUNT(*) AS joined FROM employees GROUP BY yr;", conn)
    exits = pd.read_sql("SELECT EXTRACT(YEAR FROM resignation_date)::int AS yr, COUNT(*) AS exited FROM resignations GROUP BY yr;", conn)
    flow_df = pd.merge(joins, exits, on="yr", how="outer").fillna(0).sort_values("yr")

    avg_tenure = tenure_df["tenure_years"].mean()

    fig = plt.figure(figsize=(14, 10), dpi=150)
    fig.patch.set_facecolor("white")

    add_report_header(fig, "Workforce Intelligence",
                       "Hiring, attrition, experience and tenure at a glance", payroll)
    add_kpi_strip(fig, [
        ("Employees", s["total_employees"], ANALYTICS_COLORS["blue"]),
        ("Active", s["active_count"], ANALYTICS_COLORS["blue"]),
        ("Attrition Rate", format_percent(s["attrition_rate"]), ANALYTICS_COLORS["red"]),
        ("Retention Rate", format_percent(s["retention_rate"]), ANALYTICS_COLORS["green"]),
        ("Avg Tenure", f"{avg_tenure:.1f} yrs", ANALYTICS_COLORS["gray"]),
    ])

    grid = fig.add_gridspec(2, 2, hspace=0.48, wspace=0.28, top=0.79, bottom=0.12, left=0.08, right=0.96)
    ax_flow = fig.add_subplot(grid[0, 0])
    ax_dept_attrition = fig.add_subplot(grid[0, 1])
    ax_experience = fig.add_subplot(grid[1, 0])
    ax_tenure = fig.add_subplot(grid[1, 1])

    # --- Panel 1: Hiring vs Attrition by year -----------------------
    style_subplot(ax_flow)
    x, w = flow_df["yr"], 0.35
    b1 = ax_flow.bar(x - w / 2, flow_df["joined"], w, color=ANALYTICS_COLORS["blue"], label="Hired", zorder=3)
    b2 = ax_flow.bar(x + w / 2, flow_df["exited"], w, color=ANALYTICS_COLORS["red"], label="Attrition", zorder=3)
    for xv, joined_v, exited_v in zip(x, flow_df["joined"], flow_df["exited"]):
        ax_flow.text(xv - w / 2, joined_v, f"{int(joined_v)}", ha="center", va="bottom", fontsize=7.5)
        ax_flow.text(xv + w / 2, exited_v, f"{int(exited_v)}", ha="center", va="bottom", fontsize=7.5)
    ax_flow.set_title("Hiring vs Attrition", fontweight="bold", color=ANALYTICS_COLORS["text"])
    ax_flow.set_xlabel("Year")
    ax_flow.set_ylabel("Employees (Count)")
    ax_flow.set_xticks(x)
    ax_flow.legend(frameon=False, fontsize=8, loc="upper left")

    # --- Panel 2: Department Attrition -------------------------------
    style_subplot(ax_dept_attrition)
    dept_names = [d["name"] for d in department_stats]
    resigned_counts = [d["resigned"] for d in department_stats]
    total_resigned = sum(resigned_counts) or 1
    bars = ax_dept_attrition.bar(dept_names, resigned_counts, color=ANALYTICS_PALETTE[:len(dept_names)], zorder=3)
    for bar, d in zip(bars, department_stats):
        ax_dept_attrition.text(
            bar.get_x() + bar.get_width() / 2, bar.get_height(),
            f"{d['resigned']}\n{d['attrition']:.0f}% attr.",
            ha="center", va="bottom", fontsize=7.5,
        )
    ax_dept_attrition.set_title("Department Attrition", fontweight="bold", color=ANALYTICS_COLORS["text"])
    ax_dept_attrition.set_xlabel("Department")
    ax_dept_attrition.set_ylabel("Resigned Employees (Count)")
    ax_dept_attrition.tick_params(axis="x", rotation=20)

    # --- Panel 3: Experience Distribution (tenure bands) -------------
    style_subplot(ax_experience)
    bins = [0, 1, 3, 5, 100]
    labels = ["< 1 yr", "1-3 yrs", "3-5 yrs", "5+ yrs"]
    tenure_df["band"] = pd.cut(tenure_df["tenure_years"], bins=bins, labels=labels, right=False)
    band_counts = tenure_df["band"].value_counts().reindex(labels).fillna(0)
    total_employees_band = band_counts.sum() or 1
    bars = ax_experience.bar(labels, band_counts, color=ANALYTICS_COLORS["blue"], zorder=3)
    add_bar_value_and_percent(ax_experience, bars, band_counts, total_employees_band, value_formatter=lambda v: f"{int(v)}")
    ax_experience.set_title("Experience Distribution", fontweight="bold", color=ANALYTICS_COLORS["text"])
    ax_experience.set_xlabel("Years of Service")
    ax_experience.set_ylabel("Employees (Count)")

    # --- Panel 4: Employee Tenure by joining-year cohort -------------
    style_subplot(ax_tenure)
    tenure_by_cohort = tenure_df.groupby("joining_year")["tenure_years"].mean().sort_index()
    ax_tenure.plot(tenure_by_cohort.index, tenure_by_cohort.values, marker="o", markersize=8,
                   linewidth=2.5, color=ANALYTICS_COLORS["blue"], zorder=3)
    for yr, val in tenure_by_cohort.items():
        ax_tenure.annotate(f"{val:.1f}y", (yr, val), textcoords="offset points", xytext=(0, 9),
                            ha="center", fontsize=7.5, color=ANALYTICS_COLORS["text"])
    ax_tenure.set_title("Employee Tenure by Joining Cohort", fontweight="bold", color=ANALYTICS_COLORS["text"])
    ax_tenure.set_xlabel("Joining Year")
    ax_tenure.set_ylabel("Average Tenure (Years)")
    ax_tenure.set_xticks(list(tenure_by_cohort.index))

    add_report_footer(fig, payroll)
    save_report(fig, "workforce_analytics.png")

    highest_attrition_dept = max(department_stats, key=lambda d: d["attrition"]) if department_stats else None
    largest_band = band_counts.idxmax() if band_counts.sum() else "-"
    insights = []
    if highest_attrition_dept:
        insights.append(f"{highest_attrition_dept['name']} has the highest departmental attrition at {highest_attrition_dept['attrition']:.1f}%.")
    insights.append(f"Most employees fall in the '{largest_band}' experience band.")
    latest_flow = flow_df.iloc[-1]
    insights.append(f"In {int(latest_flow['yr'])}, {int(latest_flow['joined'])} employees joined and {int(latest_flow['exited'])} exited.")
    insights.append(f"Average tenure across the company is {avg_tenure:.1f} years.")

    recommendations = ["Prioritize retention efforts in the highest-attrition department."]
    if largest_band == "< 1 yr":
        recommendations.append("Strengthen onboarding; a large share of the workforce is still early-tenure.")
    recommendations.append("Track tenure by joining cohort each year to spot early-attrition patterns.")

    print_report_explanation(
        business_question="Is the company hiring effectively and retaining experienced employees?",
        why_it_matters="Combines hiring, attrition, experience mix and tenure into one workforce story for leadership.",
        insights=insights,
        recommendations=recommendations,
    )


############################################################
# REPORT 3 - PAYROLL INTELLIGENCE (single dashboard image)

############################################################
def build_payroll_intelligence_report(conn):
    s = get_company_snapshot(conn)
    payroll = get_payroll_year_range(conn)
    department_stats = get_department_stats(conn)

    growth_df = pd.read_sql(
        "SELECT salary_year, SUM(annual_salary) AS total FROM salary_history GROUP BY salary_year ORDER BY salary_year;",
        conn,
    )
    salary_df = pd.read_sql(
        "SELECT base_salary FROM employees WHERE employment_status != 'Resigned';", conn,
    )
    avg_salary = salary_df["base_salary"].mean()

    costliest_dept = max(department_stats, key=lambda d: d["cost"]) if department_stats else None
    total_cost = sum(d["cost"] for d in department_stats) or 1

    fig = plt.figure(figsize=(14, 10), dpi=150)
    fig.patch.set_facecolor("white")

    add_report_header(fig, "Payroll Intelligence",
                       "Payroll growth, department cost mix and salary spread", payroll)
    add_kpi_strip(fig, [
        ("Total Payroll", format_currency_short(s["total_payroll"]), ANALYTICS_COLORS["orange"]),
        ("Payroll Growth", f"{payroll['growth_percent']:.1f}%", ANALYTICS_COLORS["orange"]),
        ("Avg Salary", format_currency_short(avg_salary), ANALYTICS_COLORS["orange"]),
        ("Costliest Dept", costliest_dept["name"] if costliest_dept else "-", ANALYTICS_COLORS["purple"]),
    ])

    grid = fig.add_gridspec(2, 2, hspace=0.48, wspace=0.28, top=0.79, bottom=0.12, left=0.08, right=0.96)
    ax_growth = fig.add_subplot(grid[0, :])
    ax_dist = fig.add_subplot(grid[1, 0])
    ax_salary = fig.add_subplot(grid[1, 1])

    # --- Panel 1: Payroll Growth --------------------------------------
    style_subplot(ax_growth)
    ax_growth.plot(growth_df["salary_year"], growth_df["total"], marker="o", markersize=9,
                   linewidth=2.5, color=ANALYTICS_COLORS["orange"], zorder=3)
    for yr, total in zip(growth_df["salary_year"], growth_df["total"]):
        ax_growth.annotate(format_currency_short(total), (yr, total), textcoords="offset points",
                            xytext=(0, 10), ha="center", fontsize=8, color=ANALYTICS_COLORS["text"])
    ax_growth.set_title("Payroll Growth", fontweight="bold", color=ANALYTICS_COLORS["text"])
    ax_growth.set_xlabel("Year")
    ax_growth.set_ylabel("Total Payroll (Rs.)")
    ax_growth.set_xticks(growth_df["salary_year"])
    ax_growth.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: format_currency_short(v)))

    # --- Panel 2: Payroll Distribution by department ------------------
    style_subplot(ax_dist)
    dept_names = [d["name"] for d in department_stats]
    dept_costs = [d["cost"] for d in department_stats]
    bars = ax_dist.bar(dept_names, dept_costs, color=ANALYTICS_PALETTE[:len(dept_names)], zorder=3)
    add_bar_value_and_percent(ax_dist, bars, dept_costs, total_cost, value_formatter=format_currency_short)
    ax_dist.set_title("Payroll Distribution by Department", fontweight="bold", color=ANALYTICS_COLORS["text"])
    ax_dist.set_xlabel("Department")
    ax_dist.set_ylabel("Payroll Cost (Rs.)")
    ax_dist.tick_params(axis="x", rotation=20)
    ax_dist.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: format_currency_short(v)))

    # --- Panel 3: Salary Distribution ----------------------------------
    style_subplot(ax_salary)
    ax_salary.hist(salary_df["base_salary"], bins=10, color=ANALYTICS_COLORS["orange"], edgecolor="white", zorder=3)
    ax_salary.axvline(avg_salary, color=ANALYTICS_COLORS["red"], linestyle="--", linewidth=2, zorder=4)
    ax_salary.text(avg_salary, ax_salary.get_ylim()[1] * 0.95, f"  Avg: {format_currency_short(avg_salary)}",
                   color=ANALYTICS_COLORS["red"], fontsize=8, fontweight="bold")
    ax_salary.set_title("Salary Distribution", fontweight="bold", color=ANALYTICS_COLORS["text"])
    ax_salary.set_xlabel("Annual Salary (Rs.)")
    ax_salary.set_ylabel("Employees (Count)")
    ax_salary.xaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: format_currency_short(v)))

    add_report_footer(fig, payroll)
    save_report(fig, "payroll_analytics.png")

    insights = [f"Payroll grew {payroll['growth_percent']:.1f}% since {payroll['first_year']}."]
    if costliest_dept:
        insights.append(
            f"{costliest_dept['name']} carries {costliest_dept['cost']/total_cost*100:.0f}% of total payroll."
        )
    insights.append(f"Average annual salary across the company is {format_currency_short(avg_salary)}.")

    recommendations = ["Reconcile payroll growth against revenue growth to confirm cost sustainability."]
    if costliest_dept and costliest_dept["cost"] / total_cost > 0.35:
        recommendations.append(f"Review cost concentration in {costliest_dept['name']}; it carries a disproportionate share of payroll.")
    recommendations.append("Use the salary distribution to check for pay-band consistency across roles.")

    print_report_explanation(
        business_question="Is payroll growing sustainably and is cost spread reasonably across departments?",
        why_it_matters="Payroll is usually the largest recurring cost; tracking its growth and distribution protects margins.",
        insights=insights,
        recommendations=recommendations,
    )


############################################################
# REPORT 4 - ORGANIZATION INTELLIGENCE 
############################################################
def build_organization_intelligence_report(conn):
    s = get_company_snapshot(conn)
    payroll = get_payroll_year_range(conn)
    dept_df = pd.read_sql(
        "SELECT d.department_name, COUNT(e.employee_id) AS headcount, COALESCE(SUM(e.base_salary),0) AS cost "
        "FROM departments d LEFT JOIN employees e ON e.department_id = d.department_id "
        "AND e.employment_status != 'Resigned' GROUP BY d.department_name ORDER BY headcount DESC;",
        conn,
    )
    levels_df = pd.DataFrame(get_org_level_breakdown(conn))

    cur = get_dict_cursor(conn)
    cur.execute("SELECT COUNT(*) AS c FROM employees WHERE org_level='Manager';")
    managers = cur.fetchone()["c"]
    cur.execute("SELECT COUNT(*) AS c FROM employees WHERE org_level='Employee';")
    staff = cur.fetchone()["c"]
    cur.close()
    mgmt_span = staff / managers if managers else 0

    fig = plt.figure(figsize=(14, 8.5), dpi=150)
    fig.patch.set_facecolor("white")

    add_report_header(fig, "Organization Intelligence",
                       "Department scale, cost and reporting structure", payroll)
    add_kpi_strip(fig, [
        ("Departments", s["dept_count"], ANALYTICS_COLORS["purple"]),
        ("Employees", s["total_employees"], ANALYTICS_COLORS["blue"]),
        ("Largest Dept", dept_df.iloc[0]["department_name"], ANALYTICS_COLORS["purple"]),
        ("Mgmt Span", f"~{mgmt_span:.0f} : 1", ANALYTICS_COLORS["gray"]),
    ])

    grid = fig.add_gridspec(1, 2, wspace=0.32, top=0.78, bottom=0.15, left=0.08, right=0.95)
    ax_headcount = fig.add_subplot(grid[0, 0])
    ax_pyramid = fig.add_subplot(grid[0, 1])

    # --- Panel 1: Department Headcount vs Payroll ---------------------
    style_subplot(ax_headcount)
    total_headcount = dept_df["headcount"].sum() or 1
    bars = ax_headcount.bar(dept_df["department_name"], dept_df["headcount"], color=ANALYTICS_COLORS["blue"],
                             label="Headcount", zorder=3)
    add_bar_value_and_percent(ax_headcount, bars, dept_df["headcount"], total_headcount, value_formatter=lambda v: f"{int(v)}")
    ax_headcount.set_xlabel("Department")
    ax_headcount.set_ylabel("Headcount (Count)")
    ax_headcount.tick_params(axis="x", rotation=20)
    ax_cost = ax_headcount.twinx()
    ax_cost.plot(dept_df["department_name"], dept_df["cost"], color=ANALYTICS_COLORS["orange"], marker="o",
                 markersize=8, linewidth=2.5, label="Payroll Cost")
    ax_cost.set_ylabel("Payroll Cost (Rs.)")
    ax_cost.yaxis.set_major_formatter(mticker.FuncFormatter(lambda v, _: format_currency_short(v)))
    ax_cost.grid(False)
    ax_headcount.set_title("Department Headcount vs Payroll", fontweight="bold", color=ANALYTICS_COLORS["text"])
    lines1, labels1 = ax_headcount.get_legend_handles_labels()
    lines2, labels2 = ax_cost.get_legend_handles_labels()
    ax_headcount.legend(lines1 + lines2, labels1 + labels2, frameon=False, fontsize=8, loc="upper right")

    # --- Panel 2: Organization Pyramid ----------------------------------
    style_subplot(ax_pyramid)
    total_org = levels_df["total"].sum() or 1
    y_positions = range(len(levels_df))
    ax_pyramid.barh(list(y_positions), levels_df["total"], color=ANALYTICS_COLORS["purple"], zorder=3)
    ax_pyramid.set_yticks(list(y_positions))
    ax_pyramid.set_yticklabels(levels_df["org_level"])
    ax_pyramid.invert_yaxis()
    ax_pyramid.set_xlabel("Employees (Count)")
    ax_pyramid.set_ylabel("Organization Level")
    for i, v in enumerate(levels_df["total"]):
        percent = v / total_org * 100
        ax_pyramid.text(v + total_org * 0.012, i, f"{int(v)} ({percent:.0f}%)", va="center", fontsize=9)
    ax_pyramid.set_title("Organization Pyramid", fontweight="bold", color=ANALYTICS_COLORS["text"])

    add_report_footer(fig, payroll)
    save_report(fig, "organization_analytics.png")

    largest_dept_row = dept_df.iloc[0]
    largest_level_row = levels_df.iloc[levels_df["total"].idxmax()]
    insights = [
        f"{largest_dept_row['department_name']} is the largest department with {int(largest_dept_row['headcount'])} employees.",
        f"{largest_level_row['org_level']} is the largest organization level "
        f"({largest_level_row['total']/total_org*100:.0f}% of the workforce).",
        f"Management span is approximately {mgmt_span:.0f} employees per manager.",
    ]
    recommendations = ["Use headcount vs payroll to spot departments that are cost-heavy relative to their size."]
    if largest_level_row["org_level"] == "Employee" and largest_level_row["total"] / total_org > 0.6:
        recommendations.append("Frontline employees dominate the structure; ensure enough leadership depth to support them.")
    recommendations.append("Review management span periodically to keep it within a healthy range.")

    print_report_explanation(
        business_question="How is the organization structured across departments and reporting levels?",
        why_it_matters="Reveals where headcount and cost are concentrated, and whether the reporting structure is balanced.",
        insights=insights,
        recommendations=recommendations,
    )


############################################################
# EXECUTIVE SUMMARY TEXT

############################################################
def generate_executive_summary_text(conn):
    s = get_company_snapshot(conn)
    largest = get_largest_department(conn)
    costliest = get_costliest_department(conn)
    payroll = get_payroll_year_range(conn)
    levels = get_org_level_breakdown(conn)
    department_stats = get_department_stats(conn)
    health = get_company_health(conn, s, payroll, department_stats)
    total_levels = sum(r["total"] for r in levels) or 1
    staff_share = next((r["total"] for r in levels if r["org_level"] == "Employee"), 0) / total_levels * 100

    lines = ["", "=" * WIDTH, "EXECUTIVE SUMMARY".center(WIDTH), COMPANY_NAME.center(WIDTH), "=" * WIDTH]
    lines.append(f"Company Health Score: {health['score']} / 100  ({health['rating']})")
    lines.append(
        f"{COMPANY_NAME} operates with {s['total_employees']} employees across {s['dept_count']} "
        f"departments, carrying an annual payroll of {format_currency(s['total_payroll'])} "
        f"(average {format_currency(s['avg_salary'])} per employee)."
    )
    lines.append(
        f"Frontline employees make up {staff_share:.0f}% of the workforce. "
        f"{largest['department_name']} is the largest team ({largest['headcount']} employees); "
        f"{costliest['department_name']} carries the highest payroll cost "
        f"({format_currency(costliest['total_cost'])})."
    )
    lines.append(
        f"Payroll has grown {payroll['growth_percent']:.1f}% since {payroll['first_year']}, rising from "
        f"{format_currency(payroll['first_year_total'])} to {format_currency(payroll['last_year_total'])} "
        f"in {payroll['last_year']}."
    )
    lines.append(
        f"Retention stands at {format_percent(s['retention_rate'])}. {s['notice_count']} employees are "
        f"serving notice and {s['resigned_count']} have exited (attrition: {format_percent(s['attrition_rate'])})."
    )

    recommendations = generate_recommendations(conn, s, payroll, department_stats, health)
    lines.append(f"Business Recommendation: {recommendations[0]}")
    lines.append("=" * WIDTH)
    return "\n".join(lines)


############################################################
# ANALYTICS ENTRY POINTS
############################################################
def generate_all_charts(conn):
    """
    Generates all three Intelligence dashboards. Kept under this
    original function name because it is called once at application
    startup.
    """
    os.makedirs(CHART_FOLDER, exist_ok=True)
    build_workforce_intelligence_report(conn)
    build_payroll_intelligence_report(conn)
    build_organization_intelligence_report(conn)
    print(generate_executive_summary_text(conn))
    print(f"\nAll analytics reports saved in ./{CHART_FOLDER}/")


def analytics_menu(conn):
    while True:
        header("Analytics")
        print("\n  1. Executive Summary\n  2. Workforce Intelligence\n  3. Payroll Intelligence"
              "\n  4. Organization Intelligence\n  5. Regenerate All Reports\n  6. Back\n")
        choice = input("  Select option: ").strip()
        if choice == "1":
            show_executive_summary_report(conn)
        elif choice == "2":
            build_workforce_intelligence_report(conn)
            pause()
        elif choice == "3":
            build_payroll_intelligence_report(conn)
            pause()
        elif choice == "4":
            build_organization_intelligence_report(conn)
            pause()
        elif choice == "5":
            generate_all_charts(conn)
            pause()
        elif choice == "6":
            break
        else:
            print("Invalid option.")
            pause()


# =====================================================================
# REPORTS - board meeting format
# Structure: Executive Summary -> Key Highlights -> Insights ->
#            Recommendations -> Appendix (details on request)
# =====================================================================
def business_report(title, summary, key_numbers, insight_lines, recommendation_lines, details_fn=None):
    header(title)
    section("Executive Summary")
    print(f"  {summary}")

    section("Key Highlights")
    for label, value in key_numbers:
        kv(label, value)

    section("Insights")
    for line in insight_lines:
        bullet(line)

    section("Recommendations")
    for line in recommendation_lines:
        bullet(line)

    if details_fn:
        if ask_yes_no("\n  Show appendix with detailed records? (yes/no): "):
            section("Appendix - Detailed Records")
            details_fn()
    rule()
    pause()


def reports_menu(conn):
    while True:
        header("Reports")
        print("\n  1. Employee Directory\n  2. Department Summary\n  3. Salary History\n"
              "  4. Resigned Employees\n  5. Executive Summary\n  6. Back\n")
        choice = input("  Select option: ").strip()
        actions = {"1": report_employee_directory, "2": report_department_summary,
                   "3": report_salary_history, "4": report_resigned_employees,
                   "5": report_executive_summary}
        if choice == "6":
            break
        elif choice in actions:
            actions[choice](conn)
        else:
            print("Invalid option.")
            pause()


def report_employee_directory(conn):
    cur = get_dict_cursor(conn)
    cur.execute(
        "SELECT e.employee_code, e.first_name, e.last_name, d.department_name, e.designation, "
        "e.employment_status FROM employees e JOIN departments d ON d.department_id = e.department_id "
        "ORDER BY d.department_name, e.employee_id;"
    )
    rows = cur.fetchall()
    cur.close()
    active = sum(1 for r in rows if r["employment_status"] == "Active")

    def show_details():
        for r in rows:
            print(f"  {r['employee_code']:<8}{r['first_name']+' '+r['last_name']:<20}"
                  f"{r['department_name']:<16}{r['designation']:<22}{r['employment_status']}")

    insight_lines = [
        f"{active} of {len(rows)} employees ({active/len(rows)*100:.0f}%) are currently active."
        if rows else "No employees on record.",
    ]
    business_report(
        "Employee Directory",
        f"{COMPANY_NAME} currently employs {len(rows)} people across all departments.",
        [("Total Employees", len(rows)), ("Active", active)],
        insight_lines,
        ["Use the Workforce menu to add, update, or exit employees."],
        details_fn=show_details,
    )


def report_department_summary(conn):
    stats = get_department_stats(conn)

    def show_details():
        for s in stats:
            print(f"  {s['name']:<20}{s['headcount']:<8}{format_currency(s['cost'])}")

    largest = max(stats, key=lambda s: s["headcount"])
    costliest = max(stats, key=lambda s: s["cost"])
    business_report(
        "Department Summary",
        f"{COMPANY_NAME} is organized into {len(stats)} departments.",
        [("Departments", len(stats)), ("Largest Department", largest["name"]), ("Highest Cost Department", costliest["name"])],
        [f"{largest['name']} has the most people; {costliest['name']} costs the most in payroll."],
        ["Review department cost-to-headcount ratios to spot efficiency opportunities."],
        details_fn=show_details,
    )


def report_salary_history(conn):
    cur = get_dict_cursor(conn)
    cur.execute("SELECT salary_year, SUM(annual_salary) AS total, AVG(annual_salary) AS avg FROM salary_history GROUP BY salary_year ORDER BY salary_year;")
    rows = cur.fetchall()
    cur.close()

    def show_details():
        for r in rows:
            print(f"  {r['salary_year']:<8}{format_currency(r['total']):<24}{format_currency(r['avg'])}")

    growth = 0.0
    if len(rows) >= 2 and rows[0]["total"]:
        growth = (rows[-1]["total"] - rows[0]["total"]) / rows[0]["total"] * 100

    business_report(
        "Company Salary History",
        f"Payroll totals tracked from {rows[0]['salary_year']} to {rows[-1]['salary_year']}." if rows else "No salary history recorded.",
        [("Years Tracked", len(rows)), ("Payroll Growth", format_percent(growth))],
        [f"Payroll changed {growth:.1f}% between {rows[0]['salary_year']} and {rows[-1]['salary_year']}." if rows else "-"],
        ["Reconcile payroll growth against revenue and headcount growth."],
        details_fn=show_details,
    )


def report_resigned_employees(conn):
    cur = get_dict_cursor(conn)
    cur.execute(
        "SELECT e.employee_code, e.first_name, e.last_name, r.resignation_date, "
        "r.expected_relieving_date, r.status FROM employees e "
        "JOIN resignations r ON r.employee_id = e.employee_id ORDER BY r.resignation_date;"
    )
    rows = cur.fetchall()
    cur.close()
    pending = sum(1 for r in rows if r["status"] == "Pending")

    def show_details():
        for r in rows:
            print(f"  {r['employee_code']:<8}{r['first_name']+' '+r['last_name']:<20}"
                  f"{str(r['resignation_date']):<13}{str(r['expected_relieving_date']):<13}{r['status']}")

    business_report(
        "Resigned / Notice Period Employees",
        f"{len(rows)} exits are tracked in total.",
        [("Total Exits Tracked", len(rows)), ("Pending Relieving", pending)],
        [f"{pending} employees are still within their notice period." if pending else "No employees are currently pending relieving."],
        ["Ensure knowledge transfer and handover plans are complete before each relieving date."],
        details_fn=show_details,
    )


def report_executive_summary(conn):
    header("Executive Summary")
    print(generate_executive_summary_text(conn))
    pause()


# =====================================================================
# MAIN MENU
# =====================================================================
def main_menu(conn):
    while True:
        show_dashboard(conn)
        print("\n  1. Workforce\n  2. Payroll\n  3. Organization\n  4. Reports\n  5. Analytics\n  6. Exit\n")
        choice = input("  Select option: ").strip()
        menus = {"1": workforce_menu, "2": payroll_menu, "3": organization_menu, "4": reports_menu}
        if choice == "6":
            print("\nExiting HR Management System. Goodbye.")
            break
        elif choice == "5":
            analytics_menu(conn)
        elif choice in menus:
            menus[choice](conn)
        else:
            print("Invalid option.")
            pause()


def main():
    try:
        conn = get_connection()
    except psycopg2.OperationalError as error:
        print("Could not connect to the database.")
        print("Please check DB_CONFIG at the top of main.py.")
        print(f"Details: {error}")
        sys.exit(1)
    try:
        header("Generating Analytics")
        generate_all_charts(conn)
        pause()
        main_menu(conn)
    finally:
        conn.close()


if __name__ == "__main__":
    main()