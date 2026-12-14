/* Shared onboarding policy for the dashboard and standalone maps. */
(function (root) {
  'use strict';
  function createOnboarding(storage, {key = 'oculon.guide.v1', count = 4} = {}) {
    let state = {open: false, index: 0, count};
    return Object.freeze({getState: () => Object.freeze({...state}), shouldOpen: () => !storage.get(key),
      open() { state = {open: true, index: 0, count}; return this.getState(); },
      back() { state = {...state, index: Math.max(0, state.index - 1)}; return this.getState(); },
      next() { if (state.index === count - 1) return this.close(true); state = {...state, index: state.index + 1}; return this.getState(); },
      close(completed = false) { storage.set(key, completed ? 'complete' : 'dismissed'); state = {...state, open: false, completed}; return this.getState(); }});
  }
  (root.Oculon ||= {}).onboarding = Object.freeze({createOnboarding});
  if (typeof module !== 'undefined' && module.exports) module.exports = {createOnboarding};
})(globalThis);
