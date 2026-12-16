import hashlib
import json
from uuid import UUID
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from .models import Role, PermissionGrant, AuditLog,Company,Branch
from .security import require_company_permission

CATALOG = [
 ("companies", "شرکت", [("view", "مشاهده"), ("edit", "ویرایش")]),
 ("branches", "شعب", [("view", "مشاهده"), ("create", "ایجاد"), ("edit", "ویرایش"), ("delete", "حذف")]),
 ("tickets", "تیکتینگ", [("create", "ارسال تیکت"), ("view", "مشاهده تیکت‌های خود / ارجاع‌شده"), ("view_all", "مشاهده همه تیکت‌های محدوده تخصیص"), ("edit", "بررسی و ویرایش"), ("reply", "گفت‌وگو و ارسال فایل"), ("assign", "ارجاع و تغییر دسته"), ("priority", "تغییر اولویت"), ("close", "بستن و بازگشایی"), ("delete", "بایگانی"), ("remote", "دسترسی ریموت با تأیید کاربر")]),
 ("ticket_categories", "دسته‌بندی و مسیریابی تیکت", [("view", "مشاهده"), ("create", "ایجاد دسته و مسئول"), ("edit", "ویرایش دسته و مسئول"), ("delete", "غیرفعال‌سازی دسته")]),
 ("users", "کاربران", [("view", "مشاهده"), ("create", "ایجاد"), ("edit", "ویرایش"), ("delete", "لغو عضویت"), ("manage", "فعال‌سازی عضویت / مدیریت حساب")]),
 ("roles", "نقش‌ها", [("view", "مشاهده"), ("create", "ایجاد"), ("edit", "ویرایش"), ("delete", "حذف"), ("manage", "مدیریت دسترسی")]),
 ("tasks", "وظایف", [("view", "مشاهده وظایف مرتبط"), ("view_all", "مشاهده همه وظایف"), ("create", "ایجاد"), ("edit", "ویرایش"), ("assign", "واگذاری")]),
 ("assets", "دارایی‌ها", [("view", "مشاهده"), ("create", "ایجاد"), ("edit", "ویرایش")]),
 ("vault", "اطلاعات لاگین", [("view", "مشاهده مشخصات"), ("reveal", "مشاهده و کپی رمز"), ("create", "ایجاد"), ("edit", "ویرایش"), ("delete", "بایگانی"), ("share", "انتخاب کاربران مجاز"), ("manage", "تعریف نوع در سطح شرکت")]),
 ("reports", "گزارش‌ها", [("view", "مشاهده")]),
]

def permission_revision(role):
 pairs = list(role.grants.values_list("module", "action", "company_id", "branch_id"))
 return hashlib.sha256(json.dumps(sorted([list(map(lambda x: str(x) if x is not None else "",p)) for p in pairs])).encode()).hexdigest()

@api_view(["GET", "PUT"])
def permission_tree(request, role_id):
 try:
  cid = UUID(request.query_params.get("company", ""))
 except (ValueError, TypeError):
  raise ValidationError({"company": "شرکت معتبر لازم است"})
 with transaction.atomic():
  role = get_object_or_404(Role.objects.select_for_update(), pk=role_id, company_id=cid)
  require_company_permission(request.user, cid, "roles", "view", role.branch_id)
  if request.method == "PUT":
   if not isinstance(request.data, dict):
    raise ValidationError({"detail": "درخواست باید یک شیء JSON باشد"})
   if not request.user.is_superuser:
    raise PermissionDenied("اعطای مجوز فقط توسط مدیر کل مجاز است")
   if request.data.get("revision") != permission_revision(role):
    return Response({"detail": "مجوزها تغییر کرده‌اند؛ دوباره بارگذاری کنید"}, status=409)
   supplied=request.data.get('grants')
   organization=request.data.get('scope')=='organization'
   if not isinstance(supplied,list) or len(supplied)>20000:
    raise ValidationError({'grants':'فهرست مجوزها نامعتبر است'})
   valid={(m,a) for m,_,actions in CATALOG for a,_ in actions}
   companies=set(Company.objects.values_list('pk',flat=True))
   branch_companies=dict(Branch.objects.values_list('pk','company_id'))
   selected=set()
   for item in supplied:
    if not isinstance(item,dict):raise ValidationError({'grants':'مجوز نامعتبر'})
    module,action=item.get('module'),item.get('action')
    if not isinstance(module,str) or not isinstance(action,str) or (module,action) not in valid:
     raise ValidationError({'grants':'مجوز ناشناخته'})
    try:
     target=UUID(item['company']) if organization else cid
     branch=UUID(item['branch']) if item.get('branch') else None
    except (KeyError,ValueError,TypeError,AttributeError):
     raise ValidationError({'grants':'شرکت یا شعبه نامعتبر است'})
    if target not in companies or (branch and branch_companies.get(branch)!=target):
     raise ValidationError({'grants':'شعبه متعلق به شرکت انتخاب‌شده نیست'})
    if branch and (module=='companies' or (module=='branches' and action=='create') or (module=='vault' and action=='manage')):
     raise ValidationError({'grants':'این عملیات فقط در سطح شرکت قابل اعطا است'})
    selected.add((target,branch,module,action))
   for target,branch,module,action in selected:
    if module=='vault' and action=='share' and ((target,branch,module,'view') not in selected or (target,branch,module,'reveal') not in selected):
     raise ValidationError({'grants':'انتخاب کاربران به مجوز مشاهده مشخصات و رمز در همان محدوده نیاز دارد'})
    if module=='vault' and action=='reveal' and (target,branch,module,'view') not in selected:
     raise ValidationError({'grants':'مشاهده رمز به مجوز مشاهده مشخصات در همان محدوده نیاز دارد'})
    if module in ('tickets','tasks') and action=='view_all' and (target,branch,module,'view') not in selected:
     raise ValidationError({'grants':'مشاهده همه موارد به مجوز مشاهده در همان محدوده نیاز دارد'})
   for grant in role.grants.all():
    target=grant.company_id or role.company_id
    if (grant.module,grant.action) in valid and (organization or target==cid):grant.delete()
   for target,branch,module,action in selected:
    PermissionGrant.objects.create(role=role,company_id=target,branch_id=branch,module=module,action=action)
   AuditLog.objects.create(company_id=cid, actor=request.user, module="roles", action="permissions", object_id=str(role.pk), branch_id=role.branch_id,detail=f"{len(selected)} scoped permissions")
  return Response({
   "role": str(role.pk), "role_name": role.name, "company": str(cid),
   "company_name": role.company.name, "can_manage": request.user.is_superuser,
   "revision": permission_revision(role),
   "catalog": [{"module": m, "label": label, "actions": [{"action": a, "label": text} for a, text in actions]} for m, label, actions in CATALOG],
   "companies": [{'id':str(c.pk),'name':c.name,'active':c.active,
                  'branches':[{'id':str(b.pk),'name':b.name} for b in c.branches.all().order_by('name','pk')]}
                 for c in (Company.objects.all() if request.user.is_superuser else Company.objects.filter(memberships__user=request.user,memberships__active=True)).prefetch_related('branches').distinct().order_by('name','pk')],
   "grants": [{'module':g.module,'action':g.action,'company':str(g.company_id or role.company_id),
               'branch':str(g.branch_id or role.branch_id) if g.branch_id or role.branch_id else None}
              for g in role.grants.all() if request.user.is_superuser or (g.company_id or role.company_id)==cid],
  })
