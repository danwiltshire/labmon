import asyncio
import io
import json
import logging
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock, patch

from botocore.exceptions import ClientError

from lab_monitor.collector import (
    collect_sample,
    load_or_restore_history,
    main,
    parse_history,
    retain_recent,
    save_and_upload_history,
    serialize_history,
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
    def _run_collector(self, bucket: str = "bucket", key: str = "data.json"):
        with patch.dict(
            "os.environ",
            {
                "S3_BUCKET": bucket,
                "S3_KEY": key,
            },
        ):
            main()

    def test_serialize_flat_data_points(self):
        point = data_point()
        payload = serialize_history([point])

        self.assertIsInstance(json.loads(payload), list)
        self.assertTrue(payload.endswith(b"\n"))
        self.assertEqual(parse_history(json.loads(payload)), [point])

    def test_history_rejects_old_wrapped_format(self):
        with self.assertRaisesRegex(ValueError, "flat JSON array"):
            parse_history({"version": 1, "samples": []})

    def test_history_rejects_invalid_data_point(self):
        point = data_point()
        point["extra"] = "not allowed"

        with self.assertRaisesRegex(ValueError, "Invalid temperature data point"):
            parse_history([point])

    def test_retains_one_week_of_data_points(self):
        now = datetime(2026, 12, 18, tzinfo=UTC)
        points = [
            data_point(now - timedelta(days=7, seconds=1)),
            data_point(now - timedelta(days=7)),
            data_point(now),
        ]

        self.assertEqual(retain_recent(points, now), points[1:])

    def test_load_restores_flat_remote_history_and_closes_body(self):
        point = data_point()
        body = io.BytesIO(json.dumps([point]).encode())
        client = Mock()
        client.get_object.return_value = {"Body": body}

        with patch(
            "lab_monitor.collector.boto3.client", return_value=client
        ):
            self.assertEqual(load_or_restore_history("bucket", "data.json"), [point])

        client.get_object.assert_called_once_with(Bucket="bucket", Key="data.json")
        self.assertTrue(body.closed)

    def test_missing_s3_key_starts_empty_history(self):
        client = Mock()
        client.get_object.side_effect = ClientError(
            {"Error": {"Code": "NoSuchKey", "Message": "missing"}}, "GetObject"
        )

        with patch(
            "lab_monitor.collector.boto3.client", return_value=client
        ):
            self.assertEqual(
                load_or_restore_history("bucket", "data.json"),
                [],
            )

    def test_upload_sends_flat_json_with_cache_headers(self):
        point = data_point()
        uploaded = {}
        client = Mock()

        def put_object(**kwargs):
            uploaded.update(kwargs)
            uploaded["Body"] = json.loads(kwargs["Body"])

        client.put_object.side_effect = put_object
        with patch("lab_monitor.collector.boto3.client", return_value=client):
            save_and_upload_history("bucket", "data.json", [point])

        self.assertEqual(uploaded["Body"], [point])
        self.assertEqual(uploaded["ContentType"], "application/json")
        self.assertEqual(uploaded["CacheControl"], "public, max-age=0, s-maxage=60")

    def test_upload_failure_is_propagated(self):
        point = data_point()
        client = Mock()
        client.put_object.side_effect = RuntimeError("upload failed")

        with patch("lab_monitor.collector.boto3.client", return_value=client):
            with self.assertRaisesRegex(RuntimeError, "upload failed"):
                save_and_upload_history("bucket", "data.json", [point])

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

        uploaded = {}
        client = Mock()
        client.get_object.return_value = {
            "Body": io.BytesIO(json.dumps([old]).encode())
        }
        client.put_object.side_effect = (
            lambda **kwargs: uploaded.update(Body=json.loads(kwargs["Body"]))
        )

        with (
            patch(
                "lab_monitor.collector.collect_sample",
                new_callable=AsyncMock,
                return_value=[current],
            ) as collect,
            patch("lab_monitor.collector.boto3.client", return_value=client),
        ):
            self._run_collector()

        collect.assert_awaited_once()
        self.assertEqual(uploaded["Body"], [current])

    def test_main_does_not_upload_when_all_sources_fail(self):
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
            self._run_collector()

        client.put_object.assert_not_called()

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
