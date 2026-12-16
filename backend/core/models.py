import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone

class User(AbstractUser):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 display_name=models.CharField(max_length=180,blank=True)
 remote_device_id=models.CharField(max_length=160,blank=True)

class Company(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 name=models.CharField(max_length=200)
 code=models.SlugField(max_length=80,unique=True)
 active=models.BooleanField(default=True)
 created_at=models.DateTimeField(auto_now_add=True)
 def __str__(self): return self.name

class Branch(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.PROTECT,related_name='branches')
 name=models.CharField(max_length=200)
 code=models.SlugField(max_length=80)
 class Meta:
  constraints=[models.UniqueConstraint(fields=['company','code'],name='unique_branch_code_per_company')]
 def __str__(self): return self.name

class Membership(models.Model):
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True)
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 user=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE,related_name='memberships')
 company=models.ForeignKey(Company,on_delete=models.CASCADE,related_name='memberships')
 is_company_admin=models.BooleanField(default=False)
 active=models.BooleanField(default=True)
 class Meta:
  constraints=[models.UniqueConstraint(fields=['user','company'],name='unique_company_membership')]

class Role(models.Model):
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True)
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.CASCADE,related_name='roles')
 name=models.CharField(max_length=100)
 class Meta:
  constraints=[models.UniqueConstraint(fields=['company','name'],condition=models.Q(branch__isnull=True),name='unique_company_role_name'),models.UniqueConstraint(fields=['company','branch','name'],condition=models.Q(branch__isnull=False),name='unique_branch_role_name')]

class PermissionGrant(models.Model):
 company=models.ForeignKey(Company,on_delete=models.PROTECT,null=True,blank=True)
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True)
 ACTIONS=[(a,a) for a in ('view','create','edit','delete','assign','manage','reply','close','priority','view_all','reveal','share','remote')]
 MODULES=[(a,a) for a in ('companies','branches','users','roles','tickets','ticket_categories','tasks','assets','vault','reports','settings')]
 role=models.ForeignKey(Role,on_delete=models.CASCADE,related_name='grants')
 module=models.CharField(max_length=40,choices=MODULES)
 action=models.CharField(max_length=20,choices=ACTIONS)
 class Meta:
  constraints=[
   models.UniqueConstraint(fields=['role','module','action'],condition=models.Q(company__isnull=True,branch__isnull=True),name='unique_legacy_role_permission'),
   models.UniqueConstraint(fields=['role','company','module','action'],condition=models.Q(company__isnull=False,branch__isnull=True),name='unique_company_role_permission'),
   models.UniqueConstraint(fields=['role','company','branch','module','action'],condition=models.Q(branch__isnull=False),name='unique_branch_role_permission'),
   models.CheckConstraint(condition=models.Q(branch__isnull=True)|models.Q(company__isnull=False),name='grant_branch_requires_company'),
  ]
 def clean(self):
  if self.branch_id and (not self.company_id or self.branch.company_id!=self.company_id):
   raise ValidationError('Permission branch must belong to its company')
 def save(self,*args,**kwargs):
  self.full_clean()
  return super().save(*args,**kwargs)

class RoleAssignment(models.Model):
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True,related_name='role_assignments')
 expires_at=models.DateTimeField(null=True,blank=True)
 membership=models.ForeignKey(Membership,on_delete=models.CASCADE,related_name='assignments')
 role=models.ForeignKey(Role,on_delete=models.CASCADE,related_name='assignments')
 class Meta:
  constraints=[models.UniqueConstraint(fields=['membership','role'],condition=models.Q(branch__isnull=True),name='unique_global_role_assignment'),models.UniqueConstraint(fields=['membership','role','branch'],condition=models.Q(branch__isnull=False),name='unique_branch_role_assignment')]
 def clean(self):
  if self.membership_id and self.role_id and self.membership.company_id != self.role.company_id:
   raise ValidationError('Role and membership must belong to the same company')
  if self.branch_id and self.membership_id and self.branch.company_id != self.membership.company_id:
   raise ValidationError('Branch and membership must belong to the same company')
 def save(self,*args,**kwargs):
  self.full_clean()
  return super().save(*args,**kwargs)

