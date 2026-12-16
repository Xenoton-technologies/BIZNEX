(function (window) {
  'use strict';

  var Biznex = (window.Biznex = window.Biznex || {});

  function getCookie(name) {
    if (!document.cookie) return '';
    var cookies = document.cookie.split(';');
    for (var i = 0; i < cookies.length; i += 1) {
      var cookie = cookies[i].trim();
      if (cookie.indexOf(name + '=') === 0) {
        return decodeURIComponent(cookie.slice(name.length + 1));
      }
    }
    return '';
  }

  function getToken(formElement) {
    if (formElement) {
      var formInput = formElement.querySelector('input[name="csrfmiddlewaretoken"]');
      if (formInput && formInput.value) {
        return formInput.value;
      }
    }
    var domInput = document.querySelector('input[name="csrfmiddlewaretoken"]');
    if (domInput && domInput.value) {
      return domInput.value;
    }
    return getCookie('csrftoken');
  }

  function getHeaders(formElement) {
    var token = getToken(formElement);
    return token ? { 'X-CSRFToken': token } : {};
  }

  Biznex.Csrf = {
    getToken: getToken,
    getHeaders: getHeaders,
  };
})(window);
