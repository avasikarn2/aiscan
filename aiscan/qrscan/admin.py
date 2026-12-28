
from django.contrib import admin
from .models import OfficeQRCode
from django.contrib import admin
from .models import (
    PatrolPoint,
    PatrolAssignment,
    PatrolAssignmentPoint,
)
from .models import PatrolRecord

@admin.register(PatrolRecord)
class PatrolRecordAdmin(admin.ModelAdmin):

    list_display = (
        'officer',
        'get_point',
        'get_assignment',
        'scanned_at',
        'distance_meters',
        'gps_accuracy',
    )

    list_filter = (
        'scanned_at',
        'assignment_point__assignment__assigned_date',
    )

    search_fields = (
        'officer__username',
        'assignment_point__point__code',
        'assignment_point__point__name',
        'assignment_point__assignment__assignment_code',
    )

    readonly_fields = (
        'assignment_point',
        'officer',
        'scanned_at',
        'latitude',
        'longitude',
        'distance_meters',
        'gps_accuracy',
    )

    def get_point(self, obj):
        return obj.assignment_point.point.name

    get_point.short_description = 'Patrol Point'

    def get_assignment(self, obj):
        return obj.assignment_point.assignment.assignment_code

    get_assignment.short_description = 'Assignment'
    
@admin.register(OfficeQRCode)
class OfficeQRCodeAdmin(admin.ModelAdmin):

    list_display = (
        'office',
        'action',
        'token',
        'is_active',
        'created_at',
    )

    list_filter = ('action', 'is_active')
    search_fields = ('office__name',)
    readonly_fields = ('token', 'created_at')

@admin.register(PatrolPoint)
class PatrolPointAdmin(admin.ModelAdmin):

    list_display = (
        'code',
        'name',
        'point_type',
        'province',
        'district',
        'latitude',
        'longitude',
        'radius_meters',
        'is_active',
        'qr_is_active',
    )

    list_filter = (
        'point_type',
        'province',
        'is_active',
        'qr_is_active',
    )

    search_fields = (
        'code',
        'name',
        'address',
        'province',
        'district',
    )

    list_editable = (
        'is_active',
        'qr_is_active',
        'radius_meters',
    )

    readonly_fields = (
        'created_at',
        'updated_at',
        'qr_token',
    )

    fieldsets = (
        ('Point Information', {
            'fields': (
                'code',
                'name',
                'point_type',
                'is_active',
            )
        }),
        ('Location', {
            'fields': (
                'address',
                'province',
                'district',
                'latitude',
                'longitude',
                'radius_meters',
            )
        }),
        ('Contact Information', {
            'fields': (
                'contact_name',
                'contact_phone',
            )
        }),
        ('Additional Information', {
            'fields': (
                'note',
                'created_by',
                'created_at',
                'updated_at',
            )
        }),
        ('QR Code', {
            'fields': (
                'qr_token',
                'qr_is_active',
            )
        }),
    )

    def save_model(self, request, obj, form, change):
        if not obj.pk and not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)


class PatrolAssignmentPointInline(admin.TabularInline):

    model = PatrolAssignmentPoint
    extra = 1
    autocomplete_fields = ['point']
    fields = ('point', 'sequence', 'note')
    ordering = ('sequence',)


@admin.register(PatrolAssignment)
class PatrolAssignmentAdmin(admin.ModelAdmin):

    list_display = (
        'assignment_code',
        'title',
        'assigned_date',
        'team_name',
        'status',
        'get_officers',
        'get_total_points',
    )

    list_filter = (
        'status',
        'assigned_date',
        'team_name',
    )

    search_fields = (
        'assignment_code',
        'title',
        'team_name',
        'assigned_users__username',
    )

    filter_horizontal = ('assigned_users',)

    readonly_fields = (
        'created_at',
        'updated_at',
    )

    inlines = [PatrolAssignmentPointInline]

    fieldsets = (
        ('Assignment Information', {
            'fields': (
                'assignment_code',
                'title',
                'assigned_date',
                'status',
            )
        }),
        ('Officers / Team', {
            'fields': (
                'assigned_users',
                'team_name',
            )
        }),
        ('Details', {
            'fields': (
                'description',
                'created_by',
                'created_at',
                'updated_at',
            )
        }),
    )

    def get_officers(self, obj):
        return ', '.join(
            user.get_username()
            for user in obj.assigned_users.all()
        ) or '-'

    get_officers.short_description = 'Assigned Officers'

    def get_total_points(self, obj):
        return obj.total_points

    get_total_points.short_description = 'Total Points'

    def save_model(self, request, obj, form, change):
        if not obj.pk and not obj.created_by_id:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)

