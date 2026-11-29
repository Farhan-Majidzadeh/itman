from django.db.models import Q,F
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from .models import Membership, RoleAssignment

LEGACY_BRANCH_MODULES={'branches','tickets','ticket_categories','tasks','assets','vault'}
BRANCH_MODULES=LEGACY_BRANCH_MODULES|{'users','roles','reports'}

def permission_scopes(user, company_id, module, action):
 """None means company-wide; otherwise the explicit permitted branch IDs."""
 if not user.is_authenticated or not user.is_active:return set()
 if user.is_superuser:return None
 membership=Membership.objects.filter(user=user,company_id=company_id,active=True,company__active=True).first()
 if membership is None:return set()
 if membership.is_company_admin:return None
 assignments=RoleAssignment.objects.filter(
  Q(expires_at__isnull=True)|Q(expires_at__gt=timezone.now()),
  membership__user=user,membership__active=True,membership__company__active=True,
  role__company_id=F('membership__company_id'),
  role__grants__module=module,role__grants__action=action,
 ).values('branch_id','membership__company_id','role__company_id','role__branch_id',
          'role__grants__company_id','role__grants__branch_id')
 branches=set()
 for row in assignments:
  explicit=row['role__grants__company_id'] is not None
  target=row['role__grants__company_id'] or row['role__company_id']
  if str(target)!=str(company_id):continue
  scope=row['role__grants__branch_id'] if explicit else row['role__branch_id']
  for cap in (row['branch_id'],):
   if cap is not None:
    if target!=row['membership__company_id'] or (scope is not None and scope!=cap):break
    scope=cap
  else:
   if scope is None:return None
   # Keep legacy branch assignments of company-only grants ineffective.
   if module in BRANCH_MODULES and (explicit or module in LEGACY_BRANCH_MODULES):branches.add(scope)
 return branches

def require_company_permission(user,company_id,module,action,branch_id=None):
 scopes=permission_scopes(user,company_id,module,action)
 if scopes is None or (branch_id is not None and branch_id in scopes):return
 raise PermissionDenied('در این شرکت یا شعبه مجوز این عملیات را ندارید')

def has_company_permission(user,company_id,module,action,branch_id=None):
 try:require_company_permission(user,company_id,module,action,branch_id);return True
 except PermissionDenied:return False

def has_any_permission(user,company_id,module,action):
 scopes=permission_scopes(user,company_id,module,action)
 return scopes is None or bool(scopes)

def permission_filter(user,company_id,module,action,field='branch_id'):
 scopes=permission_scopes(user,company_id,module,action)
 return Q(pk__isnull=False) if scopes is None else Q(**{field+'__in':scopes})

def visible_work_filter(user,company_id,module):
 return permission_filter(user,company_id,module,'view') & (
  permission_filter(user,company_id,module,'view_all')|Q(created_by=user)|Q(assignee=user))
