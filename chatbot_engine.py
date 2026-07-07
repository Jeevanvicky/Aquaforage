"""
chatbot_engine.py
A dependency-free, pattern-matching Q&A engine that answers natural-language
questions about the HR dataset (no external LLM call required, so it works
fully offline / inside Streamlit Cloud without an API key).

Design: a prioritized list of "intents". Each intent is (matcher, handler).
The engine tries matchers top to bottom and returns the first hit. If nothing
matches, a keyword-overlap fallback searches employees/departments so the
bot essentially never returns a dead-end "I don't understand".
"""

import re
from datetime import date
import pandas as pd

from db_utils import format_currency, format_currency_short, format_percent, NOTICE_PERIOD_DAYS


class HRChatbot:
    def __init__(self, employees, departments, salary_history, resignations):
        self.employees = employees.copy()
        self.departments = departments.copy()
        self.salary_history = salary_history.copy()
        self.resignations = resignations.copy()
        self._prepare()

    # ------------------------------------------------------------------
    def _prepare(self):
        e = self.employees
        e["full_name_lower"] = e["full_name"].str.lower()
        self.dept_names = list(self.departments.department_name)
        self.dept_alias = {
            "engineering": "Engineering", "eng": "Engineering",
            "production": "Production", "prod": "Production",
            "sales": "Sales",
            "finance": "Finance", "accounts": "Finance",
            "hr": "Human Resources", "human resources": "Human Resources",
        }

    # ------------------------------------------------------------------
    # Entity extraction helpers
    # ------------------------------------------------------------------
    def _find_department(self, ql):
        for name in self.dept_names:
            if name.lower() in ql:
                return name
        for alias, real in self.dept_alias.items():
            if re.search(rf"\b{re.escape(alias)}\b", ql):
                return real
        return None

    def _find_employee(self, ql):
        code_match = re.search(r"emp\s*0*\d+", ql)
        if code_match:
            digits = re.sub(r"\D", "", code_match.group())
            code = f"EMP{int(digits):04d}"
            match = self.employees[self.employees.employee_code == code]
            if not match.empty:
                return match.iloc[0]

        id_match = re.search(r"employee\s*(id\s*)?#?\s*(\d+)\b", ql)
        if id_match:
            match = self.employees[self.employees.employee_id == int(id_match.group(2))]
            if not match.empty:
                return match.iloc[0]

        best, best_len = None, 0
        for _, row in self.employees.iterrows():
            name = row["full_name_lower"]
            if name in ql and len(name) > best_len:
                best, best_len = row, len(name)
        if best is not None:
            return best

        for _, row in self.employees.iterrows():
            last = row["last_name"].lower()
            if re.search(rf"\b{re.escape(last)}\b", ql) and len(last) > best_len:
                best, best_len = row, len(last)
        return best

    # ------------------------------------------------------------------
    def answer(self, question):
        """Returns (answer_text, optional_dataframe) for display in Streamlit."""
        ql = question.strip().lower()
        if not ql:
            return "Ask me anything about headcount, salaries, departments, resignations, or a specific employee.", None

        handlers = [
            self._h_employee_profile,
            self._h_ceo,
            self._h_department_head,
            self._h_manager_of,
            self._h_headcount,
            self._h_department_stats,
            self._h_largest_dept,
            self._h_costliest_dept,
            self._h_total_payroll,
            self._h_average_salary,
            self._h_highest_paid,
            self._h_lowest_paid,
            self._h_salary_growth,
            self._h_salary_of_employee,
            self._h_attrition_retention,
            self._h_resignations_list,
            self._h_pending_relieving,
            self._h_notice_days_remaining,
            self._h_org_level_breakdown,
            self._h_tenure,
            self._h_joining_date,
            self._h_payroll_by_year,
        ]
        for handler in handlers:
            result = handler(ql)
            if result is not None:
                return result

        return self._fallback(ql)

    # ------------------------------------------------------------------
    # Intent handlers - each returns None if it doesn't match this question
    # ------------------------------------------------------------------
    def _h_employee_profile(self, ql):
        if not any(k in ql for k in ["who is", "tell me about", "profile of", "details of", "about employee"]):
            return None
        emp = self._find_employee(ql)
        if emp is None:
            return None
        return self._profile_text(emp), None

    def _profile_text(self, emp):
        lines = [
            f"**{emp['full_name']}** ({emp['employee_code']}) — {emp['designation']}",
            f"- Department: {emp['department_name']}",
            f"- Org level: {emp['org_level']}",
            f"- Manager: {emp['manager_name']}",
            f"- Status: {emp['employment_status']}",
            f"- Joined: {emp['joining_date']}",
            f"- Current base salary: {format_currency(emp['base_salary'])}",
        ]
        return "\n".join(lines)

    def _h_ceo(self, ql):
        if "ceo" not in ql and "chief executive" not in ql:
            return None
        ceo = self.employees[self.employees.org_level == "CEO"]
        if ceo.empty:
            return "No CEO is currently on record.", None
        return self._profile_text(ceo.iloc[0]), None

    def _h_department_head(self, ql):
        if "head of" not in ql and "department head" not in ql and "who heads" not in ql and "who leads" not in ql:
            return None
        dept = self._find_department(ql)
        if not dept:
            return None
        heads = self.employees[
            (self.employees.department_name == dept) & (self.employees.org_level == "Department Head")
        ]
        if heads.empty:
            return f"{dept} does not currently have a department head assigned.", None
        h = heads.iloc[0]
        return f"{h['full_name']} is the Head of {dept} ({h['designation']}).", None

    def _h_manager_of(self, ql):
        if "manager of" not in ql and "who reports to" not in ql and "reports to" not in ql:
            return None
        emp = self._find_employee(ql)
        if emp is None:
            return None
        if "who reports to" in ql or ("reports to" in ql and "manager of" not in ql):
            reports = self.employees[self.employees.manager_id == emp["employee_id"]]
            if reports.empty:
                return f"No one currently reports to {emp['full_name']}.", None
            df = reports[["employee_code", "full_name", "designation", "employment_status"]]
            return f"{len(reports)} employee(s) report directly to {emp['full_name']}:", df
        return f"{emp['full_name']}'s manager is {emp['manager_name']}.", None

    def _h_headcount(self, ql):
        if not (re.search(r"how many employ", ql) or "headcount" in ql or "total employee" in ql or "number of employee" in ql or "number of people" in ql):
            return None
        dept = self._find_department(ql)
        if dept:
            count = int((self.employees.department_name == dept).sum())
            return f"{dept} has **{count}** employees.", None
        for status, label in [("Active", "active"), ("Notice Period", "on notice period"), ("Resigned", "resigned")]:
            if label.split()[0] in ql:
                count = int((self.employees.employment_status == status).sum())
                return f"There are **{count}** employees currently {label}.", None
        total = len(self.employees)
        return f"{'TGK AquaForge'} has **{total}** employees in total across **{len(self.departments)}** departments.", None

    def _h_department_stats(self, ql):
        if "department" not in ql or not any(k in ql for k in ["cost", "payroll", "spend", "budget", "employees in"]):
            return None
        dept = self._find_department(ql)
        if not dept:
            return None
        sub = self.employees[self.employees.department_name == dept]
        active_cost = sub[sub.employment_status != "Resigned"]["base_salary"].sum()
        head_row = sub[sub.org_level == "Department Head"]
        head = head_row.iloc[0]["full_name"] if not head_row.empty else "not assigned"
        return (
            f"**{dept}**\n"
            f"- Headcount: {len(sub)}\n"
            f"- Annual payroll cost: {format_currency(active_cost)}\n"
            f"- Department head: {head}"
        ), None

    def _h_largest_dept(self, ql):
        if "largest department" not in ql and "biggest department" not in ql and "which department" not in ql:
            return None
        if "cost" in ql or "expensive" in ql or "payroll" in ql:
            return None  # handled by costliest handler
        counts = self.employees.groupby("department_name").size().sort_values(ascending=False)
        top = counts.index[0]
        return f"**{top}** is the largest department with **{int(counts.iloc[0])}** employees.", counts.reset_index(name="headcount")

    def _h_costliest_dept(self, ql):
        if not any(k in ql for k in ["costliest", "most expensive", "highest payroll", "highest cost"]):
            return None
        active = self.employees[self.employees.employment_status != "Resigned"]
        costs = active.groupby("department_name")["base_salary"].sum().sort_values(ascending=False)
        top = costs.index[0]
        return f"**{top}** has the highest payroll cost at **{format_currency(costs.iloc[0])}** per year.", costs.reset_index()

    def _h_total_payroll(self, ql):
        if "total payroll" not in ql and "total salary" not in ql and "payroll cost" not in ql:
            return None
        active = self.employees[self.employees.employment_status != "Resigned"]
        total = active["base_salary"].sum()
        return f"The company's total annual payroll (active + notice-period staff) is **{format_currency(total)}**.", None

    def _h_average_salary(self, ql):
        if "average salary" not in ql and "avg salary" not in ql and "mean salary" not in ql:
            return None
        dept = self._find_department(ql)
        pool = self.employees[self.employees.employment_status != "Resigned"]
        if dept:
            pool = pool[pool.department_name == dept]
            label = dept
        else:
            label = "the company"
        if pool.empty:
            return f"No active salary data found for {label}.", None
        avg = pool["base_salary"].mean()
        return f"The average annual salary at {label} is **{format_currency(avg)}**.", None

    def _h_highest_paid(self, ql):
        if not any(k in ql for k in ["highest paid", "top earner", "highest salary", "best paid"]):
            return None
        dept = self._find_department(ql)
        pool = self.employees
        if dept:
            pool = pool[pool.department_name == dept]
        top = pool.sort_values("base_salary", ascending=False).head(5)
        df = top[["employee_code", "full_name", "department_name", "designation", "base_salary"]]
        scope = f" in {dept}" if dept else ""
        best = top.iloc[0]
        return (
            f"The highest-paid employee{scope} is **{best['full_name']}** ({best['designation']}) "
            f"at {format_currency(best['base_salary'])}. Top 5 shown below."
        ), df

    def _h_lowest_paid(self, ql):
        if not any(k in ql for k in ["lowest paid", "least paid", "lowest salary"]):
            return None
        dept = self._find_department(ql)
        pool = self.employees
        if dept:
            pool = pool[pool.department_name == dept]
        bottom = pool.sort_values("base_salary", ascending=True).head(5)
        df = bottom[["employee_code", "full_name", "department_name", "designation", "base_salary"]]
        scope = f" in {dept}" if dept else ""
        worst = bottom.iloc[0]
        return (
            f"The lowest-paid employee{scope} is **{worst['full_name']}** ({worst['designation']}) "
            f"at {format_currency(worst['base_salary'])}. Bottom 5 shown below."
        ), df

    def _h_salary_growth(self, ql):
        if "salary growth" not in ql and "payroll growth" not in ql and "how much has payroll grown" not in ql:
            return None
        by_year = self.salary_history.groupby("salary_year")["annual_salary"].sum().sort_index()
        first, last = by_year.iloc[0], by_year.iloc[-1]
        growth = (last - first) / first * 100 if first else 0
        return (
            f"Total payroll grew **{growth:.1f}%**, from {format_currency(first)} in "
            f"{by_year.index[0]} to {format_currency(last)} in {by_year.index[-1]}."
        ), by_year.reset_index()

    def _h_salary_of_employee(self, ql):
        if "salary" not in ql and "earn" not in ql and "paid" not in ql:
            return None
        emp = self._find_employee(ql)
        if emp is None:
            return None
        hist = self.salary_history[self.salary_history.employee_id == emp["employee_id"]].sort_values("salary_year")
        return (
            f"**{emp['full_name']}**'s current base salary is **{format_currency(emp['base_salary'])}**."
        ), hist[["salary_year", "annual_salary", "effective_date"]]

    def _h_attrition_retention(self, ql):
        if "attrition" not in ql and "retention" not in ql and "turnover" not in ql:
            return None
        total = len(self.employees) or 1
        resigned = int((self.employees.employment_status == "Resigned").sum())
        attrition = resigned / total * 100
        retention = 100 - attrition
        return (
            f"Attrition rate is **{attrition:.1f}%** ({resigned} of {total} employees have resigned). "
            f"Retention rate is **{retention:.1f}%**."
        ), None

    def _h_resignations_list(self, ql):
        if "who resigned" not in ql and "resignations" not in ql and "list of resign" not in ql:
            return None
        merged = self.resignations.merge(
            self.employees[["employee_id", "full_name", "department_name", "designation"]],
            on="employee_id", how="left",
        )
        if merged.empty:
            return "No resignations are on record.", None
        return f"There are **{len(merged)}** resignation records on file.", merged[
            ["full_name", "department_name", "designation", "resignation_date", "expected_relieving_date", "status"]
        ]

    def _h_pending_relieving(self, ql):
        if "pending" not in ql or ("relieve" not in ql and "resign" not in ql and "notice" not in ql):
            return None
        pending = self.resignations[self.resignations.status == "Pending"]
        merged = pending.merge(
            self.employees[["employee_id", "full_name", "department_name", "designation"]],
            on="employee_id", how="left",
        )
        if merged.empty:
            return "No employees are currently pending relieving.", None
        return f"**{len(merged)}** employees are currently serving notice, pending relieving:", merged[
            ["full_name", "department_name", "designation", "resignation_date", "expected_relieving_date"]
        ]

    def _h_notice_days_remaining(self, ql):
        if "days remaining" not in ql and "days left" not in ql and "how many days" not in ql:
            return None
        emp = self._find_employee(ql)
        if emp is None:
            return None
        res = self.resignations[self.resignations.employee_id == emp["employee_id"]]
        if res.empty or res.iloc[0]["status"] != "Pending":
            return f"{emp['full_name']} does not have a pending notice period.", None
        relieving = pd.to_datetime(res.iloc[0]["expected_relieving_date"]).date()
        remaining = max((relieving - date.today()).days, 0)
        return f"{emp['full_name']}'s expected relieving date is {relieving} (~{remaining} calendar days away).", None

    def _h_org_level_breakdown(self, ql):
        if "org level" not in ql and "organization level" not in ql and "how many managers" not in ql \
                and "how many team lead" not in ql and "hierarchy" not in ql and "levels" not in ql:
            return None
        counts = self.employees.groupby("org_level").size()
        order = ["CEO", "Department Head", "Manager", "Team Lead", "Employee"]
        counts = counts.reindex(order).dropna()
        text = ", ".join(f"{lvl}: {int(c)}" for lvl, c in counts.items())
        return f"Organization breakdown by level — {text}.", counts.reset_index(name="count")

    def _h_tenure(self, ql):
        if "tenure" not in ql and "longest serving" not in ql and "how long has" not in ql:
            return None
        e = self.employees.copy()
        end = pd.Timestamp(date.today())
        e["tenure_years"] = (end - pd.to_datetime(e["joining_date"])).dt.days / 365.25
        if "longest" in ql:
            top = e.sort_values("tenure_years", ascending=False).head(5)
            best = top.iloc[0]
            return (
                f"**{best['full_name']}** has the longest tenure: {best['tenure_years']:.1f} years "
                f"(joined {best['joining_date']})."
            ), top[["full_name", "department_name", "designation", "joining_date"]]
        avg = e["tenure_years"].mean()
        return f"Average employee tenure across the company is **{avg:.1f} years**.", None

    def _h_joining_date(self, ql):
        if "joining date" not in ql and "when did" not in ql and "join the company" not in ql:
            return None
        emp = self._find_employee(ql)
        if emp is None:
            return None
        return f"{emp['full_name']} joined the company on **{emp['joining_date']}**.", None

    def _h_payroll_by_year(self, ql):
        if "payroll" not in ql or "year" not in ql:
            return None
        by_year = self.salary_history.groupby("salary_year")["annual_salary"].sum().sort_index()
        return "Total payroll by year:", by_year.reset_index()

    # ------------------------------------------------------------------
    def _fallback(self, ql):
        """
        Never dead-ends: tries to find any department/employee mentioned and
        returns whatever context is available, plus example questions.
        """
        dept = self._find_department(ql)
        if dept:
            return self._h_department_stats("department " + ql + " cost")

        emp = self._find_employee(ql)
        if emp is not None:
            return self._profile_text(emp), None

        examples = [
            "How many employees are in Sales?",
            "Who is the head of Engineering?",
            "What is the average salary in Finance?",
            "Who is the highest paid employee?",
            "What is the attrition rate?",
            "Who is pending relieving?",
            "What is Praveen Kumar's salary?",
            "How has payroll grown over the years?",
            "Who has the longest tenure?",
        ]
        tip = "\n".join(f"- {e}" for e in examples)
        return (
            "I couldn't match that to a specific data point. Try rephrasing, or ask something like:\n\n" + tip,
            None,
        )