(function (window, $) {
  'use strict';

  var Biznex = (window.Biznex = window.Biznex || {});

  function applyValidationResult($form, result) {
    Biznex.FormUtils.clearFormErrors($form);
    if (result.valid) return true;

    var firstInvalidInput = null;
    Object.keys(result.errors).forEach(function (fieldName) {
      var $input = $form.find('[name="' + fieldName + '"]');
      if ($input.length) {
        Biznex.FormUtils.showFieldError($input[0], result.errors[fieldName]);
        if (!firstInvalidInput) {
          firstInvalidInput = $input[0];
        }
      }
    });

    if (firstInvalidInput) {
      firstInvalidInput.focus();
    }
    return false;
  }

  function validateLoginForm($form) {
    var V = Biznex.Validation;
    var username = $form.find('[name="username"]').val() || '';
    var password = $form.find('[name="password"]').val() || '';

    var result = V.validateFields([
      {
        name: 'username',
        value: username,
        rules: [
          {
            check: V.isRequired,
            message: 'Please enter your username or email address.',
          },
        ],
      },
      {
        name: 'password',
        value: password,
        rules: [
          {
            check: V.isRequired,
            message: 'Please enter your password.',
          },
        ],
      },
    ]);

    return applyValidationResult($form, result);
  }

  function validateRegisterForm($form) {
    var V = Biznex.Validation;
    var firstName = $form.find('[name="first_name"]').val() || '';
    var lastName = $form.find('[name="last_name"]').val() || '';
    var username = $form.find('[name="username"]').val() || '';
    var email = $form.find('[name="email"]').val() || '';
    var password = $form.find('[name="password"]').val() || '';
    var passwordConfirm = $form.find('[name="password_confirm"]').val() || '';

    var result = V.validateFields([
      {
        name: 'first_name',
        value: firstName,
        rules: [{ check: V.isRequired, message: 'First name is required.' }],
      },
      {
        name: 'last_name',
        value: lastName,
        rules: [{ check: V.isRequired, message: 'Last name is required.' }],
      },
      {
        name: 'username',
        value: username,
        rules: [
          { check: V.isRequired, message: 'Please choose a username.' },
          {
            check: V.isValidUsername,
            message: 'Use letters, numbers, and underscores for the username.',
          },
        ],
      },
      {
        name: 'email',
        value: email,
        rules: [
          { check: V.isRequired, message: 'Email address is required.' },
          { check: V.isEmail, message: 'Enter a valid email address.' },
        ],
      },
      {
        name: 'password',
        value: password,
        rules: [
          { check: V.isRequired, message: 'Please create a password.' },
          {
            check: function (val) {
              return V.minLength(val, 8);
            },
            message: 'Password must be at least 8 characters.',
          },
        ],
      },
      {
        name: 'password_confirm',
        value: passwordConfirm,
        rules: [
          { check: V.isRequired, message: 'Please confirm your password.' },
          {
            check: function (val) {
              return V.matches(val, password);
            },
            message: 'Passwords do not match.',
          },
        ],
      },
    ]);

    return applyValidationResult($form, result);
  }

  function validateForgotPasswordForm($form) {
    var V = Biznex.Validation;
    var email = $form.find('[name="email"]').val() || '';

    var result = V.validateFields([
      {
        name: 'email',
        value: email,
        rules: [
          { check: V.isRequired, message: 'Email address is required.' },
          { check: V.isEmail, message: 'Enter a valid email address.' },
        ],
      },
    ]);

    return applyValidationResult($form, result);
  }

  function validateResetConfirmForm($form) {
    var V = Biznex.Validation;
    var password1 = $form.find('[name="new_password1"]').val() || '';
    var password2 = $form.find('[name="new_password2"]').val() || '';

    var result = V.validateFields([
      {
        name: 'new_password1',
        value: password1,
        rules: [
          { check: V.isRequired, message: 'Please enter a new password.' },
          {
            check: function (val) {
              return V.minLength(val, 8);
            },
            message: 'Password must be at least 8 characters.',
          },
        ],
      },
      {
        name: 'new_password2',
        value: password2,
        rules: [
          { check: V.isRequired, message: 'Please confirm your new password.' },
          {
            check: function (val) {
              return V.matches(val, password1);
            },
            message: 'Passwords do not match.',
          },
        ],
      },
    ]);

    return applyValidationResult($form, result);
  }

  function bindLiveClear($form) {
    $form.on('input change', 'input, select, textarea', function () {
      Biznex.FormUtils.clearFieldError(this);
    });
  }

  Biznex.AuthValidation = {
    validateLoginForm: validateLoginForm,
    validateRegisterForm: validateRegisterForm,
    validateForgotPasswordForm: validateForgotPasswordForm,
    validateResetConfirmForm: validateResetConfirmForm,
    bindLiveClear: bindLiveClear,
  };
})(window, jQuery);
