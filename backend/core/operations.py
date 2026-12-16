from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view,action
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied
from .models import *
from .views import ScopedViewSet
from .security import require_company_permission,has_company_permission,has_any_permission,permission_filter,visible_work_filter

class ScopedSerializer(serializers.ModelSerializer):
 def validate(self,data):
  cid=self.context['request'].query_params.get('company')
  branch=data.get('branch',getattr(self.instance,'branch',None))
  if branch and str(branch.company_id)!=cid:raise serializers.ValidationError({'branch':'شعبه متعلق به شرکت نیست'})
  assignee=data.get('assignee')
  if assignee and not Membership.objects.filter(user=assignee,company_id=cid,active=True,user__is_active=True).exists():
   raise serializers.ValidationError({'assignee':'کاربر عضو فعال این شرکت نیست'})
  if self.instance and 'assignee' in data and data['assignee']!=self.instance.assignee:
   require_company_permission(self.context['request'].user,cid,self.Meta.model.__name__.lower()+'s','assign',getattr(branch,'pk',None))
  if not self.instance and assignee:
   require_company_permission(self.context['request'].user,cid,self.Meta.model.__name__.lower()+'s','assign',getattr(branch,'pk',None))
  return data

class TicketSerializer(ScopedSerializer):
 class Meta:
  model=Ticket
  fields='__all__'
  read_only_fields=['company','created_by','created_at','updated_at']

class TaskSerializer(ScopedSerializer):
 class Meta:
  model=Task
  fields='__all__'
  read_only_fields=['company','created_by','created_at','updated_at']

class AssetSerializer(ScopedSerializer):
 supplier_name=serializers.CharField(source='supplier.name',read_only=True,default='')
 employee_name=serializers.CharField(source='assigned_employee.full_name',read_only=True,default='')
 service_provider_name=serializers.CharField(source='service_provider.name',read_only=True,default='')
 class Meta:
  model=Asset
  fields='__all__'
  read_only_fields=['company']
 def validate(self,data):
  data=super().validate(data)
  cid=self.context['request'].query_params.get('company')
  for key in ('supplier','assigned_employee','service_provider'):
   obj=data.get(key)
   if obj and str(obj.company_id)!=cid:raise serializers.ValidationError({key:'این مورد متعلق به شرکت انتخاب‌شده نیست'})
  return data

class MessageSerializer(serializers.ModelSerializer):
 class Meta:
  model=TicketMessage
  fields=['id','author','body','created_at']
  read_only_fields=['id','author','created_at']

class OperationViewSet(ScopedViewSet):
 def audit(self,request,action,data):
  pass
 def get_queryset(self):
  qs=super().get_queryset().order_by('pk')
  if self.module=='tasks':qs=qs.filter(visible_work_filter(self.request.user,self.company_id(),'tasks'))
  search=self.request.query_params.get('search')
  if search:
   field='name' if self.module=='assets' else 'title'
   qs=qs.filter(**{field+'__icontains':search})
  for field in ('status','branch','priority'):
   value=self.request.query_params.get(field)
   if value and (field!='priority' or self.module!='assets'):qs=qs.filter(**{field:value})
  if self.request.query_params.get('mine')=='1' and self.module!='assets':
   qs=qs.filter(Q(created_by=self.request.user)|Q(assignee=self.request.user))
  return qs
 @transaction.atomic
 def perform_create(self,serializer):
  cid=self.company_id()
  require_company_permission(self.request.user,cid,self.module,'create',getattr(serializer.validated_data.get('branch'),'pk',None))
  kwargs={'company_id':cid}
  if self.module!='assets':kwargs['created_by']=self.request.user
  obj=serializer.save(**kwargs)
  AuditLog.objects.create(company_id=cid,branch_id=obj.branch_id,actor=self.request.user,module=self.module,action='create',object_id=str(obj.pk))
 @transaction.atomic
 def perform_update(self,serializer):
  obj=serializer.instance
  require_company_permission(self.request.user,obj.company_id,self.module,'edit',obj.branch_id)
  if 'branch' in serializer.validated_data:
   require_company_permission(self.request.user,obj.company_id,self.module,'edit',getattr(serializer.validated_data['branch'],'pk',None))
  old=obj.status
  obj=serializer.save()
  AuditLog.objects.create(company_id=obj.company_id,branch_id=obj.branch_id,actor=self.request.user,module=self.module,action='edit',object_id=str(obj.pk),detail=old+' → '+obj.status)
 def perform_destroy(self,instance):
  raise PermissionDenied('حذف منابع در MVP غیرفعال است؛ وضعیت را تغییر دهید')

