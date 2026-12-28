import json
import unittest
from io import BytesIO
from unittest.mock import patch

from lab_monitor.hue import get_hue_temperatures


class HueTemperatureTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(
            "os.environ",
            HUE_BRIDGE="bridge",
            HUE_API_KEY="test-key",
        )
        environment.start()
        self.addCleanup(environment.stop)
        connection = patch("lab_monitor.hue.HTTPSConnection")
        self.connection = connection.start().return_value
        self.addCleanup(connection.stop)

    def response(self, data, errors=None):
        response = BytesIO(json.dumps({"data": data, "errors": errors or []}).encode())
        response.status = 200
        self.connection.getresponse.return_value = response

    def test_only_valid_temperatures_are_returned(self):
        self.response(
            [
                {"temperature": {"temperature_valid": True, "temperature": 16.93}},
                {"temperature": {"temperature_valid": False, "temperature": 10}},
                {"temperature": {"temperature_valid": True, "temperature": 17}},
            ]
        )
        self.assertEqual(get_hue_temperatures(), [16.93, 17.0])
        self.connection.request.assert_called_once_with(
            "GET",
            "/clip/v2/resource/temperature",
            headers={"hue-application-key": "test-key"},
        )
        self.connection.close.assert_called_once()

    def test_http_error_is_not_silenced(self):
        self.connection.getresponse.return_value.status = 403
        with self.assertRaisesRegex(RuntimeError, "HTTP 403"):
            get_hue_temperatures()
        self.connection.close.assert_called_once()

    def test_api_errors_are_not_silenced(self):
        self.response([], errors=[{"description": "error"}])
        with self.assertRaisesRegex(RuntimeError, "Hue Bridge API errors"):
            get_hue_temperatures()
