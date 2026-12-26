from django.contrib import admin
from .models import Location, Office, Attendace

@admin.register(Location)
class LocationAdmin(admin.ModelAdmin):
    list_display = ['name', 'latitude', 'longitude']

@admin.register(Office)
class OfficeAdmin(admin.ModelAdmin):
    list_display = ['location', 'radius_km']

@admin.register(Attendace)
class AttendaceAdmin(admin.ModelAdmin):
    list_display = ['user', 'timestamp', 'latitude', 'longitude', 'method']