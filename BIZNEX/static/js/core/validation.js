(function (window) {
  'use strict';

  var Biznex = (window.Biznex = window.Biznex || {});

  var EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  var USERNAME_REGEX = /^[A-Za-z0-9_]+$/;

  function isRequired(value) {
    return typeof value === 'string' ? value.trim().length > 0 : Boolean(value);
  }

  function isEmail(value) {
    return typeof value === 'string' && EMAIL_REGEX.test(value.trim());
  }

  function isValidUsername(value) {
    return typeof value === 'string' && USERNAME_REGEX.test(value.trim());
  }

  function minLength(value, length) {
    return typeof value === 'string' && value.length >= length;
  }

  function matches(value, targetValue) {
    return value === targetValue;
  }

  /**
   * Evaluates ordered validation rules and returns the first error per field
   * (adapted from HTP toError/Vuelidate pattern).
   */
  function validateFields(fieldRules) {
    var errors = {};
    var valid = true;

    for (var i = 0; i < fieldRules.length; i += 1) {
      var entry = fieldRules[i];
      var rules = entry.rules || [];
      for (var j = 0; j < rules.length; j += 1) {
        var rule = rules[j];
        if (!rule.check(entry.value)) {
          errors[entry.name] = rule.message;
          valid = false;
          break;
        }
      }
    }

    return {
      valid: valid,
      errors: errors,
    };
  }

  Biznex.Validation = {
    isRequired: isRequired,
    isEmail: isEmail,
    isValidUsername: isValidUsername,
    minLength: minLength,
    matches: matches,
    validateFields: validateFields,
  };
})(window);
