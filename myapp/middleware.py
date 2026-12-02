from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

TRACTOR_EXTERNAL_GROUP = 'Tractor External'

# url_name ที่ผู้ใช้ภายนอกเข้าได้นอกเหนือจาก tractor_*
_EXTERNAL_ALLOWED_URL_NAMES = {'login', 'logout'}


def is_tractor_external(user):
    """ผู้ใช้ภายนอกของโมดูลแทรกเตอร์ = อยู่ในกลุ่ม 'Tractor External' และไม่ใช่ superuser"""
    if not getattr(user, 'is_authenticated', False) or user.is_superuser:
        return False
    cached = getattr(user, '_tractor_external', None)
    if cached is None:
        cached = user.groups.filter(name=TRACTOR_EXTERNAL_GROUP).exists()
        user._tractor_external = cached
    return cached


class ExternalUserRestrictionMiddleware:
    """กันผู้ใช้ภายนอกไม่ให้เข้าโมดูลอื่น แบบ allowlist (ปฏิเสธเป็นค่าเริ่มต้น)
       view เดิมส่วนใหญ่เป็นแค่ @login_required จึงต้องบังคับที่ชั้นนี้ ไม่ใช่แค่ซ่อนเมนู"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        if not is_tractor_external(request.user):
            return None
        if request.path.startswith(settings.STATIC_URL):
            return None
        match = request.resolver_match
        url_name = match.url_name if match else None
        if url_name and (url_name.startswith('tractor_') or url_name in _EXTERNAL_ALLOWED_URL_NAMES):
            return None
        if request.method in ('GET', 'HEAD'):
            return redirect('tractor_home')
        raise PermissionDenied
