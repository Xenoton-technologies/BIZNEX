(function (window, $) {
  'use strict';

  var activeConfirmCallback = null;

  function closeConfirmModal() {
    var $modal = $('#bmcConfirmModal');
    if (!$modal.length) return;
    $modal.addClass('hidden').removeClass('flex');
    activeConfirmCallback = null;
  }

  function openConfirmModal(message, onConfirm) {
    var $modal = $('#bmcConfirmModal');
    if (!$modal.length) {
      if (window.confirm(message)) onConfirm();
      return;
    }
    activeConfirmCallback = onConfirm;
    $('#bmcConfirmTitle').text('Confirm Action');
    $('#bmcConfirmMessage').text(message || 'Are you sure you want to continue?');
    $modal.removeClass('hidden').addClass('flex');
    $('#bmcConfirmProceed').trigger('focus');
  }

  function initConfirmModal() {
    var $modal = $('#bmcConfirmModal');
    if (!$modal.length) return;

    $('#bmcConfirmCancel').on('click', closeConfirmModal);
    $('#bmcConfirmProceed').on('click', function () {
      var cb = activeConfirmCallback;
      closeConfirmModal();
      if (typeof cb === 'function') cb();
    });
    $modal.on('click', function (event) {
      if (event.target === $modal[0]) closeConfirmModal();
    });
    $(document).on('keydown', function (event) {
      if (event.key === 'Escape' && !$modal.hasClass('hidden')) closeConfirmModal();
    });

    $(document).on('click', '[data-confirm]', function (event) {
      var trigger = this;
      if (trigger.dataset.confirmBypass === 'true') {
        delete trigger.dataset.confirmBypass;
        return true;
      }
      var submitter = null;
      if (trigger.tagName === 'FORM') {
        submitter = event.target && event.target.closest
          ? event.target.closest('button[type="submit"], button:not([type]), input[type="submit"]')
          : null;
        if (!submitter && event.target !== trigger) return true;
      }
      var msg = $(trigger).data('confirm');
      if (!msg) return true;
      event.preventDefault();
      openConfirmModal(String(msg), function () {
        if (trigger.tagName === 'A' && trigger.href) {
          window.location.assign(trigger.href);
        } else if (trigger.tagName === 'FORM') {
          trigger.dataset.confirmBypass = 'true';
          if (typeof trigger.requestSubmit === 'function') {
            trigger.requestSubmit(submitter && trigger.contains(submitter) ? submitter : undefined);
          } else {
            trigger.submit();
          }
        } else if (trigger.form && trigger.type === 'submit') {
          trigger.dataset.confirmBypass = 'true';
          trigger.click();
        } else {
          trigger.dataset.confirmBypass = 'true';
          trigger.click();
        }
      });
      return false;
    });

    $(document).on('submit', 'form[data-confirm]', function (event) {
      var form = this;
      if (form.dataset.confirmBypass === 'true') {
        delete form.dataset.confirmBypass;
        return true;
      }
      var msg = $(form).data('confirm');
      if (!msg) return true;
      event.preventDefault();
      openConfirmModal(String(msg), function () {
        form.dataset.confirmBypass = 'true';
        if (typeof form.requestSubmit === 'function') {
          form.requestSubmit();
        } else {
          form.submit();
        }
      });
      return false;
    });
  }

  window.BmcModal = {
    confirm: openConfirmModal,
    close: closeConfirmModal,
    init: initConfirmModal,
  };
})(window, jQuery);
