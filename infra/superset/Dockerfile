FROM apache/superset:6.1.0

USER root
# The image's virtualenv has no pip; uv installs into it.
RUN uv pip install --no-cache --python /app/.venv/bin/python \
      psycopg2-binary==2.9.13 trino==0.340.0
USER superset

# /app/pythonpath is on PYTHONPATH.
COPY superset_config.py /app/pythonpath/superset_config.py