class WorkItem(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.PROTECT)
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True)
 title=models.CharField(max_length=240)
 description=models.TextField(blank=True)
 status=models.CharField(max_length=20,choices=[(x,x) for x in ('open','in_progress','done','closed')],default='open')
 priority=models.CharField(max_length=20,choices=[(x,x) for x in ('low','normal','high','urgent')],default='normal')
 created_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
 assignee=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='+')
 created_at=models.DateTimeField(auto_now_add=True)
 updated_at=models.DateTimeField(auto_now=True)
 class Meta:
  abstract=True

class TicketCategory(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.PROTECT)
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True)
 name=models.CharField(max_length=160)
 description=models.TextField(blank=True)
 default_assignee=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='+')
 active=models.BooleanField(default=True)
 class Meta:
  constraints=[models.UniqueConstraint(fields=['company','name'],condition=models.Q(branch__isnull=True),name='unique_global_ticket_category'),models.UniqueConstraint(fields=['company','branch','name'],condition=models.Q(branch__isnull=False),name='unique_branch_ticket_category')]

class Ticket(WorkItem):
 category=models.ForeignKey(TicketCategory,on_delete=models.PROTECT,null=True,blank=True)
 archived=models.BooleanField(default=False)
 revision=models.PositiveIntegerField(default=1)

class TaskSchedule(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.PROTECT)
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True)
 title=models.CharField(max_length=240)
 description=models.TextField(blank=True)
 assignee=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,null=True,blank=True,related_name='+')
 created_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
 start_date=models.DateField(null=True,blank=True)
 end_date=models.DateField(null=True,blank=True)
 weekdays=models.JSONField(default=list,blank=True)
 interval_weeks=models.PositiveIntegerField(default=1)
 month_days=models.JSONField(default=list,blank=True)
 active=models.BooleanField(default=True)
 created_at=models.DateTimeField(auto_now_add=True)

class Task(WorkItem):
 due_at=models.DateTimeField(null=True,blank=True)
 schedule=models.ForeignKey(TaskSchedule,on_delete=models.PROTECT,null=True,blank=True,related_name='tasks')
 occurrence_date=models.DateField(null=True,blank=True)
 class Meta:
  constraints=[models.UniqueConstraint(fields=['schedule','occurrence_date'],name='unique_task_schedule_day')]

class TaskItem(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 task=models.ForeignKey(Task,on_delete=models.CASCADE,related_name='items')
 title=models.CharField(max_length=240)
 description=models.TextField(blank=True)
 order=models.IntegerField(default=0)
 status=models.CharField(max_length=20,choices=[(x,x) for x in ('pending','in_progress','done','needs_review')],default='pending')
 notes=models.TextField(blank=True)
 completed_at=models.DateTimeField(null=True,blank=True)
 created_at=models.DateTimeField(auto_now_add=True)
 updated_at=models.DateTimeField(auto_now=True)
 class Meta:
  ordering=['order','created_at']

class Asset(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.PROTECT)
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True)
 name=models.CharField(max_length=240)
 kind=models.CharField(max_length=24,choices=[(x,x) for x in ('computer','network','network_device','server','vm','peripheral','service','other')],default='other')
 is_consumable=models.BooleanField(default=False)
 brand=models.CharField(max_length=120,blank=True)
 model_number=models.CharField(max_length=120,blank=True)
 serial_number=models.CharField(max_length=160,blank=True)
 purchase_date=models.DateField(null=True,blank=True)
 warranty_until=models.DateField(null=True,blank=True)
 purchase_price=models.DecimalField(max_digits=14,decimal_places=2,null=True,blank=True)
 supplier=models.ForeignKey('Supplier',on_delete=models.PROTECT,null=True,blank=True,related_name='assets')
 assigned_employee=models.ForeignKey('Employee',on_delete=models.PROTECT,null=True,blank=True,related_name='assets')
 service_provider=models.ForeignKey('ServiceProvider',on_delete=models.PROTECT,null=True,blank=True,related_name='assets')
 location=models.CharField(max_length=240,blank=True)
 status=models.CharField(max_length=20,choices=[(x,x) for x in ('active','maintenance','retired','consumed')],default='active')
 description=models.TextField(blank=True)

class TicketMessage(models.Model):
 ticket=models.ForeignKey(Ticket,on_delete=models.PROTECT,related_name='messages')
 author=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
 body=models.TextField()
 created_at=models.DateTimeField(auto_now_add=True)

