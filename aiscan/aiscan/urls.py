from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.shortcuts import render  # ✅ Add this line

urlpatterns = [

    path('admin/', admin.site.urls),
    path('', include('gpsscan.urls')),  
    path('', include('staffapp.urls')),
    path('', include('directorapp.urls')),
    path('', include('qrscan.urls')),
       
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
