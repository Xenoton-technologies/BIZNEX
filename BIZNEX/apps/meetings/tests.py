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
