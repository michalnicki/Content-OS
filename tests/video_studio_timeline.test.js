const test = require('node:test');
const assert = require('node:assert/strict');
const { layoutTimeline, framesForPixelDelta, snapMoveStart, clipsAtFrame, resolveInsertTarget } = require('../app/static/video-studio.js');

test('maps pixel deltas to integer frames at supported rational frame rates', () => {
  for (const [numerator, denominator] of [[24, 1], [25, 1], [30, 1], [30000, 1001]]) {
    const pixelsPerFrame = 80 * denominator / numerator;
    assert.equal(framesForPixelDelta(pixelsPerFrame * 7, numerator, denominator), 7);
    assert.equal(framesForPixelDelta(-pixelsPerFrame * 7, numerator, denominator), -7);
  }
});

test('uses rational FPS and preserves real clip gaps across all track types', () => {
  const layout = layoutTimeline({
    canvas: { fps_num: 30000, fps_den: 1001 },
    tracks: [
      { id: 'picture', type: 'VIDEO', clips: [
        { id: 'first', start_frame: 0, duration_frames: 30 },
        { id: 'second', start_frame: 90, duration_frames: 30 },
      ] },
      { id: 'sound', type: 'AUDIO', clips: [
        { id: 'audio', start_frame: 30, duration_frames: 30 },
      ] },
      { id: 'text', type: 'CAPTION', captions: [
        { id: 'caption', start_frame: 15, end_frame: 45, text: 'A real caption' },
      ] },
    ],
  });

  assert.deepEqual(layout.fps, { numerator: 30000, denominator: 1001, value: 30000 / 1001 });
  assert.equal(layout.maxFrame, 120);
  assert.equal(layout.rows.length, 3);
  assert.ok(Math.abs(layout.rows[0].items[0].widthPx - 80.08) < 0.001);
  assert.ok(Math.abs(layout.rows[0].items[1].leftPx - 240.24) < 0.001);
  assert.ok(Math.abs(layout.rows[0].items[1].leftPx - (layout.rows[0].items[0].leftPx + layout.rows[0].items[0].widthPx) - 160.16) < 0.001);
  assert.ok(Math.abs(layout.rows[1].items[0].leftPx - 80.08) < 0.001);
  assert.ok(Math.abs(layout.rows[2].items[0].leftPx - 40.04) < 0.001);
  assert.equal(layout.rows[2].items[0].text, 'A real caption');
  assert.ok(layout.ticks.length >= 2);
});

test('empty documents get a usable ruler without inventing timeline items', () => {
  const layout = layoutTimeline({ canvas: { fps_num: 24, fps_den: 1 }, tracks: [] });
  assert.equal(layout.maxFrame, 0);
  assert.equal(layout.rows.length, 0);
  assert.equal(layout.durationFrames, 360);
  assert.equal(layout.widthPx, 1200);
});

test('magnetic move snaps either edge and frame zero within an 8px tolerance at rational FPS', () => {
  for (const [numerator, denominator] of [[24, 1], [25, 1], [30, 1], [30000, 1001]]) {
    const pixelsPerFrame = 80 * denominator / numerator;
    const peers = [{ id: 'peer', start_frame: 60, duration_frames: 20 }];
    assert.equal(snapMoveStart(48, 10, peers, 'moving', pixelsPerFrame), 50);
    assert.equal(snapMoveStart(82, 10, peers, 'moving', pixelsPerFrame), 80);
    assert.equal(snapMoveStart(2, 10, [], 'moving', pixelsPerFrame), 0);
    assert.equal(snapMoveStart(44, 10, peers, 'moving', pixelsPerFrame), null);
  }
});

test('magnetic move keeps intentional gaps and rejects snap positions that collide', () => {
  const peers = [
    { id: 'left', start_frame: 0, duration_frames: 20 },
    { id: 'right', start_frame: 50, duration_frames: 20 },
  ];
  assert.equal(snapMoveStart(30, 10, peers, 'moving', 2), null);
  assert.equal(snapMoveStart(27, 10, peers, 'moving', 1), 20);
  assert.equal(snapMoveStart(43, 10, peers, 'moving', 1), 40);
  assert.equal(snapMoveStart(31, 20, [{ id: 'near', start_frame: 30, duration_frames: 10 }], 'moving', 0.25), 40);
});

