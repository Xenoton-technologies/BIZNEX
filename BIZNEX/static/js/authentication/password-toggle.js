(function (window, $) {
  'use strict';

  var Biznex = (window.Biznex = window.Biznex || {});

  function toggleVisibility($button) {
    var targetId = $button.attr('data-password-toggle');
    if (!targetId) return;

    var $input = $('#' + targetId);
    if (!$input.length) return;

    var isCurrentlyPassword = $input.attr('type') === 'password';
    var nextType = isCurrentlyPassword ? 'text' : 'password';

    $input.attr('type', nextType);
    $button.attr('aria-pressed', isCurrentlyPassword ? 'true' : 'false');
    $button.attr('aria-label', isCurrentlyPassword ? 'Hide password' : 'Show password');
    $button
      .find('[data-password-icon]')
      .toggleClass('bi-eye', !isCurrentlyPassword)
      .toggleClass('bi-eye-slash', isCurrentlyPassword);
    $button.find('[data-password-text]').text(isCurrentlyPassword ? 'Hide' : 'Show');
  }

  function init(root) {
    $(root || document).on('click', '[data-password-toggle]', function (event) {
      event.preventDefault();
      toggleVisibility($(this));
    });
  }

  Biznex.PasswordToggle = {
    init: init,
    toggleVisibility: toggleVisibility,
  };
})(window, jQuery);
