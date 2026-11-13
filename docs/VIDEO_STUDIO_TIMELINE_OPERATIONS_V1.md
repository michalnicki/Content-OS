# Video Studio — Timeline Operations v1

This document records the first deterministic editing operations on the existing
durable `VideoProject`. The operation endpoint is shared by human clients and AI
callers; both submit the same validated request and use the project's revision CAS.

## API

`POST /api/video/projects/{project_id}/operations`

```json
{
  "revision": 3,
  "operation": {
    "op": "split_clip",
    "clip_id": "clip-a",
    "split_frame": 45,
    "new_clip_id": "clip-b"
  }
}
```

Supported operation shapes:

- `split_clip`: `clip_id`, absolute `split_frame`, and globally unique `new_clip_id`.
  The existing ID remains on the left segment; the new ID belongs to the right.
- `trim_clip`: `clip_id` and a non-empty absolute timeline range
  `[start_frame, end_frame)` contained within the clip.
- `move_clip`: `clip_id`, non-negative `start_frame`, and optional
  `target_track_id`. Cross-track moves require the same track type (`VIDEO` or
  `AUDIO`).

Every accepted request increments `revision`. A stale revision returns HTTP 409.
Invalid operation data/ranges return 422. Workspace/profile scoping and mutating
workspace roles follow the existing VideoProject API.

## Time, identity, and collisions

Timeline values are integer frames. Frame-to-source-microsecond conversion uses
the document's rational FPS (`frames * 1,000,000 * fps_den / fps_num`) and rounds
to the nearest microsecond. This keeps NTSC rates such as 30000/1001 frame-based;
it does not convert timeline positions to floating-point seconds.

Split keeps the original clip ID on the first segment and creates only the
requested new ID. Trim and move preserve the clip ID. Source ranges remain
half-open in effect (`source_in_us < source_out_us`) and are validated against
the existing source-duration tolerance before persistence.

Clips on one VIDEO or AUDIO track may touch at a frame boundary but may not
overlap. Split produces adjacent clips. Trim and move reject any resulting
overlap, and a move between tracks must satisfy the same rule on its destination.
There is no implicit ripple or neighbor adjustment. Any validation failure
leaves the persisted document and revision unchanged.
