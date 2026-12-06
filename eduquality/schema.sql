CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS organizations (
    id INTEGER NOT NULL, year INTEGER NOT NULL, name TEXT NOT NULL,
    region TEXT NOT NULL, institution TEXT NOT NULL, parent_id INTEGER NOT NULL,
    PRIMARY KEY (id, year)
);
CREATE TABLE IF NOT EXISTS annual (
    id INTEGER NOT NULL, year INTEGER NOT NULL,
    admission_score REAL, degree_share REAL, fulltime_staff_share REAL,
    student_count REAL, faculty_count REAL, fulltime_student_share REAL,
    master_share REAL, foreign_student_share REAL, computers_per_student REAL,
    study_area_per_student REAL, books_per_student REAL, practice_partners REAL,
    education_income_share REAL, income_per_student REAL,
    is_private INTEGER, is_branch INTEGER,
    PRIMARY KEY (id, year), FOREIGN KEY (id, year) REFERENCES organizations(id, year)
);
CREATE TABLE IF NOT EXISTS comparisons (
    id INTEGER NOT NULL, year INTEGER NOT NULL,
    peer_median REAL NOT NULL, peer_count INTEGER NOT NULL, score_gap REAL NOT NULL,
    PRIMARY KEY (id, year), FOREIGN KEY (id, year) REFERENCES annual(id, year)
);
CREATE TABLE IF NOT EXISTS raw_indicators (
    record_id INTEGER PRIMARY KEY, id INTEGER NOT NULL, year INTEGER NOT NULL,
    indicator_name TEXT NOT NULL, indicator_unit TEXT, area TEXT,
    specialty_code TEXT, specialty_section TEXT, indicator_value TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_raw_org_year ON raw_indicators(id, year, indicator_name);
CREATE INDEX IF NOT EXISTS ix_org_parent ON organizations(parent_id, year);
CREATE INDEX IF NOT EXISTS ix_annual_year ON annual(year, is_private, is_branch);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK (role IN ('viewer', 'analyst', 'admin')),
    active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)), created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS datasets (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, filename TEXT NOT NULL,
    origin TEXT NOT NULL, sha256 TEXT NOT NULL, row_count INTEGER NOT NULL,
    first_year INTEGER NOT NULL, last_year INTEGER NOT NULL, created_at TEXT NOT NULL,
    owner_id INTEGER REFERENCES users(id), bundled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS trained_models (
    id TEXT PRIMARY KEY, name TEXT NOT NULL, variant TEXT NOT NULL,
    filename TEXT NOT NULL, sha256 TEXT NOT NULL, threshold REAL NOT NULL,
    decision_method TEXT NOT NULL, params_json TEXT NOT NULL,
    dataset_id TEXT REFERENCES datasets(id), created_at TEXT NOT NULL,
    owner_id INTEGER REFERENCES users(id), bundled INTEGER NOT NULL DEFAULT 0,
    primary_model INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS training_runs (
    id TEXT PRIMARY KEY, model_id TEXT NOT NULL REFERENCES trained_models(id),
    dataset_id TEXT NOT NULL REFERENCES datasets(id), train_until INTEGER NOT NULL,
    validation_year INTEGER NOT NULL, test_until INTEGER NOT NULL,
    train_count INTEGER NOT NULL, validation_count INTEGER NOT NULL, test_count INTEGER NOT NULL,
    metrics_json TEXT NOT NULL, duration REAL NOT NULL, created_at TEXT NOT NULL,
    owner_id INTEGER REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS forecast_runs (
    id TEXT PRIMARY KEY, model_id TEXT NOT NULL REFERENCES trained_models(id),
    source_year INTEGER NOT NULL, target_year INTEGER NOT NULL, scope TEXT NOT NULL,
    owner_id INTEGER REFERENCES users(id), created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast_results (
    run_id TEXT NOT NULL REFERENCES forecast_runs(id) ON DELETE CASCADE,
    org_id INTEGER NOT NULL, name TEXT NOT NULL, admission_score REAL,
    peer_median REAL, risk_score REAL, predicted_risk INTEGER, reason TEXT,
    PRIMARY KEY (run_id, org_id)
);
CREATE TABLE IF NOT EXISTS evaluation_runs (
    id TEXT PRIMARY KEY, model_id TEXT NOT NULL REFERENCES trained_models(id),
    dataset_id TEXT NOT NULL REFERENCES datasets(id), first_year INTEGER NOT NULL,
    last_year INTEGER NOT NULL, metrics_json TEXT NOT NULL, created_at TEXT NOT NULL,
    owner_id INTEGER REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS evaluation_outcomes (
    run_id TEXT NOT NULL REFERENCES evaluation_runs(id) ON DELETE CASCADE,
    org_id INTEGER NOT NULL, target_year INTEGER NOT NULL, peer_median REAL NOT NULL,
    future_score REAL NOT NULL, actual INTEGER NOT NULL, predicted INTEGER NOT NULL,
    risk_score REAL NOT NULL, PRIMARY KEY (run_id, org_id, target_year)
);
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id), subject TEXT NOT NULL,
    message TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new', reply TEXT,
    created_at TEXT NOT NULL, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY, user_id INTEGER REFERENCES users(id),
    operation TEXT NOT NULL, details TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_audit_time ON audit_log(created_at);
