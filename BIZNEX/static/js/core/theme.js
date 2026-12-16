(function (window, $) {
  'use strict';

  var root = document.documentElement;

  function updateThemeIcon() {
    var dark = root.classList.contains('theme-dark');
    $('#themeToggle i').attr('class', dark ? 'bi bi-moon' : 'bi bi-sun');
    $('#themeToggle').attr(
      'aria-label',
      dark ? 'Dark mode active. Switch to light theme' : 'Light mode active. Switch to dark theme'
    );
  }

  function saveThemePreference(mode, accent) {
    var token = $('#themePreferenceForm input[name=csrfmiddlewaretoken]').val();
    return $.ajax({
      url: '/auth/theme-preference/',
      method: 'POST',
      data: { theme_mode: mode, accent: accent },
      headers: { 'X-CSRFToken': token },
    });
  }

  function initThemeManager() {
    updateThemeIcon();

    $('#themeToggle').on('click', function () {
      var priorMode = root.dataset.theme || 'light';
      var priorDark = root.classList.contains('theme-dark');
      var nextMode = priorDark ? 'light' : 'dark';
      root.dataset.theme = nextMode;
      root.classList.toggle('theme-dark', nextMode === 'dark');
      $('#appearanceMode').val(nextMode);
      updateThemeIcon();

      saveThemePreference(nextMode, root.dataset.accent || 'ocean').fail(function () {
        root.dataset.theme = priorMode;
        root.classList.toggle('theme-dark', priorDark);
        $('#appearanceMode').val(priorMode);
        updateThemeIcon();
        if (window.BmcModal && window.BmcModal.alert) {
          window.BmcModal.alert('Theme preference could not be saved. Please try again.');
        } else {
          window.alert('Theme could not be saved. Please try again.');
        }
      });
    });

    if (window.matchMedia) {
      var systemTheme = window.matchMedia('(prefers-color-scheme: dark)');
      var applySystemTheme = function () {
        if (root.dataset.theme === 'system') {
          root.classList.toggle('theme-dark', systemTheme.matches);
          updateThemeIcon();
        }
      };
      if (systemTheme.addEventListener) systemTheme.addEventListener('change', applySystemTheme);
      else if (systemTheme.addListener) systemTheme.addListener(applySystemTheme);
    }
  }

  window.BmcTheme = {
    updateThemeIcon: updateThemeIcon,
    saveThemePreference: saveThemePreference,
    init: initThemeManager,
  };
})(window, jQuery);
