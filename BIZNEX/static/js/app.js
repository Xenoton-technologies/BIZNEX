$(function () {
  $('#menuToggle').on('click', function () {
    $('#sidebar').toggleClass('open');
  });

  $(document).on('click', function (e) {
    if ($(window).width() < 992 && !$(e.target).closest('#sidebar,#menuToggle').length) {
      $('#sidebar').removeClass('open');
    }
  });

  $('#sidebarCollapse').on('click', function () {
    $('#sidebar').toggleClass('collapsed');
  });

  if (window.BmcModal && window.BmcModal.init) {
    window.BmcModal.init();
  } else {
    $(document).on('click', '[data-confirm]', function () {
      return window.confirm($(this).data('confirm'));
    });
  }

  var popupTriggers = Array.prototype.slice.call(document.querySelectorAll('.sidebar-popup-trigger'));
  var sidebarPopups = Array.prototype.slice.call(document.querySelectorAll('.sidebar-popup'));

  function closeSidebarPopups(restoreFocus) {
    sidebarPopups.forEach(function (popup) {
      popup.classList.remove('show');
      popup.setAttribute('aria-hidden', 'true');
      popup.style.left = '';
      popup.style.top = '';
    });
    popupTriggers.forEach(function (trigger) {
      var wasExpanded = trigger.getAttribute('aria-expanded') === 'true';
      trigger.setAttribute('aria-expanded', 'false');
      trigger.classList.remove('active');
      if (restoreFocus && wasExpanded) trigger.focus();
    });
  }

  popupTriggers.forEach(function (trigger) {
    trigger.addEventListener('click', function (event) {
      event.stopPropagation();
      var popup = document.getElementById(trigger.dataset.popup);
      if (!popup) return;
      var shouldOpen = !popup.classList.contains('show');
      closeSidebarPopups(false);
      if (!shouldOpen) return;

      popup.classList.add('show');
      popup.setAttribute('aria-hidden', 'false');
      trigger.setAttribute('aria-expanded', 'true');
      trigger.classList.add('active');

      var sidebar = document.getElementById('sidebar');
      var triggerRect = trigger.getBoundingClientRect();
      var popupRect = popup.getBoundingClientRect();
      var maxLeft = window.innerWidth - popupRect.width - 12;
      var maxTop = window.innerHeight - popupRect.height - 12;

      var inSidebar = sidebar && sidebar.contains(trigger);
      var left;
      var top;
      if (inSidebar && window.innerWidth >= 992) {
        var sidebarRect = sidebar.getBoundingClientRect();
        left = Math.min(sidebarRect.right + 8, maxLeft);
        top = Math.min(Math.max(12, triggerRect.top), Math.max(12, maxTop));
      } else {
        left = Math.min(triggerRect.left, maxLeft);
        top = Math.min(Math.max(12, triggerRect.bottom + 6), Math.max(12, maxTop));
      }

      popup.style.left = Math.max(12, left) + 'px';
      popup.style.top = top + 'px';
      var firstLink = popup.querySelector('a');
      if (firstLink) firstLink.focus();
    });
  });

  document.addEventListener('click', function (event) {
    if (!event.target.closest('.sidebar-popup') && !event.target.closest('.sidebar-popup-trigger')) {
      closeSidebarPopups(false);
    }
  });
  sidebarPopups.forEach(function (popup) {
    popup.addEventListener('click', function (event) {
      if (event.target.closest('a')) closeSidebarPopups(false);
    });
  });
  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') closeSidebarPopups(true);
  });
  window.addEventListener('resize', function () {
    closeSidebarPopups(false);
  });

  if (window.BmcTheme && window.BmcTheme.init) {
    window.BmcTheme.init();
  }

  function refreshNotificationCount() {
    var badge = document.getElementById('notificationBadge');
    if (!badge || document.documentElement.dataset.authenticated !== 'true') return;
    fetch('/notifications/count/', {
      headers: { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
    })
      .then(function (r) {
        if (!r.ok) return null;
        return r.json();
      })
      .then(function (data) {
        if (!data || typeof data.count !== 'number') return;
        badge.textContent = data.count;
        badge.hidden = data.count < 1;
      })
      .catch(function () {});
  }

  if (document.documentElement.dataset.authenticated === 'true' && document.getElementById('notificationBadge')) {
    refreshNotificationCount();
    window.setInterval(refreshNotificationCount, 60000);
  }

  $('#aiFloatButton').on('click', function () {
    $('#aiFloatingPanel').toggleClass('open');
    $('#aiFloatInput').trigger('focus');
  });
  $('#aiFloatClose').on('click', function () {
    $('#aiFloatingPanel').removeClass('open');
  });
  $('#aiFloatForm').on('submit', function (event) {
    event.preventDefault();
    var input = $('#aiFloatInput');
    var text = input.val().trim();
    if (!text) return;
    var messages = $('#aiFloatMessages');
    messages.append($('<div class="ai-message user"></div>').text(text));
    input.val('');
    $.ajax({
      url: '/ai-assistant/send/',
      method: 'POST',
      data: $(this).serializeArray().concat([{ name: 'message', value: text }]),
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
      success: function (payload) {
        messages.append($('<div class="ai-message assistant"></div>').text(payload.message));
        if (payload.data && Array.isArray(payload.data.members)) {
          payload.data.members.slice(0, 4).forEach(function (m) {
            var row = $('<div class="ai-data-row"></div>');
            row.append($('<strong></strong>').text(m.name));
            row.append($('<span></span>').text(' — ' + (m.business_name || m.organization || '')));
            messages.append(row);
          });
        }
        if (payload.data && Array.isArray(payload.data.meetings)) {
          payload.data.meetings.slice(0, 4).forEach(function (mtg) {
            var row = $('<div class="ai-data-row"></div>');
            row.append($('<strong></strong>').text(mtg.title));
            row.append($('<span></span>').text(' · ' + (mtg.date || '') + ' ' + (mtg.time || '')));
            messages.append(row);
          });
        }
        messages.scrollTop(messages[0].scrollHeight);
      },
      error: function (xhr) {
        var payload = xhr.responseJSON || {};
        messages.append($('<div class="ai-message system"></div>').text(payload.error || 'Unable to process request.'));
        messages.scrollTop(messages[0].scrollHeight);
      },
    });
  });
});
