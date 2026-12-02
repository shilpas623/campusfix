import os
import re
from datetime import datetime
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.http import FileResponse, Http404, JsonResponse
from django.db.models import Count, Q, ProtectedError
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.utils.http import url_has_allowed_host_and_scheme
from .models import (
    MaintenanceIssue,
    UserProfile,
    Building,
    Category,
    IssueAssignment,
    MaintenanceLog,
)
from .forms import (
    MaintenanceIssueForm,
    MaintenanceIssueEditForm,
    BuildingForm,
    CategoryForm,
)
from .decorators import role_required


def get_user_role(user):
    if not user.is_authenticated:
        return None
    if user.is_superuser:
        return 'Staff'
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile.role


def pick_technician(category):
    """Return the Staff user with the fewest unresolved tickets among those skilled in
    `category`; if nobody has that skill, the least-loaded Staff user overall."""
    def least_loaded(profiles):
        return profiles.annotate(
            open_load=Count(
                'user__assigned_tickets',
                filter=Q(user__assigned_tickets__issue__status__in=['Open', 'In Progress']),
                distinct=True,
            )
        ).order_by('open_load', 'id').first()

    profile = least_loaded(UserProfile.objects.filter(role='Staff', skills=category))
    if profile is None:
        profile = least_loaded(UserProfile.objects.filter(role='Staff'))
    return profile.user if profile else None


def index(request):
    visits = request.session.get('session_visits', 0) + 1
    request.session['session_visits'] = visits

    preferred_category = request.COOKIES.get('campusfix_preferred_category', 'None yet')
    last_location = request.COOKIES.get('campusfix_last_location', 'None yet')

    context = {
        'user_role': get_user_role(request.user),
        'session_visits': visits,
        'login_time': request.session.get('login_time', 'Not logged in'),
        'session_tickets_created': request.session.get('session_tickets_created', 0),
        'preferred_category': preferred_category,
        'last_location': last_location,
        'total_buildings': Building.objects.count(),
        'total_categories': Category.objects.count(),
    }
    return render(request, 'tracker/index.html', context)


def signup_view(request):
    if request.user.is_authenticated:
        return redirect('issues')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')

        if not username or not email or not password:
            messages.error(request, "All fields are required.")
            return render(request, 'tracker/signup.html')

        try:
            User._meta.get_field('username').run_validators(username)
        except ValidationError as exc:
            messages.error(request, "Invalid username: " + " ".join(exc.messages))
            return render(request, 'tracker/signup.html')

        try:
            validate_email(email)
        except ValidationError:
            messages.error(request, "Please enter a valid email address.")
            return render(request, 'tracker/signup.html')

        if password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return render(request, 'tracker/signup.html')

        if User.objects.filter(username__iexact=username).exists():
            messages.error(request, "Username is already taken.")
            return render(request, 'tracker/signup.html')

        if User.objects.filter(email__iexact=email).exists():
            messages.error(request, "An account with this email already exists.")
            return render(request, 'tracker/signup.html')

        temp_user = User(username=username, email=email)
        try:
            validate_password(password, user=temp_user)
        except ValidationError as exc:
            for err in exc.messages:
                messages.error(request, err)
            return render(request, 'tracker/signup.html')

        user = User.objects.create_user(username=username, email=email, password=password)
        UserProfile.objects.create(user=user, role='Student')

        login(request, user)
        request.session['login_time'] = datetime.now().strftime("%d %b %Y, %I:%M %p")
        request.session['session_tickets_created'] = 0
        request.session['session_visits'] = 1

        messages.success(request, f"Welcome, {username}! Registered as Student / Faculty.")
        return redirect('issues')

    return render(request, 'tracker/signup.html')


