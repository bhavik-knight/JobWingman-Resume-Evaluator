import json
import logging

import psycopg2
from app.core.config import DATABASE_URL

logger = logging.getLogger("jobwingman-resume-evaluator.core.database")


def get_db_connection():
    return psycopg2.connect(DATABASE_URL)


def init_db():
    init_query = """
    CREATE TABLE IF NOT EXISTS parsing_logs (
        id SERIAL PRIMARY KEY,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        resume_name VARCHAR(255),
        raw_text_length INT,
        markdown_text TEXT,
        raw_llm_output TEXT,
        cleaned_json_output JSONB,
        is_success BOOLEAN,
        error_message TEXT
    );
    """
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute(init_query)
        conn.commit()
        cur.close()
        conn.close()
        logger.info(
            "Database initialized successfully: parsing_logs table created or verified."
        )
    except Exception as e:
        logger.warning(
            f"Database initialization warning (parsing_logs table check failed): {e}"
        )


# Execute database initialization during module loading
init_db()


def insert_parsing_log(log_data: dict):
    try:
        conn = get_db_connection()
        cur = conn.cursor()

        # Serialize dict to JSON string for the JSONB column
        cleaned_json = None
        if log_data.get("cleaned_json_output") is not None:
            cleaned_json = json.dumps(log_data["cleaned_json_output"])

        cur.execute(
            """
            INSERT INTO parsing_logs (
                resume_name,
                raw_text_length,
                markdown_text,
                raw_llm_output,
                cleaned_json_output,
                is_success,
                error_message
            ) VALUES (%s, %s, %s, %s, %s, %s, %s);
        """,
            (
                log_data.get("resume_name"),
                log_data.get("raw_text_length"),
                log_data.get("markdown_text"),
                log_data.get("raw_llm_output"),
                cleaned_json,
                log_data.get("is_success"),
                log_data.get("error_message"),
            ),
        )
        conn.commit()
        cur.close()
        conn.close()
        logger.info(
            "Successfully persisted parsing log entry to PostgreSQL parsing_logs table."
        )
    except Exception as e:
        logger.warning(f"Database logging ledger commit warning: {e}")
