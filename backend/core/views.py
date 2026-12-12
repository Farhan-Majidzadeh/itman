from django.db import transaction,IntegrityError
from django.core.exceptions import ValidationError as ModelValidationError
from django.db.models.deletion import ProtectedError
from django.db.models import Q
from rest_framework import viewsets,status
from rest_framework.decorators import api_view,permission_classes,action
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import ValidationError,PermissionDenied
from rest_framework.response import Response
from .models import User,Company,Branch,Membership,Role,PermissionGrant,RoleAssignment
from .serializers import UserSerializer,CompanySerializer,BranchSerializer,MembershipSerializer,RoleSerializer,PermissionGrantSerializer,RoleAssignmentSerializer
from .security import require_company_permission,has_any_permission,permission_filter,permission_scopes

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def me(request):
 memberships=Membership.objects.filter(user=request.user,active=True,company__active=True).select_related('company')
 return Response({'id':str(request.user.id),'username':request.user.username,'is_superuser':request.user.is_superuser,'companies':[{'id':str(m.company_id),'name':m.company.name,'is_company_admin':m.is_company_admin} for m in memberships]})

class AuditMixin:
 @transaction.atomic
 def create(self,request,*args,**kwargs):
  try:response=super().create(request,*args,**kwargs)
  except (IntegrityError,ModelValidationError):raise ValidationError({'detail':'رکورد تکراری یا رابطه نامعتبر'})
  if response.status_code<300:self.audit(request,'create',response.data)
  return response
 @transaction.atomic
 def update(self,request,*args,**kwargs):
  try:response=super().update(request,*args,**kwargs)
  except (IntegrityError,ModelValidationError):raise ValidationError({'detail':'رکورد تکراری یا رابطه نامعتبر'})
  if response.status_code<300:self.audit(request,'edit',response.data)
  return response
 @transaction.atomic
 def destroy(self,request,*args,**kwargs):
  obj=self.get_object()
  cid=getattr(obj,'company_id',None)
  if hasattr(obj,'role'):cid=obj.role.company_id
  try:response=super().destroy(request,*args,**kwargs)
  except ProtectedError:raise ValidationError({'detail':'این رکورد دارای منابع وابسته است'})
  if response.status_code<300:self.audit(request,'delete',{'id':str(obj.pk),'company':cid,'branch':getattr(obj,'branch_id',None)})
  return response
 def audit(self,request,action,data):
  from .models import AuditLog
  cid=data.get('company') or request.query_params.get('company')
  if isinstance(self,CompanyViewSet):cid=data['id']
  if isinstance(self,GrantViewSet):cid=self.role().company_id
  if isinstance(self,AssignmentViewSet) and not cid:
   cid=Membership.objects.get(pk=data['membership']).company_id
  AuditLog.objects.create(company_id=cid,branch_id=data.get('branch'),actor=request.user,module=getattr(self,'module',None) or self.basename,action=action,object_id=str(data.get('id','')))

class CompanyViewSet(AuditMixin,viewsets.ModelViewSet):
 serializer_class=CompanySerializer
 def get_queryset(self):
  if self.request.user.is_superuser:return Company.objects.all().order_by('name')
  return Company.objects.filter(active=True,memberships__user=self.request.user,memberships__active=True).distinct().order_by('name')
 def perform_create(self,serializer):
  if not self.request.user.is_superuser:raise PermissionDenied('Superuser required')
  serializer.save()
 def perform_update(self,serializer):
  require_company_permission(self.request.user,serializer.instance.id,'companies','edit');serializer.save()
 def perform_destroy(self,instance):
  if not self.request.user.is_superuser:raise PermissionDenied('Superuser required')
  from .models import AuditLog
  AuditLog.objects.filter(company=instance).delete()
  instance.delete()
 @transaction.atomic
 def destroy(self,request,*args,**kwargs):
  from .models import AuditLog
  obj=self.get_object()
  try:self.perform_destroy(obj)
  except ProtectedError:raise ValidationError({'detail':'حذف ممکن نیست: این شرکت هنوز شعبه، تیکت، وظیفه، دارایی یا اطلاعات ورود دارد. ابتدا آن‌ها را حذف کنید.'})
  AuditLog.objects.create(company=None,actor=request.user,module='companies',action='delete',object_id=str(obj.pk))
  return Response(status=status.HTTP_204_NO_CONTENT)

