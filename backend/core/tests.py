from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework.exceptions import PermissionDenied
from .models import User,Company,Membership,Role,PermissionGrant,RoleAssignment
from .security import require_company_permission
class TenantSecurityTests(TestCase):
 def setUp(self):
  self.a=Company.objects.create(name='A',code='a');self.b=Company.objects.create(name='B',code='b')
  self.user=User.objects.create_user(username='operator',password='A-Secure-Test-Password-123')
  self.m=Membership.objects.create(user=self.user,company=self.a)
  self.role=Role.objects.create(company=self.a,name='Viewer')
  PermissionGrant.objects.create(role=self.role,module='branches',action='view')
  RoleAssignment.objects.create(membership=self.m,role=self.role)
  self.client=APIClient();self.client.force_authenticate(self.user)
 def test_company_isolation(self):
  require_company_permission(self.user,self.a.id,'branches','view')
  with self.assertRaises(PermissionDenied):require_company_permission(self.user,self.b.id,'branches','view')
 def test_api_cannot_list_other_company(self):
  response=self.client.get('/api/branches/',{'company':str(self.b.id)})
  self.assertEqual(response.status_code,403)
 def test_role_cannot_be_assigned_across_companies(self):
  other=Membership.objects.create(user=self.user,company=self.b)
  assignment=RoleAssignment(membership=other,role=self.role)
  from django.core.exceptions import ValidationError
  with self.assertRaises(ValidationError):assignment.save()
 def test_no_permission_to_create(self):
  response=self.client.post('/api/branches/?company='+str(self.a.id),{'name':'X','code':'x'})
  self.assertEqual(response.status_code,403)
