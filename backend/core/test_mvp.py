from django.test import TestCase,Client
from django.utils import timezone
from rest_framework.test import APIClient
from .models import *

class MVPTests(TestCase):
 def setUp(self):
  self.a=Company.objects.create(name='A',code='test-a')
  self.b=Company.objects.create(name='B',code='test-b')
  self.admin=User.objects.create_superuser(username='test-admin',password='Strong-Test-Password-927!')
  self.user=User.objects.create_user(username='test-operator',password='Strong-Test-Password-928!')
  self.member=Membership.objects.create(company=self.a,user=self.user)
  self.client=APIClient();self.client.force_authenticate(self.admin)
  self.q='?company='+str(self.a.pk)
 def test_acceptance_resources(self):
  branch=self.client.post('/api/branches/'+self.q,{'name':'HQ','code':'hq'},format='json')
  self.assertEqual(branch.status_code,201)
  for endpoint,data in [
   ('tickets',{'title':'Network incident','status':'open','branch':branch.data['id']}),
   ('tasks',{'title':'Backup check','due_at':timezone.now().isoformat()}),
   ('assets',{'name':'Switch','kind':'network','branch':branch.data['id']})]:
   res=self.client.post('/api/'+endpoint+'/'+self.q,data,format='json')
   self.assertEqual(res.status_code,201,res.data)
   self.assertEqual(self.client.get('/api/'+endpoint+'/'+self.q).status_code,200)
   if endpoint=='tickets':
    response=self.client.post('/api/tickets/'+str(res.data['id'])+'/messages/'+self.q,{'body':'Investigating'},format='json')
    self.assertEqual(response.status_code,201)
    response=self.client.patch('/api/tickets/'+str(res.data['id'])+'/'+self.q,{'status':'in_progress'},format='json')
    self.assertEqual(response.status_code,200)
  stats=self.client.get('/api/dashboard/'+self.q)
  self.assertEqual(stats.status_code,200)
  self.assertEqual(stats.data['counts']['tickets'],1)
  self.assertGreaterEqual(AuditLog.objects.count(),5)
 def test_cross_company_branch_rejected(self):
  branch=Branch.objects.create(company=self.b,name='B',code='b')
  response=self.client.post('/api/tickets/'+self.q,{'title':'Bad','branch':str(branch.pk)},format='json')
  self.assertEqual(response.status_code,400)
 def test_cross_company_assignee_rejected(self):
  other=User.objects.create_user(username='other')
  Membership.objects.create(user=other,company=self.b)
  response=self.client.post('/api/tasks/'+self.q,{'title':'Bad','assignee':str(other.pk)},format='json')
  self.assertEqual(response.status_code,400)
 def test_operator_denied_all_other_company_endpoints(self):
  self.client.force_authenticate(self.user)
  for endpoint in ['branches','users','memberships','roles','assignments','tickets','tasks','assets','dashboard']:
   self.assertEqual(self.client.get('/api/'+endpoint+'/?company='+str(self.b.pk)).status_code,403,endpoint)
 def test_viewer_cannot_write(self):
  role=Role.objects.create(company=self.a,name='Viewer')
  PermissionGrant.objects.create(role=role,module='tickets',action='view')
  RoleAssignment.objects.create(role=role,membership=self.member)
  self.client.force_authenticate(self.user)
  self.assertEqual(self.client.get('/api/tickets/'+self.q).status_code,200)
  self.assertEqual(self.client.post('/api/tickets/'+self.q,{'title':'Bad'},format='json').status_code,403)
 def test_company_admin_cannot_change_global_user(self):
  self.member.is_company_admin=True;self.member.save()
  self.client.force_authenticate(self.user)
  response=self.client.patch('/api/users/'+str(self.user.pk)+'/'+self.q,{'display_name':'Bad'},format='json')
  self.assertEqual(response.status_code,403)
 def test_company_admin_cannot_grant_permissions(self):
  self.member.is_company_admin=True;self.member.save()
  role=Role.objects.create(company=self.a,name='Operator')
  self.client.force_authenticate(self.user)
  response=self.client.post('/api/roles/'+str(role.pk)+'/grants/',{'module':'users','action':'manage'},format='json')
  self.assertEqual(response.status_code,403)
 def test_company_admin_cannot_promote_member(self):
  self.member.is_company_admin=True;self.member.save()
  self.client.force_authenticate(self.user)
  response=self.client.patch('/api/memberships/'+str(self.member.pk)+'/'+self.q,{'is_company_admin':True},format='json')
  self.assertEqual(response.status_code,403)
 def test_anonymous_denied(self):
  self.client.force_authenticate(None)
  self.assertEqual(self.client.get('/api/companies/').status_code,403)
 def test_inactive_session_denied(self):
  client=Client()
  client.force_login(self.user)
  self.user.is_active=False;self.user.save()
  self.assertEqual(client.get('/api/me/').status_code,403)
 def test_login_csrf_logout(self):
  client=Client(enforce_csrf_checks=True)
  self.assertEqual(client.post('/api/auth/login/',data='{}',content_type='application/json').status_code,403)
  token=client.get('/api/auth/csrf/',secure=True).json()['csrfToken']
  response=client.post('/api/auth/login/',data={'username':'test-operator','password':'Strong-Test-Password-928!'},content_type='application/json',HTTP_X_CSRFTOKEN=token,HTTP_ORIGIN='https://172.20.20.29:8443',secure=True)
  self.assertEqual(response.status_code,200)
  self.assertEqual(client.get('/api/me/',secure=True).status_code,200)
  response=client.post('/api/auth/logout/',HTTP_X_CSRFTOKEN=response.json()['csrfToken'],HTTP_ORIGIN='https://172.20.20.29:8443',secure=True)
  self.assertEqual(response.status_code,200)
  self.assertEqual(client.get('/api/me/',secure=True).status_code,403)

 def test_expired_role_denied(self):
  from datetime import timedelta
  role=Role.objects.create(company=self.a,name='Expired')
  PermissionGrant.objects.create(role=role,module='assets',action='view')
  RoleAssignment.objects.create(role=role,membership=self.member,expires_at=timezone.now()-timedelta(seconds=1))
  self.client.force_authenticate(self.user)
  self.assertEqual(self.client.get('/api/assets/'+self.q).status_code,403)
 def test_object_idor_denied(self):
  foreign=Ticket.objects.create(company=self.b,title='Private',created_by=self.admin)
  role=Role.objects.create(company=self.a,name='Tickets')
  for action in ['view','edit']:PermissionGrant.objects.create(role=role,module='tickets',action=action)
  RoleAssignment.objects.create(role=role,membership=self.member)
  self.client.force_authenticate(self.user)
  self.assertEqual(self.client.get('/api/tickets/'+str(foreign.pk)+'/'+self.q).status_code,404)
  self.assertEqual(self.client.patch('/api/tickets/'+str(foreign.pk)+'/'+self.q,{'title':'Attack'},format='json').status_code,404)
