import ipaddress
from functools import lru_cache

from starlette.requests import Request

from app.core.config import get_settings


@lru_cache(maxsize=8)
def _parse_networks(raw: str) -> tuple[ipaddress._BaseNetwork, ...]:
    networks: list[ipaddress._BaseNetwork] = []
    for item in raw.split(","):
        value = item.strip()
        if not value:
            continue
        try:
            networks.append(ipaddress.ip_network(value, strict=False))
        except ValueError:
            continue
    return tuple(networks)


def _parse_ip(value: str | None) -> ipaddress._BaseAddress | None:
    if not value:
        return None
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def _is_trusted(
    address: ipaddress._BaseAddress, networks: tuple[ipaddress._BaseNetwork, ...]
) -> bool:
    return any(address in network for network in networks)


def client_ip(request: Request) -> str | None:
    peer = _parse_ip(request.client.host if request.client else None)
    if peer is None:
        return None

    networks = _parse_networks(get_settings().trusted_proxy_ips)
    if not networks or not _is_trusted(peer, networks):
        return str(peer)

    forwarded = request.headers.get("x-forwarded-for")
    if not forwarded:
        return str(peer)

    candidate = peer
    for raw in reversed([part.strip() for part in forwarded.split(",") if part.strip()]):
        parsed = _parse_ip(raw)
        if parsed is None:
            return str(peer)
        if not _is_trusted(parsed, networks):
            return str(parsed)
        candidate = parsed
    return str(candidate)


def user_agent(request: Request) -> str | None:
    value = request.headers.get("user-agent")
    if not value:
        return None
    return value[:255]


def rate_limit_key(request: Request) -> str:
    return client_ip(request) or "unknown"
