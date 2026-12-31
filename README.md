# model-analysis

This is a containerised lakehouse for analysing open-weight and closed AI models. It combines a historical snapshot of Hugging Face Hub model metadata with a live stream of usage, speed and price data from OpenRouter.

The question behind it: a solo founder is choosing which models to build on. Should they pay for a closed model's API, use an open model through a provider, or rent a server and self-host? And at what traffic level does each option pay off?

> **Status:** early development. The Docker Compose stack and the OpenRouter polling scripts exist. The pipelines that run on the stack are still being built; the architecture below is the agreed design.

## Data sources

| Role | Source | Shape | Cadence |
|---|---|---|---|
| Batch (primary) | [`cfahlgren1/hub-stats`](https://huggingface.co/datasets/cfahlgren1/hub-stats) `models.parquet` | Parquet snapshot, about 1.7 GB, about 3.2M models (lineage, licences, parameter counts, provider mappings) | weekly |
| Stream (secondary) | OpenRouter frontend API, `stats/endpoint` | JSON per model: per-endpoint 30-min rolling latency, throughput, request count, listed prices, quantization | every 5 min |
| Stream (secondary) | OpenRouter frontend API, `stats/model-activity` | JSON per model: 31 days of daily requests and token totals | every 3 h |

The two sources are joined on the Hugging Face model id: OpenRouter's `hf_slug` = hub-stats `id`.

The OpenRouter routes are public, anonymous and undocumented, so they may change without notice. The pipeline keeps the raw responses so that parsing can be fixed and replayed.

## Architecture

All components run in Docker.

```
HF hub-stats ──(bash, weekly)──────────────────────────────┐
                                                           ▼
OpenRouter ──(Python producers)──► Kafka ──► Spark archive ──► Bronze (HDFS, raw files)
                                     │                          │
                                     │                          ▼ Spark batch
                                     │                    Silver (Iceberg) ──► Gold (Iceberg)
                                     │                                            ▲
                                     └──► Spark Structured Streaming (S01–S05) ───┘
                                                                                  │
                                                     Superset ◄── Trino ◄─────────┘
```

- **Storage:** an HDFS medallion lakehouse.
  - Bronze holds raw files, append-only, and can be used to rebuild everything above it.
  - Silver and gold are Iceberg tables.
  - The Iceberg catalog is Hive Metastore, backed by Postgres.
- **Batch:** Spark jobs.
  - `bronze_to_silver` builds four silver tables: models, lineage, provider mappings and dtype parameters.
  - Three parallel gold jobs answer B01–B10.
  - A daily maintenance job runs Iceberg compaction and snapshot expiry.
- **Stream:**
  - Live producers publish raw OpenRouter responses to Kafka.
  - A Spark archive app writes them to bronze.
  - Spark Structured Streaming apps compute S01–S05 in event-time windows, using stream–stream and stream–batch joins.
  - Replay producers re-publish recorded bronze data to separate topics, at compressed time, for demos and rebuilds.
- **Orchestration:** Airflow.
  - Weekly batch pipeline.
  - Daily maintenance.
  - Producers every 5 min and every 3 h.
  - Manual replay.
- **Serving:** Superset dashboards and SQL Lab, on top of Trino.

## Questions answered

**Batch (B01–B10).** These cover the Hugging Face snapshot:

- supply vs demand per category
- Serbian-capable base models for fine-tuning
- which models fit in 8–128 GB of memory
- which labs others build on most
- whether derived models inherit their parent's licence
- the fastest inference provider
- parameter count vs speed
- model age vs popularity
- context length over time
- the mix of quantization methods

**Stream (S01–S05).** These run on the OpenRouter feed:

- the live break-even request rate for self-hosting vs paying a provider
- provider slowdown and outage alerts
- whether the snapshot's fastest provider also wins on live traffic
- what you give up by choosing the cheapest endpoint
- the live share of requests going to open vs closed models

## Running the stack

Requires Docker with Compose 2.20 or newer. The full stack needs about 5 GB of free memory.

1. Copy `.env.example` to `.env` and fill in every value. The comments show how to generate each one.
2. Start the core services (Postgres, HDFS, Hive Metastore, Spark):

   ```bash
   docker compose up -d --build
   ```

3. Add the rest by profile, as needed:

   ```bash
   docker compose --profile stream up -d          # Kafka
   docker compose --profile orchestration up -d   # Airflow
   docker compose --profile serving up -d         # Trino and Superset
   docker compose --profile debug up -d           # Kafka UI
   ```

Stop everything with `docker compose --profile '*' down`. Adding `-v` also deletes all data.

| Service | Address |
|---|---|
| Superset | http://localhost:8088 (user `admin`) |
| Airflow | http://localhost:8080 |
| Trino | http://localhost:9080 (user `developer`) |
| Spark master | http://localhost:8000 (UI), `spark://localhost:7077` (job submission) |
| Spark workers | http://localhost:8001, http://localhost:8002 |
| HDFS NameNode | http://localhost:9870 (UI), `hdfs://localhost:9000` (file system) |
| Hive Metastore | `thrift://localhost:9083` |
| Kafka | `localhost:29092` |
| Kafka UI | http://localhost:8092 |

All ports are published on localhost only.

## Development

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12.

```bash
uv sync
uv run python -m model_analysis.ingestion.stream.endpoints   # poll the endpoints route once
uv run python -m model_analysis.ingestion.stream.activity    # poll the activity route once
```

Polled responses are written under `src/model_analysis/data/openrouter/`, which is git-ignored.

## Repository layout

```
compose.yaml          entry point: includes every component, declares the network and volumes
infra/<component>/    Compose file, Dockerfile and config for each component
dags/                 Airflow DAGs
src/model_analysis/
  ingestion/stream/   OpenRouter polling scripts (endpoints, activity)
  data/               local recordings (git-ignored)
```

## License

MIT, see [LICENSE](LICENSE).
