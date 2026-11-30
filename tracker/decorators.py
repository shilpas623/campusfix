from functools import wraps
from django.shortcuts import redirect
from django.contrib import messages
from .models import UserProfile

def role_required(allowed_roles):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect('login')

            # Ensure superusers always have Staff privileges
            if request.user.is_superuser:
                return view_func(request, *args, **kwargs)

            profile, _ = UserProfile.objects.get_or_create(user=request.user)
            if profile.role in allowed_roles:
                return view_func(request, *args, **kwargs)

            messages.error(request, "Access Denied: You do not have permission to perform this action.")
            return redirect('issues')
        return _wrapped_view
    return decorator