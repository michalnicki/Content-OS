const test = require('node:test');
const assert = require('node:assert/strict');
const { layoutTimeline, framesForPixelDelta, snapMoveStart, clipsAtFrame } = require('../app/static/video-studio.js');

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
