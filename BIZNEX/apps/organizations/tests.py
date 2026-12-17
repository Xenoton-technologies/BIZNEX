from io import BytesIO
import tempfile
from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

# Create your tests here.
from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from apps.members.models import MemberProfile
from apps.notifications.models import Notification

from .models import (
    ChapterDocument,
    ChapterEmailCampaign,
    ChapterGoal,
    ChapterMessage,
    ChapterNews,
    GalleryPhoto,
    MemberConnection,
    MemberTestimonial,
    NetworkGroup,
    Organization,
    OrganizationMembership,
)


class OrganizationIsolationTests(TestCase):
    def setUp(self):
        self.user_a = User.objects.create_user('alice', password='test-pass-123')
        self.user_b = User.objects.create_user('bob', password='test-pass-123')
        self.org_a = Organization.objects.create(name='Alpha Group', slug='alpha-group', created_by=self.user_a)
        self.org_b = Organization.objects.create(name='Beta Group', slug='beta-group', created_by=self.user_b)
        OrganizationMembership.objects.create(organization=self.org_a, user=self.user_a, role='admin')

    def test_user_cannot_access_unrelated_organization(self):
        self.client.login(username='alice', password='test-pass-123')
        response = self.client.get(reverse('organization_detail', args=[self.org_b.pk]))
        self.assertEqual(response.status_code, 403)

    def test_organization_member_can_access_owned_record(self):
        self.client.login(username='alice', password='test-pass-123')
        response = self.client.get(reverse('organization_detail', args=[self.org_a.pk]))
        self.assertEqual(response.status_code, 200)

    def test_admin_page_requires_authorization(self):
        response = self.client.get('/admin/')
        self.assertEqual(response.status_code, 302)


class NetworkPortalTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user('chapter-admin', email='chapter-admin@example.test', password='test-pass-123')
        self.member_user = User.objects.create_user(
            'network-member', email='nila@example.test', password='test-pass-123', first_name='Nila',
        )
        self.outsider = User.objects.create_user('outsider', password='test-pass-123')
        self.organization = Organization.objects.create(
            name='North Chapter', slug='north-chapter', created_by=self.admin,
        )
        self.other_organization = Organization.objects.create(
            name='South Chapter', slug='south-chapter', created_by=self.outsider,
        )
        OrganizationMembership.objects.create(
            organization=self.organization, user=self.admin, role='admin',
        )
        OrganizationMembership.objects.create(
            organization=self.organization, user=self.member_user, role='employee',
        )
        OrganizationMembership.objects.create(
            organization=self.other_organization, user=self.outsider, role='admin',
        )
        self.member = MemberProfile.objects.create(
            organization=self.organization,
            user=self.member_user,
            business_name='Nila Design Studio',
        )

    def test_sidebar_destinations_render_and_keep_existing_options(self):
        self.client.force_login(self.admin)
        for route_name in (
            'network_group_list', 'network_connections', 'network_testimonials',
            'network_gallery', 'chapter_overview', 'chapter_report', 'chapter_goals',
            'chapter_news', 'chapter_email', 'chapter_documents', 'chapter_messages',
        ):
            with self.subTest(route=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)
        dashboard = self.client.get(reverse('dashboard'))
        self.assertContains(dashboard, 'NETWORK')
        self.assertContains(dashboard, 'OPERATIONS')
        self.assertContains(dashboard, 'REPORTS')
        for existing_label in ('Organizations', 'Members', 'Business Directory', 'Referrals', 'Calendar', 'Meetings', 'CRM &amp; Leads', 'Events', 'Visitors', 'AI Assistant', 'Notifications', 'Settings', 'Logout'):
            self.assertContains(dashboard, existing_label)
        groups_page = self.client.get(reverse('network_group_list'))
        self.assertContains(groups_page, 'aria-label="Breadcrumb"')
        self.assertContains(groups_page, 'My Groups')
        self.assertContains(groups_page, 'id="groupsFilterToggle"')
        self.assertContains(groups_page, 'Search groups')
        self.assertContains(groups_page, 'Add Group')
        self.assertContains(groups_page, 'class="groups-grid"')
        operations = self.client.get(reverse('chapter_overview'), {'organization': self.organization.pk})
        for action in ('Manage Visitors', 'Meeting Management', 'Manage Goals', 'Create Email', 'Manage News', 'Visitor Registration Portal', 'Upcoming Events', 'Documents', 'Unread Messages'):
            self.assertContains(operations, action)

    def test_active_chapter_member_can_create_group_with_chapter_members(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('network_group_list'), {
            'organization': self.organization.pk,
            'name': 'Women in Trade',
            'group_type': 'industry',
            'description': 'A focused network circle.',
            'members': [self.member_user.pk],
        })
        group = NetworkGroup.objects.get(name='Women in Trade')
        self.assertRedirects(response, reverse('network_group_detail', args=[group.pk]))
        self.assertQuerySetEqual(group.members.all(), [self.member_user], transform=lambda user: user)

        self.client.force_login(self.member_user)
        response = self.client.post(reverse('network_group_list'), {
            'organization': self.organization.pk,
            'name': 'Member Created Group',
            'group_type': 'other',
            'description': '',
            'members': [self.member_user.pk],
        })
        created_group = NetworkGroup.objects.get(name='Member Created Group')
        self.assertRedirects(response, reverse('network_group_detail', args=[created_group.pk]))
        self.assertTrue(created_group.members.filter(pk=self.member_user.pk).exists())

    def test_group_search_type_filter_and_my_groups_use_database_records(self):
        industry_group = NetworkGroup.objects.create(
            organization=self.organization,
            name='Creative Founders',
            group_type='industry',
            description='Share creative referrals.',
            created_by=self.admin,
        )
        other_group = NetworkGroup.objects.create(
            organization=self.organization,
            name='Morning Meetup',
            group_type='social',
            description='Meet every month.',
            created_by=self.admin,
        )
        industry_group.members.add(self.member_user)
        self.client.force_login(self.member_user)

        search = self.client.get(reverse('network_group_list'), {'q': 'creative'})
        self.assertContains(search, 'Creative Founders')
        self.assertContains(search, 'Joined')
        self.assertNotContains(search, 'Morning Meetup')

        filtered = self.client.get(reverse('network_group_list'), {'type': 'social'})
        self.assertContains(filtered, 'Morning Meetup')
        self.assertNotContains(filtered, 'Creative Founders')

        mine = self.client.get(reverse('network_group_list'), {'my_groups': '1'})
        self.assertContains(mine, 'Creative Founders')
        self.assertNotContains(mine, 'Morning Meetup')
        self.assertEqual(mine.context['total_groups'], 1)

    def test_chapter_member_can_join_and_leave_group(self):
        group = NetworkGroup.objects.create(
            organization=self.organization,
            name='Referral Partners',
            group_type='referrals',
            created_by=self.admin,
        )
        self.client.force_login(self.member_user)
        response = self.client.post(reverse('network_group_join', args=[group.pk, 'join']))
        self.assertRedirects(response, reverse('network_group_list'))
        self.assertTrue(group.members.filter(pk=self.member_user.pk).exists())
        self.assertContains(self.client.get(reverse('network_group_list'), {'my_groups': '1'}), 'Joined')

        response = self.client.post(reverse('network_group_join', args=[group.pk, 'leave']))
        self.assertRedirects(response, reverse('network_group_list'))
        self.assertFalse(group.members.filter(pk=self.member_user.pk).exists())

    def test_user_outside_group_chapter_cannot_join(self):
        group = NetworkGroup.objects.create(
            organization=self.organization,
            name='Chapter Circle',
            created_by=self.admin,
        )
        self.client.force_login(self.outsider)
        response = self.client.post(reverse('network_group_join', args=[group.pk, 'join']))
        self.assertEqual(response.status_code, 404)
        self.assertFalse(group.members.filter(pk=self.outsider.pk).exists())

    def test_group_cover_image_is_uploaded_and_access_protected(self):
        image_buffer = BytesIO()
        Image.new('RGB', (2, 2), color='red').save(image_buffer, format='PNG')
        image_bytes = image_buffer.getvalue()
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.force_login(self.admin)
                response = self.client.post(reverse('network_group_list'), {
                    'organization': self.organization.pk,
                    'name': 'Founders Circle',
                    'group_type': 'learning',
                    'description': 'Monthly peer learning.',
                    'members': [self.member_user.pk],
                    'image': SimpleUploadedFile('group-cover.png', image_bytes, content_type='image/png'),
                })
                group = NetworkGroup.objects.get(name='Founders Circle')
                self.assertRedirects(response, reverse('network_group_detail', args=[group.pk]))
                image_response = self.client.get(reverse('network_group_image', args=[group.pk]))
                self.assertEqual(image_response.status_code, 200)
                self.assertEqual(b''.join(image_response.streaming_content), image_bytes)
                image_response.close()

                self.client.force_login(self.outsider)
                self.assertEqual(self.client.get(f'/media/{group.image.name}').status_code, 404)

    def test_connections_are_requested_accepted_and_notified(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('network_connections'), {'member': self.member.pk})
        self.assertRedirects(response, reverse('network_connections'))
        connection = MemberConnection.objects.get(requester=self.admin, recipient=self.member_user)
        self.assertTrue(Notification.objects.filter(user=self.member_user, title='New connection request').exists())

        self.client.force_login(self.member_user)
        response = self.client.post(reverse('connection_update', args=[connection.pk, 'accept']))
        self.assertRedirects(response, reverse('network_connections'))
        connection.refresh_from_db()
        self.assertEqual(connection.status, 'accepted')
        self.assertTrue(Notification.objects.filter(user=self.admin, title='Connection request updated').exists())

    def test_connection_request_cannot_target_another_chapter(self):
        outsider_profile = MemberProfile.objects.create(
            organization=self.other_organization,
            user=self.outsider,
            business_name='Outside Business',
        )
        self.client.force_login(self.admin)
        response = self.client.post(reverse('network_connections'), {'member': outsider_profile.pk})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(MemberConnection.objects.exists())

    def test_testimonials_are_chapter_scoped_and_member_cannot_recommend_self(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('network_testimonials'), {
            'member': self.member.pk,
            'content': 'Nila is a thoughtful and reliable partner.',
        })
        self.assertRedirects(response, reverse('network_testimonials'))
        self.assertEqual(MemberTestimonial.objects.get().organization, self.organization)

        self.client.force_login(self.member_user)
        response = self.client.post(reverse('network_testimonials'), {
            'member': self.member.pk,
            'content': 'A self testimonial should not be allowed.',
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(MemberTestimonial.objects.count(), 1)

    def test_gallery_upload_validates_image_and_chapter_access(self):
        image_buffer = BytesIO()
        Image.new('RGB', (1, 1), color='blue').save(image_buffer, format='PNG')
        png_bytes = image_buffer.getvalue()
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.force_login(self.admin)
                response = self.client.post(reverse('network_gallery'), {
                    'organization': self.organization.pk,
                    'caption': 'Chapter breakfast',
                    'image': SimpleUploadedFile('breakfast.png', png_bytes, content_type='image/png'),
                })
                self.assertRedirects(response, reverse('network_gallery'))
                photo = GalleryPhoto.objects.get()
                self.assertEqual(photo.organization, self.organization)
                self.assertTrue(photo.image.storage.exists(photo.image.name))
                image_response = self.client.get(reverse('network_gallery_image', args=[photo.pk]))
                self.assertEqual(image_response.status_code, 200)
                self.assertEqual(image_response['X-Content-Type-Options'], 'nosniff')
                self.assertEqual(b''.join(image_response.streaming_content), png_bytes)
                image_response.close()

                unauthorized = self.client_class()
                self.assertEqual(
                    unauthorized.get(f'/media/{photo.image.name}').status_code,
                    302,
                )
                self.client.force_login(self.outsider)
                self.assertEqual(
                    self.client.get(f'/media/{photo.image.name}').status_code,
                    404,
                )

                self.client.force_login(self.admin)
                response = self.client.post(reverse('network_gallery'), {
                    'organization': self.other_organization.pk,
                    'caption': 'Unauthorized chapter',
                    'image': SimpleUploadedFile('invalid.txt', b'not an image', content_type='text/plain'),
                })
                self.assertEqual(response.status_code, 200)
                self.assertEqual(GalleryPhoto.objects.count(), 1)

    def test_chapter_overview_and_report_only_show_accessible_chapter(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse('chapter_overview'), {'organization': self.organization.pk})
        self.assertContains(response, 'North Chapter')
        self.assertNotContains(response, 'South Chapter')
        report = self.client.get(reverse('chapter_report'), {'organization': self.organization.pk})
        self.assertContains(report, 'North Chapter')
        self.assertNotContains(report, 'South Chapter')
        forbidden = self.client.get(reverse('chapter_report'), {'organization': self.other_organization.pk})
        self.assertNotContains(forbidden, 'South Chapter')

    def test_chapter_goals_are_created_updated_and_scoped(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('chapter_goals'), {
            'organization': self.organization.pk,
            'title': 'Quarterly introductions',
            'description': 'Create measurable introductions.',
            'metric': 'referrals',
            'target_value': 10,
            'current_value': 2,
            'start_date': timezone.localdate().isoformat(),
            'end_date': (timezone.localdate() + timedelta(days=30)).isoformat(),
            'status': 'active',
        })
        goal = ChapterGoal.objects.get(title='Quarterly introductions')
        self.assertRedirects(response, f"{reverse('chapter_goals')}?organization={self.organization.pk}")
        response = self.client.post(reverse('chapter_goal_update', args=[goal.pk]), {
            'current_value': 5,
            'status': 'active',
        })
        self.assertRedirects(response, f"{reverse('chapter_goals')}?organization={self.organization.pk}")
        goal.refresh_from_db()
        self.assertEqual(goal.current_value, 5)
        self.assertEqual(goal.progress_percent, 50)

        self.client.force_login(self.member_user)
        self.client.post(reverse('chapter_goal_update', args=[goal.pk]), {'current_value': 6, 'status': 'active'})
        goal.refresh_from_db()
        self.assertEqual(goal.current_value, 5)

    def test_chapter_news_publish_and_visibility_follow_chapter_scope(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('chapter_news'), {
            'organization': self.organization.pk,
            'title': 'Monthly member meeting',
            'body': 'Bring your business introductions.',
            'is_published': 'on',
        })
        self.assertRedirects(response, f"{reverse('chapter_news')}?organization={self.organization.pk}")
        self.assertTrue(ChapterNews.objects.filter(title='Monthly member meeting', organization=self.organization).exists())
        self.client.force_login(self.member_user)
        chapter = self.client.get(reverse('chapter_overview'), {'organization': self.organization.pk})
        self.assertContains(chapter, 'Monthly member meeting')
        other_chapter = self.client.get(reverse('chapter_overview'), {'organization': self.other_organization.pk})
        self.assertNotContains(other_chapter, 'Monthly member meeting')

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_chapter_email_sends_private_copies_and_records_delivery(self):
        from django.core import mail

        self.client.force_login(self.admin)
        response = self.client.post(reverse('chapter_email'), {
            'organization': self.organization.pk,
            'subject': 'Chapter update',
            'body': 'Welcome to the monthly meeting.',
            'confirm_send': 'on',
        })
        self.assertRedirects(response, f"{reverse('chapter_email')}?organization={self.organization.pk}")
        campaign = ChapterEmailCampaign.objects.get(subject='Chapter update')
        self.assertEqual(campaign.status, 'sent')
        self.assertEqual(campaign.recipient_count, 2)
        self.assertEqual(len(mail.outbox), 2)
        self.assertTrue(all(len(email.to) == 1 for email in mail.outbox))

    def test_chapter_documents_upload_download_and_enforce_access(self):
        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.client.force_login(self.admin)
                response = self.client.post(reverse('chapter_documents'), {
                    'organization': self.organization.pk,
                    'title': 'Welcome guide',
                    'description': 'New member guide.',
                    'file': SimpleUploadedFile('guide.txt', b'Welcome to the chapter.', content_type='text/plain'),
                })
                self.assertRedirects(response, f"{reverse('chapter_documents')}?organization={self.organization.pk}")
                document = ChapterDocument.objects.get(title='Welcome guide')
                download = self.client.get(reverse('chapter_document_download', args=[document.pk]))
                self.assertEqual(download.status_code, 200)
                self.assertEqual(b''.join(download.streaming_content), b'Welcome to the chapter.')
                download.close()
                self.client.force_login(self.outsider)
                self.assertEqual(self.client.get(reverse('chapter_document_download', args=[document.pk])).status_code, 404)
                self.assertEqual(self.client.get(f'/media/{document.file.name}').status_code, 404)

    def test_chapter_messages_are_private_and_mark_read(self):
        self.client.force_login(self.admin)
        response = self.client.post(reverse('chapter_messages'), {
            'organization': self.organization.pk,
            'recipient': self.member_user.pk,
            'subject': 'Referral follow-up',
            'body': 'Can we review the introduction this week?',
        })
        self.assertRedirects(response, f"{reverse('chapter_messages')}?organization={self.organization.pk}")
        chapter_message = ChapterMessage.objects.get(subject='Referral follow-up')
        self.client.force_login(self.member_user)
        inbox = self.client.get(reverse('chapter_messages'), {'organization': self.organization.pk})
        self.assertContains(inbox, '1 unread')
        detail = self.client.get(reverse('chapter_message_detail', args=[chapter_message.pk]))
        self.assertContains(detail, 'Can we review the introduction')
        chapter_message.refresh_from_db()
        self.assertIsNotNone(chapter_message.read_at)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(reverse('chapter_message_detail', args=[chapter_message.pk])).status_code, 404)

    def test_community_feed_organization_edit_and_audit_logs(self):
        from apps.organizations.models import AuditLog, GroupComment, GroupPost

        group = NetworkGroup.objects.create(
            organization=self.organization,
            name='Madurai Founders Circle',
            description='Weekly collaboration group.',
            created_by=self.admin,
        )
        group.members.add(self.member_user)

        self.client.force_login(self.member_user)
        post_resp = self.client.post(reverse('network_group_detail', args=[group.pk]), {
            'action': 'create_post',
            'body': 'Looking for B2B SaaS partners in Madurai.',
        })
        self.assertEqual(post_resp.status_code, 302)
        post = GroupPost.objects.get(group=group, author=self.member_user)

        comment_resp = self.client.post(reverse('network_group_detail', args=[group.pk]), {
            'action': 'add_comment',
            'post_id': post.pk,
            'body': 'Happy to connect!',
        })
        self.assertEqual(comment_resp.status_code, 302)
        self.assertTrue(GroupComment.objects.filter(post=post, author=self.member_user).exists())

        like_resp = self.client.post(reverse('network_group_detail', args=[group.pk]), {
            'action': 'toggle_like',
            'post_id': post.pk,
        })
        self.assertEqual(like_resp.status_code, 302)
        self.assertEqual(post.liked_by.count(), 1)

        # Member cannot edit organization; admin can edit and create audit logs
        self.assertEqual(self.client.get(reverse('organization_edit', args=[self.organization.pk])).status_code, 403)

        self.client.force_login(self.admin)
        edit_resp = self.client.post(reverse('organization_edit', args=[self.organization.pk]), {
            'name': 'North Chapter',
            'description': 'Updated description',
            'city': 'Madurai',
            'country': 'India',
            'currency_code': 'INR',
            'is_active': 'on',
        })
        self.assertEqual(edit_resp.status_code, 302)
        self.organization.refresh_from_db()
        self.assertEqual(self.organization.currency_code, 'INR')
        self.assertTrue(AuditLog.objects.filter(actor=self.admin, action='Organization updated').exists())

        logs_resp = self.client.get(reverse('audit_log_list'))
        self.assertEqual(logs_resp.status_code, 200)
        self.assertContains(logs_resp, 'Organization updated')

        # Non-manager member must not see admin audit log entries
        self.client.force_login(self.member_user)
        self.assertNotContains(self.client.get(reverse('audit_log_list')), 'Organization updated')

        # Missing group image file on disk must return 404 rather than 500
        group.image.name = 'network-groups/nonexistent-missing.png'
        group.save(update_fields=['image'])
        self.assertEqual(self.client.get(reverse('network_group_image', args=[group.pk])).status_code, 404)

        # PALMS report, CSV export, period lock, F07 Chapter Health, F13 Analytics, F18 Admin Console
        from .models import ChapterSettings, PalmsReportLock

        self.client.force_login(self.admin)
        cfg_resp = self.client.post(
            f"{reverse('admin_config_console')}?organization={self.organization.pk}",
            {
                'region': 'IN-TN',
                'currency_code': 'INR',
                'date_format': '%d/%m/%Y',
                'palms_period_type': 'monthly',
                'ceu_credit_multiplier': '1.00',
                'ageing_referral_days': '14',
                'allow_cross_chapter_referrals': 'on',
                'require_tyfcb_approval': 'on',
                'require_ceu_approval': 'on',
                'hide_tyfcb_amounts_from_peers': 'on',
                'notification_templates_json': '{}',
            },
        )
        self.assertEqual(cfg_resp.status_code, 302)
        cfg = ChapterSettings.objects.get(organization=self.organization)
        self.assertTrue(cfg.hide_tyfcb_amounts_from_peers)

        palms_resp = self.client.get(reverse('palms_report'), {'organization': self.organization.pk})
        self.assertEqual(palms_resp.status_code, 200)
        self.assertContains(palms_resp, 'PALMS Report')

        csv_resp = self.client.get(reverse('palms_export_csv'), {'organization': self.organization.pk})
        self.assertEqual(csv_resp.status_code, 200)
        self.assertEqual(csv_resp['Content-Type'], 'text/csv')

        lock_resp = self.client.post(reverse('palms_finalize'), {
            'organization': self.organization.pk,
            'period_key': '2026-12',
            'action': 'finalize',
        })
        self.assertEqual(lock_resp.status_code, 302)
        self.assertTrue(PalmsReportLock.objects.filter(organization=self.organization, period_key='2026-12', status='finalized').exists())

        self.assertEqual(self.client.get(reverse('chapter_health'), {'organization': self.organization.pk}).status_code, 200)
        self.assertEqual(self.client.get(reverse('advanced_analytics'), {'organization': self.organization.pk}).status_code, 200)

        # Member without admin/leader role is denied Admin Console
        self.client.force_login(self.member_user)
        self.assertEqual(self.client.get(reverse('admin_config_console'), {'organization': self.organization.pk}).status_code, 403)


class BugReportRegressionTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            'bug_admin',
            email='bug_admin@bmc.local',
            password='Password123!',
            first_name='Admin',
            last_name='User',
        )
        self.member_user = User.objects.create_user(
            'bug_member',
            email='bug_member@bmc.local',
            password='Password123!',
            first_name='Member',
            last_name='User',
        )
        self.outsider = User.objects.create_user(
            'bug_outsider',
            email='bug_outsider@bmc.local',
            password='Password123!',
        )
        self.organization = Organization.objects.create(
            name='BMC Madurai Central',
            slug='bmc-madurai-central',
            city='Madurai',
            currency_code='INR',
            created_by=self.admin,
        )
        OrganizationMembership.objects.create(
            user=self.admin, organization=self.organization, role='admin', is_active=True
        )
        OrganizationMembership.objects.create(
            user=self.member_user, organization=self.organization, role='member', is_active=True
        )

    def test_organization_form_phone_and_email_validation(self):
        from .views import OrganizationForm

        invalid_phones = ['55555', '123456789', '12345678901', '98765abc10', '98765@3210', '+91 98765']
        for phone in invalid_phones:
            form = OrganizationForm(data={'name': 'Test Org', 'phone': phone, 'email': 'valid@bmc.local'})
            self.assertFalse(form.is_valid(), f'Phone {phone!r} should be invalid')
            self.assertIn('phone', form.errors)

        valid_phones = ['', '9876543210', '+91 9876543210', '+1 4155552671', '(987) 654-3210']
        for phone in valid_phones:
            form = OrganizationForm(data={'name': 'Test Org', 'phone': phone, 'email': 'valid@bmc.local'})
            self.assertTrue(form.is_valid(), f'Phone {phone!r} should be valid: {form.errors}')

        bad_email = OrganizationForm(data={'name': 'Test Org', 'phone': '9876543210', 'email': 'not-an-email'})
        self.assertFalse(bad_email.is_valid())
        self.assertIn('email', bad_email.errors)

    def test_chapter_bulletin_draft_publish_and_remove_workflow(self):
        self.client.force_login(self.admin)
        draft_resp = self.client.post(reverse('chapter_news'), {
            'organization': self.organization.pk,
            'title': 'Upcoming Meet Draft',
            'body': 'Agenda will be finalized tomorrow.',
            'is_published': 'on',
            'save_draft': '1',
        })
        self.assertRedirects(draft_resp, f"{reverse('chapter_news')}?organization={self.organization.pk}")
        draft_post = ChapterNews.objects.get(title='Upcoming Meet Draft')
        self.assertFalse(draft_post.is_published)

        # Draft is hidden from non-author chapter members until published
        self.client.force_login(self.member_user)
        member_view = self.client.get(reverse('chapter_news'), {'organization': self.organization.pk})
        self.assertNotContains(member_view, 'Upcoming Meet Draft')

        # Author/leader publishes draft
        self.client.force_login(self.admin)
        pub_resp = self.client.post(reverse('chapter_news_publish', args=[draft_post.pk]))
        self.assertRedirects(pub_resp, f"{reverse('chapter_news')}?organization={self.organization.pk}")
        draft_post.refresh_from_db()
        self.assertTrue(draft_post.is_published)

        # Non-author member cannot remove admin update; leader/author can remove
        self.client.force_login(self.member_user)
        self.client.post(reverse('chapter_news_delete', args=[draft_post.pk]))
        self.assertTrue(ChapterNews.objects.filter(pk=draft_post.pk).exists())

        self.client.force_login(self.admin)
        del_resp = self.client.post(reverse('chapter_news_delete', args=[draft_post.pk]))
        self.assertRedirects(del_resp, f"{reverse('chapter_news')}?organization={self.organization.pk}")
        self.assertFalse(ChapterNews.objects.filter(pk=draft_post.pk).exists())

    def test_chapter_goal_and_document_delete_redirects_and_permissions(self):
        self.client.force_login(self.admin)
        goal = ChapterGoal.objects.create(
            organization=self.organization,
            title='Weekly Referrals Goal',
            metric='referrals',
            target_value=25,
            current_value=5,
            start_date=date.today(),
            end_date=date.today() + timedelta(days=30),
            owner=self.admin,
        )
        del_goal_resp = self.client.post(reverse('chapter_goal_delete', args=[goal.pk]))
        self.assertRedirects(del_goal_resp, f"{reverse('chapter_goals')}?organization={self.organization.pk}")
        self.assertFalse(ChapterGoal.objects.filter(pk=goal.pk).exists())

        with tempfile.TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                doc_resp = self.client.post(reverse('chapter_documents'), {
                    'organization': self.organization.pk,
                    'title': 'Chapter Handbook',
                    'description': 'Official chapter rules.',
                    'file': SimpleUploadedFile('handbook.txt', b'Rules v1', content_type='text/plain'),
                })
                self.assertRedirects(doc_resp, f"{reverse('chapter_documents')}?organization={self.organization.pk}")
                document = ChapterDocument.objects.get(title='Chapter Handbook')
                del_doc = self.client.post(reverse('chapter_document_delete', args=[document.pk]))
                self.assertRedirects(del_doc, f"{reverse('chapter_documents')}?organization={self.organization.pk}")
                self.assertFalse(ChapterDocument.objects.filter(pk=document.pk).exists())

    def test_chapter_message_delete_is_per_user_until_both_delete(self):
        self.client.force_login(self.admin)
        self.client.post(reverse('chapter_messages'), {
            'organization': self.organization.pk,
            'recipient': self.member_user.pk,
            'subject': 'One-to-One Slot',
            'body': 'Let us meet on Thursday at 8 AM.',
        })
        msg = ChapterMessage.objects.get(subject='One-to-One Slot')

        # Outsider cannot delete
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.post(reverse('chapter_message_delete', args=[msg.pk])).status_code, 404)

        # Recipient deletes from inbox -> stays in sender's sent box
        self.client.force_login(self.member_user)
        del_inbox = self.client.post(reverse('chapter_message_delete', args=[msg.pk]), {'box': 'inbox'})
        self.assertRedirects(del_inbox, f"{reverse('chapter_messages')}?organization={self.organization.pk}")
        msg.refresh_from_db()
        self.assertTrue(msg.deleted_by_recipient)
        self.assertFalse(msg.deleted_by_sender)
        self.assertNotContains(self.client.get(reverse('chapter_messages'), {'organization': self.organization.pk}), 'One-to-One Slot')

        self.client.force_login(self.admin)
        sent_page = self.client.get(reverse('chapter_messages'), {'organization': self.organization.pk, 'box': 'sent'})
        self.assertContains(sent_page, 'One-to-One Slot')

        # Sender also deletes from Sent -> permanently removed from DB
        del_sent = self.client.post(reverse('chapter_message_delete', args=[msg.pk]), {'box': 'sent'})
        self.assertRedirects(del_sent, f"{reverse('chapter_messages')}?organization={self.organization.pk}&box=sent")
        self.assertFalse(ChapterMessage.objects.filter(pk=msg.pk).exists())


class SidebarAndBreadcrumbNavigationTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            'nav_admin',
            email='nav_admin@bmc.local',
            password='Password123!',
            first_name='Nav',
            last_name='Admin',
        )
        self.organization = Organization.objects.create(
            name='BMC Madurai Navigation',
            slug='bmc-madurai-navigation',
            city='Madurai',
            currency_code='INR',
            created_by=self.admin,
        )
        OrganizationMembership.objects.create(
            user=self.admin, organization=self.organization, role='admin', is_active=True
        )
        self.member_profile = MemberProfile.objects.create(
            user=self.admin, organization=self.organization, business_name='Nav Biz', status='active'
        )
        self.group = NetworkGroup.objects.create(
            organization=self.organization, name='Madurai Nav Circle', created_by=self.admin
        )

    def test_sidebar_renders_collapse_control_and_state_persistence_hook(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="sidebarCollapse"')
        self.assertContains(resp, 'aria-label="Collapse sidebar"')
        self.assertContains(resp, 'bmc_sidebar_collapsed')
        self.assertContains(resp, 'data-popup="networkPopup"')
        self.assertContains(resp, 'data-popup="operationsPopup"')
        self.assertContains(resp, 'data-popup="reportsPopup"')
        self.assertNotContains(resp, 'class="bmc-page-nav"')

    def test_nested_pages_render_clickable_breadcrumbs_and_safe_back_links(self):
        self.client.force_login(self.admin)
        top_orgs = self.client.get(reverse('organization_list'))
        self.assertNotContains(top_orgs, 'class="bmc-page-nav"')

        checks = [
            (reverse('organization_create'), reverse('organization_list'), 'New Organization'),
            (reverse('network_group_detail', args=[self.group.pk]), reverse('network_group_list'), 'Group Details'),
            (f"{reverse('chapter_news')}?organization={self.organization.pk}", f"{reverse('chapter_overview')}?organization={self.organization.pk}", 'Chapter Bulletin'),
            (reverse('member_detail', args=[self.member_profile.pk]), reverse('member_list'), 'Member Profile'),
            (reverse('profile'), reverse('settings'), 'My Profile'),
            (reverse('palms_report'), reverse('reports'), 'PALMS Reports'),
        ]
        for page_url, expected_back, current_label in checks:
            with self.subTest(page=page_url):
                resp = self.client.get(page_url)
                self.assertEqual(resp.status_code, 200)
                self.assertContains(resp, 'class="bmc-page-nav"')
                self.assertContains(resp, f'data-safe-back="{expected_back}"')
                self.assertContains(resp, current_label)
