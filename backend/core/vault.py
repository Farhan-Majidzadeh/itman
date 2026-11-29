from pathlib import Path
from uuid import UUID
from urllib.parse import urlsplit
from cryptography.fernet import Fernet,InvalidToken
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from rest_framework import serializers,viewsets
from rest_framework.decorators import action,api_view
from rest_framework.exceptions import APIException,PermissionDenied,ValidationError
from rest_framework.response import Response
from .models import LoginCredential,Branch,AuditLog,Membership,User,CredentialType
from .security import require_company_permission,has_company_permission,has_any_permission,permission_filter
from .ticketing import company_uuid

class VaultUnavailable(APIException):
 status_code=503
 default_detail='کلید مخزن اطلاعات ورود در دسترس نیست یا رمزگشایی ممکن نیست؛ مدیر سامانه بررسی کند.'
class RevisionConflict(APIException):
 status_code=409
 default_detail='این رکورد تغییر کرده است؛ دوباره بارگذاری کنید.'

def vault_cipher():
 try:return Fernet(Path(settings.ITMAN_VAULT_KEY_FILE).read_bytes().strip())
 except (OSError,ValueError,TypeError):raise VaultUnavailable() from None

def encrypt_password(value):
 return vault_cipher().encrypt(value.encode('utf-8')).decode('ascii')

def decrypt_password(value):
 try:return vault_cipher().decrypt(value.encode('ascii')).decode('utf-8')
 except (InvalidToken,UnicodeError,ValueError):raise VaultUnavailable() from None

def log_credential(obj,user,operation):
 AuditLog.objects.create(company_id=obj.company_id,branch_id=obj.branch_id,actor=user,module='vault',action=operation,object_id=str(obj.pk))

def active_vault_member(user,cid):
 return user.is_authenticated and user.is_active and (user.is_superuser or Membership.objects.filter(user=user,company_id=cid,active=True,company__active=True).exists())

def vault_admin(user,cid):
 return user.is_active and (user.is_superuser or Membership.objects.filter(user=user,company_id=cid,active=True,is_company_admin=True,company__active=True).exists())

def visible_credentials(user,cid):
 qs=LoginCredential.objects.filter(company_id=cid,archived=False)
 if not active_vault_member(user,cid):return qs.none()
 if vault_admin(user,cid):return qs
 return qs.filter((Q(visibility='roles')&permission_filter(user,cid,'vault','view'))|Q(visibility='selected',viewers=user)).distinct()

def credential_permission(user,obj,operation):
 if not active_vault_member(user,obj.company_id):return False
 if vault_admin(user,obj.company_id):return True
 if obj.visibility=='selected':
  selected=obj.viewers.filter(pk=user.pk).exists()
  if not selected:return False
  if operation=='view':return True
  if operation=='reveal':return obj.share_password
 return has_company_permission(user,obj.company_id,'vault',operation,obj.branch_id)

def require_credential(user,obj,operation):
 if not credential_permission(user,obj,operation):raise PermissionDenied('مجوز دسترسی به این اطلاعات ورود را ندارید')

class CredentialSerializer(serializers.ModelSerializer):
 password=serializers.CharField(write_only=True,required=False,allow_blank=False,trim_whitespace=False,max_length=4096)
 expected_revision=serializers.IntegerField(write_only=True,required=False,min_value=1)
 branch_name=serializers.CharField(source='branch.name',read_only=True,default='کل شرکت')
 kind_name=serializers.SerializerMethodField()
 viewers=serializers.PrimaryKeyRelatedField(queryset=User.objects.all(),many=True,required=False)
 capabilities=serializers.SerializerMethodField()
 class Meta:
  model=LoginCredential
  fields=['id','company','branch','branch_name','title','kind','kind_name','credential_type','visibility','viewers','share_password','address','username','notes','password','expected_revision','revision','created_at','updated_at','capabilities']
  read_only_fields=['company','revision','created_at','updated_at']
 def get_capabilities(self,obj):
  return {a:credential_permission(self.context['request'].user,obj,a) for a in ('reveal','edit','delete','share')}
 def get_kind_name(self,obj):
  return obj.credential_type.name if obj.credential_type else {'network':'شبکه و تجهیزات','server':'سرور','application':'نرم‌افزار و سامانه','database':'پایگاه داده','email':'ایمیل','other':'سایر'}.get(obj.kind,obj.kind)
 def validate(self,data):
  cid=company_uuid(self.context['request'])
  branch=data.get('branch',getattr(self.instance,'branch',None))
  if branch and branch.company_id!=cid:raise ValidationError({'branch':'شعبه متعلق به این شرکت نیست'})
  if not self.instance and 'password' not in data:raise ValidationError({'password':'رمز ورود را وارد کنید'})
  if self.instance and 'expected_revision' not in data:raise ValidationError({'expected_revision':'نسخه رکورد لازم است؛ دوباره بارگذاری کنید'})
  if 'notes' in data and len(data['notes'])>10000:raise ValidationError({'notes':'حداکثر ۱۰۰۰۰ نویسه'})
  credential_type=data.get('credential_type',getattr(self.instance,'credential_type',None))
  if credential_type and (credential_type.company_id!=cid or (not credential_type.active and (not self.instance or credential_type.pk!=self.instance.credential_type_id))):
   raise ValidationError({'credential_type':'نوع فعال باید متعلق به همین شرکت باشد'})
  visibility=data.get('visibility',getattr(self.instance,'visibility','roles'))
  viewers=data.get('viewers',list(self.instance.viewers.all()) if self.instance else [])
  if visibility=='selected' and not viewers:raise ValidationError({'viewers':'حداقل یک کاربر انتخاب کنید'})
  if 'viewers' in data:
   ids={u.pk for u in viewers}
   eligible=set(Membership.objects.filter(company_id=cid,active=True,user__is_active=True,user_id__in=ids).values_list('user_id',flat=True))
   existing=set(self.instance.viewers.values_list('pk',flat=True)) if self.instance else set()
   if ids-eligible-existing:raise ValidationError({'viewers':'کاربران منتخب باید عضویت فعال در شرکت داشته باشند'})
   data['viewers']=list({u.pk:u for u in viewers}.values())
  address=data.get('address','')
  if any(ord(c)<32 for c in address):raise ValidationError({'address':'آدرس نباید شامل نویسه کنترلی باشد'})
  if '://' in address:
   try:
    parsed=urlsplit(address)
    if parsed.username or parsed.password:raise ValueError()
   except ValueError:raise ValidationError({'address':'نام کاربری و رمز را در آدرس وارد نکنید؛ از فیلدهای جدا استفاده کنید'})
  return data

