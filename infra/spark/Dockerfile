# Iceberg has no runtime for Spark 4.2 or newer yet. Keep pyspark in infra/airflow on the same version.
FROM apache/spark:4.1.4-java17

COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /usr/local/bin/uv

USER root

# Spark runs Python UDFs through Arrow, so the workers need pyarrow.
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3 curl netcat-openbsd \
    && uv pip install --system --no-cache 'numpy>=1.23,<3' 'pyarrow>=18' \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /opt/hadoop-conf \
    && ln -s /opt/spark /spark

RUN mkdir -p /tmp/ivy \
    && /opt/spark/bin/spark-submit \
      --conf spark.jars.ivy=/tmp/ivy \
      --packages org.apache.spark:spark-sql-kafka-0-10_2.13:4.1.4,org.apache.iceberg:iceberg-spark-runtime-4.1_2.13:1.12.0 \
      --class org.apache.spark.examples.SparkPi \
      /opt/spark/examples/jars/spark-examples_2.13-4.1.4.jar 1 \
    && cp /tmp/ivy/jars/*.jar /opt/spark/jars/ \
    && rm -rf /tmp/ivy

COPY config/core-site.xml /opt/hadoop-conf/core-site.xml
COPY config/spark-defaults.conf /opt/spark/conf/spark-defaults.conf

ENV HADOOP_CONF_DIR=/opt/hadoop-conf \
    PYSPARK_PYTHON=python3

USER spark
