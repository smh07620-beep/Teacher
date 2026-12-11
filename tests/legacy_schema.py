"""Test-only copy of the retired legacy host's table builders (2026-12).

Production builds its schema with teacher_app.maintenance migrations. A few
older tests still seed a scratch SQLite database with these exact tables, so
the builders live here instead of in the deleted teacher_app/legacy_host.py.
Patch ``_db_conn`` to point them at a scratch database.
"""
import sys

from teacher_app.common import db as common_db
from teacher_app.maintenance import migrations as schema_migrations


def _db_conn():
    return common_db.get_connection()


def init_user_accounts_db():
    """Explicit legacy compatibility hook; production schema uses migrations."""
    schema_migrations.ensure_user_accounts_base(sys.modules[__name__])


def init_exam_db():
    conn, kind = _db_conn()
    try:
        if kind == "postgres":
            conn.execute("""
                CREATE TABLE IF NOT EXISTS exam_records (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    name TEXT NOT NULL,
                    emp_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    evaluator_name TEXT,
                    evaluator_title TEXT,
                    quiz_title TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    correct_count INTEGER NOT NULL DEFAULT 0,
                    wrong_count INTEGER NOT NULL DEFAULT 0,
                    answers_detail JSONB NOT NULL,
                    group_key TEXT NOT NULL DEFAULT 'grpBio',
                    training_area TEXT NOT NULL DEFAULT 'internal'
                )
            """)
            try:
                conn.execute("ALTER TABLE exam_records ADD COLUMN IF NOT EXISTS group_key TEXT NOT NULL DEFAULT 'grpBio'")
                conn.execute("ALTER TABLE exam_records ADD COLUMN IF NOT EXISTS training_area TEXT NOT NULL DEFAULT 'internal'")
                conn.execute("ALTER TABLE exam_records ADD COLUMN IF NOT EXISTS publication_id TEXT NOT NULL DEFAULT ''")
                conn.execute("ALTER TABLE exam_records ADD COLUMN IF NOT EXISTS publication_hash TEXT NOT NULL DEFAULT ''")
            except Exception:
                pass
        else:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS exam_records (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    name TEXT NOT NULL,
                    emp_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    evaluator_name TEXT,
                    evaluator_title TEXT,
                    quiz_title TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    correct_count INTEGER NOT NULL DEFAULT 0,
                    wrong_count INTEGER NOT NULL DEFAULT 0,
                    answers_detail TEXT NOT NULL,
                    group_key TEXT NOT NULL DEFAULT 'grpBio',
                    training_area TEXT NOT NULL DEFAULT 'internal'
                )
            """)
            existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(exam_records)").fetchall()}
            if "group_key" not in existing_cols:
                conn.execute("ALTER TABLE exam_records ADD COLUMN group_key TEXT NOT NULL DEFAULT 'grpBio'")
            if "training_area" not in existing_cols:
                conn.execute("ALTER TABLE exam_records ADD COLUMN training_area TEXT NOT NULL DEFAULT 'internal'")
            if "publication_id" not in existing_cols:
                conn.execute("ALTER TABLE exam_records ADD COLUMN publication_id TEXT NOT NULL DEFAULT ''")
            if "publication_hash" not in existing_cols:
                conn.execute("ALTER TABLE exam_records ADD COLUMN publication_hash TEXT NOT NULL DEFAULT ''")
    finally:
        conn.close()


def init_materials_db():
    conn, kind = _db_conn()
    try:
        if kind == "postgres":
            conn.execute("""
                CREATE TABLE IF NOT EXISTS materials (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT '',
                    group_key TEXT NOT NULL DEFAULT 'grpBio',
                    training_area TEXT NOT NULL DEFAULT 'internal',
                    folder TEXT NOT NULL,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    date_added TEXT NOT NULL,
                    storage_filename TEXT NOT NULL,
                    storage_backend TEXT NOT NULL DEFAULT 'local',
                    storage_key TEXT NOT NULL DEFAULT '',
                    slides_prefix TEXT NOT NULL DEFAULT '',
                    storage_meta TEXT NOT NULL DEFAULT '{}',
                    material_type TEXT NOT NULL DEFAULT 'standard',
                    atlas_meta TEXT NOT NULL DEFAULT '{}',
                    active BOOLEAN NOT NULL DEFAULT TRUE
                )
            """)
            try:
                conn.execute("ALTER TABLE materials ADD COLUMN IF NOT EXISTS group_key TEXT NOT NULL DEFAULT 'grpBio'")
                conn.execute("ALTER TABLE materials ADD COLUMN IF NOT EXISTS training_area TEXT NOT NULL DEFAULT 'internal'")
                conn.execute("ALTER TABLE materials ADD COLUMN IF NOT EXISTS storage_backend TEXT NOT NULL DEFAULT 'local'")
                conn.execute("ALTER TABLE materials ADD COLUMN IF NOT EXISTS storage_key TEXT NOT NULL DEFAULT ''")
                conn.execute("ALTER TABLE materials ADD COLUMN IF NOT EXISTS slides_prefix TEXT NOT NULL DEFAULT ''")
                conn.execute("ALTER TABLE materials ADD COLUMN IF NOT EXISTS storage_meta TEXT NOT NULL DEFAULT '{}'")
                conn.execute("ALTER TABLE materials ADD COLUMN IF NOT EXISTS material_type TEXT NOT NULL DEFAULT 'standard'")
                conn.execute("ALTER TABLE materials ADD COLUMN IF NOT EXISTS atlas_meta TEXT NOT NULL DEFAULT '{}'")
            except Exception:
                pass
        else:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS materials (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT '',
                    group_key TEXT NOT NULL DEFAULT 'grpBio',
                    training_area TEXT NOT NULL DEFAULT 'internal',
                    folder TEXT NOT NULL,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    date_added TEXT NOT NULL,
                    storage_filename TEXT NOT NULL,
                    storage_backend TEXT NOT NULL DEFAULT 'local',
                    storage_key TEXT NOT NULL DEFAULT '',
                    slides_prefix TEXT NOT NULL DEFAULT '',
                    storage_meta TEXT NOT NULL DEFAULT '{}',
                    material_type TEXT NOT NULL DEFAULT 'standard',
                    atlas_meta TEXT NOT NULL DEFAULT '{}',
                    active INTEGER NOT NULL DEFAULT 1
                )
            """)
            existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(materials)").fetchall()}
            if "group_key" not in existing_cols:
                conn.execute("ALTER TABLE materials ADD COLUMN group_key TEXT NOT NULL DEFAULT 'grpBio'")
            if "training_area" not in existing_cols:
                conn.execute("ALTER TABLE materials ADD COLUMN training_area TEXT NOT NULL DEFAULT 'internal'")
            if "storage_backend" not in existing_cols:
                conn.execute("ALTER TABLE materials ADD COLUMN storage_backend TEXT NOT NULL DEFAULT 'local'")
            if "storage_key" not in existing_cols:
                conn.execute("ALTER TABLE materials ADD COLUMN storage_key TEXT NOT NULL DEFAULT ''")
            if "slides_prefix" not in existing_cols:
                conn.execute("ALTER TABLE materials ADD COLUMN slides_prefix TEXT NOT NULL DEFAULT ''")
            if "storage_meta" not in existing_cols:
                conn.execute("ALTER TABLE materials ADD COLUMN storage_meta TEXT NOT NULL DEFAULT '{}'")
            if "material_type" not in existing_cols:
                conn.execute("ALTER TABLE materials ADD COLUMN material_type TEXT NOT NULL DEFAULT 'standard'")
            if "atlas_meta" not in existing_cols:
                conn.execute("ALTER TABLE materials ADD COLUMN atlas_meta TEXT NOT NULL DEFAULT '{}'")
    finally:
        conn.close()


