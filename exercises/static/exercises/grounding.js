/* 5-4-3-2-1 grounding: shows the steps from the exercise library one at a time. */
(function () {
  'use strict';

  var root = document.querySelector('[data-exercise="grounding"]');
  if (!root) { return; }

  var steps = Array.prototype.slice.call(root.querySelectorAll('[data-step]'));
  var progress = root.querySelector('[data-progress]');
  var bar = root.querySelector('[data-bar]');
  var previous = root.querySelector('[data-prev]');
  var next = root.querySelector('[data-next]');
  var finishedField = root.querySelector('input[name="finished"]');
  var current = 0;

  function render(moveFocus) {
    steps.forEach(function (step, index) { step.hidden = (index !== current); });
    progress.textContent = 'Step ' + (current + 1) + ' of ' + steps.length;
    if (bar) { bar.style.width = (((current + 1) / steps.length) * 100) + '%'; }
    previous.disabled = (current === 0);
    next.textContent = (current === steps.length - 1) ? 'Finish' : 'Next';
    if (moveFocus) {
      steps[current].setAttribute('tabindex', '-1');
      steps[current].focus();   /* reads the new step aloud for screen reader users */
    }
  }

  next.addEventListener('click', function () {
    if (current < steps.length - 1) {
      current += 1;
      render(true);
    } else {
      finishedField.value = '1';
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
