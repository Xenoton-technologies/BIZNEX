import re

from django.contrib.auth.models import User
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import UserProfile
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

        self.assertContains(response, 'New to BMC?')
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

        self.chapter_leader = User.objects.create_user(
            username='leader_test',
            email='leader@biznex.local',
            password='SecurePass123!',
        )
        self.chapter_leader.profile.role = 'chapter_leader'
        self.chapter_leader.profile.save(update_fields=['role'])

        self.business_owner = User.objects.create_user(
            username='owner_test',
            email='owner@biznex.local',
            password='SecurePass123!',
        )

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
        OrganizationMembership.objects.create(
            organization=self.org, user=self.chapter_leader, role='leader', is_active=True,
        )
        OrganizationMembership.objects.create(
            organization=self.org, user=self.business_owner, role='owner', is_active=True,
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
        self.assertContains(response, 'design-system.css?v=14')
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

    def test_case_sensitivity_whitespace_and_unknown_credentials(self):
        # Wrong-case username must fail, matching Django's case-sensitive username contract
        wrong_case = self.client.post(
            reverse('login'),
            {'username': 'MEMBER_TEST', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(wrong_case.status_code, 400)
        self.assertFalse(wrong_case.wsgi_request.user.is_authenticated)

        # Unknown username and unknown email must fail
        for identifier in ('missing_user', 'missing_user@biznex.local'):
            resp = self.client.post(
                reverse('login'),
                {'username': identifier, 'password': 'SecurePass123!'},
                HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            )
            self.assertEqual(resp.status_code, 400)
            self.assertFalse(resp.wsgi_request.user.is_authenticated)

        # Case-insensitive email and whitespace-trimmed username succeed
        trimmed = self.client.post(
            reverse('login'),
            {'username': ' member_test ', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(trimmed.status_code, 200)
        self.assertTrue(trimmed.wsgi_request.user.is_authenticated)
        self.client.logout()

        upper_email = self.client.post(
            reverse('login'),
            {'username': 'Member@BIZNEX.LOCAL', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(upper_email.status_code, 200)
        self.assertTrue(upper_email.wsgi_request.user.is_authenticated)

    def test_session_persistence_and_logout_invalidation(self):
        login_resp = self.client.post(
            reverse('login'),
            {'username': 'member_test', 'password': 'SecurePass123!', 'remember': 'on'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(login_resp.status_code, 200)
        self.assertIn('_auth_user_id', self.client.session)

        # Authenticated dashboard and notification count persist with active session
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
        self.assertEqual(self.client.get(reverse('notification_count')).status_code, 200)

        # Logout invalidates session and revokes access to protected routes
        logout_resp = self.client.post(reverse('logout'))
        self.assertRedirects(logout_resp, '/', fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertRedirects(
            self.client.get(reverse('dashboard')),
            f"{reverse('login')}?next={reverse('dashboard')}",
            fetch_redirect_response=False,
        )

    def test_chapter_leader_and_business_owner_role_isolation(self):
        leader_resp = self.client.post(
            reverse('login'),
            {'username': 'leader_test', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(leader_resp.status_code, 200)
        self.assertEqual(leader_resp.json()['role'], 'chapter_leader')
        self.assertEqual(self.client.get(reverse('organization_detail', args=[self.org.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('organization_detail', args=[self.other_org.pk])).status_code, 403)
        self.client.logout()

        owner_resp = self.client.post(
            reverse('login'),
            {'username': 'owner_test', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(owner_resp.status_code, 200)
        self.assertEqual(owner_resp.json()['role'], 'business_owner')
        self.assertEqual(self.client.get(reverse('organization_detail', args=[self.org.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('organization_detail', args=[self.other_org.pk])).status_code, 403)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_full_password_reset_flow_and_invalid_token(self):
        reset_resp = self.client.post(reverse('password_reset'), {'email': 'member@biznex.local'})
        self.assertRedirects(reset_resp, reverse('password_reset_done'), fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)

        match = re.search(r'(/auth/reset/[^\s]+)', mail.outbox[0].body)
        self.assertIsNotNone(match)
        reset_confirm_path = match.group(1)

        confirm_get = self.client.get(reset_confirm_path, follow=True)
        self.assertEqual(confirm_get.status_code, 200)
        set_password_url = confirm_get.redirect_chain[-1][0]

        confirm_post = self.client.post(set_password_url, {
            'new_password1': 'UpdatedPass456!',
            'new_password2': 'UpdatedPass456!',
        })
        self.assertRedirects(confirm_post, reverse('password_reset_complete'), fetch_redirect_response=False)

        # Old password no longer works; new password authenticates
        old_login = self.client.post(
            reverse('login'),
            {'username': 'member_test', 'password': 'SecurePass123!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(old_login.status_code, 400)

        new_login = self.client.post(
            reverse('login'),
            {'username': 'member_test', 'password': 'UpdatedPass456!'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(new_login.status_code, 200)
        self.assertTrue(new_login.wsgi_request.user.is_authenticated)
        self.client.logout()

        # Invalid token renders expired/invalid link notice
        invalid_resp = self.client.get(
            reverse('password_reset_confirm', kwargs={'uidb64': 'MQ', 'token': 'invalid-token'}),
        )
        self.assertEqual(invalid_resp.status_code, 200)
        self.assertContains(invalid_resp, 'invalid or has expired')

    def test_registration_enforces_password_and_email_validation(self):
        weak_resp = self.client.post(reverse('register'), {
            'username': 'weakpw_user',
            'email': 'weakpw@biznex.local',
            'first_name': 'Weak',
            'last_name': 'User',
            'password': '123',
            'password_confirm': '123',
        })
        self.assertEqual(weak_resp.status_code, 200)
        self.assertFalse(User.objects.filter(username='weakpw_user').exists())

        dup_email_resp = self.client.post(reverse('register'), {
            'username': 'unique_user_99',
            'email': 'MEMBER@biznex.local',
            'first_name': 'Dup',
            'last_name': 'Email',
            'password': 'SecurePass123!',
            'password_confirm': 'SecurePass123!',
        })
        self.assertEqual(dup_email_resp.status_code, 200)
        self.assertContains(dup_email_resp, 'An account already uses this email address.')
        self.assertFalse(User.objects.filter(username='unique_user_99').exists())


from io import BytesIO
import tempfile
from PIL import Image
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings


@override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher'])
class LanguageAndAvatarUploadTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            'lang_user',
            email='lang@bmc.local',
            password='Password123!',
            first_name='Arun',
            last_name='Kumar',
        )
        UserProfile.objects.get_or_create(user=self.user)

    def test_language_toggle_switches_between_english_and_tamil(self):
        self.client.force_login(self.user)
        resp_ta = self.client.post(reverse('set_language_preference'), {'language': 'ta', 'next': '/dashboard/'}, follow=True)
        self.assertEqual(resp_ta.status_code, 200)
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.language, 'ta')
        self.assertContains(resp_ta, 'பரிந்துரைகள்')

        resp_en = self.client.post(reverse('set_language_preference'), {'language': 'en', 'next': '/dashboard/'}, follow=True)
        self.assertEqual(resp_en.status_code, 200)
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.language, 'en')
        self.assertContains(resp_en, 'Referrals')

    def test_profile_avatar_upload_validates_image_and_persists_notifications(self):
        self.client.force_login(self.user)
        bad_file = SimpleUploadedFile('not_image.txt', b'not an image', content_type='text/plain')
        bad_resp = self.client.post(reverse('profile'), {
            'first_name': 'Arun',
            'last_name': 'Kumar',
            'email': 'lang@bmc.local',
            'language': 'en',
            'theme_mode': 'light',
            'accent': 'ocean',
            'avatar': bad_file,
        })
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, 'Upload a valid image file.')

        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                buf = BytesIO()
                Image.new('RGB', (16, 16), color=(6, 78, 43)).save(buf, format='PNG')
                good_img = SimpleUploadedFile('avatar.png', buf.getvalue(), content_type='image/png')
                good_resp = self.client.post(reverse('profile'), {
                    'first_name': 'Arun',
                    'last_name': 'Kumar',
                    'email': 'lang@bmc.local',
                    'language': 'ta',
                    'theme_mode': 'dark',
                    'accent': 'ocean',
                    'notify_in_app': 'on',
                    'notify_push': 'on',
                    'avatar': good_img,
                })
                self.assertEqual(good_resp.status_code, 200)
                self.user.profile.refresh_from_db()
                self.assertTrue(bool(self.user.profile.avatar))
                self.assertEqual(self.user.profile.language, 'ta')
                self.assertTrue(self.user.profile.notify_push)
                self.assertFalse(self.user.profile.notify_email)

    def test_profile_website_validation_and_persistence(self):
        self.client.force_login(self.user)
        invalid_resp = self.client.post(reverse('profile'), {
            'first_name': 'Arun',
            'last_name': 'Kumar',
            'email': 'lang@bmc.local',
            'language': 'en',
            'theme_mode': 'light',
            'accent': 'ocean',
            'website': 'not-a-valid-url',
        })
        self.assertEqual(invalid_resp.status_code, 200)
        self.assertContains(invalid_resp, 'Enter a valid website URL')

        valid_resp = self.client.post(reverse('profile'), {
            'first_name': 'Arun',
            'last_name': 'Kumar',
            'email': 'lang@bmc.local',
            'language': 'en',
            'theme_mode': 'light',
            'accent': 'ocean',
            'website': 'https://bmc-madurai.example.com',
        })
        self.assertEqual(valid_resp.status_code, 200)
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.website, 'https://bmc-madurai.example.com')
        refreshed = self.client.get(reverse('profile'))
        self.assertContains(refreshed, 'https://bmc-madurai.example.com')
