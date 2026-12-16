
from pathlib import Path
from sqlalchemy import text
from db_config import get_engine

BASE_DIR = Path(__file__).resolve().parents[1]

SCHEMA_FILE = BASE_DIR / "sql" / "schema.sql"

engine = get_engine()

try:

    print("Connecting to PostgreSQL...")

    with open(
        SCHEMA_FILE,
        "r",
        encoding="utf-8"
    ) as file:

        schema_sql = file.read()

    with engine.begin() as connection:

        print("Creating database tables...")

        connection.exec_driver_sql(schema_sql)

        print("Database schema created successfully!")

        result = connection.execute(
            text("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_type = 'BASE TABLE'
                ORDER BY table_name;
            """)
        )

        print("\n--- DATABASE TABLES ---")

        tables = result.fetchall()

        for row in tables:
            print(row[0])

        print(f"\nTotal tables: {len(tables)}")

except Exception as error:

    print("Schema creation failed!")
    print(error)
    raise

finally:

    engine.dispose()
