

-- Start clean if the script is re-run
DROP TABLE IF EXISTS resignations CASCADE;
DROP TABLE IF EXISTS salary_history CASCADE;
DROP TABLE IF EXISTS employees CASCADE;
DROP TABLE IF EXISTS departments CASCADE;

-- =====================================================================
-- TABLE: departments
-- One row per department. Kept intentionally simple - the department
-- head is not stored here to avoid a circular foreign key. The head of
-- a department is simply the employee whose org_level is
-- 'Department Head' within that department.
-- =====================================================================
CREATE TABLE departments (
    department_id   SERIAL PRIMARY KEY,
    department_name VARCHAR(50) NOT NULL UNIQUE
);

-- =====================================================================
-- TABLE: employees
-- Core employee master. Each employee belongs to exactly one
-- department and reports to exactly one manager (NULL only for the
-- CEO, who is at the top of the hierarchy).
-- =====================================================================
CREATE TABLE employees (
    employee_id       SERIAL PRIMARY KEY,
    employee_code     VARCHAR(10) NOT NULL UNIQUE,
    first_name        VARCHAR(50) NOT NULL,
    last_name         VARCHAR(50) NOT NULL,
    email             VARCHAR(100) NOT NULL UNIQUE,
    mobile_number     VARCHAR(15) NOT NULL UNIQUE,
    department_id     INTEGER NOT NULL REFERENCES departments(department_id),
    designation       VARCHAR(60) NOT NULL,
    org_level         VARCHAR(20) NOT NULL
                      CHECK (org_level IN ('CEO', 'Department Head', 'Manager', 'Team Lead', 'Employee')),
    manager_id        INTEGER REFERENCES employees(employee_id),
    joining_date      DATE NOT NULL,
    base_salary       NUMERIC(12, 2) NOT NULL CHECK (base_salary > 0),
    employment_status VARCHAR(20) NOT NULL DEFAULT 'Active'
                      CHECK (employment_status IN ('Active', 'Notice Period', 'Resigned'))
);

-- =====================================================================
-- TABLE: salary_history
-- One record per employee per year. Enforced with a UNIQUE constraint
-- so an employee cannot have two salary rows for the same year.
-- =====================================================================
CREATE TABLE salary_history (
    salary_id      SERIAL PRIMARY KEY,
    employee_id    INTEGER NOT NULL REFERENCES employees(employee_id) ON DELETE CASCADE,
    salary_year    INTEGER NOT NULL,
    annual_salary  NUMERIC(12, 2) NOT NULL CHECK (annual_salary > 0),
    effective_date DATE NOT NULL,
    UNIQUE (employee_id, salary_year)
);

-- =====================================================================
-- TABLE: resignations
-- One row per resignation. Notice period is fixed at 45 working days
-- as per company policy.
-- =====================================================================
CREATE TABLE resignations (
    resignation_id           SERIAL PRIMARY KEY,
    employee_id              INTEGER NOT NULL UNIQUE REFERENCES employees(employee_id) ON DELETE CASCADE,
    resignation_date         DATE NOT NULL,
    notice_period_days       INTEGER NOT NULL DEFAULT 45,
    expected_relieving_date  DATE NOT NULL,
    status                   VARCHAR(20) NOT NULL DEFAULT 'Pending'
                             CHECK (status IN ('Pending', 'Relieved'))
);

-- =====================================================================
-- INDEXES
-- Speed up the lookups the application performs most often: search by
-- email / mobile number, and joins on department_id / manager_id.
-- =====================================================================
CREATE INDEX idx_employees_email       ON employees(email);
CREATE INDEX idx_employees_mobile      ON employees(mobile_number);
CREATE INDEX idx_employees_department  ON employees(department_id);
CREATE INDEX idx_employees_manager     ON employees(manager_id);
CREATE INDEX idx_salary_history_emp    ON salary_history(employee_id);
CREATE INDEX idx_resignations_emp      ON resignations(employee_id);

-- =====================================================================
-- SAMPLE DATA
-- =====================================================================

-- Department master data
INSERT INTO departments (department_name) VALUES
    ('Engineering'),
    ('Production'),
    ('Sales'),
    ('Finance'),
    ('Human Resources');

