# Lab Monitor collector

A one-shot Python collector that gathers lab temperatures, writes a rolling
seven-day `data.json` history, uploads it to S3, and exits.

The output is a flat JSON array. Each point contains:

```json
{
  "timestamp": "2026-12-28T13:00:00+00:00",
  "name": "Sensor 1",
  "category": "Environment",
  "value": 18.2,
  "unit": "C"
}
```

Categories are `Environment` or `Hardware`. Hue readings are numbered from
`Sensor 1`; the Cisco reading is `Sensor 3`.

## Configuration

Copy `.env.example` to `.env` and configure:

- `CISCO_HOST`
- `CISCO_SNMP_USER`
- `CISCO_SNMP_AUTH_KEY`
- `CISCO_SNMP_PRIV_KEY`
- `HUE_BRIDGE`
- `HUE_API_KEY`
- `S3_BUCKET`
- `S3_KEY`

AWS credentials and region are read through the standard boto3 credential and
region provider chains.

## Run

The sole application entrypoint is:

```bash
uv run --env-file .env python -m lab_monitor.collector
```

The process performs one collection run and exits. Each run loads the existing
history from S3, builds the updated JSON payload in memory, and uploads it back
to S3 without using local storage. A failed source is recorded as unavailable
if another source succeeds. If every source fails, or the S3 history is invalid,
the process exits unsuccessfully without uploading a new history.

## Docker

Build the collector image:

```bash
docker build -t labmon-collector .
```

Pass configuration at runtime without copying `.env` into the image:

```bash
docker run --rm --env-file .env labmon-collector
```

The container CMD runs the same one-shot collector entrypoint. No persistent
volume is required because S3 is the history's source of truth.

## Tests

```bash
uv sync --locked
uv run --no-sync python -m unittest discover -s tests
```
