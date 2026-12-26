from django import forms
from django.contrib.auth import get_user_model
from django.forms import inlineformset_factory
from gpsscan.models import Profile
from django.utils import timezone
from .models import PatrolPoint, PatrolAssignment, PatrolAssignmentPoint
from django.contrib.auth.models import User
User = get_user_model()



class PatrolPointForm(forms.ModelForm):

    class Meta:
        model = PatrolPoint
        exclude = ['created_by', 'created_at', 'updated_at']

        widgets = {
            'code': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'point_type': forms.Select(attrs={
                'class': 'form-select',
            }),
            'address': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
            'province': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'district': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'latitude': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': 'any',
            }),
            'longitude': forms.NumberInput(attrs={
                'class': 'form-control',
                'step': 'any',
            }),
            'radius_meters': forms.NumberInput(attrs={
                'class': 'form-control',
            }),
            'contact_name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'contact_phone': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'note': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
            'is_active': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),
            'qr_is_active': forms.CheckboxInput(attrs={
                'class': 'form-check-input',
            }),
        }

class PatrolAssignmentForm(forms.ModelForm):

    class Meta:
        model = PatrolAssignment
        exclude = ['created_by', 'created_at', 'updated_at']

        widgets = {
            'assignment_code': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'title': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'assigned_date': forms.DateInput(
                format='%d/%m/%Y',
                attrs={'class': 'form-control'
            }),
            'team_name': forms.TextInput(attrs={
                'class': 'form-control',
            }),
            'assigned_users': forms.SelectMultiple(attrs={
                'class': 'form-select',
                'size': 7,
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 3,
            }),
            'status': forms.Select(attrs={
                'class': 'form-select',
            }),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields['assigned_users'].queryset = (
            User.objects.filter(
                profile__isnull=False
            )
            .select_related('profile')
            .order_by('profile__your_name')
            .distinct()
        )

        # แสดง user_code - your_name
        self.fields['assigned_users'].label_from_instance = (
            lambda user: (
                f"{user.profile.user_code or '-'} - "
                f"{user.profile.your_name or user.username} - "
                f"{user.profile.role or '-'} - "
            )
        )

        self.fields['assigned_users'].required = False

PatrolAssignmentPointFormSet = inlineformset_factory(
    PatrolAssignment,
    PatrolAssignmentPoint,
    fields=['point', 'sequence', 'note'],
    extra=3,
    can_delete=True,
    widgets={
        'point': forms.Select(attrs={'class': 'form-select'}),
        'sequence': forms.NumberInput(
            attrs={'class': 'form-control', 'min': 1}
        ),
        'note': forms.TextInput(
            attrs={'class': 'form-control'}
        ),
    }
)
