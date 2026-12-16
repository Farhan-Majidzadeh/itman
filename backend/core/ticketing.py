from pathlib import Path
import os
from urllib.parse import urlencode, urlsplit
from uuid import UUID
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
from rest_framework.response import Response
from .models import (Ticket, TicketCategory, TicketMessage, TicketAttachment,
                     TicketEvent, Membership, Branch, AuditLog)
from .operations import ScopedSerializer
from .views import ScopedViewSet
from .security import require_company_permission, has_company_permission, has_any_permission, permission_filter, permission_scopes, visible_work_filter

class RemoteAccessUnavailable(APIException):
 status_code=503
 default_detail="سامانه ریموت یا سیاست تأیید کاربر هنوز پیکربندی نشده است"
 default_code="remote_access_unavailable"

def active_member(user, cid):
 if not user.is_authenticated or not user.is_active:
  raise PermissionDenied("ورود لازم است")
 if not user.is_superuser and not Membership.objects.filter(user=user, company_id=cid, active=True, company__active=True).exists():
  raise PermissionDenied("عضویت فعال در شرکت لازم است")

def company_uuid(request):
 try:
  return UUID(request.query_params.get("company", ""))
 except (TypeError, ValueError):
  raise ValidationError({"company": "شرکت معتبر لازم است"})

class CategorySerializer(serializers.ModelSerializer):
 branch_name = serializers.CharField(source="branch.name", read_only=True, default="کل شرکت")
 assignee_name = serializers.SerializerMethodField()
 class Meta:
  model = TicketCategory
  fields = ["id", "company", "branch", "branch_name", "name", "description", "default_assignee", "assignee_name", "active"]
  read_only_fields = ["company"]
 def get_assignee_name(self, obj):
  u = obj.default_assignee
  return (u.display_name or u.username) if u else ""
 def validate(self, data):
  cid = company_uuid(self.context["request"])
  branch = data.get('branch', getattr(self.instance,'branch',None))
  if branch and branch.company_id != cid:
   raise serializers.ValidationError({'branch':'شعبه متعلق به این شرکت نیست'})
  user = data.get("default_assignee", getattr(self.instance,'default_assignee',None))
  if user and (not Membership.objects.filter(user=user, company_id=cid, active=True, user__is_active=True).exists() or not has_company_permission(user, cid, "tickets", "view", getattr(branch,"pk",None))):
   raise serializers.ValidationError({"default_assignee": "مسئول باید عضو فعال شرکت و دارای مجوز مشاهده تیکت باشد"})
  return data

class CategoryViewSet(ScopedViewSet):
 queryset = TicketCategory.objects.select_related("default_assignee").all()
 serializer_class = CategorySerializer
 module = "ticket_categories"
 def perform_destroy(self, instance):
  require_company_permission(self.request.user, instance.company_id, self.module, "delete", instance.branch_id)
  instance.active = False
  instance.save(update_fields=["active"])

@api_view(["GET"])
def ticket_options(request):
 cid = company_uuid(request)
 active_member(request.user, cid)
 if not (has_any_permission(request.user, cid, "tickets", "view") or has_any_permission(request.user, cid, "tickets", "create") or has_any_permission(request.user, cid, "ticket_categories", "view")):
  raise PermissionDenied("دسترسی به تیکت لازم است")
 staff = []
 if has_any_permission(request.user, cid, "tickets", "assign") or any(has_any_permission(request.user, cid, "ticket_categories", a) for a in ("create", "edit")):
  for m in Membership.objects.filter(company_id=cid, active=True, user__is_active=True).select_related("user"):
   scopes=permission_scopes(m.user,cid,'tickets','view')
   if scopes is None or scopes:
    staff.append({"id": str(m.user_id), "name": m.user.display_name or m.user.username,
                  'branch_ids': None if scopes is None else [str(b) for b in scopes]})
 allowed=Q(pk__in=[])
 for module,actions in (('tickets',('view','create','assign')),('ticket_categories',('view','create','edit'))):
  for a in actions:allowed |= permission_filter(request.user,cid,module,a,'pk')
 branches=Branch.objects.filter(company_id=cid).filter(allowed).order_by('name')
 category_scope=Q(branch__isnull=True)|Q(branch_id__in=branches.values('pk'))
 return Response({
  "categories": CategorySerializer(TicketCategory.objects.filter(company_id=cid, active=True).filter(category_scope).select_related("default_assignee","branch").order_by("name","branch__name"), many=True).data,
  "branches": list(branches.values("id", "name")),
  "staff": staff,
  "company_create":has_company_permission(request.user,cid,'tickets','create'),
 })