class ScopedViewSet(AuditMixin,viewsets.ModelViewSet):
 module=None
 def company_id(self):
  value=self.request.query_params.get('company')
  if not value:raise ValidationError({'company':'Company query parameter is required'})
  try:
   import uuid
   return uuid.UUID(value)
  except (ValueError,AttributeError):raise ValidationError({'company':'Invalid company UUID'})
 def get_queryset(self):
  cid=self.company_id()
  if self.module in ('branches','ticket_categories','tasks','assets','users','roles'):
   if not has_any_permission(self.request.user,cid,self.module,'view'):raise PermissionDenied('مجوز مشاهده لازم است')
   field='pk' if self.module=='branches' else 'branch_id'
   return self.queryset.filter(company_id=cid).filter(permission_filter(self.request.user,cid,self.module,'view',field)).order_by('pk')
  require_company_permission(self.request.user,cid,self.module,'view')
  return self.queryset.filter(company_id=cid).order_by('pk')
 def perform_create(self,serializer):
  cid=self.company_id();require_company_permission(self.request.user,cid,self.module,'create',getattr(serializer.validated_data.get('branch'),'pk',None))
  serializer.save(company_id=cid)
 def perform_update(self,serializer):
  obj=serializer.instance
  branch_id=obj.pk if self.module=='branches' else getattr(obj,'branch_id',None)
  require_company_permission(self.request.user,obj.company_id,self.module,'edit',branch_id)
  if 'branch' in serializer.validated_data:
   require_company_permission(self.request.user,obj.company_id,self.module,'edit',getattr(serializer.validated_data['branch'],'pk',None))
  serializer.save()
 def perform_destroy(self,instance):
  require_company_permission(self.request.user,instance.company_id,self.module,'delete',instance.pk if self.module=='branches' else getattr(instance,'branch_id',None))
  instance.delete()

class BranchViewSet(ScopedViewSet):
 queryset=Branch.objects.all();serializer_class=BranchSerializer;module='branches'
 def get_queryset(self):
  qs=super().get_queryset();a=self.request.query_params.get('active')
  if a in ('0','1'):qs=qs.filter(active=(a=='1'))
  return qs
 @transaction.atomic
 def perform_destroy(self,instance):
  from .purge import purge
  from .models import AuditLog
  if not self.request.user.is_superuser:raise PermissionDenied('حذف کامل شعبه فقط برای مدیر سامانه است')
  if instance.active:raise ValidationError({'detail':'ابتدا شعبه را غیرفعال کنید'})
  cid=instance.company_id;pk=str(instance.pk);name=instance.name
  purge(instance)
  AuditLog.objects.create(company_id=cid,actor=self.request.user,module='branches',action='delete',object_id=pk,detail=name)
class MembershipViewSet(ScopedViewSet):
 queryset=Membership.objects.all();serializer_class=MembershipSerializer;module='users'
 def perform_create(self,serializer):
  if not self.request.user.is_superuser:raise PermissionDenied('افزودن حساب موجود به شرکت فقط توسط مدیر سامانه انجام می‌شود')
  cid=self.company_id();require_company_permission(self.request.user,cid,'users','create',getattr(serializer.validated_data.get('branch'),'pk',None))
  if serializer.validated_data.get('is_company_admin') and not self.request.user.is_superuser:
   require_company_permission(self.request.user,cid,'users','manage')
   if not self.request.user.is_superuser:raise PermissionDenied('Only platform administrator can grant company administration')
  serializer.save(company_id=cid)
 def perform_update(self,serializer):
  cid=serializer.instance.company_id
  require_company_permission(self.request.user,cid,'users','edit',serializer.instance.branch_id)
  if 'branch' in serializer.validated_data:require_company_permission(self.request.user,cid,'users','edit',getattr(serializer.validated_data['branch'],'pk',None))
  if 'active' in serializer.validated_data and serializer.validated_data['active']!=serializer.instance.active:
   require_company_permission(self.request.user,cid,'users','manage',serializer.instance.branch_id)
  if 'is_company_admin' in serializer.validated_data and not self.request.user.is_superuser:
   raise PermissionDenied('Only platform administrator can change company administration')
  if 'is_company_admin' in serializer.validated_data:
   require_company_permission(self.request.user,cid,'users','manage')
  serializer.save()
