"""
db.py: shared database helpers. Every other script imports from here.

What it should provide:
    get_engine()  -> a SQLAlchemy Engine connected to the `pnl` database
    load_config() -> the contents of config.yaml as a Python dict

Hints:
    * python-dotenv: load_dotenv() reads .env into environment variables
    * os.getenv("PGHOST") etc. to read them
    * sqlalchemy.URL.create(drivername="postgresql+psycopg2", ...) builds the URL
      safely (better than gluing strings together)
    * yaml.safe_load() to read config.yaml
    * Find files relative to THIS file, not the folder you ran the command from:
      Path(__file__).resolve().parent.parent  -> project root

Check yourself:
    python -c "from ingestion.db import get_engine; print(get_engine().connect())"
"""

# TODO: imports

# TODO: PROJECT_ROOT = ...

# TODO: def load_config() -> dict:

# TODO: def get_engine():