def login_view(request):
    next_url = request.POST.get('next') or request.GET.get('next') or ''
    if not url_has_allowed_host_and_scheme(
        next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        next_url = ''

    if request.user.is_authenticated:
        return redirect(next_url or 'issues')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            request.session['login_time'] = datetime.now().strftime("%d %b %Y, %I:%M %p")
            request.session['session_tickets_created'] = 0
            request.session['session_visits'] = 1

            messages.success(request, f"Logged in as {user.username}.")
            return redirect(next_url or 'issues')
        else:
            messages.error(request, "Invalid username or password.")

    return render(request, 'tracker/login.html', {'next': next_url})


@require_POST
def logout_view(request):
    logout(request)
    messages.success(request, "You have been securely logged out.")
    return redirect('login')


# READ + CONDITIONAL SEARCH & FILTERING (3NF: joins created_by, building, category)
@login_required
def issues(request):
    role = get_user_role(request.user)

    visits = request.session.get('session_visits', 0) + 1
    request.session['session_visits'] = visits

    search_query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '').strip()
    category_filter = request.GET.get('category', '').strip()

    if 'q' in request.GET:
        request.session['last_search_query'] = search_query

    base_queryset = MaintenanceIssue.objects.select_related('building', 'category', 'created_by', 'assignment__assigned_to').order_by('-created_at')

    if role != 'Staff':
        base_queryset = base_queryset.filter(created_by=request.user)

    # Header badge = whole visible scope (all tickets for Staff, own tickets for students),
    # never the search/filter result, so it always agrees with the Resolve API's count.
    open_count = base_queryset.filter(status='Open').count()

    if search_query:
        search_q = (
            Q(room_number__icontains=search_query)
            | Q(description__icontains=search_query)
            | Q(created_by__username__icontains=search_query)
            | Q(building__code__icontains=search_query)
            | Q(building__name__icontains=search_query)
            | Q(category__name__icontains=search_query)
        )
        # Allow searching by the ticket number shown in the table (e.g. "#CF-105" or "CF-105")
        code_match = re.fullmatch(r'#?(?:cf-)?(\d+)', search_query, re.IGNORECASE)
        if code_match and len(code_match.group(1)) <= 9:
            search_q |= Q(id=int(code_match.group(1)) - 100)
        base_queryset = base_queryset.filter(search_q)

    if status_filter in ['Open', 'In Progress', 'Resolved']:
        base_queryset = base_queryset.filter(status=status_filter)

    if category_filter.isdigit():
        base_queryset = base_queryset.filter(category_id=category_filter)

    preferred_category = request.COOKIES.get('campusfix_preferred_category', 'None')
    last_location = request.COOKIES.get('campusfix_last_location', 'None')

    context = {
        'issues': base_queryset,
        'categories': Category.objects.all(),
        'open_count': open_count,
        'user_role': role,
        'session_visits': visits,
        'login_time': request.session.get('login_time', 'Active Session'),
        'session_tickets_created': request.session.get('session_tickets_created', 0),
        'last_search_query': search_query,
        'status_filter': status_filter,
        'category_filter': category_filter,
        'preferred_category': preferred_category,
        'last_location': last_location,
    }
    return render(request, 'tracker/issues.html', context)


# CREATE
@login_required
def report(request):
    role = get_user_role(request.user)

    visits = request.session.get('session_visits', 0) + 1
    request.session['session_visits'] = visits

    saved_category_name = request.COOKIES.get('campusfix_preferred_category', '')
    saved_room = request.COOKIES.get('campusfix_last_location', '')

    initial_data = {'room_number': saved_room}
    if saved_category_name:
        cat_obj = Category.objects.filter(name=saved_category_name).first()
        if cat_obj:
            initial_data['category'] = cat_obj.id

    if request.method == 'POST':
        form = MaintenanceIssueForm(request.POST, request.FILES)
        if form.is_valid():
            new_issue = form.save(commit=False)
            new_issue.created_by = request.user
            new_issue.estimated_cost = new_issue.category.base_cost * Decimal(new_issue.urgency)
            new_issue.save()

            MaintenanceLog.objects.create(
                issue=new_issue,
                updated_by=request.user,
                action_note=f"Ticket created with priority {new_issue.priority} (Urgency {new_issue.urgency}/5)",
            )

            technician = pick_technician(new_issue.category)
            if technician:
                IssueAssignment.objects.create(
                    issue=new_issue,
                    assigned_to=technician,
                    remarks=f"Auto-routed for {new_issue.category.name} maintenance",
                )

            request.session['session_tickets_created'] = request.session.get('session_tickets_created', 0) + 1

            messages.success(request, f"Ticket {new_issue.ticket_code()} created successfully!")
            response = redirect('issues')
            response.set_cookie('campusfix_preferred_category', new_issue.category.name, max_age=604800)
            response.set_cookie('campusfix_last_location', new_issue.room_number, max_age=604800)
            return response
        else:
            messages.error(request, "Please correct the validation errors below.")
    else:
        form = MaintenanceIssueForm(initial=initial_data)

    if role == 'Staff':
        recent_issues = MaintenanceIssue.objects.select_related('building', 'category').order_by('-created_at')[:5]
    else:
        recent_issues = MaintenanceIssue.objects.select_related('building', 'category').filter(created_by=request.user).order_by('-created_at')[:5]

    return render(request, 'tracker/report.html', {
        'form': form,
        'categories_list': Category.objects.all(),
        'recent_issues': recent_issues,
        'user_role': role,
        'saved_category': saved_category_name or 'None yet',
        'session_tickets_created': request.session.get('session_tickets_created', 0),
    })