class RoleViewSet(ScopedViewSet):
 queryset=Role.objects.all();serializer_class=RoleSerializer;module='roles'
 def perform_destroy(self,instance):
  if instance.assignments.exists():raise ValidationError({'detail':'این نقش به کاربرانی تخصیص داده شده است. ابتدا تخصیص‌ها را حذف کنید.'})
  instance.delete()

class UserViewSet(AuditMixin,viewsets.ModelViewSet):
 serializer_class = UserSerializer

 @action(detail=False,methods=['get'],url_path='membership-candidates')
 def membership_candidates(self,request):
  if not request.user.is_superuser:raise PermissionDenied('فقط مدیر سامانه می‌تواند کاربران شرکت‌های دیگر را انتخاب کند')
  self.company_id()
  qs=User.objects.filter(is_active=True).order_by('username','id')
  search=request.query_params.get('search','')
  if search:qs=qs.filter(Q(username__icontains=search)|Q(display_name__icontains=search))
  page=self.paginate_queryset(qs)
  return self.get_paginated_response(UserSerializer(page,many=True).data)

 def company_id(self):
  from uuid import UUID
  value = self.request.query_params.get('company')
  if not value:
   raise ValidationError({'company': 'Company is required'})
  try:
   return UUID(value)
  except (ValueError, TypeError, AttributeError):
   raise ValidationError({'company': 'Invalid company UUID'})

 def get_queryset(self):
  cid = self.company_id()
  if not has_any_permission(self.request.user,cid,'users','view'):raise PermissionDenied('مجوز مشاهده کاربران لازم است')
  scopes=permission_scopes(self.request.user,cid,'users','view')
  members=Membership.objects.filter(company_id=cid,active=True)
  if scopes is not None:members=members.filter(branch_id__in=scopes)
  return User.objects.filter(pk__in=members.values('user_id')).order_by('username','id')

 def get_object(self):
  cid = self.company_id()
  action = {
   'retrieve': 'view',
   'update': 'edit',
   'partial_update': 'edit',
   'destroy': 'delete',
  }.get(self.action, 'view')
  obj=super().get_object()
  member=Membership.objects.get(user=obj,company_id=cid)
  require_company_permission(self.request.user,cid,'users',action,member.branch_id)
  return obj

 def perform_create(self, serializer):
  cid = self.company_id()
  branch=serializer.validated_data.get('branch')
  require_company_permission(self.request.user,cid,'users','create',getattr(branch,'pk',None))
  with transaction.atomic():
   user = serializer.save()
   Membership.objects.create(user=user,company_id=cid,branch=branch)

 def perform_update(self, serializer):
  cid = self.company_id()
  member=Membership.objects.get(user=serializer.instance,company_id=cid)
  require_company_permission(self.request.user,cid,'users','edit',member.branch_id)

  sensitive_fields = {'password', 'is_active'}
  if sensitive_fields.intersection(serializer.validated_data):
   require_company_permission(self.request.user, cid, 'users', 'manage')

  if not self.request.user.is_superuser:
   raise PermissionDenied('Global user changes require platform administrator; manage company membership instead')
  serializer.save()
  if 'branch' in serializer.validated_data:
   member.branch=serializer.validated_data['branch'];member.save(update_fields=['branch'])

 @transaction.atomic
 def perform_destroy(self,instance):
  from .purge import purge
  from .models import AuditLog
  cid=self.company_id();me=self.request.user
  member=Membership.objects.get(user=instance,company_id=cid)
  require_company_permission(me,cid,'users','delete',member.branch_id)
  if instance.pk==me.pk:raise ValidationError({'detail':'حذف حساب خودتان ممکن نیست'})
  if instance.is_superuser:raise ValidationError({'detail':'حذف مدیر سامانه ممکن نیست'})
  mode=self.request.query_params.get('mode','list');pk=str(instance.pk);name=instance.username
  if mode=='full':
   if not me.is_superuser:raise PermissionDenied('حذف کامل کاربر فقط برای مدیر سامانه است')
   purge(instance)
  else:
   ms=Membership.objects.filter(user=instance)
   if not me.is_superuser:ms=ms.filter(company_id=cid)
   ms.update(active=False)
  AuditLog.objects.create(company_id=cid,actor=me,module='users',action='delete' if mode=='full' else 'remove',object_id=pk,detail=name)

