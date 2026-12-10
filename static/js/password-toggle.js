/* Show/hide password button.
   Adds an "eye" button inside every password box (log in, create account, ...).
   Progressive enhancement: without JavaScript the field simply stays a normal hidden-password box.
   Nothing is sent anywhere: this only switches the box between type="password" and type="text". */
(function () {
  'use strict';

  var EYE = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M1.5 12S5.5 5 12 5s10.5 7 10.5 7-4 7-10.5 7S1.5 12 1.5 12z"/><circle cx="12" cy="12" r="3"/></svg>';
  var EYE_OFF = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M3 3l18 18"/><path d="M10.6 5.100A10.5 10.5 0 0 1 12 5c6.5 0 10.5 7 10.5 7a17.5 17.5 0 0 1-3.2 4"/><path d="M6.6 6.600A17.2 17.2 0 0 0 1.5 12S5.5 19 12 19a10.4 10.4 0 0 0 4.2-.9"/><path d="M9.9 9.900a3 3 0 0 0 4.2 4.2"/></svg>';

  var counter = 0;

  function setVisible(input, button, visible) {
    input.type = visible ? 'text' : 'password';
    button.setAttribute('aria-pressed', visible ? 'true' : 'false');
    button.setAttribute('aria-label', visible ? 'Hide password' : 'Show password');
    button.innerHTML = visible ? EYE_OFF : EYE;
  }

  function enhance(input) {
    if (input.getAttribute('data-pw-ready')) { return; }
    input.setAttribute('data-pw-ready', '1');

    if (!input.id) { counter += 1; input.id = 'pw-input-' + counter; }

    var wrap = document.createElement('div');
    wrap.className = 'pw-field';
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);

    var button = document.createElement('button');
    button.type = 'button';               /* never submits the form */
    button.className = 'pw-toggle';
    button.setAttribute('aria-controls', input.id);
    wrap.appendChild(button);
    setVisible(input, button, false);

    button.addEventListener('click', function () {
      setVisible(input, button, input.type === 'password');
      input.focus();                       /* keep typing where you left off */
    });

    /* Always go back to hidden when the form is sent or the page is restored from history. */
    if (input.form) {
      input.form.addEventListener('submit', function () { setVisible(input, button, false); });
    }
    window.addEventListener('pageshow', function () { setVisible(input, button, false); });
  }

  function init(root) {
    Array.prototype.forEach.call(
      (root || document).querySelectorAll('input[type="password"]'),
      enhance
    );
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', function () { init(); });
  } else {
    init();
  }
  /* Pages that swap content in with htmx get the button too. */
  document.addEventListener('htmx:afterSettle', function (event) { init(event.target); });
})();
