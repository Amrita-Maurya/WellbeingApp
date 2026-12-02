from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import ConsentRecord, User


@admin.register(User)
class WellbeingUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("Adult confirmation", {"fields": ("is_adult_confirmed",)}),)
    list_display = ("username", "is_adult_confirmed", "is_staff", "date_joined")


@admin.register(ConsentRecord)
class ConsentRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "version", "research_use", "created_at")
    list_filter = ("version", "research_use")
