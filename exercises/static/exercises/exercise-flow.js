/* Shared flow for exercise pages: before -> exercise -> after.
   Without JavaScript every section stays visible and the form still submits. */
(function () {
  'use strict';

  document.documentElement.classList.add('ex-js');

  var form = document.querySelector('[data-exercise-form]');
  if (!form) { return; }

  var sections = {};
  Array.prototype.forEach.call(form.querySelectorAll('[data-section]'), function (el) {
    sections[el.getAttribute('data-section')] = el;
  });

  /* Show one section, hide the others, and move focus to its heading. */
  function show(name, moveFocus) {
    Object.keys(sections).forEach(function (key) {
      sections[key].hidden = (key !== name);
    });
    var heading = sections[name] && sections[name].querySelector('h1, h2');
    if (heading && moveFocus !== false) {
      heading.setAttribute('tabindex', '-1');
      heading.focus();
    }
  }

  function clearRadios(name) {
    Array.prototype.forEach.call(
      form.querySelectorAll('input[type="radio"][name="' + name + '"]'),
      function (radio) { radio.checked = false; }
    );
  }

  /* Buttons with data-goto move to another section. data-clear empties a scale first. */
  form.addEventListener('click', function (event) {
    var button = event.target.closest('[data-goto]');
    if (!button) { return; }
    var toClear = button.getAttribute('data-clear');
    if (toClear) { clearRadios(toClear); }
    show(button.getAttribute('data-goto'));
  });

  /* Pressing Enter inside the form must not save it early. */
  form.addEventListener('keydown', function (event) {
    if (event.key === 'Enter' && event.target.tagName === 'INPUT') {
      event.preventDefault();
    }
  });

  window.ExerciseFlow = { show: show };
  show('before', false);
})();