class AuditLog(models.Model):
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True)
 company=models.ForeignKey(Company,on_delete=models.PROTECT,null=True)
 actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
 module=models.CharField(max_length=40)
 action=models.CharField(max_length=40)
 object_id=models.CharField(max_length=80)
 detail=models.CharField(max_length=240,blank=True)
 created_at=models.DateTimeField(auto_now_add=True)

def ticket_attachment_path(instance,filename):
 from pathlib import Path
 return f'tickets/{instance.ticket_id}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}'

class TicketAttachment(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 ticket=models.ForeignKey(Ticket,on_delete=models.PROTECT,related_name='attachments')
 message=models.ForeignKey(TicketMessage,on_delete=models.PROTECT,related_name='attachments')
 uploaded_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
 file=models.FileField(upload_to=ticket_attachment_path)
 original_name=models.CharField(max_length=240)
 size=models.PositiveIntegerField()
 created_at=models.DateTimeField(auto_now_add=True)

class TicketEvent(models.Model):
 ticket=models.ForeignKey(Ticket,on_delete=models.PROTECT,related_name='events')
 actor=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
 action=models.CharField(max_length=40)
 changes=models.JSONField(default=dict)
 created_at=models.DateTimeField(auto_now_add=True)

class LoginCredential(models.Model):
 credential_type=models.ForeignKey('CredentialType',on_delete=models.PROTECT,null=True,blank=True)
 visibility=models.CharField(max_length=20,choices=[('roles','roles'),('selected','selected')],default='roles')
 viewers=models.ManyToManyField(settings.AUTH_USER_MODEL,blank=True,related_name='shared_credentials')
 share_password=models.BooleanField(default=True)
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.PROTECT)
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True)
 title=models.CharField(max_length=200)
 kind=models.CharField(max_length=20,choices=[(x,x) for x in ('network','server','application','database','email','other')],default='other')
 address=models.CharField(max_length=500,blank=True)
 username=models.CharField(max_length=200,blank=True)
 notes=models.TextField(blank=True)
 encrypted_password=models.TextField()
 archived=models.BooleanField(default=False)
 revision=models.PositiveIntegerField(default=1)
 created_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
 updated_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT,related_name='+')
 created_at=models.DateTimeField(auto_now_add=True)
 updated_at=models.DateTimeField(auto_now=True)

class CredentialType(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.PROTECT)
 name=models.CharField(max_length=100)
 active=models.BooleanField(default=True)
 class Meta:
  constraints=[models.UniqueConstraint(fields=['company','name'],name='unique_credential_type_company')]


class Supplier(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.CASCADE,related_name='suppliers')
 name=models.CharField(max_length=200)
 contact_name=models.CharField(max_length=160,blank=True)
 phone=models.CharField(max_length=60,blank=True)
 email=models.EmailField(blank=True)
 address=models.TextField(blank=True)
 notes=models.TextField(blank=True)
 active=models.BooleanField(default=True)
 class Meta:
  constraints=[models.UniqueConstraint(fields=['company','name'],name='unique_supplier_per_company')]
 def __str__(self):return self.name

class ServiceProvider(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.CASCADE,related_name='service_providers')
 name=models.CharField(max_length=200)
 contact_name=models.CharField(max_length=160,blank=True)
 phone=models.CharField(max_length=60,blank=True)
 email=models.EmailField(blank=True)
 address=models.TextField(blank=True)
 services=models.CharField(max_length=240,blank=True)
 notes=models.TextField(blank=True)
 active=models.BooleanField(default=True)
 class Meta:
  constraints=[models.UniqueConstraint(fields=['company','name'],name='unique_service_provider_per_company')]
 def __str__(self):return self.name

class OrganizationUnit(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.CASCADE,related_name='organization_units')
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True,related_name='organization_units')
 parent=models.ForeignKey('self',on_delete=models.PROTECT,null=True,blank=True,related_name='children')
 name=models.CharField(max_length=180)
 code=models.CharField(max_length=80)
 active=models.BooleanField(default=True)
 class Meta:
  constraints=[models.UniqueConstraint(fields=['company','code'],name='unique_org_unit_code_per_company')]
 def clean(self):
  if self.branch_id and self.branch.company_id!=self.company_id:raise ValidationError('واحد و شعبه باید متعلق به یک شرکت باشند')
  if self.parent_id and self.parent.company_id!=self.company_id:raise ValidationError('واحد والد باید متعلق به همان شرکت باشد')
  if self.parent_id==self.pk:raise ValidationError('واحد نمی‌تواند والد خودش باشد')
 def save(self,*args,**kwargs):
  self.full_clean();super().save(*args,**kwargs)
 def __str__(self):return self.name

