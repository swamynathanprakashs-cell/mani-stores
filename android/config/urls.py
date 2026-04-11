from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_yasg.views import get_schema_view
from drf_yasg import openapi
from rest_framework.permissions import AllowAny

schema_view = get_schema_view(
    openapi.Info(
        title="ShopMart API",
        default_version='v1',
        description="Multi-vendor supermarket platform API",
    ),
    public=True,
    permission_classes=[AllowAny],
)

urlpatterns = [
    path('admin/',           admin.site.urls),
    path('api/auth/',        include('apps.users.urls')),
    path('api/vendors/',     include('apps.vendors.urls')),
    path('api/products/',    include('apps.products.urls')),
    path('api/orders/',      include('apps.orders.urls')),
    path('api/payments/',    include('apps.payments.urls')),
    path('api/notifications/',include('apps.notifications.urls')),
    # Swagger docs
    path('docs/',  schema_view.with_ui('swagger', cache_timeout=0), name='schema-swagger-ui'),
    path('redoc/', schema_view.with_ui('redoc',   cache_timeout=0), name='schema-redoc'),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
