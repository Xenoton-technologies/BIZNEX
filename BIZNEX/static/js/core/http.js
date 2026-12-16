(function (window, $) {
  'use strict';

  var Biznex = (window.Biznex = window.Biznex || {});

  function extractErrorMessage(xhr, fallback) {
    var defaultMessage = fallback || 'Request could not be completed. Please try again.';
    if (!xhr) return defaultMessage;
    if (xhr.status === 0) {
      return 'Network connection error. Please check your connection and try again.';
    }
    if (xhr.status === 403) {
      return 'Security verification failed. Please refresh the page and try again.';
    }
    if (xhr.status === 429) {
      return 'Too many attempts. Please wait a moment before trying again.';
    }

    var payload = xhr.responseJSON;
    if (payload) {
      if (typeof payload.message === 'string' && payload.message.trim()) {
        return payload.message;
      }
      if (typeof payload.detail === 'string' && payload.detail.trim()) {
        return payload.detail;
      }
      if (typeof payload.error === 'string' && payload.error.trim()) {
        return payload.error;
      }
    }
    return defaultMessage;
  }

  function request(options) {
    var settings = options || {};
    var method = (settings.method || 'GET').toUpperCase();
    var headers = $.extend(
      {
        'X-Requested-With': 'XMLHttpRequest',
        Accept: 'application/json',
      },
      method !== 'GET' && method !== 'HEAD' ? Biznex.Csrf.getHeaders(settings.form) : {},
      settings.headers || {}
    );

    if (typeof settings.onStart === 'function') {
      settings.onStart();
    }

    return $.ajax({
      url: settings.url,
      method: method,
      data: settings.data,
      dataType: settings.dataType || 'json',
      headers: headers,
    })
      .then(
        function (response) {
          return response;
        },
        function (xhr) {
          var normalized = {
            status: xhr ? xhr.status : 0,
            message: extractErrorMessage(xhr, settings.fallbackError),
            errors: (xhr && xhr.responseJSON && xhr.responseJSON.errors) || null,
            data: (xhr && xhr.responseJSON) || null,
          };
          return $.Deferred().reject(normalized).promise();
        }
      )
      .always(function () {
        if (typeof settings.onFinish === 'function') {
          settings.onFinish();
        }
      });
  }

  function postForm(url, formElement, options) {
    var $form = $(formElement);
    return request(
      $.extend({}, options, {
        url: url || $form.attr('action') || window.location.pathname,
        method: 'POST',
        form: $form[0],
        data: $form.serialize(),
      })
    );
  }

  Biznex.Http = {
    request: request,
    postForm: postForm,
    extractErrorMessage: extractErrorMessage,
  };
})(window, jQuery);
