import logging

from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


class ConflictError(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with the current state of the resource."
    default_code = "conflict"


def _first_message(detail):
    if isinstance(detail, dict):
        for key, value in detail.items():
            message = _first_message(value)
            return message if key in ("detail", "non_field_errors") else f"{key}: {message}"
    if isinstance(detail, list) and detail:
        return _first_message(detail[0])
    return str(detail)


def api_exception_handler(exc, context):
    """Return every error as ``{"error": {"status", "code", "message", "details"}}``.

    Unhandled ``DoesNotExist`` and ``IntegrityError`` are mapped to 404 and 409 so that
    no stack trace or database detail ever leaks to the client.
    """
    if isinstance(exc, ObjectDoesNotExist):
        exc = NotFound()
    elif isinstance(exc, IntegrityError):
        logger.warning("Integrity error in %s", context["view"].__class__.__name__)
        exc = ConflictError()

    response = exception_handler(exc, context)
    if response is None:
        return None

    detail = response.data
    codes = exc.get_codes() if isinstance(exc, APIException) else None
    response.data = {
        "error": {
            "status": response.status_code,
            "code": codes if isinstance(codes, str) else "invalid",
            "message": _first_message(detail),
            "details": detail,
        }
    }
    return response
