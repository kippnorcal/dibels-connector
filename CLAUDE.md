# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A single-script job (`main.py`) that pulls DIBELS progress-monitoring CSVs from an SFTP server and uploads them to Google Cloud Storage. It runs in Docker on a remote server; there is no test suite or linter configured.

## Commands

```shell
docker build -t dibels-connector .
docker run --rm -t dibels-connector                          # files modified in the last 24h
docker run --rm -t dibels-connector --since-date 2026-06-01  # files modified since a date
docker run --rm -t dibels-connector --benchmark-monitoring   # Benchmark Monitoring instead of Progress Monitoring
```

`--since-date` is capped at `MAX_LOOKBACK_DAYS` (14) days back with a warning, and a future date raises `ValueError`.

Dependencies are managed with Pipenv (Python 3.14). The Dockerfile runs `pipenv install --skip-lock`, so `Pipfile.lock` is not used in the image build.

## How it works

- Two data types, each defined in `config.py`'s `DATA_CONFIG` with its own `REMOTE_DIR`, `CLOUD_STORAGE_BASE_PATH` and `FILE_PREFIX`: "Progress Monitoring" (default) and "Benchmark Monitoring" (selected with `--benchmark-monitoring`). Progress Monitoring runs nightly. Benchmark Monitoring is ad hoc: it runs nightly only during a few windows of the school year.
- Secrets and environment-specific settings come from environment variables (see the `.env` section in README.md): SFTP creds (`HOST`, `PORT`, `USER`, `PASS`, `HOST_KEY`), GCS (`BUCKET`, `GOOGLE_APPLICATION_CREDENTIALS`), and Mailgun vars consumed by `job_notifications`.
- `HOST_KEY` is a base64-encoded RSA public key, pinned explicitly into paramiko's host keys as `[HOST]:PORT` before connecting.
- Only regular files in `REMOTE_DIR` are considered; if the data type's `REQUIRED_FILENAME_PREFIX` is set (Benchmark Monitoring: `dibels`), names must start with it. Of the files whose `st_mtime` is newer than the query time, only the most recent is loaded. Its school year (`YYYY-YYYY`, via `REGEX_PATTERN`) is extracted from the remote filename. If no year is found, `_extract_year` raises `ValueError`. The file is downloaded to `/code/data/` (the connector only ever runs in Docker, so this hardcoded container path is intended), read with pandas as all-string columns, and uploaded to `{CLOUD_STORAGE_BASE_PATH}/{year}/{FILE_PREFIX}_{year}.csv`. Each run overwrites the blob for that year.
- `gbq_connector.CloudStorageClient` and `job_notifications.create_notifications` are internal KIPP NorCal packages from PyPI. Success and failure both send a Mailgun email; failures include the stack trace. Logs go to `app.log` and stdout, and `app.log` is attached to the notification.
## Deployment

On every push to `main`, `.github/workflows/deploy.yml` SSHes into the host server, hard-resets to `origin/main`, and rebuilds the Docker image. Scheduling of the container happens outside this repo.
