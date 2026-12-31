# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

This is a containerised lakehouse that compares open-weight and closed AI models. It has two inputs: a batch Hugging Face Hub metadata snapshot, and a stream polled from OpenRouter's undocumented frontend API. The end user is one SQL-literate founder who works through Superset.

**Status:** early. The repo has the Docker Compose stack (`compose.yaml` and `infra/`), the Python package skeleton and two OpenRouter polling scripts. The services run, but the pipelines under "Target architecture" (ingestion, Spark jobs, producers, DAGs, dashboards) are agreed design that has not been built yet.

## Commands

The project is managed with uv and needs Python 3.12. It depends only on `requests`. Use uv for every Python install, including inside Dockerfiles; never `pip install`.

```bash
uv sync                                                    # create .venv and install the package (editable)
uv run python -m model_analysis.ingestion.stream.endpoints # one poll of the endpoints route
uv run python -m model_analysis.ingestion.stream.activity  # one poll of the activity route (see known issues)
```

There are no tests, linter or Airflow DAGs yet.

```bash
docker compose up -d --build                                         # core: postgres, hdfs, hive-metastore, spark
docker compose --profile orchestration --profile serving up -d       # add Airflow, Trino and Superset
docker compose --profile stream up -d                                # add Kafka
docker compose --profile '*' down                                    # stop everything; add -v only to delete all data
```

## Compose stack

- The root `compose.yaml` only has the project name, the `include` list, and all networks and volumes. Each component has its own `infra/<name>/` folder with its compose file, Dockerfile and config. Always run Compose from the root: a component file on its own fails, because it doesn't declare the network and volumes.
- **Profiles:** core services have none. The others are `stream` (kafka), `orchestration` (Airflow), `serving` (Trino, Superset) and `debug` (kafka-ui, airflow-cli). A service may only depend on core services or on services in its own profile.
- **`.env`** holds secrets only; `.env.example` lists them. Fixed settings go in the component's compose file or `config/`. Don't use `env_file`: give each service only the variables it needs.
- All ports are published on 127.0.0.1 only. Airflow and Trino have no login.

| Component | Version | Notes |
|---|---|---|
| Spark | 4.1.4 | Iceberg has no runtime for 4.2 or newer. `pyspark` in `infra/airflow/Dockerfile` must be the same version. |
| Iceberg | 1.12.0 | The runtime jar is in both the Spark and Airflow images. |
| Hive Metastore | 4.0.0 | Don't upgrade: 4.0.1, 4.1.0 and 4.2.1 reject the `get_table` call that Spark's Hive client makes. |
| Trino | 484 | User `superset` is read-only; user `developer` has full access. |
| Airflow | 3.3.2 | LocalExecutor, no triggerer. Uses Python 3.10, like the Spark image. |

- Tables have the same name in Spark and Trino: `iceberg.<schema>.<table>`.
- Airflow mounts `infra/spark/config`, because `spark-submit` runs the driver in the scheduler container.
- The Postgres init script and `CLUSTER_ID` only take effect on empty volumes.

## Live recorder: don't break it

A user crontab entry runs a recorder every 5 minutes:

```
*/5 * * * * /usr/bin/python3 .../model-analysis/src/model_analysis/ingestion/stream/endpoints.py
```

- It runs under the **system** `python3`, not the uv venv, and calls the script by its **file path**.
- If you move, rename or add imports to `endpoints.py` (or the package around it), the cron job breaks silently.
- Missed polls can't be backfilled.
- If you need to restructure, update the crontab entry at the same time, or tell the user.

Output goes to `src/model_analysis/data/openrouter/endpoints/<model>/<DD-MM-YYYY>/<HHMMSS>.json`. It is git-ignored by the `data/` rule. Only `openai/gpt-oss-120b` is polled so far.

## Known issues in the current scripts

- `activity.py` calls `BASE` without `EXTENSION`, so it requests `/stats/` instead of `/stats/model-activity`.
- `endpoints.py` names its function `fetch_activity`.
- The output paths are hard-coded absolute paths.
- Both scripts save only part of the response (`data` or `data.analytics`) and add no fetch timestamp.
  - The agreed design is to store the **unchanged response body plus the recorder's fetch timestamp**.
  - The first recording lost `activity`'s `cachedAt` because of this.

## Target architecture (agreed; services run, pipelines not built yet)

**Rule:** every component runs in Docker (Compose).

