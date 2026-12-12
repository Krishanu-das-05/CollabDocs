"""Strict parsing of list-endpoint query parameters.

Invalid values raise a DRF ``ValidationError`` (HTTP 400) instead of silently
being ignored or surfacing as a database error.
"""

import uuid
from datetime import datetime, time
from datetime import timezone as dt_timezone

from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.exceptions import ValidationError

_TRUE = {"1", "true", "yes"}
_FALSE = {"0", "false", "no"}


class QueryParams:
    def __init__(self, params):
        self._params = params

    def _raw(self, name):
        value = self._params.get(name)
        return value.strip() if value is not None and value.strip() else None

    def text(self, name, max_length=255):
        value = self._raw(name)
        if value is not None and len(value) > max_length:
            raise ValidationError({name: f"Must be at most {max_length} characters."})
        return value

    def uuid_value(self, name):
        value = self._raw(name)
        if value is None:
            return None
        try:
            return uuid.UUID(value)
        except ValueError as exc:
            raise ValidationError({name: "Must be a valid UUID."}) from exc

    def uuid_list(self, name):
        value = self._raw(name)
        if value is None:
            return None
        try:
            return [uuid.UUID(item.strip()) for item in value.split(",") if item.strip()]
        except ValueError as exc:
            raise ValidationError({name: "Must be a comma-separated list of UUIDs."}) from exc

    def non_negative_int(self, name, maximum=1_000_000):
        value = self._raw(name)
        if value is None:
            return None
        if not (value.isascii() and value.isdigit()) or int(value) > maximum:
            raise ValidationError({name: f"Must be an integer between 0 and {maximum}."})
        return int(value)

    def boolean(self, name):
        value = self._raw(name)
        if value is None:
            return None
        if value.lower() in _TRUE:
            return True
        if value.lower() in _FALSE:
            return False
        raise ValidationError({name: "Must be true or false."})

    def choice_list(self, name, choices):
        value = self._raw(name)
        if value is None:
            return None
        items = [item.strip().lower() for item in value.split(",") if item.strip()]
        invalid = sorted(set(items) - set(choices))
        if invalid:
            raise ValidationError({name: f"Invalid value(s): {', '.join(invalid)}. Allowed: {', '.join(choices)}."})
        return items

    def timestamp(self, name):
        value = self._raw(name)
        if value is None:
            return None
        try:
            parsed = parse_datetime(value)
            if parsed is None:
                day = parse_date(value)
                parsed = datetime.combine(day, time.min) if day else None
        except ValueError:
            parsed = None
        if parsed is None:
            raise ValidationError({name: "Must be an ISO-8601 date or datetime."})
        return parsed if timezone.is_aware(parsed) else timezone.make_aware(parsed, dt_timezone.utc)
