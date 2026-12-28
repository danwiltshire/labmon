import json
import os
import ssl
from http.client import HTTPSConnection


def get_hue_temperatures() -> list[float]:
    """Return valid Hue Bridge temperature readings in Celsius."""
    host = os.environ["HUE_BRIDGE"]
    api_key = os.environ["HUE_API_KEY"]
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    connection = HTTPSConnection(host, timeout=5, context=context)
    try:
        connection.request(
            "GET",
            "/clip/v2/resource/temperature",
            headers={"hue-application-key": api_key},
        )
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Hue Bridge returned HTTP {response.status}")
        payload = json.load(response)
    finally:
        connection.close()

    if payload["errors"]:
        raise RuntimeError(f"Hue Bridge API errors: {payload['errors']}")

    temperatures = []
    for sensor in payload["data"]:
        reading = sensor["temperature"]
        if reading["temperature_valid"] is True:
            value = reading["temperature"]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError("Hue Bridge returned a non-numeric temperature")
            temperatures.append(float(value))
    return temperatures
