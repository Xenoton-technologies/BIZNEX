from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Notification


class NotificationCountEndpointTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='notify_user',
            email='notify@biznex.local',
            password='SecurePass123!',
        )
        Notification.objects.create(
            user=self.user,
            title='Unread item',
            message='Test unread notification',
            is_read=False,
        )
        Notification.objects.create(
            user=self.user,
            title='Read item',
            message='Test read notification',
            is_read=True,
        )

    def test_unauthenticated_notification_count_returns_401_json_without_redirect(self):
        response = self.client.get(reverse('notification_count'))
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response['Content-Type'], 'application/json')
        self.assertEqual(response.json()['authenticated'], False)

    def test_authenticated_notification_count_returns_unread_count(self):
        self.client.login(username='notify_user', password='SecurePass123!')
        response = self.client.get(reverse('notification_count'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'count': 1})
