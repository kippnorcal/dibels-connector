# Progress Monitoring Config
DATA_CONFIG = {
    "Progress Monitoring": {
        "REMOTE_DIR": "/PM",
        "CLOUD_STORAGE_BASE_PATH": 'amplify/mclass_dibels/progress_monitoring',
        "FILE_PREFIX": "dibels_progress_monitoring",
        "REQUIRED_FILENAME_PREFIX": None,
        "JOB_NAME_EXTENSION": None,
    },
    "Benchmark Monitoring": {
        "REMOTE_DIR": "/BM",
        "CLOUD_STORAGE_BASE_PATH": 'amplify/mclass_dibels/benchmark_scores',
        "FILE_PREFIX": "dibels_benchmark_monitoring",
        "REQUIRED_FILENAME_PREFIX": "dibels",
        "JOB_NAME_EXTENSION": "Benchmark Monitoring",
    },
}
