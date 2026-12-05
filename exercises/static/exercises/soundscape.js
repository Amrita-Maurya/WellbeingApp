/* Soundscape: optional background sounds inside an exercise page.

   Rules this file follows (and its tests check):
   - Off by default. Nothing is requested or played until the person presses Play.
   - Only one sound at a time. Changing sound fades the old one out first.
   - Short fades in and out, volume starts low, and nothing is stored anywhere.
   - The sound stops when the exercise ends, the person leaves the page, the tab is hidden,
     the form is submitted, or the "Need help now?" link is used. It never restarts by itself.
   - If a recording fails to load, the panel says so and the exercise carries on unaffected.

   One module serves every page that has a [data-soundscape] panel. It is plain JavaScript
   and can be loaded by Node for testing (see exercises/tests/js). */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  } else {
    root.WellbeingSoundscape = api;
    if (root.document) { api.autoInit(root.document, root); }
  }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var FADE_IN_MS = 1500;
  var FADE_OUT_MS = 800;       /* when switching sounds or pausing */
  var STOP_FADE_MS = 300;      /* the Stop button: quick, but not abrupt */
  var VOLUME_RAMP_MS = 150;
  var DEFAULT_VOLUME = 50;     /* slider position (0-100), a quiet level */

  /* Slider position -> gain. Squared, so the lower half of the slider is gentle. */
  function volumeToGain(position) {
    var x = Math.max(0, Math.min(100, Number(position) || 0)) / 100;
    return x * x;
  }

  function create(panel, env) {
    env = env || {};
    var win = env.window || (typeof window !== 'undefined' ? window : {});
    var doc = env.document || win.document;
    var AudioContextClass = ('AudioContext' in env) ? env.AudioContext : (win.AudioContext || win.webkitAudioContext);
    var makeAudio = env.createAudio || function () { return new win.Audio(); };
    var later = env.setTimeout || function (fn, ms) { return win.setTimeout(fn, ms); };
    var cancelLater = env.clearTimeout || function (id) { win.clearTimeout(id); };

    var choices = Array.prototype.slice.call(panel.querySelectorAll('[data-sound]'));
    var playButton = panel.querySelector('[data-sx-play]');
    var stopButton = panel.querySelector('[data-sx-stop]');
    var volumeInput = panel.querySelector('[data-sx-volume]');
    var volumeLabel = panel.querySelector('[data-sx-volume-label]');
    var statusLine = panel.querySelector('[data-sx-status]');

    var selected = null;   /* the chosen card */
    var current = null;    /* the card whose recording is loaded in the player, if any */
    var player = null;     /* { audio, source, gain }: created once, on the first Play press */
    var fadeTimer = null;
    var state = 'idle';    /* idle | loading | playing | paused | error */
    var message = '';
    var context = null;
    var transition = 0;    /* bumped whenever a pending delayed step must be cancelled */
    var volume = DEFAULT_VOLUME;

    /* ---------- small helpers ---------- */

    function labelOf(choice) { return choice.getAttribute('data-label') || choice.getAttribute('data-sound'); }
    function targetGain() { return volumeToGain(volume); }

    function ensureContext() {
      if (!AudioContextClass) { return null; }
      if (!context) {
        try { context = new AudioContextClass(); } catch (error) { context = null; return null; }
      }
      try {
        if (context.state === 'suspended' && context.resume) {
          var resumed = context.resume();
          if (resumed && resumed.catch) { resumed.catch(function () {}); }
        }
      } catch (error) { /* playback can still work through the element's own volume */ }
      return context;
    }

    /* One audio element for the whole panel. It is created inside the first Play click, so
       browsers that only allow sound after a tap (iPhones) also allow every later change. */
    function ensurePlayer() {
      if (player) { ensureContext(); return player; }
      var audio = makeAudio();
      audio.loop = true;
      audio.preload = 'auto';
      var made = { audio: audio, source: null, gain: null };
      var ctx = ensureContext();
      if (ctx && ctx.createMediaElementSource && ctx.createGain) {
        made.source = ctx.createMediaElementSource(audio);
        made.gain = ctx.createGain();
        made.gain.gain.value = 0;
        made.source.connect(made.gain);
        made.gain.connect(ctx.destination);
      } else {
        audio.volume = 0;
      }
      audio.addEventListener('error', function () {
        if (current) { fail(current); }   /* an error while nothing is loaded is just the reset */
      });
      player = made;
      return player;
    }

    function setGain(value, ms) {
      if (!player) { return; }
      if (fadeTimer) { cancelLater(fadeTimer); fadeTimer = null; }
      try {
        if (player.gain && context) {
          var param = player.gain.gain;
          var now = context.currentTime;
          param.cancelScheduledValues(now);
          param.setValueAtTime(param.value, now);
          param.linearRampToValueAtTime(value, now + ms / 1000);
        } else {
          /* No Web Audio: step the element's own volume instead. */
          var from = typeof player.audio.volume === 'number' ? player.audio.volume : 0;
          var steps = Math.max(1, Math.round(ms / 50));
          var index = 0;
          var step = function () {
            index += 1;
            player.audio.volume = Math.max(0, Math.min(1, from + (value - from) * (index / steps)));
            fadeTimer = index < steps ? later(step, 50) : null;
          };
          step();
        }
      } catch (error) {
        try { player.audio.volume = value; } catch (ignored) { /* nothing more to do */ }
      }
    }

    function silenceNow() {
      if (!player) { return; }
      if (fadeTimer) { cancelLater(fadeTimer); fadeTimer = null; }
      try {
        if (player.gain && context) {
          player.gain.gain.cancelScheduledValues(context.currentTime);
          player.gain.gain.value = 0;
        } else {
          player.audio.volume = 0;
        }
      } catch (error) { /* the pause below still ends the sound */ }
    }

    /* Unload the recording and stop the element. Always safe to call, even twice. */
    function release() {
      current = null;
      if (!player) { return; }
      silenceNow();
      try { player.audio.pause(); } catch (error) { /* ignore */ }
      try { player.audio.removeAttribute('src'); } catch (error) { /* ignore */ }
      try { if (player.audio.load) { player.audio.load(); } } catch (error) { /* ignore */ }
    }

    /* ---------- the panel's display ---------- */

    function render() {
      choices.forEach(function (choice) {
        var isSelected = (choice === selected);
        var isPlaying = isSelected && state === 'playing';
        choice.setAttribute('aria-pressed', isSelected ? 'true' : 'false');
        choice.classList.toggle('is-selected', isSelected);
        choice.classList.toggle('is-playing', isPlaying);
        var note = choice.querySelector ? choice.querySelector('[data-sx-note]') : null;
        if (note && !choice.hasAttribute('data-failed') && !choice.disabled) {
          note.textContent = isPlaying ? 'Playing' : (isSelected && state === 'paused' ? 'Paused' : '');
        }
      });

      var playing = (state === 'playing' || state === 'loading');
      playButton.textContent = playing ? 'Pause' : 'Play';
      playButton.setAttribute('aria-label', playing ? 'Pause sound' : (selected ? 'Play ' + labelOf(selected) : 'Play sound'));
      playButton.disabled = !selected;
      stopButton.disabled = !(current || playing || state === 'paused');

      var text;
      if (state === 'playing') { text = 'Now playing: ' + labelOf(selected) + '.'; }
      else if (state === 'loading') { text = 'Loading ' + labelOf(selected) + '\u2026'; }
      else if (state === 'paused') { text = (message || 'Paused: ' + labelOf(selected) + '.'); }
      else if (state === 'error') { text = message; }
      else if (selected) { text = 'Selected: ' + labelOf(selected) + '. Press Play when you are ready.'; }
      else { text = 'Sound is off. Choose a sound, then press Play.'; }
      statusLine.textContent = text;
      panel.setAttribute('data-state', state);
    }

    function setState(next, text) {
      state = next;
      message = text || '';
      render();
    }

    /* ---------- playing ---------- */

    function fail(choice) {
      transition += 1;
      release();
      if (choice) {
        choice.setAttribute('data-failed', 'true');
        choice.disabled = true;
        var note = choice.querySelector ? choice.querySelector('[data-sx-note]') : null;
        if (note) { note.textContent = 'Unavailable'; }
      }
      if (selected === choice) { selected = null; }
      setState('error', 'This sound could not be played. Your exercise is not affected. You can try another sound or carry on without one.');
    }

    /* Begin playing a recording from silence, fading in once it is actually running. */
    function startPlayback(choice, resuming) {
      var mine = ++transition;
      setState('loading');
      var started;
      try {
        var loaded = ensurePlayer();
        if (!resuming) {
          silenceNow();
          loaded.audio.src = choice.getAttribute('data-src');
          current = choice;
        } else {
          ensureContext();
        }
        started = loaded.audio.play();
      } catch (error) { fail(choice); return; }
      var onStarted = function () {
        if (transition !== mine || current !== choice) { return; }   /* stopped or replaced meanwhile */
        setGain(targetGain(), FADE_IN_MS);
        setState('playing');
      };
      var onRefused = function () { if (transition === mine && current === choice) { fail(choice); } };
      if (started && typeof started.then === 'function') { started.then(onStarted, onRefused); }
      else { onStarted(); }
    }

    function play() {
      if (!selected) { return; }
      if (!selected.getAttribute('data-src')) { fail(selected); return; }
      startPlayback(selected, current === selected);
    }

    function pause(text) {
      if (state !== 'playing' && state !== 'loading') { return; }
      var mine = ++transition;
      setState('paused', text);
      setGain(0, FADE_OUT_MS);
      later(function () {
        /* Pause the element once the fade is over, unless playing has resumed meanwhile. */
        if (transition === mine && state === 'paused' && player) {
          try { player.audio.pause(); } catch (error) { /* ignore */ }
        }
      }, FADE_OUT_MS + 60);
    }

    /* Stop: quick fade, then unload, and return to "off". Always works. */
    function stop() {
      var mine = ++transition;
      var wasLoaded = !!current;
      current = null;               /* controls reset at once; the fade finishes on its own */
      setState('idle');
      if (!wasLoaded) { return; }
      try { setGain(0, STOP_FADE_MS); } catch (error) { /* the timeout below still ends it */ }
      later(function () {
        if (transition === mine) { release(); }   /* skip if the person pressed Play again meanwhile */
      }, STOP_FADE_MS + 60);
    }

    /* Immediate stop with no fade: leaving the page, submitting, using the crisis link. */
    function hardStop() {
      ++transition;
      var hadSound = !!current || state !== 'idle';
      release();
      if (hadSound) { setState('idle'); }
    }

    function select(choice) {
      if (!choice || choice.disabled || choice === selected) { return; }
      var previous = current;
      selected = choice;
      if (previous && (state === 'playing' || state === 'loading')) {
        /* Switch while playing: fade the old sound out, then start the new one. */
        var mine = ++transition;
        current = null;
        setState('loading');
        try { setGain(0, FADE_OUT_MS); } catch (error) { /* the timeout below still ends it */ }
        later(function () {
          if (transition !== mine || selected !== choice) { return; }
          release();
          startPlayback(choice, false);
        }, FADE_OUT_MS + 60);
        return;
      }
      if (previous) { release(); }   /* a paused sound that is no longer wanted */
      setState('idle');
    }

    function setVolume(position) {
      volume = Math.max(0, Math.min(100, Number(position) || 0));
      if (volumeInput) { volumeInput.setAttribute('aria-valuetext', volume + ' percent'); }
      if (volumeLabel) { volumeLabel.textContent = volume + '%'; }
      if (current && state === 'playing') { setGain(targetGain(), VOLUME_RAMP_MS); }
    }

    /* ---------- wiring ---------- */

    choices.forEach(function (choice) {
      choice.addEventListener('click', function () { select(choice); });
    });
    playButton.addEventListener('click', function () {
      if (state === 'playing' || state === 'loading') { pause(); } else { play(); }
    });
    stopButton.addEventListener('click', function () { stop(); });
    if (volumeInput) {
      volumeInput.addEventListener('input', function () { setVolume(volumeInput.value); });
      volumeInput.addEventListener('change', function () { setVolume(volumeInput.value); });
    }

    /* The exercise moved on or ended: stop. (Events come from exercise-flow.js and breathing.js.) */
    doc.addEventListener('exercise:stage', function (event) {
      var stage = event && event.detail && event.detail.stage;
      if (stage !== 'exercise') { stop(); }
    });
    doc.addEventListener('exercise:ended', function () { stop(); });

    /* Leaving or submitting. */
    if (win.addEventListener) {
      win.addEventListener('pagehide', function () { hardStop(); });
      win.addEventListener('pageshow', function (event) { if (event && event.persisted) { hardStop(); } });
    }
    doc.addEventListener('visibilitychange', function () {
      if (doc.hidden && (state === 'playing' || state === 'loading')) {
        pause('Paused while you were away. Press Play to continue.');
      }
    });
    doc.addEventListener('submit', function () { hardStop(); }, true);
    /* The crisis link always takes priority: silence at once, before the page changes. */
    doc.addEventListener('click', function (event) {
      var target = event && event.target;
      var link = target && target.closest ? target.closest('a[href]') : null;
      if (link && /\/crisis\//.test(link.getAttribute('href') || '')) { hardStop(); }
    }, true);

    setVolume(volumeInput ? volumeInput.value : DEFAULT_VOLUME);
    render();

    var controller = {
      select: function (id) {
        var match = choices.filter(function (c) { return c.getAttribute('data-sound') === id; })[0];
        select(match);
      },
      play: play,
      pause: function () { pause(); },
      stop: stop,
      hardStop: hardStop,
      setVolume: setVolume,
      state: function () {
        return {
          state: state,
          selected: selected ? selected.getAttribute('data-sound') : null,
          playing: current && state === 'playing' ? current.getAttribute('data-sound') : null,
          volume: volume,
          gain: targetGain(),
          hasAudio: !!current
        };
      }
    };
    panel.soundscape = controller;
    return controller;
  }

  function autoInit(doc, win) {
    var panels = doc.querySelectorAll('[data-soundscape]');
    Array.prototype.forEach.call(panels, function (panel) {
      if (!panel.soundscape) { create(panel, { window: win, document: doc }); }
    });
  }

  return {
    create: create,
    autoInit: autoInit,
    volumeToGain: volumeToGain,
    constants: {
      FADE_IN_MS: FADE_IN_MS, FADE_OUT_MS: FADE_OUT_MS, STOP_FADE_MS: STOP_FADE_MS,
      VOLUME_RAMP_MS: VOLUME_RAMP_MS, DEFAULT_VOLUME: DEFAULT_VOLUME
    }
  };
});
