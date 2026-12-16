from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from apps.organizations.models import Organization, OrganizationMembership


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


class ReusableLoginArchitectureTests(TestCase):
    def setUp(self):
        self.super_admin = User.objects.create_user(
            username='superadmin_test',
            email='superadmin@biznex.local',
            password='SecurePass123!',
            is_staff=True,
            is_superuser=True,
        )
        self.super_admin.profile.role = 'super_admin'
        self.super_admin.profile.save(update_fields=['role'])

        self.org_admin = User.objects.create_user(
            username='orgadmin_test',
            email='orgadmin@biznex.local',
            password='SecurePass123!',
        )
        self.org_admin.profile.role = 'organization_admin'
        self.org_admin.profile.save(update_fields=['role'])

        self.member = User.objects.create_user(
            username='member_test',
            email='member@biznex.local',
            password='SecurePass123!',
        )
        self.member.profile.role = 'employee'
        self.member.profile.save(update_fields=['role'])

        self.inactive_user = User.objects.create_user(
            username='inactive_test',
            email='inactive@biznex.local',
            password='SecurePass123!',
            is_active=False,
        )

        self.org = Organization.objects.create(
            name='Alpha Network', slug='alpha-network', created_by=self.super_admin,
        )
        self.other_org = Organization.objects.create(
            name='Beta Network', slug='beta-network', created_by=self.super_admin,
        )
        OrganizationMembership.objects.create(
            organization=self.org, user=self.org_admin, role='admin', is_active=True,
        )
        OrganizationMembership.objects.create(
            organization=self.org, user=self.member, role='employee', is_active=True,
        )

    def test_login_page_renders_reusable_components_and_js_modules(self):
        response = self.client.get(reverse('login'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-input-wrapper')
        self.assertContains(response, 'data-password-toggle="id_password"')
        self.assertContains(response, 'data-btn-spinner="true"')
        self.assertContains(response, 'id="loginAlert"')
        self.assertContains(response, 'name="remember"')
        self.assertContains(response, 'Terms of Use')
        self.assertContains(response, 'Privacy Policy')
        self.assertContains(response, 'class="auth-overview-btn')
        self.assertContains(response, 'href="/" class="auth-overview-btn')
        self.assertContains(response, 'design-system.css?v=11')
        self.assertContains(response, 'js/core/csrf.js')
        self.assertContains(response, 'js/core/http.js')
        self.assertContains(response, 'js/core/validation.js')
        self.assertContains(response, 'js/core/form-utils.js')
        self.assertContains(response, 'js/core/notification.js')
        self.assertContains(response, 'js/authentication/password-toggle.js')
        self.assertContains(response, 'js/authentication/auth-validation.js')
        self.assertContains(response, 'js/authentication/login.js')

    def test_register_and_forgot_password_reuse_common_components(self):
        register_response = self.client.get(reverse('register'))
        self.assertEqual(register_response.status_code, 200)
        self.assertContains(register_response, 'data-password-toggle="reg_password"')
        self.assertContains(register_response, 'id="registerAlert"')

        reset_response = self.client.get(reverse('password_reset'))
        self.assertEqual(reset_response.status_code, 200)
        self.assertContains(reset_response, 'id="forgotPasswordAlert"')
        self.assertContains(reset_response, 'id="forgotPasswordSubmit"')

    def test_email_login_authenticates_standard_and_ajax(self):
        ajax_response = self.client.post(
            reverse('login'),
            {'username': 'member@biznex.local', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(ajax_response.status_code, 200)
        payload = ajax_response.json()
        self.assertTrue(payload['success'])
        self.assertEqual(payload['redirect_url'], reverse('dashboard'))
        self.assertEqual(payload['role'], 'employee')
        self.assertTrue(ajax_response.wsgi_request.user.is_authenticated)

    def test_ajax_invalid_credentials_and_inactive_account_return_400_json(self):
        invalid_resp = self.client.post(
            reverse('login'),
            {'username': 'member_test', 'password': 'WrongPassword!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(invalid_resp.status_code, 400)
        self.assertFalse(invalid_resp.json()['success'])
        self.assertTrue(invalid_resp.json()['message'])
        self.assertFalse(invalid_resp.wsgi_request.user.is_authenticated)

        inactive_resp = self.client.post(
            reverse('login'),
            {'username': 'inactive_test', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(inactive_resp.status_code, 400)
        self.assertFalse(inactive_resp.json()['success'])
        self.assertFalse(inactive_resp.wsgi_request.user.is_authenticated)

    def test_remember_me_controls_session_expiry(self):
        no_remember = self.client.post(
            reverse('login'),
            {'username': 'member_test', 'password': 'SecurePass123!'},
        )
        self.assertRedirects(no_remember, reverse('dashboard'), fetch_redirect_response=False)
        self.assertTrue(self.client.session.get_expire_at_browser_close())

        self.client.logout()
        with_remember = self.client.post(
            reverse('login'),
            {'username': 'member_test', 'password': 'SecurePass123!', 'remember': 'on'},
        )
        self.assertRedirects(with_remember, reverse('dashboard'), fetch_redirect_response=False)
        self.assertFalse(self.client.session.get_expire_at_browser_close())

    def test_role_flows_and_unauthorized_portal_access(self):
        # Super Admin login + /admin/ access
        super_resp = self.client.post(
            reverse('login'),
            {'username': 'superadmin_test', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(super_resp.status_code, 200)
        self.assertEqual(super_resp.json()['role'], 'super_admin')
        self.assertEqual(self.client.get('/admin/').status_code, 200)
        self.client.logout()

        # Organization Admin login + forged role ignored + /admin/ blocked
        org_admin_resp = self.client.post(
            reverse('login'),
            {
                'username': 'orgadmin_test',
                'password': 'SecurePass123!',
                'role': 'super_admin',
                'next': '/admin/',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(org_admin_resp.status_code, 200)
        self.assertEqual(org_admin_resp.json()['role'], 'organization_admin')
        self.assertEqual(org_admin_resp.json()['redirect_url'], reverse('dashboard'))
        self.assertRedirects(
            self.client.get('/admin/'),
            '/admin/login/?next=/admin/',
            fetch_redirect_response=False,
        )
        self.assertEqual(
            self.client.get(reverse('organization_detail', args=[self.other_org.pk])).status_code,
            403,
        )
        self.client.logout()

        # Normal Member login + unauthorized portal access
        member_resp = self.client.post(
            reverse('login'),
            {'username': 'member_test', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(member_resp.status_code, 200)
        self.assertEqual(member_resp.json()['role'], 'employee')
        self.assertRedirects(
            self.client.get('/admin/'),
            '/admin/login/?next=/admin/',
            fetch_redirect_response=False,
        )
        self.assertEqual(
            self.client.get(reverse('organization_detail', args=[self.other_org.pk])).status_code,
            403,
        )

    def test_csrf_is_enforced_on_ajax_login(self):
        csrf_client = Client(enforce_csrf_checks=True)
        missing_csrf = csrf_client.post(
            reverse('login'),
            {'username': 'member_test', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(missing_csrf.status_code, 403)

        csrf_client.get(reverse('login'))
        csrf_token = csrf_client.cookies['csrftoken'].value
        valid_csrf = csrf_client.post(
            reverse('login'),
            {'username': 'member_test', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(valid_csrf.status_code, 200)
        self.assertTrue(valid_csrf.json()['success'])