-- Employee data (70 employees)
INSERT INTO employees (employee_id, employee_code, first_name, last_name, email, mobile_number, department_id, designation, org_level, manager_id, joining_date, base_salary, employment_status) VALUES
    (1, 'EMP0001', 'Praveen', 'Kumar', 'praveen.kumar@tgkaquaforge.com', '9433218196', 5, 'Chief Executive Officer', 'CEO', NULL, '2016-05-10', 2816000, 'Active'),
    (2, 'EMP0002', 'Anil', 'Iyer', 'anil.iyer@tgkaquaforge.com', '9389083863', 1, 'Head of Engineering', 'Department Head', 1, '2021-01-13', 1746000, 'Active'),
    (3, 'EMP0003', 'Arjun', 'Agarwal', 'arjun.agarwal@tgkaquaforge.com', '9265423511', 1, 'Engineering Manager', 'Manager', 2, '2020-04-05', 1051000, 'Active'),
    (4, 'EMP0004', 'Manjula', 'Pandey', 'manjula.pandey@tgkaquaforge.com', '9594078161', 1, 'Engineering Manager', 'Manager', 2, '2022-03-11', 1154000, 'Active'),
    (5, 'EMP0005', 'Sowmya', 'Pillai', 'sowmya.pillai@tgkaquaforge.com', '9310341316', 1, 'Engineering Team Lead', 'Team Lead', 3, '2019-02-12', 769000, 'Active'),
    (6, 'EMP0006', 'Sowmya', 'Nair', 'sowmya.nair@tgkaquaforge.com', '9553419283', 1, 'Engineering Team Lead', 'Team Lead', 4, '2017-10-31', 771000, 'Active'),
    (7, 'EMP0007', 'Rekha', 'Patil', 'rekha.patil@tgkaquaforge.com', '9835030564', 1, 'Engineering Team Lead', 'Team Lead', 3, '2016-09-28', 705000, 'Active'),
    (8, 'EMP0008', 'Lakshmi', 'Iyer', 'lakshmi.iyer@tgkaquaforge.com', '9767242388', 1, 'Design Engineer', 'Employee', 5, '2018-12-12', 546000, 'Active'),
    (9, 'EMP0009', 'Gautam', 'Mishra', 'gautam.mishra@tgkaquaforge.com', '9965328710', 1, 'Design Engineer', 'Employee', 6, '2025-08-28', 379000, 'Active'),
    (10, 'EMP0010', 'Ramesh', 'Subramaniam', 'ramesh.subramaniam@tgkaquaforge.com', '9269166978', 1, 'Design Engineer', 'Employee', 7, '2018-10-26', 495000, 'Resigned'),
    (11, 'EMP0011', 'Vikram', 'Varma', 'vikram.varma@tgkaquaforge.com', '9184514627', 1, 'Design Engineer', 'Employee', 5, '2016-01-14', 539000, 'Active'),
    (12, 'EMP0012', 'Kavita', 'Deshmukh', 'kavita.deshmukh@tgkaquaforge.com', '9281489325', 1, 'Design Engineer', 'Employee', 6, '2024-07-20', 392000, 'Active'),
    (13, 'EMP0013', 'Jagdish', 'Agarwal', 'jagdish.agarwal@tgkaquaforge.com', '9809570154', 1, 'Design Engineer', 'Employee', 7, '2018-09-07', 365000, 'Active'),
    (14, 'EMP0014', 'Anita', 'Mishra', 'anita.mishra@tgkaquaforge.com', '9911718227', 1, 'Design Engineer', 'Employee', 5, '2022-03-01', 393000, 'Active'),
    (15, 'EMP0015', 'Gautam', 'Iyer', 'gautam.iyer@tgkaquaforge.com', '9834657871', 1, 'Design Engineer', 'Employee', 6, '2018-10-12', 409000, 'Active'),
    (16, 'EMP0016', 'Sanjay', 'Shetty', 'sanjay.shetty@tgkaquaforge.com', '9098393010', 1, 'Design Engineer', 'Employee', 7, '2018-07-26', 368000, 'Active'),
    (17, 'EMP0017', 'Karthik', 'Pandey', 'karthik.pandey@tgkaquaforge.com', '9518347382', 2, 'Head of Production', 'Department Head', 1, '2024-02-10', 1899000, 'Active'),
    (18, 'EMP0018', 'Shweta', 'Menon', 'shweta.menon@tgkaquaforge.com', '9763116566', 2, 'Production Manager', 'Manager', 17, '2021-03-27', 1028000, 'Active'),
    (19, 'EMP0019', 'Sunil', 'Sharma', 'sunil.sharma@tgkaquaforge.com', '9651333872', 2, 'Production Manager', 'Manager', 17, '2020-09-24', 1096000, 'Active'),
    (20, 'EMP0020', 'Meena', 'Prabhu', 'meena.prabhu@tgkaquaforge.com', '9317810801', 2, 'Production Manager', 'Manager', 17, '2024-06-13', 1124000, 'Active'),
    (21, 'EMP0021', 'Ajay', 'Murthy', 'ajay.murthy@tgkaquaforge.com', '9773602606', 2, 'Production Team Lead', 'Team Lead', 18, '2018-12-22', 769000, 'Notice Period'),
    (22, 'EMP0022', 'Pooja', 'Murthy', 'pooja.murthy@tgkaquaforge.com', '9872343098', 2, 'Production Team Lead', 'Team Lead', 19, '2016-09-06', 846000, 'Active'),
    (23, 'EMP0023', 'Lakshmi', 'Sharma', 'lakshmi.sharma@tgkaquaforge.com', '9097882081', 2, 'Production Team Lead', 'Team Lead', 20, '2025-07-19', 699000, 'Notice Period'),
    (24, 'EMP0024', 'Sanjay', 'Krishnan', 'sanjay.krishnan@tgkaquaforge.com', '9136193990', 2, 'Production Team Lead', 'Team Lead', 18, '2022-12-11', 671000, 'Active'),
    (25, 'EMP0025', 'Abhishek', 'Varma', 'abhishek.varma@tgkaquaforge.com', '9998543534', 2, 'Production Associate', 'Employee', 21, '2020-06-09', 384000, 'Active'),
    (26, 'EMP0026', 'Divya', 'Prabhu', 'divya.prabhu@tgkaquaforge.com', '9510799118', 2, 'Production Associate', 'Employee', 22, '2018-05-23', 483000, 'Active'),
    (27, 'EMP0027', 'Kavita', 'Gowda', 'kavita.gowda@tgkaquaforge.com', '9513542784', 2, 'Production Associate', 'Employee', 23, '2022-11-10', 521000, 'Active'),
    (28, 'EMP0028', 'Hemant', 'Kumar', 'hemant.kumar@tgkaquaforge.com', '9841241182', 2, 'Production Associate', 'Employee', 24, '2019-01-20', 424000, 'Active'),
    (29, 'EMP0029', 'Harish', 'Chandra', 'harish.chandra@tgkaquaforge.com', '9534874016', 2, 'Production Associate', 'Employee', 21, '2025-04-20', 423000, 'Notice Period'),
    (30, 'EMP0030', 'Suresh', 'Kumar', 'suresh.kumar@tgkaquaforge.com', '9524278680', 2, 'Production Associate', 'Employee', 22, '2017-04-03', 370000, 'Active'),
    (31, 'EMP0031', 'Ramesh', 'Joshi', 'ramesh.joshi@tgkaquaforge.com', '9059826204', 2, 'Production Associate', 'Employee', 23, '2020-02-02', 360000, 'Active'),
    (32, 'EMP0032', 'Manjula', 'Iyer', 'manjula.iyer@tgkaquaforge.com', '9315869232', 2, 'Production Associate', 'Employee', 24, '2024-12-20', 396000, 'Resigned'),
    (33, 'EMP0033', 'Siddharth', 'Kumar', 'siddharth.kumar@tgkaquaforge.com', '9256342160', 2, 'Production Associate', 'Employee', 21, '2025-08-17', 473000, 'Resigned'),
    (34, 'EMP0034', 'Srinivas', 'Iyer', 'srinivas.iyer@tgkaquaforge.com', '9754330365', 2, 'Production Associate', 'Employee', 22, '2019-02-15', 368000, 'Active'),
    (35, 'EMP0035', 'Meena', 'Bhat', 'meena.bhat@tgkaquaforge.com', '9868501429', 2, 'Production Associate', 'Employee', 23, '2018-12-23', 360000, 'Active'),
    (36, 'EMP0036', 'Naveen', 'Krishnan', 'naveen.krishnan@tgkaquaforge.com', '9655698169', 2, 'Production Associate', 'Employee', 24, '2018-02-17', 417000, 'Active'),
    (37, 'EMP0037', 'Suresh', 'Chandra', 'suresh.chandra@tgkaquaforge.com', '9608835615', 3, 'Head of Sales', 'Department Head', 1, '2022-12-27', 1765000, 'Active'),
    (38, 'EMP0038', 'Kiran', 'Mehta', 'kiran.mehta@tgkaquaforge.com', '9484656482', 3, 'Sales Manager', 'Manager', 37, '2018-02-24', 1220000, 'Active'),
    (39, 'EMP0039', 'Rekha', 'Varma', 'rekha.varma@tgkaquaforge.com', '9299468044', 3, 'Sales Manager', 'Manager', 37, '2018-05-10', 1225000, 'Active'),
    (40, 'EMP0040', 'Radha', 'Prabhu', 'radha.prabhu@tgkaquaforge.com', '9773872148', 3, 'Sales Team Lead', 'Team Lead', 38, '2023-06-12', 816000, 'Active'),
    (41, 'EMP0041', 'Geetha', 'Reddy', 'geetha.reddy@tgkaquaforge.com', '9343320037', 3, 'Sales Team Lead', 'Team Lead', 39, '2022-11-08', 669000, 'Resigned'),
    (42, 'EMP0042', 'Chandini', 'Murthy', 'chandini.murthy@tgkaquaforge.com', '9936763201', 3, 'Sales Team Lead', 'Team Lead', 38, '2024-09-23', 761000, 'Active'),
    (43, 'EMP0043', 'Srinivas', 'Nair', 'srinivas.nair@tgkaquaforge.com', '9870831727', 3, 'Sales Executive', 'Employee', 40, '2023-06-27', 489000, 'Active'),
    (44, 'EMP0044', 'Lokesh', 'Krishnan', 'lokesh.krishnan@tgkaquaforge.com', '9579868727', 3, 'Sales Executive', 'Employee', 41, '2021-01-17', 418000, 'Active'),
    (45, 'EMP0045', 'Priya', 'Yadav', 'priya.yadav@tgkaquaforge.com', '9487347143', 3, 'Sales Executive', 'Employee', 42, '2019-01-17', 438000, 'Active'),
    (46, 'EMP0046', 'Lakshmi', 'Mishra', 'lakshmi.mishra@tgkaquaforge.com', '9812236231', 3, 'Sales Executive', 'Employee', 40, '2020-08-26', 457000, 'Active'),
    (47, 'EMP0047', 'Geetha', 'Joshi', 'geetha.joshi@tgkaquaforge.com', '9760366909', 3, 'Sales Executive', 'Employee', 41, '2020-04-07', 475000, 'Active'),
    (48, 'EMP0048', 'Arjun', 'Bhat', 'arjun.bhat@tgkaquaforge.com', '9466889373', 3, 'Sales Executive', 'Employee', 42, '2019-01-22', 464000, 'Active'),
    (49, 'EMP0049', 'Balaji', 'Kumar', 'balaji.kumar@tgkaquaforge.com', '9656272980', 3, 'Sales Executive', 'Employee', 40, '2020-06-01', 505000, 'Resigned'),
    (50, 'EMP0050', 'Aditya', 'Reddy', 'aditya.reddy@tgkaquaforge.com', '9627204653', 3, 'Sales Executive', 'Employee', 41, '2021-02-05', 436000, 'Active'),
    (51, 'EMP0051', 'Shalini', 'Agarwal', 'shalini.agarwal@tgkaquaforge.com', '9646417080', 4, 'Head of Finance', 'Department Head', 1, '2019-12-04', 1718000, 'Active'),
    (52, 'EMP0052', 'Sanjay', 'Agarwal', 'sanjay.agarwal@tgkaquaforge.com', '9003309232', 4, 'Finance Manager', 'Manager', 51, '2021-04-23', 1060000, 'Active'),
    (53, 'EMP0053', 'Gopal', 'Prabhu', 'gopal.prabhu@tgkaquaforge.com', '9452991241', 4, 'Finance Team Lead', 'Team Lead', 52, '2022-06-28', 657000, 'Active'),
    (54, 'EMP0054', 'Swathi', 'Pillai', 'swathi.pillai@tgkaquaforge.com', '9663193149', 4, 'Finance Team Lead', 'Team Lead', 52, '2025-01-12', 682000, 'Active'),
    (55, 'EMP0055', 'Suresh', 'Bhat', 'suresh.bhat@tgkaquaforge.com', '9865185067', 4, 'Accounts Executive', 'Employee', 53, '2017-03-08', 464000, 'Active'),
    (56, 'EMP0056', 'Sowmya', 'Subramaniam', 'sowmya.subramaniam@tgkaquaforge.com', '9726284987', 4, 'Accounts Executive', 'Employee', 54, '2021-03-19', 464000, 'Active'),
    (57, 'EMP0057', 'Deepa', 'Shetty', 'deepa.shetty@tgkaquaforge.com', '9314737996', 4, 'Accounts Executive', 'Employee', 53, '2019-10-09', 358000, 'Active'),
    (58, 'EMP0058', 'Chetan', 'Pandey', 'chetan.pandey@tgkaquaforge.com', '9527354549', 4, 'Accounts Executive', 'Employee', 54, '2023-11-12', 422000, 'Active'),
    (59, 'EMP0059', 'Lokesh', 'Kumar', 'lokesh.kumar@tgkaquaforge.com', '9831367837', 4, 'Accounts Executive', 'Employee', 53, '2023-03-30', 537000, 'Active'),
    (60, 'EMP0060', 'Balaji', 'Prabhu', 'balaji.prabhu@tgkaquaforge.com', '9014363495', 5, 'Head of Human Resources', 'Department Head', 1, '2021-04-22', 1890000, 'Active'),
    (61, 'EMP0061', 'Hemant', 'Bhat', 'hemant.bhat@tgkaquaforge.com', '9685574443', 5, 'HR Manager', 'Manager', 60, '2017-05-09', 1101000, 'Active'),
    (62, 'EMP0062', 'Lakshmi', 'Rao', 'lakshmi.rao@tgkaquaforge.com', '9823374989', 5, 'HR Manager', 'Manager', 60, '2019-03-05', 1053000, 'Active'),
    (63, 'EMP0063', 'Nitin', 'Naidu', 'nitin.naidu@tgkaquaforge.com', '9352408240', 5, 'HR Team Lead', 'Team Lead', 61, '2016-08-11', 795000, 'Active'),
    (64, 'EMP0064', 'Neha', 'Chandra', 'neha.chandra@tgkaquaforge.com', '9271094777', 5, 'HR Team Lead', 'Team Lead', 62, '2019-10-27', 698000, 'Active'),
    (65, 'EMP0065', 'Rajesh', 'Patil', 'rajesh.patil@tgkaquaforge.com', '9711671902', 5, 'HR Team Lead', 'Team Lead', 61, '2017-09-03', 798000, 'Active'),
    (66, 'EMP0066', 'Divya', 'Reddy', 'divya.reddy@tgkaquaforge.com', '9318699938', 5, 'HR Executive', 'Employee', 63, '2020-04-07', 468000, 'Notice Period'),
    (67, 'EMP0067', 'Ramya', 'Naidu', 'ramya.naidu@tgkaquaforge.com', '9964990913', 5, 'HR Executive', 'Employee', 64, '2023-01-06', 405000, 'Active'),
    (68, 'EMP0068', 'Kavita', 'Varma', 'kavita.varma@tgkaquaforge.com', '9123281206', 5, 'HR Executive', 'Employee', 65, '2021-01-19', 531000, 'Active'),
    (69, 'EMP0069', 'Shweta', 'Naidu', 'shweta.naidu@tgkaquaforge.com', '9034471349', 5, 'HR Executive', 'Employee', 63, '2023-06-01', 402000, 'Active'),
    (70, 'EMP0070', 'Gautam', 'Rao', 'gautam.rao@tgkaquaforge.com', '9832421024', 5, 'HR Executive', 'Employee', 64, '2022-09-03', 546000, 'Active');

