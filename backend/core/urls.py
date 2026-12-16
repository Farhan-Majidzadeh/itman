from django.urls import path,include
from rest_framework.routers import DefaultRouter
from .views import me,CompanyViewSet,BranchViewSet,MembershipViewSet,RoleViewSet,UserViewSet,GrantViewSet,AssignmentViewSet,TaskViewSet,TaskItemViewSet,TaskScheduleViewSet
router=DefaultRouter()
for prefix,view in [('companies',CompanyViewSet),('branches',BranchViewSet),('memberships',MembershipViewSet),('users',UserViewSet),('roles',RoleViewSet),('assignments',AssignmentViewSet),('tasks',TaskViewSet),('task-items',TaskItemViewSet),('task-schedules',TaskScheduleViewSet)]:router.register(prefix,view,basename=prefix)
grants=DefaultRouter();grants.register('grants',GrantViewSet,basename='grants')
urlpatterns=[path('me/',me),path('roles/<uuid:role_pk>/',include(grants.urls)),path('',include(router.urls))]

from .operations import TaskViewSet,AssetViewSet,dashboard
from .ticketing import TicketViewSet,CategoryViewSet,ticket_options
from .permission_tree import permission_tree
operations=DefaultRouter()
for prefix,view in [('tickets',TicketViewSet),('tasks',TaskViewSet),('assets',AssetViewSet),('ticket-categories',CategoryViewSet)]:operations.register(prefix,view,basename=prefix)
urlpatterns=[path('roles/<uuid:role_id>/permissions/',permission_tree),path('ticket-options/',ticket_options),path('dashboard/',dashboard),path('',include(operations.urls))]+urlpatterns

from .vault import CredentialViewSet,vault_options,CredentialTypeViewSet
vault_router=DefaultRouter();vault_router.register('credentials',CredentialViewSet,basename='credentials');vault_router.register('credential-types',CredentialTypeViewSet,basename='credential-types')
urlpatterns=[path('vault-options/',vault_options),path('',include(vault_router.urls))]+urlpatterns

from .schedules import ScheduleViewSet,task_calendar
sched=DefaultRouter();sched.register('task-schedules',ScheduleViewSet,basename='task-schedules')
urlpatterns=[path('task-calendar/',task_calendar),path('',include(sched.urls))]+urlpatterns


from .asset_registry import SupplierViewSet,ServiceProviderViewSet,OrganizationUnitViewSet,EmployeeViewSet,EmployeeUnitAssignmentViewSet,AssetMovementViewSet,asset_performance_report
registry=DefaultRouter()
for prefix,view in [('suppliers',SupplierViewSet),('service-providers',ServiceProviderViewSet),('organization-units',OrganizationUnitViewSet),('employees',EmployeeViewSet),('employee-unit-assignments',EmployeeUnitAssignmentViewSet),('asset-movements',AssetMovementViewSet)]:
 registry.register(prefix,view,basename=prefix)
urlpatterns += [path('asset-performance/',asset_performance_report),path('',include(registry.urls))]
