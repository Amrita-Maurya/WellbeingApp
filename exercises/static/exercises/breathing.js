/* Paced breathing guide. Timing comes from the server (exercises/breathing.py),
   passed as JSON in the page, so there are no timing numbers in this file. */
(function () {
  'use strict';

  var root = document.querySelector('[data-exercise="paced-breathing"]');
  var planElement = document.getElementById('breathing-plan');
  if (!root || !planElement) { return; }

  var plan = JSON.parse(planElement.textContent);
  var REST_SCALE = 0.6;

  var circle = root.querySelector('[data-circle]');
  var cue = root.querySelector('[data-cue]');
  var count = root.querySelector('[data-count]');
  var remaining = root.querySelector('[data-remaining]');
  var toggle = root.querySelector('[data-toggle]');
  var continueButton = root.querySelector('[data-continue]');
  var reduceBox = root.querySelector('[data-reduce-motion]');
  var stopMessage = root.querySelector('[data-stop-message]');
  var doneMessage = root.querySelector('[data-done-message]');
  var stoppedField = root.querySelector('input[name="stopped_early"]');
  var minuteRadios = root.querySelectorAll('input[name="minutes"]');

  var timer = null;
  var startedAt = 0;
  var totalSeconds = 0;
  var lastStepId = '';

  /* Where are we in the session? Returns the current step and seconds left in it. */
  function stepAt(elapsed) {
    var cycleIndex = Math.floor(elapsed / plan.cycle_seconds);
    var position = elapsed - cycleIndex * plan.cycle_seconds;
    var end = 0;
    for (var i = 0; i < plan.phases.length; i++) {
      end += plan.phases[i].seconds;
      if (position < end) {
        return { id: cycleIndex + ':' + i, phase: plan.phases[i], secondsLeft: Math.ceil(end - position) };
      }
    }
    var last = plan.phases.length - 1;
    return { id: cycleIndex + ':' + last, phase: plan.phases[last], secondsLeft: 1 };
  }

  function formatTime(seconds) {
    var minutes = Math.floor(seconds / 60);
    var rest = seconds % 60;
    return minutes + ':' + (rest < 10 ? '0' : '') + rest;
  }

  function selectedCycles() {
    var checked = root.querySelector('input[name="minutes"]:checked');
    var key = checked ? checked.value : String(plan.default_minutes);
    return plan.cycles[key] || plan.cycles[String(plan.default_minutes)];
  }

  function setReduceMotion(on) {
    root.classList.toggle('ex-reduce-motion', on);
  }

  function moveCircle(phase) {
    if (root.classList.contains('ex-reduce-motion')) { return; }
    circle.style.transitionDuration = phase.seconds + 's';
    if (phase.id === 'inhale') {
      circle.style.transform = 'scale(1)';
    } else if (phase.id === 'exhale') {
      circle.style.transform = 'scale(' + REST_SCALE + ')';
    }
  }

  function restCircle() {
    circle.style.transitionDuration = '1.5s';
    circle.style.transform = 'scale(' + REST_SCALE + ')';
  }

  function setRadiosDisabled(disabled) {
    Array.prototype.forEach.call(minuteRadios, function (radio) { radio.disabled = disabled; });
  }

  function tick() {
    var elapsed = (Date.now() - startedAt) / 1000;
    if (elapsed >= totalSeconds) {
      end(false);
      return;
    }
    var now = stepAt(elapsed);
    if (now.id !== lastStepId) {
      lastStepId = now.id;
      cue.textContent = now.phase.label;   /* announced to screen readers on each change of step */
      moveCircle(now.phase);
    }
    count.textContent = String(now.secondsLeft);
    remaining.textContent = formatTime(Math.ceil(totalSeconds - elapsed)) + ' left';
  }

  function start() {
    stoppedField.value = '0';
    stopMessage.hidden = true;
    doneMessage.hidden = true;
    continueButton.hidden = true;
    setRadiosDisabled(true);
    totalSeconds = selectedCycles() * plan.cycle_seconds;
    startedAt = Date.now();
    lastStepId = '';
    toggle.textContent = 'Stop';
    tick();
    timer = window.setInterval(tick, 200);
  }

  /* Finish the guide. stoppedEarly is true when the person pressed Stop. */
  function end(stoppedEarly) {
    window.clearInterval(timer);
    timer = null;
    restCircle();
    count.textContent = '';
    remaining.textContent = '';
    setRadiosDisabled(false);
    toggle.textContent = 'Start again';
    continueButton.hidden = false;
    if (stoppedEarly) {
      stoppedField.value = '1';
      cue.textContent = 'Stopped. That is completely okay.';
      stopMessage.hidden = false;
    } else {
      cue.textContent = 'All done.';
      doneMessage.hidden = false;
    }
    /* Tell any listener (for example the Soundscape) that the guide has finished or was stopped. */
    if (typeof CustomEvent === 'function') {
      document.dispatchEvent(new CustomEvent('exercise:ended', { detail: { stoppedEarly: stoppedEarly } }));
    }
  }

  toggle.addEventListener('click', function () {
    if (timer === null) { start(); } else { end(true); }
  });

  reduceBox.addEventListener('change', function () { setReduceMotion(reduceBox.checked); });

  /* Start in text-only mode if the device asks for reduced motion. */
  if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    reduceBox.checked = true;
  }
  setReduceMotion(reduceBox.checked);
})();
