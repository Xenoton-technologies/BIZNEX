from datetime import timedelta

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.events.views import EventForm
from apps.events.models import Event, Visitor
from apps.notifications.models import Notification
from apps.organizations.models import Organization


class EventFormPickerTests(SimpleTestCase):
    def test_date_and_time_fields_use_native_pickers(self):
        form = EventForm()

        self.assertEqual(form.fields['date'].widget.input_type, 'date')
        self.assertEqual(form.fields['time'].widget.input_type, 'time')


class PublicVisitorRegistrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user('event-owner', password='TestPass123!')
        self.organization = Organization.objects.create(
            name='Public Event Chapter',
            slug='public-event-chapter',
            created_by=self.owner,
        )
        self.public_event = Event.objects.create(
            organization=self.organization,
            title='Open Networking Night',
            date=timezone.localdate() + timedelta(days=3),
            time='18:00',
            location='Chapter Hall',
            is_public=True,
            created_by=self.owner,
        )
        self.private_event = Event.objects.create(
            organization=self.organization,
            title='Members Only',
            date=timezone.localdate() + timedelta(days=4),
            time='18:00',
            is_public=False,
            created_by=self.owner,
        )

    def test_public_token_portal_registers_minimal_visitor_data(self):
        portal_url = reverse('public_visitor_registration', args=[self.public_event.registration_token])
        self.assertEqual(self.client.get(portal_url).status_code, 200)
        self.assertEqual(self.client.get(reverse('public_visitor_registration', args=[self.private_event.registration_token])).status_code, 404)

        response = self.client.post(portal_url, {
            'name': 'Public Guest',
            'email': 'guest@example.test',
            'phone': '5551234',
            'business_category': '',
            'website': '',
        })
        self.assertEqual(response.status_code, 200)
        visitor = Visitor.objects.get(event=self.public_event, email='guest@example.test')
        self.assertFalse(visitor.attended)
        self.assertEqual(visitor.follow_up_status, 'new')
        self.assertContains(response, "You're registered!")
        self.assertTrue(Notification.objects.filter(user=self.owner, title='Visitor Registered').exists())

    def test_public_portal_honeypot_and_rate_limit_reject_abuse(self):
        portal_url = reverse('public_visitor_registration', args=[self.public_event.registration_token])
        trapped = self.client.post(portal_url, {
            'name': 'Bot', 'email': 'bot@example.test', 'phone': '',
            'business_category': '', 'website': 'spam',
        })
        self.assertEqual(trapped.status_code, 200)
        self.assertFalse(Visitor.objects.filter(event=self.public_event).exists())

        for index in range(10):
            response = self.client.post(portal_url, {
                'name': f'Guest {index}',
                'email': f'guest-{index}@example.test',
                'phone': '',
                'business_category': '',
                'website': '',
            }, REMOTE_ADDR='192.0.2.88')
            self.assertEqual(response.status_code, 200)
        limited = self.client.post(portal_url, {
            'name': 'Guest 11',
            'email': 'guest-11@example.test',
            'phone': '',
            'business_category': '',
            'website': '',
        }, REMOTE_ADDR='192.0.2.88')
        self.assertEqual(limited.status_code, 429)
        self.assertEqual(Visitor.objects.filter(event=self.public_event).count(), 10)

    def test_duplicate_email_registration_and_visitor_convert_to_lead(self):
        from apps.crm.models import Lead
        from apps.organizations.models import OrganizationMembership

        OrganizationMembership.objects.create(
            organization=self.organization, user=self.owner, role='admin', is_active=True,
        )
        portal_url = reverse('public_visitor_registration', args=[self.public_event.registration_token])
        self.client.post(portal_url, {
            'name': 'Repeat Guest',
            'email': 'repeat@example.test',
            'phone': '5559999',
            'business_category': '',
            'website': '',
        })
        dup = self.client.post(portal_url, {
            'name': 'Repeat Guest',
            'email': 'REPEAT@example.test',
            'phone': '5559999',
            'business_category': '',
            'website': '',
        })
        self.assertEqual(dup.status_code, 200)
        self.assertContains(dup, 'Already registered!')
        self.assertEqual(Visitor.objects.filter(event=self.public_event, email__iexact='repeat@example.test').count(), 1)

        visitor = Visitor.objects.get(event=self.public_event, email='repeat@example.test')
        self.client.force_login(self.owner)
        convert = self.client.post(reverse('visitor_convert_to_lead', args=[visitor.pk]))
        self.assertEqual(convert.status_code, 302)
        visitor.refresh_from_db()
        self.assertIsNotNone(visitor.converted_lead_id)
        self.assertEqual(visitor.follow_up_status, 'closed')
        self.assertTrue(Lead.objects.filter(pk=visitor.converted_lead_id, organization=self.organization).exists())

        # F04 Visitor pipeline view, stage transition, internal duplicate guard, event edit & delete
        pipeline_resp = self.client.get(reverse('visitor_pipeline'))
        self.assertEqual(pipeline_resp.status_code, 200)
        self.assertContains(pipeline_resp, 'Repeat Guest')

        stage_resp = self.client.post(reverse('visitor_stage_update', args=[visitor.pk]), {
            'stage': 'second_visit',
            'follow_up_notes': 'Confirmed second visit next Friday.',
        })
        self.assertEqual(stage_resp.status_code, 302)
        visitor.refresh_from_db()
        self.assertEqual(visitor.stage, 'second_visit')
        self.assertTrue(visitor.attended)

        dup_internal = self.client.post(reverse('event_detail', args=[self.public_event.pk]), {
            'name': 'Repeat Duplicate',
            'email': 'repeat@example.test',
            'phone': '5559999',
        }, follow=True)
        self.assertEqual(Visitor.objects.filter(event=self.public_event, email__iexact='repeat@example.test').count(), 1)
        self.assertContains(dup_internal, 'already registered')

        edit_event = self.client.post(reverse('event_edit', args=[self.public_event.pk]), {
            'organization': self.organization.pk,
            'title': 'Updated Chapter Summit',
            'date': self.public_event.date.isoformat(),
            'time': '10:30',
            'location': 'Main Hall',
            'is_public': 'on',
        })
        self.assertEqual(edit_event.status_code, 302)
        self.public_event.refresh_from_db()
        self.assertEqual(self.public_event.title, 'Updated Chapter Summit')

        self.assertEqual(self.client.post(reverse('visitor_delete', args=[visitor.pk])).status_code, 302)
        self.assertFalse(Visitor.objects.filter(pk=visitor.pk).exists())
