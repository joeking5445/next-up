"""Look up Watchmode's id for each streaming service.

    python -m next_up.services

Checks each service in MY_SERVICES against Watchmode's list, then shows
every subscription service in your region with its id. Costs one
Watchmode request.
"""

import os
import sys
import urllib.error

from next_up.config import MY_SERVICES, REGION
from next_up.watchmode import WatchmodeClient


def subscription_services(payload, region):
    """Paid subscription services in the region, as {id: name}."""
    items = payload if isinstance(payload, list) else payload.get("sources", [])
    found = {}
    for item in items:
        regions = item.get("regions") or [region]
        if item.get("type") == "sub" and region in regions:
            found[item["id"]] = item.get("name")
    return found


def check_services(my_services, available):
    """For each of your services: (your name, id, Watchmode's name or None)."""
    return [(name, service_id, available.get(service_id)) for name, service_id in my_services.items()]


def main():
    api_key = os.environ.get("WATCHMODE_API_KEY")
    if not api_key:
        print("Set WATCHMODE_API_KEY first.")
        return 1
    try:
        available = subscription_services(WatchmodeClient(api_key).sources(REGION), REGION)
    except urllib.error.HTTPError as error:
        print(f"Watchmode returned an error ({error.code}). If it's 401, check the key.")
        return 1

    print("Your services")
    for name, service_id, watchmode_name in check_services(MY_SERVICES, available):
        status = f"OK, Watchmode calls it '{watchmode_name}'" if watchmode_name else "NOT FOUND, check the id below"
        print(f"  {name} ({service_id}): {status}")

    print(f"\nAll subscription services in {REGION}")
    for service_id, name in sorted(available.items(), key=lambda pair: pair[1].lower()):
        print(f"  {service_id:>5}  {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
