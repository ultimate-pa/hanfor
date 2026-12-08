// Stylesheets
// All CSS of the frontend have to be imported here (also the CSS of plugins that only some pages use), so that it is
// included in the dist/layout_globals.css.
// The webpack build fails if another entry emits CSS.
// Keep app.css last, so that it can override the plugin styles.
require('../scss/custom.scss');
require('datatables.net-bs5/css/dataTables.bootstrap5.css');
require('datatables.net-select-bs5/css/select.bootstrap5.css');
require('../css/column-resize.css');
require('jquery-ui/themes/base/all.css');
require('awesomplete/awesomplete.css');
require('../css/bootstrap-tokenfield.css');
require('../css/tether.css');
require('../css/simulator-modal.css');
require('../css/app.css');

// Dark theme switch.
function update_color_theme() {
  let theme_switch = $('#dark_theme_switch');
  const theme_is_dark =
    localStorage.getItem('color_mode') !== null &&
    localStorage.getItem('color_mode') === 'dark';

  if (theme_is_dark) {
    document.body.setAttribute('data-theme', 'dark');
    theme_switch.prop('checked', true);
  } else {
    document.body.removeAttribute('data-theme');
    theme_switch.prop('checked', false);
  }
}

$('#dark_theme_switch').on('change', function() {
  if ($(this).is(':checked')) {
    localStorage.setItem('color_mode', 'dark');
  } else {
    localStorage.setItem('color_mode', 'light');
    document.body.removeAttribute('data-theme');
  }
  update_color_theme();
});

window.addEventListener('load', function() {
  update_color_theme();
});
