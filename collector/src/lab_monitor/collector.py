import asyncio
import json
import logging
import math
import os
import tempfile
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, TypedDict

import boto3
from botocore.exceptions import ClientError
from pythonjsonlogger.json import JsonFormatter

from lab_monitor.cisco import get_cisco_3560cx_temperature
from lab_monitor.hue import get_hue_temperatures

LOGGER = logging.getLogger(__name__)
RETENTION = timedelta(days=7)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    formatter = JsonFormatter(
        "%(asctime)s %(levelname)s %(message)s",
        rename_fields={"asctime": "time", "levelname": "lvl", "message": "msg"},
    )
    formatter.converter = time.gmtime
    formatter.default_time_format = "%Y-%m-%dT%H:%M:%S"
    formatter.default_msec_format = "%s.%03dZ"

    handler.setFormatter(formatter)
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    logging.getLogger("botocore").setLevel(logging.WARNING)


class DataPoint(TypedDict):
    timestamp: str
    name: str
    category: Literal["Environment", "Hardware"]
    value: float
    unit: Literal["C"]


def load_history(path: Path) -> list[DataPoint]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as file:
        payload = json.load(file)
    return parse_history(payload)


def parse_history(payload: object) -> list[DataPoint]:
    if not isinstance(payload, list):
        raise ValueError("Temperature history must be a flat JSON array")

    data_points: list[DataPoint] = []
    for data_point in payload:
        if not isinstance(data_point, dict) or set(data_point) != {
            "timestamp",
            "name",
            "category",
            "value",
            "unit",
        }:
            raise ValueError("Invalid temperature data point")
        timestamp = datetime.fromisoformat(data_point["timestamp"])
        if timestamp.utcoffset() is None:
            raise ValueError("Temperature data point timestamp must include a timezone")
        if not isinstance(data_point["name"], str) or not data_point["name"].strip():
            raise ValueError("Invalid temperature data point name")
        if data_point["category"] not in ("Environment", "Hardware"):
            raise ValueError("Invalid temperature data point category")
        value = data_point["value"]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError("Invalid temperature data point value")
        if data_point["unit"] != "C":
            raise ValueError("Invalid temperature data point unit")
        data_points.append(
            {
                "timestamp": data_point["timestamp"],
                "name": data_point["name"],
                "category": data_point["category"],
                "value": float(value),
                "unit": "C",
            }
        )
    return data_points


def write_history(path: Path, data_points: list[DataPoint]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as file:
            temporary_path = Path(file.name)
            json.dump(data_points, file, allow_nan=False)
            file.write("\n")
        temporary_path.chmod(0o644)
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def load_or_restore_history(path: Path, bucket: str, key: str) -> list[DataPoint]:
    if path.exists():
        LOGGER.info("Loading local temperature history")
        data_points = load_history(path)
        LOGGER.info("Loaded %d local data point(s)", len(data_points))
        return data_points

    LOGGER.info("Local history not found; loading history from S3")
    client = boto3.client("s3")
    try:
        response = client.get_object(Bucket=bucket, Key=key)
    except ClientError as error:
        if error.response["Error"]["Code"] != "NoSuchKey":
            raise
        LOGGER.info("S3 history not found; starting a new history")
        return []
    with closing(response["Body"]) as body:
        data_points = parse_history(json.load(body))
    LOGGER.info("Loaded %d data point(s) from S3", len(data_points))
    return data_points


def save_and_upload_history(
    path: Path, bucket: str, key: str, data_points: list[DataPoint]
) -> None:
    LOGGER.info("Saving %d data point(s) locally", len(data_points))
    write_history(path, data_points)
    LOGGER.info("Uploading temperature history to S3")
    with path.open("rb") as file:
        boto3.client("s3").put_object(
            Bucket=bucket,
            Key=key,
            Body=file,
            ContentType="application/json",
            CacheControl="public, max-age=0, s-maxage=60",
        )
    LOGGER.info("Temperature history uploaded to S3")


async def collect_sample() -> list[DataPoint]:
    timestamp = datetime.now(UTC).isoformat()
    data_points: list[DataPoint] = []

    try:
        LOGGER.info("Collecting environment temperatures")
        environment = get_hue_temperatures()
        if not all(math.isfinite(value) for value in environment):
            raise ValueError("Environment readings contain a non-finite value")
        data_points.extend(
            {
                "timestamp": timestamp,
                "name": f"Sensor {index}",
                "category": "Environment",
                "value": value,
                "unit": "C",
            }
            for index, value in enumerate(environment, start=1)
        )
        LOGGER.info("Collected %d environment readings", len(environment))
    except Exception:
        LOGGER.exception("Environment collection failed")

    try:
        LOGGER.info("Collecting device temperatures")
        devices = [float(await get_cisco_3560cx_temperature())]
        if not all(math.isfinite(value) for value in devices):
            raise ValueError("Device readings contain a non-finite value")
        data_points.extend(
            {
                "timestamp": timestamp,
                "name": f"Sensor {index}",
                "category": "Hardware",
                "value": value,
                "unit": "C",
            }
            for index, value in enumerate(devices, start=3)
        )
        LOGGER.info("Collected %d device readings", len(devices))
    except Exception:
        LOGGER.exception("Device collection failed")

    return data_points


def retain_recent(data_points: list[DataPoint], now: datetime) -> list[DataPoint]:
    cutoff = now - RETENTION
    return [
        data_point
        for data_point in data_points
        if datetime.fromisoformat(data_point["timestamp"]) >= cutoff
    ]


def main() -> None:
    configure_logging()
    LOGGER.info("Starting temperature collection")

    path = Path(os.environ.get("LAB_DATA_PATH", "data.json"))
    bucket = os.environ["S3_BUCKET"]
    key = os.environ["S3_KEY"]

    if not bucket.strip() or not key.strip():
        raise ValueError("S3_BUCKET and S3_KEY must not be empty")

    historic_data_points = load_or_restore_history(path, bucket, key)

    current_data_points = asyncio.run(collect_sample())

    if not current_data_points:
        LOGGER.error("No readings collected; history will not be saved or uploaded")
        raise RuntimeError("All temperature collection failed or returned no readings")

    now = datetime.fromisoformat(current_data_points[0]["timestamp"])
    updated = retain_recent([*historic_data_points, *current_data_points], now)

    LOGGER.info("Retained %d data point(s) after expiry", len(updated))
    save_and_upload_history(path, bucket, key, updated)
    LOGGER.info("Temperature collection completed")


if __name__ == "__main__":
    main()
