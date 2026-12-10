/* One-step-at-a-time view for exercises whose steps come from the exercise library
   (5-4-3-2-1 grounding, three good things, sleep wind-down).
   Any exercise root marked with data-stepper gets it. Without JavaScript all steps stay
   visible as a plain numbered list. */
(function () {
  'use strict';

  var root = document.querySelector('[data-stepper]');
  if (!root) { return; }

  var steps = Array.prototype.slice.call(root.querySelectorAll('[data-step]'));
  var progress = root.querySelector('[data-progress]');
  var bar = root.querySelector('[data-bar]');
  var previous = root.querySelector('[data-prev]');
  var next = root.querySelector('[data-next]');
  var early = root.querySelector('[data-early]');                 /* "Stop here" / "I have finished" */
  var finishedField = root.querySelector('input[name="finished"]'); /* only grounding saves this */
  var current = 0;

  if (!steps.length || !next || !previous) { return; }

  function render(moveFocus) {
    var last = (current === steps.length - 1);
    steps.forEach(function (step, index) { step.hidden = (index !== current); });
    if (progress) { progress.textContent = 'Step ' + (current + 1) + ' of ' + steps.length; }
    if (bar) { bar.style.width = (((current + 1) / steps.length) * 100) + '%'; }
    previous.disabled = (current === 0);
    next.textContent = last ? (next.getAttribute('data-last-label') || 'Finish') : 'Next';
    if (early) { early.hidden = last; }   /* on the last step the main button already finishes */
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
      if (finishedField) { finishedField.value = '1'; }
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
