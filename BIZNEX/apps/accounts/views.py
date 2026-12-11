from django.shortcuts import render

# Create your views here.
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User
from django.contrib.auth.views import PasswordResetView
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.contrib import messages
from django import forms
from django.views.decorators.http import require_POST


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
        if cleaned.get('password') != cleaned.get('password_confirm'):
            raise forms.ValidationError('Passwords do not match.')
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


def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = RegistrationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, 'Welcome to BIZNEX.')
        return redirect('dashboard')
    login_form = AuthenticationForm(request)
    return render(request, 'accounts/auth_experience.html', {
        'form': form,
        'login_form': login_form,
        'registration_form': form,
        'auth_mode': 'register',
    })


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == 'POST' and form.is_valid():
        login(request, form.get_user())
        if not request.POST.get('remember'):
            request.session.set_expiry(0)
        next_url = request.POST.get('next') or request.GET.get('next')
        if next_url and next_url.startswith('/'):
            return redirect(next_url)
        return redirect('dashboard')
    registration_form = RegistrationForm()
    return render(request, 'accounts/auth_experience.html', {
        'form': form,
        'registration_form': registration_form,
        'login_form': form,
        'auth_mode': 'login',
    })


@login_required
@require_POST
def logout_view(request):
    accent = request.user.profile.accent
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

    profile = request.user.profile
    profile.theme_mode = theme_mode
    profile.accent = accent
    profile.save(update_fields=['theme_mode', 'accent', 'updated_at'])
    response = JsonResponse({'success': True, 'theme_mode': theme_mode, 'accent': accent})
    response.set_cookie('biznex_accent', accent, max_age=31536000, path='/', samesite='Lax', secure=request.is_secure())
    return response


@login_required
def profile(request):
    profile = request.user.profile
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
        if not profile_errors:
            first_name_changed = request.user.first_name != first_name
            last_name_changed = request.user.last_name != last_name
            email_changed = request.user.email != email
            theme_mode = request.POST.get('theme_mode', profile.theme_mode)
            accent = request.POST.get('accent', profile.accent)
            if theme_mode not in ('light', 'dark', 'system'):
                profile_errors['theme_mode'] = 'Choose a supported appearance.'
            if accent not in ('ocean', 'indigo', 'sky', 'lavender', 'teal', 'rose'):
                profile_errors['accent'] = 'Choose a supported accent palette.'
        if not profile_errors:
            phone = request.POST.get('phone', profile.phone).strip()
            city = request.POST.get('city', profile.city).strip()
            bio = request.POST.get('bio', profile.bio).strip()
            share_contact = request.POST.get('share_contact') == 'on'
            profile_changed = (
                profile.phone != phone or profile.city != city or profile.bio != bio
                or profile.share_contact != share_contact
                or profile.theme_mode != theme_mode or profile.accent != accent
            )
            if not (first_name_changed or last_name_changed or email_changed or profile_changed):
                messages.info(request, 'No changes were made.')
            else:
                request.user.first_name = first_name
                request.user.last_name = last_name
                request.user.email = email
                request.user.save(update_fields=['first_name', 'last_name', 'email'])
                profile.phone = phone
                profile.city = city
                profile.bio = bio
                profile.share_contact = share_contact
                profile.theme_mode = theme_mode
                profile.accent = accent
                profile.save(update_fields=['phone', 'city', 'bio', 'share_contact', 'theme_mode', 'accent', 'updated_at'])
                messages.success(request, 'Profile updated successfully.')
    return render(request, 'accounts/profile.html', {'profile': profile, 'profile_errors': profile_errors})
