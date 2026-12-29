"""Drive the running production app through a whole complaint, using only HTTP.

python smoke_test.py full       report, assign, repair and approve one complaint
python smoke_test.py redeploy   check that complaint and its photos are still there

SITE chooses another address, such as the live site. DEMO_PASSWORD must match that site.
"""

import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid

SITE = os.environ.get("SITE", "http://localhost:8000")
LIVE = SITE.startswith("https:")
TITLE = "Smoke test pothole"
PASSWORD = os.environ["DEMO_PASSWORD"]


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


opener = urllib.request.build_opener(NoRedirects)


def request(path, method="GET", data=None, headers=None, secure=True):
    headers = dict(headers or {})
    if secure:
        headers["X-Forwarded-Proto"] = "https"  # What the host's proxy adds.
    site = SITE if secure else SITE.replace("https:", "http:")
    call = urllib.request.Request(site + path, data=data, headers=headers, method=method)
    try:
        response = opener.open(call, timeout=30)
    except urllib.error.HTTPError as error:
        response = error
    return response.status, response.headers, response.read()


class Person:
    def __init__(self, email):
        self.cookies = {}
        self.call("/api/auth/me/")
        user = self.call("/api/auth/login/", {"email": email, "password": PASSWORD})
        assert user["user"]["email"] == email

    def call(self, path, fields=None, photo=None, expect=(200, 201)):
        headers = {"Cookie": "; ".join(f"{k}={v}" for k, v in self.cookies.items())}
        body = None
        if fields is not None:
            mark = uuid.uuid4().hex
            parts = [
                f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
                for k, v in fields.items()
            ]
            if photo:
                head = (
                    f'--{mark}\r\nContent-Disposition: form-data; name="photos"; filename="a.jpg"'
                )
                parts.append(
                    f"{head}\r\nContent-Type: image/jpeg\r\n\r\n".encode() + photo + b"\r\n"
                )
            body = b"".join(parts) + f"--{mark}--\r\n".encode()
            headers["Content-Type"] = f"multipart/form-data; boundary={mark}"
            headers["Origin"] = SITE.replace("http:", "https:")
            headers["X-CSRFToken"] = self.cookies["csrftoken"]
        status, reply, content = request(path, "POST" if body else "GET", body, headers)
        assert status in expect, (path, status, content[:300])
        for cookie in reply.get_all("Set-Cookie") or []:
            assert "secure" in cookie.lower(), cookie
            name, value = cookie.split(";")[0].split("=", 1)
            self.cookies[name] = value
        return json.loads(content) if "json" in reply.get("Content-Type", "") else content


def wait_until_ready():
    for _ in range(60):
        try:
            if request("/api/health/", secure=LIVE)[0] == 200:
                return
        except OSError:
            pass
        time.sleep(1)
    raise SystemExit("The app did not start.")


def check_pages():
    status, headers, _ = request("/", secure=False)
    assert (status, headers["Location"]) == (301, SITE.replace("http:", "https:") + "/")
    for path in ("/", "/login", "/complaints/1"):
        status, headers, page = request(path)
        assert status == 200 and b'id="root"' in page, path
        assert headers["Strict-Transport-Security"]
    script = re.search(rb'src="(/assets/[^"]+\.js)"', page)[1].decode()
    status, headers, _ = request(script)
    assert status == 200 and "javascript" in headers["Content-Type"]
    assert "default-src 'self'" in request("/")[1]["Content-Security-Policy"]
    assert request("/assets/removed-by-an-update.js")[0] == 404
    assert request("/api/unknown/")[0] == 404
    assert request("/api/complaints/")[0] == 403


def full():
    citizen, admin = Person("demo.citizen@example.com"), Person("demo.admin@example.com")
    sample = citizen.call("/api/complaints/")["results"][0]
    photo = citizen.call(f"/api/complaints/{sample['id']}/")["photos"][0]
    picture = citizen.call(f"/api/photos/{photo['id']}/")
    assert picture[:2] == b"\xff\xd8"

    category = citizen.call("/api/categories/")[0]
    place = {"latitude": "23.022500", "longitude": "72.571400"}
    fields = {"title": TITLE, "description": "Test", "sub_type": category["sub_types"][0]["id"]}
    item = citizen.call("/api/complaints/", {**fields, **place}, picture)["id"]
    address = f"/api/complaints/{item}/"
    admin.call(f"{address}start-review/", {"x": ""})
    details = admin.call(f"{address}verify/", {"priority": "HIGH"})
    assert details["admin"]["prediction"]["model_version"]
    # High priority never waits, so verifying also assigned it.
    assert details["status"] == "ASSIGNED"
    chosen = details["admin"]["officer"]["id"]
    officers = admin.call("/api/admin/officers/")
    officer = Person(next(one["email"] for one in officers if one["id"] == chosen))
    officer.call(f"{address}start-work/", {"x": ""})
    officer.call(f"{address}submit-proof/", {"note": "Done"}, picture)
    assert admin.call(f"{address}approve/", {"x": ""})["status"] == "RESOLVED"
    assert citizen.call(address)["admin"] is None
    citizen.call(f"{address}approve/", {"x": ""}, expect=(403,))


def redeploy():
    citizen = Person("demo.citizen@example.com")
    rows = citizen.call("/api/complaints/")["results"]
    item = next(row for row in rows if row["title"] == TITLE)
    photos = citizen.call(f"/api/complaints/{item['id']}/")["photos"]
    assert [photo["kind"] for photo in photos] == ["REPORT", "PROOF"]
    for photo in photos:
        assert citizen.call(f"/api/photos/{photo['id']}/")[:2] == b"\xff\xd8"


if __name__ == "__main__":
    wait_until_ready()
    check_pages()
    {"full": full, "redeploy": redeploy}[sys.argv[1]]()
    print(f"{sys.argv[1]}: passed")
