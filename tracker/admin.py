from django.contrib import admin
from .models import (
    UserProfile,
    Building,
    Category,
    TechnicianSkill,
    MaintenanceIssue,
    IssueAssignment,
    MaintenanceLog,
)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role', 'phone')
    list_filter = ('role',)
    search_fields = ('user__username', 'user__email', 'phone')


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ('code', 'name', 'floors')
    search_fields = ('code', 'name')


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'base_cost', 'sla_hours')
    search_fields = ('name',)


@admin.register(TechnicianSkill)
class TechnicianSkillAdmin(admin.ModelAdmin):
    list_display = ('technician', 'category', 'certification_level', 'assigned_since')
    list_filter = ('category', 'certification_level')
    search_fields = ('technician__user__username', 'category__name')


@admin.register(MaintenanceIssue)
class MaintenanceIssueAdmin(admin.ModelAdmin):
    list_display = ('ticket_code', 'building', 'room_number', 'category', 'urgency', 'status', 'created_by')
    list_filter = ('status', 'category', 'building')
    search_fields = ('room_number', 'description', 'created_by__username')


@admin.register(IssueAssignment)
class IssueAssignmentAdmin(admin.ModelAdmin):
    list_display = ('issue', 'assigned_to', 'assigned_at', 'remarks')
    list_filter = ('assigned_to',)
    search_fields = ('issue__room_number', 'assigned_to__username', 'remarks')


@admin.register(MaintenanceLog)
class MaintenanceLogAdmin(admin.ModelAdmin):
    list_display = ('issue', 'updated_by', 'action_note', 'logged_at')
    list_filter = ('updated_by',)
    search_fields = ('action_note', 'issue__room_number')