**Diagram:** `docs/architecture/diagram.png` shows every component, data flow and Airflow trigger. Read the PNG when you need the overall picture. Its editable source is `docs/architecture/diagram.excalidraw` (large JSON, so don't read it whole). If the architecture changes, tell the user that both files need updating; the PNG is exported from Excalidraw by hand and is embedded in `README.md`.

**Storage**

All three zones live on HDFS.

| Zone | Format | Contents |
|---|---|---|
| Bronze / landing | Plain files, stored as received, no Iceberg | Append-only, the backup for every layer above it. Silver and gold are rebuilt from it by rerunning the normal jobs; there is no separate rebuild job. |
| Silver | Iceberg | Cleaned data |
| Gold | Iceberg | Batch results B01–B10 **and** stream results S01–S05. There is no separate result database; Citus is the fallback if one is needed. |

- The Iceberg catalog is Hive Metastore, backed by Postgres.
- The same Postgres instance also serves Airflow, with a separate database.

**Batch flow** (Airflow, `@weekly`)

1. A bash ingestion script pulls `models.parquet` from HF dataset `cfahlgren1/hub-stats` into `/bronze/hf/hub-stats/models/snapshot=YYYY-MM-DD/`.
2. Spark job #1 `bronze_to_silver` reads bronze once and writes 4 silver tables:
   - `models`: one row per model.
   - `model_lineage`: parent→child edges from `baseModels`.
   - `model_providers`: rows exploded from `inferenceProviderMapping`.
   - `model_dtype_params`: rows from `safetensors.parameters`.
3. Spark jobs #2–#4 run in parallel and write one gold table per question:
   - `gold_lineage`: B02, B04, B05.
   - `gold_deployment`: B03, B06, B07.
   - `gold_catalog`: B01, B08, B09, B10.
4. Job #5 runs daily and does Iceberg maintenance: compaction, `expire_snapshots` and orphan cleanup. The stream tables need it most.

Jobs take the snapshot date as a parameter. Analysis uses the latest snapshot only.

Silver rules:
- Silver drops only rows that are wrong for *every* question. Filters for one question belong in gold.
- A nested field gets its own table only if questions group or join on it. Otherwise it becomes a column on `models`.

**Stream flow**

1. Live producers in Python, triggered by Airflow, publish the raw body plus the fetch timestamp to Kafka:
   - `endpoints` route → topic `endpoints`, every 5 min.
   - `activity` route → topic `activity`, every 3 h.
   - Only these two routes are polled. The uptime and pricing routes were dropped.
2. A Spark Structured Streaming *archive* app reads only the live topics and writes JSONL to bronze, partitioned by date and hour.
3. Replay producers read bronze into **separate** topics `replay_endpoints` and `replay_activity`, at compressed time (e.g. 24 h of recording in about 5 min). Airflow starts them manually.
   - Never mix replay into the live topics. The archive would store the data twice, and the old event times would fall behind the watermark.
4. Spark Structured Streaming runs S01–S05 as long-lived containers with a restart policy; Airflow does not start them.
   - Each app reads either the live or the replay topics, chosen at startup.
   - Results are written to Iceberg through `foreachBatch`.
5. Joins:
   - **Stream–stream:** S02 publishes incident episodes to Kafka topic `incidents`, which S04 and S01 consume.
   - **Stream–batch:** S01 joins silver `models` for parameter counts. S03 joins gold B06 plus a hand-made provider-name table.

**Serving:** Superset (dashboards and SQL Lab) → Trino → Iceberg. The user gets a read-only Trino login, and only Superset is exposed.

**Spark standalone:** cap every app with `spark.cores.max` and `spark.executor.memory`, because an app takes all cores by default. The dev machine is a 16 GB laptop: run batch and stream one after the other, not together.

## Data gotchas that affect code

**Hub snapshot (`models.parquet`)**

The local copy is `../raw/latest/models.parquet`: 1.74 GB, about 3.24M rows. Never commit it.

- Downloads are snapshot counters (30-day and all-time), not a time series. Time trends come from `createdAt` and `lastModified`.
- About 65% of `pipeline_tag` values are null.
- `baseModels` is often null, so coalesce before you negate flags derived from it.
- `cardData`, `config`, `gguf` and `siblings` are heavy JSON or text columns.
  - Read only the columns you need.
  - Extract the needed fields once in silver.
  - `config` is a JSON string, and quantization comes from `config.quantization_config`.
- Use `safetensors.total` for parameter counts, stored as `params_total` (null, never 0).
- The per-dtype keys contain junk (`onmouseover`, `NOTADTYPE`, ...). Don't clean them: they drop out when you join to the bytes-per-dtype lookup.
- `safetensors.total` differs from the sum of the per-dtype counts for about 2% of models. B07 uses the total, B03 the per-dtype counts.
- There is no quantization column. Derive `quant_class` in this order:
  1. `config.quantization_config`
  2. a `baseModels` relation of `quantized`
  3. tags
  4. GGUF filenames
  5. otherwise `unknown`, never "unquantized"

**OpenRouter**

- Undocumented `frontend` routes, anonymous, with no key.
- Polling faster than the CDN cache returns the same bytes: about 5 min for `stats/endpoint` and about 3 h for `model-activity`. Don't try to bypass the cache.
- The routes may change without notice. That is why bronze keeps the raw JSON and parsing happens in Spark.
- Raw field names differ from what Firecrawl/Alexandria returns, so check against a direct call or the samples in `../raw/openrouter/`.
- Keys:
  - `(permaslug, variant)` across routes.
  - The endpoint UUID (`id` in `endpoints`) across endpoint-level data.
  - `hf_slug` (in `endpoints` and the catalogue) = `models.parquet.id` for the stream–batch join.
- A missing `hf_slug` is `""`, not null. Open vs closed is defined as a non-empty `hf_slug`.
- Versioned permaslugs can map several rows to one HF id. That mapping belongs in silver.
- `endpoints` stats are 30-min **rolling** values that refresh every 5 min, so consecutive samples overlap. `request_count` is the number of requests in the last 30 min.
- `activity` has 31 daily rows of running totals, and the newest row is partial. It has no per-provider split. Use it only for tokens per request.
- Prices in `endpoints.pricing` are USD **per token**; elsewhere they are per 1M tokens.
- Quantization is per endpoint, not per model. Endpoints with `quantization = unknown` are excluded from precision-matched comparisons.
