"""
db_utils.py
Database connection + data loading helpers for the TGK AquaForge HRMS Streamlit app.
Reuses the same schema/connection details as the original main.py console app.
"""

import os
import pandas as pd
import psycopg2
import streamlit as st

# ---------------------------------------------------------------------------
# Connection config
# Same database as the original console app (main.py). Override with
# environment variables in production instead of hardcoding credentials.
# ---------------------------------------------------------------------------
DB_CONFIG = {
    "host": os.environ.get("HRMS_DB_HOST", "localhost"),
    "port": os.environ.get("HRMS_DB_PORT", "5432"),
    "dbname": os.environ.get("HRMS_DB_NAME", "tgk_aquaforge_hrms"),
    "user": os.environ.get("HRMS_DB_USER", "postgres"),
    "password": os.environ.get("HRMS_DB_PASSWORD", "jeevan123"),
}

COMPANY_NAME = "TGK AquaForge Pvt Ltd"
NOTICE_PERIOD_DAYS = 45


@st.cache_resource(show_spinner=False)
def get_connection():
    """Cached (per session) Postgres connection."""
    return psycopg2.connect(**DB_CONFIG)


@st.cache_data(ttl=60, show_spinner=False)
def load_all_data():
    """
    Pulls the four core tables into pandas DataFrames.
    Cached for 60s so the dashboard stays responsive but reasonably fresh.
    Returns a dict of DataFrames: employees, departments, salary_history, resignations
    """
    conn = get_connection()

    employees = pd.read_sql("SELECT * FROM employees ORDER BY employee_id;", conn)
    departments = pd.read_sql("SELECT * FROM departments ORDER BY department_id;", conn)
    salary_history = pd.read_sql(
        "SELECT * FROM salary_history ORDER BY employee_id, salary_year;", conn
    )
    resignations = pd.read_sql(
        "SELECT * FROM resignations ORDER BY resignation_date;", conn
    )

    # Convenience joins / derived columns used throughout the app
    dept_map = dict(zip(departments.department_id, departments.department_name))
    employees["department_name"] = employees["department_id"].map(dept_map)
    employees["full_name"] = employees["first_name"] + " " + employees["last_name"]

    mgr_map = dict(
        zip(employees.employee_id, employees.first_name + " " + employees.last_name)
    )
    employees["manager_name"] = employees["manager_id"].map(mgr_map).fillna("None (Top of hierarchy)")

    return {
        "employees": employees,
        "departments": departments,
        "salary_history": salary_history,
        "resignations": resignations,
    }


def refresh_data():
    """
    Clears BOTH the data cache and the cached connection, so the Refresh
    button also recovers from a dropped/stale connection, not just stale
    data. Safe to call even if nothing was cached yet.
    """
    try:
        load_all_data.clear()
    except Exception:
        pass
    try:
        get_connection.clear()
    except Exception:
        pass


def test_connection():
    """Returns (ok: bool, error_message: str|None). Never raises."""
    try:
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT 1;")
        cur.fetchone()
        cur.close()
        return True, None
    except Exception as e:
        return False, str(e)


# ---------------------------------------------------------------------------
# Formatting helpers (mirrors main.py so numbers look consistent everywhere)
# ---------------------------------------------------------------------------
def format_currency(amount):
    if amount is None or pd.isna(amount):
        return "-"
    return "Rs. " + f"{amount:,.2f}"


def format_currency_short(amount):
    if amount is None or pd.isna(amount):
        return "-"
    amount = float(amount)
    if abs(amount) >= 1_00_00_000:
        return f"Rs. {amount / 1_00_00_000:.2f}Cr"
    if abs(amount) >= 1_00_000:
        return f"Rs. {amount / 1_00_000:.2f}L"
    return f"Rs. {amount:,.0f}"


def format_percent(value):
    if value is None or pd.isna(value):
        return "-"
    return f"{value:.1f}%"