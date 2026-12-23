// Meshes of the simple shapes. One rig draws the scene; a second, see-through one draws the ghost of the previous pose.
import * as THREE from './vendor/three.module.min.js';
import { V, Q, bodyLimbs } from './motion.js';

const UP = new THREE.Vector3(0, 1, 0);
const geo = {
  sphere: new THREE.SphereGeometry(1, 20, 14),
  box: new THREE.BoxGeometry(1, 1, 1),
  rod: new THREE.CylinderGeometry(1, 1, 1, 14, 1, true),
  capsule: new THREE.CapsuleGeometry(0.5, 1, 6, 14),
};
const COLOR = { R: 0xc98f5a, L: 0x5a9bc9, body: 0xb9bfc6, dark: 0x7f8790, gun: 0x3b4148, blade: 0xd8dde2 };

export function buildRig(motion, ghost) {
  const root = new THREE.Group();
  const groups = {};
  const limbs = {};
  const material = (color) => (ghost
    ? new THREE.MeshBasicMaterial({ color: 0x8fd0ff, transparent: true, opacity: 0.16, depthWrite: false })
    : new THREE.MeshStandardMaterial({ color, roughness: 0.75 }));
  const mesh = (parent, g, color, pos = [0, 0, 0], scale = [1, 1, 1], id) => {
    const m = new THREE.Mesh(g, material(color));
    m.position.fromArray(pos);
    m.scale.fromArray(scale);
    if (id) m.userData.part = id;
    parent.add(m);
    return m;
  };
  const group = (id) => {
    const g = new THREE.Group();
    root.add(g);
    groups[id] = g;
    return g;
  };
  const ball = (id, color, r) => mesh(group(id), geo.sphere, color, [0, 0, 0], [r, r, r], id);
  // A bone: a rod with a round joint at each end.
  const bone = (color, radius, id) => {
    const rod = mesh(root, geo.rod, color, [0, 0, 0], [radius, 1, radius], id);
    const a = mesh(root, geo.sphere, color, [0, 0, 0], [radius, radius, radius], id);
    const b = mesh(root, geo.sphere, color, [0, 0, 0], [radius, radius, radius], id);
    return (from, to) => {
      const d = to.clone().sub(from);
      rod.position.copy(from).addScaledVector(d, 0.5);
      rod.scale.y = Math.max(d.length(), 1e-4);
      rod.quaternion.setFromUnitVectors(UP, d.normalize());
      a.position.copy(from);
      b.position.copy(to);
    };
  };

  if (motion.scene === 'eye') {
    for (const [side, m] of [['R', 1], ['L', -1]]) {
      const id = 'hand' + side;
      const g = group(id);
      mesh(g, geo.box, COLOR[side], [0.026 * m, -0.008, 0.006], [0.03, 0.085, 0.085], id);
      mesh(g, geo.capsule, COLOR[side], [-0.002 * m, -0.014, -0.038], [0.032, 0.036, 0.085], id).rotation.z = Math.PI / 2;
      const thumb = mesh(g, geo.capsule, COLOR[side], [-0.004 * m, 0.036, -0.002], [0.026, 0.035, 0.026], id);
      thumb.rotation.set(-Math.PI / 2.3, 0, 0.25 * m);
      limbs['arm' + side] = [bone(COLOR[side], 0.033), bone(COLOR[side], 0.026, id)];
      ball('elbow' + side, COLOR[side], 0.036);
    }
    if (motion.weapon !== 'none') {
      const w = group('weapon');
      const box = (pos, size, color = COLOR.gun) => mesh(w, geo.box, color, pos, size, 'weapon');
      if (motion.weapon === 'long') {
        box([0, 0.045, -0.13], [0.045, 0.065, 0.36]);
        box([0, 0.02, 0.14], [0.035, 0.085, 0.19]);
        box([0, 0.055, -0.41], [0.02, 0.02, 0.22]);
        box([0, -0.012, 0.008], [0.03, 0.09, 0.038]);
      } else if (motion.weapon === 'short') {
        box([0, 0.045, -0.045], [0.032, 0.042, 0.19]);
        box([0, -0.015, 0.012], [0.028, 0.095, 0.045]);
      } else {
        box([0, 0, 0.005], [0.022, 0.03, 0.12]);
        box([0, 0, -0.063], [0.014, 0.065, 0.014]);
        box([0, 0.004, -0.165], [0.006, 0.042, 0.19], COLOR.blade);
      }
      if (motion.weapon !== 'blade') {
        mesh(group('mag'), geo.box, 0x8a6d3b, [0, -0.02, 0], motion.weapon === 'long' ? [0.028, 0.14, 0.055] : [0.022, 0.1, 0.035], 'mag');
      }
    }
  } else if (motion.scene === 'body') {
    mesh(group('pelvis'), geo.box, COLOR.dark, [0, 0, 0], [0.27, 0.16, 0.17], 'pelvis');
    const chest = group('chest');
    mesh(chest, geo.box, COLOR.body, [0, 0.03, 0], [0.34, 0.28, 0.19], 'chest');
    mesh(chest, geo.sphere, COLOR.dark, [0.02, 0.07, -0.095], [0.035, 0.035, 0.01], 'chest');
    const head = group('head');
    mesh(head, geo.sphere, COLOR.body, [0, 0.01, 0], [0.105, 0.125, 0.11], 'head');
    mesh(head, geo.box, COLOR.gun, [0, 0.02, -0.108], [0.11, 0.03, 0.02], 'head');
    limbs.spine = bone(COLOR.dark, 0.075, 'chest');
    for (const side of ['R', 'L']) {
      mesh(group('hand' + side), geo.box, COLOR[side], [0, -0.02, 0], [0.06, 0.11, 0.085], 'hand' + side);
      mesh(group('foot' + side), geo.box, COLOR[side], [0, -0.012, -0.06], [0.105, 0.075, 0.24], 'foot' + side);
      limbs['arm' + side] = [bone(COLOR[side], 0.048), bone(COLOR[side], 0.038, 'hand' + side)];
      limbs['leg' + side] = [bone(COLOR[side], 0.07), bone(COLOR[side], 0.05, 'foot' + side)];
      ball('elbow' + side, COLOR[side], 0.055);
      ball('knee' + side, COLOR[side], 0.065);
    }
  }
  for (const b of motion.blocks) {
    const shape = { ball: [geo.sphere, [0.5, 0.5, 0.5]], capsule: [geo.capsule, [1, 0.5, 1]], box: [geo.box, [1, 1, 1]] }[b.type] || [geo.box, [1, 1, 1]];
    mesh(group(b.id), shape[0], new THREE.Color(b.color), [0, 0, 0], shape[1], b.id);
  }

  function update(parts) {
    const solved = bodyLimbs(motion.scene, parts);
    for (const [id, g] of Object.entries(groups)) {
      const s = parts[id];
      g.visible = !!s;
      if (!s) continue;
      g.position.fromArray(s.p);
      g.quaternion.fromArray(s.q);
      if (s.s) g.scale.fromArray(s.s);
    }
    // Elbow and knee balls are handles: they sit on the solved joint, not on the point they aim at.
    for (const side of ['R', 'L']) {
      if (solved['arm' + side]) groups['elbow' + side].position.copy(solved['arm' + side][1]);
      if (solved['leg' + side]) groups['knee' + side].position.copy(solved['leg' + side][1]);
    }
    for (const [id, pts] of Object.entries(solved)) {
      limbs[id][0](pts[0], pts[1]);
      limbs[id][1](pts[1], pts[2]);
    }
    if (limbs.spine) limbs.spine(V(parts.pelvis.p), V(parts.chest.p).add(new THREE.Vector3(0, -0.06, 0).applyQuaternion(Q(parts.chest.q))));
    root.updateMatrixWorld(true);
  }

  const dispose = () => root.traverse((o) => { if (o.material) o.material.dispose(); });
  return { root, groups, update, dispose };
}
