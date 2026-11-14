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
- `insert_clip`: `clip_id`, `target_clip_id`, and `position` (`before` or `after`).
  Both clips must be on the same VIDEO track. Projects with any AUDIO clip or
  CAPTION material reject insertion until a sync policy is approved.
- `delete_clip`: `clip_id`. Removes only that clip. Every other clip and caption
  keeps its frame positions and ID.
- `ripple_delete`: `clip_id`. Removes the clip's timeline interval globally and
  shifts every later clip and caption left by the removed duration.

Every accepted request increments `revision`. A stale revision returns HTTP 409.
Invalid operation data/ranges return 422. Workspace/profile scoping and mutating
workspace roles follow the existing VideoProject API.

## Persistent undo and redo

Every accepted timeline operation and direct `PUT /api/video/projects/{project_id}`
stores the complete title and timeline document before and after the change in the
project-scoped `video_project_history` table. The project update, revision increment,
and history insert happen in one database transaction. AI and human clients use the
same APIs and therefore the same history.

- `GET /api/video/projects/{project_id}/history` returns `revision`, `can_undo`, and
  `can_redo`.
- `POST /api/video/projects/{project_id}/undo` and `/redo` accept `{"revision": N}`.
  They restore the snapshot and increment the current revision; they never restore an
  old revision number. Stale requests return HTTP 409.
- A new edit after undo removes that project's redo branch. History is limited to the
  latest 100 changes per project. Existing projects start recording history on their
  next accepted edit; migration 19 preserves their current title, document, and revision.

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
`delete_clip` never moves neighbors. `ripple_delete` uses the target clip's
half-open interval `[start_frame, end_frame)` across every VIDEO, AUDIO, and
CAPTION track. An element ending exactly at the interval start stays in place;
one starting exactly at the interval end shifts to the interval start. Later
clip durations, source ranges, IDs, and caption text/styles are preserved; both
caption frame bounds shift together.

For this first ripple implementation, no other clip or caption may intersect
the removed interval, including on a different track or when it straddles an
interval boundary. The operation is rejected atomically in those cases. It
never trims, splits, or deletes other material to make the ripple fit. A
successful operation is fully revalidated and persisted through the existing
revision CAS. All timeline arithmetic stays in integer frames, including at
rates such as 30000/1001. Any validation failure leaves the saved document and
revision unchanged.

### Same-track VIDEO insertion

`insert_clip` is an explicit reorder operation. It does not perform an ordinary
move and does not change the dragged clip's ID, asset, source range, or duration.
The operation first removes the dragged clip and closes its vacancy by shifting
clips that followed it left by its duration. This keeps gaps between the remaining
clips unchanged. It then finds the target in that resulting order, inserts directly
before the target's start or after its end, and shifts the target (for `before`) or
later clips (for `after`) right by the dragged duration. Existing gaps after the
insertion point remain the same. Example with 30-frame clips: A at 0, B at 50,
C at 100; inserting C before A yields C at 0, A at 30, B at 80. Inserting A after
B yields B at 20, A at 50, C at 100 after A's original vacancy is closed. A
result identical to the saved layout is a no-op: it creates no revision or history
entry. Self-targets and invalid tracks are rejected. AUDIO clips and captions are
never shifted by this operation.

The drag preview selects a same-track target from the dragged box's projected
half-open frame range. For a target, the minimum overlap is
`min(shorter_duration, max(2, ceil(shorter_duration * 0.25)))` frames, where
`shorter_duration` is the shorter of the dragged and target clips. The target with
the greatest actual overlap is selected; equal best overlaps are ambiguous and do
not submit an operation. The larger overlap with the target's left or right half
chooses `before` or `after`. A tie uses the dragged box center relative to the
target center. A deterministic one-frame center band holds `after` for near-ties
whose centers are within one frame; exact overlap ties still use the box centers.
The pointer grab offset never affects the result. Geometry is frame-based at both
30 and 30000/1001 FPS. The DOM preview clears outside a valid target and the final
placement is recomputed from the pointer-up box. Dropping on empty timeline space
continues to use `move_clip`.
