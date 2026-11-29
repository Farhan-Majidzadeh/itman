from django.contrib import admin
from django.urls import path,include
from core.session_views import csrf,session_login,session_logout,change_password
urlpatterns=[path('admin/',admin.site.urls),path('api/auth/csrf/',csrf),path('api/auth/login/',session_login),path('api/auth/logout/',session_logout),path('api/auth/password/',change_password),path('api/',include('core.urls'))]
