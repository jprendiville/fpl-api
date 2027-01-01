""" Module for Application urls """

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from fpl import health

urlpatterns = [
    path('health/live/', health.live),
    path('health/ready/', health.ready),
    path('admin/', admin.site.urls),

    # API schema & docs (nice to have)
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),

    path("api/v1/", include(("api.v1.urls", "api-v1"), namespace="v1")),
]
