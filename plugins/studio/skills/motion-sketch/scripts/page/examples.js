// Built-in start motions, so that a task opens in the middle of work and never on an empty scene.
import { part, toWorld } from './motion.js';

export const supportGrip = (weapon) => (weapon === 'long' ? part([-0.012, 0.002, -0.27], [0, 0, -50]) : part([-0.022, -0.022, 0.004], [0, -12, 0]));
export const magSeat = (weapon) => (weapon === 'long' ? part([0, -0.035, -0.11], [-10, 0, 0]) : part([0, -0.05, 0.012], [-12, 0, 0]));
export const palmSeat = (side) => part([side === 'L' ? 0.012 : -0.012, -0.015, -0.025]);

function eyeRest(weapon) {
  const long = weapon === 'long';
  const parts = {
    handR: part(long ? [0.13, -0.13, -0.38] : weapon === 'blade' ? [0.14, -0.1, -0.36] : [0.1, -0.11, -0.4], [0, 3, 0]),
    handL: part([-0.17, -0.14, -0.38], [10, -10, 0]),
    elbowR: part([0.55, -0.6, -0.05]),
    elbowL: part([-0.55, -0.6, -0.05]),
  };
  const att = { weapon: 'none', mag: 'none' };
  if (weapon !== 'none') {
    const two = weapon !== 'blade';
    parts.weapon = { ...parts.handR };
    att.weapon = two ? 'RL' : 'R';
    if (two) {
      parts.handL = toWorld(parts.weapon, supportGrip(weapon));
      att.mag = 'W';
      parts.mag = toWorld(parts.weapon, magSeat(weapon));
    }
  }
  return { att, parts };
}

const key = (t, pose, change = {}) => ({ t, att: pose.att, parts: { ...pose.parts, ...change } });
const eye = (weapon, keys) => ({ scene: 'eye', weapon, blocks: [], pins: {}, note: '', keys });
const body = (blocks, keys) => ({ scene: 'body', weapon: 'none', blocks, pins: {}, note: '', keys });

function stab() {
  const rest = eyeRest('blade');
  const at = (p, r) => { const s = part(p, r); return { handR: s, weapon: s }; };
  return eye('blade', [
    key(0, rest, at([0.14, -0.1, -0.36], [5, 15, 0])),
    key(0.35, rest, at([0.2, -0.09, -0.3], [0, 8, -20])),
    key(0.5, rest, at([0.04, -0.06, -0.56], [-4, 6, -10])),
    key(0.95, rest, at([0.14, -0.1, -0.36], [5, 15, 0])),
  ]);
}

function bodyRest() {
  return {
    att: {},
    parts: {
      pelvis: part([0, 0.93, 0]),
      chest: part([0, 1.25, 0]),
      head: part([0, 1.54, 0]),
      handR: part([0.29, 0.82, -0.03]),
      handL: part([-0.29, 0.82, -0.03]),
      footR: part([0.13, 0.05, 0]),
      footL: part([-0.13, 0.05, 0]),
      elbowR: part([0.5, 1.1, 0.6]),
      elbowL: part([-0.5, 1.1, 0.6]),
      kneeR: part([0.18, 0.55, -0.8]),
      kneeL: part([-0.18, 0.55, -0.8]),
    },
  };
}

