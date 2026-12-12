"""Mapbox reverse-geocoding gateway. The server-side key is used here only, never logged."""

import httpx

from cityfix.application.ports import Address, Events

_URL = "https://api.mapbox.com/geocoding/v5/mapbox.places/{lng},{lat}.json"


class MapboxGeocoder:
    def __init__(
        self,
        api_key: str | None,
        events: Events,
        client: httpx.Client | None = None,
    ) -> None:
        self._key = api_key
        self._events = events
        self._client = client or httpx.Client(timeout=3.0)

    def reverse(self, latitude: float, longitude: float) -> Address | None:
        if not self._key:
            return None
        try:
            response = self._client.get(
                _URL.format(lng=longitude, lat=latitude),
                params={"access_token": self._key, "limit": 1, "types": "address,poi,place"},
            )
            response.raise_for_status()
            features = response.json().get("features", [])
            self._events.emit("mapbox.call", ok=True)
            return Address(features[0]["place_name"]) if features else None
        except httpx.HTTPError, ValueError, KeyError:
            # Never include the exception text: httpx errors can carry the request URL.
            self._events.emit("mapbox.failed")
            return None


class NoGeocoder:
    def reverse(self, latitude: float, longitude: float) -> Address | None:
        return None
