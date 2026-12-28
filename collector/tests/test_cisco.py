import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from pyasn1.type.univ import OctetString
from pysnmp.hlapi.v3arch.asyncio import (
    USM_AUTH_HMAC192_SHA256,
    USM_PRIV_CFB256_AES,
    NoSuchInstance,
)
from pysnmp.proto.secmod.eso.priv.aes256 import Aes256

from lab_monitor.cisco import get_cisco_3560cx_temperature


class CiscoTemperatureTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        environment = patch.dict(
            "os.environ",
            CISCO_HOST="switch",
            CISCO_SNMP_USER="user",
            CISCO_SNMP_AUTH_KEY="password",
            CISCO_SNMP_PRIV_KEY="privacy-password", # checkov:skip=CKV_SECRET_6
        )
        environment.start()
        self.addCleanup(environment.stop)
        engine = patch("lab_monitor.cisco.SnmpEngine", return_value=MagicMock())
        self.engine = engine.start().return_value
        self.addCleanup(engine.stop)
        target = patch(
            "lab_monitor.cisco.UdpTransportTarget.create", new_callable=AsyncMock
        )
        target.start()
        self.addCleanup(target.stop)
        request = patch("lab_monitor.cisco.get_cmd", new_callable=AsyncMock)
        self.request = request.start()
        self.addCleanup(request.stop)

    def test_aes256_encryption_available(self):
        aes = Aes256()
        key = OctetString(bytes(range(32)))
        ciphertext, salt = aes.encrypt_data(key, (1, 2, None), b"sensor data")
        self.assertNotEqual(ciphertext.asOctets(), b"sensor data")
        self.assertEqual(aes.decrypt_data(key, (1, 2, salt), ciphertext), b"sensor data")

    async def test_reads_temperature_with_auth_priv(self):
        self.request.return_value = (None, 0, 0, [(None, 44), (None, 3)])
        self.assertEqual(await get_cisco_3560cx_temperature(), 44)
        user = self.request.call_args.args[1]
        self.assertEqual(user.security_level, "authPriv")
        self.assertEqual(user.authentication_protocol, USM_AUTH_HMAC192_SHA256)
        self.assertEqual(user.privacy_protocol, USM_PRIV_CFB256_AES)
        self.assertEqual(user.privacy_key, "privacy-password")
        self.engine.close_dispatcher.assert_called_once()

    async def test_unavailable_sensor_fails(self):
        self.request.return_value = (None, 0, 0, [(None, 44), (None, 6)])
        with self.assertRaisesRegex(RuntimeError, "sensor 1004 is unavailable"):
            await get_cisco_3560cx_temperature()

    async def test_missing_sensor_fails(self):
        self.request.return_value = (
            None,
            0,
            0,
            [(None, NoSuchInstance()), (None, 1)],
        )
        with self.assertRaisesRegex(RuntimeError, "missing its temperature or state"):
            await get_cisco_3560cx_temperature()

    async def test_request_error_fails(self):
        self.request.return_value = ("timeout", 0, 0, [])
        with self.assertRaisesRegex(RuntimeError, "timeout"):
            await get_cisco_3560cx_temperature()
