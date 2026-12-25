'use strict';
/* Keys of the sketch screen. Matched by the physical key (event.code), so they work in the Russian layout too.
   A combination is written "Ctrl+Alt+Shift+Code". `hold` keys act while pressed, whatever else is pressed. */
(() => {
const Sketch = globalThis.Sketch = globalThis.Sketch || {};

const ACTIONS = [
  { id: 'line', group: 'tools', keys: ['KeyB', 'KeyL'] },
  { id: 'points', group: 'tools', keys: ['KeyP'] },
  { id: 'pull', group: 'tools', keys: ['KeyG'] },
  { id: 'pickLine', group: 'tools', keys: [1, 2, 3, 4, 5, 6, 7, 8, 9].map(n => 'Digit' + n), show: '1 ... 9' },
  { id: 'rub', group: 'tools', keys: ['KeyS'] },
  { id: 'eraser', group: 'tools', keys: ['KeyE'] },
  { id: 'close', group: 'tools', keys: ['KeyC'] },
  { id: 'remove', group: 'tools', keys: ['Delete', 'Backspace'] },
  { id: 'brush', group: 'tools', keys: ['KeyN'] },
  { id: 'picker', group: 'tools', keys: ['KeyI'] },
  { id: 'holdPicker', group: 'tools', hold: true, keys: ['AltLeft'] },
  { id: 'smaller', group: 'tools', repeat: true, keys: ['BracketLeft'] },
  { id: 'bigger', group: 'tools', repeat: true, keys: ['BracketRight'] },
  { id: 'fainter', group: 'tools', repeat: true, keys: ['Shift+BracketLeft'] },
  { id: 'stronger', group: 'tools', repeat: true, keys: ['Shift+BracketRight'] },
  { id: 'swap', group: 'tools', keys: ['KeyX'] },
  { id: 'defaults', group: 'tools', keys: ['KeyD'] },
  { id: 'undo', group: 'work', repeat: true, keys: ['Ctrl+KeyZ'] },
  { id: 'redo', group: 'work', repeat: true, keys: ['Ctrl+Shift+KeyZ', 'Ctrl+KeyY'] },
  { id: 'save', group: 'work', keys: ['Ctrl+KeyS'] },
  { id: 'holdPan', group: 'canvas', hold: true, keys: ['Space'] },
  { id: 'holdZoom', group: 'canvas', hold: true, keys: ['KeyZ'] },
  { id: 'holdRotate', group: 'canvas', hold: true, keys: ['KeyR'] },
  { id: 'upright', group: 'canvas', keys: ['Shift+KeyR'] },
  { id: 'zoomIn', group: 'canvas', repeat: true, keys: ['Ctrl+Equal', 'Ctrl+Shift+Equal'] },
  { id: 'zoomOut', group: 'canvas', repeat: true, keys: ['Ctrl+Minus'] },
  { id: 'fit', group: 'canvas', keys: ['Digit0', 'Ctrl+Digit0'] },
  { id: 'full', group: 'canvas', keys: ['Shift+Digit1'] },
  { id: 'flip', group: 'canvas', keys: ['KeyH'] },
  { id: 'panels', group: 'screen', keys: ['Tab'] },
  { id: 'view1', group: 'screen', keys: ['Alt+Digit1'] },
  { id: 'view2', group: 'screen', keys: ['Alt+Digit2'] },
  { id: 'view3', group: 'screen', keys: ['Alt+Digit3'] },
  { id: 'view4', group: 'screen', keys: ['Alt+Digit4'] },
  { id: 'buttons', group: 'screen', keys: ['F6'] },
  { id: 'help', group: 'screen', keys: ['F1'] },
];

const NUMPAD = { NumpadAdd: 'Equal', NumpadSubtract: 'Minus' };
const OLD = { 9: 'Tab', 18: 'AltLeft', 27: 'Escape', 32: 'Space', 46: 'Delete', 112: 'F1', 117: 'F6',
  187: 'Equal', 189: 'Minus', 219: 'BracketLeft', 221: 'BracketRight' };

/* The physical key. Some tablet drivers send keys without a code: then the old key number tells. */
function code(e) {
  if (e.code) return NUMPAD[e.code] ?? e.code.replace(/^Numpad(\d)$/, 'Digit$1');
  const n = e.keyCode;
  if (n >= 65 && n <= 90) return 'Key' + String.fromCharCode(n);
  if (n >= 48 && n <= 57) return 'Digit' + (n - 48);
  return OLD[n] ?? '';
}

function combination(e) {
  return (e.ctrlKey || e.metaKey ? 'Ctrl+' : '') + (e.altKey ? 'Alt+' : '') + (e.shiftKey ? 'Shift+' : '') + code(e);
}

/* The action of a key press, or null. An exact combination wins over a held key (Shift+R over R). */
function find(e, actions = ACTIONS) {
  const all = combination(e), one = code(e);
  return actions.find(a => !a.hold && a.keys.includes(all)) ??
    (e.key === '?' && !e.ctrlKey ? actions.find(a => a.id === 'help') : null) ??
    (e.ctrlKey || e.metaKey ? null : actions.find(a => a.hold && a.keys.includes(one))) ?? null;
}

const NAMES = { BracketLeft: '[', BracketRight: ']', Equal: '+', Minus: '-', AltLeft: 'Alt' };
/* "Ctrl+Shift+KeyZ" -> "Ctrl+Shift+Z"; names = { Space: 'Пробел' }. */
const label = (keys, names = {}) => keys.split('+')
  .map(k => names[k] ?? NAMES[k] ?? k.replace(/^(Key|Digit)/, '')).join('+');

Sketch.Keys = { ACTIONS, code, combination, find, label };
})();
