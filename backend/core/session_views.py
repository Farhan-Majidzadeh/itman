from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_protect
from django.core.cache import cache
import json

@require_http_methods(['GET'])
def csrf(request):
 return JsonResponse({'csrfToken':get_token(request)})

@csrf_protect
@require_http_methods(['POST'])
def session_login(request):
 try: data=json.loads(request.body)
 except (ValueError,TypeError):return JsonResponse({'detail':'درخواست نامعتبر'},status=400)
 if not isinstance(data,dict) or not isinstance(data.get('username'),str) or not isinstance(data.get('password'),str):return JsonResponse({'detail':'درخواست نامعتبر'},status=400)
 import hashlib
 key='login:'+hashlib.sha256((request.META.get('HTTP_X_REAL_IP',request.META.get('REMOTE_ADDR','unknown'))+data['username']).encode()).hexdigest()
 attempts=cache.get(key,0)
 if attempts>=10:return JsonResponse({'detail':'تلاش زیاد؛ چند دقیقه بعد امتحان کنید'},status=429)
 user=authenticate(request,username=data.get('username'),password=data.get('password'))
 if user is None:
  cache.set(key,attempts+1,300)
  return JsonResponse({'detail':'نام کاربری یا رمز عبور نادرست است'},status=401)
 cache.delete(key)
 login(request,user)
 return JsonResponse({'detail':'ورود موفق','csrfToken':get_token(request)})

@csrf_protect
@require_http_methods(['POST'])
def session_logout(request):
 logout(request)
 return JsonResponse({'detail':'خروج موفق'})

@csrf_protect
@require_http_methods(['POST'])
def change_password(request):
 if not request.user.is_authenticated:return JsonResponse({'detail':'ورود لازم است'},status=401)
 try:
  data=json.loads(request.body)
  if not isinstance(data,dict) or not isinstance(data.get('old_password'),str) or not isinstance(data.get('new_password'),str):return JsonResponse({'detail':'درخواست نامعتبر'},status=400)
  if not request.user.check_password(data.get('old_password','')):return JsonResponse({'detail':'رمز فعلی نادرست است'},status=400)
  validate_password(data.get('new_password',''),request.user)
 except (ValueError,TypeError,ValidationError) as e:return JsonResponse({'detail':str(e)},status=400)
 request.user.set_password(data['new_password'])
 request.user.save(update_fields=['password'])
 update_session_auth_hash(request,request.user)
 return JsonResponse({'detail':'رمز عبور تغییر کرد'})
