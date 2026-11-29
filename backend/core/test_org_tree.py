from datetime import timedelta
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from .models import *
from .security import has_company_permission,has_any_permission

class OrganizationTreeTests(TestCase):
 def setUp(self):
  self.a=Company.objects.create(name='Company one',code='tree-one')
  self.b=Company.objects.create(name='Company two',code='tree-two')
  self.a1=Branch.objects.create(company=self.a,name='Tehran',code='tehran')
  self.a2=Branch.objects.create(company=self.a,name='Mashhad',code='mashhad')
  self.b1=Branch.objects.create(company=self.b,name='Khaf',code='khaf')
  self.admin=User.objects.create_superuser(username='org-admin')
  self.user=User.objects.create_user(username='org-user')
  self.ma=Membership.objects.create(user=self.user,company=self.a,branch=self.a1)
  self.mb=Membership.objects.create(user=self.user,company=self.b,branch=self.b1)
  self.role=Role.objects.create(company=self.a,name='Cross company role')
  self.assignment=RoleAssignment.objects.create(membership=self.ma,role=self.role)
  self.client=APIClient();self.client.force_authenticate(self.admin)
  self.q='?company='+str(self.a.pk)
  self.url='/api/roles/'+str(self.role.pk)+'/permissions/'+self.q
 def grant(self,company,branch,module,action):
  return {'company':str(company.pk),'branch':str(branch.pk) if branch else None,'module':module,'action':action}
 def save(self,grants):
  r=self.client.get(self.url);self.assertEqual(r.status_code,200,r.data)
  return self.client.put(self.url,{'scope':'organization','revision':r.data['revision'],'grants':grants},format='json')
 def test_tree_contains_all_companies_branches_and_modules(self):
  r=self.client.get(self.url)
  self.assertEqual({c['id'] for c in r.data['companies']},{str(self.a.pk),str(self.b.pk)})
  a=next(c for c in r.data['companies'] if c['id']==str(self.a.pk))
  self.assertEqual({b['id'] for b in a['branches']},{str(self.a1.pk),str(self.a2.pk)})
  self.assertTrue({'tickets','ticket_categories','users','roles','tasks'}.issubset({g['module'] for g in r.data['catalog']}))
 def test_different_modules_actions_in_different_companies_and_branches(self):
  r=self.save([self.grant(self.a,self.a1,'tickets','view'),self.grant(self.a,self.a1,'tickets','reply'),self.grant(self.a,self.a2,'tasks','view'),self.grant(self.b,self.b1,'assets','view')])
  self.assertEqual(r.status_code,200,r.data)
  self.assertTrue(has_company_permission(self.user,self.a.pk,'tickets','reply',self.a1.pk))
  self.assertFalse(has_company_permission(self.user,self.a.pk,'tickets','view',self.a2.pk))
  self.assertTrue(has_company_permission(self.user,self.a.pk,'tasks','view',self.a2.pk))
  self.assertTrue(has_company_permission(self.user,self.b.pk,'assets','view',self.b1.pk))
  self.assertFalse(has_company_permission(self.user,self.b.pk,'tickets','reply',self.b1.pk))
 def test_target_company_membership_is_required_and_assignment_expiry_applies(self):
  self.save([self.grant(self.b,self.b1,'tickets','view')])
  self.mb.active=False;self.mb.save()
  self.assertFalse(has_any_permission(self.user,self.b.pk,'tickets','view'))
  self.mb.active=True;self.mb.save()
  self.assertTrue(has_any_permission(self.user,self.b.pk,'tickets','view'))
  self.assignment.expires_at=timezone.now()-timedelta(seconds=1);self.assignment.save()
  self.assertFalse(has_any_permission(self.user,self.b.pk,'tickets','view'))
 def test_assignment_branch_caps_explicit_tree_grants(self):
  self.save([self.grant(self.a,self.a1,'tickets','view'),self.grant(self.a,self.a2,'tickets','view'),self.grant(self.b,self.b1,'tickets','view')])
  self.assignment.branch=self.a1;self.assignment.save()
  self.assertTrue(has_company_permission(self.user,self.a.pk,'tickets','view',self.a1.pk))
  self.assertFalse(has_company_permission(self.user,self.a.pk,'tickets','view',self.a2.pk))
  self.assertFalse(has_company_permission(self.user,self.b.pk,'tickets','view',self.b1.pk))
 def test_company_wide_grant_is_inherited_in_branches(self):
  self.save([self.grant(self.a,None,'tickets','view')])
  for branch in (self.a1,self.a2,None):self.assertTrue(has_company_permission(self.user,self.a.pk,'tickets','view',getattr(branch,'pk',None)))
  self.assertFalse(has_any_permission(self.user,self.b.pk,'tickets','view'))
 def test_view_all_requires_view_in_same_scope(self):
  r=self.save([self.grant(self.a,self.a1,'tickets','view'),self.grant(self.a,self.a2,'tickets','view_all')])
  self.assertEqual(r.status_code,400);self.assertEqual(self.role.grants.count(),0)
 def test_foreign_branch_rejected_atomically(self):
  self.save([self.grant(self.a,self.a1,'tickets','view')])
  r=self.save([self.grant(self.a,self.b1,'tickets','reply')])
  self.assertEqual(r.status_code,400);self.assertEqual(self.role.grants.count(),1)
 def test_revision_changes_when_scope_changes_and_stale_save_rejected(self):
  self.save([self.grant(self.a,self.a1,'tickets','view')])
  old=self.client.get(self.url).data
  self.save([self.grant(self.a,self.a2,'tickets','view')])
  newer=self.client.get(self.url).data
  self.assertNotEqual(old['revision'],newer['revision'])
  r=self.client.put(self.url,{'scope':'organization','revision':old['revision'],'grants':[]},format='json')
  self.assertEqual(r.status_code,409)
 def test_branch_users_and_memberships_are_scoped(self):
  other=User.objects.create_user(username='other-branch-user')
  Membership.objects.create(user=other,company=self.a,branch=self.a2)
  self.save([self.grant(self.a,self.a1,'users','view'),self.grant(self.a,self.a1,'users','create'),self.grant(self.a,self.a1,'users','edit'),self.grant(self.a,self.a1,'users','delete')])
  self.client.force_authenticate(self.user)
  for endpoint in ('users','memberships'):
   r=self.client.get('/api/'+endpoint+'/'+self.q)
   self.assertEqual(r.status_code,200,r.data);self.assertEqual(r.data['count'],1)
  self.assertEqual(self.client.get('/api/users/'+str(other.pk)+'/'+self.q).status_code,404)
  r=self.client.post('/api/users/'+self.q,{'username':'created-in-branch','password':'Secure-Test-Account-2026!','branch':str(self.a1.pk)},format='json')
  self.assertEqual(r.status_code,201,r.data)
  self.assertEqual(User.objects.get(username='created-in-branch').memberships.get().branch_id,self.a1.pk)
  r=self.client.post('/api/users/'+self.q,{'username':'outside-branch','password':'Secure-Test-Account-2026!','branch':str(self.a2.pk)},format='json')
  self.assertEqual(r.status_code,403)
  self.assertFalse(User.objects.filter(username='outside-branch').exists())
  self.assertEqual(self.client.delete('/api/users/'+str(other.pk)+'/'+self.q).status_code,404)
 def test_branch_user_manager_cannot_move_membership_or_grant_company_admin(self):
  self.save([self.grant(self.a,self.a1,'users','view'),self.grant(self.a,self.a1,'users','edit'),self.grant(self.a,self.a1,'users','manage')])
  self.client.force_authenticate(self.user)
  url='/api/memberships/'+str(self.ma.pk)+'/'+self.q
  for data in ({'branch':str(self.a2.pk)},{'is_company_admin':True}):
   self.assertEqual(self.client.patch(url,data,format='json').status_code,403)
  self.ma.refresh_from_db();self.assertFalse(self.ma.is_company_admin);self.assertEqual(self.ma.branch_id,self.a1.pk)
 def test_branch_roles_names_and_metadata_are_independent(self):
  r1=Role.objects.create(company=self.a,branch=self.a1,name='Helpdesk')
  Role.objects.create(company=self.a,branch=self.a2,name='Helpdesk')
  self.save([self.grant(self.a,self.a1,'roles','view'),self.grant(self.a,self.a1,'roles','create')])
  self.client.force_authenticate(self.user)
  r=self.client.get('/api/roles/'+self.q)
  self.assertEqual(r.status_code,200,r.data);self.assertEqual([r['id'] for r in r.data['results']],[str(r1.pk)])
  r=self.client.post('/api/roles/'+self.q,{'name':'Local role','branch':str(self.a1.pk)},format='json')
  self.assertEqual(r.status_code,201,r.data)
  self.assertEqual(self.client.post('/api/roles/'+self.q,{'name':'Foreign role','branch':str(self.a2.pk)},format='json').status_code,403)
 def test_branch_report_does_not_leak_global_or_other_branch_logs(self):
  self.save([self.grant(self.a,self.a1,'reports','view')])
  for branch in (self.a1,self.a2,None):AuditLog.objects.create(company=self.a,branch=branch,actor=self.admin,module='tickets',action='check')
  self.client.force_authenticate(self.user)
  r=self.client.get('/api/dashboard/'+self.q)
  self.assertEqual(len(r.data['activity']),1)
 def test_new_branch_tickets_and_other_company_assets_are_actually_filtered(self):
  self.save([self.grant(self.a,self.a1,'tickets','view'),self.grant(self.a,self.a1,'tickets','view_all'),self.grant(self.b,self.b1,'assets','view')])
  for branch in (self.a1,self.a2):Ticket.objects.create(company=self.a,branch=branch,title='Scoped',created_by=self.admin)
  asset=Asset.objects.create(company=self.b,branch=self.b1,name='Remote',kind='server')
  Asset.objects.create(company=self.b,name='Global',kind='server')
  self.client.force_authenticate(self.user)
  self.assertEqual(self.client.get('/api/tickets/'+self.q).data['count'],1)
  r=self.client.get('/api/assets/?company='+str(self.b.pk));self.assertEqual([r['id'] for r in r.data['results']],[str(asset.pk)])
 def test_regular_user_cannot_write_tree(self):
  PermissionGrant.objects.create(role=self.role,module='roles',action='view')
  self.client.force_authenticate(self.user)
  snapshot=self.client.get(self.url)
  r=self.client.put(self.url,{'scope':'organization','revision':snapshot.data['revision'],'grants':[]},format='json')
  self.assertEqual(r.status_code,403)

 def test_branch_activation_needs_manage_and_does_not_disable_shared_account(self):
  target=User.objects.create_user(username='activate-branch-member')
  member=Membership.objects.create(user=target,company=self.a,branch=self.a1)
  self.save([self.grant(self.a,self.a1,'users','view'),self.grant(self.a,self.a1,'users','edit')])
  self.client.force_authenticate(self.user)
  url='/api/memberships/'+str(member.pk)+'/'+self.q
  self.assertEqual(self.client.patch(url,{'active':False},format='json').status_code,403)
  self.client.force_authenticate(self.admin)
  self.save([self.grant(self.a,self.a1,'users','view'),self.grant(self.a,self.a1,'users','edit'),self.grant(self.a,self.a1,'users','manage')])
  self.client.force_authenticate(self.user)
  self.assertEqual(self.client.patch(url,{'active':False},format='json').status_code,200)
  member.refresh_from_db();target.refresh_from_db()
  self.assertFalse(member.active);self.assertTrue(target.is_active)

 def test_duplicate_legacy_grant_returns_validation_error(self):
  url='/api/roles/'+str(self.role.pk)+'/grants/'+self.q
  payload={'module':'tickets','action':'view'}
  self.assertEqual(self.client.post(url,payload,format='json').status_code,201)
  self.assertEqual(self.client.post(url,payload,format='json').status_code,400)
  self.assertEqual(self.role.grants.count(),1)
