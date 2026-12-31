import os
from urllib.parse import quote

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]

_db_password = quote(os.environ["POSTGRES_PASSWORD_SUPERSET"], safe="")
SQLALCHEMY_DATABASE_URI = (
    f"postgresql+psycopg2://superset:{_db_password}@postgres:5432/superset"
)

# SQL Lab queries run synchronously (no Celery), so allow long ones.
# GUNICORN_TIMEOUT in compose.yaml must be at least as long.
SQLLAB_TIMEOUT = 300
SUPERSET_WEBSERVER_TIMEOUT = 300
