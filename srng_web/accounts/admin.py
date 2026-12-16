from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User

@admin.register(User)
class CustomerUserAdmin(UserAdmin):
    model = User

    ordering = ('email',)
    list_display = (
        'email',
        'approval_status',
        'is_active',
        'is_staff',
    )
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
                ('Personal info', {'fields': ('first_name', 'last_name')}),
                ('SRNextGen', {'fields': ('approval_status',)}),
                (
                    'Permissions',
                    {
                        'fields': (
                            'is_active',
                            'is_staff',
                            'is_superuser',
                            'groups',
                            'user_permissions',
                        ),
                    },
                ),
                ('Important dates', {'fields': ('last_login', 'date_joined')}),
            )

    add_fieldsets = (
        (
            None,
            {
                'classes': ('wide',),
                'fields': (
                    'email',
                    'password1',
                    'password2',
                    'approval_status',
                    'is_active',
                    'is_staff',
                ),
            },
        ),
    )

    search_fields = ('email',)
    list_filter = ('approval_status', 'is_active', 'is_staff')
    actions = ('approve_users', 'reject_users')

    def save_model(self, request, obj, form, change):
        if 'approval_status' in form.changed_data:
            obj.sync_active_with_approval()
        super().save_model(request, obj, form, change)

    @admin.action(description='Approve selected users')
    def approve_users(self, request, queryset):
        users = queryset.filter(is_superuser=False)
        for user in users:
            user.approve()
        self.message_user(request, f'Approved {len(users)} user(s).')

    @admin.action(description='Reject selected users')
    def reject_users(self, request, queryset):
        users = queryset.filter(is_superuser=False)
        for user in users:
            user.reject()
        self.message_user(request, f'Rejected {len(users)} user(s).')