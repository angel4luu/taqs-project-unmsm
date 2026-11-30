"""drf-spectacular extensions."""

from drf_spectacular.extensions import OpenApiAuthenticationExtension


class BearerAuthScheme(OpenApiAuthenticationExtension):
    """Publishes the JWT authentication under the contract's name, `bearerAuth`."""

    target_class = "rest_framework_simplejwt.authentication.JWTAuthentication"
    name = "bearerAuth"
    priority = 1

    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
