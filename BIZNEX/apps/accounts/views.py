import logging

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import URLValidator
from django.contrib.auth.views import PasswordResetView
from django import forms
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.accounts.models import UserProfile
from apps.organizations.models import OrganizationMembership

logger = logging.getLogger(__name__)


class RegistrationForm(forms.ModelForm):
    username = forms.CharField(
        max_length=150,
        help_text='Choose a unique username.',
        validators=[],
        widget=forms.TextInput(attrs={'autocomplete': 'username'}),
    )
    first_name = forms.CharField(max_length=100)
    last_name = forms.CharField(max_length=100)
    email = forms.EmailField()
    password = forms.CharField(widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))
    password_confirm = forms.CharField(widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}))

    class Meta:
        model = User
        fields = ['username', 'email', 'first_name', 'last_name']

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get('password')
        password_confirm = cleaned.get('password_confirm')
        if password and password_confirm and password != password_confirm:
            raise forms.ValidationError('Passwords do not match.')
        if password:
            candidate_user = User(
                username=cleaned.get('username') or '',
                email=cleaned.get('email') or '',
                first_name=cleaned.get('first_name') or '',
                last_name=cleaned.get('last_name') or '',
            )
            try:
                validate_password(password, user=candidate_user)
            except DjangoValidationError as exc:
                self.add_error('password', list(exc.messages))
        return cleaned

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        if not User.objects.filter(username__iexact=username).exists():
            if not all(character.isalnum() or character == '_' for character in username):
                raise forms.ValidationError('Use letters, numbers and underscores for the username.')
            return username
        raise forms.ValidationError('This username is already taken.')

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account already uses this email address.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password'])
        user.first_name = self.cleaned_data['first_name']
        user.last_name = self.cleaned_data['last_name']
        if commit:
            user.save()
        return user


def _resolve_user_role_summary(user):
    """Derive the user's authoritative role strictly on the backend."""
    profile = getattr(user, 'profile', None)
    profile_role = getattr(profile, 'role', '')
    if user.is_superuser or profile_role == 'super_admin':
        return 'super_admin'
    if profile_role == 'organization_admin' or OrganizationMembership.objects.filter(
        user=user, is_active=True, role='admin',
    ).exists():
        return 'organization_admin'
    if profile_role == 'chapter_leader' or OrganizationMembership.objects.filter(
        user=user, is_active=True, role='leader',
    ).exists():
        return 'chapter_leader'
    if profile_role in ('', 'visitor'):
        membership = (
            OrganizationMembership.objects.filter(user=user, is_active=True)
            .order_by('id')
            .first()
        )
        if membership:
            if membership.role == 'owner':
                return 'business_owner'
            return membership.role
    return profile_role or 'member'


def _resolve_post_login_redirect(request, user, next_url=None):
    """Return a validated post-login destination based on backend role checks."""
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ) and next_url.startswith('/'):
        if next_url.startswith('/admin') and not (user.is_superuser or user.is_staff):
            return reverse('dashboard')
        return next_url
    return reverse('dashboard')


def _normalize_login_post_data(post_data):
    """Normalize whitespace and allow unique-email login via Django's ModelBackend."""
    data = post_data.copy()
    raw_identifier = data.get('username') or ''
    identifier = raw_identifier.strip()
    if not identifier:
        return data

    if identifier != raw_identifier and User.objects.filter(username=identifier).exists():
        data['username'] = identifier

    if '@' in identifier and not User.objects.filter(username=identifier).exists():
        matches = User.objects.filter(email__iexact=identifier)
        if matches.count() == 1:
            data['username'] = matches.first().username
        elif matches.count() > 1:
            active_matches = matches.filter(is_active=True)
            if active_matches.count() == 1:
                data['username'] = active_matches.first().username
    return data


def _extract_form_error_message(form):
    """Return the first human-readable validation or authentication error."""
    non_field = form.non_field_errors()
    if non_field:
        return str(non_field[0])
    for errors in form.errors.values():
        if errors:
            return str(errors[0])
    return 'Unable to sign in with the provided credentials.'


def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, 'Welcome to BMC – Business Master Communion.')
        return redirect('dashboard')
    login_form = AuthenticationForm(request)
    return render(request, 'pages/authentication/register.html', {
        'form': form,
        'login_form': login_form,
        'registration_form': form,
        'auth_mode': 'register',
        'next_url': request.POST.get('next') or request.GET.get('next', ''),
    })


