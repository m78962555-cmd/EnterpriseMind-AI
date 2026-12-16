CREATE TABLE IF NOT EXISTS departments (
    department_id integer PRIMARY KEY,
    department_name text NOT NULL UNIQUE CHECK (btrim(department_name) <> '')
);

CREATE TABLE IF NOT EXISTS employees (
    employee_id integer PRIMARY KEY,
    employee_name text NOT NULL CHECK (btrim(employee_name) <> ''),
    department_id integer NOT NULL REFERENCES departments(department_id),
    position text NOT NULL CHECK (btrim(position) <> ''),
    hire_date date NOT NULL,
    status text NOT NULL DEFAULT '在職' CHECK (status IN ('在職', '離職'))
);

CREATE INDEX IF NOT EXISTS employees_department_idx ON employees(department_id);
