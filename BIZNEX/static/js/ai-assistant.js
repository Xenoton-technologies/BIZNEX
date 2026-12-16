(function () {
  const chatForm = document.getElementById('chatForm');
  const input = document.getElementById('chatInput');
  const messages = document.getElementById('chatMessages');
  const errorBox = document.getElementById('chatError');
  const conversationId = document.getElementById('conversationId');

  function append(role, text) {
    if (!messages) return;
    const node = document.createElement('div');
    node.className = 'ai-message ' + role;
    node.textContent = text;
    messages.appendChild(node);
    messages.scrollTop = messages.scrollHeight;
  }

  async function send(text) {
    if (!text || !chatForm) return;
    append('user', text);
    const typing = document.createElement('div');
    typing.className = 'ai-message assistant ai-typing';
    typing.innerHTML = '<i>•••</i>';
    messages.appendChild(typing);
    errorBox.textContent = '';
    const body = new FormData(chatForm);
    body.set('message', text);
    try {
      const response = await fetch(chatForm.dataset.sendUrl, {method: 'POST', body, headers: {'X-Requested-With': 'XMLHttpRequest'}});
      const payload = await response.json();
      typing.remove();
      if (!payload.success) throw new Error(payload.error || 'Unable to process the request.');
      append('assistant', payload.message);
      if (payload.data && payload.data.members) {
        payload.data.members.slice(0, 6).forEach(function (member) {
          const card = document.createElement('div');
          card.className = 'ai-member-card';
          card.innerHTML = '<strong></strong><span></span><small></small>';
          card.children[0].textContent = member.name;
          card.children[1].textContent = member.business_name || 'Business profile not provided';
          card.children[2].textContent = (member.category || 'Category not provided') + ' · ' + member.organization;
          messages.appendChild(card);
        });
      }
      messages.scrollTop = messages.scrollHeight;
    } catch (error) {
      typing.remove();
      errorBox.textContent = error.message;
    }
  }

  if (chatForm) {
    chatForm.addEventListener('submit', function (event) {
      event.preventDefault();
      const text = input.value.trim();
      input.value = '';
      send(text);
    });
  }
  document.querySelectorAll('.ai-suggestions button').forEach(function (button) {
    button.addEventListener('click', function () { if (input) input.value = button.textContent; send(button.textContent); });
  });
  const newButton = document.getElementById('newConversation');
  if (newButton) newButton.addEventListener('click', async function () {
    const response = await fetch(newButton.dataset.url, {method:'POST', headers:{'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]').value}});
    const payload = await response.json();
    conversationId.value = payload.conversation_id;
    messages.innerHTML = '<div class="ai-message assistant">Hello! I\'m your BMC AI Assistant. How can I help you today?</div>';
  });
  document.querySelectorAll('.ai-history-item[data-id]').forEach(function (button) {
    button.addEventListener('click', function () {
      const targetId = button.dataset.id;
      if (targetId) {
        window.location.assign('/ai-assistant/?conversation_id=' + encodeURIComponent(targetId));
      }
    });
  });
  const clearButton = document.getElementById('clearConversation');
  if (clearButton) clearButton.addEventListener('click', async function () {
    if (!confirm('Clear this conversation?')) return;
    await fetch('/ai-assistant/' + conversationId.value + '/clear/', {method:'POST', headers:{'X-CSRFToken': document.querySelector('[name=csrfmiddlewaretoken]').value}});
    messages.innerHTML = '';
  });
})();
