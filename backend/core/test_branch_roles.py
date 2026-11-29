from datetime import timedelta
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from .models import User, Company, Branch, Membership, Role, PermissionGrant, RoleAssignment, Ticket, TicketCategory, Task, Asset
from .security import has_company_permission,has_any_permission

class BranchRoleTests(TestCase):
 def setUp(self):
  self.company=Company.objects.create(name='Company',code='branch-role-test')
  self.other=Company.objects.create(name='Other',code='branch-role-other')
  self.tehran=Branch.objects.create(company=self.company,name='تهران',code='tehran')
  self.mashhad=Branch.objects.create(company=self.company,name='مشهد',code='mashhad')
  self.khaf=Branch.objects.create(company=self.company,name='خواف',code='khaf')
  self.foreign=Branch.objects.create(company=self.other,name='Foreign',code='foreign')
  self.admin=User.objects.create_superuser(username='branch-admin')
  self.staff=User.objects.create_user(username='multi-role-staff')
  self.employee=User.objects.create_user(username='branch-employee')
  self.member=Membership.objects.create(user=self.staff,company=self.company)
  self.em=Membership.objects.create(user=self.employee,company=self.company)
  self.helpdesk=self.role('Helpdesk','tickets',['view','reply','assign','close','view_all'])
  self.viewer=self.role('Viewer','tickets',['view'])
  self.sender=self.role('Sender','tickets',['view','create','reply'])
  RoleAssignment.objects.create(membership=self.member,role=self.helpdesk,branch=self.mashhad)
  RoleAssignment.objects.create(membership=self.member,role=self.viewer,branch=self.tehran)
  RoleAssignment.objects.create(membership=self.em,role=self.sender,branch=self.mashhad)
  self.category=TicketCategory.objects.create(company=self.company,branch=self.mashhad,name='Windows',default_assignee=self.staff)
  self.client=APIClient();self.client.force_authenticate(self.admin)
  self.q='?company='+str(self.company.pk)
 def role(self,name,module,actions):
  role=Role.objects.create(company=self.company,name=name)
  for action in actions:PermissionGrant.objects.create(role=role,module=module,action=action)
  return role
 def ticket(self,branch,assignee=None,creator=None):
  return Ticket.objects.create(company=self.company,branch=branch,title='Scoped',created_by=creator or self.employee,assignee=assignee)
 def test_same_role_multiple_branches_and_multiple_roles_no_fixed_limit(self):
  for branch in (self.tehran,self.khaf):
   r=self.client.post('/api/assignments/'+self.q,{'membership':str(self.member.pk),'role':str(self.helpdesk.pk),'branch':str(branch.pk)},format='json')
   self.assertEqual(r.status_code,201,r.data)
  for i in range(15):
   role=self.role('Extra '+str(i),'assets',['view'])
   r=self.client.post('/api/assignments/'+self.q,{'membership':str(self.member.pk),'role':str(role.pk),'branch':str(self.khaf.pk)},format='json')
   self.assertEqual(r.status_code,201,r.data)
  self.assertEqual(self.member.assignments.count(),19)
 def test_role_permissions_do_not_bleed_across_branches(self):
  self.assertTrue(has_company_permission(self.staff,self.company.pk,'tickets','reply',self.mashhad.pk))
  self.assertFalse(has_company_permission(self.staff,self.company.pk,'tickets','reply',self.tehran.pk))
  self.assertFalse(has_company_permission(self.staff,self.company.pk,'tickets','view',self.khaf.pk))
  self.assertFalse(has_company_permission(self.staff,self.company.pk,'tickets','view'))
  self.assertTrue(has_any_permission(self.staff,self.company.pk,'tickets','view'))
 def test_view_all_only_applies_in_assigned_branch(self):
  m=self.ticket(self.mashhad);t=self.ticket(self.tehran);k=self.ticket(self.khaf,self.staff);unscoped=self.ticket(None,self.staff)
  own=self.ticket(self.tehran,self.staff)
  self.client.force_authenticate(self.staff)
  r=self.client.get('/api/tickets/'+self.q)
  self.assertEqual({x['id'] for x in r.data['results']},{str(m.pk),str(own.pk)})
  for denied in (t,k,unscoped):
   for suffix in ('','messages/','history/'):
    self.assertEqual(self.client.get('/api/tickets/'+str(denied.pk)+'/'+suffix+self.q).status_code,404)
 def test_object_capabilities_are_branch_specific(self):
  t=self.ticket(self.tehran,self.staff);m=self.ticket(self.mashhad,self.staff)
  self.client.force_authenticate(self.staff)
  for ticket,allowed in ((t,False),(m,True)):
   path='/api/tickets/'+str(ticket.pk)+'/'+self.q
   r=self.client.get(path);self.assertEqual(r.data['capabilities']['reply'],allowed)
   self.assertEqual(self.client.post('/api/tickets/'+str(ticket.pk)+'/messages/'+self.q,{'body':'hello'},format='json').status_code,201 if allowed else 403)
 def test_category_routes_to_remote_branch_support(self):
  self.client.force_authenticate(self.employee)
  r=self.client.post('/api/tickets/'+self.q,{'title':'Windows','category':str(self.category.pk)},format='json')
  self.assertEqual(r.status_code,201,r.data)
  self.assertEqual(str(r.data['branch']),str(self.mashhad.pk));self.assertEqual(str(r.data['assignee']),str(self.staff.pk))
  self.client.force_authenticate(self.staff)
  self.assertEqual(self.client.get('/api/tickets/'+self.q+'&inbox=1').data['count'],1)
 def test_category_branch_mismatch_and_unscoped_creation_denied(self):
  self.client.force_authenticate(self.employee)
  r=self.client.post('/api/tickets/'+self.q,{'title':'Wrong','category':str(self.category.pk),'branch':str(self.tehran.pk)},format='json')
  self.assertEqual(r.status_code,400)
  for branch in (None,str(self.tehran.pk)):
   r=self.client.post('/api/tickets/'+self.q,{'title':'Wrong','branch':branch},format='json')
   self.assertEqual(r.status_code,403,r.data)
 def test_assignee_must_have_permission_in_ticket_branch(self):
  r=self.client.post('/api/tickets/'+self.q,{'title':'Wrong','branch':str(self.khaf.pk),'assignee':str(self.staff.pk)},format='json')
  self.assertEqual(r.status_code,400)
  r=self.client.post('/api/ticket-categories/'+self.q,{'name':'Wrong','branch':str(self.khaf.pk),'default_assignee':str(self.staff.pk)},format='json')
  self.assertEqual(r.status_code,400)
  r=self.client.post('/api/ticket-categories/'+self.q,{'name':'Global','default_assignee':str(self.staff.pk)},format='json')
  self.assertEqual(r.status_code,400)
 def test_cannot_move_ticket_to_branch_without_same_permission(self):
  t=self.ticket(self.mashhad,self.staff)
  PermissionGrant.objects.create(role=self.helpdesk,module='tickets',action='edit')
  self.client.force_authenticate(self.staff)
  for branch in (str(self.tehran.pk),None):
   r=self.client.patch('/api/tickets/'+str(t.pk)+'/'+self.q,{'branch':branch},format='json')
   self.assertIn(r.status_code,(400,403))
  t.refresh_from_db();self.assertEqual(t.branch_id,self.mashhad.pk)
 def test_expired_inactive_and_revoked_branch_assignment(self):
  assignment=self.member.assignments.get(role=self.helpdesk,branch=self.mashhad)
  assignment.expires_at=timezone.now()-timedelta(seconds=1);assignment.save()
  self.assertFalse(has_company_permission(self.staff,self.company.pk,'tickets','reply',self.mashhad.pk))
  assignment.delete()
  self.assertFalse(has_company_permission(self.staff,self.company.pk,'tickets','view',self.mashhad.pk))
  self.member.active=False;self.member.save()
  self.assertFalse(has_any_permission(self.staff,self.company.pk,'tickets','view'))
 def test_assignment_rejects_foreign_branch_company_and_duplicate(self):
  data={'membership':str(self.member.pk),'role':str(self.helpdesk.pk),'branch':str(self.foreign.pk)}
  self.assertEqual(self.client.post('/api/assignments/'+self.q,data,format='json').status_code,400)
  data['branch']=str(self.mashhad.pk)
  self.assertEqual(self.client.post('/api/assignments/'+self.q,data,format='json').status_code,400)
  with self.assertRaises(ValidationError):RoleAssignment.objects.create(membership=self.member,role=self.helpdesk,branch=self.foreign)
  self.assertEqual(self.client.post('/api/assignments/?company='+str(self.other.pk),data,format='json').status_code,400)
 def test_companywide_assignment_preserves_existing_behavior(self):
  RoleAssignment.objects.create(membership=self.member,role=self.helpdesk)
  for branch in (self.tehran,self.mashhad,self.khaf,None):
   self.assertTrue(has_company_permission(self.staff,self.company.pk,'tickets','reply',getattr(branch,'pk',None)))
  self.assertFalse(has_company_permission(self.staff,self.other.pk,'tickets','view',self.foreign.pk))
 def test_branch_role_does_not_grant_company_admin_modules(self):
  for module in ('users','roles','reports','companies'):
   PermissionGrant.objects.create(role=self.helpdesk,module=module,action='view')
   self.assertFalse(has_any_permission(self.staff,self.company.pk,module,'view'))
 def test_dashboard_counts_do_not_leak_branches(self):
  self.ticket(self.mashhad);self.ticket(self.tehran);self.ticket(self.khaf,self.staff)
  self.client.force_authenticate(self.staff)
  r=self.client.get('/api/dashboard/'+self.q)
  self.assertEqual(r.data['counts']['tickets'],1)
  self.assertIn('reply',r.data['permissions']['tickets'])
 def test_category_same_name_per_branch_and_validation_on_patch(self):
  r=self.client.post('/api/ticket-categories/'+self.q,{'name':'Windows','branch':str(self.tehran.pk),'default_assignee':str(self.staff.pk)},format='json')
  self.assertEqual(r.status_code,201,r.data)
  r=self.client.patch('/api/ticket-categories/'+str(self.category.pk)+'/'+self.q,{'branch':str(self.khaf.pk)},format='json')
  self.assertEqual(r.status_code,400)
 def test_membership_candidates_only_admin_and_existing_account_reused(self):
  Membership.objects.create(user=self.staff,company=self.other)
  r=self.client.get('/api/users/membership-candidates/?company='+str(self.other.pk))
  self.assertEqual(r.status_code,200);self.assertIn(str(self.staff.pk),[u['id'] for u in r.data['results']])
  self.client.force_authenticate(self.staff)
  self.assertEqual(self.client.get('/api/users/membership-candidates/'+self.q).status_code,403)
 def test_tasks_assets_and_branches_are_scoped(self):
  role=self.role('Scoped resources','tasks',['view','view_all','create','edit'])
  for module in ('assets','branches'):
   PermissionGrant.objects.create(role=role,module=module,action='view')
  RoleAssignment.objects.create(membership=self.member,role=role,branch=self.mashhad)
  for branch in (self.mashhad,self.tehran):
   Task.objects.create(company=self.company,branch=branch,title='Task',created_by=self.employee)
   Asset.objects.create(company=self.company,branch=branch,name='Asset',kind='server')
  self.client.force_authenticate(self.staff)
  for endpoint in ('tasks','assets','branches'):
   r=self.client.get('/api/'+endpoint+'/'+self.q)
   self.assertEqual(r.status_code,200,r.data);self.assertEqual(r.data['count'],1)
  r=self.client.post('/api/tasks/'+self.q,{'title':'Denied','branch':str(self.tehran.pk)},format='json')
  self.assertEqual(r.status_code,403)