def init_quiz_db():
    """所有組別的考題頁籤與題目皆使用資料庫動態管理。"""
    conn, kind = _db_conn()
    try:
        if kind == "postgres":
            conn.execute("""
                CREATE TABLE IF NOT EXISTS quiz_categories (
                    id TEXT PRIMARY KEY,
                    group_key TEXT NOT NULL DEFAULT 'grpBio',
                    training_area TEXT NOT NULL DEFAULT 'internal',
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    date_added TEXT NOT NULL,
                    active BOOLEAN NOT NULL DEFAULT TRUE
                )
            """)
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS training_area TEXT NOT NULL DEFAULT 'internal'")
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS blind_mode BOOLEAN NOT NULL DEFAULT FALSE")
            # V5.4.0：考試層級設定。draw_count=0 代表使用全部啟用題目。
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS draw_count INTEGER NOT NULL DEFAULT 0")
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS passing_score INTEGER NOT NULL DEFAULT 80")
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS audience TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS draw_rules JSONB NOT NULL DEFAULT '{}'::jsonb")
            # V5.6.1：出題流程必須經過審核後才能發布；既有考試視為已審核以維持相容。
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS review_status TEXT NOT NULL DEFAULT 'approved'")
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS reviewer_name TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS reviewed_at TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS published_at TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS publication_id TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS publication_hash TEXT NOT NULL DEFAULT ''")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS quiz_publications (
                    id TEXT PRIMARY KEY,
                    quiz_category_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    reviewer_name TEXT NOT NULL DEFAULT '',
                    snapshot_hash TEXT NOT NULL,
                    snapshot JSONB NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_quiz_publications_category ON quiz_publications(quiz_category_id, created_at DESC)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS quiz_questions (
                    id TEXT PRIMARY KEY,
                    quiz_category_id TEXT NOT NULL,
                    tag TEXT NOT NULL DEFAULT '',
                    question TEXT NOT NULL,
                    question_type TEXT NOT NULL DEFAULT 'choice',
                    image_url TEXT NOT NULL DEFAULT '',
                    options JSONB NOT NULL,
                    correct INTEGER NOT NULL DEFAULT 0,
                    answer_config JSONB NOT NULL DEFAULT '{}'::jsonb,
                    explanation TEXT NOT NULL DEFAULT '',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    active BOOLEAN NOT NULL DEFAULT TRUE
                )
            """)
            conn.execute("ALTER TABLE quiz_questions ADD COLUMN IF NOT EXISTS active BOOLEAN NOT NULL DEFAULT TRUE")
            conn.execute("ALTER TABLE quiz_questions ADD COLUMN IF NOT EXISTS answer_config JSONB NOT NULL DEFAULT '{}'::jsonb")
            conn.execute("ALTER TABLE quiz_questions ADD COLUMN IF NOT EXISTS difficulty TEXT NOT NULL DEFAULT 'standard'")
        else:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS quiz_categories (
                    id TEXT PRIMARY KEY,
                    group_key TEXT NOT NULL DEFAULT 'grpBio',
                    training_area TEXT NOT NULL DEFAULT 'internal',
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    date_added TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1
                )
            """)
            existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(quiz_categories)").fetchall()}
            if "training_area" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN training_area TEXT NOT NULL DEFAULT 'internal'")
            if "blind_mode" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN blind_mode INTEGER NOT NULL DEFAULT 0")
            if "draw_count" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN draw_count INTEGER NOT NULL DEFAULT 0")
            if "passing_score" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN passing_score INTEGER NOT NULL DEFAULT 80")
            if "audience" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN audience TEXT NOT NULL DEFAULT ''")
            if "draw_rules" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN draw_rules TEXT NOT NULL DEFAULT '{}'")
            if "review_status" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN review_status TEXT NOT NULL DEFAULT 'approved'")
            if "reviewer_name" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN reviewer_name TEXT NOT NULL DEFAULT ''")
            if "reviewed_at" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN reviewed_at TEXT NOT NULL DEFAULT ''")
            if "published_at" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN published_at TEXT NOT NULL DEFAULT ''")
            if "publication_id" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN publication_id TEXT NOT NULL DEFAULT ''")
            if "publication_hash" not in existing_cols:
                conn.execute("ALTER TABLE quiz_categories ADD COLUMN publication_hash TEXT NOT NULL DEFAULT ''")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS quiz_publications (
                    id TEXT PRIMARY KEY,
                    quiz_category_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    reviewer_name TEXT NOT NULL DEFAULT '',
                    snapshot_hash TEXT NOT NULL,
                    snapshot TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_quiz_publications_category ON quiz_publications(quiz_category_id, created_at DESC)")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS quiz_questions (
                    id TEXT PRIMARY KEY,
                    quiz_category_id TEXT NOT NULL,
                    tag TEXT NOT NULL DEFAULT '',
                    question TEXT NOT NULL,
                    question_type TEXT NOT NULL DEFAULT 'choice',
                    image_url TEXT NOT NULL DEFAULT '',
                    options TEXT NOT NULL,
                    correct INTEGER NOT NULL DEFAULT 0,
                    answer_config TEXT NOT NULL DEFAULT '{}',
                    explanation TEXT NOT NULL DEFAULT '',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    active INTEGER NOT NULL DEFAULT 1
                )
            """)
            q_existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(quiz_questions)").fetchall()}
            if "active" not in q_existing_cols:
                conn.execute("ALTER TABLE quiz_questions ADD COLUMN active INTEGER NOT NULL DEFAULT 1")
            if "answer_config" not in q_existing_cols:
                conn.execute("ALTER TABLE quiz_questions ADD COLUMN answer_config TEXT NOT NULL DEFAULT '{}'")
            if "difficulty" not in q_existing_cols:
                conn.execute("ALTER TABLE quiz_questions ADD COLUMN difficulty TEXT NOT NULL DEFAULT 'standard'")
    finally:
        conn.close()


def init_learning_db():
    """V5：課程、教材完成紀錄、PGY進度與問答題人工審閱欄位。"""
    conn, kind = _db_conn()
    try:
        if kind == "postgres":
            conn.execute("""
                CREATE TABLE IF NOT EXISTS courses (
                    id TEXT PRIMARY KEY,
                    training_area TEXT NOT NULL DEFAULT 'pgy',
                    group_key TEXT NOT NULL DEFAULT 'grpBio',
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    date_added TEXT NOT NULL,
                    active BOOLEAN NOT NULL DEFAULT TRUE
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS material_progress (
                    emp_id TEXT NOT NULL,
                    name TEXT NOT NULL DEFAULT '',
                    material_id TEXT NOT NULL,
                    completed_at TEXT NOT NULL,
                    PRIMARY KEY (emp_id, material_id)
                )
            """)
            conn.execute("ALTER TABLE materials ADD COLUMN IF NOT EXISTS course_id TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE quiz_categories ADD COLUMN IF NOT EXISTS course_id TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE exam_records ADD COLUMN IF NOT EXISTS course_id TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE exam_records ADD COLUMN IF NOT EXISTS review_status TEXT NOT NULL DEFAULT 'completed'")
            conn.execute("ALTER TABLE exam_records ADD COLUMN IF NOT EXISTS reviewed_at TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE exam_records ADD COLUMN IF NOT EXISTS reviewer_name TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE exam_records ADD COLUMN IF NOT EXISTS review_comment TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE exam_records ADD COLUMN IF NOT EXISTS quiz_category_id TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE exam_records ADD COLUMN IF NOT EXISTS passing_score INTEGER NOT NULL DEFAULT 80")
        else:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS courses (
                    id TEXT PRIMARY KEY,
                    training_area TEXT NOT NULL DEFAULT 'pgy',
                    group_key TEXT NOT NULL DEFAULT 'grpBio',
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    date_added TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS material_progress (
                    emp_id TEXT NOT NULL,
                    name TEXT NOT NULL DEFAULT '',
                    material_id TEXT NOT NULL,
                    completed_at TEXT NOT NULL,
                    PRIMARY KEY (emp_id, material_id)
                )
            """)
            def add_col(table, name, ddl):
                cols={r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
                if name not in cols:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")
            add_col('materials','course_id',"course_id TEXT NOT NULL DEFAULT ''")
            add_col('quiz_categories','course_id',"course_id TEXT NOT NULL DEFAULT ''")
            add_col('exam_records','course_id',"course_id TEXT NOT NULL DEFAULT ''")
            add_col('exam_records','review_status',"review_status TEXT NOT NULL DEFAULT 'completed'")
            add_col('exam_records','reviewed_at',"reviewed_at TEXT NOT NULL DEFAULT ''")
            add_col('exam_records','reviewer_name',"reviewer_name TEXT NOT NULL DEFAULT ''")
            add_col('exam_records','review_comment',"review_comment TEXT NOT NULL DEFAULT ''")
            add_col('exam_records','quiz_category_id',"quiz_category_id TEXT NOT NULL DEFAULT ''")
            add_col('exam_records','passing_score',"passing_score INTEGER NOT NULL DEFAULT 80")
    finally:
        conn.close()


def init_material_jobs_db():
    conn, kind = _db_conn()
    try:
        # Kept here for direct legacy-app imports; pgy_app also runs the
        # schema_migrations 0067 compatibility ensure on every startup.
        boolean = "BOOLEAN" if kind == "postgres" else "INTEGER"
        default_bool = "TRUE" if kind == "postgres" else "1"
        conn.execute("CREATE TABLE IF NOT EXISTS r2_upload_reservations (id TEXT PRIMARY KEY,upload_id TEXT NOT NULL UNIQUE,object_key TEXT NOT NULL UNIQUE,reserved_bytes BIGINT NOT NULL,status TEXT NOT NULL DEFAULT 'active',created_at TEXT NOT NULL,expires_at TEXT NOT NULL,released_at TEXT NOT NULL DEFAULT '',release_reason TEXT NOT NULL DEFAULT '')")
        conn.execute(f"CREATE TABLE IF NOT EXISTS r2_usage_ledger (id TEXT PRIMARY KEY,object_key TEXT NOT NULL UNIQUE,object_bytes BIGINT NOT NULL,uploaded_at TEXT NOT NULL,deleted_at TEXT NOT NULL DEFAULT '',multipart_parts INTEGER NOT NULL DEFAULT 0,estimated_operations BIGINT NOT NULL DEFAULT 0,is_staging {boolean} NOT NULL DEFAULT {default_bool})")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_r2_upload_reservations_active ON r2_upload_reservations(status, expires_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_r2_usage_ledger_active ON r2_usage_ledger(deleted_at, uploaded_at)")
        if kind == "postgres":
            conn.execute("""
                CREATE TABLE IF NOT EXISTS material_jobs (
                    id TEXT PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'queued',
                    priority INTEGER NOT NULL DEFAULT 50,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    available_at TEXT NOT NULL,
                    started_at TEXT NOT NULL DEFAULT '',
                    finished_at TEXT NOT NULL DEFAULT '',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 3,
                    stage TEXT NOT NULL DEFAULT '等待處理',
                    detail TEXT NOT NULL DEFAULT '',
                    progress_percent INTEGER NOT NULL DEFAULT 0,
                    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
                    staging_path TEXT NOT NULL,
                    staging_backend TEXT NOT NULL DEFAULT 'local',
                    staging_key TEXT NOT NULL DEFAULT '',
                    original_name TEXT NOT NULL DEFAULT '',
                    material_id TEXT NOT NULL DEFAULT '',
                    source_sha256 TEXT NOT NULL DEFAULT '',
                    source_bytes BIGINT NOT NULL DEFAULT 0,
                    error TEXT NOT NULL DEFAULT '',
                    result JSONB NOT NULL DEFAULT '{}'::jsonb,
                    worker_id TEXT NOT NULL DEFAULT '',
                    cancel_requested BOOLEAN NOT NULL DEFAULT FALSE
                )
            """)
            conn.execute("ALTER TABLE material_jobs ADD COLUMN IF NOT EXISTS staging_backend TEXT NOT NULL DEFAULT 'local'")
            conn.execute("ALTER TABLE material_jobs ADD COLUMN IF NOT EXISTS staging_key TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE material_jobs ADD COLUMN IF NOT EXISTS original_name TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE material_jobs ADD COLUMN IF NOT EXISTS worker_last_seen TEXT NOT NULL DEFAULT ''")
            conn.execute("ALTER TABLE material_jobs ADD COLUMN IF NOT EXISTS cleanup_pending BOOLEAN NOT NULL DEFAULT FALSE")
            conn.execute("ALTER TABLE material_jobs ADD COLUMN IF NOT EXISTS progress_percent INTEGER NOT NULL DEFAULT 0")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_material_jobs_queue ON material_jobs(status, priority DESC, created_at)")
        else:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS material_jobs (
                    id TEXT PRIMARY KEY,
                    status TEXT NOT NULL DEFAULT 'queued',
                    priority INTEGER NOT NULL DEFAULT 50,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    available_at TEXT NOT NULL,
                    started_at TEXT NOT NULL DEFAULT '',
                    finished_at TEXT NOT NULL DEFAULT '',
                    attempts INTEGER NOT NULL DEFAULT 0,
                    max_attempts INTEGER NOT NULL DEFAULT 3,
                    stage TEXT NOT NULL DEFAULT '等待處理',
                    detail TEXT NOT NULL DEFAULT '',
                    progress_percent INTEGER NOT NULL DEFAULT 0,
                    payload TEXT NOT NULL DEFAULT '{}',
                    staging_path TEXT NOT NULL,
                    staging_backend TEXT NOT NULL DEFAULT 'local',
                    staging_key TEXT NOT NULL DEFAULT '',
                    original_name TEXT NOT NULL DEFAULT '',
                    worker_last_seen TEXT NOT NULL DEFAULT '',
                    cleanup_pending INTEGER NOT NULL DEFAULT 0,
                    material_id TEXT NOT NULL DEFAULT '',
                    source_sha256 TEXT NOT NULL DEFAULT '',
                    source_bytes INTEGER NOT NULL DEFAULT 0,
                    error TEXT NOT NULL DEFAULT '',
                    result TEXT NOT NULL DEFAULT '{}',
                    worker_id TEXT NOT NULL DEFAULT '',
                    cancel_requested INTEGER NOT NULL DEFAULT 0
                )
            """)
            existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(material_jobs)").fetchall()}
            if "staging_backend" not in existing_cols:
                conn.execute("ALTER TABLE material_jobs ADD COLUMN staging_backend TEXT NOT NULL DEFAULT 'local'")
            if "staging_key" not in existing_cols:
                conn.execute("ALTER TABLE material_jobs ADD COLUMN staging_key TEXT NOT NULL DEFAULT ''")
            if "original_name" not in existing_cols:
                conn.execute("ALTER TABLE material_jobs ADD COLUMN original_name TEXT NOT NULL DEFAULT ''")
            if "worker_last_seen" not in existing_cols:
                conn.execute("ALTER TABLE material_jobs ADD COLUMN worker_last_seen TEXT NOT NULL DEFAULT ''")
            if "cleanup_pending" not in existing_cols:
                conn.execute("ALTER TABLE material_jobs ADD COLUMN cleanup_pending INTEGER NOT NULL DEFAULT 0")
            if "progress_percent" not in existing_cols:
                conn.execute("ALTER TABLE material_jobs ADD COLUMN progress_percent INTEGER NOT NULL DEFAULT 0")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_material_jobs_queue ON material_jobs(status, priority, created_at)")
    finally:
        conn.close()


# Host attributes some older tests patch when they pass this module as the
# "base" object to canonical helpers (e.g. smart_learning_67.auto_index_material).
UPLOADED_SLIDES_DIR = None


def get_material(material_id):
    from teacher_app.materials import repository as material_repository

    return material_repository.get_material(material_id)
