"""The six cities and the distance between two points."""

from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_KM = 6371
DELIVERY_RADIUS_KM = 20
TRAVEL_MINUTES_PER_KM = 3

# The middle of each city: latitude, longitude. Used until a person gives an exact location.
CITY_POINTS = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}


def placeholder_address(city: str) -> str:
    """Test tokens have no person and no home, but every order needs an address."""
    return f"Test address, {city}"


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """The straight-line distance over the ground (the haversine formula)."""
    lat1, lng1, lat2, lng2 = (radians(degrees) for degrees in (lat1, lng1, lat2, lng2))
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(a))


def eta_minutes(prep_minutes: int, km: float) -> float:
    """Cooking time plus travel time. Not rounded: round it only to show it."""
    return prep_minutes + km * TRAVEL_MINUTES_PER_KM


def nearest_city(lat: float, lng: float) -> str | None:
    """The closest of our cities, or None when even that one is more than 20 km away."""
    city = min(CITY_POINTS, key=lambda name: distance_km(lat, lng, *CITY_POINTS[name]))
    is_near = distance_km(lat, lng, *CITY_POINTS[city]) <= DELIVERY_RADIUS_KM
    return city if is_near else None
