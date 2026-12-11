from django.test import SimpleTestCase

from apps.events.views import EventForm


class EventFormPickerTests(SimpleTestCase):
    def test_date_and_time_fields_use_native_pickers(self):
        form = EventForm()

        self.assertEqual(form.fields['date'].widget.input_type, 'date')
        self.assertEqual(form.fields['time'].widget.input_type, 'time')
