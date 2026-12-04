"""API-key protection for endpoints that change state or cost real compute.

Protected: /upload, /predict, /fetch-city-imagery, /report/generate.
Read-only endpoints (dashboard, rankings, /outputs files) stay open.

- CANOPY_API_KEY set: every protected request must send the header
  ``X-API-Key: <key>``.
- CANOPY_API_KEY unset (local development): protected endpoints accept only
  requests from this machine (127.0.0.1 / ::1) and refuse everyone else.

Behind a reverse proxy on the same host every request appears to come from
127.0.0.1, so any deployment must set CANOPY_API_KEY.
"""

from __future__ import annotations

import hmac
import ipaddress

from fastapi import Header, HTTPException, Request, status

from backend import settings

API_KEY_HEADER = "X-API-Key"


def _is_loopback(host: str | None) -> bool:
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias=API_KEY_HEADER),
) -> None:
    expected = settings.API_KEY
    if expected:
        # Constant-time comparison so the key cannot be guessed by timing.
        if x_api_key is None or not hmac.compare_digest(x_api_key.encode(), expected.encode()):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Missing or invalid {API_KEY_HEADER} header.",
                headers={"WWW-Authenticate": API_KEY_HEADER},
            )
        return

    client_host = request.client.host if request.client else None
    if not _is_loopback(client_host):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint is limited to localhost. Set CANOPY_API_KEY on the server "
                   f"and send it in the {API_KEY_HEADER} header to allow remote use.",
        )