# UPDATE TICKET
@login_required
def edit_issue(request, issue_id):
    issue = get_object_or_404(MaintenanceIssue, id=issue_id)
    role = get_user_role(request.user)

    if role != 'Staff':
        if issue.created_by != request.user:
            messages.error(request, "Access Denied: You can only edit your own tickets.")
            return redirect('issues')
        if issue.status == 'Resolved':
            messages.error(request, "Resolved tickets cannot be edited by students.")
            return redirect('issues')

    if request.method == 'POST':
        old_attachment_name = issue.attachment.name if issue.attachment else ''
        form = MaintenanceIssueEditForm(request.POST, request.FILES, instance=issue)
        if role != 'Staff':
            form.fields['status'].disabled = True

        if form.is_valid():
            updated_issue = form.save(commit=False)
            # Cost is a snapshot: only re-price when category or urgency actually changed,
            # so a status-only edit never re-prices the ticket at a newer category rate.
            if 'category' in form.changed_data or 'urgency' in form.changed_data:
                updated_issue.estimated_cost = updated_issue.category.base_cost * Decimal(updated_issue.urgency)
            updated_issue.save()

            # A replaced or cleared attachment must not stay behind on disk
            new_attachment_name = updated_issue.attachment.name if updated_issue.attachment else ''
            if old_attachment_name and old_attachment_name != new_attachment_name:
                updated_issue.attachment.storage.delete(old_attachment_name)

            # A different category needs a technician skilled in that category
            reroute_note = ''
            if 'category' in form.changed_data:
                new_technician = pick_technician(updated_issue.category)
                current = IssueAssignment.objects.filter(issue=updated_issue).first()
                if new_technician and (current is None or current.assigned_to_id != new_technician.id):
                    IssueAssignment.objects.update_or_create(
                        issue=updated_issue,
                        defaults={
                            'assigned_to': new_technician,
                            'remarks': f"Re-routed for {updated_issue.category.name} maintenance",
                        },
                    )
                    reroute_note = f" Re-routed to {new_technician.username}."

            MaintenanceLog.objects.create(
                issue=updated_issue,
                updated_by=request.user,
                action_note=(
                    f"Ticket updated by {request.user.username}: "
                    f"Priority={updated_issue.priority}, Status={updated_issue.status}, Urgency={updated_issue.urgency}/5."
                    + reroute_note
                ),
            )

            messages.success(request, f"Ticket {updated_issue.ticket_code()} updated successfully!")
            return redirect('issues')
        else:
            messages.error(request, "Please fix the validation errors below.")
    else:
        form = MaintenanceIssueEditForm(instance=issue)
        if role != 'Staff':
            form.fields['status'].disabled = True

    logs = issue.logs.select_related('updated_by').order_by('-logged_at')
    return render(request, 'tracker/edit_issue.html', {
        'form': form,
        'issue': issue,
        'logs': logs,
        'user_role': role,
    })


