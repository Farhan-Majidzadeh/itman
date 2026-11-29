import shutil
import tempfile
from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from .models import *

class TicketingTests(TestCase):
 def setUp(self):
  self.media = tempfile.mkdtemp(prefix="itman-attachments-")
  self.override = override_settings(MEDIA_ROOT=self.media)
  self.override.enable()
  self.addCleanup(self.override.disable)
  self.addCleanup(shutil.rmtree, self.media, True)
  self.a = Company.objects.create(name="شرکت یک", code="one")
  self.b = Company.objects.create(name="شرکت دو", code="two")
  self.admin = User.objects.create_superuser(username="root-test", password="A-strong-test-password")
  self.employee = User.objects.create_user(username="employee")
  self.support = User.objects.create_user(username="support")
  self.other = User.objects.create_user(username="other")
  for user in (self.employee, self.support, self.other):
   Membership.objects.create(company=self.a, user=user)
  self.employee_role = self.grant(self.employee, "Employee", ["view", "create", "reply", "close"])
  self.support_role = self.grant(self.support, "Support", ["view", "edit", "reply", "assign", "priority", "close"])
  self.other_role = self.grant(self.other, "Other", ["view", "reply"])
  self.category = TicketCategory.objects.create(company=self.a, name="مشکلات ویندوزی", default_assignee=self.support)
  self.client = APIClient()
  self.client.force_authenticate(self.admin)
  self.q = "?company=" + str(self.a.pk)
 def grant(self, user, name, actions):
  role = Role.objects.create(company=self.a, name=name)
  for action in actions:
   PermissionGrant.objects.create(role=role, module="tickets", action=action)
  RoleAssignment.objects.create(role=role, membership=user.memberships.get(company=self.a))
  return role
 def create(self, user=None, **fields):
  self.client.force_authenticate(user or self.employee)
  data = {"title": "Windows error", "category": str(self.category.pk)}
  data.update(fields)
  response = self.client.post("/api/tickets/" + self.q, data, format="json")
  self.assertEqual(response.status_code, 201, response.data)
  return Ticket.objects.get(pk=response.data["id"])
 def url(self, ticket, suffix=""):
  return "/api/tickets/" + str(ticket.pk) + "/" + suffix + self.q
 def test_category_routes_to_support_inbox(self):
  ticket = self.create()
  self.assertEqual(ticket.assignee_id, self.support.pk)
  self.client.force_authenticate(self.support)
  response = self.client.get("/api/tickets/" + self.q + "&inbox=1")
  self.assertEqual(response.data["count"], 1)
  self.assertEqual(response.data["results"][0]["id"], str(ticket.pk))
 def test_unrelated_employee_cannot_list_read_reply_or_history(self):
  ticket = self.create()
  self.client.force_authenticate(self.other)
  self.assertEqual(self.client.get("/api/tickets/" + self.q).data["count"], 0)
  for suffix in ("", "messages/", "history/"):
   self.assertEqual(self.client.get(self.url(ticket, suffix)).status_code, 404)
  self.assertEqual(self.client.post(self.url(ticket, "messages/"), {"body": "intrusion"}, format="json").status_code, 404)
 def test_view_all_does_not_bypass_company(self):
  self.create()
  PermissionGrant.objects.create(role=self.other_role, module="tickets", action="view_all")
  self.client.force_authenticate(self.other)
  self.assertEqual(self.client.get("/api/tickets/" + self.q).data["count"], 1)
  self.assertEqual(self.client.get("/api/tickets/?company=" + str(self.b.pk)).status_code, 403)
 def test_category_from_other_company_rejected(self):
  foreign = TicketCategory.objects.create(company=self.b, name="foreign")
  self.client.force_authenticate(self.employee)
  r = self.client.post("/api/tickets/" + self.q, {"title": "bad", "category": str(foreign.pk)}, format="json")
  self.assertEqual(r.status_code, 400)
 def test_employee_cannot_override_routing(self):
  self.client.force_authenticate(self.employee)
  r = self.client.post("/api/tickets/" + self.q, {"title": "bad", "category": str(self.category.pk), "assignee": str(self.other.pk)}, format="json")
  self.assertEqual(r.status_code, 403)
 def test_inactive_handler_rejected(self):
  self.support.is_active = False; self.support.save()
  self.client.force_authenticate(self.employee)
  r = self.client.post("/api/tickets/" + self.q, {"title": "bad", "category": str(self.category.pk)}, format="json")
  self.assertEqual(r.status_code, 400)
 def test_category_requires_qualified_handler(self):
  outsider = User.objects.create_user(username="outsider")
  Membership.objects.create(company=self.b, user=outsider)
  r = self.client.post("/api/ticket-categories/" + self.q, {"name": "invalid", "default_assignee": str(outsider.pk)}, format="json")
  self.assertEqual(r.status_code, 400)
 def test_employee_cannot_manage_categories(self):
  self.client.force_authenticate(self.employee)
  r = self.client.post("/api/ticket-categories/" + self.q, {"name": "not allowed"}, format="json")
  self.assertEqual(r.status_code, 403)
 def test_employee_options_without_users_permission(self):
  self.client.force_authenticate(self.employee)
  r = self.client.get("/api/ticket-options/" + self.q)
  self.assertEqual(r.status_code, 200)
  self.assertEqual(len(r.data["categories"]), 1)
  self.assertEqual(r.data["staff"], [])
 def test_routing_change_does_not_reassign_old_tickets(self):
  ticket = self.create()
  self.client.force_authenticate(self.admin)
  self.client.patch("/api/ticket-categories/" + str(self.category.pk) + "/" + self.q, {"default_assignee": str(self.other.pk)}, format="json")
  ticket.refresh_from_db()
  self.assertEqual(ticket.assignee_id, self.support.pk)
  newer = self.create()
  self.assertEqual(newer.assignee_id, self.other.pk)
 def test_chat_upload_and_private_download(self):
  ticket = self.create()
  file = SimpleUploadedFile("report.txt", b"Windows diagnostic", content_type="text/plain")
  r = self.client.post(self.url(ticket, "messages/"), {"body": "Please check", "files": file}, format="multipart")
  self.assertEqual(r.status_code, 201, r.data)
  a = r.data["attachments"][0]
  self.assertNotIn("file", a)
  self.assertNotIn("private-media", a["download_url"])
  self.client.force_authenticate(self.support)
  download = self.client.get(a["download_url"])
  self.assertEqual(download.status_code, 200)
  self.assertEqual(b"".join(download.streaming_content), b"Windows diagnostic")
  self.assertIn("attachment", download["Content-Disposition"])
  self.client.force_authenticate(self.other)
  self.assertEqual(self.client.get(a["download_url"]).status_code, 404)
  self.client.force_authenticate(None)
  self.assertEqual(self.client.get(a["download_url"]).status_code, 403)
 def test_foreign_ticket_attachment_id_rejected(self):
  first = self.create()
  r = self.client.post(self.url(first, "messages/"), {"files": SimpleUploadedFile("a.txt", b"text")}, format="multipart")
  a = r.data["attachments"][0]["id"]
  second = self.create()
  self.assertEqual(self.client.get(self.url(second, "attachments/" + a + "/download/")).status_code, 404)
 def test_executable_and_fake_pdf_rejected(self):
  ticket = self.create()
  for name in ("script.html", "payload.exe", "fake.pdf", "vector.svg"):
   r = self.client.post(self.url(ticket, "messages/"), {"files": SimpleUploadedFile(name, b"<script>alert(1)</script>")}, format="multipart")
   self.assertEqual(r.status_code, 400, name)
  self.assertEqual(TicketAttachment.objects.count(), 0)
 def test_oversized_and_too_many_files_rejected(self):
  ticket = self.create()
  r = self.client.post(self.url(ticket, "messages/"), {"files": SimpleUploadedFile("large.txt", b"x" * (10 * 1024 * 1024 + 1))}, format="multipart")
  self.assertEqual(r.status_code, 400)
  r = self.client.post(self.url(ticket, "messages/"), {"files": [SimpleUploadedFile(f"{i}.txt", b"text") for i in range(6)]}, format="multipart")
  self.assertEqual(r.status_code, 400)
 def test_empty_message_rejected(self):
  ticket = self.create()
  self.assertEqual(self.client.post(self.url(ticket, "messages/"), {"body": " "}, format="json").status_code, 400)
 def test_close_history_and_reopen(self):
  ticket = self.create()
  self.assertEqual(self.client.patch(self.url(ticket), {"status": "closed"}, format="json").status_code, 200)
  self.assertEqual(self.client.post(self.url(ticket, "messages/"), {"body": "no"}, format="json").status_code, 400)
  self.assertEqual(self.client.patch(self.url(ticket), {"status": "open"}, format="json").status_code, 200)
  self.assertEqual(self.client.post(self.url(ticket, "messages/"), {"body": "yes"}, format="json").status_code, 201)
  history = self.client.get(self.url(ticket, "history/"))
  self.assertTrue(any(e["changes"].get("status", {}).get("to") == "closed" for e in history.data))
 def test_priority_and_assignment_are_separate_permissions(self):
  ticket = self.create()
  self.assertEqual(self.client.patch(self.url(ticket), {"priority": "urgent"}, format="json").status_code, 403)
  self.assertEqual(self.client.patch(self.url(ticket), {"assignee": str(self.other.pk)}, format="json").status_code, 403)
  self.client.force_authenticate(self.support)
  self.assertEqual(self.client.patch(self.url(ticket), {"priority": "urgent"}, format="json").status_code, 200)
 def test_close_needs_close_permission(self):
  ticket = self.create()
  PermissionGrant.objects.filter(role=self.employee_role, module="tickets", action="close").delete()
  self.assertEqual(self.client.patch(self.url(ticket), {"status": "closed"}, format="json").status_code, 403)
 def test_revision_prevents_lost_update(self):
  ticket = self.create()
  self.client.force_authenticate(self.support)
  self.assertEqual(self.client.patch(self.url(ticket), {"priority": "high", "expected_revision": 1}, format="json").status_code, 200)
  self.assertEqual(self.client.patch(self.url(ticket), {"priority": "urgent", "expected_revision": 1}, format="json").status_code, 400)
  ticket.refresh_from_db();self.assertEqual(ticket.priority, "high")
 def test_archive_keeps_data(self):
  ticket = self.create()
  self.client.force_authenticate(self.admin)
  self.assertEqual(self.client.delete(self.url(ticket)).status_code, 204)
  ticket.refresh_from_db();self.assertTrue(ticket.archived)
  self.assertEqual(self.client.get(self.url(ticket)).status_code, 404)
  self.assertEqual(ticket.events.filter(action="archive").count(), 1)
 def test_dashboard_does_not_leak_unrelated_counts(self):
  self.create()
  self.client.force_authenticate(self.other)
  r = self.client.get("/api/dashboard/" + self.q)
  self.assertEqual(r.data["counts"]["tickets"], 0)
 def test_expired_assignment_cannot_use_another_members_assignment(self):
  assignment = self.employee.memberships.get(company=self.a).assignments.get(role=self.employee_role)
  assignment.expires_at = timezone.now() - timedelta(seconds=1);assignment.save()
  RoleAssignment.objects.create(role=self.employee_role, membership=self.other.memberships.get(company=self.a))
  self.client.force_authenticate(self.employee)
  self.assertEqual(self.client.get("/api/tickets/" + self.q).status_code, 403)
 def test_role_tree_atomic_save_and_stale_revision(self):
  url = "/api/roles/" + str(self.employee_role.pk) + "/permissions/" + self.q
  snapshot = self.client.get(url)
  self.assertEqual(snapshot.status_code, 200)
  payload = {"revision": snapshot.data["revision"], "grants": [{"module": "tickets", "action": "view"}, {"module": "tickets", "action": "view_all"}]}
  r = self.client.put(url, payload, format="json")
  self.assertEqual(r.status_code, 200, r.data)
  self.assertFalse(self.employee_role.grants.filter(action="create").exists())
  self.assertEqual(self.client.put(url, payload, format="json").status_code, 409)
 def test_role_tree_invalid_operation_is_atomic(self):
  url = "/api/roles/" + str(self.employee_role.pk) + "/permissions/" + self.q
  d = self.client.get(url).data
  before = set(self.employee_role.grants.values_list("module", "action"))
  r = self.client.put(url, {"revision": d["revision"], "grants": [{"module": "tickets", "action": "view"}, {"module": "invalid", "action": "manage"}]}, format="json")
  self.assertEqual(r.status_code, 400)
  self.assertEqual(set(self.employee_role.grants.values_list("module", "action")), before)
 def test_role_tree_cannot_escalate_or_change_other_company(self):
  PermissionGrant.objects.create(role=self.employee_role, module="roles", action="view")
  url = "/api/roles/" + str(self.employee_role.pk) + "/permissions/" + self.q
  self.client.force_authenticate(self.employee)
  d = self.client.get(url).data
  self.assertEqual(self.client.put(url, {"revision": d["revision"], "grants": []}, format="json").status_code, 403)
  self.client.force_authenticate(self.admin)
  foreign = Role.objects.create(company=self.b, name="foreign")
  self.assertEqual(self.client.get("/api/roles/" + str(foreign.pk) + "/permissions/" + self.q).status_code, 404)
 def test_role_tree_view_all_requires_view(self):
  url = "/api/roles/" + str(self.employee_role.pk) + "/permissions/" + self.q
  d = self.client.get(url).data
  r = self.client.put(url, {"revision": d["revision"], "grants": [{"module": "tickets", "action": "view_all"}]}, format="json")
  self.assertEqual(r.status_code, 400)