class AttachmentSerializer(serializers.ModelSerializer):
 download_url = serializers.SerializerMethodField()
 class Meta:
  model = TicketAttachment
  fields = ["id", "original_name", "size", "created_at", "download_url"]
 def get_download_url(self, obj):
  return f"/api/tickets/{obj.ticket_id}/attachments/{obj.pk}/download/?company={obj.ticket.company_id}"

class MessageSerializer(serializers.ModelSerializer):
 author_name = serializers.SerializerMethodField()
 attachments = AttachmentSerializer(many=True, read_only=True)
 class Meta:
  model = TicketMessage
  fields = ["id", "author", "author_name", "body", "created_at", "attachments"]
 def get_author_name(self, obj):
  return obj.author.display_name or obj.author.username

class TicketSerializer(ScopedSerializer):
 category_name = serializers.CharField(source="category.name", read_only=True, default="")
 assignee_name = serializers.SerializerMethodField()
 creator_name = serializers.SerializerMethodField()
 capabilities = serializers.SerializerMethodField()
 class Meta:
  model = Ticket
  fields = ["id", "company", "branch", "title", "description", "category", "category_name",
            "status", "priority", "created_by", "creator_name", "assignee", "assignee_name",
            "created_at", "updated_at", "revision", "capabilities"]
  read_only_fields = ["company", "created_by", "created_at", "updated_at", "revision"]
 def get_assignee_name(self, obj):
  return (obj.assignee.display_name or obj.assignee.username) if obj.assignee else "بدون مسئول"
 def get_creator_name(self, obj):
  return obj.created_by.display_name or obj.created_by.username
 def get_capabilities(self, obj):
  request=self.context["request"]
  values={a: has_company_permission(request.user, obj.company_id, "tickets", a, obj.branch_id) for a in ("edit", "reply", "assign", "priority", "close", "delete", "remote")}
  base=os.environ.get("MESHCENTRAL_URL", "").strip().rstrip("/")
  parsed=urlsplit(base)
  values["remote_available"]=bool(base and parsed.scheme=="https" and parsed.netloc and parsed.path.rstrip("/") in ("", "/remote") and not parsed.query and not parsed.fragment and os.environ.get("MESHCENTRAL_CONSENT_POLICY_CONFIRMED")=="1" and obj.created_by.remote_device_id)
  return values
 def validate(self, data):
  cid = company_uuid(self.context["request"])
  category=data.get('category',getattr(self.instance,'category',None))
  branch=data.get('branch',getattr(self.instance,'branch',None))
  if category and (category.company_id != cid or not category.active):
   raise serializers.ValidationError({"category": "دسته فعال متعلق به این شرکت نیست"})
  if category and category.branch_id:
   if 'branch' not in data and not self.instance:
    branch=category.branch;data['branch']=branch
   if getattr(branch,'pk',None)!=category.branch_id:
    raise serializers.ValidationError({'category':'دسته مربوط به شعبه دیگری است'})
  data = super().validate(data)
  assignee=data.get('assignee',getattr(self.instance,'assignee',None))
  if assignee and not has_company_permission(assignee,cid,'tickets','view',getattr(branch,'pk',None)):
   raise serializers.ValidationError({'assignee':'مسئول در شعبه این تیکت مجوز مشاهده ندارد'})
  return data

