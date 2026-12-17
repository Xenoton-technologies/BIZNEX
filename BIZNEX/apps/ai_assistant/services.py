from datetime import datetime, timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.members.models import MemberProfile, MemberAvailability
from apps.meetings.models import Meeting
from apps.notifications.models import Notification
from apps.organizations.models import Organization
from apps.organizations.utils import accessible_organizations, get_authorized_organization
from apps.referrals.models import Referral, ReferralStatusHistory


class AIActionService:
    def __init__(self, user):
        if not user or not user.is_authenticated:
            raise PermissionDenied('Authentication required.')
        self.user = user
        self.organizations = accessible_organizations(user)

    def _member_queryset(self):
        return MemberProfile.objects.filter(
            organization__in=self.organizations,
            status='active',
        ).select_related('user', 'organization', 'industry')

    def search_members(self, query='', category='', organization_id=None):
        qs = self._member_queryset()
        if organization_id:
            get_authorized_organization(self.user, organization_id)
            qs = qs.filter(organization_id=organization_id)
        if category:
            qs = qs.filter(
                Q(industry__name__icontains=category)
                | Q(business_name__icontains=category)
                | Q(skills__icontains=category)
            )
        if query:
            qs = qs.filter(
                Q(user__first_name__icontains=query)
                | Q(user__last_name__icontains=query)
                | Q(user__username__icontains=query)
                | Q(business_name__icontains=query)
                | Q(skills__icontains=query)
            )
        return {'members': [self._member_card(member) for member in qs.distinct()[:20]], 'count': qs.count()}

    def search_organizations(self, query='', organization_id=None):
        qs = self.organizations
        if organization_id:
            qs = qs.filter(pk=organization_id)
        if query:
            qs = qs.filter(Q(name__icontains=query) | Q(description__icontains=query))
        return {'organizations': [
            {'id': org.pk, 'name': org.name, 'description': org.description,
             'industry': org.industry.name if org.industry else '',
             'city': org.city}
            for org in qs[:30]
        ]}

    def _member_card(self, member, availability=None):
        return {
            'id': member.pk,
            'user_id': member.user_id,
            'name': member.user.get_full_name() or member.user.username,
            'business_name': member.business_name,
            'designation': member.designation,
            'category': member.industry.name if member.industry else '',
            'skills': member.skills,
            'services': member.services,
            'ideal_customer_profile': member.ideal_customer_profile,
            'service_areas': member.service_areas,
            'organization_id': member.organization_id,
            'organization': member.organization.name,
            'availability': availability,
            'profile_url': f'/members/{member.pk}/',
        }

    def check_member_availability(self, member_ids=None, date=None, start_time=None, end_time=None):
        qs = self._member_queryset()
        if member_ids:
            qs = qs.filter(pk__in=[int(value) for value in member_ids])
        target_date = timezone.localdate()
        if date:
            try:
                target_date = datetime.strptime(date, '%Y-%m-%d').date()
            except ValueError:
                raise ValidationError('Date must use YYYY-MM-DD format.')
        members_list = list(qs)
        member_pks = [m.pk for m in members_list]
        avail_by_member = {}
        for av in MemberAvailability.objects.filter(member_id__in=member_pks, date=target_date).order_by('start_time'):
            avail_by_member.setdefault(av.member_id, []).append(av)

        results = []
        for member in members_list:
            all_slots = avail_by_member.get(member.pk, [])
            matching = [
                s for s in all_slots
                if (not start_time or s.start_time <= start_time) and (not end_time or s.end_time >= end_time)
            ]
            slot = matching[0] if matching else None
            status = 'not_updated'
            label = 'Not Updated'
            if slot:
                status = slot.status
                label = dict(MemberAvailability.STATUS_CHOICES).get(status, status.title())
            results.append(self._member_card(
                member,
                {'status': status, 'label': label, 'date': target_date.isoformat(),
                 'slots': [
                     {'start': s.start_time.strftime('%H:%M'), 'end': s.end_time.strftime('%H:%M'),
                      'status': s.status}
                     for s in all_slots
                 ]},
            ))
        return {'date': target_date.isoformat(), 'members': results}

    def find_matching_businesses(self, requirement='', category='', limit=10):
        qs = self._member_queryset()
        terms = [term for term in (category or requirement).lower().replace('/', ' ').split() if len(term) > 2]
        if category:
            qs = qs.filter(
                Q(industry__name__icontains=category)
                | Q(business_name__icontains=category)
                | Q(skills__icontains=category)
            )
        elif terms:
            query = Q()
            for term in terms:
                query |= Q(industry__name__icontains=term) | Q(business_name__icontains=term) | Q(skills__icontains=term)
            qs = qs.filter(query)
        matches = []
        for member in qs.distinct()[:max(1, min(int(limit), 30))]:
            card = self._member_card(member)
            reasons = []
            haystack = ' '.join([member.business_name, member.skills, member.industry.name if member.industry else '', member.designation]).lower()
            if category and category.lower() in haystack:
                reasons.append(f"Business profile includes {category}.")
            elif terms:
                matched = [term for term in terms if term in haystack]
                if matched:
                    reasons.append("Profile matches: " + ", ".join(matched) + ".")
            if not reasons:
                reasons.append("Active member in an organization you can access.")
            card['match_reasons'] = reasons
            matches.append(card)
        return {'requirement': requirement, 'members': matches, 'count': len(matches)}

    def recommend_referral_recipients(self, requirement='', category='', organization_id=None):
        result = self.find_matching_businesses(requirement=requirement, category=category)
        if organization_id:
            get_authorized_organization(self.user, organization_id)
            result['members'] = [member for member in result['members'] if member['organization_id'] == int(organization_id)]
        return result

    def create_referral_draft(self, recipient_id=None, title='', description='', organization_id=None,
                               contact_person='', contact_details='', priority='normal', expected_value=None):
        if not recipient_id:
            raise ValidationError('A receiving member is required.')
        recipient = self._member_queryset().filter(user_id=recipient_id).select_related('organization').first()
        if not recipient:
            raise PermissionDenied('The receiving member is outside your authorized organizations.')
        destination_org = recipient.organization
        source_org_id = organization_id
        if source_org_id:
            source_org = get_authorized_organization(self.user, source_org_id)
        else:
            source_org = self.organizations.first()
        if not source_org:
            raise ValidationError('No authorized source organization is available.')
        return {
            'requires_confirmation': True,
            'draft': {
                'title': title or 'Business referral',
                'description': description,
                'sender_id': self.user.pk,
                'recipient_id': recipient.user_id,
                'recipient_name': recipient.user.get_full_name() or recipient.user.username,
                'source_organization_id': source_org.pk,
                'source_organization': source_org.name,
                'destination_organization_id': destination_org.pk,
                'destination_organization': destination_org.name,
                'contact_person': contact_person,
                'contact_details': contact_details,
                'priority': priority if priority in dict(Referral.PRIORITY_CHOICES) else 'normal',
                'expected_value': expected_value,
            },
        }

    def submit_referral(self, recipient_id=None, title='', description='', organization_id=None,
                        contact_person='', contact_details='', priority='normal', confirmed=False):
        if not confirmed:
            raise ValidationError('Explicit confirmation is required before submitting a referral.')
        draft = self.create_referral_draft(
            recipient_id=recipient_id, title=title, description=description,
            organization_id=organization_id, contact_person=contact_person,
            contact_details=contact_details, priority=priority,
        )['draft']
        with transaction.atomic():
            referral = Referral.objects.create(
                organization_id=draft['source_organization_id'],
                sender=self.user,
                recipient_id=draft['recipient_id'],
                assigned_member_id=draft['recipient_id'],
                title=draft['title'],
                description=draft['description'],
                contact_person=contact_person,
                contact_details=contact_details,
                priority=draft['priority'],
                status='new',
            )
            ReferralStatusHistory.objects.create(referral=referral, status='new', changed_by=self.user)
            Notification.objects.create(
                user_id=draft['recipient_id'],
                title='New referral received',
                message=referral.title,
                link=f'/referrals/{referral.pk}/',
            )
        return {'referral_id': referral.pk, 'status': referral.status,
                'url': f'/referrals/{referral.pk}/', 'title': referral.title}

    def search_meetings(self, date=None, upcoming=True):
        qs = Meeting.objects.filter(
            organization__in=self.organizations,
        ).filter(Q(created_by=self.user) | Q(participants=self.user)).distinct()
        if date:
            try:
                target = datetime.strptime(date, '%Y-%m-%d').date()
            except ValueError:
                raise ValidationError('Date must use YYYY-MM-DD format.')
            qs = qs.filter(date=target)
        elif upcoming:
            qs = qs.filter(date__gte=timezone.localdate(), status='scheduled')
        meetings = [{
            'id': meeting.pk, 'title': meeting.title, 'date': meeting.date.isoformat(),
            'time': meeting.time.strftime('%H:%M'), 'end_time': meeting.end_time.strftime('%H:%M') if meeting.end_time else '',
            'location': meeting.location, 'status': meeting.status,
            'participants': [participant.get_full_name() or participant.username for participant in meeting.participants.all()],
        } for meeting in qs.prefetch_related('participants').order_by('date', 'time')[:50]]
        return {'meetings': meetings, 'count': len(meetings)}

    def find_common_meeting_slots(self, date=None, participant_ids=None, duration=30):
        target = timezone.localdate()
        if date:
            try:
                target = datetime.strptime(date, '%Y-%m-%d').date()
            except ValueError:
                raise ValidationError('Date must use YYYY-MM-DD format.')
        duration = max(15, min(int(duration), 240))
        participant_ids = participant_ids or [self.user.pk]
        authorized_ids = set(self._member_queryset().values_list('user_id', flat=True))
        authorized_ids.add(self.user.pk)
        if not set(int(value) for value in participant_ids).issubset(authorized_ids):
            raise PermissionDenied('One or more participants are outside your authorized organizations.')
        busy = Meeting.objects.filter(
            date=target, status='scheduled',
            participants__id__in=participant_ids,
        ).values_list('time', 'end_time')
        busy_ranges = [(start, end or (datetime.combine(target, start) + timedelta(minutes=duration)).time()) for start, end in busy]
        slots = []
        for hour, minute in [(9, 0), (10, 0), (11, 0), (13, 0), (14, 0), (15, 0), (16, 0)]:
            start = timezone.datetime.strptime(f'{hour:02d}:{minute:02d}', '%H:%M').time()
            end = (datetime.combine(target, start) + timedelta(minutes=duration)).time()
            conflict = any(start < busy_end and end > busy_start for busy_start, busy_end in busy_ranges)
            if not conflict:
                slots.append({'start': start.strftime('%H:%M'), 'end': end.strftime('%H:%M')})
            if len(slots) >= 5:
                break
        return {'date': target.isoformat(), 'slots': slots}

    def create_meeting(self, title='', date=None, start_time=None, end_time=None, participant_ids=None,
                       organization_id=None, location='', meeting_type='business', timezone_name='UTC', confirmed=False):
        if not confirmed:
            raise ValidationError('Explicit confirmation is required before creating a meeting.')
        if not title or not date or not start_time:
            raise ValidationError('Title, date, and start time are required.')
        try:
            meeting_date = datetime.strptime(date, '%Y-%m-%d').date()
            start = datetime.strptime(start_time, '%H:%M').time()
            end = datetime.strptime(end_time, '%H:%M').time() if end_time else (
                datetime.combine(meeting_date, start) + timedelta(minutes=30)
            ).time()
        except ValueError:
            raise ValidationError('Date and time values must use YYYY-MM-DD and HH:MM formats.')
        if end <= start:
            raise ValidationError('Meeting end time must be after start time.')
        org = get_authorized_organization(self.user, organization_id) if organization_id else self.organizations.first()
        if not org:
            raise ValidationError('No authorized organization is available.')
        participant_ids = [int(value) for value in (participant_ids or [])]
        authorized_ids = set(self._member_queryset().values_list('user_id', flat=True))
        authorized_ids.add(self.user.pk)
        if not set(participant_ids).issubset(authorized_ids):
            raise PermissionDenied('One or more participants are outside your authorized organizations.')
        conflict = Meeting.objects.filter(
            organization=org, date=meeting_date, status='scheduled',
            participants__id__in=participant_ids,
        ).distinct()
        for meeting in conflict:
            meeting_end = meeting.end_time or (
                datetime.combine(meeting.date, meeting.time) + timedelta(minutes=30)
            ).time()
            if start < meeting_end and end > meeting.time:
                raise ValidationError(f'Calendar conflict with existing meeting "{meeting.title}".')
        meeting = Meeting.objects.create(
            organization=org, title=title, date=meeting_date, time=start, end_time=end,
            location=location, notes='', status='scheduled', created_by=self.user,
            meeting_type=meeting_type, timezone=timezone_name,
        )
        meeting.participants.set(set(participant_ids) | {self.user.pk})
        for participant_id in set(participant_ids):
            if participant_id != self.user.pk:
                Notification.objects.create(
                    user_id=participant_id,
                    title='Meeting scheduled',
                    message=f'{title} on {meeting.date} at {start.strftime("%H:%M")}',
                    link='/meetings/',
                )
        return {'meeting_id': meeting.pk, 'title': meeting.title, 'date': meeting.date.isoformat(),
                'start_time': meeting.time.strftime('%H:%M'), 'end_time': meeting.end_time.strftime('%H:%M'),
                'url': '/meetings/'}

    def reschedule_meeting(self, meeting_id=None, date=None, start_time=None, end_time=None, confirmed=False):
        if not confirmed:
            raise ValidationError('Explicit confirmation is required before rescheduling.')
        meeting = Meeting.objects.filter(pk=meeting_id, organization__in=self.organizations).first()
        if not meeting or not (meeting.created_by == self.user or self.user in meeting.participants.all()):
            raise PermissionDenied('Meeting not found or not permitted.')
        try:
            meeting.date = datetime.strptime(date, '%Y-%m-%d').date()
            meeting.time = datetime.strptime(start_time, '%H:%M').time()
            if end_time:
                meeting.end_time = datetime.strptime(end_time, '%H:%M').time()
        except ValueError:
            raise ValidationError('Date and time values must use YYYY-MM-DD and HH:MM formats.')
        meeting.save(update_fields=['date', 'time', 'end_time'])
        return {'meeting_id': meeting.pk, 'date': meeting.date.isoformat(),
                'start_time': meeting.time.strftime('%H:%M'), 'status': 'rescheduled'}

    def cancel_meeting(self, meeting_id=None, confirmed=False):
        if not confirmed:
            raise ValidationError('Explicit confirmation is required before cancelling.')
        meeting = Meeting.objects.filter(pk=meeting_id, organization__in=self.organizations).first()
        if not meeting or not (meeting.created_by == self.user or meeting.participants.filter(pk=self.user.pk).exists()):
            raise PermissionDenied('Meeting not found or not permitted.')
        meeting.status = 'cancelled'
        meeting.save(update_fields=['status'])
        return {'meeting_id': meeting.pk, 'status': 'cancelled'}

    def get_referral_statistics(self, organization_id=None, month=None):
        qs = Referral.objects.filter(
            Q(organization__in=self.organizations),
        ).filter(Q(sender=self.user) | Q(recipient=self.user) | Q(assigned_member=self.user)).distinct()
        if organization_id:
            get_authorized_organization(self.user, organization_id)
            qs = qs.filter(organization_id=organization_id)
        if month:
            try:
                month_date = datetime.strptime(month, '%Y-%m').date()
                qs = qs.filter(created_at__year=month_date.year, created_at__month=month_date.month)
            except ValueError:
                raise ValidationError('Month must use YYYY-MM format.')
        stats = {
            'total': qs.count(),
            'pending': qs.filter(status__in=['new', 'pending', 'in_progress']).count(),
            'converted': qs.filter(status='converted').count(),
            'sent': qs.filter(sender=self.user).count(),
            'received': qs.filter(recipient=self.user).count(),
        }
        return stats