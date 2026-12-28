import os

from pysnmp.hlapi.v3arch.asyncio import (
    USM_AUTH_HMAC192_SHA256,
    USM_PRIV_CFB256_AES,
    ContextData,
    NoSuchInstance,
    NoSuchObject,
    ObjectIdentity,
    ObjectType,
    SnmpEngine,
    UdpTransportTarget,
    UsmUserData,
    get_cmd,
)


async def get_cisco_3560cx_temperature() -> int:
    """Return the Celsius temperature of Cisco 3560-CX sensor 1004."""
    host = os.environ["CISCO_HOST"]
    username = os.environ["CISCO_SNMP_USER"]
    password = os.environ["CISCO_SNMP_AUTH_KEY"]
    privacy_password = os.environ["CISCO_SNMP_PRIV_KEY"]
    entry = "1.3.6.1.4.1.9.9.13.1.3.1"
    engine = SnmpEngine()

    try:
        target = await UdpTransportTarget.create((host, 161), timeout=2, retries=1)

        user = UsmUserData(
            username,
            password,
            privacy_password,
            authProtocol=USM_AUTH_HMAC192_SHA256,
            privProtocol=USM_PRIV_CFB256_AES,
        )

        error, status, _, bindings = await get_cmd(
            engine,
            user,
            target,
            ContextData(),
            ObjectType(ObjectIdentity(f"{entry}.7.1004")),
            ObjectType(ObjectIdentity(f"{entry}.6.1004")),
            lookupMib=False,
        )

        if error or status:
            raise RuntimeError(f"SNMP sensor 1004 failed: {error or status}")

        if len(bindings) != 2:
            raise RuntimeError("SNMP sensor 1004 returned incomplete data")

        (_, temperature), (_, sensor_status) = bindings

        if isinstance(temperature, (NoSuchObject, NoSuchInstance)) or isinstance(
            sensor_status, (NoSuchObject, NoSuchInstance)
        ):
            raise RuntimeError("SNMP sensor 1004 is missing its temperature or state")

        sensor_status = int(sensor_status)

        if sensor_status not in (1, 2, 3, 4):
            raise RuntimeError(
                f"SNMP sensor 1004 is unavailable (state {sensor_status})"
            )

        return int(temperature)
    finally:
        engine.close_dispatcher()
