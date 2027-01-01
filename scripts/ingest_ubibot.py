import json
import os
import struct
import sys
from datetime import datetime, timezone
import pyodbc
import requests

SQL_COPT_SS_ACCESS_TOKEN = 1256
SQL_SERVER_SCOPE = "https://database.windows.net/.default"


def parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def parse_last_values(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            return {}
    return {}


def to_float(last_values: dict, field: str) -> float | None:
    item = last_values.get(field)
    if not isinstance(item, dict):
        return None
    val = item.get("value")
    if val in (None, ""):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def get_entra_token(tenant_id: str, client_id: str, client_secret: str) -> bytes:
    token_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
    resp = requests.post(
        token_url,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "scope": SQL_SERVER_SCOPE,
            "grant_type": "client_credentials",
        },
        timeout=30,
    )
    resp.raise_for_status()
    token_data = resp.json()
    access_token = token_data.get("access_token")
    if not access_token:
        raise RuntimeError(f"No se obtuvo access_token de Entra ID: {token_data}")

    token_bytes = access_token.encode("utf-16-le")
    return struct.pack(f"<I{len(token_bytes)}s", len(token_bytes), token_bytes)


def main() -> None:
    channel_id = os.environ["UBIBOT_CHANNEL_ID"]
    account_key = os.environ["UBIBOT_ACCOUNT_KEY"]
    sql_server = os.environ["SQL_SERVER"]
    sql_db = os.environ["SQL_DATABASE"]
    tenant_id = os.environ["AZURE_TENANT_ID"]
    client_id = os.environ["AZURE_CLIENT_ID"]
    client_secret = os.environ["AZURE_CLIENT_SECRET"]

    url = f"https://webapi.ubibot.com/channels/{channel_id}?account_key={account_key}"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    payload = resp.json()

    if not isinstance(payload, dict) or payload.get("result") != "success":
        raise RuntimeError(f"UbiBot API error: {payload}")

    channel = payload.get("channel")
    if not isinstance(channel, dict):
        raise RuntimeError("Respuesta sin objeto 'channel' válido.")

    last_values = parse_last_values(channel.get("last_values"))
    if not last_values:
        raise RuntimeError("No se pudo parsear 'last_values' o está vacío.")

    serial = channel.get("full_serial") or channel.get("serial") or "AE3N245GS1A"

    timestamps = []
    for f in ("field1", "field2", "field3", "field4", "field6"):
        item = last_values.get(f)
        if isinstance(item, dict) and item.get("created_at"):
            timestamps.append(parse_utc(item["created_at"]))
    timestamps = [t for t in timestamps if t is not None]
    if not timestamps:
        raise RuntimeError("No se encontraron timestamps válidos en last_values.")
    recorded_at_utc = max(timestamps)

    lat = channel.get("latitude")
    lon = channel.get("longitude")
    lat_val = float(lat) if lat not in (None, "") else None
    lon_val = float(lon) if lon not in (None, "") else None

    f4 = to_float(last_values, "field4")
    f5 = to_float(last_values, "field5")

    row = (
        int(channel_id),
        str(serial),
        recorded_at_utc,
        lon_val,
        lat_val,
        to_float(last_values, "field1"),
        to_float(last_values, "field2"),
        to_float(last_values, "field3"),
        int(f4) if f4 is not None else None,
        int(f5) if f5 is not None else None,
        to_float(last_values, "field6"),
        to_float(last_values, "field7"),
        to_float(last_values, "field8"),
        to_float(last_values, "field9"),
        to_float(last_values, "field10"),
        to_float(last_values, "field11"),
        to_float(last_values, "field12"),
        to_float(last_values, "field13"),
        to_float(last_values, "field14"),
        to_float(last_values, "field15"),
    )

    token_struct = get_entra_token(tenant_id, client_id, client_secret)

    conn_str = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={sql_server},1433;"
        f"DATABASE={sql_db};"
        "Encrypt=yes;TrustServerCertificate=no;Connection Timeout=60;"
    )

    merge_sql = """
    MERGE dbo.UbibotTelemetry AS target
    USING (SELECT ? AS ChannelId, ? AS RecordedAtUtc) AS src
        ON target.ChannelId = src.ChannelId AND target.RecordedAtUtc = src.RecordedAtUtc
    WHEN NOT MATCHED THEN
        INSERT (
            ChannelId, SerialNumber, RecordedAtUtc, Longitude, Latitude,
            TemperatureC, HumidityPct, VoltageV, WifiRssi, GsmRssi, LightLux,
            Rs485TempC, Rs485HumidityPct, Rs485SoilTempC, Rs485SoilHumidityPct,
            Rs485LightLux, ExternalTempDs18b20, Pt100TempC, WindSpeed, Co2Ppm
        )
        VALUES (
            ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?,
            ?, ?, ?, ?, ?
        );
    """

    params = (row[0], row[2]) + row
    with pyodbc.connect(conn_str, attrs_before={SQL_COPT_SS_ACCESS_TOKEN: token_struct}) as conn:
        with conn.cursor() as cur:
            cur.execute(merge_sql, params)
            conn.commit()

    print(f"OK: ChannelId={row[0]} RecordedAtUtc={row[2]} Temp={row[5]} Hum={row[6]}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
