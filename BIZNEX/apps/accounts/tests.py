from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse


class AuthenticationPresentationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='existinguser',
            email='existing@biznex.local',
            password='SecurePass123!',
            first_name='Existing',
            last_name='User',
        )

    def test_landing_page_is_public(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Build trusted connections')
        self.assertContains(response, 'Open Web App')
        self.assertContains(response, f'href="{reverse("dashboard")}"')
        self.assertContains(response, 'Android app')
        self.assertContains(response, 'iOS app')
        self.assertContains(response, 'Coming soon')

    def test_auth_pages_show_both_account_switches_and_brand_stays_on_sign_in(self):
        response = self.client.get(reverse('login'))

        self.assertContains(response, 'New to BIZNEX?')
        self.assertContains(response, 'Create an account')
        self.assertContains(response, 'Already a member?')
        self.assertContains(response, 'Sign in')
        self.assertContains(response, f'href="{reverse("login")}" class="auth-brand"')
        self.assertNotContains(response, 'href="/" class="auth-brand"')

    def test_logout_returns_to_public_landing_page(self):
        self.client.login(username='existinguser', password='SecurePass123!')

        response = self.client.post(reverse('logout'))

        self.assertRedirects(response, '/', fetch_redirect_response=False)
        self.assertEqual(response.cookies['biznex_accent'].value, self.user.profile.accent)

    def test_theme_preference_updates_anonymous_accent_cookie(self):
        self.client.login(username='existinguser', password='SecurePass123!')

        response = self.client.post(reverse('save_theme_preference'), {
            'theme_mode': 'light',
            'accent': 'indigo',
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.cookies['biznex_accent'].value, 'indigo')

    def test_login_redirects_to_next(self):
        response = self.client.post(
            reverse('login') + '?next=/dashboard/',
            {'username': 'existinguser', 'password': 'SecurePass123!', 'next': '/dashboard/'},
        )
        self.assertRedirects(response, '/dashboard/', fetch_redirect_response=False)

    def test_invalid_login_does_not_authenticate(self):
        response = self.client.post(reverse('login'), {'username': 'existinguser', 'password': 'wrong'})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.wsgi_request.user.is_authenticated)

    def test_registration_rejects_duplicate_username(self):
        response = self.client.post(reverse('register'), {
            'username': 'existinguser',
            'email': 'new@biznex.local',
            'first_name': 'New',
            'last_name': 'User',
            'password': 'SecurePass123!',
            'password_confirm': 'SecurePass123!',
        })
        self.assertContains(response, 'This username is already taken.')

    def test_registration_creates_real_user(self):
        response = self.client.post(reverse('register'), {
            'username': 'newclient',
            'email': 'newclient@biznex.local',
            'first_name': 'New',
            'last_name': 'Client',
            'password': 'SecurePass123!',
            'password_confirm': 'SecurePass123!',
        })
        self.assertRedirects(response, '/dashboard/', fetch_redirect_response=False)
        user = User.objects.get(username='newclient')
        self.assertTrue(user.check_password('SecurePass123!'))

    def test_profile_requires_names_and_email(self):
        self.client.login(username='existinguser', password='SecurePass123!')
        response = self.client.post(reverse('profile'), {
            'first_name': '',
            'last_name': '',
            'email': '',
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'First name is required.')

    def test_profile_persists_valid_changes(self):
        self.client.login(username='existinguser', password='SecurePass123!')
        response = self.client.post(reverse('profile'), {
            'first_name': 'Updated',
            'last_name': 'Member',
            'email': 'updated@biznex.local',
            'phone': '555-0100',
            'city': 'London',
            'bio': 'Networking professional',
            'share_contact': 'on',
        })
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Updated')
        self.assertEqual(self.user.profile.phone, '555-0100')

    def test_password_reset_request_returns_generic_done_page(self):
        response = self.client.post(reverse('password_reset'), {'email': 'unknown@example.com'})
        self.assertRedirects(response, reverse('password_reset_done'), fetch_redirect_response=False)