class Employee(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.CASCADE,related_name='employees')
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True,related_name='employees')
 employee_no=models.CharField(max_length=80)
 full_name=models.CharField(max_length=180)
 national_id=models.CharField(max_length=20,blank=True)
 email=models.EmailField(blank=True)
 phone=models.CharField(max_length=60,blank=True)
 hire_date=models.DateField(null=True,blank=True)
 active=models.BooleanField(default=True)
 notes=models.TextField(blank=True)
 class Meta:
  constraints=[models.UniqueConstraint(fields=['company','employee_no'],name='unique_employee_no_per_company')]
 def clean(self):
  if self.branch_id and self.branch.company_id!=self.company_id:raise ValidationError('شعبه باید متعلق به همان شرکت باشد')
 def save(self,*args,**kwargs):
  self.full_clean();super().save(*args,**kwargs)
 def __str__(self):return self.full_name

class EmployeeUnitAssignment(models.Model):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.CASCADE,related_name='employee_unit_assignments')
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True)
 employee=models.ForeignKey(Employee,on_delete=models.PROTECT,related_name='unit_assignments')
 unit=models.ForeignKey(OrganizationUnit,on_delete=models.PROTECT,related_name='employee_assignments')
 title=models.CharField(max_length=160,blank=True)
 start_date=models.DateField()
 end_date=models.DateField(null=True,blank=True)
 class Meta:
  ordering=['-start_date']
 def clean(self):
  if self.employee.company_id!=self.company_id or self.unit.company_id!=self.company_id:raise ValidationError('کارمند و واحد باید متعلق به همان شرکت باشند')
  if self.end_date and self.end_date<self.start_date:raise ValidationError('تاریخ پایان نمی‌تواند قبل از شروع باشد')
 def save(self,*args,**kwargs):
  self.full_clean();super().save(*args,**kwargs)

class AssetMovement(models.Model):
 TYPES=[('issue_employee','تحویل به کارمند'),('return_employee','عودت از کارمند'),('send_service','ارسال برای تعمیر/شارژ'),('receive_service','دریافت از تعمیر/شارژ')]
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 company=models.ForeignKey(Company,on_delete=models.CASCADE,related_name='asset_movements')
 branch=models.ForeignKey(Branch,on_delete=models.PROTECT,null=True,blank=True)
 asset=models.ForeignKey(Asset,on_delete=models.PROTECT,related_name='movements')
 movement_type=models.CharField(max_length=24,choices=TYPES)
 employee=models.ForeignKey(Employee,on_delete=models.PROTECT,null=True,blank=True,related_name='asset_movements')
 service_provider=models.ForeignKey(ServiceProvider,on_delete=models.PROTECT,null=True,blank=True,related_name='asset_movements')
 moved_at=models.DateTimeField(default=timezone.now)
 expected_return=models.DateField(null=True,blank=True)
 cost=models.DecimalField(max_digits=14,decimal_places=2,null=True,blank=True)
 notes=models.TextField(blank=True)
 performed_by=models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.PROTECT)
 def clean(self):
  if self.asset.company_id!=self.company_id:raise ValidationError('دارایی باید متعلق به همان شرکت باشد')
  if self.employee_id and self.employee.company_id!=self.company_id:raise ValidationError('کارمند باید متعلق به همان شرکت باشد')
  if self.service_provider_id and self.service_provider.company_id!=self.company_id:raise ValidationError('سرویس‌دهنده باید متعلق به همان شرکت باشد')
  if self.movement_type in ('issue_employee','return_employee') and not self.employee_id:raise ValidationError('انتخاب کارمند الزامی است')
  if self.movement_type in ('send_service','receive_service') and not self.service_provider_id:raise ValidationError('انتخاب سرویس‌دهنده الزامی است')
  if self.movement_type=='return_employee' and self.asset.is_consumable:raise ValidationError('کالای مصرفی نیازی به عودت ندارد')
 def save(self,*args,**kwargs):
  self.full_clean();super().save(*args,**kwargs)