class CredentialViewSet(viewsets.ModelViewSet):
 serializer_class=CredentialSerializer
 def finalize_response(self,request,response,*args,**kwargs):
  response=super().finalize_response(request,response,*args,**kwargs)
  response['Cache-Control']='private, no-store'
  response['Pragma']='no-cache'
  return response
 def get_queryset(self):
  cid=company_uuid(self.request)
  if not has_any_permission(self.request.user,cid,'vault','view') and not visible_credentials(self.request.user,cid).exists():raise PermissionDenied('مجوز مشاهده اطلاعات لاگین لازم است')
  qs=visible_credentials(self.request.user,cid).select_related('branch','credential_type').prefetch_related('viewers')
  search=self.request.query_params.get('search','')
  if search:qs=qs.filter(Q(title__icontains=search)|Q(username__icontains=search)|Q(address__icontains=search)|Q(notes__icontains=search))
  if self.request.query_params.get('kind'):qs=qs.filter(kind=self.request.query_params['kind'],credential_type__isnull=True)
  if self.request.query_params.get('credential_type'):
   try:tid=UUID(self.request.query_params['credential_type'])
   except ValueError:raise ValidationError({'credential_type':'نوع نامعتبر'})
   qs=qs.filter(credential_type_id=tid)
  if self.request.query_params.get('branch'):
   try:branch=UUID(self.request.query_params['branch'])
   except ValueError:raise ValidationError({'branch':'شعبه نامعتبر است'})
   qs=qs.filter(branch_id=branch)
  return qs.order_by('title','pk')
 @transaction.atomic
 def perform_create(self,serializer):
  cid=company_uuid(self.request);data=dict(serializer.validated_data)
  branch_id=getattr(data.get('branch'),'pk',None)
  require_company_permission(self.request.user,cid,'vault','create',branch_id)
  if data.get('visibility')=='selected' or data.get('viewers'):
   require_company_permission(self.request.user,cid,'vault','share',branch_id)
   require_company_permission(self.request.user,cid,'vault','reveal',branch_id)
  viewers=data.pop('viewers',[])
  password=data.pop('password');data.pop('expected_revision',None)
  obj=LoginCredential.objects.create(company_id=cid,created_by=self.request.user,updated_by=self.request.user,encrypted_password=encrypt_password(password),**data)
  obj.viewers.set(viewers)
  serializer.instance=obj;log_credential(obj,self.request.user,'create')
 @transaction.atomic
 def perform_update(self,serializer):
  obj=LoginCredential.objects.select_for_update().get(pk=serializer.instance.pk)
  if obj.archived:raise RevisionConflict()
  require_credential(self.request.user,obj,'view')
  require_credential(self.request.user,obj,'edit')
  data=dict(serializer.validated_data)
  expected=data.pop('expected_revision')
  if expected!=obj.revision:raise RevisionConflict()
  if 'branch' in data:
   target=getattr(data['branch'],'pk',None)
   require_company_permission(self.request.user,obj.company_id,'vault','edit',target)
   if target!=obj.branch_id:
    require_company_permission(self.request.user,obj.company_id,'vault','reveal',obj.branch_id)
    require_company_permission(self.request.user,obj.company_id,'vault','view',target)
    require_company_permission(self.request.user,obj.company_id,'vault','reveal',target)
  sharing_changed=any(k in data and (set(u.pk for u in data[k])!=set(obj.viewers.values_list('pk',flat=True)) if k=='viewers' else data[k]!=getattr(obj,k)) for k in ('viewers','visibility','share_password'))
  if sharing_changed:
   require_credential(self.request.user,obj,'share')
   require_credential(self.request.user,obj,'reveal')
  viewers=data.pop('viewers',None)
  changed='password' in data
  if changed:obj.encrypted_password=encrypt_password(data.pop('password'))
  for name,value in data.items():setattr(obj,name,value)
  obj.revision+=1;obj.updated_by=self.request.user;obj.save()
  if viewers is not None:obj.viewers.set(viewers)
  serializer.instance=obj
  if sharing_changed:log_credential(obj,self.request.user,'sharing_change')
  log_credential(obj,self.request.user,'password_change' if changed else 'edit')
 @transaction.atomic
 def perform_destroy(self,instance):
  obj=LoginCredential.objects.select_for_update().get(pk=instance.pk)
  require_credential(self.request.user,obj,'view')
  require_credential(self.request.user,obj,'delete')
  obj.archived=True;obj.revision+=1;obj.updated_by=self.request.user
  obj.save(update_fields=['archived','revision','updated_by','updated_at'])
  log_credential(obj,self.request.user,'archive')
 @action(detail=True,methods=['post'])
 @transaction.atomic
 def reveal(self,request,pk=None):
  obj=self.get_object();obj=LoginCredential.objects.select_for_update().get(pk=obj.pk)
  if obj.archived:raise RevisionConflict()
  require_credential(request.user,obj,'view')
  require_credential(request.user,obj,'reveal')
  purpose=request.data.get('purpose','view')
  if purpose not in ('view','copy'):raise ValidationError({'purpose':'عملیات نامعتبر'})
  password=decrypt_password(obj.encrypted_password)
  log_credential(obj,request.user,'copy' if purpose=='copy' else 'reveal')
  return Response({'password':password})
 @action(detail=True,methods=['get'])
 def history(self,request,pk=None):
  obj=self.get_object()
  rows=AuditLog.objects.filter(module='vault',object_id=str(obj.pk),company_id=obj.company_id).select_related('actor').order_by('-created_at','-pk')[:100]
  return Response([{'id':r.pk,'action':r.action,'actor_name':r.actor.display_name or r.actor.username,'created_at':r.created_at} for r in rows])

