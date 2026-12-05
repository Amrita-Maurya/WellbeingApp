// Unit tests for exercises/static/exercises/soundscape.js.
// Run:  node --test exercises/tests/js/soundscape.test.mjs
// They use a fake audio element, a fake Web Audio context and fake timers, so they check the
// module's logic (not a real browser's sound output).
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
const Soundscape = require(path.join(here, '../../static/exercises/soundscape.js'));
const { FADE_IN_MS, FADE_OUT_MS, STOP_FADE_MS } = Soundscape.constants;

// ---------- a very small fake DOM ----------
class FakeElement {
  constructor(tag, attrs = {}) {
    this.tagName = tag; this.attrs = { ...attrs }; this.children = []; this.listeners = {};
    this.classes = new Set(); this.textContent = ''; this.disabled = 'disabled' in attrs; this.value = attrs.value;
    this.classList = {
      toggle: (name, on) => (on ? this.classes.add(name) : this.classes.delete(name)),
      contains: (name) => this.classes.has(name),
    };
  }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  hasAttribute(k) { return k in this.attrs; }
  removeAttribute(k) { delete this.attrs[k]; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  emit(type, event = {}) { (this.listeners[type] || []).forEach((fn) => fn({ target: this, ...event })); }
  click() { if (!this.disabled) this.emit('click'); }
  matches(sel) { const m = /^\[([\w-]+)\]$/.exec(sel); return m ? m[1] in this.attrs : false; }
  querySelectorAll(sel) { return this.children.filter((c) => c.matches(sel)).concat(...this.children.map((c) => c.querySelectorAll(sel))); }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  closest(sel) { return sel === 'a[href]' && this.tagName === 'a' && 'href' in this.attrs ? this : null; }
}

class FakeAudio {
  constructor() { this.paused = true; this.src = ''; this.loop = false; this.listeners = {}; this.playCalls = 0; this.refusePlay = false; this.volume = 1; this.removed = false; }
  play() { this.playCalls += 1; if (this.refusePlay) return Promise.reject(new Error('blocked')); this.paused = false; return Promise.resolve(); }
  pause() { this.paused = true; }
  load() {}
  removeAttribute(name) { if (name === 'src') { this.src = ''; this.removed = true; } }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  emit(type) { (this.listeners[type] || []).forEach((fn) => fn({})); }
}

class FakeParam {
  constructor() { this.value = 0; this.ramps = []; this.throwOnRamp = false; }
  cancelScheduledValues() {}
  setValueAtTime() {}
  linearRampToValueAtTime(v, t) { if (this.throwOnRamp) throw new Error('ramp failed'); this.ramps.push({ value: v, time: t }); this.lastRamp = v; }
}
class FakeContext {
  constructor() { this.currentTime = 0; this.state = 'suspended'; this.destination = {}; this.gains = []; this.sources = 0; }
  resume() { this.state = 'running'; return Promise.resolve(); }
  createGain() { const g = { gain: new FakeParam(), connect() {}, disconnect() {} }; this.gains.push(g); return g; }
  createMediaElementSource() { this.sources += 1; return { connect() {}, disconnect() {} }; }
}

function setup({ failingSounds = [], refusePlay = false, noWebAudio = false } = {}) {
  const panel = new FakeElement('section');
  const sounds = [['rain', 'Gentle Rain'], ['ocean', 'Ocean Waves'], ['birds', 'Forest Birds']].map(([id, label]) => {
    const el = new FakeElement('button', { 'data-sound': id, 'data-label': label, 'data-src': failingSounds.includes(id) ? '' : `/static/exercises/sounds/${id}.mp3` });
    el.children.push(Object.assign(new FakeElement('span', { 'data-sx-note': '' }), {}));
    panel.children.push(el);
    return el;
  });
  const playButton = new FakeElement('button', { 'data-sx-play': '', disabled: '' });
  const stopButton = new FakeElement('button', { 'data-sx-stop': '', disabled: '' });
  const volume = new FakeElement('input', { 'data-sx-volume': '', value: '50' });
  const volumeLabel = new FakeElement('output', { 'data-sx-volume-label': '' });
  const status = new FakeElement('p', { 'data-sx-status': '' });
  panel.children.push(playButton, stopButton, volume, volumeLabel, status);

  const document = new FakeElement('document'); document.hidden = false;
  const window = new FakeElement('window'); window.document = document;
  const timers = []; let now = 0;
  const audios = []; const contexts = [];
  const env = {
    window, document,
    AudioContext: noWebAudio ? undefined : class extends FakeContext { constructor() { super(); contexts.push(this); } },
    createAudio: () => { const a = new FakeAudio(); a.refusePlay = refusePlay; audios.push(a); return a; },
    setTimeout: (fn, ms) => { timers.push({ fn, at: now + ms }); return timers.length; },
    clearTimeout: (id) => { if (timers[id - 1]) timers[id - 1].fn = null; },
  };
  // Move the fake clock forward in small steps, so chained timers (like a stepped fade) fire in order.
  const advance = (ms) => {
    for (let elapsed = 0; elapsed < ms; elapsed += 10) {
      now += 10;
      timers.filter((t) => t.fn && t.at <= now).forEach((t) => { const f = t.fn; t.fn = null; f(); });
    }
  };
  const controller = Soundscape.create(panel, env);
  const settle = () => new Promise((resolve) => setImmediate(resolve));
  const [rain, ocean, birds] = sounds;
  return { controller, panel, rain, ocean, birds, playButton, stopButton, volume, status, document, window, audios, contexts, advance, settle, timers };
}

test('nothing is created, requested or played when the page loads', () => {
  const t = setup();
  assert.equal(t.audios.length, 0);
  assert.equal(t.contexts.length, 0);
  assert.equal(t.controller.state().state, 'idle');
  assert.equal(t.playButton.disabled, true);
  assert.match(t.status.textContent, /off/i);
});

test('choosing a sound does not start it', async () => {
  const t = setup();
  t.rain.click();
  await t.settle();
  assert.equal(t.audios.length, 0);
  assert.equal(t.controller.state().selected, 'rain');
  assert.equal(t.controller.state().state, 'idle');
  assert.equal(t.playButton.disabled, false);
  assert.equal(t.rain.getAttribute('aria-pressed'), 'true');
});

test('sound starts only after Play, quietly, with a fade-in', async () => {
  const t = setup();
  t.rain.click();
  t.playButton.click();
  await t.settle();
  assert.equal(t.audios.length, 1);
  assert.equal(t.audios[0].playCalls, 1);
  assert.equal(t.audios[0].src, '/static/exercises/sounds/rain.mp3');
  assert.equal(t.audios[0].loop, true);
  assert.equal(t.controller.state().state, 'playing');
  const gain = t.contexts[0].gains[0].gain;
  assert.equal(gain.lastRamp, Soundscape.volumeToGain(50));
  assert.ok(gain.lastRamp <= 0.25, 'starts at a low level');
  assert.ok(gain.ramps[0].time >= FADE_IN_MS / 1000 - 0.001, 'fade-in is not instant');
  assert.match(t.status.textContent, /Now playing: Gentle Rain/);
  assert.equal(t.playButton.textContent, 'Pause');
});

test('pause and resume', async () => {
  const t = setup();
  t.rain.click(); t.playButton.click(); await t.settle();
  t.playButton.click();                       // Pause
  assert.equal(t.controller.state().state, 'paused');
  assert.equal(t.contexts[0].gains[0].gain.lastRamp, 0);
  t.advance(FADE_OUT_MS + 100);
  assert.equal(t.audios[0].paused, true);
  t.playButton.click();                       // Resume
  await t.settle();
  assert.equal(t.controller.state().state, 'playing');
  assert.equal(t.audios[0].playCalls, 2);
  assert.equal(t.audios.length, 1, 'the same player is reused');
  assert.equal(t.contexts[0].gains[0].gain.lastRamp, Soundscape.volumeToGain(50));
});

test('Stop ends the sound and resets the controls', async () => {
  const t = setup();
  t.rain.click(); t.playButton.click(); await t.settle();
  t.stopButton.click();
  assert.equal(t.controller.state().state, 'idle');
  assert.equal(t.stopButton.disabled, true);
  assert.equal(t.contexts[0].gains[0].gain.lastRamp, 0);
  t.advance(STOP_FADE_MS + 100);
  assert.equal(t.audios[0].paused, true);
  assert.equal(t.audios[0].src, '');
  assert.equal(t.controller.state().hasAudio, false);
});

test('Stop still works if the fade cannot be scheduled', async () => {
  const t = setup();
  t.rain.click(); t.playButton.click(); await t.settle();
  t.contexts[0].gains[0].gain.throwOnRamp = true;
  t.stopButton.click();
  t.advance(STOP_FADE_MS + 100);
  assert.equal(t.audios[0].paused, true);
  assert.equal(t.controller.state().state, 'idle');
});

test('pressing Stop while a sound is still loading cancels it', async () => {
  const t = setup();
  t.rain.click(); t.playButton.click();       // play() promise not yet settled
  t.stopButton.click();
  await t.settle();
  assert.equal(t.controller.state().state, 'idle');
  assert.equal(t.controller.state().playing, null);
});

test('changing sound fades the old one out before the new one starts; only one plays', async () => {
  const t = setup();
  t.rain.click(); t.playButton.click(); await t.settle();
  t.ocean.click();
  assert.equal(t.contexts[0].gains[0].gain.lastRamp, 0, 'old sound is fading out');
  assert.equal(t.audios[0].src, '/static/exercises/sounds/rain.mp3', 'still the old recording during the fade');
  assert.equal(t.audios[0].playCalls, 1);
  t.advance(FADE_OUT_MS + 100);
  await t.settle();
  assert.equal(t.audios.length, 1, 'one audio element, never two sounds at once');
  assert.equal(t.audios[0].src, '/static/exercises/sounds/ocean.mp3');
  assert.equal(t.audios[0].playCalls, 2);
  assert.equal(t.controller.state().playing, 'ocean');
  assert.equal(t.rain.getAttribute('aria-pressed'), 'false');
  assert.equal(t.ocean.getAttribute('aria-pressed'), 'true');
});

test('choosing another sound while paused selects it without playing', async () => {
  const t = setup();
  t.rain.click(); t.playButton.click(); await t.settle();
  t.playButton.click(); t.advance(FADE_OUT_MS + 100);
  t.birds.click(); await t.settle();
  assert.equal(t.controller.state().state, 'idle');
  assert.equal(t.controller.state().selected, 'birds');
  assert.equal(t.audios[0].paused, true);
  assert.equal(t.audios[0].playCalls, 1);
});

test('volume changes apply, stay within range, and never start sound', async () => {
  const t = setup();
  t.volume.value = '30'; t.volume.emit('input');
  assert.equal(t.audios.length, 0, 'moving the slider alone creates no audio');
  t.rain.click(); t.playButton.click(); await t.settle();
  t.volume.value = '80'; t.volume.emit('input');
  assert.equal(t.contexts[0].gains[0].gain.lastRamp, Soundscape.volumeToGain(80));
  assert.equal(t.volume.getAttribute('aria-valuetext'), '80 percent');
  t.controller.setVolume(150);
  assert.equal(t.controller.state().volume, 100);
  t.controller.setVolume(-5);
  assert.equal(t.contexts[0].gains[0].gain.lastRamp, 0);
  assert.equal(Soundscape.volumeToGain(100), 1);
});

test('a recording that fails to load is reported and the card is disabled', async () => {
  const t = setup();
  t.rain.click(); t.playButton.click(); await t.settle();
  t.audios[0].emit('error');
  assert.equal(t.controller.state().state, 'error');
  assert.equal(t.rain.disabled, true);
  assert.match(t.status.textContent, /could not be played/i);
  assert.match(t.status.textContent, /exercise is not affected/i);
  assert.equal(t.playButton.disabled, true);
  t.ocean.click();                            // the person can still try another sound
  assert.equal(t.playButton.disabled, false);
});

test('a refused play() (for example blocked by the browser) is reported without throwing', async () => {
  const t = setup({ refusePlay: true });
  t.rain.click();
  t.playButton.click();
  await t.settle();
  assert.equal(t.controller.state().state, 'error');
  assert.equal(t.controller.state().hasAudio, false);
  assert.equal(t.rain.disabled, true);
  assert.match(t.status.textContent, /exercise is not affected/i);
});

test('a sound with no file shows as unavailable instead of failing', () => {
  const t = setup({ failingSounds: ['rain'] });
  t.rain.click(); t.playButton.click();
  assert.equal(t.audios.length, 0);
  assert.equal(t.controller.state().state, 'error');
  assert.equal(t.rain.disabled, true);
});

test('the sound stops when the exercise moves on or ends, but not while on the exercise stage', async () => {
  const t = setup();
  t.rain.click(); t.playButton.click(); await t.settle();
  t.document.emit('exercise:stage', { detail: { stage: 'exercise' } });
  assert.equal(t.controller.state().state, 'playing');
  t.document.emit('exercise:stage', { detail: { stage: 'after' } });
  assert.equal(t.controller.state().state, 'idle');

  t.controller.select('rain'); t.playButton.click(); await t.settle();
  assert.equal(t.controller.state().state, 'playing');
  t.document.emit('exercise:ended', { detail: { stoppedEarly: true } });
  assert.equal(t.controller.state().state, 'idle');
});

test('leaving the page, submitting the form, or using the crisis link silences it at once', async () => {
  for (const trigger of ['pagehide', 'submit', 'crisis']) {
    const t = setup();
    t.rain.click(); t.playButton.click(); await t.settle();
    if (trigger === 'pagehide') t.window.emit('pagehide');
    if (trigger === 'submit') t.document.emit('submit');
    if (trigger === 'crisis') t.document.emit('click', { target: new FakeElement('a', { href: '/crisis/' }) });
    assert.equal(t.audios[0].paused, true, trigger);
    assert.equal(t.controller.state().state, 'idle', trigger);
  }
  const t = setup();
  t.rain.click(); t.playButton.click(); await t.settle();
  t.document.emit('click', { target: new FakeElement('a', { href: '/exercises/' }) });
  assert.equal(t.controller.state().state, 'playing', 'other links do not stop it by themselves');
});

test('hiding the tab pauses the sound and returning never restarts it', async () => {
  const t = setup();
  t.rain.click(); t.playButton.click(); await t.settle();
  t.document.hidden = true; t.document.emit('visibilitychange');
  assert.equal(t.controller.state().state, 'paused');
  assert.match(t.status.textContent, /Paused while you were away/);
  t.advance(FADE_OUT_MS + 100);
  assert.equal(t.audios[0].paused, true);
  const callsBefore = t.audios[0].playCalls;
  t.document.hidden = false; t.document.emit('visibilitychange');
  await t.settle();
  assert.equal(t.audios[0].playCalls, callsBefore);
  assert.equal(t.controller.state().state, 'paused');
});

test('Stop followed quickly by Play is not cut off by the earlier stop', async () => {
  const t = setup();
  t.rain.click(); t.playButton.click(); await t.settle();
  t.stopButton.click();
  t.playButton.click();                       // before the stop fade has finished
  await t.settle();
  t.advance(STOP_FADE_MS + 200);
  assert.equal(t.controller.state().state, 'playing');
  assert.equal(t.audios[0].paused, false);
});

test('works without Web Audio by fading the element volume instead', async () => {
  const t = setup({ noWebAudio: true });
  t.rain.click(); t.playButton.click(); await t.settle();
  assert.equal(t.controller.state().state, 'playing');
  assert.equal(t.audios[0].volume < 0.25, true, 'starts quiet and rises gradually');
  t.advance(FADE_IN_MS + 200);
  assert.ok(Math.abs(t.audios[0].volume - Soundscape.volumeToGain(50)) < 1e-9);
  t.stopButton.click();
  t.advance(STOP_FADE_MS + 200);
  assert.equal(t.audios[0].volume, 0);
  assert.equal(t.audios[0].paused, true);
});