def login_view(request):
    if request.user.is_authenticated:
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': True,
                'redirect_url': reverse('dashboard'),
                'role': _resolve_user_role_summary(request.user),
            })
        return redirect('dashboard')

    post_data = _normalize_login_post_data(request.POST) if request.method == 'POST' else None
    form = AuthenticationForm(request, data=post_data)
    if request.method == 'POST':
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            if not request.POST.get('remember'):
                request.session.set_expiry(0)
            next_url = request.POST.get('next') or request.GET.get('next')
            target_url = _resolve_post_login_redirect(request, user, next_url)
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': True,
                    'redirect_url': target_url,
                    'role': _resolve_user_role_summary(user),
                })
            return redirect(target_url)

        attempted_identifier = (request.POST.get('username') or '').strip()
        logger.warning(
            'Authentication failed for identifier=%r (exists=%s)',
            attempted_identifier,
            bool(
                attempted_identifier and (
                    User.objects.filter(username=attempted_identifier).exists()
                    or ('@' in attempted_identifier and User.objects.filter(email__iexact=attempted_identifier).exists())
                )
            ),
        )

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'message': _extract_form_error_message(form),
                'errors': {field: list(errs) for field, errs in form.errors.items()},
            }, status=400)

    registration_form = RegistrationForm()
    return render(request, 'pages/authentication/login.html', {
        'form': form,
        'registration_form': registration_form,
        'login_form': form,
        'auth_mode': 'login',
        'next_url': request.POST.get('next') or request.GET.get('next', ''),
    })


@login_required
@require_POST
def logout_view(request):
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    accent = profile.accent
    logout(request)
    response = redirect('/')
    response.set_cookie('biznex_accent', accent, max_age=31536000, path='/', samesite='Lax', secure=request.is_secure())
    return response


@login_required
@require_POST
def save_theme_preference(request):
    theme_mode = request.POST.get('theme_mode', '')
    accent = request.POST.get('accent', '')
    valid_modes = {'light', 'dark', 'system'}
    valid_accents = {'ocean', 'indigo', 'sky', 'lavender', 'teal', 'rose'}
    if theme_mode not in valid_modes or accent not in valid_accents:
        return JsonResponse({'success': False, 'error': 'Choose a supported theme and accent.'}, status=400)

    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    profile.theme_mode = theme_mode
    profile.accent = accent
    profile.save(update_fields=['theme_mode', 'accent', 'updated_at'])
    response = JsonResponse({'success': True, 'theme_mode': theme_mode, 'accent': accent})
    response.set_cookie('biznex_accent', accent, max_age=31536000, path='/', samesite='Lax', secure=request.is_secure())
    return response


@require_POST
def set_language_preference(request):
    lang = request.POST.get('language', 'en').strip().lower()
    if lang not in ('en', 'ta'):
        lang = 'en'
    if request.user.is_authenticated:
        profile_obj, _ = UserProfile.objects.get_or_create(user=request.user)
        profile_obj.language = lang
        profile_obj.save(update_fields=['language', 'updated_at'])
    next_url = request.POST.get('next') or request.META.get('HTTP_REFERER') or '/'
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        next_url = '/'
    response = redirect(next_url)
    response.set_cookie('bmc_lang', lang, max_age=31536000, path='/', samesite='Lax', secure=request.is_secure())
    return response


