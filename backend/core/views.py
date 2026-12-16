from django.db import transaction,IntegrityError
from django.core.exceptions import ValidationError as ModelValidationError
from django.db.models.deletion import ProtectedError
from django.db.models import Q
from rest_framework import viewsets,status
from rest_framework.decorators import api_view,permission_classes,action
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import ValidationError,PermissionDenied
from rest_framework.response import Response
from .models import User,Company,Branch,Membership,Role,PermissionGrant,RoleAssignment,Task,TaskItem,TaskSchedule
from .serializers import UserSerializer,CompanySerializer,BranchSerializer,MembershipSerializer,RoleSerializer,PermissionGrantSerializer,RoleAssignmentSerializer,TaskSerializer,TaskItemSerializer,TaskScheduleSerializer
from .security import require_company_permission,has_any_permission,permission_filter,permission_scopes

@api_view(['GET','PATCH'])
@permission_classes([IsAuthenticated])
def me(request):
 if request.method=='PATCH':
  from django.core.validators import validate_email
  from django.core.exceptions import ValidationError as DjangoValidationError
  name=request.data.get('display_name',request.user.display_name)
  email=request.data.get('email',request.user.email)
  if not isinstance(name,str) or len(name)>180:raise ValidationError({'display_name':'نام نمایشی نامعتبر است'})
  if not isinstance(email,str) or len(email)>254:raise ValidationError({'email':'ایمیل نامعتبر است'})
  email=email.strip()
  if email:
   try:validate_email(email)
   except DjangoValidationError:raise ValidationError({'email':'ایمیل نامعتبر است'})
  request.user.display_name=name.strip();request.user.email=email
  request.user.save(update_fields=['display_name','email'])
 memberships=Membership.objects.filter(user=request.user,active=True,company__active=True).select_related('company')
 return Response({'id':str(request.user.id),'username':request.user.username,'display_name':request.user.display_name,'email':request.user.email,'is_superuser':request.user.is_superuser,'companies':[{'id':str(m.company_id),'name':m.company.name,'is_company_admin':m.is_company_admin} for m in memberships]})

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
  members=Membership.objects.filter(company_id=cid)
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
 def perform_destroy(self,instance):
  if instance.pk==self.request.user.pk:raise ValidationError({'detail':'حذف حساب خودتان ممکن نیست'})
  if instance.is_superuser:raise ValidationError({'detail':'حذف مدیر سامانه ممکن نیست'})
  instance.delete()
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

class TaskViewSet(ScopedViewSet):
 queryset=Task.objects.select_related('assignee','created_by','schedule').prefetch_related('items')
 serializer_class=TaskSerializer
 module='tasks'
 def perform_create(self,serializer):
  cid=self.company_id()
  require_company_permission(self.request.user,cid,'tasks','create',getattr(serializer.validated_data.get('branch'),'pk',None))
  serializer.save(company_id=cid,created_by=self.request.user)
 @action(detail=False,methods=['get'])
 def for_me(self,request):
  cid=self.company_id()
  qs=Task.objects.filter(company_id=cid,assignee=request.user).select_related('assignee','created_by').prefetch_related('items').order_by('-created_at')
  year=request.query_params.get('year')
  month=request.query_params.get('month')
  if year and month:
   from datetime import date
   try:
    y,m=int(year),int(month)
    start=date(y,m,1)
    if m==12:end=date(y+1,1,1)
    else:end=date(y,m+1,1)
    qs=qs.filter(Q(occurrence_date__gte=start,occurrence_date__lt=end)|Q(due_at__gte=start,due_at__lt=end))
   except ValueError:pass
  page=self.paginate_queryset(qs)
  return self.get_paginated_response(TaskSerializer(page,many=True,context={'request':request}).data)
 @action(detail=False,methods=['get'])
 def created_by_me(self,request):
  cid=self.company_id()
  qs=Task.objects.filter(company_id=cid,created_by=request.user).select_related('assignee','created_by','schedule').prefetch_related('items').order_by('-created_at')
  page=self.paginate_queryset(qs)
  return self.get_paginated_response(TaskSerializer(page,many=True,context={'request':request}).data)

class TaskItemViewSet(viewsets.ModelViewSet):
 queryset=TaskItem.objects.all()
 serializer_class=TaskItemSerializer
 permission_classes=[IsAuthenticated]
 def get_queryset(self):
  task_id=self.request.query_params.get('task')
  if not task_id:raise ValidationError({'task':'Task parameter required'})
  try:
   from uuid import UUID
   task=Task.objects.get(pk=UUID(task_id))
  except (Task.DoesNotExist,ValueError):raise ValidationError({'task':'Invalid task'})
  cid=task.company_id
  if task.assignee!=self.request.user and task.created_by!=self.request.user:
   if not has_any_permission(self.request.user,cid,'tasks','view'):raise PermissionDenied('مجوز مشاهده وظایف لازم است')
  return TaskItem.objects.filter(task_id=task_id).order_by('order','created_at')
 def perform_update(self,serializer):
  task=serializer.instance.task
  if task.assignee!=self.request.user and task.created_by!=self.request.user:
   require_company_permission(self.request.user,task.company_id,'tasks','edit',task.branch_id)
  if serializer.validated_data.get('status')=='done' and not serializer.instance.completed_at:
   from django.utils import timezone
   serializer.validated_data['completed_at']=timezone.now()
  serializer.save()

class TaskScheduleViewSet(ScopedViewSet):
 queryset=TaskSchedule.objects.select_related('assignee','created_by')
 serializer_class=TaskScheduleSerializer
 module='tasks'
 def perform_create(self,serializer):
  cid=self.company_id()
  require_company_permission(self.request.user,cid,'tasks','create',getattr(serializer.validated_data.get('branch'),'pk',None))
  serializer.save(company_id=cid,created_by=self.request.user)
 @action(detail=True,methods=['post'])
 def generate(self,request,pk=None):
  schedule=self.get_object()
  from datetime import date,timedelta
  start=schedule.start_date or date.today()
  end=schedule.end_date or (start+timedelta(days=90))
  if not schedule.weekdays:raise ValidationError({'weekdays':'Weekdays required for recurring tasks'})
  created_count=0
  current=start
  week_offset=0
  while current<=end:
   weekday=current.weekday()
   if weekday in schedule.weekdays:
    if week_offset%schedule.interval_weeks==0:
     Task.objects.get_or_create(
      schedule=schedule,
      occurrence_date=current,
      defaults={
       'company_id':schedule.company_id,
       'branch_id':schedule.branch_id,
       'title':schedule.title,
       'description':schedule.description,
       'assignee_id':schedule.assignee_id,
       'created_by_id':schedule.created_by_id,
       'status':'open',
      }
     )
     created_count+=1
   if weekday==6:week_offset+=1
   current+=timedelta(days=1)
  return Response({'created':created_count},status=status.HTTP_201_CREATED)
