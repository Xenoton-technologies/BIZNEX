import json
import re
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .action_registry import ActionRegistry
from .llm_client import LLMClient, AIConfigurationError, AIProviderError
from .models import AIActionLog, AIConversation, AIMessage, AIUsageLog


def _conversation_for_request(request, conversation_id=None):
    if conversation_id:
        return get_object_or_404(AIConversation, pk=conversation_id, owner=request.user)
    conversation = AIConversation.objects.filter(owner=request.user).first()
    if not conversation:
        conversation = AIConversation.objects.create(owner=request.user)
    return conversation


@login_required
def assistant_page(request):
    conversations = AIConversation.objects.filter(owner=request.user).order_by('-updated_at')
    requested_id = request.GET.get('conversation_id')
    conversation = None
    if requested_id:
        try:
            conversation = conversations.filter(pk=int(requested_id)).first()
        except (TypeError, ValueError):
            conversation = None
    if not conversation:
        conversation = conversations.first()
    if not conversation:
        conversation = AIConversation.objects.create(owner=request.user)
    chat_messages = conversation.messages.all()
    return render(request, 'ai_assistant/assistant.html', {
        'conversations': conversations,
        'conversation': conversation,
        'chat_messages': chat_messages,
    })


@login_required
@require_POST
def new_conversation(request):
    conversation = AIConversation.objects.create(owner=request.user)
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'conversation_id': conversation.pk})
    return redirect('ai_assistant')


@login_required
@require_POST
def clear_conversation(request, conversation_id):
    conversation = get_object_or_404(AIConversation, pk=conversation_id, owner=request.user)
    conversation.messages.all().delete()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'success': True})
    return redirect('ai_assistant')


@login_required
@require_POST
def delete_conversation(request, conversation_id):
    conversation = get_object_or_404(AIConversation, pk=conversation_id, owner=request.user)
    conversation.delete()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({'success': True, 'conversation_id': AIConversation.objects.filter(owner=request.user).values_list('pk', flat=True).first()})
    return redirect('ai_assistant')


def _target_date(text):
    today = timezone.localdate()
    lower = text.lower()
    if 'tomorrow' in lower:
        return today + timedelta(days=1)
    if 'today' in lower:
        return today
    match = re.search(r'\b(\d{4}-\d{2}-\d{2})\b', text)
    if match:
        try:
            return timezone.datetime.strptime(match.group(1), '%Y-%m-%d').date()
        except ValueError:
            pass
    return None


