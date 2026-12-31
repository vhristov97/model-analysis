# Do not upgrade: from 4.0.1 on the metastore rejects the get_table call that Spark's Hive client makes.
FROM apache/hive:4.0.0

# JDBC driver for the Postgres metastore database. The image has no curl.
ADD --chmod=644 --checksum=sha256:2a32a9dcbc42d67a50ad3a0de5efd102c8d2be46720045f2cbd6689f160ab7c7 \
    https://repo1.maven.org/maven2/org/postgresql/postgresql/42.7.8/postgresql-42.7.8.jar \
    /opt/hive/lib/postgres.jar
