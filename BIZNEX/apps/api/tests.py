from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.events.models import Event
from apps.meetings.models import Meeting
from apps.members.models import MemberProfile
from apps.notifications.models import Notification
from apps.organizations.models import Organization, OrganizationMembership
from apps.referrals.models import Referral


class VersionedAPITests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='api-alice', email='alice@biznex.test',
            password='SecurePass123!',
        )
        self.other_user = User.objects.create_user(
            username='api-bob', email='bob@biznex.test',
            password='SecurePass123!',
        )
        self.org = Organization.objects.create(
            name='Alice Network', slug='alice-network', created_by=self.user,
        )
        self.other_org = Organization.objects.create(
            name='Bob Network', slug='bob-network', created_by=self.other_user,
        )
        OrganizationMembership.objects.create(
            organization=self.org, user=self.user, role='admin',
        )
        OrganizationMembership.objects.create(
            organization=self.org, user=self.other_user, role='employee',
        )
        OrganizationMembership.objects.create(
            organization=self.other_org, user=self.other_user, role='admin',
        )
        self.member = MemberProfile.objects.create(
            user=self.other_user, organization=self.org,
            business_name='Bob Design', skills='design',
        )
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_api_requires_authentication_and_scopes_organizations(self):
        anonymous = APIClient().get('/api/v1/organizations/')
        self.assertEqual(anonymous.status_code, 401)

        response = self.client.get('/api/v1/organizations/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['id'], self.org.pk)
        inaccessible = self.client.get(f'/api/v1/organizations/{self.other_org.pk}/')
        self.assertEqual(inaccessible.status_code, 404)

    def test_member_directory_is_searchable_and_organization_scoped(self):
        response = self.client.get('/api/v1/business-directory/?search=design')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['count'], 1)
        self.assertEqual(response.data['results'][0]['id'], self.member.pk)
        self.assertEqual(response.data['results'][0]['business_name'], 'Bob Design')

    def test_profile_and_theme_preferences_are_saved_to_user(self):
        response = self.client.patch(
            '/api/v1/profile/',
            {'first_name': 'Alice', 'theme_mode': 'system', 'accent': 'lavender'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.theme_mode, 'system')
        self.assertEqual(self.user.profile.accent, 'lavender')
        self.assertEqual(self.user.first_name, 'Alice')

        invalid = self.client.patch(
            '/api/v1/profile/', {'accent': 'invalid'}, format='json',
        )
        self.assertEqual(invalid.status_code, 400)

    def test_theme_switch_endpoint_persists_without_page_reload(self):
        self.client.force_authenticate(user=None)
        self.assertTrue(self.client.login(username='api-alice', password='SecurePass123!'))
        response = self.client.post(
            reverse('save_theme_preference'),
            {'theme_mode': 'dark', 'accent': 'sky'},
        )
        self.assertEqual(response.status_code, 200)
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.theme_mode, 'dark')
        self.assertEqual(self.user.profile.accent, 'sky')

    def test_referrals_only_return_records_for_the_request_user(self):
        own_referral = Referral.objects.create(
            organization=self.org, sender=self.user, recipient=self.other_user,
            title='A related introduction', description='A referral visible to Alice',
        )
        Referral.objects.create(
            organization=self.other_org, sender=self.other_user, recipient=self.other_user,
            title='Private referral', description='Another organization',
        )
        response = self.client.get('/api/v1/referrals/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row['id'] for row in response.data['results']], [own_referral.pk])

    def test_meeting_creation_checks_conflicts_and_notifies_participants(self):
        tomorrow = timezone.localdate() + timedelta(days=1)
        payload = {
            'organization': self.org.pk,
            'title': 'First meeting',
            'date': tomorrow.isoformat(),
            'time': '10:00',
            'end_time': '10:30',
            'participants': [self.other_user.pk],
        }
        created = self.client.post('/api/v1/meetings/', payload, format='json')
        self.assertEqual(created.status_code, 201, created.data)
        self.assertTrue(Notification.objects.filter(
            user=self.other_user, title='New Meeting Scheduled',
        ).exists())

        conflict = dict(payload, title='Overlapping meeting', time='10:15', end_time='10:45')
        response = self.client.post('/api/v1/meetings/', conflict, format='json')
        self.assertEqual(response.status_code, 400)
        self.assertIn('time', response.data)

    def test_notifications_are_private_and_can_be_marked_read(self):
        own = Notification.objects.create(user=self.user, title='For Alice', message='Private')
        Notification.objects.create(user=self.other_user, title='For Bob', message='Private')
        response = self.client.get('/api/v1/notifications/')
        self.assertEqual(response.data['count'], 1)
        marked = self.client.post(f'/api/v1/notifications/{own.pk}/read/')
        self.assertEqual(marked.status_code, 200)
        own.refresh_from_db()
        self.assertTrue(own.is_read)

    def test_token_login_refresh_and_revocable_logout(self):
        anonymous = APIClient()
        login = anonymous.post(
            '/api/v1/auth/login/',
            {'username': self.user.username, 'password': 'SecurePass123!'},
            format='json',
        )
        self.assertEqual(login.status_code, 200)
        refresh = login.data['refresh']
        anonymous.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        logout = anonymous.post('/api/v1/auth/logout/', {'refresh': refresh}, format='json')
        self.assertEqual(logout.status_code, 204)
        refresh_response = APIClient().post(
            '/api/v1/auth/token/refresh/', {'refresh': refresh}, format='json',
        )
        self.assertEqual(refresh_response.status_code, 401)

    def test_dashboard_appearance_and_mobile_navigation_render(self):
        self.client.force_authenticate(user=None)
        self.assertTrue(self.client.login(username='api-alice', password='SecurePass123!'))
        session_client = self.client
        response = session_client.get('/dashboard/')
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'mobile-bottom-nav')
        self.assertContains(response, 'id="menuToggle"')
        self.assertNotContains(response, 'Here is what is happening across your organizations.')
        self.assertContains(response, 'data-stat="active_organizations"')

        stats = session_client.get('/api/dashboard-stats/')
        self.assertEqual(stats.status_code, 200)
        self.assertEqual(stats.json()['stats']['active_organizations'], 1)
        self.assertEqual(stats.json()['stats']['active_members'], 1)

    def test_api_password_reset_uses_generic_success_response(self):
        response = APIClient().post(
            '/api/v1/auth/password-reset/',
            {'email': 'unknown@biznex.test'},
            format='json',
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn('If an account exists', response.data['detail'])

    def test_v1_dashboard_availability_closed_business_and_learning_credits(self):
        from datetime import time
        from decimal import Decimal
        from django.utils import timezone
        from apps.members.models import LearningCredit, MemberAvailability
        from apps.referrals.models import ClosedBusinessRecord

        MemberAvailability.objects.create(
            member=self.member,
            date=timezone.localdate(),
            start_time=time(10, 0),
            end_time=time(12, 0),
            status='available',
            timezone='UTC',
        )
        ClosedBusinessRecord.objects.create(
            organization=self.org,
            recorded_by=self.user,
            beneficiary=self.other_user,
            amount=Decimal('12000.00'),
            currency='INR',
            status='approved',
            approved_by=self.user,
            closed_date=timezone.localdate(),
        )
        LearningCredit.objects.create(
            organization=self.org,
            member=self.member,
            title='API Certification',
            credits=Decimal('3.00'),
            activity_date=timezone.localdate(),
            status='approved',
            approved_by=self.user,
        )

        resp_dash = self.client.get('/api/v1/dashboard/?period=6m')
        self.assertEqual(resp_dash.status_code, 200)
        self.assertIn('metrics', resp_dash.data)
        self.assertIn('chart', resp_dash.data)
        self.assertIn('profile_optimization', resp_dash.data)

        resp_avail = self.client.get('/api/v1/availability/')
        self.assertEqual(resp_avail.status_code, 200)
        self.assertEqual(len(resp_avail.data['results']), 1)

        resp_cb = self.client.get('/api/v1/closed-business/')
        self.assertEqual(resp_cb.status_code, 200)
        self.assertEqual(resp_cb.data['results'][0]['amount'], 12000.0)

        resp_ceu = self.client.get('/api/v1/learning-credits/')
        self.assertEqual(resp_ceu.status_code, 200)
        self.assertEqual(resp_ceu.data['results'][0]['credits'], 3.0)

    def test_v1_idempotency_optimistic_version_conflict_checkin_tasks_palms_and_sync(self):
        from datetime import time

        # Idempotent referral creation prevents duplicate rows when same Idempotency-Key sent twice
        ref_payload = {
            'organization': self.org.pk,
            'recipient': self.other_user.pk,
            'title': 'Mobile Idempotent Referral',
            'description': 'Created from Flutter offline queue.',
            'priority': 'high',
        }
        headers = {'HTTP_IDEMPOTENCY_KEY': 'flutter-ref-uuid-001'}
        first_ref = self.client.post('/api/v1/referrals/', ref_payload, format='json', **headers)
        second_ref = self.client.post('/api/v1/referrals/', ref_payload, format='json', **headers)
        self.assertEqual(first_ref.status_code, 201)
        self.assertEqual(second_ref.status_code, 201)
        self.assertEqual(first_ref.data['id'], second_ref.data['id'])
        self.assertEqual(Referral.objects.filter(title='Mobile Idempotent Referral').count(), 1)

        # Optimistic version conflict returns 409 Conflict when stale version passed
        ref_id = first_ref.data['id']
        stale_patch = self.client.patch(
            f'/api/v1/referrals/{ref_id}/',
            {'title': 'Stale Update Attempt', 'version': 99},
            format='json',
        )
        self.assertEqual(stale_patch.status_code, 409)

        # POST /api/v1/tasks/ + toggle
        task_create = self.client.post('/api/v1/tasks/', {
            'organization': self.org.pk,
            'title': 'Follow up mobile client',
        }, format='json')
        self.assertEqual(task_create.status_code, 201)
        task_id = task_create.data['id']
        toggle_resp = self.client.post('/api/v1/tasks/', {'action': 'toggle', 'task_id': task_id}, format='json')
        self.assertEqual(toggle_resp.status_code, 200)
        self.assertEqual(toggle_resp.data['status'], 'completed')

        # POST /api/v1/meetings/<pk>/checkin/ QR check-in + duplicate prevention
        meeting = Meeting.objects.create(
            organization=self.org,
            title='Chapter Weekly Sync',
            date=timezone.localdate(),
            time=time(8, 0),
            created_by=self.user,
        )
        first_chk = self.client.post(f'/api/v1/meetings/{meeting.pk}/checkin/', {'code': meeting.checkin_code}, format='json')
        self.assertEqual(first_chk.status_code, 200)
        self.assertFalse(first_chk.data['already_checked_in'])
        second_chk = self.client.post(f'/api/v1/meetings/{meeting.pk}/checkin/', {'code': meeting.checkin_code}, format='json')
        self.assertTrue(second_chk.data['already_checked_in'])

        # Smart matching, coach, PALMS, chapter health & sync delta endpoints
        for endpoint in (
            '/api/v1/matching/?q=design',
            '/api/v1/coach/',
            f'/api/v1/palms/?organization={self.org.pk}',
            f'/api/v1/chapter-health/?organization={self.org.pk}',
            '/api/v1/sync/',
        ):
            r = self.client.get(endpoint)
            self.assertEqual(r.status_code, 200, msg=f'Expected 200 from {endpoint}')
