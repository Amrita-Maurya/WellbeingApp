/* Thought record: shows the seven prompts one at a time.
   Without JavaScript all prompts stay visible as one long form. */
(function () {
  'use strict';

  var root = document.querySelector('[data-exercise="thought-record"]');
  if (!root) { return; }

  var panels = Array.prototype.slice.call(root.querySelectorAll('[data-panel]'));
  var progress = root.querySelector('[data-progress]');
  var bar = root.querySelector('[data-bar]');
  var previous = root.querySelector('[data-prev]');
  var next = root.querySelector('[data-next]');
  var current = 0;

  function render(moveFocus) {
    panels.forEach(function (panel, index) { panel.hidden = (index !== current); });
    progress.textContent = 'Step ' + (current + 1) + ' of ' + panels.length;
    if (bar) { bar.style.width = (((current + 1) / panels.length) * 100) + '%'; }
    previous.disabled = (current === 0);
    next.textContent = (current === panels.length - 1) ? 'Continue' : 'Next';
    if (moveFocus) {
      /* Put the cursor in the text box if there is one; otherwise read the prompt. */
      var field = panels[current].querySelector('textarea, input[type="text"]');
      var target = field || panels[current].querySelector('[data-prompt]');
      if (target) {
        if (!field) { target.setAttribute('tabindex', '-1'); }
        target.focus();
      }
    }
  }

  next.addEventListener('click', function () {
    if (current < panels.length - 1) {
      current += 1;
      render(true);
    } else {
      window.ExerciseFlow.show('after');
    }
  });

  previous.addEventListener('click', function () {
    if (current > 0) {
      current -= 1;
      render(true);
    }
  });

  render(false);
})();
