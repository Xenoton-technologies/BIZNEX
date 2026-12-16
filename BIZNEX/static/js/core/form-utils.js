(function (window, $) {
  'use strict';

  var Biznex = (window.Biznex = window.Biznex || {});

  var ERROR_WRAPPER_CLASSES =
    'border-red-500 focus-within:border-red-500 focus-within:ring-red-100';
  var NORMAL_WRAPPER_CLASSES =
    'border-slate-300 focus-within:border-biznex-700 focus-within:ring-biznex-100';

  function setButtonLoading(button, isLoading) {
    var $btn = $(button);
    if (!$btn.length) return;

    var $spinner = $btn.find('[data-btn-spinner]');
    var $icon = $btn.find('[data-btn-icon]');
    var $label = $btn.find('[data-btn-label]');
    var defaultLabel = $btn.data('label') || $label.text();
    var loadingLabel = $btn.data('loading-label') || 'Processing...';

    $btn.prop('disabled', Boolean(isLoading));
    $btn.attr('aria-busy', isLoading ? 'true' : 'false');

    if (isLoading) {
      $spinner.removeClass('hidden');
      $icon.addClass('hidden');
      $label.text(loadingLabel);
    } else {
      $spinner.addClass('hidden');
      $icon.removeClass('hidden');
      $label.text(defaultLabel);
    }
  }

  function showFieldError(inputElement, message) {
    var $input = $(inputElement);
    if (!$input.length) return;

    var fieldId = $input.attr('id');
    var $group = $input.closest('[data-field-group]');
    var $wrapper = $group.find('[data-input-wrapper]');
    var $error = fieldId ? $('#' + fieldId + '_error') : $group.find('[data-field-error-for]');

    $input.attr('aria-invalid', 'true');
    $wrapper.removeClass(NORMAL_WRAPPER_CLASSES).addClass(ERROR_WRAPPER_CLASSES);

    if ($error.length) {
      $error.find('[data-error-text]').text(message);
      $error.removeClass('hidden');
    }
  }

  function clearFieldError(inputElement) {
    var $input = $(inputElement);
    if (!$input.length) return;

    var fieldId = $input.attr('id');
    var $group = $input.closest('[data-field-group]');
    var $wrapper = $group.find('[data-input-wrapper]');
    var $error = fieldId ? $('#' + fieldId + '_error') : $group.find('[data-field-error-for]');

    $input.removeAttr('aria-invalid');
    $wrapper.removeClass(ERROR_WRAPPER_CLASSES).addClass(NORMAL_WRAPPER_CLASSES);

    if ($error.length) {
      $error.find('[data-error-text]').text('');
      $error.addClass('hidden');
    }
  }

  function clearFormErrors(formElement) {
    var $form = $(formElement);
    $form.find('input, select, textarea').each(function () {
      clearFieldError(this);
    });
  }

  function applyServerFieldErrors(formElement, errors) {
    if (!errors || typeof errors !== 'object') return false;
    var $form = $(formElement);
    var applied = false;

    Object.keys(errors).forEach(function (fieldName) {
      if (fieldName === '__all__') return;
      var messages = errors[fieldName];
      var message = Array.isArray(messages) ? messages[0] : String(messages || '');
      if (!message) return;

      var $input = $form.find('[name="' + fieldName + '"]');
      if ($input.length) {
        showFieldError($input[0], message);
        applied = true;
      }
    });

    return applied;
  }

  Biznex.FormUtils = {
    setButtonLoading: setButtonLoading,
    showFieldError: showFieldError,
    clearFieldError: clearFieldError,
    clearFormErrors: clearFormErrors,
    applyServerFieldErrors: applyServerFieldErrors,
  };
})(window, jQuery);
