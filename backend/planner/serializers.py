from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

INTERVAL_CHOICES = (10, 25, 50)
MAX_DEPARTURE_AHEAD = timedelta(days=7)  # keeps the whole trip inside the forecast range
MAX_DEPARTURE_PAST = timedelta(hours=1)
MAX_LOAD_LBS = 120_000
MAX_FORECAST_RESPONSES = 12


def validate_forecasts(value):
    if len(value) > MAX_FORECAST_RESPONSES:
        raise serializers.ValidationError("Too many forecast responses.")
    return value


def forecasts_field():
    """Open-Meteo responses relayed by the browser: {request_url: response_json}."""
    return serializers.DictField(
        child=serializers.JSONField(), required=False, default=dict, validators=[validate_forecasts]
    )


class PlaceSerializer(serializers.Serializer):
    label = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")
    lat = serializers.FloatField(required=False, min_value=-90, max_value=90)
    lon = serializers.FloatField(required=False, min_value=-180, max_value=180)

    def validate(self, attrs):
        has_coords = "lat" in attrs and "lon" in attrs
        if not has_coords and not attrs.get("label", "").strip():
            raise serializers.ValidationError("Enter a place name or pick a suggestion.")
        return attrs


def validate_departure(value):
    now = timezone.now()
    if value < now - MAX_DEPARTURE_PAST:
        raise serializers.ValidationError("Departure can't be in the past.")
    if value > now + MAX_DEPARTURE_AHEAD:
        raise serializers.ValidationError("Departure must be within the next 7 days (forecast range).")
    return value


class PlanRequestSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = serializers.DateTimeField(validators=[validate_departure])
    load_lbs = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LBS)
    interval_miles = serializers.ChoiceField(choices=INTERVAL_CHOICES, default=25)
    forecasts = forecasts_field()


class HeatmapRequestSerializer(serializers.Serializer):
    points = serializers.ListField(
        child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2),
        min_length=1,
        max_length=600,
    )
    departure = serializers.DateTimeField(validators=[validate_departure])
    load_lbs = serializers.FloatField(min_value=0, max_value=MAX_LOAD_LBS)
    forecasts = forecasts_field()

    def validate_points(self, points):
        for lat, lon in points:
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise serializers.ValidationError("Point out of range.")
        return points
