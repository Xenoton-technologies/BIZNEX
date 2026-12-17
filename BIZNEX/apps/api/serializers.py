from django.contrib.auth.models import User
from rest_framework import serializers

from apps.accounts.models import UserProfile
from apps.ai_assistant.models import AIConversation, AIMessage
from apps.crm.models import Lead
from apps.events.models import Event, Visitor
from apps.meetings.models import FollowUpTask, Meeting, MeetingAttendance
from apps.members.models import LearningCredit, MemberAvailability, MemberProfile
from apps.notifications.models import Notification
from apps.organizations.models import BusinessCategory, MemberTestimonial, Organization, OrganizationMembership
from apps.organizations.utils import accessible_organizations
from apps.referrals.models import ClosedBusinessRecord, Referral, ReferralStatusHistory


class ProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    email = serializers.EmailField(source='user.email')
    first_name = serializers.CharField(source='user.first_name', allow_blank=True)
    last_name = serializers.CharField(source='user.last_name', allow_blank=True)

    class Meta:
        model = UserProfile
        fields = (
            'username', 'email', 'first_name', 'last_name', 'phone', 'city',
            'website', 'bio', 'share_contact', 'theme_mode', 'accent', 'language',
            'notify_in_app', 'notify_email', 'notify_push', 'onboarding_dismissed',
        )

    def validate_theme_mode(self, value):
        if value not in {'light', 'dark', 'system'}:
            raise serializers.ValidationError('Choose a supported appearance.')
        return value

    def validate_accent(self, value):
        if value not in {'ocean', 'indigo', 'sky', 'lavender', 'teal', 'rose'}:
            raise serializers.ValidationError('Choose a supported accent palette.')
        return value

    def validate_email(self, value):
        if User.objects.exclude(pk=self.instance.user_id).filter(email__iexact=value).exists():
            raise serializers.ValidationError('Another account already uses this email address.')
        return value

    def update(self, instance, validated_data):
        user_data = validated_data.pop('user', {})
        for field in ('email', 'first_name', 'last_name'):
            if field in user_data:
                setattr(instance.user, field, user_data[field])
        if user_data:
            instance.user.save(update_fields=list(user_data))
        return super().update(instance, validated_data)


class UserSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'username', 'first_name', 'last_name')
        read_only_fields = fields


class OrganizationSerializer(serializers.ModelSerializer):
    industry = serializers.CharField(source='industry.name', read_only=True, default='')

    class Meta:
        model = Organization
        fields = (
            'id', 'name', 'slug', 'description', 'industry', 'address', 'city',
            'phone', 'email', 'website', 'is_active', 'created_at', 'updated_at',
        )
        read_only_fields = fields


class MemberProfileSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    organization_name = serializers.CharField(source='organization.name', read_only=True)
    industry_name = serializers.CharField(source='industry.name', read_only=True, default='')
    organization = serializers.PrimaryKeyRelatedField(queryset=Organization.objects.none())
    industry = serializers.PrimaryKeyRelatedField(
        queryset=BusinessCategory.objects.all(), allow_null=True, required=False,
    )

    class Meta:
        model = MemberProfile
        fields = (
            'id', 'user_name', 'organization', 'organization_name', 'business_name',
            'designation', 'industry', 'industry_name', 'skills', 'bio_description',
            'ideal_customer_profile', 'services', 'service_areas', 'approved_links',
            'leadership_role_title', 'is_public_showcase', 'show_contact_in_showcase',
            'version', 'status', 'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'user_name', 'organization_name', 'industry_name', 'version', 'created_at', 'updated_at')

    def get_user_name(self, obj):
        return obj.user.get_full_name() or obj.user.username

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            fields['organization'].queryset = accessible_organizations(request.user)
        return fields


class ReferralStatusHistorySerializer(serializers.ModelSerializer):
    changed_by = serializers.CharField(source='changed_by.get_full_name', read_only=True)

    class Meta:
        model = ReferralStatusHistory
        fields = ('status', 'changed_by', 'note', 'changed_at')
        read_only_fields = fields


class ReferralSerializer(serializers.ModelSerializer):
    sender_name = serializers.CharField(source='sender.get_full_name', read_only=True)
    recipient_name = serializers.CharField(source='recipient.get_full_name', read_only=True)
    organization_name = serializers.CharField(source='organization.name', read_only=True)
    history = ReferralStatusHistorySerializer(many=True, read_only=True)
    organization = serializers.PrimaryKeyRelatedField(queryset=Organization.objects.none())
    recipient = serializers.PrimaryKeyRelatedField(queryset=User.objects.all())
    assigned_member = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), allow_null=True, required=False,
    )

    class Meta:
        model = Referral
        fields = (
            'id', 'organization', 'organization_name', 'referral_scope', 'target_organization',
            'sender_name', 'recipient', 'recipient_name', 'assigned_member', 'title',
            'description', 'contact_person', 'contact_details', 'priority', 'status',
            'follow_up_date', 'notes', 'version', 'referral_date', 'created_at', 'updated_at', 'history',
        )
        read_only_fields = (
            'id', 'organization_name', 'sender_name', 'recipient_name', 'status',
            'version', 'referral_date', 'created_at', 'updated_at', 'history',
        )

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            fields['organization'].queryset = accessible_organizations(request.user)
        return fields

    def validate(self, attrs):
        organization = attrs.get('organization', getattr(self.instance, 'organization', None))
        recipient = attrs.get('recipient', getattr(self.instance, 'recipient', None))
        assigned_member = attrs.get('assigned_member', getattr(self.instance, 'assigned_member', None))
        if organization and recipient and not OrganizationMembership.objects.filter(
            organization=organization, user=recipient, is_active=True,
        ).exists() and not recipient.is_superuser:
            raise serializers.ValidationError({'recipient': 'Recipient must be an active member of this organization.'})
        if organization and assigned_member and not OrganizationMembership.objects.filter(
            organization=organization, user=assigned_member, is_active=True,
        ).exists():
            raise serializers.ValidationError({'assigned_member': 'Assignee must be an active member of this organization.'})
        return attrs


class LeadSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source='organization.name', read_only=True)
    organization = serializers.PrimaryKeyRelatedField(queryset=Organization.objects.none())
    assigned_to = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), allow_null=True, required=False,
    )

    class Meta:
        model = Lead
        fields = (
            'id', 'organization', 'organization_name', 'assigned_to', 'name',
            'company', 'email', 'phone', 'source', 'value', 'status',
            'follow_up', 'notes', 'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'organization_name', 'created_at', 'updated_at')

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            fields['organization'].queryset = accessible_organizations(request.user)
        return fields

    def validate(self, attrs):
        organization = attrs.get('organization', getattr(self.instance, 'organization', None))
        assignee = attrs.get('assigned_to', getattr(self.instance, 'assigned_to', None))
        if organization and assignee and not OrganizationMembership.objects.filter(
            organization=organization, user=assignee, is_active=True,
        ).exists():
            raise serializers.ValidationError({'assigned_to': 'Assignee must be an active member of this organization.'})
        return attrs


class MeetingSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source='organization.name', read_only=True)
    created_by_name = serializers.CharField(source='created_by.get_full_name', read_only=True)
    organization = serializers.PrimaryKeyRelatedField(queryset=Organization.objects.none())
    participants = serializers.PrimaryKeyRelatedField(many=True, queryset=User.objects.all(), required=False)

    class Meta:
        model = Meeting
        fields = (
            'id', 'organization', 'organization_name', 'title', 'date', 'time',
            'end_time', 'location', 'participants', 'notes', 'action_items', 'status',
            'created_by_name', 'meeting_type', 'reminder_minutes', 'timezone',
            'created_at',
        )
        read_only_fields = ('id', 'organization_name', 'status', 'created_by_name', 'created_at')

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            fields['organization'].queryset = accessible_organizations(request.user)
        return fields

    def validate(self, attrs):
        organization = attrs.get('organization', getattr(self.instance, 'organization', None))
        date = attrs.get('date', getattr(self.instance, 'date', None))
        start = attrs.get('time', getattr(self.instance, 'time', None))
        provided_end = attrs.get('end_time', getattr(self.instance, 'end_time', None))
        end = provided_end or start
        participants = attrs.get('participants', list(self.instance.participants.all()) if self.instance else [])
        participant_ids = [user.pk for user in participants]
        if organization and participant_ids:
            active_ids = set(
                OrganizationMembership.objects.filter(
                    organization=organization, user_id__in=participant_ids, is_active=True,
                ).values_list('user_id', flat=True)
            )
            if set(participant_ids) - active_ids:
                raise serializers.ValidationError({'participants': 'All participants must be active members of this organization.'})
        if date and start and provided_end and provided_end <= start:
            raise serializers.ValidationError({'end_time': 'Meeting end time must be later than its start time.'})
        if organization and date and start and end:
            request = self.context.get('request')
            creator_id = getattr(self.instance, 'created_by_id', None) or (request.user.pk if request and request.user.is_authenticated else None)
            check_user_ids = set(participant_ids)
            if creator_id:
                check_user_ids.add(creator_id)
            from django.db.models import Q
            conflicts = Meeting.objects.filter(
                organization=organization, date=date, status='scheduled',
            )
            if check_user_ids:
                conflicts = conflicts.filter(
                    Q(created_by_id__in=check_user_ids) | Q(participants__id__in=check_user_ids)
                ).distinct()
            if self.instance:
                conflicts = conflicts.exclude(pk=self.instance.pk)
            for existing in conflicts:
                existing_end = existing.end_time or existing.time
                if start == existing.time or (start < existing_end and end > existing.time):
                    raise serializers.ValidationError({'time': 'This meeting conflicts with an existing calendar event.'})
        return attrs


class EventSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source='organization.name', read_only=True)
    organization = serializers.PrimaryKeyRelatedField(queryset=Organization.objects.none())

    class Meta:
        model = Event
        fields = (
            'id', 'organization', 'organization_name', 'title', 'description',
            'date', 'time', 'location', 'is_public', 'created_at',
        )
        read_only_fields = ('id', 'organization_name', 'created_at')

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            fields['organization'].queryset = accessible_organizations(request.user)
        return fields


class VisitorSerializer(serializers.ModelSerializer):
    event_title = serializers.CharField(source='event.title', read_only=True)
    event = serializers.PrimaryKeyRelatedField(queryset=Event.objects.none())
    business_category_name = serializers.CharField(source='business_category.name', read_only=True, default='')
    business_category = serializers.PrimaryKeyRelatedField(
        queryset=BusinessCategory.objects.all(), allow_null=True, required=False,
    )

    class Meta:
        model = Visitor
        fields = (
            'id', 'event', 'event_title', 'name', 'email', 'phone',
            'business_category', 'business_category_name', 'confirmation_status', 'attended',
            'follow_up_status', 'converted_lead', 'created_at',
        )
        read_only_fields = ('id', 'event_title', 'business_category_name', 'converted_lead', 'created_at')

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get('request')
        if request and request.user.is_authenticated:
            fields['event'].queryset = Event.objects.filter(
                organization__in=accessible_organizations(request.user),
            )
        return fields


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ('id', 'title', 'message', 'link', 'is_read', 'created_at')
        read_only_fields = ('id', 'title', 'message', 'link', 'created_at')


class AIMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIMessage
        fields = ('id', 'role', 'content', 'action_type', 'action_status', 'created_at')
        read_only_fields = fields


class AIConversationSerializer(serializers.ModelSerializer):
    messages = AIMessageSerializer(many=True, read_only=True)

    class Meta:
        model = AIConversation
        fields = ('id', 'title', 'created_at', 'updated_at', 'messages')
        read_only_fields = fields
