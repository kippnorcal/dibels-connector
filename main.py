import argparse
import base64
import datetime
import logging
import os
import re
import stat
import sys
import traceback

from gbq_connector import CloudStorageClient
from job_notifications import create_notifications
import pandas as pd
import paramiko

from config import DATA_CONFIG


# Logging Config
logging.basicConfig(
    handlers=[
        logging.FileHandler(filename="app.log", mode="w+"),
        logging.StreamHandler(sys.stdout),
    ],
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s: %(message)s",
    datefmt="%Y-%m-%d %I:%M:%S%p %Z",
)


# Runtime Arg Config
parser = argparse.ArgumentParser()

parser.add_argument(
    "--since-date",
    help="Date to search - Date since file was last modified (format YYYY-MM-DD). "
    "Capped at 14 days back; future dates are rejected.",
    dest="since_date",
    default=None,
)

parser.add_argument(
    "--benchmark-monitoring",
    help="Load Benchmark Monitoring files instead of Progress Monitoring",
    dest="benchmark_monitoring",
    action="store_true",
)

args = parser.parse_args()

# Constants
DATA_TYPE = "Benchmark Monitoring" if args.benchmark_monitoring else "Progress Monitoring"
HOSTNAME = os.getenv("HOST")
HOST_KEY = os.getenv("HOST_KEY")
PORT = os.getenv("PORT")
USERNAME = os.getenv("USER")
PASSWORD = os.getenv("PASS")
REMOTE_DIR = DATA_CONFIG[DATA_TYPE]["REMOTE_DIR"]
CLOUD_PATH = DATA_CONFIG[DATA_TYPE]["CLOUD_STORAGE_BASE_PATH"]
FILE_PREFIX = DATA_CONFIG[DATA_TYPE]["FILE_PREFIX"]
REQUIRED_FILENAME_PREFIX = DATA_CONFIG[DATA_TYPE]["REQUIRED_FILENAME_PREFIX"]
JOB_NAME_EXTENSION = DATA_CONFIG[DATA_TYPE]["JOB_NAME_EXTENSION"]
BUCKET = os.getenv("BUCKET")
REGEX_PATTERN = r'(\d{4}-\d{4})'
MAX_LOOKBACK_DAYS = 14

# Globals
logger = logging.getLogger(__name__)
notifications = create_notifications("DIBLES Connector", "mailgun", logs="app.log")


def _get_file_query_time() -> datetime.datetime:
    """Generates a timestamp for searching files on SFTP server. Any files modified after this timestamp will be
    uploaded to Google Cloud Storage. --since-date is capped at MAX_LOOKBACK_DAYS days back and may not be in
    the future."""
    now = datetime.datetime.now(tz=datetime.UTC)
    if args.since_date is None:
        return now - datetime.timedelta(hours=24)

    since = datetime.datetime.strptime(args.since_date, "%Y-%m-%d").replace(tzinfo=datetime.UTC)
    if since.date() > now.date():
        raise ValueError(f"--since-date {args.since_date} is in the future (today is {now.date()} UTC).")

    earliest = datetime.datetime.combine(
        now.date() - datetime.timedelta(days=MAX_LOOKBACK_DAYS), datetime.time.min, tzinfo=datetime.UTC
    )
    if since < earliest:
        logger.warning(
            f"--since-date {args.since_date} is more than {MAX_LOOKBACK_DAYS} days back; "
            f"using {earliest.date()} instead"
        )
        return earliest
    return since


def _extract_year(file_name: str) -> str:
    year_regex = re.compile(REGEX_PATTERN)
    y = year_regex.search(file_name)
    if y is None:
        raise ValueError("A year in YYYY-YYYY format not found in filename.")
    return y.group()


def main():

    if JOB_NAME_EXTENSION is not None:
        notifications.extend_job_name(f": {JOB_NAME_EXTENSION}")

    logger.info(f"Running {DATA_TYPE} load")
    cloud_storage = CloudStorageClient()

    query_time = _get_file_query_time()
    logger.info(f"Looking for files modified since {query_time}")
    query_epoch = query_time.timestamp()

    host_key = paramiko.RSAKey(
        data=base64.b64decode(HOST_KEY)
    )

    host_lookup = f"[{HOSTNAME}]:{PORT}"

    file_count = 0
    file_download_count = 0

    with paramiko.SSHClient() as ssh:
        ssh.get_host_keys().add(
            host_lookup,
            "ssh-rsa",
            host_key,
        )

        ssh.connect(
            hostname=HOSTNAME,
            port=PORT,
            username=USERNAME,
            password=PASSWORD,
        )

        with ssh.open_sftp() as sftp:
            # List files in the remote directory
            # Skip subfolders and anything else that isn't a regular file
            files = [f for f in sftp.listdir_attr(REMOTE_DIR) if stat.S_ISREG(f.st_mode)]
            file_count = len(files)

            if REQUIRED_FILENAME_PREFIX:
                files = [f for f in files if f.filename.startswith(REQUIRED_FILENAME_PREFIX)]
                logger.info(f"{len(files)} file(s) start with '{REQUIRED_FILENAME_PREFIX}'")

            recent_files = [f for f in files if f.st_mtime > query_epoch]

            if recent_files:
                latest = max(recent_files, key=lambda f: f.st_mtime)
                logger.info(
                    f"Found {len(recent_files)} file(s) modified since {query_time}; "
                    f"using most recent: {latest.filename}"
                )

                year = _extract_year(latest.filename)
                file_name = f"{FILE_PREFIX}_{year}.csv"
                remote_path = f"{REMOTE_DIR}/{latest.filename}"
                local_path = f"/code/data/{file_name}"

                logger.info(f"Copying {remote_path} to local dir")
                sftp.get(remote_path, local_path)
                df = pd.read_csv(local_path, sep=",", quotechar='"', doublequote=True, dtype=str, header=0)

                blob_name = f"{CLOUD_PATH}/{year}/{file_name}"
                logger.info(f"Uploading to {blob_name}")
                cloud_storage.load_dataframe_to_cloud_as_csv(BUCKET, blob_name, df)
                file_download_count += 1
            else:
                logger.info(f"No files modified since {query_time}")


    logger.info(f"Evaluated {file_count} file(s) on server")
    logger.info(f"Loaded {file_download_count} file(s) to cloud storage")


if __name__ == "__main__":
    try:
        main()
        notifications.notify()
    except Exception as e:
        logging.exception(e)
        stack_trace = traceback.format_exc()
        notifications.notify(error_message=stack_trace)
