# DIBELS connector
Automation for fetching DIBELS files from sftp server and loading to Google Cloud Storage (GCS).

# Overview
This automation will fetch the most recent file from the DIBELS sftp server and load that file to GCS. Every time the automation is run, the existing file on GCS is overwritten with the latest file.

On each run, the automation:
1. Lists the remote directory for the data type and ignores anything that isn't a regular file (subfolders, links, etc.).
2. If the data type has a `REQUIRED_FILENAME_PREFIX`, ignores files whose names don't start with it.
3. Keeps the files modified since the query time (the last 24 hours by default, or `--since-date`).
4. Loads only the most recent of those files. If none qualify, nothing is loaded.

### Data Types
The automation loads one of two data types, each configured in `DATA_CONFIG` in `config.py`:

| Data type | Runtime flag | `REMOTE_DIR` | `REQUIRED_FILENAME_PREFIX` |
|---|---|---|---|
| Progress Monitoring | *(default)* | `/PM` | none |
| Benchmark Monitoring | `--benchmark-monitoring` | `/BM` | `dibels` |

Each entry also sets `CLOUD_STORAGE_BASE_PATH` (where the file is written in the bucket) and `FILE_PREFIX` (the name of the uploaded file). The prefix match is case-sensitive.

## Dependencies
- Python
- Docker
- Google Cloud Storage
- Mailgun

## Setup

### .env File
At the root of the repo, create a `.env` file with the following variables. The remote directory and cloud storage path are set per data type in `config.py`, not here.

```dotenv
# SFTP Server Crendentials
HOST=
USER=
PASS=
PORT=
HOST_KEY=  # Base64-encoded RSA public key of the SFTP server


# Google Cloud Storage
GOOGLE_APPLICATION_CREDENTIALS= # Name of credential file
GBQ_PROJECT=
BUCKET=


# Mailgun & email notification variables
MG_DOMAIN=
MG_API_URL=
MG_API_KEY=
FROM_ADDRESS=
TO_ADDRESS=
FAILURE_EMAIL=
```

### Cloud Storage Credentials
Save credential file in the project's root dir and make sure it's name matches the `GOOGLE_APPLICATION_CREDENTIALS` variable in the `.env` file.

### Year Regex Variable
The automation will try to identify the year of the file by looking for a `YYYY-YYYY` format in the file name. The regex pattern for this is in a variable named `REGEX_PATTERN` near the top of the `main.py` file.

The year identified by the regex will be used in the file path on Google Cloud Storage to separate files by year. If the naming convention ever changes, and the regex fails to find a year, a `ValueError` will be raised. Update the regex pattern to fix this. [Regex101](https://regex101.com/) is a great site for testing patterns.

## Build and Run Job

Build the Docker image by running the following command in the project's root:

```shell
docker build -t dibels-connector .
```

Run the job by running the below command. By default, the automation will look for new files from the last 24 hours.

```shell
docker run --rm -t dibels-connector
```

To look further back, for example to recover after a failed run, use the `--since-date` runtime argument and add a date in `YYYY-MM-DD` format (read as UTC). The most recent matching file since that date is loaded.

```shell
docker run --rm -t dibels-connector --since-date YYYY-MM-DD  # within the last 14 days
```

`--since-date` has two limits:
- **14-day cap:** a date more than 14 days back is replaced with midnight UTC 14 days ago, and a warning is logged. The cap is set by `MAX_LOOKBACK_DAYS` in `main.py`.
- **No future dates:** a date after today (UTC) raises a `ValueError` and the job fails.

To load Benchmark Monitoring files instead of Progress Monitoring, add the `--benchmark-monitoring` flag. It can be combined with `--since-date`:

```shell
docker run --rm -t dibels-connector --benchmark-monitoring
docker run --rm -t dibels-connector --benchmark-monitoring --since-date YYYY-MM-DD  # within the last 14 days
```