# STAFF MASTER DATA CRUD: Add, Update, Delete Buildings & Categories with error feedback
@login_required
@role_required(['Staff'])
def manage_master_data(request):
    building_form = BuildingForm()
    category_form = CategoryForm()

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_building':
            building_form = BuildingForm(request.POST)
            if building_form.is_valid():
                building_form.save()
                messages.success(request, "New campus building added!")
                return redirect('manage_master_data')
            messages.error(request, "Could not add building — check the errors below.")
        elif action == 'edit_building':
            b_id = (request.POST.get('building_id') or '').strip()
            if not b_id.isdigit():
                messages.error(request, 'Invalid building ID.')
                return redirect('manage_master_data')
            bldg = get_object_or_404(Building, id=int(b_id))
            edit_b_form = BuildingForm(request.POST, instance=bldg)
            if edit_b_form.is_valid():
                edit_b_form.save()
                messages.success(request, f"Building {bldg.code} updated!")
                return redirect('manage_master_data')
            messages.error(request, f"Update failed for {bldg.code}: {edit_b_form.errors.as_text()}")
        elif action == 'add_category':
            category_form = CategoryForm(request.POST)
            if category_form.is_valid():
                category_form.save()
                messages.success(request, "New maintenance category added!")
                return redirect('manage_master_data')
            messages.error(request, "Could not add category — check the errors below.")
        elif action == 'edit_category':
            c_id = (request.POST.get('category_id') or '').strip()
            if not c_id.isdigit():
                messages.error(request, 'Invalid category ID.')
                return redirect('manage_master_data')
            cat = get_object_or_404(Category, id=int(c_id))
            edit_c_form = CategoryForm(request.POST, instance=cat)
            if edit_c_form.is_valid():
                edit_c_form.save()
                messages.success(request, f"Category {cat.name} updated!")
                return redirect('manage_master_data')
            messages.error(request, f"Update failed for {cat.name}: {edit_c_form.errors.as_text()}")

    return render(request, 'tracker/manage_master.html', {
        'user_role': get_user_role(request.user),
        'buildings': Building.objects.all().order_by('code'),
        'categories': Category.objects.all().order_by('name'),
        'building_form': building_form,
        'category_form': category_form,
    })


@login_required
@role_required(['Staff'])
@require_POST
def delete_building(request, building_id):
    building = get_object_or_404(Building, id=building_id)
    try:
        building.delete()
        messages.success(request, f"Building {building.code} deleted.")
    except ProtectedError:
        messages.error(request, f"Cannot delete {building.code} because active tickets reference it.")
    return redirect('manage_master_data')


@login_required
@role_required(['Staff'])
@require_POST
def delete_category(request, category_id):
    category = get_object_or_404(Category, id=category_id)
    try:
        category.delete()
        messages.success(request, f"Category {category.name} deleted.")
    except ProtectedError:
        messages.error(request, f"Cannot delete {category.name} because active tickets reference it.")
    return redirect('manage_master_data')


@login_required
@require_POST
def api_resolve_issue(request, issue_id):
    role = get_user_role(request.user)
    if role != 'Staff':
        return JsonResponse({'success': False, 'error': 'Access Denied: Staff role required.'}, status=403)

    issue = get_object_or_404(MaintenanceIssue, id=issue_id)
    if issue.status != 'Resolved':
        issue.status = 'Resolved'
        issue.save()

        MaintenanceLog.objects.create(
            issue=issue,
            updated_by=request.user,
            action_note=f"Status updated to Resolved by {request.user.username}",
        )

    open_count = MaintenanceIssue.objects.filter(status='Open').count()
    return JsonResponse({
        'success': True,
        'ticket_code': issue.ticket_code(),
        'status': issue.status,
        'open_count': open_count,
        'message': f"Ticket {issue.ticket_code()} marked as Resolved!",
    })


@login_required
def clear_preferences(request):
    if request.method == 'POST':
        request.session['session_visits'] = 0
        request.session['session_tickets_created'] = 0
        request.session['last_search_query'] = ''

        messages.success(request, "Session counters and browser preference cookies cleared.")
        response = redirect('issues')
        response.delete_cookie('campusfix_preferred_category')
        response.delete_cookie('campusfix_last_location')
        return response
    return redirect('issues')


@login_required
def download_attachment(request, issue_id):
    issue = get_object_or_404(MaintenanceIssue, id=issue_id)
    role = get_user_role(request.user)

    if role != 'Staff' and issue.created_by != request.user:
        messages.error(request, "Access Denied: You cannot download attachments from another user's ticket.")
        return redirect('issues')

    if not issue.attachment or not os.path.exists(issue.attachment.path):
        raise Http404("Requested file does not exist.")

    return FileResponse(
        open(issue.attachment.path, 'rb'),
        as_attachment=True,
        filename=issue.filename(),
    )


@login_required
@role_required(['Staff'])
@require_POST
def delete_issue(request, issue_id):
    issue = get_object_or_404(MaintenanceIssue, id=issue_id)
    code = issue.ticket_code()
    if issue.attachment and os.path.exists(issue.attachment.path):
        os.remove(issue.attachment.path)
    issue.delete()
    messages.success(request, f"Ticket {code} deleted permanently.")
    return redirect('issues')