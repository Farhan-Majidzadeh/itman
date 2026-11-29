from rest_framework.test import APIClient
from django.test import TestCase
from . import test_vault as fixture
from .models import *

class VaultSharingTests(TestCase):
 setUp=fixture.VaultTests.setUp
 grant=fixture.VaultTests.grant
 url=fixture.VaultTests.url
 def make_private(self,users,password=True):
  self.row.visibility='selected';self.row.share_password=password;self.row.save();self.row.viewers.set(users)
 def test_custom_type_create_and_apply(self):
  r=self.client.post('/api/credential-types/'+self.q,{'name':'مجازی‌سازی'},format='json');self.assertEqual(r.status_code,201,r.data)
  saved=self.client.patch(self.url(),{'credential_type':r.data['id'],'expected_revision':1},format='json')
  self.assertEqual(saved.status_code,200,saved.data);self.assertEqual(saved.data['kind_name'],'مجازی‌سازی')
  self.assertEqual(self.client.get('/api/credentials/'+self.q+'&credential_type='+str(r.data['id'])).data['count'],1)
 def test_custom_type_duplicate_and_tenant_validation(self):
  r=self.client.post('/api/credential-types/'+self.q,{'name':'VPN'},format='json');self.assertEqual(r.status_code,201)
  self.assertEqual(self.client.post('/api/credential-types/'+self.q,{'name':'VPN'},format='json').status_code,400)
  foreign=CredentialType.objects.create(company=self.b,name='Foreign')
  self.assertEqual(self.client.patch(self.url(),{'credential_type':str(foreign.pk),'expected_revision':1},format='json').status_code,400)
 def test_type_management_needs_company_permission(self):
  self.client.force_authenticate(self.editor)
  self.assertEqual(self.client.post('/api/credential-types/'+self.q,{'name':'No'},format='json').status_code,403)
 def test_deactivated_type_keeps_existing_records_readable(self):
  kind=CredentialType.objects.create(company=self.a,name='Legacy')
  self.row.credential_type=kind;self.row.save();kind.active=False;kind.save()
  self.assertEqual(self.client.get(self.url()).data['kind_name'],'Legacy')
  self.assertEqual(self.client.patch(self.url(),{'notes':'Updated','credential_type':str(kind.pk),'expected_revision':1},format='json').status_code,200)
  self.assertEqual(self.client.post('/api/credentials/'+self.q,{'title':'No','password':'dummy','credential_type':str(kind.pk)},format='json').status_code,400)
 def test_selected_user_sees_only_shared_record_without_vault_role(self):
  direct=User.objects.create_user(username='direct-recipient');Membership.objects.create(user=direct,company=self.a,branch=self.a2)
  self.make_private([direct])
  self.client.force_authenticate(direct)
  self.assertEqual(self.client.get('/api/credentials/'+self.q).data['count'],1)
  self.assertEqual(self.client.post(self.url('reveal/'),{},format='json').status_code,200)
  dash=self.client.get('/api/dashboard/'+self.q)
  self.assertIn('view',dash.data['permissions']['vault']);self.assertEqual(dash.data['counts']['vault'],1)
  self.assertEqual(self.client.get('/api/vault-options/'+self.q).status_code,200)
  self.assertEqual(self.client.patch(self.url(),{'title':'No','expected_revision':1},format='json').status_code,403)
 def test_unselected_role_reader_is_excluded_from_private_record(self):
  self.make_private([self.viewer])
  self.client.force_authenticate(self.reader)
  self.assertEqual(self.client.get('/api/credentials/'+self.q).data['count'],0)
  for suffix in ('','history/'):self.assertEqual(self.client.get(self.url(suffix)).status_code,404)
  self.assertEqual(self.client.post(self.url('reveal/'),{},format='json').status_code,404)
  self.assertEqual(self.client.get('/api/dashboard/'+self.q).data['counts']['vault'],0)
 def test_metadata_only_share_does_not_reveal_password(self):
  self.make_private([self.reader],False);self.client.force_authenticate(self.reader)
  self.assertEqual(self.client.get(self.url()).status_code,200)
  self.assertFalse(self.client.get(self.url()).data['capabilities']['reveal'])
  self.assertEqual(self.client.post(self.url('reveal/'),{},format='json').status_code,403)
 def test_share_can_be_revoked_immediately(self):
  self.make_private([self.viewer,self.reader])
  r=self.client.patch(self.url(),{'viewers':[str(self.viewer.pk)],'expected_revision':1},format='json');self.assertEqual(r.status_code,200,r.data)
  self.client.force_authenticate(self.reader);self.assertEqual(self.client.get(self.url()).status_code,404)
  self.assertTrue(AuditLog.objects.filter(module='vault',action='sharing_change').exists())
 def test_role_editor_cannot_change_access_list(self):
  self.client.force_authenticate(self.editor)
  r=self.client.patch(self.url(),{'visibility':'selected','viewers':[str(self.editor.pk)],'expected_revision':1},format='json')
  self.assertEqual(r.status_code,403);self.row.refresh_from_db();self.assertEqual(self.row.visibility,'roles')
 def test_private_editor_cannot_enable_secret_or_return_to_roles(self):
  PermissionGrant.objects.create(role=self.er,company=self.a,branch=self.a1,module='vault',action='share')
  self.make_private([self.editor],False);self.client.force_authenticate(self.editor)
  for fields in ({'share_password':True},{'visibility':'roles'}):
   fields['expected_revision']=1
   self.assertEqual(self.client.patch(self.url(),fields,format='json').status_code,403)
 def test_selected_user_must_be_active_company_member(self):
  outsider=User.objects.create_user(username='outside-recipient');Membership.objects.create(user=outsider,company=self.b)
  r=self.client.patch(self.url(),{'visibility':'selected','viewers':[str(outsider.pk)],'expected_revision':1},format='json')
  self.assertEqual(r.status_code,400)
  self.make_private([self.reader]);self.reader.memberships.update(active=False);self.client.force_authenticate(self.reader)
  self.assertEqual(self.client.get(self.url()).status_code,403)
 def test_empty_selection_rejected_and_admin_can_manage_private_record(self):
  self.assertEqual(self.client.patch(self.url(),{'visibility':'selected','viewers':[],'expected_revision':1},format='json').status_code,400)
  self.make_private([self.viewer],False)
  self.assertEqual(self.client.get(self.url()).status_code,200)
  self.assertEqual(self.client.post(self.url('reveal/'),{},format='json').status_code,200)
 def test_all_user_options_have_eligibility_without_secret_data(self):
  outsider=User.objects.create_user(username='visible-outside-user')
  response=self.client.get('/api/vault-options/'+self.q)
  user=next(u for u in response.data['users'] if u['id']==str(outsider.pk))
  self.assertFalse(user['eligible']);self.assertNotIn('password',user)
 def test_share_permission_tree_requires_source_read_permission(self):
  url='/api/roles/'+str(self.er.pk)+'/permissions/'+self.q;snapshot=self.client.get(url).data
  response=self.client.put(url,{'revision':snapshot['revision'],'scope':'organization','grants':[{'company':str(self.a.pk),'branch':str(self.a1.pk),'module':'vault','action':'share'}]},format='json')
  self.assertEqual(response.status_code,400)
 def test_inactive_existing_recipient_can_be_kept_without_new_grant(self):
  self.make_private([self.reader]);self.reader.is_active=False;self.reader.save()
  r=self.client.patch(self.url(),{'notes':'Keep audit','viewers':[str(self.reader.pk)],'expected_revision':1},format='json')
  self.assertEqual(r.status_code,200,r.data)
  self.client.force_authenticate(self.reader);self.assertEqual(self.client.get(self.url()).status_code,403)
