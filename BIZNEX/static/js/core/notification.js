(function (window, $) {
  'use strict';

  var Biznex = (window.Biznex = window.Biznex || {});

  var VARIANT_CLASSES = {
    error: {
      box: 'border-red-200 bg-red-50 text-red-700',
      icon: 'bi-exclamation-octagon-fill',
    },
    success: {
      box: 'border-emerald-200 bg-emerald-50 text-emerald-800',
      icon: 'bi-check-circle-fill',
    },
    warning: {
      box: 'border-amber-200 bg-amber-50 text-amber-800',
      icon: 'bi-exclamation-triangle-fill',
    },
    info: {
      box: 'border-sky-200 bg-sky-50 text-sky-800',
      icon: 'bi-info-circle-fill',
    },
  };

  var ALL_BOX_CLASSES =
    'border-red-200 bg-red-50 text-red-700 border-emerald-200 bg-emerald-50 text-emerald-800 border-amber-200 bg-amber-50 text-amber-800 border-sky-200 bg-sky-50 text-sky-800';
  var ALL_ICON_CLASSES =
    'bi-exclamation-octagon-fill bi-check-circle-fill bi-exclamation-triangle-fill bi-info-circle-fill';

  function showAlert(target, message, type) {
    var $box = $(target);
    if (!$box.length) return;
    var variant = VARIANT_CLASSES[type] || VARIANT_CLASSES.error;

    $box.removeClass(ALL_BOX_CLASSES + ' hidden').addClass(variant.box);
    $box
      .find('[data-alert-icon]')
      .removeClass(ALL_ICON_CLASSES)
      .addClass(variant.icon);
    $box.find('[data-alert-message]').text(message || '');
  }

  function clearAlert(target) {
    var $box = $(target);
    if (!$box.length) return;
    $box.addClass('hidden');
    $box.find('[data-alert-message]').text('');
  }

  function bindDismissHandlers(root) {
    $(root || document).on('click', '[data-alert-close]', function () {
      $(this).closest('[data-alert-box]').addClass('hidden');
    });
  }

  Biznex.Notification = {
    showAlert: showAlert,
    clearAlert: clearAlert,
    bindDismissHandlers: bindDismissHandlers,
  };
})(window, jQuery);
