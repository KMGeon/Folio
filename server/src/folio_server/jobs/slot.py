"""Which of the two blue-green copies of folio-server this process is, and whether it is the live one.

Both copies stay up after a deploy, and both carry the scheduled work. Only the
live one may do it. The deploy controller writes the live slot of each service to
the router's map file (FOLIO_ROUTER_MAP), one "<service> <slot>" line each:

    server blue
    web green

Reading that file is exact, where guessing from recent traffic was not.
"""

import logging
from pathlib import Path

from folio_server.config import Settings

logger = logging.getLogger(__name__)

SERVICE = "server"  # this service's key in the router map


def live_slot(path: str, service: str = SERVICE) -> str | None:
    """The slot named on the map's line for `service`; None when the file or the line cannot be read."""
    try:
        text = Path(path).read_text("utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == service:
            return parts[1]
    return None


def is_active(settings: Settings) -> bool:
    if not settings.folio_slot:
        return True  # not run as a blue-green pair (tests, a local run): the only copy
    live = live_slot(settings.folio_router_map)
    if live is None:
        # Deployed as a slot but blind: doing nothing is safer than two copies both working.
        logger.error("router_map_unreadable path=%s service=%s", settings.folio_router_map, SERVICE)
        return False
    return live == settings.folio_slot
