from django.conf import settings
from django.http import HttpResponse
from django.views import View


class FrontendView(View):
    """Send the React page for any address that is not the API. React shows the right screen."""

    http_method_names = ["get", "head", "options"]

    def get(self, request, path=""):
        page = (settings.FRONTEND_BUILD / "index.html").read_text(encoding="utf-8")
        response = HttpResponse(page)
        # The page names the current script files, so browsers must always check for a new one.
        response["Cache-Control"] = "no-cache"
        return response