class GrantViewSet(AuditMixin,viewsets.ModelViewSet):
 serializer_class=PermissionGrantSerializer
 def role(self):
  try:r=Role.objects.get(pk=self.kwargs['role_pk'])
  except (Role.DoesNotExist,ValueError):raise ValidationError({'role':'Invalid role'})
  return r
 def get_queryset(self):
  r=self.role();require_company_permission(self.request.user,r.company_id,'roles','view',r.branch_id)
  return PermissionGrant.objects.filter(role=r)
 def perform_create(self,serializer):
  if not self.request.user.is_superuser:raise PermissionDenied('Platform administrator required for permission grants')
  r=self.role();require_company_permission(self.request.user,r.company_id,'roles','manage',r.branch_id);serializer.save(role=r)
 def perform_destroy(self,instance):
  if not self.request.user.is_superuser:raise PermissionDenied('تغییر مجوزهای نقش فقط توسط مدیر سامانه انجام می‌شود')
  require_company_permission(self.request.user,instance.role.company_id,'roles','manage',instance.role.branch_id);instance.delete()
 def perform_update(self,serializer):
  if not self.request.user.is_superuser:raise PermissionDenied('Platform administrator required for permission grants')
  require_company_permission(self.request.user,serializer.instance.role.company_id,'roles','manage');serializer.save()

class AssignmentViewSet(AuditMixin,viewsets.ModelViewSet):
 serializer_class=RoleAssignmentSerializer
 def get_queryset(self):
  cid=self.request.query_params.get('company')
  try:
   import uuid
   cid=uuid.UUID(cid)
  except (ValueError,TypeError,AttributeError):raise ValidationError({'company':'Invalid company UUID'})
  if not has_any_permission(self.request.user,cid,'roles','view'):raise PermissionDenied('مجوز مشاهده نقش لازم است')
  return RoleAssignment.objects.filter(membership__company_id=cid,role__company_id=cid).filter(permission_filter(self.request.user,cid,'roles','view')).select_related('membership__user','role','branch').order_by('membership__user__username','role__name','branch__name','pk')
 def perform_create(self,serializer):
  if not self.request.user.is_superuser:raise PermissionDenied('Platform administrator required for role assignment')
  m=serializer.validated_data['membership'];r=serializer.validated_data['role']
  if m.company_id!=r.company_id:raise ValidationError('Cross-company assignment denied')
  require_company_permission(self.request.user,m.company_id,'roles','manage',getattr(serializer.validated_data.get('branch'),'pk',None) or r.branch_id);serializer.save()
 def perform_destroy(self,instance):
  require_company_permission(self.request.user,instance.membership.company_id,'roles','manage',instance.branch_id or instance.role.branch_id);instance.delete()
 def perform_update(self,serializer):
  if not self.request.user.is_superuser:raise PermissionDenied('Platform administrator required for role assignment')
  inst=serializer.instance;m=serializer.validated_data.get('membership',inst.membership);r=serializer.validated_data.get('role',inst.role)
  b=serializer.validated_data['branch'] if 'branch' in serializer.validated_data else inst.branch
  if m.company_id!=r.company_id:raise ValidationError('Cross-company assignment denied')
  require_company_permission(self.request.user,m.company_id,'roles','manage',getattr(b,'pk',None) or r.branch_id);serializer.save()
