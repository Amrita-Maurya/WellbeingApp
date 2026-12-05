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

  /* A small "where am I" indicator (Start / Practice / Reflect). Built here, so without
     JavaScript nothing changes: every section stays visible. */
  var stageNames = Object.keys(sections);
  var stageLabels = { before: 'Start', exercise: 'Practice', after: 'Reflect' };
  var stages = null;
  if (stageNames.length > 1) {
    stages = document.createElement('ol');
    stages.className = 'ex-stages';
    stages.setAttribute('aria-label', 'Progress through this exercise');
    stageNames.forEach(function (key) {
      var item = document.createElement('li');
      item.textContent = stageLabels[key] || key;
      item.setAttribute('data-stage', key);
      stages.appendChild(item);
    });
    form.insertBefore(stages, form.firstChild);
  }

  function updateStages(name) {
    if (!stages) { return; }
    var reached = false;
    Array.prototype.forEach.call(stages.children, function (item) {
      var key = item.getAttribute('data-stage');
      item.classList.toggle('is-current', key === name);
      item.classList.toggle('is-done', !reached && key !== name);
      if (key === name) { reached = true; item.setAttribute('aria-current', 'step'); }
      else { item.removeAttribute('aria-current'); }
    });
  }

  /* Show one section, hide the others, and move focus to its heading. */
  function show(name, moveFocus) {
    Object.keys(sections).forEach(function (key) {
      sections[key].hidden = (key !== name);
    });
    updateStages(name);
    /* Tell any listener (for example the Soundscape) which stage is showing. */
    if (typeof CustomEvent === 'function') {
      document.dispatchEvent(new CustomEvent('exercise:stage', { detail: { stage: name } }));
    }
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
