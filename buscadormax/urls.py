from django.urls import path
from django.contrib.auth.views import LogoutView
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from core.api import api
from core.views import panel, PrivateLogin, openapi, docs

urlpatterns = [path("", panel), path("login/", PrivateLogin.as_view()), path("logout/", LogoutView.as_view()),
               path("api/v1/", api.urls), path("openapi.json", openapi), path("docs/", docs)]
# Development server only. Production static files are served by the dedicated gateway.
