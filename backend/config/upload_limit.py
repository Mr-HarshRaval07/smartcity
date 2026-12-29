from django.http import JsonResponse

# Three 5 MB photos, plus room for the rest of the form.
MAX_REQUEST_BYTES = 16 * 1024 * 1024


def upload_limit(get_response):
    """Refuse very large requests before any of the body is read."""

    def middleware(request):
        if int(request.META.get("CONTENT_LENGTH") or 0) > MAX_REQUEST_BYTES:
            return JsonResponse({"detail": "The upload is too large."}, status=413)
        return get_response(request)

    return middleware
