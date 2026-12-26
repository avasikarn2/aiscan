from django.contrib import admin
from .models import Office, Location, Attendance, Profile, Department, Company

admin.site.register(Office)
admin.site.register(Location)
admin.site.register(Attendance)
admin.site.register(Profile)
admin.site.register(Company)
admin.site.register(Department)