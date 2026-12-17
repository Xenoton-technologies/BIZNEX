$(function () {
  $('#menuToggle').on('click', function () {
    $('#sidebar').toggleClass('open');
  });

  $(document).on('click', function (e) {
    if ($(window).width() < 992 && !$(e.target).closest('#sidebar,#menuToggle').length) {
      $('#sidebar').removeClass('open');
    }
  });

  var SIDEBAR_COLLAPSE_KEY = 'bmc_sidebar_collapsed';

  function applySidebarCollapsed(collapsed, persist) {
    var isDesktop = window.innerWidth >= 992;
    var effective = Boolean(collapsed) && isDesktop;
    var $sidebar = $('#sidebar');
    var $btn = $('#sidebarCollapse');
    var $icon = $btn.find('i');

    document.documentElement.classList.toggle('sidebar-is-collapsed', effective);
    $sidebar.toggleClass('collapsed', effective);

    if ($btn.length) {
      var label = effective ? 'Expand sidebar' : 'Collapse sidebar';
      $btn.attr({
        'aria-label': label,
        'aria-expanded': effective ? 'false' : 'true',
        title: label,
      });
    }
    if ($icon.length) {
      $icon.toggleClass('bi-chevron-double-left', !effective).toggleClass('bi-chevron-double-right', effective);
    }

    if (persist) {
      try {
        window.localStorage.setItem(SIDEBAR_COLLAPSE_KEY, collapsed ? '1' : '0');
      } catch (e) {}
    }
  }

  function syncSidebarPreferenceFromStorage() {
    var saved = false;
    try {
      saved = window.localStorage.getItem(SIDEBAR_COLLAPSE_KEY) === '1';
    } catch (e) {
      saved = document.documentElement.classList.contains('sidebar-is-collapsed');
    }
    applySidebarCollapsed(saved, false);
  }

  syncSidebarPreferenceFromStorage();

  $('#sidebarCollapse').on('click', function () {
    var currentlyCollapsed = $('#sidebar').hasClass('collapsed') || document.documentElement.classList.contains('sidebar-is-collapsed');
    applySidebarCollapsed(!currentlyCollapsed, true);
  });

  // Preserve sidebar preference across search submits, redirects, and browser back/forward bfcache
  window.addEventListener('pageshow', syncSidebarPreferenceFromStorage);
  window.addEventListener('resize', function () {
    syncSidebarPreferenceFromStorage();
  });

  // Safe Back navigation: use internal same-origin non-looping referrer when practical, else parent URL
  $(document).on('click', '[data-safe-back]', function (event) {
    var fallbackUrl = $(this).attr('data-safe-back') || $(this).attr('href');
    if (!document.referrer || !fallbackUrl) return;
    try {
      var ref = new URL(document.referrer);
      if (ref.origin !== window.location.origin) return;
      if (ref.pathname === window.location.pathname) return;
      if (/^\/auth\/(login|logout|register|password)/.test(ref.pathname)) return;
      if (/\/(create|add|edit|delete)\/?$/.test(ref.pathname)) return;
      event.preventDefault();
      window.location.assign(ref.href);
    } catch (e) {}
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
      trigger.classList.remove('is-popup-open');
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
      trigger.classList.add('is-popup-open');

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

  $('form[data-validate-profile]').on('submit', function (event) {
    var form = this;
    var first = $.trim($(form).find('[name="first_name"]').val() || '');
    var last = $.trim($(form).find('[name="last_name"]').val() || '');
    var email = $.trim($(form).find('[name="email"]').val() || '');
    $(form).find('.js-profile-client-error').remove();
    var firstInvalid = null;
    if (!first) firstInvalid = $(form).find('[name="first_name"]');
    else if (!last) firstInvalid = $(form).find('[name="last_name"]');
    else if (!email || email.indexOf('@') === -1) firstInvalid = $(form).find('[name="email"]');
    if (firstInvalid && firstInvalid.length) {
      event.preventDefault();
      firstInvalid.after('<p class="tw-error js-profile-client-error">Please complete this required field.</p>');
      firstInvalid.trigger('focus');
    }
  });

  // Live avatar preview on My Profile
  $(document).on('change', 'input[data-avatar-input]', function () {
    var input = this;
    var file = input.files && input.files[0];
    if (!file || !file.type || file.type.indexOf('image/') !== 0) return;
    var reader = new FileReader();
    reader.onload = function (e) {
      var $preview = $('#avatarPreview');
      var $fallback = $('#avatarFallback');
      if ($preview.length) {
        $preview.attr('src', e.target.result).removeClass('d-none');
      } else if ($fallback.length) {
        $fallback.replaceWith(
          $('<img>', {
            id: 'avatarPreview',
            src: e.target.result,
            alt: 'Selected profile photo preview',
            class: 'rounded-circle object-fit-cover border',
            style: 'width:64px;height:64px;',
          })
        );
      }
      if ($fallback.length) $fallback.addClass('d-none');
    };
    reader.readAsDataURL(file);
  });

  // Pre-select recipient in Network Connections when clicking a directory card "Connect" button
  $(document).on('click', '[data-select-member]', function () {
    var userId = String($(this).data('select-member') || '');
    var $select = $('#id_recipient');
    if (userId && $select.length) {
      $select.val(userId).trigger('change').trigger('focus');
    }
  });

  // Organization Form validation (BUG-003): validate only after blur interaction or form submit
  function validateOrgPhone(value) {
    var raw = $.trim(value || '');
    if (!raw) return '';
    if (!/^\+?[\d\s\-()]+$/.test(raw)) {
      return 'Enter a valid phone number using digits only (optional leading + country code).';
    }
    if ((raw.match(/\+/g) || []).length > 1 || (raw.indexOf('+') > 0)) {
      return 'The country code "+" may appear only at the beginning of the phone number.';
    }
    var digits = raw.replace(/\D/g, '');
    if (raw.indexOf('+') === 0) {
      if (raw.indexOf('+91') === 0 && digits.length !== 12) {
        return 'Indian country-code numbers (+91) must have 10 digits after +91.';
      }
      if (digits.length < 10 || digits.length > 15) {
        return 'International phone numbers must contain between 10 and 15 digits.';
      }
    } else if (digits.length !== 10) {
      return 'Enter a valid 10-digit phone number or include a country code (e.g. +91 9876543210).';
    }
    return '';
  }

  function validateOrgEmail(value) {
    var raw = $.trim(value || '');
    if (!raw) return '';
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(raw)) {
      return 'Enter a valid email address.';
    }
    return '';
  }

  function setOrgFieldError($field, message) {
    var $container = $field.closest('.premium-form-field');
    if (!$container.length) $container = $field.parent();
    $container.find('.js-org-client-error').remove();
    if (message) {
      $field.addClass('is-invalid');
      $container.append($('<ul class="errorlist js-org-client-error"></ul>').append($('<li></li>').text(message)));
    } else {
      $field.removeClass('is-invalid');
    }
  }

  $('form[data-validate-org-form]').each(function () {
    var $form = $(this);
    var $phone = $form.find('[name="phone"]');
    var $email = $form.find('[name="email"]');

    $phone.on('blur', function () {
      var val = $.trim($phone.val() || '');
      if (val) setOrgFieldError($phone, validateOrgPhone(val));
      else setOrgFieldError($phone, '');
    });

    $email.on('blur', function () {
      var val = $.trim($email.val() || '');
      if (val) setOrgFieldError($email, validateOrgEmail(val));
      else setOrgFieldError($email, '');
    });

    $form.on('submit', function (event) {
      var phoneErr = validateOrgPhone($phone.val());
      var emailErr = validateOrgEmail($email.val());
      setOrgFieldError($phone, phoneErr);
      setOrgFieldError($email, emailErr);
      if (phoneErr || emailErr) {
        event.preventDefault();
        (phoneErr ? $phone : $email).trigger('focus');
      }
    });
  });
});