function throwing() {
  const rest = bodyRest();
  const at = (t, parts, b) => key(t, rest, { ...parts, b1: part(b, [0, 0, 0], [0.09, 0.09, 0.09]) });
  return body([{ id: 'b1', type: 'ball', name: '', color: '#d9a441' }], [
    at(0, {}, [0.29, 0.77, -0.05]),
    at(0.55, { handR: part([0.42, 1.5, 0.38]), elbowR: part([0.9, 1.2, 0.3]), chest: part([0, 1.24, 0.03], [8, -30, 0]), head: part([0, 1.53, 0.03]),
      handL: part([-0.2, 1.3, -0.45]), footL: part([-0.15, 0.05, -0.22]) }, [0.45, 1.5, 0.4]),
    at(0.75, { pelvis: part([0, 0.91, -0.1]), chest: part([0, 1.21, -0.2], [-15, 15, 0]), head: part([0, 1.49, -0.27]),
      handR: part([0.18, 1.6, -0.62]), elbowR: part([0.9, 1.4, -0.2]), handL: part([-0.33, 1.0, -0.1]), footL: part([-0.15, 0.05, -0.38]) }, [0.18, 1.63, -0.68]),
    at(1.2, { pelvis: part([0, 0.88, -0.15]), chest: part([0, 1.15, -0.32], [-30, 25, 0]), head: part([0, 1.41, -0.45]),
      handR: part([-0.12, 0.85, -0.55]), handL: part([-0.35, 0.95, 0.15]), footL: part([-0.15, 0.05, -0.38]), footR: part([0.16, 0.14, 0.12], [-30, 0, 0]) }, [0.05, 1.3, -2.2]),
  ]);
}

function falling() {
  const rest = bodyRest();
  const poles = { elbowR: part([0.8, 0.8, 0.6]), elbowL: part([-0.8, 0.8, 0.6]), kneeR: part([0.2, 1, 0]), kneeL: part([-0.2, 1, 0]) };
  return body([], [
    key(0, rest),
    key(0.4, rest, { pelvis: part([0, 0.66, 0.12]), chest: part([0, 0.97, 0.2], [15, 0, 0]), head: part([0, 1.25, 0.28], [10, 0, 0]),
      handR: part([0.42, 1.05, -0.3]), handL: part([-0.42, 1.05, -0.3]) }),
    key(0.8, rest, { ...poles, pelvis: part([0, 0.17, 0.38], [70, 0, 0]), chest: part([0, 0.3, 0.67], [60, 0, 0]), head: part([0, 0.45, 0.91], [45, 0, 0]),
      handR: part([0.55, 0.12, 0.45]), handL: part([-0.55, 0.12, 0.45]), footR: part([0.18, 0.08, -0.35]), footL: part([-0.14, 0.3, -0.3]) }),
    key(1.25, rest, { ...poles, pelvis: part([0, 0.14, 0.4], [88, 0, 0]), chest: part([0, 0.15, 0.72], [90, 0, 0]), head: part([0, 0.14, 1.01], [90, 0, 15]),
      handR: part([0.6, 0.06, 0.7]), handL: part([-0.55, 0.06, 0.3]), footR: part([0.18, 0.08, -0.45]), footL: part([-0.14, 0.08, -0.35]) }),
  ]);
}

function bounce() {
  const at = (t, x, y, s = [0.3, 0.3, 0.3]) => ({ t, att: {}, parts: { b1: part([x, y, 0], [0, 0, 0], s), b2: part([0.9, 0.2, 0], [0, 0, 0], [0.4, 0.4, 0.4]) } });
  return {
    scene: 'free', weapon: 'none', pins: {}, note: '',
    blocks: [{ id: 'b1', type: 'ball', name: '', color: '#d9a441' }, { id: 'b2', type: 'box', name: '', color: '#6c8fb5' }],
    keys: [at(0, -0.9, 1.2), at(0.45, -0.5, 0.11, [0.36, 0.22, 0.36]), at(0.85, -0.1, 0.8), at(1.2, 0.3, 0.11, [0.35, 0.24, 0.35]), at(1.55, 0.7, 0.62)],
  };
}

// One pose: the human builds the motion from here.
const still = (weapon) => () => eye(weapon, [key(0, eyeRest(weapon))]);

export const BUILTIN = {
  stab, throw: throwing, fall: falling, bounce,
  'arms-rifle': still('long'), 'arms-pistol': still('short'), 'arms-knife': still('blade'), 'arms-empty': still('none'),
  figure: () => body([], [key(0, bodyRest())]),
};
