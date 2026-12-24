# Python 3.10 matches the interpreter in the Spark image, which PySpark requires.
FROM apache/airflow:3.3.2-python3.10

USER root

# Java for spark-submit; build tools and Kerberos headers for the HDFS provider.
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential openjdk-17-jre-headless curl libkrb5-dev \
    && rm -rf /var/lib/apt/lists/*

ENV JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64

USER airflow

COPY requirements.txt /requirements.txt
RUN uv pip install --no-cache \
      --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.3.2/constraints-3.10.txt \
      -r /requirements.txt

# Same Spark version as infra/spark, so not the one Airflow's constraints pin. The Iceberg
# runtime is needed here too, because spark-submit runs the driver in this container.
# pyspark-client, which the Spark provider pulls in, installs into the same package directory.
RUN uv pip uninstall pyspark-client \
    && uv pip install --no-cache pyspark==4.1.4 \
    && curl --fail --location --retry 3 \
      --output "$(python -c 'import pyspark; print(pyspark.__path__[0])')/jars/iceberg-spark-runtime.jar" \
      https://repo1.maven.org/maven2/org/apache/iceberg/iceberg-spark-runtime-4.1_2.13/1.12.0/iceberg-spark-runtime-4.1_2.13-1.12.0.jar

WORKDIR /opt/airflow