-- Reset employee_id sequence after manual inserts
SELECT setval('employees_employee_id_seq', 70);

-- Salary history (3 years per employee, 10% annual increment)
INSERT INTO salary_history (employee_id, salary_year, annual_salary, effective_date) VALUES
    (1, 2024, 2816000.0, '2024-04-01'),
    (1, 2025, 3097600.0, '2025-04-01'),
    (1, 2026, 3407360.0, '2026-04-01'),
    (2, 2024, 1746000.0, '2024-04-01'),
    (2, 2025, 1920600.0, '2025-04-01'),
    (2, 2026, 2112660.0, '2026-04-01'),
    (3, 2024, 1051000.0, '2024-04-01'),
    (3, 2025, 1156100.0, '2025-04-01'),
    (3, 2026, 1271710.0, '2026-04-01'),
    (4, 2024, 1154000.0, '2024-04-01'),
    (4, 2025, 1269400.0, '2025-04-01'),
    (4, 2026, 1396340.0, '2026-04-01'),
    (5, 2024, 769000.0, '2024-04-01'),
    (5, 2025, 845900.0, '2025-04-01'),
    (5, 2026, 930490.0, '2026-04-01'),
    (6, 2024, 771000.0, '2024-04-01'),
    (6, 2025, 848100.0, '2025-04-01'),
    (6, 2026, 932910.0, '2026-04-01'),
    (7, 2024, 705000.0, '2024-04-01'),
    (7, 2025, 775500.0, '2025-04-01'),
    (7, 2026, 853050.0, '2026-04-01'),
    (8, 2024, 546000.0, '2024-04-01'),
    (8, 2025, 600600.0, '2025-04-01'),
    (8, 2026, 660660.0, '2026-04-01'),
    (9, 2024, 379000.0, '2024-04-01'),
    (9, 2025, 416900.0, '2025-04-01'),
    (9, 2026, 458590.0, '2026-04-01'),
    (10, 2024, 495000.0, '2024-04-01'),
    (10, 2025, 544500.0, '2025-04-01'),
    (10, 2026, 598950.0, '2026-04-01'),
    (11, 2024, 539000.0, '2024-04-01'),
    (11, 2025, 592900.0, '2025-04-01'),
    (11, 2026, 652190.0, '2026-04-01'),
    (12, 2024, 392000.0, '2024-04-01'),
    (12, 2025, 431200.0, '2025-04-01'),
    (12, 2026, 474320.0, '2026-04-01'),
    (13, 2024, 365000.0, '2024-04-01'),
    (13, 2025, 401500.0, '2025-04-01'),
    (13, 2026, 441650.0, '2026-04-01'),
    (14, 2024, 393000.0, '2024-04-01'),
    (14, 2025, 432300.0, '2025-04-01'),
    (14, 2026, 475530.0, '2026-04-01'),
    (15, 2024, 409000.0, '2024-04-01'),
    (15, 2025, 449900.0, '2025-04-01'),
    (15, 2026, 494890.0, '2026-04-01'),
    (16, 2024, 368000.0, '2024-04-01'),
    (16, 2025, 404800.0, '2025-04-01'),
    (16, 2026, 445280.0, '2026-04-01'),
    (17, 2024, 1899000.0, '2024-04-01'),
    (17, 2025, 2088900.0, '2025-04-01'),
    (17, 2026, 2297790.0, '2026-04-01'),
    (18, 2024, 1028000.0, '2024-04-01'),
    (18, 2025, 1130800.0, '2025-04-01'),
    (18, 2026, 1243880.0, '2026-04-01'),
    (19, 2024, 1096000.0, '2024-04-01'),
    (19, 2025, 1205600.0, '2025-04-01'),
    (19, 2026, 1326160.0, '2026-04-01'),
    (20, 2024, 1124000.0, '2024-04-01'),
    (20, 2025, 1236400.0, '2025-04-01'),
    (20, 2026, 1360040.0, '2026-04-01'),
    (21, 2024, 769000.0, '2024-04-01'),
    (21, 2025, 845900.0, '2025-04-01'),
    (21, 2026, 930490.0, '2026-04-01'),
    (22, 2024, 846000.0, '2024-04-01'),
    (22, 2025, 930600.0, '2025-04-01'),
    (22, 2026, 1023660.0, '2026-04-01'),
    (23, 2024, 699000.0, '2024-04-01'),
    (23, 2025, 768900.0, '2025-04-01'),
    (23, 2026, 845790.0, '2026-04-01'),
    (24, 2024, 671000.0, '2024-04-01'),
    (24, 2025, 738100.0, '2025-04-01'),
    (24, 2026, 811910.0, '2026-04-01'),
    (25, 2024, 384000.0, '2024-04-01'),
    (25, 2025, 422400.0, '2025-04-01'),
    (25, 2026, 464640.0, '2026-04-01'),
    (26, 2024, 483000.0, '2024-04-01'),
    (26, 2025, 531300.0, '2025-04-01'),
    (26, 2026, 584430.0, '2026-04-01'),
    (27, 2024, 521000.0, '2024-04-01'),
    (27, 2025, 573100.0, '2025-04-01'),
    (27, 2026, 630410.0, '2026-04-01'),
    (28, 2024, 424000.0, '2024-04-01'),
    (28, 2025, 466400.0, '2025-04-01'),
    (28, 2026, 513040.0, '2026-04-01'),
    (29, 2024, 423000.0, '2024-04-01'),
    (29, 2025, 465300.0, '2025-04-01'),
    (29, 2026, 511830.0, '2026-04-01'),
    (30, 2024, 370000.0, '2024-04-01'),
    (30, 2025, 407000.0, '2025-04-01'),
    (30, 2026, 447700.0, '2026-04-01'),
    (31, 2024, 360000.0, '2024-04-01'),
    (31, 2025, 396000.0, '2025-04-01'),
    (31, 2026, 435600.0, '2026-04-01'),
    (32, 2024, 396000.0, '2024-04-01'),
    (32, 2025, 435600.0, '2025-04-01'),
    (32, 2026, 479160.0, '2026-04-01'),
    (33, 2024, 473000.0, '2024-04-01'),
    (33, 2025, 520300.0, '2025-04-01'),
    (33, 2026, 572330.0, '2026-04-01'),
    (34, 2024, 368000.0, '2024-04-01'),
    (34, 2025, 404800.0, '2025-04-01'),
    (34, 2026, 445280.0, '2026-04-01'),
    (35, 2024, 360000.0, '2024-04-01'),
    (35, 2025, 396000.0, '2025-04-01'),
    (35, 2026, 435600.0, '2026-04-01'),
    (36, 2024, 417000.0, '2024-04-01'),
    (36, 2025, 458700.0, '2025-04-01'),
    (36, 2026, 504570.0, '2026-04-01'),
    (37, 2024, 1765000.0, '2024-04-01'),
    (37, 2025, 1941500.0, '2025-04-01'),
    (37, 2026, 2135650.0, '2026-04-01'),
    (38, 2024, 1220000.0, '2024-04-01'),
    (38, 2025, 1342000.0, '2025-04-01'),
    (38, 2026, 1476200.0, '2026-04-01'),
    (39, 2024, 1225000.0, '2024-04-01'),
    (39, 2025, 1347500.0, '2025-04-01'),
    (39, 2026, 1482250.0, '2026-04-01'),
    (40, 2024, 816000.0, '2024-04-01'),
    (40, 2025, 897600.0, '2025-04-01'),
    (40, 2026, 987360.0, '2026-04-01'),
    (41, 2024, 669000.0, '2024-04-01'),
    (41, 2025, 735900.0, '2025-04-01'),
    (41, 2026, 809490.0, '2026-04-01'),
    (42, 2024, 761000.0, '2024-04-01'),
    (42, 2025, 837100.0, '2025-04-01'),
    (42, 2026, 920810.0, '2026-04-01'),
    (43, 2024, 489000.0, '2024-04-01'),
    (43, 2025, 537900.0, '2025-04-01'),
    (43, 2026, 591690.0, '2026-04-01'),
    (44, 2024, 418000.0, '2024-04-01'),
    (44, 2025, 459800.0, '2025-04-01'),
    (44, 2026, 505780.0, '2026-04-01'),
    (45, 2024, 438000.0, '2024-04-01'),
    (45, 2025, 481800.0, '2025-04-01'),
    (45, 2026, 529980.0, '2026-04-01'),
    (46, 2024, 457000.0, '2024-04-01'),
    (46, 2025, 502700.0, '2025-04-01'),
    (46, 2026, 552970.0, '2026-04-01'),
    (47, 2024, 475000.0, '2024-04-01'),
    (47, 2025, 522500.0, '2025-04-01'),
    (47, 2026, 574750.0, '2026-04-01'),
    (48, 2024, 464000.0, '2024-04-01'),
    (48, 2025, 510400.0, '2025-04-01'),
    (48, 2026, 561440.0, '2026-04-01'),
    (49, 2024, 505000.0, '2024-04-01'),
    (49, 2025, 555500.0, '2025-04-01'),
    (49, 2026, 611050.0, '2026-04-01'),
    (50, 2024, 436000.0, '2024-04-01'),
    (50, 2025, 479600.0, '2025-04-01'),
    (50, 2026, 527560.0, '2026-04-01'),
    (51, 2024, 1718000.0, '2024-04-01'),
    (51, 2025, 1889800.0, '2025-04-01'),
    (51, 2026, 2078780.0, '2026-04-01'),
    (52, 2024, 1060000.0, '2024-04-01'),
    (52, 2025, 1166000.0, '2025-04-01'),
    (52, 2026, 1282600.0, '2026-04-01'),
    (53, 2024, 657000.0, '2024-04-01'),
    (53, 2025, 722700.0, '2025-04-01'),
    (53, 2026, 794970.0, '2026-04-01'),
    (54, 2024, 682000.0, '2024-04-01'),
    (54, 2025, 750200.0, '2025-04-01'),
    (54, 2026, 825220.0, '2026-04-01'),
    (55, 2024, 464000.0, '2024-04-01'),
    (55, 2025, 510400.0, '2025-04-01'),
    (55, 2026, 561440.0, '2026-04-01'),
    (56, 2024, 464000.0, '2024-04-01'),
    (56, 2025, 510400.0, '2025-04-01'),
    (56, 2026, 561440.0, '2026-04-01'),
    (57, 2024, 358000.0, '2024-04-01'),
    (57, 2025, 393800.0, '2025-04-01'),
    (57, 2026, 433180.0, '2026-04-01'),
    (58, 2024, 422000.0, '2024-04-01'),
    (58, 2025, 464200.0, '2025-04-01'),
    (58, 2026, 510620.0, '2026-04-01'),
    (59, 2024, 537000.0, '2024-04-01'),
    (59, 2025, 590700.0, '2025-04-01'),
    (59, 2026, 649770.0, '2026-04-01'),
    (60, 2024, 1890000.0, '2024-04-01'),
    (60, 2025, 2079000.0, '2025-04-01'),
    (60, 2026, 2286900.0, '2026-04-01'),
    (61, 2024, 1101000.0, '2024-04-01'),
    (61, 2025, 1211100.0, '2025-04-01'),
    (61, 2026, 1332210.0, '2026-04-01'),
    (62, 2024, 1053000.0, '2024-04-01'),
    (62, 2025, 1158300.0, '2025-04-01'),
    (62, 2026, 1274130.0, '2026-04-01'),
    (63, 2024, 795000.0, '2024-04-01'),
    (63, 2025, 874500.0, '2025-04-01'),
    (63, 2026, 961950.0, '2026-04-01'),
    (64, 2024, 698000.0, '2024-04-01'),
    (64, 2025, 767800.0, '2025-04-01'),
    (64, 2026, 844580.0, '2026-04-01'),
    (65, 2024, 798000.0, '2024-04-01'),
    (65, 2025, 877800.0, '2025-04-01'),
    (65, 2026, 965580.0, '2026-04-01'),
    (66, 2024, 468000.0, '2024-04-01'),
    (66, 2025, 514800.0, '2025-04-01'),
    (66, 2026, 566280.0, '2026-04-01'),
    (67, 2024, 405000.0, '2024-04-01'),
    (67, 2025, 445500.0, '2025-04-01'),
    (67, 2026, 490050.0, '2026-04-01'),
    (68, 2024, 531000.0, '2024-04-01'),
    (68, 2025, 584100.0, '2025-04-01'),
    (68, 2026, 642510.0, '2026-04-01'),
    (69, 2024, 402000.0, '2024-04-01'),
    (69, 2025, 442200.0, '2025-04-01'),
    (69, 2026, 486420.0, '2026-04-01'),
    (70, 2024, 546000.0, '2024-04-01'),
    (70, 2025, 600600.0, '2025-04-01'),
    (70, 2026, 660660.0, '2026-04-01');

-- Resignation records
INSERT INTO resignations (employee_id, resignation_date, notice_period_days, expected_relieving_date, status) VALUES
    (41, '2025-06-25', 45, '2025-08-09', 'Relieved'),
    (32, '2025-06-05', 45, '2025-07-20', 'Relieved'),
    (10, '2025-06-29', 45, '2025-08-13', 'Relieved'),
    (33, '2025-07-27', 45, '2025-09-10', 'Relieved'),
    (49, '2026-01-26', 45, '2026-03-12', 'Relieved'),
    (23, '2026-06-12', 45, '2026-07-27', 'Pending'),
    (66, '2026-06-30', 45, '2026-08-14', 'Pending'),
    (29, '2026-06-18', 45, '2026-08-02', 'Pending'),
    (21, '2026-06-08', 45, '2026-07-23', 'Pending');