def _process_intent(request, conversation, text, confirmed_payload=None):
    lower = text.lower()
    registry = ActionRegistry(request.user)

    if 'pending referral' in lower or 'referral status' in lower or 'converted referral' in lower:
        stats = registry.execute('get_referral_statistics')
        pending = registry.execute('get_referral_statistics') if 'pending' in lower else None
        return 'I checked your authorized referrals.', {'stats': stats, 'pending': pending}, 'get_referral_statistics', 'completed'

    if 'upcoming meeting' in lower or 'show my meeting' in lower or 'attending tomorrow' in lower:
        date = _target_date(text)
        result = registry.execute('search_meetings', {'date': date.isoformat() if date else None, 'upcoming': not bool(date)})
        return 'I found the meetings available to you.', {'meetings': result['meetings']}, 'search_meetings', 'completed'

    if 'available' in lower or 'availability' in lower or 'not updated' in lower or 'busy' in lower:
        date = _target_date(text)
        category_match = re.search(r'\b(?:for|by)\s+([a-z][a-z ]{2,40}?)(?:\s+(?:member|profile|service))?$', lower)
        params = {'date': date.isoformat() if date else timezone.localdate().isoformat()}
        if 'ravi' in lower:
            params['member_ids'] = [member['id'] for member in registry.execute('search_members', {'query': 'Ravi'})['members']]
        result = registry.execute('check_member_availability', params)
        return 'Here are the members’ explicitly recorded availability statuses.', {'availability': result}, 'check_member_availability', 'completed'

    if 'find' in lower and ('member' in lower or 'business' in lower or 'connection' in lower or 'provider' in lower or 'designer' in lower or 'developer' in lower or 'accounting' in lower):
        category = ''
        known_categories = ['digital marketing', 'website development', 'graphic design', 'accounting', 'marketing', 'development', 'designer', 'developer']
        for item in known_categories:
            if item in lower:
                category = item
                break
        result = registry.execute('find_matching_businesses', {'requirement': text, 'category': category})
        return 'I found real matching members in organizations you are authorized to access.', {'members': result['members']}, 'find_matching_businesses', 'completed'

    if 'organization' in lower and ('recommend' in lower or 'find' in lower or 'suitable' in lower or 'search' in lower):
        result = registry.execute('search_organizations', {'query': ''})
        return 'Here are organizations you can access.', {'organizations': result['organizations']}, 'search_organizations', 'completed'

    if 'create' in lower and 'referral' in lower:
        if confirmed_payload:
            result = registry.execute('submit_referral', dict(confirmed_payload, confirmed=True))
            return f'Referral #{result["referral_id"]} was created with status {result["status"]}.', {'submitted': result}, 'submit_referral', 'completed'
        return ('Please tell me the receiving member and the referral title/description. '
                'No referral has been submitted.'), {'action_required': 'referral_details'}, 'create_referral_draft', 'needs_input'

    if 'cancel meeting' in lower or 'cancel my meeting' in lower:
        meeting_id = confirmed_payload.get('meeting_id') if confirmed_payload else None
        if confirmed_payload and meeting_id:
            result = registry.execute('cancel_meeting', {'meeting_id': meeting_id, 'confirmed': True})
            return 'The meeting was cancelled.', {'cancelled': result}, 'cancel_meeting', 'completed'
        return 'Which meeting should I cancel? Cancellation requires your confirmation.', {'action_required': 'cancel_meeting'}, 'cancel_meeting', 'needs_confirmation'

    if 'schedule' in lower or 'reschedule' in lower:
        date = _target_date(text)
        time_match = re.search(r'\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b', lower)
        if confirmed_payload:
            result = registry.execute('create_meeting', dict(confirmed_payload, confirmed=True))
            return f'Meeting #{result["meeting_id"]} was created.', {'submitted': result}, 'create_meeting', 'completed'
        if date:
            slots = registry.execute('find_common_meeting_slots', {'date': date.isoformat()})
            return ('I checked the calendar for a common available slot. No meeting has been created yet.',
                    {'slots': slots['slots'], 'date': date.isoformat(), 'action_required': 'meeting_confirmation'},
                    'find_common_meeting_slots', 'needs_confirmation')
        return 'Which date and time would you like for the meeting? I will check conflicts before scheduling.', {'action_required': 'meeting_details'}, 'create_meeting', 'needs_input'

    if 'referral' in lower and ('organization' in lower or 'member' in lower or 'recommend' in lower):
        result = registry.execute('recommend_referral_recipients', {'requirement': text})
        return 'I found authorized referral recipients based on actual member profiles.', {'members': result['members']}, 'recommend_referral_recipients', 'completed'

    if 'my referral' in lower or 'referrals this month' in lower or 'networking activity' in lower:
        stats = registry.execute('get_referral_statistics')
        return 'Here is the referral and networking summary for data you are authorized to view.', {'stats': stats}, 'get_referral_statistics', 'completed'

    try:
        llm = LLMClient()
        history = list(conversation.messages.order_by('-created_at')[:8].values_list('role', 'content'))
        history = [{'role': role, 'content': content} for role, content in reversed(history)]
        history.append({'role': 'user', 'content': text})
        answer, usage = llm.chat([
            {'role': 'system', 'content': 'You are BMC AI Assistant (Business Master Communion). Answer only with information from the user prompt or clearly state that database-backed data is unavailable. Never invent member, referral, or meeting records.'},
            *history,
        ])
        return answer, {}, 'llm_response', 'completed', usage
    except (AIConfigurationError, AIProviderError) as exc:
        return str(exc), {'fallback': True}, 'none', 'configuration_error'


@login_required
@require_POST
def send_message(request):
    if len(request.POST.get('message', '').strip()) > 2000:
        return JsonResponse({'success': False, 'error': 'Message is too long.'}, status=400)
    text = request.POST.get('message', '').strip()
    if not text:
        return JsonResponse({'success': False, 'error': 'Please enter a message.'}, status=400)
    recent_count = AIMessage.objects.filter(
        conversation__owner=request.user,
        role='user',
        created_at__gte=timezone.now() - timedelta(minutes=1),
    ).count()
    if recent_count >= 30:
        return JsonResponse({'success': False, 'error': 'AI message rate limit reached. Please wait one minute.'}, status=429)
    conversation_id = request.POST.get('conversation_id')
    conversation = _conversation_for_request(request, conversation_id)
    AIMessage.objects.create(conversation=conversation, role='user', content=text)

    payload = {}
    raw_payload = request.POST.get('action_payload', '')
    if raw_payload:
        try:
            payload = json.loads(raw_payload)
        except json.JSONDecodeError:
            payload = {}

    try:
        processed = _process_intent(request, conversation, text, payload or None)
        usage = processed[4] if len(processed) > 4 else None
        answer, data, action_type, status = processed[:4]
        AIMessage.objects.create(
            conversation=conversation, role='assistant', content=answer,
            action_type=action_type, action_status=status, action_payload=data,
        )
        AIActionLog.objects.create(
            conversation=conversation, actor=request.user,
            action_type=action_type, status=status, details=data,
        )
        if usage:
            AIUsageLog.objects.create(
                conversation=conversation,
                provider='openai-compatible',
                model=usage.get('model', ''),
                input_tokens=usage.get('prompt_tokens', 0),
                output_tokens=usage.get('completion_tokens', 0),
            )
        conversation.title = text[:200]
        conversation.save(update_fields=['title', 'updated_at'])
        return JsonResponse({'success': True, 'message': answer, 'data': data,
                             'action_type': action_type, 'status': status,
                             'conversation_id': conversation.pk})
    except (PermissionDenied, ValidationError, ValueError) as exc:
        message = str(exc)
        AIMessage.objects.create(conversation=conversation, role='assistant', content=message,
                                 action_status='error')
        AIActionLog.objects.create(conversation=conversation, actor=request.user,
                                   action_type='safe_action', status='error',
                                   details={'error': message})
        return JsonResponse({'success': False, 'error': message}, status=400)