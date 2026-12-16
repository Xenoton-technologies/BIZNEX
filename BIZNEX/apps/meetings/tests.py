from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from apps.meetings.views import MeetingForm


class MeetingFormPickerTests(SimpleTestCase):
    def test_date_and_time_fields_use_native_pickers(self):
        form = MeetingForm()

        self.assertEqual(form.fields['date'].widget.input_type, 'date')
        self.assertEqual(form.fields['time'].widget.input_type, 'time')
        self.assertEqual(form.fields['end_time'].widget.input_type, 'time')
        self.assertTrue(form.fields['participants'].widget.allow_multiple_selected)
        self.assertEqual(form.fields['participants'].widget.attrs['class'], 'meeting-participants-select')


class MeetingCreateDatePrefillTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='meetinguser', password='SecurePass123!')
        self.client.force_login(self.user)

    def test_calendar_date_prefills_native_date_field(self):
        response = self.client.get(reverse('meeting_create'), {'date': '2026-03-19'})

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="2026-03-19"')


class MeetingConflictIsolationAndAttendanceTests(TestCase):
    def setUp(self):
        from apps.organizations.models import Organization, OrganizationMembership

        self.admin = User.objects.create_user('meet_admin', password='Password123!')
        self.alice = User.objects.create_user('meet_alice', password='Password123!')
        self.bob = User.objects.create_user('meet_bob', password='Password123!')
        self.carol = User.objects.create_user('meet_carol', password='Password123!')

        self.org = Organization.objects.create(name='Meetings Chapter', slug='meetings-chapter', created_by=self.admin)
        OrganizationMembership.objects.create(organization=self.org, user=self.admin, role='admin', is_active=True)
        OrganizationMembership.objects.create(organization=self.org, user=self.alice, role='employee', is_active=True)
        OrganizationMembership.objects.create(organization=self.org, user=self.bob, role='employee', is_active=True)
        OrganizationMembership.objects.create(organization=self.org, user=self.carol, role='employee', is_active=True)

    def test_parallel_meetings_allowed_for_distinct_participants_and_organization_filter_hides_private_meetings(self):
        from apps.meetings.models import Meeting, MeetingAttendance

        self.client.force_login(self.alice)
        self.client.post(reverse('meeting_create'), {
            'organization': self.org.pk,
            'title': 'Alice & Bob 1-to-1',
            'date': '2026-05-10',
            'time': '10:00',
            'end_time': '11:00',
            'location': 'Room A',
            'participants': [self.bob.pk],
            'action_items': 'Share top 3 referral asks',
            'status': 'scheduled',
            'meeting_type': 'business',
            'reminder_minutes': '15',
            'timezone': 'Asia/Kolkata',
        })
        first = Meeting.objects.get(title='Alice & Bob 1-to-1')

        # Carol & Admin at the exact same time should succeed (different participants)
        self.client.force_login(self.carol)
        resp_carol = self.client.post(reverse('meeting_create'), {
            'organization': self.org.pk,
            'title': 'Carol Private Sync',
            'date': '2026-05-10',
            'time': '10:00',
            'end_time': '11:00',
            'location': 'Room B',
            'participants': [self.admin.pk],
            'status': 'scheduled',
            'meeting_type': 'business',
            'reminder_minutes': '15',
            'timezone': 'Asia/Kolkata',
        })
        self.assertEqual(resp_carol.status_code, 302)
        self.assertTrue(Meeting.objects.filter(title='Carol Private Sync').exists())

        # Bob checking ?organization= filter must NOT see Carol Private Sync
        self.client.force_login(self.bob)
        list_resp = self.client.get(reverse('meeting_list'), {'organization': self.org.pk})
        self.assertContains(list_resp, 'Alice &amp; Bob 1-to-1')
        self.assertNotContains(list_resp, 'Carol Private Sync')

        # Bob checks in for Alice & Bob meeting
        checkin = self.client.post(reverse('meeting_attendance', args=[first.pk]), {'status': 'attended'})
        self.assertEqual(checkin.status_code, 302)
        self.assertTrue(MeetingAttendance.objects.filter(meeting=first, user=self.bob, status='attended').exists())
