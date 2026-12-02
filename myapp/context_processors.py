from .middleware import is_tractor_external


def tractor_external(request):
    return {'is_tractor_external': is_tractor_external(request.user)}