class TaskViewSet(OperationViewSet):
 queryset=Task.objects.all();serializer_class=TaskSerializer;module='tasks'
 @transaction.atomic
 def perform_destroy(self,instance):
  from .purge import purge
  require_company_permission(self.request.user,instance.company_id,'tasks','delete',instance.branch_id)
  cid,bid,pk,title=instance.company_id,instance.branch_id,str(instance.pk),instance.title
  purge(instance.schedule if instance.schedule_id else instance)
  AuditLog.objects.create(company_id=cid,branch_id=bid,actor=self.request.user,module='tasks',action='delete',object_id=pk,detail=title)

class AssetViewSet(OperationViewSet):
 queryset=Asset.objects.all();serializer_class=AssetSerializer;module='assets'

@api_view(['GET'])
def dashboard(request):
 from uuid import UUID
 try:cid=UUID(request.query_params.get('company',''))
 except (ValueError,TypeError):return Response({'detail':'شرکت را انتخاب کنید'},status=400)
 if not request.user.is_superuser and not Membership.objects.filter(user=request.user,company_id=cid,active=True,company__active=True).exists():raise PermissionDenied('عضویت معتبر لازم است')
 permissions={}
 for module in ('companies','branches','users','roles','tickets','ticket_categories','tasks','assets','vault','reports'):
  permissions[module]=[]
  for action_name in ('view','create','edit','delete','assign','manage','reply','close','priority','view_all','reveal','share','remote'):
   if not has_any_permission(request.user,cid,module,action_name):continue
   if module=='roles' and action_name in ('manage','assign') and not request.user.is_superuser:continue
   permissions[module].append(action_name)
 from .vault import visible_credentials
 if 'view' not in permissions['vault'] and visible_credentials(request.user,cid).exists():permissions['vault'].append('view')
 counts={}
 for module,model in (('branches',Branch),('users',Membership),('tickets',Ticket),('tasks',Task),('assets',Asset),('vault',LoginCredential)):
  if 'view' not in permissions[module]:continue
  qs=model.objects.filter(company_id=cid)
  if module=='vault':
   counts[module]=visible_credentials(request.user,cid).count();continue
  if module=='tickets':qs=qs.filter(archived=False)
  if module in ('tickets','tasks'):qs=qs.filter(visible_work_filter(request.user,cid,module))
  elif module in ('branches','assets','users','vault'):qs=qs.filter(permission_filter(request.user,cid,module,'view','pk' if module=='branches' else 'branch_id'))
  counts[module]=qs.count()
  if module=='tickets':
   counts['open_tickets']=qs.filter(status='open').count()
   counts['in_progress_tickets']=qs.filter(status='in_progress').count()
  if module=='tasks':counts['overdue_tasks']=qs.filter(due_at__lt=timezone.now()).exclude(status__in=['done','closed']).count()
 logs=[]
 if 'view' in permissions['reports']:
  logs=list(AuditLog.objects.filter(company_id=cid).filter(permission_filter(request.user,cid,'reports','view')).order_by('-created_at').values('module','action','detail','created_at')[:20])
 return Response({'counts':counts,'permissions':permissions,'activity':logs})
