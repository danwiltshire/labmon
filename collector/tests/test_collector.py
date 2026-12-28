import asyncio
import io
import json
import logging
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from botocore.exceptions import ClientError

from lab_monitor.collector import (
    collect_sample,
    load_history,
    load_or_restore_history,
    main,
    retain_recent,
    save_and_upload_history,
    write_history,
)


def data_point(
    timestamp: datetime | None = None,
    *,
    name: str = "Sensor 1",
    category: str = "Environment",
    value: float = 17.0,
) -> dict:
    return {
        "timestamp": (timestamp or datetime.now(UTC)).isoformat(),
        "name": name,
        "category": category,
        "value": value,
        "unit": "C",
    }


class CollectorTests(unittest.TestCase):
    def _run_collector(self, path: Path, bucket: str = "bucket", key: str = "data.json"):
        with patch.dict(
            "os.environ",
            {
                "LAB_DATA_PATH": str(path),
                "S3_BUCKET": bucket,
                "S3_KEY": key,
            },
        ):
            main()

    def test_write_and_load_flat_data_points(self):
        point = data_point()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            write_history(path, [point])

            self.assertEqual(load_history(path), [point])
            self.assertIsInstance(json.loads(path.read_text()), list)
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)

    def test_history_rejects_old_wrapped_format(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps({"version": 1, "samples": []}), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "flat JSON array"):
                load_history(path)

    def test_history_rejects_invalid_data_point(self):
        point = data_point()
        point["extra"] = "not allowed"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps([point]), encoding="utf-8")

            with self.assertRaisesRegex(ValueError, "Invalid temperature data point"):
                load_history(path)

    def test_retains_one_week_of_data_points(self):
        now = datetime(2026, 12, 18, tzinfo=UTC)
        points = [
            data_point(now - timedelta(days=7, seconds=1)),
            data_point(now - timedelta(days=7)),
            data_point(now),
        ]

        self.assertEqual(retain_recent(points, now), points[1:])

    def test_load_prefers_existing_local_history(self):
        point = data_point()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            write_history(path, [point])

            with patch("lab_monitor.collector.boto3.client") as client:
                self.assertEqual(load_or_restore_history(path, "bucket", "data.json"), [point])

            client.assert_not_called()

    def test_load_restores_flat_remote_history_and_closes_body(self):
        point = data_point()
        body = io.BytesIO(json.dumps([point]).encode())
        client = Mock()
        client.get_object.return_value = {"Body": body}

        with tempfile.TemporaryDirectory() as directory, patch(
            "lab_monitor.collector.boto3.client", return_value=client
        ):
            path = Path(directory) / "data.json"
            self.assertEqual(load_or_restore_history(path, "bucket", "data.json"), [point])

        client.get_object.assert_called_once_with(Bucket="bucket", Key="data.json")
        self.assertTrue(body.closed)

    def test_missing_s3_key_starts_empty_history(self):
        client = Mock()
        client.get_object.side_effect = ClientError(
            {"Error": {"Code": "NoSuchKey", "Message": "missing"}}, "GetObject"
        )

        with tempfile.TemporaryDirectory() as directory, patch(
            "lab_monitor.collector.boto3.client", return_value=client
        ):
            self.assertEqual(
                load_or_restore_history(Path(directory) / "data.json", "bucket", "data.json"),
                [],
            )

    def test_upload_sends_flat_json_with_cache_headers(self):
        point = data_point()
        uploaded = {}
        client = Mock()

        def put_object(**kwargs):
            uploaded.update(kwargs)
            uploaded["Body"] = json.load(kwargs["Body"])

        client.put_object.side_effect = put_object
        with tempfile.TemporaryDirectory() as directory, patch(
            "lab_monitor.collector.boto3.client", return_value=client
        ):
            save_and_upload_history(
                Path(directory) / "data.json", "bucket", "data.json", [point]
            )

        self.assertEqual(uploaded["Body"], [point])
        self.assertEqual(uploaded["ContentType"], "application/json")
        self.assertEqual(uploaded["CacheControl"], "public, max-age=0, s-maxage=60")

    def test_upload_failure_preserves_local_history(self):
        point = data_point()
        client = Mock()
        client.put_object.side_effect = RuntimeError("upload failed")

        with tempfile.TemporaryDirectory() as directory, patch(
            "lab_monitor.collector.boto3.client", return_value=client
        ):
            path = Path(directory) / "data.json"
            with self.assertRaisesRegex(RuntimeError, "upload failed"):
                save_and_upload_history(path, "bucket", "data.json", [point])
            self.assertEqual(load_history(path), [point])

    def test_collection_builds_flat_named_readings(self):
        with (
            patch(
                "lab_monitor.collector.get_hue_temperatures",
                return_value=[17.5, 18.5],
            ),
            patch(
                "lab_monitor.collector.get_cisco_3560cx_temperature",
                new_callable=AsyncMock,
                return_value=45,
            ),
        ):
            points = asyncio.run(collect_sample())

        self.assertEqual([point["name"] for point in points], ["Sensor 1", "Sensor 2", "Sensor 3"])
        self.assertEqual(
            [point["category"] for point in points],
            ["Environment", "Environment", "Hardware"],
        )
        self.assertTrue(all(point["unit"] == "C" for point in points))
        self.assertEqual(len({point["timestamp"] for point in points}), 1)

    def test_one_failed_source_does_not_hide_other_readings(self):
        with (
            patch(
                "lab_monitor.collector.get_hue_temperatures",
                side_effect=RuntimeError("failed"),
            ),
            patch(
                "lab_monitor.collector.get_cisco_3560cx_temperature",
                new_callable=AsyncMock,
                return_value=45,
            ),
            self.assertLogs("lab_monitor.collector", level="ERROR"),
        ):
            points = asyncio.run(collect_sample())

        self.assertEqual(len(points), 1)
        self.assertEqual(points[0]["category"], "Hardware")

    def test_main_collects_once_and_uploads_rolling_flat_history(self):
        old = data_point(datetime.now(UTC) - timedelta(days=8))
        current = data_point(datetime.now(UTC), value=18.0)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            write_history(path, [old])
            uploaded = {}
            client = Mock()
            client.put_object.side_effect = (
                lambda **kwargs: uploaded.update(Body=json.load(kwargs["Body"]))
            )

            with (
                patch(
                    "lab_monitor.collector.collect_sample",
                    new_callable=AsyncMock,
                    return_value=[current],
                ) as collect,
                patch("lab_monitor.collector.boto3.client", return_value=client),
            ):
                self._run_collector(path)

            collect.assert_awaited_once()
            self.assertEqual(load_history(path), [current])
            self.assertEqual(uploaded["Body"], [current])

    def test_main_does_not_upload_when_all_sources_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            client = Mock()
            with (
                patch(
                    "lab_monitor.collector.load_or_restore_history",
                    return_value=[],
                ),
                patch(
                    "lab_monitor.collector.collect_sample",
                    new_callable=AsyncMock,
                    return_value=[],
                ),
                patch("lab_monitor.collector.boto3.client", return_value=client),
                self.assertRaisesRegex(RuntimeError, "All temperature collection failed"),
            ):
                self._run_collector(path)

            client.put_object.assert_not_called()
            self.assertFalse(path.exists())

    def test_main_configures_json_logging(self):
        output = io.StringIO()
        with (
            patch.object(logging.root, "handlers", []),
            patch.object(logging.root, "level", logging.WARNING),
            patch("sys.stderr", output),
            patch("lab_monitor.collector.load_or_restore_history", return_value=[]),
            patch(
                "lab_monitor.collector.collect_sample",
                new_callable=AsyncMock,
                return_value=[data_point()],
            ),
            patch("lab_monitor.collector.save_and_upload_history"),
            patch.dict(
                "os.environ",
                {"S3_BUCKET": "bucket", "S3_KEY": "data.json"},
            ),
        ):
            main()

        records = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertTrue(all({"time", "lvl", "msg"} <= set(record) for record in records))
        self.assertTrue(
            all(
                datetime.fromisoformat(record["time"]).utcoffset() == timedelta(0)
                for record in records
            )
        )


if __name__ == "__main__":
    unittest.main()