def log_event(ticket, actor, action_name, changes):
 TicketEvent.objects.create(ticket=ticket, actor=actor, action=action_name, changes=changes)
 AuditLog.objects.create(company_id=ticket.company_id,branch_id=ticket.branch_id, actor=actor, module="tickets",
                         action=action_name, object_id=str(ticket.pk))

class TicketViewSet(viewsets.ModelViewSet):
 serializer_class = TicketSerializer
 def get_queryset(self):
  cid = company_uuid(self.request)
  if not has_any_permission(self.request.user,cid,"tickets","view"):raise PermissionDenied("مجوز مشاهده لازم است")
  qs = Ticket.objects.filter(company_id=cid, archived=False).select_related("category", "assignee", "created_by")
  qs = qs.filter(visible_work_filter(self.request.user,cid,"tickets"))
  if self.request.query_params.get("inbox") == "1":
   qs = qs.filter(assignee=self.request.user)
  if self.request.query_params.get("mine") == "1":
   qs = qs.filter(created_by=self.request.user)
  search = self.request.query_params.get("search")
  if search:
   qs = qs.filter(Q(title__icontains=search) | Q(description__icontains=search))
  for field in ("status", "priority", "category", "branch"):
   value = self.request.query_params.get(field)
   if value:
    if field in ("category", "branch"):
     try: value = UUID(value)
     except ValueError: raise ValidationError({field: "شناسه نامعتبر"})
    qs = qs.filter(**{field: value})
  return qs.order_by("-updated_at", "-id")
 @transaction.atomic
 def perform_create(self, serializer):
  cid = company_uuid(self.request)
  data = serializer.validated_data
  branch_id=getattr(data.get("branch"),"pk",None)
  require_company_permission(self.request.user, cid, "tickets", "create", branch_id)
  category = data.get("category")
  assignee = data.get("assignee")
  if not assignee and category and category.default_assignee:
   assignee = category.default_assignee
   if not Membership.objects.filter(company_id=cid, user=assignee, active=True, user__is_active=True).exists() or not has_company_permission(assignee, cid, "tickets", "view", branch_id):
    raise ValidationError({"category": "مسئول این دسته غیرفعال یا فاقد دسترسی است؛ مدیر دسته را اصلاح کند"})
  if data.get("status", "open") != "open":
   raise ValidationError({"status": "تیکت جدید باید باز باشد"})
  obj = serializer.save(company_id=cid, created_by=self.request.user, assignee=assignee)
  log_event(obj, self.request.user, "create", {"category": str(obj.category_id or ""), "assignee": str(obj.assignee_id or "")})
 @transaction.atomic
 def perform_update(self, serializer):
  ticket = Ticket.objects.select_for_update().get(pk=serializer.instance.pk)
  # Refresh under the lock so concurrent reassignment cannot retain old access.
  require_company_permission(self.request.user,ticket.company_id,"tickets","view",ticket.branch_id)
  if not has_company_permission(self.request.user, ticket.company_id, "tickets", "view_all", ticket.branch_id) and self.request.user.id not in (ticket.created_by_id, ticket.assignee_id):
   raise PermissionDenied("تیکت دیگر در محدوده دسترسی شما نیست")
  expected = self.request.data.get("expected_revision")
  if expected is not None and str(expected) != str(ticket.revision):
   raise ValidationError({"detail": "تیکت تغییر کرده است؛ دوباره بارگذاری کنید"})
  data = serializer.validated_data
  for field in data:
   operation = "edit"
   if field in ("assignee", "category"):
    operation = "assign"
   elif field == "priority":
    operation = "priority"
   elif field == "status" and (data[field] in ("closed", "done") or ticket.status in ("closed", "done")):
    operation = "close"
   require_company_permission(self.request.user, ticket.company_id, "tickets", operation, ticket.branch_id)
   if "branch" in data:
    require_company_permission(self.request.user,ticket.company_id,"tickets",operation,getattr(data["branch"],"pk",None))
  if "category" in data and "assignee" not in data and data["category"]:
   assignee = data["category"].default_assignee
   if assignee and (not Membership.objects.filter(user=assignee, company_id=ticket.company_id, active=True, user__is_active=True).exists() or not has_company_permission(assignee, ticket.company_id, "tickets", "view", getattr(data.get("branch",ticket.branch),"pk",None))):
    raise ValidationError({"category": "مسئول این دسته در دسترس نیست"})
   data["assignee"] = assignee
  changes = {}
  for field, value in data.items():
   old = getattr(ticket, field)
   before, after = str(old.pk if hasattr(old, "pk") else old or ""), str(value.pk if hasattr(value, "pk") else value or "")
   if before != after:
    changes[field] = {"from": before, "to": after}
  serializer.instance = ticket
  obj = serializer.save(revision=ticket.revision + 1)
  if changes:
   log_event(obj, self.request.user, "update", changes)
 @transaction.atomic
 def perform_destroy(self, instance):
  instance=Ticket.objects.select_for_update().get(pk=instance.pk)
  require_company_permission(self.request.user,instance.company_id,"tickets","view",instance.branch_id)
  if not has_company_permission(self.request.user,instance.company_id,"tickets","view_all",instance.branch_id) and self.request.user.id not in (instance.created_by_id,instance.assignee_id):
   raise PermissionDenied("تیکت دیگر در محدوده دسترسی شما نیست")
  require_company_permission(self.request.user, instance.company_id, "tickets", "delete", instance.branch_id)
  instance.archived = True
  instance.revision += 1
  instance.save(update_fields=["archived", "revision", "updated_at"])
  log_event(instance, self.request.user, "archive", {})
 @action(detail=True, methods=["post"], url_path="remote-access")
 def remote_access(self, request, pk=None):
  ticket=self.get_object()
  require_company_permission(request.user,ticket.company_id,"tickets","remote",ticket.branch_id)
  if ticket.status in ("done","closed"):
   raise ValidationError({"detail":"برای تیکت بسته دسترسی ریموت مجاز نیست"})
  target=ticket.created_by
  base=os.environ.get("MESHCENTRAL_URL", "").strip().rstrip("/")
  parsed=urlsplit(base)
  if not base or parsed.scheme!="https" or not parsed.netloc or parsed.path.rstrip("/") not in ("", "/remote") or parsed.query or parsed.fragment or os.environ.get("MESHCENTRAL_CONSENT_POLICY_CONFIRMED")!="1":
   raise RemoteAccessUnavailable()
  if not target.remote_device_id:
   raise ValidationError({"detail":"برای کاربر این تیکت دستگاه ریموت ثبت نشده است"})
  remote_url=base+"/?"+urlencode({"node":target.remote_device_id,"viewmode":11,"hide":15})
  with transaction.atomic():
   TicketEvent.objects.create(ticket=ticket,actor=request.user,action="remote_access",changes={"device_user":str(target.pk)})
   AuditLog.objects.create(company_id=ticket.company_id,branch_id=ticket.branch_id,actor=request.user,module="tickets",action="remote_access",object_id=str(ticket.pk),detail="Remote access requested for ticket creator")
  return Response({"url":remote_url})

 @action(detail=True, methods=["get", "post"])
 def messages(self, request, pk=None):
  ticket = self.get_object()
  if request.method == "GET":
   qs = ticket.messages.select_related("author").prefetch_related("attachments").order_by("created_at", "id")
   after = request.query_params.get("after")
   if after:
    try: qs = qs.filter(id__gt=int(after))
    except ValueError: raise ValidationError({"after": "شناسه پیام نامعتبر"})
   return Response(MessageSerializer(qs, many=True).data)
  require_company_permission(request.user, ticket.company_id, "tickets", "reply", ticket.branch_id)
  if ticket.status in ("done", "closed"):
   raise ValidationError({"detail": "برای ادامه گفت‌وگو تیکت را بازگشایی کنید"})
  body = request.data.get("body", "")
  if not isinstance(body, str) or len(body) > 10000:
   raise ValidationError({"body": "حداکثر طول پیام ۱۰۰۰۰ نویسه است"})
  files = request.FILES.getlist("files")
  if not body.strip() and not files:
   raise ValidationError({"body": "پیام یا فایل لازم است"})
  if len(files) > 5:
   raise ValidationError({"files": "حداکثر ۵ فایل در هر پیام"})
  for file in files:
   validate_attachment(file)
  stored = []
  try:
   with transaction.atomic():
    locked = Ticket.objects.select_for_update().get(pk=ticket.pk)
    if locked.archived or locked.status in ("done", "closed"):
     raise ValidationError({"detail": "تیکت بسته شده است"})
    require_company_permission(request.user,locked.company_id,"tickets","reply",locked.branch_id)
    require_company_permission(request.user,locked.company_id,"tickets","view",locked.branch_id)
    if not has_company_permission(request.user, locked.company_id, "tickets", "view_all", locked.branch_id) and request.user.id not in (locked.created_by_id, locked.assignee_id):
     raise PermissionDenied("تیکت دیگر در محدوده دسترسی شما نیست")
    message = TicketMessage.objects.create(ticket=ticket, author=request.user, body=body.strip())
    for file in files:
     attachment = TicketAttachment.objects.create(ticket=ticket, message=message, uploaded_by=request.user,
                    file=file, original_name=Path(file.name).name[:240], size=file.size)
     stored.append(attachment.file)
    locked.updated_at = timezone.now()
    locked.save(update_fields=["updated_at"])
    log_event(ticket, request.user, "reply", {"files": len(files)})
   return Response(MessageSerializer(message).data, status=201)
  except Exception:
   for file in stored:
    file.delete(save=False)
   raise
 @action(detail=True, methods=["get"])
 def history(self, request, pk=None):
  ticket = self.get_object()
  return Response([{"id": e.pk, "actor_name": e.actor.display_name or e.actor.username, "action": e.action,
                   "changes": e.changes, "created_at": e.created_at}
                  for e in ticket.events.select_related("actor").order_by("created_at", "id")])
 @action(detail=True, methods=["get"], url_path="attachments/(?P<attachment_id>[^/.]+)/download")
 def download(self, request, pk=None, attachment_id=None):
  ticket = self.get_object()
  try: attachment_id = UUID(attachment_id)
  except ValueError: raise ValidationError({"file": "شناسه فایل نامعتبر"})
  attachment = get_object_or_404(TicketAttachment, pk=attachment_id, ticket=ticket)
  try: opened = attachment.file.open("rb")
  except FileNotFoundError:
   return Response({"detail": "فایل در مخزن موجود نیست"}, status=404)
  response = FileResponse(opened, as_attachment=True, filename=attachment.original_name, content_type="application/octet-stream")
  response["X-Content-Type-Options"] = "nosniff"
  response["Cache-Control"] = "private, no-store"
  return response

def validate_attachment(file):
 if not file.size or file.size > 10 * 1024 * 1024:
  raise ValidationError({"files": "اندازه هر فایل باید بین ۱ بایت و ۱۰ مگابایت باشد"})
 suffix = Path(file.name).suffix.lower()
 head = file.read(16)
 file.seek(0)
 valid = {
  ".pdf": head.startswith(b"%PDF-"),
  ".png": head.startswith(bytes([137, 80, 78, 71, 13, 10, 26, 10])),
  ".jpg": head.startswith(bytes([255, 216, 255])),
  ".jpeg": head.startswith(bytes([255, 216, 255])),
  ".docx": head.startswith(b"PK"),
  ".xlsx": head.startswith(b"PK"),
  ".txt": b"\x00" not in head,
 }
 if not valid.get(suffix, False):
  raise ValidationError({"files": "فقط PDF، PNG، JPG، TXT، DOCX و XLSX با قالب معتبر مجازند"})
