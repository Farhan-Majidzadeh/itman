import json,tempfile,shutil
from pathlib import Path
from cryptography.fernet import Fernet
from django.test import TestCase,override_settings
from django.core import serializers as django_serializers
from rest_framework.test import APIClient
from .models import *
from .vault import encrypt_password,decrypt_password

class VaultTests(TestCase):
 def setUp(self):
  self.temp=Path(tempfile.mkdtemp(prefix='itman-vault-test-'));self.addCleanup(shutil.rmtree,self.temp)
  self.key=self.temp/'key';self.key.write_bytes(Fernet.generate_key());self.key.chmod(0o600)
  self.override=override_settings(ITMAN_VAULT_KEY_FILE=self.key);self.override.enable();self.addCleanup(self.override.disable)
  self.a=Company.objects.create(name='Vault A',code='vault-a');self.b=Company.objects.create(name='Vault B',code='vault-b')
  self.a1=Branch.objects.create(company=self.a,name='Tehran',code='tehran');self.a2=Branch.objects.create(company=self.a,name='Mashhad',code='mashhad');self.b1=Branch.objects.create(company=self.b,name='Other',code='other')
  self.admin=User.objects.create_superuser(username='vault-admin')
  self.viewer=User.objects.create_user(username='vault-viewer');self.reader=User.objects.create_user(username='vault-reader');self.editor=User.objects.create_user(username='vault-editor')
  for user in (self.viewer,self.reader,self.editor):Membership.objects.create(user=user,company=self.a,branch=self.a1)
  self.vr=self.grant(self.viewer,'Viewer',self.a1,['view'])
  self.rr=self.grant(self.reader,'Reader',self.a1,['view','reveal'])
  self.er=self.grant(self.editor,'Editor',self.a1,['view','edit','create','delete'])
  for action in ('view','edit'):PermissionGrant.objects.create(role=self.er,company=self.a,branch=self.a2,module='vault',action=action)
  self.client=APIClient();self.client.force_authenticate(self.admin)
  self.q='?company='+str(self.a.pk)
  self.secret='Synthetic-Vault-Test-Secret!'
  self.row=LoginCredential.objects.create(company=self.a,branch=self.a1,title='Firewall',username='operator',address='https://firewall.example',encrypted_password=encrypt_password(self.secret),created_by=self.admin,updated_by=self.admin)
 def grant(self,user,name,branch,actions):
  role=Role.objects.create(company=self.a,name=name)
  for action in actions:PermissionGrant.objects.create(role=role,company=self.a,branch=branch,module='vault',action=action)
  RoleAssignment.objects.create(role=role,membership=user.memberships.get(company=self.a));return role
 def url(self,suffix='',row=None):return '/api/credentials/'+str((row or self.row).pk)+'/'+suffix+self.q
 def test_encrypted_at_rest_and_not_in_normal_responses(self):
  self.assertNotIn(self.secret,self.row.encrypted_password)
  self.assertEqual(decrypt_password(self.row.encrypted_password),self.secret)
  self.assertNotIn(self.secret,django_serializers.serialize('json',LoginCredential.objects.all()))
  for url in ('/api/credentials/'+self.q,self.url()):
   r=self.client.get(url);self.assertEqual(r.status_code,200)
   body=json.dumps(r.data,default=str);self.assertNotIn(self.secret,body);self.assertNotIn('encrypted_password',body);self.assertNotIn('"password"',body)
   self.assertIn('no-store',r['Cache-Control'])
 def test_create_encrypts_and_response_excludes_password(self):
  self.client.force_authenticate(self.editor)
  r=self.client.post('/api/credentials/'+self.q,{'title':'Server','branch':str(self.a1.pk),'password':'Another-synthetic-secret'},format='json')
  self.assertEqual(r.status_code,201,r.data);self.assertNotIn('password',r.data)
  row=LoginCredential.objects.get(pk=r.data['id']);self.assertEqual(decrypt_password(row.encrypted_password),'Another-synthetic-secret')
 def test_metadata_view_does_not_allow_reveal_or_copy(self):
  self.client.force_authenticate(self.viewer)
  self.assertEqual(self.client.get(self.url()).status_code,200)
  for purpose in ('view','copy'):self.assertEqual(self.client.post(self.url('reveal/'),{'purpose':purpose},format='json').status_code,403)
  self.assertFalse(AuditLog.objects.filter(module='vault',action__in=['reveal','copy']).exists())
 def test_reveal_and_copy_are_post_audited_and_no_store(self):
  self.client.force_authenticate(self.reader)
  self.assertEqual(self.client.get(self.url('reveal/')).status_code,405)
  for purpose,event in (('view','reveal'),('copy','copy')):
   r=self.client.post(self.url('reveal/'),{'purpose':purpose},format='json')
   self.assertEqual(r.status_code,200,r.data);self.assertEqual(r.data['password'],self.secret);self.assertIn('no-store',r['Cache-Control'])
   log=AuditLog.objects.get(module='vault',action=event);self.assertEqual(log.branch_id,self.a1.pk);self.assertEqual(log.detail,'')
  self.assertNotIn(self.secret,django_serializers.serialize('json',AuditLog.objects.all()))
 def test_company_and_branch_isolation_for_all_actions(self):
  foreign=LoginCredential.objects.create(company=self.a,branch=self.a2,title='Other branch',encrypted_password=encrypt_password('dummy'),created_by=self.admin,updated_by=self.admin)
  self.client.force_authenticate(self.reader)
  self.assertEqual(self.client.get('/api/credentials/'+self.q).data['count'],1)
  for suffix in ('','history/'):
   self.assertEqual(self.client.get(self.url(suffix,row=foreign)).status_code,404)
  self.assertEqual(self.client.post(self.url('reveal/',row=foreign),{},format='json').status_code,404)
  self.assertEqual(self.client.get('/api/credentials/?company='+str(self.b.pk)).status_code,403)
 def test_creation_and_branch_change_are_permission_checked(self):
  self.client.force_authenticate(self.editor)
  self.assertEqual(self.client.post('/api/credentials/'+self.q,{'title':'Invalid','branch':str(self.a2.pk),'password':'dummy'},format='json').status_code,403)
  self.assertEqual(self.client.patch(self.url(),{'branch':str(self.a2.pk),'expected_revision':1},format='json').status_code,403)
  self.row.refresh_from_db();self.assertEqual(self.row.branch_id,self.a1.pk)
 def test_foreign_branch_invalid(self):
  r=self.client.post('/api/credentials/'+self.q,{'title':'Invalid','branch':str(self.b1.pk),'password':'dummy'},format='json')
  self.assertEqual(r.status_code,400)
 def test_metadata_edit_preserves_cipher_and_password_edit_changes_it(self):
  self.client.force_authenticate(self.editor);cipher=self.row.encrypted_password
  r=self.client.patch(self.url(),{'title':'Renamed','expected_revision':1},format='json');self.assertEqual(r.status_code,200,r.data)
  self.row.refresh_from_db();self.assertEqual(self.row.encrypted_password,cipher);self.assertEqual(self.row.revision,2)
  r=self.client.patch(self.url(),{'password':'New-synthetic-secret','expected_revision':2},format='json');self.assertEqual(r.status_code,200,r.data)
  self.row.refresh_from_db();self.assertEqual(decrypt_password(self.row.encrypted_password),'New-synthetic-secret')
  self.assertTrue(AuditLog.objects.filter(module='vault',action='password_change').exists())
  self.assertNotIn('New-synthetic-secret',django_serializers.serialize('json',AuditLog.objects.all()))
 def test_edit_and_reveal_permissions_are_independent(self):
  self.client.force_authenticate(self.reader)
  self.assertEqual(self.client.patch(self.url(),{'title':'No','expected_revision':1},format='json').status_code,403)
  self.client.force_authenticate(self.editor)
  self.assertEqual(self.client.post(self.url('reveal/'),{},format='json').status_code,403)
 def test_revision_prevents_lost_update(self):
  self.client.patch(self.url(),{'title':'First','expected_revision':1},format='json')
  self.assertEqual(self.client.patch(self.url(),{'title':'Lost','expected_revision':1},format='json').status_code,409)
  self.assertEqual(self.client.patch(self.url(),{'title':'Missing'},format='json').status_code,400)
  self.row.refresh_from_db();self.assertEqual(self.row.title,'First')
 def test_archive_retains_encrypted_record_and_blocks_reveal(self):
  self.client.force_authenticate(self.editor)
  self.assertEqual(self.client.delete(self.url()).status_code,204)
  self.row.refresh_from_db();self.assertTrue(self.row.archived);self.assertEqual(decrypt_password(self.row.encrypted_password),self.secret)
  self.assertEqual(self.client.get(self.url()).status_code,404)
  self.assertEqual(self.client.post(self.url('reveal/'),{},format='json').status_code,404)
 def test_missing_invalid_and_wrong_key_fail_closed(self):
  self.client.force_authenticate(self.reader)
  for value in (None,b'invalid',Fernet.generate_key()):
   if value is None:self.key.unlink()
   else:self.key.write_bytes(value)
   r=self.client.post(self.url('reveal/'),{},format='json');self.assertEqual(r.status_code,503)
   self.assertNotIn(self.secret,str(r.data))
 def test_creation_without_key_does_not_save_plaintext_or_partial_record(self):
  self.key.unlink();before=LoginCredential.objects.count()
  r=self.client.post('/api/credentials/'+self.q,{'title':'Missing key','password':'dummy'},format='json')
  self.assertEqual(r.status_code,503);self.assertEqual(LoginCredential.objects.count(),before)
 def test_validation_blank_missing_long_secrets_and_address_embedded_credentials(self):
  for password in (None,'','x'*4097):
   data={'title':'Invalid'}
   if password is not None:data['password']=password
   self.assertEqual(self.client.post('/api/credentials/'+self.q,data,format='json').status_code,400)
  self.assertEqual(self.client.post('/api/credentials/'+self.q,{'title':'Invalid','password':'dummy','address':'https://user:secret@example.com'},format='json').status_code,400)
 def test_options_and_capabilities_are_scoped(self):
  self.client.force_authenticate(self.viewer)
  r=self.client.get('/api/vault-options/'+self.q);self.assertEqual([str(b['id']) for b in r.data['branches']],[str(self.a1.pk)])
  self.assertFalse(r.data['company_create']);self.assertFalse(self.client.get(self.url()).data['capabilities']['reveal'])
 def test_no_active_membership_or_expired_role_no_access(self):
  self.reader.memberships.update(active=False);self.client.force_authenticate(self.reader)
  self.assertEqual(self.client.post(self.url('reveal/'),{},format='json').status_code,403)
 def test_history_and_dashboard_do_not_expose_secrets(self):
  self.client.post(self.url('reveal/'),{},format='json')
  self.client.force_authenticate(self.viewer)
  self.assertNotIn(self.secret,str(self.client.get(self.url('history/')).data))
  r=self.client.get('/api/dashboard/'+self.q);self.assertEqual(r.data['counts']['vault'],1);self.assertNotIn('reveal',r.data['permissions']['vault'])
 def test_permission_tree_requires_view_for_reveal(self):
  url='/api/roles/'+str(self.vr.pk)+'/permissions/'+self.q;snapshot=self.client.get(url).data
  r=self.client.put(url,{'scope':'organization','revision':snapshot['revision'],'grants':[{'company':str(self.a.pk),'branch':str(self.a1.pk),'module':'vault','action':'reveal'}]},format='json')
  self.assertEqual(r.status_code,400)
 def test_anonymous_no_access(self):
  self.client.force_authenticate(None)
  self.assertEqual(self.client.get('/api/credentials/'+self.q).status_code,403)
  self.assertEqual(self.client.post(self.url('reveal/'),{},format='json').status_code,403)
 def test_session_reveal_requires_csrf(self):
  self.reader.set_password('Synthetic-session-password-2026');self.reader.save()
  client=APIClient(enforce_csrf_checks=True)
  self.assertTrue(client.login(username=self.reader.username,password='Synthetic-session-password-2026'))
  self.assertEqual(client.post(self.url('reveal/'),{},format='json',secure=True).status_code,403)
