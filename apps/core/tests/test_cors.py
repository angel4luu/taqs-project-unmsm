"""Cross-origin access is limited to the frontend's origins (FR-029, R14)."""

import pytest

LOCAL = "http://localhost:3000"
PREVIEW = "https://posgrado-fisi-crm-git-main-equipo.vercel.app"
PREVIEW_REGEX = r"^https://posgrado-fisi-crm(-[a-z0-9-]+)?\.vercel\.app$"
URL = "/api/v1/registrations/"
ALLOW_ORIGIN = "Access-Control-Allow-Origin"


@pytest.fixture(autouse=True)
def origins(settings):
    """The values that `CORS_ALLOWED_ORIGINS(_REGEXES)` take from the environment."""
    settings.CORS_ALLOWED_ORIGINS = [LOCAL]
    settings.CORS_ALLOWED_ORIGIN_REGEXES = [PREVIEW_REGEX]


def preflight(client, origin, url=URL, method="POST"):
    return client.options(
        url,
        HTTP_ORIGIN=origin,
        HTTP_ACCESS_CONTROL_REQUEST_METHOD=method,
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization, content-type",
    )


def listed(response, header):
    return {value.strip().lower() for value in response[header].split(",")}


@pytest.mark.parametrize("origin", [LOCAL, PREVIEW])
def test_preflight_from_an_allowed_origin(client, origin):
    response = preflight(client, origin)

    assert response.status_code == 200
    assert response[ALLOW_ORIGIN] == origin
    assert listed(response, "Access-Control-Allow-Methods") == {"get", "post", "patch", "options"}
    assert {"authorization", "content-type"} <= listed(response, "Access-Control-Allow-Headers")


@pytest.mark.parametrize(
    "origin",
    [
        "https://evil.example",
        "https://posgrado-fisi-crm.vercel.app.evil.example",
        "http://localhost:3001",
    ],
)
def test_other_origins_get_no_cors_headers(client, origin):
    for response in (preflight(client, origin), client.post(URL, HTTP_ORIGIN=origin)):
        assert not [name for name, _ in response.items() if name.lower().startswith("access-")]


@pytest.mark.django_db
def test_credentials_are_never_allowed(client):
    responses = (preflight(client, LOCAL), client.get("/api/schema/", HTTP_ORIGIN=LOCAL))

    for response in responses:
        assert response[ALLOW_ORIGIN] == LOCAL
        assert "Access-Control-Allow-Credentials" not in response


def test_an_oversized_request_still_carries_the_cors_headers(client):
    """Otherwise the browser hides the error message from the portal."""
    response = client.post(
        URL, data="x" * 10241, content_type="application/json", HTTP_ORIGIN=LOCAL
    )

    assert response.status_code == 400
    assert response[ALLOW_ORIGIN] == LOCAL


@pytest.mark.parametrize("url", ["/health/live", "/gestion/login/"])
def test_paths_outside_the_api_get_no_cors_headers(client, url):
    assert ALLOW_ORIGIN not in preflight(client, LOCAL, url=url, method="GET")
    assert ALLOW_ORIGIN not in client.get(url, HTTP_ORIGIN=LOCAL)
