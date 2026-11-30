import uuid
from datetime import datetime,time
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError,PermissionDenied
from .models import *
from .views import ScopedViewSet
from .jalali import to_gregorian,month_length,persian_weekday
from .security import require_company_permission,has_any_permission,visible_work_filter

def _ints(v,lo,hi,msg):
 if not isinstance(v,list) or any(isinstance(x,bool) or not isinstance(x,int) or not lo<=x<=hi for x in v):raise serializers.ValidationError(msg)
 return sorted(set(v))

class ScheduleSerializer(serializers.ModelSerializer):
 class Meta:
  model=TaskSchedule
  fields='__all__'
  read_only_fields=['company','created_by','created_at']
 def validate_month_days(self,v):return _ints(v,1,31,'روزهای ماه باید بین ۱ تا ۳۱ باشد')
 def validate_weekdays(self,v):return _ints(v,0,6,'روز هفته نامعتبر است')
 def validate(self,data):
  cid=str(self.context['request'].query_params.get('company'))
  branch=data.get('branch')
  if branch and str(branch.company_id)!=cid:raise serializers.ValidationError({'branch':'شعبه متعلق به شرکت نیست'})
  a=data.get('assignee')
  if a and not Membership.objects.filter(user=a,company_id=cid,active=True,user__is_active=True).exists():raise serializers.ValidationError({'assignee':'کاربر عضو فعال این شرکت نیست'})
  md=data.get('month_days',getattr(self.instance,'month_days',[]));wd=data.get('weekdays',getattr(self.instance,'weekdays',[]))
  if not md and not wd:raise serializers.ValidationError('حداقل یک روز انتخاب کنید')
  return data

class ScheduleViewSet(ScopedViewSet):
 queryset=TaskSchedule.objects.all();serializer_class=ScheduleSerializer;module='tasks'
 def perform_create(self,serializer):
  cid=self.company_id();b=serializer.validated_data.get('branch');bid=getattr(b,'pk',None)
  require_company_permission(self.request.user,cid,'tasks','create',bid)
  if serializer.validated_data.get('assignee'):require_company_permission(self.request.user,cid,'tasks','assign',bid)
  serializer.save(company_id=cid,created_by=self.request.user)
 def perform_update(self,serializer):
  o=serializer.instance
  require_company_permission(self.request.user,o.company_id,'tasks','edit',o.branch_id)
  serializer.save()
 def perform_destroy(self,instance):
  require_company_permission(self.request.user,instance.company_id,'tasks','delete',instance.branch_id)
  instance.active=False;instance.save(update_fields=['active'])

def occurrences(s,jy,jm):
 n=month_length(jy,jm);out={to_gregorian(jy,jm,min(d,n)) for d in s.month_days}
 if s.weekdays:
  for day in range(1,n+1):
   g=to_gregorian(jy,jm,day)
   if persian_weekday(g) in s.weekdays:out.add(g)
 return sorted(out)

@api_view(['GET'])
def task_calendar(request):
 try:
  cid=str(uuid.UUID(request.query_params.get('company','')))
  jy=int(request.query_params['year']);jm=int(request.query_params['month'])
  if not(1<=jm<=12 and 1300<=jy<=1600):raise ValueError
 except (ValueError,KeyError,TypeError):raise ValidationError('company, year, month نامعتبر است')
 if not has_any_permission(request.user,cid,'tasks','view'):raise PermissionDenied('مجوز مشاهده لازم است')
 first=to_gregorian(jy,jm,1);n=month_length(jy,jm);last=to_gregorian(jy,jm,n)
 tz=timezone.get_current_timezone()
 with transaction.atomic():
  for s in TaskSchedule.objects.filter(company_id=cid,active=True):
   for g in occurrences(s,jy,jm):
    Task.objects.get_or_create(schedule=s,occurrence_date=g,defaults=dict(company_id=cid,branch=s.branch,title=s.title,description=s.description,assignee=s.assignee,created_by=s.created_by,due_at=timezone.make_aware(datetime.combine(g,time(23,59)),tz)))
 qs=Task.objects.filter(company_id=cid,due_at__date__gte=first,due_at__date__lte=last).filter(visible_work_filter(request.user,cid,'tasks')).select_related('assignee','branch').order_by('due_at')
 rows=[{'id':str(t.id),'title':t.title,'status':t.status,'date':timezone.localtime(t.due_at).date().isoformat(),'assignee':str(t.assignee_id) if t.assignee_id else None,'assignee_name':(t.assignee.get_full_name() or t.assignee.username) if t.assignee_id else '','branch_name':t.branch.name if t.branch_id else '','recurring':bool(t.schedule_id)} for t in qs]
 return Response({'year':jy,'month':jm,'first':first.isoformat(),'days':n,'first_weekday':persian_weekday(first),'tasks':rows})
