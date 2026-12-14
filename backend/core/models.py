import uuid
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.core.exceptions import ValidationError

class User(AbstractUser):
 id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
 display_name=models.CharField(max_length=180,blank=True)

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
 ACTIONS=[(a,a) for a in ('view','create','edit','delete','assign','manage','reply','close','priority','view_all','reveal','share')]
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
 kind=models.CharField(max_length=20,choices=[(x,x) for x in ('network','server','vm','service')])
 location=models.CharField(max_length=240,blank=True)
 status=models.CharField(max_length=20,choices=[(x,x) for x in ('active','maintenance','retired')],default='active')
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