@login_required
def profile(request):
    from io import BytesIO
    from PIL import Image, UnidentifiedImageError
    from apps.organizations.utils import record_audit_log

    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    profile_errors = {}
    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        email = request.POST.get('email', '').strip()
        if not first_name:
            profile_errors['first_name'] = 'First name is required.'
        if not last_name:
            profile_errors['last_name'] = 'Last name is required.'
        if not email:
            profile_errors['email'] = 'Email address is required.'
        elif '@' not in email:
            profile_errors['email'] = 'Enter a valid email address.'
        elif User.objects.exclude(pk=request.user.pk).filter(email__iexact=email).exists():
            profile_errors['email'] = 'Another account already uses this email address.'

        theme_mode = request.POST.get('theme_mode', profile.theme_mode)
        accent = request.POST.get('accent', profile.accent)
        language = request.POST.get('language', profile.language)
        if theme_mode not in ('light', 'dark', 'system'):
            profile_errors['theme_mode'] = 'Choose a supported appearance.'
        if accent not in ('ocean', 'indigo', 'sky', 'lavender', 'teal', 'rose'):
            profile_errors['accent'] = 'Choose a supported accent palette.'
        if language not in ('en', 'ta'):
            profile_errors['language'] = 'Choose a supported language.'

        raw_website = request.POST.get('website', profile.website).strip()
        website = raw_website
        if website:
            if '://' not in website:
                website = f'https://{website}'
            try:
                URLValidator(schemes=['http', 'https'])(website)
            except DjangoValidationError:
                profile_errors['website'] = 'Enter a valid website URL (for example https://example.com).'

        avatar_file = request.FILES.get('avatar')
        if avatar_file:
            if avatar_file.size > 2 * 1024 * 1024:
                profile_errors['avatar'] = 'Profile photo must be 2 MB or smaller.'
            else:
                try:
                    raw_bytes = avatar_file.read()
                    img = Image.open(BytesIO(raw_bytes))
                    fmt = (img.format or '').upper()
                    img.verify()
                    if fmt not in ('JPEG', 'JPG', 'PNG', 'WEBP'):
                        profile_errors['avatar'] = 'Upload a JPEG, PNG, or WebP image.'
                    else:
                        avatar_file.seek(0)
                except (UnidentifiedImageError, OSError):
                    profile_errors['avatar'] = 'Upload a valid image file.'

        if not profile_errors:
            phone = request.POST.get('phone', profile.phone).strip()
            city = request.POST.get('city', profile.city).strip()
            bio = request.POST.get('bio', profile.bio).strip()
            share_contact = request.POST.get('share_contact') == 'on'
            notify_in_app = request.POST.get('notify_in_app') == 'on'
            notify_email = request.POST.get('notify_email') == 'on'
            notify_push = request.POST.get('notify_push') == 'on'

            first_name_changed = request.user.first_name != first_name
            last_name_changed = request.user.last_name != last_name
            email_changed = request.user.email != email
            profile_changed = (
                bool(avatar_file)
                or profile.phone != phone
                or profile.city != city
                or profile.website != website
                or profile.bio != bio
                or profile.share_contact != share_contact
                or profile.theme_mode != theme_mode
                or profile.accent != accent
                or profile.language != language
                or profile.notify_in_app != notify_in_app
                or profile.notify_email != notify_email
                or profile.notify_push != notify_push
            )
            if not (first_name_changed or last_name_changed or email_changed or profile_changed):
                messages.info(request, 'No changes were made.')
            else:
                prev_snapshot = {
                    'city': profile.city,
                    'website': profile.website,
                    'share_contact': profile.share_contact,
                    'language': profile.language,
                }
                request.user.first_name = first_name
                request.user.last_name = last_name
                request.user.email = email
                request.user.save(update_fields=['first_name', 'last_name', 'email'])
                if avatar_file:
                    profile.avatar = avatar_file
                profile.phone = phone
                profile.city = city
                profile.website = website
                profile.bio = bio
                profile.share_contact = share_contact
                profile.theme_mode = theme_mode
                profile.accent = accent
                profile.language = language
                profile.notify_in_app = notify_in_app
                profile.notify_email = notify_email
                profile.notify_push = notify_push
                profile.save()
                membership = OrganizationMembership.objects.filter(user=request.user, is_active=True).select_related('organization').first()
                record_audit_log(
                    membership.organization if membership else None,
                    request.user,
                    'Profile updated',
                    details=f'Updated profile for {request.user.username}',
                    model_name='UserProfile',
                    object_id=profile.pk,
                    previous_value=prev_snapshot,
                    new_value={'city': city, 'website': website, 'share_contact': share_contact, 'language': language},
                )
                messages.success(request, 'Profile updated successfully.')
            response = render(request, 'accounts/profile.html', {
                'profile': profile,
                'profile_errors': profile_errors,
                'submitted_website': website,
            })
            response.set_cookie('bmc_lang', language, max_age=31536000, path='/', samesite='Lax', secure=request.is_secure())
            return response
    return render(request, 'accounts/profile.html', {
        'profile': profile,
        'profile_errors': profile_errors,
        'submitted_website': request.POST.get('website', profile.website).strip() if request.method == 'POST' else profile.website,
    })