test('insert preview uses whole-box overlap and gives the same result regardless of pointer grab offset', () => {
  const target = [{ id: 'target', start_frame: 60, duration_frames: 30 }];
  const leftGrabResult = resolveInsertTarget(45, 75, target, 'moving');
  const rightGrabResult = resolveInsertTarget(45, 75, target, 'moving');
  assert.deepEqual(leftGrabResult, rightGrabResult);
  assert.deepEqual(leftGrabResult, { targetClipId: 'target', position: 'before', overlapFrames: 15 });
  assert.deepEqual(resolveInsertTarget(75, 105, target, 'moving'),
    { targetClipId: 'target', position: 'after', overlapFrames: 15 });
  assert.deepEqual(resolveInsertTarget(60, 90, target, 'moving'),
    { targetClipId: 'target', position: 'after', overlapFrames: 30 });
  assert.deepEqual(resolveInsertTarget(59, 89, target, 'moving'),
    { targetClipId: 'target', position: 'after', overlapFrames: 29 });
  assert.deepEqual(resolveInsertTarget(58, 88, target, 'moving'),
    { targetClipId: 'target', position: 'before', overlapFrames: 28 });
});

test('insert overlap threshold scales to the shorter box and rejects edge-touch or incidental overlap', () => {
  const largeTarget = [{ id: 'large', start_frame: 0, duration_frames: 100 }];
  const smallTarget = [{ id: 'small', start_frame: 45, duration_frames: 10 }];
  assert.equal(resolveInsertTarget(99, 109, largeTarget, 'small'), null);
  assert.deepEqual(resolveInsertTarget(97, 107, largeTarget, 'small'),
    { targetClipId: 'large', position: 'after', overlapFrames: 3 });
  const sameSizeTarget = [{ id: 'same-size', start_frame: 100, duration_frames: 30 }];
  assert.equal(resolveInsertTarget(123, 153, sameSizeTarget, 'moving'), null);
  assert.deepEqual(resolveInsertTarget(122, 152, sameSizeTarget, 'moving'),
    { targetClipId: 'same-size', position: 'after', overlapFrames: 8 });
  assert.deepEqual(resolveInsertTarget(0, 100, smallTarget, 'large'),
    { targetClipId: 'small', position: 'after', overlapFrames: 10 });
  assert.deepEqual(resolveInsertTarget(0, 90, smallTarget, 'large'),
    { targetClipId: 'small', position: 'before', overlapFrames: 10 });
  assert.equal(resolveInsertTarget(0, 30, [{ id: 'touch', start_frame: 30, duration_frames: 30 }], 'moving'), null);
  assert.equal(resolveInsertTarget(31, 61, [{ id: 'touch', start_frame: 60, duration_frames: 30 }], 'moving'), null);
});

test('insert target and side are deterministic at 30 and 30000/1001 FPS', () => {
  for (const [numerator, denominator] of [[30, 1], [30000, 1001]]) {
    const pixelsPerFrame = 80 * denominator / numerator;
    const frames = framesForPixelDelta(pixelsPerFrame * 45, numerator, denominator);
    assert.equal(frames, 45);
    assert.deepEqual(resolveInsertTarget(frames, frames + 30,
      [{ id: 'target', start_frame: 60, duration_frames: 30 }], 'moving'),
    { targetClipId: 'target', position: 'before', overlapFrames: 15 });
  }
});

test('equally strong overlap with two targets is explicitly ambiguous', () => {
  assert.deepEqual(resolveInsertTarget(30, 90, [
    { id: 'left', start_frame: 40, duration_frames: 10 },
    { id: 'right', start_frame: 70, duration_frames: 10 },
  ], 'moving'), { ambiguous: true, targetClipIds: ['left', 'right'] });
});

test('split candidates use strict clip interiors and expose multi-track ambiguity', () => {
  const tracks = [
    { id: 'video', type: 'VIDEO', clips: [{ id: 'picture', start_frame: 10, duration_frames: 20 }] },
    { id: 'audio', type: 'AUDIO', clips: [{ id: 'sound', start_frame: 15, duration_frames: 20 }] },
    { id: 'captions', type: 'CAPTION', clips: [{ id: 'ignored', start_frame: 15, duration_frames: 20 }] },
  ];
  assert.equal(clipsAtFrame(tracks, 10).length, 0);
  assert.equal(clipsAtFrame(tracks, 35).length, 0);
  assert.equal(clipsAtFrame(tracks, 12)[0].clip.id, 'picture');
  assert.equal(clipsAtFrame(tracks, 16).length, 2);
});
