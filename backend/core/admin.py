from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User,Company,Branch,Membership,Role,PermissionGrant,RoleAssignment
admin.site.register(User,UserAdmin)
for model in [Company,Branch,Membership,Role,PermissionGrant,RoleAssignment]:admin.site.register(model)