@api_view(['GET'])
def vault_options(request):
 cid=company_uuid(request)
 if not any(has_any_permission(request.user,cid,'vault',a) for a in ('view','create','edit')) and not visible_credentials(request.user,cid).exists():raise PermissionDenied('مجوز اطلاعات لاگین لازم است')
 allowed=Q(pk__in=[])
 for a in ('view','create','edit'):allowed|=permission_filter(request.user,cid,'vault',a,'pk')
 shared_branches=visible_credentials(request.user,cid).exclude(branch__isnull=True).values('branch_id')
 allowed|=Q(pk__in=shared_branches)
 users=[]
 if has_any_permission(request.user,cid,'vault','share'):
  eligible=set(Membership.objects.filter(company_id=cid,active=True,user__is_active=True).values_list('user_id',flat=True))
  candidates=User.objects.all() if request.user.is_superuser else User.objects.filter(memberships__company_id=cid).distinct()
  users=[{'id':str(u.pk),'name':u.display_name or u.username,'username':u.username,'eligible':u.pk in eligible} for u in candidates.order_by('username','pk')]
 response=Response({'types':list(CredentialType.objects.filter(company_id=cid).order_by('name').values('id','name','active')),'can_manage_types':has_company_permission(request.user,cid,'vault','manage'),'users':users,'branches':list(Branch.objects.filter(company_id=cid).filter(allowed).order_by('name').values('id','name')),'company_create':has_company_permission(request.user,cid,'vault','create')})
 response['Cache-Control']='private, no-store'
 return response

class CredentialTypeSerializer(serializers.ModelSerializer):
 class Meta:
  model=CredentialType;fields=['id','name','active','company'];read_only_fields=['company']

class CredentialTypeViewSet(viewsets.ModelViewSet):
 serializer_class=CredentialTypeSerializer
 def get_queryset(self):
  cid=company_uuid(self.request)
  if not has_company_permission(self.request.user,cid,'vault','manage'):raise PermissionDenied('مجوز تعریف نوع در سطح شرکت لازم است')
  return CredentialType.objects.filter(company_id=cid).order_by('name','pk')
 def perform_create(self,serializer):
  cid=company_uuid(self.request);require_company_permission(self.request.user,cid,'vault','manage')
  if CredentialType.objects.filter(company_id=cid,name=serializer.validated_data['name']).exists():raise ValidationError({'name':'نوع تکراری است'})
  obj=serializer.save(company_id=cid)
  AuditLog.objects.create(company_id=cid,actor=self.request.user,module='vault',action='type_create',object_id=str(obj.pk))
 def perform_update(self,serializer):
  obj=serializer.instance
  if CredentialType.objects.filter(company=obj.company,name=serializer.validated_data.get('name',obj.name)).exclude(pk=obj.pk).exists():raise ValidationError({'name':'نوع تکراری است'})
  serializer.save()
 def perform_destroy(self,instance):
  instance.active=False;instance.save(update_fields=['active'])
