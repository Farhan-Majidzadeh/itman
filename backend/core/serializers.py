from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
from .models import User,Company,Branch,Membership,Role,PermissionGrant,RoleAssignment
class UserSerializer(serializers.ModelSerializer):
 branch=serializers.PrimaryKeyRelatedField(queryset=Branch.objects.all(),required=False,allow_null=True,write_only=True)
 def validate_branch(self,value):
  if value and str(value.company_id)!=self.context['request'].query_params.get('company'):
   raise serializers.ValidationError('شعبه متعلق به این شرکت نیست')
  return value
 def to_representation(self,instance):
  data=super().to_representation(instance)
  request=self.context.get('request')
  if request:
   member=instance.memberships.filter(company_id=request.query_params.get('company')).first()
   data['branch']=str(member.branch_id) if member and member.branch_id else None
  return data
 password=serializers.CharField(write_only=True,required=False,validators=[validate_password])
 class Meta:
  model=User;fields=['id','username','email','display_name','is_active','password','branch'];read_only_fields=['id']
 def create(self,validated_data):
  validated_data.pop('branch',None)
  password=validated_data.pop('password',None)
  if not password: raise serializers.ValidationError({'password':'Required for new users'})
  user=User(**validated_data);user.set_password(password);user.save();return user
 def update(self,instance,validated_data):
  validated_data.pop('branch',None)
  password=validated_data.pop('password',None)
  for k,v in validated_data.items(): setattr(instance,k,v)
  if password: instance.set_password(password)
  instance.save();return instance
class CompanySerializer(serializers.ModelSerializer):
 class Meta: model=Company;fields=['id','name','code','active']
class BranchSerializer(serializers.ModelSerializer):
 class Meta: model=Branch;fields=['id','company','name','code','active'];read_only_fields=['company']
class MembershipSerializer(serializers.ModelSerializer):
 def validate(self,data):
  branch=data.get('branch')
  if branch and str(branch.company_id)!=self.context['request'].query_params.get('company'):
   raise serializers.ValidationError({'branch':'شعبه متعلق به این شرکت نیست'})
  if self.instance and 'user' in data and data['user']!=self.instance.user:
   raise serializers.ValidationError({'user':'برای تغییر حساب، عضویت جدید ایجاد کنید'})
  return data
 username=serializers.CharField(source='user.username',read_only=True)
 display_name=serializers.CharField(source='user.display_name',read_only=True)
 class Meta: model=Membership;fields=['id','user','username','display_name','company','branch','is_company_admin','active'];read_only_fields=['company']
class RoleSerializer(serializers.ModelSerializer):
 class Meta: model=Role;fields=['id','company','branch','name'];read_only_fields=['company']
 def validate_branch(self,value):
  if value and str(value.company_id)!=self.context['request'].query_params.get('company'):
   raise serializers.ValidationError('شعبه متعلق به این شرکت نیست')
  return value
class PermissionGrantSerializer(serializers.ModelSerializer):
 def validate(self,data):
  if data.get('company') or data.get('branch'):
   raise serializers.ValidationError('برای مجوزهای محدوده‌دار از درخت مجوزها استفاده کنید')
  return data
 class Meta: model=PermissionGrant;fields=['id','role','module','action','company','branch'];read_only_fields=['role']
class RoleAssignmentSerializer(serializers.ModelSerializer):
 username=serializers.CharField(source='membership.user.username',read_only=True)
 display_name=serializers.CharField(source='membership.user.display_name',read_only=True)
 role_name=serializers.CharField(source='role.name',read_only=True)
 branch_name=serializers.CharField(source='branch.name',read_only=True,default='کل شرکت')
 class Meta:
  model=RoleAssignment
  fields=['id','membership','role','branch','expires_at','username','display_name','role_name','branch_name']
 def validate(self,data):
  membership=data['membership'];role=data['role'];branch=data.get('branch')
  cid=self.context['request'].query_params.get('company')
  if str(membership.company_id)!=cid or role.company_id!=membership.company_id:
   raise serializers.ValidationError('عضویت و نقش باید متعلق به شرکت انتخاب‌شده باشند')
  if branch and branch.company_id!=membership.company_id:
   raise serializers.ValidationError({'branch':'شعبه متعلق به این شرکت نیست'})
  if not membership.active or not membership.user.is_active:
   raise serializers.ValidationError({'membership':'عضویت و حساب کاربر باید فعال باشند'})
  if RoleAssignment.objects.filter(membership=membership,role=role,branch=branch).exclude(pk=getattr(self.instance,'pk',None)).exists():
   raise serializers.ValidationError('این نقش در همین محدوده قبلاً تخصیص داده شده است')
  return data
