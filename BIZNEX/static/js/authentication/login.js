(function (window, $) {
  'use strict';

  var Biznex = (window.Biznex = window.Biznex || {});

  var LEGAL_COPY = {
    terms: {
      title: 'BMC Terms of Use',
      body: 'Access to BMC (Business Master Communion) workspaces is restricted to authorized organization members and administrators. Member profiles, referral records, and meeting schedules must be used solely for legitimate business networking in compliance with your organization policies.',
    },
    privacy: {
      title: 'BMC Privacy Policy',
      body: 'BMC isolates organization data by membership and role. Contact visibility is controlled by your profile sharing preferences, and authentication sessions are protected via Django CSRF and HTTP-only session cookies.',
    },
  };

  function bindModeSwitch() {
    var $experience = $('#authExperience');
    if (!$experience.length) return;

    $(document).on('click', '[data-auth-switch]', function (event) {
      var targetMode = $(this).attr('data-auth-switch');
      if (!targetMode) return;
      event.preventDefault();

      var isRegister = targetMode === 'register';
      $('#loginPanel').toggleClass('hidden', isRegister);
      $('#registerPanel').toggleClass('hidden', !isRegister);
      $experience.attr('data-auth-mode', targetMode);
      document.title = isRegister
        ? 'Create account | BMC – Business Master Communion'
        : 'Sign in | BMC – Business Master Communion';
    });
  }

  function bindLegalModal() {
    var $modal = $('#biznexLegalModal');
    if (!$modal.length) return;

    $(document).on('click', '[data-legal-modal]', function (event) {
      event.preventDefault();
      var key = $(this).attr('data-legal-modal');
      var content = LEGAL_COPY[key] || LEGAL_COPY.terms;
      $('#legalModalTitle').text(content.title);
      $('#legalModalBody').text(content.body);
      $modal.removeClass('hidden').addClass('flex');
    });

    $(document).on('click', '[data-legal-close]', function () {
      $modal.addClass('hidden').removeClass('flex');
    });

    $modal.on('click', function (event) {
      if (event.target === $modal[0]) {
        $modal.addClass('hidden').removeClass('flex');
      }
    });

    $(document).on('keydown', function (event) {
      if (event.key === 'Escape' && !$modal.hasClass('hidden')) {
        $modal.addClass('hidden').removeClass('flex');
      }
    });
  }

  function bindLoginForm() {
    var $form = $('#loginForm');
    if (!$form.length) return;

    Biznex.AuthValidation.bindLiveClear($form);

    $form.on('submit', function (event) {
      event.preventDefault();
      if ($form.data('submitting')) return;

      Biznex.Notification.clearAlert('#loginAlert');

      if (!Biznex.AuthValidation.validateLoginForm($form)) {
        return;
      }

      var $submitBtn = $('#loginSubmit');

      Biznex.Http.postForm($form.attr('action'), $form[0], {
        fallbackError: 'Unable to sign in. Please check your credentials and try again.',
        onStart: function () {
          $form.data('submitting', true);
          Biznex.FormUtils.setButtonLoading($submitBtn, true);
        },
        onFinish: function () {
          $form.data('submitting', false);
          Biznex.FormUtils.setButtonLoading($submitBtn, false);
        },
      })
        .done(function (response) {
          if (response && response.success && response.redirect_url) {
            window.location.assign(response.redirect_url);
          } else {
            window.location.assign('/dashboard/');
          }
        })
        .fail(function (err) {
          if (err && err.errors) {
            Biznex.FormUtils.applyServerFieldErrors($form[0], err.errors);
          }
          Biznex.Notification.showAlert(
            '#loginAlert',
            (err && err.message) || 'Invalid username or password.',
            'error'
          );
        });
    });
  }

  function bindRegisterForm() {
    var $form = $('#registerForm');
    if (!$form.length) return;

    Biznex.AuthValidation.bindLiveClear($form);

    $form.on('submit', function (event) {
      Biznex.Notification.clearAlert('#registerAlert');
      if (!Biznex.AuthValidation.validateRegisterForm($form)) {
        event.preventDefault();
        return;
      }
      Biznex.FormUtils.setButtonLoading($('#registerSubmit'), true);
    });
  }

  function bindForgotPasswordForm() {
    var $form = $('#forgotPasswordForm');
    if (!$form.length) return;

    Biznex.AuthValidation.bindLiveClear($form);

    $form.on('submit', function (event) {
      Biznex.Notification.clearAlert('#forgotPasswordAlert');
      if (!Biznex.AuthValidation.validateForgotPasswordForm($form)) {
        event.preventDefault();
        return;
      }
      Biznex.FormUtils.setButtonLoading($('#forgotPasswordSubmit'), true);
    });
  }

  function bindResetConfirmForm() {
    var $form = $('#resetConfirmForm');
    if (!$form.length) return;

    Biznex.AuthValidation.bindLiveClear($form);
    $form.on('submit', function (event) {
      Biznex.Notification.clearAlert('#resetConfirmAlert');
      if (!Biznex.AuthValidation.validateResetConfirmForm($form)) {
        event.preventDefault();
        return;
      }
      Biznex.FormUtils.setButtonLoading($('#resetConfirmSubmit'), true);
    });
  }

  $(function () {
    Biznex.Notification.bindDismissHandlers(document);
    Biznex.PasswordToggle.init(document);
    bindModeSwitch();
    bindLegalModal();
    bindLoginForm();
    bindRegisterForm();
    bindForgotPasswordForm();
    bindResetConfirmForm();
  });
})(window, jQuery);
