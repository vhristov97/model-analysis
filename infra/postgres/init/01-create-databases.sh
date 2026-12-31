#!/bin/bash
# Runs only when the data volume is empty. To apply a change, remove the postgres_data volume.
set -e

create_db() {
  local role=$1 database=$2 password=$3
  # log_min_error_statement keeps the password out of the server log if a statement fails.
  psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
    -v role="$role" -v database="$database" -v password="$password" <<'SQL'
SET log_min_error_statement = panic;
CREATE ROLE :"role" LOGIN PASSWORD :'password';
CREATE DATABASE :"database" OWNER :"role";
SQL
}

create_db hive metastore "$POSTGRES_PASSWORD_HIVE"
create_db airflow airflow "$POSTGRES_PASSWORD_AIRFLOW"
create_db superset superset "$POSTGRES_PASSWORD_SUPERSET"
