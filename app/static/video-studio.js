((root, factory) => {
  const timeline = factory();
  if (typeof module === 'object' && module.exports) module.exports = timeline;
  if (root) root.VideoStudioTimeline = timeline;
})(typeof window === 'undefined' ? globalThis : window, () => {
  const DEFAULT_SCALE = 80;
  const MIN_DURATION_SECONDS = 15;

  function fpsOf(canvas = {}) {
    const numerator = Number(canvas.fps_num) > 0 ? Number(canvas.fps_num) : 30;
    const denominator = Number(canvas.fps_den) > 0 ? Number(canvas.fps_den) : 1;
    return { numerator, denominator, value: numerator / denominator };
  }

  function frameSeconds(frame, numerator, denominator) {
    return Number(frame) * denominator / numerator;
  }

  function framesForPixelDelta(deltaPx, numerator, denominator, scale = DEFAULT_SCALE) {
    const pixelsPerFrame = scale * denominator / numerator;
    return Math.round(Number(deltaPx) / pixelsPerFrame);
  }

  function snapMoveStart(desiredStart, durationFrames, clips, clipId, pixelsPerFrame, tolerancePx = 8) {
    const duration = Number(durationFrames);
    if (!Number.isInteger(desiredStart) || !Number.isInteger(duration) || duration < 1 || !(pixelsPerFrame > 0)) return null;
    const candidates = new Set([0]);
    for (const clip of clips || []) {
      if (clip.id === clipId) continue;
      const start = Number(clip.start_frame);
      const end = start + Number(clip.duration_frames);
      if (!Number.isInteger(start) || !Number.isInteger(end)) continue;
      candidates.add(start);
      candidates.add(end);
      candidates.add(start - duration);
      candidates.add(end - duration);
    }
    const valid = [...candidates].filter(start => {
      if (!Number.isInteger(start) || start < 0) return false;
      const end = start + duration;
      return !(clips || []).some(clip => {
        if (clip.id === clipId) return false;
        const otherStart = Number(clip.start_frame);
        const otherEnd = otherStart + Number(clip.duration_frames);
        return start < otherEnd && end > otherStart;
      });
    }).map(start => ({ start, distancePx: Math.abs(start - desiredStart) * pixelsPerFrame }))
      .filter(candidate => candidate.distancePx <= tolerancePx)
      .sort((left, right) => left.distancePx - right.distancePx || left.start - right.start);
    return valid.length ? valid[0].start : null;
  }

  function clipsAtFrame(tracks, frame) {
    return (tracks || []).filter(track => track.type === 'VIDEO' || track.type === 'AUDIO')
      .flatMap(track => (track.clips || []).filter(clip =>
        Number.isInteger(frame) && clip.start_frame < frame && frame < clip.start_frame + clip.duration_frames
      ).map(clip => ({ track, clip })));
  }

  function resolveInsertTarget(boxStart, boxEnd, clips, clipId) {
    if (!Number.isInteger(boxStart) || !Number.isInteger(boxEnd) || boxEnd <= boxStart) return null;
    const boxDuration = boxEnd - boxStart;
    const candidates = [];
    for (const clip of clips || []) {
      if (!clip || clip.id === clipId || !Number.isInteger(clip.start_frame) ||
          !Number.isInteger(clip.duration_frames) || clip.duration_frames <= 0) continue;
      const clipEnd = clip.start_frame + clip.duration_frames;
      const overlap = Math.max(0, Math.min(boxEnd, clipEnd) - Math.max(boxStart, clip.start_frame));
      if (!overlap) continue;
      const shorterDuration = Math.min(boxDuration, clip.duration_frames);
      const minimumOverlap = Math.min(shorterDuration, Math.max(2, Math.ceil(shorterDuration * 0.25)));
      if (overlap >= minimumOverlap) candidates.push({ clip, overlap, clipEnd });
    }
    if (!candidates.length) return null;
    const largestOverlap = Math.max(...candidates.map(candidate => candidate.overlap));
    const best = candidates.filter(candidate => candidate.overlap === largestOverlap);
    if (best.length > 1) return { ambiguous: true, targetClipIds: best.map(candidate => candidate.clip.id) };

    const { clip, overlap, clipEnd } = best[0];
    const midpoint = clip.start_frame + clip.duration_frames / 2;
    const leftOverlap = Math.max(0, Math.min(boxEnd, midpoint) - Math.max(boxStart, clip.start_frame));
    const rightOverlap = Math.max(0, Math.min(boxEnd, clipEnd) - Math.max(boxStart, midpoint));
    const boxCenter = boxStart + boxDuration / 2;
    const targetCenter = clip.start_frame + clip.duration_frames / 2;
    const centerOffset = boxCenter - targetCenter;
    const nearSplit = Math.abs(centerOffset) <= 1;
    const position = leftOverlap === rightOverlap
      ? (centerOffset < 0 ? 'before' : 'after')
      : (nearSplit ? 'after' : (leftOverlap > rightOverlap ? 'before' : 'after'));
    return { targetClipId: clip.id, position, overlapFrames: overlap };
  }

  function formatTime(frame, numerator, denominator) {
    const seconds = frameSeconds(frame, numerator, denominator);
    const whole = Math.floor(seconds + 1e-8);
    const millis = Math.round((seconds - whole) * 1000);
    const base = `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, '0')}`;
    return millis ? `${base}.${String(millis).padStart(3, '0')}` : base;
  }

  function layoutTimeline(document, scale = DEFAULT_SCALE) {
    const fps = fpsOf(document?.canvas);
    const tracks = Array.isArray(document?.tracks) ? document.tracks : [];
    let maxFrame = 0;
    for (const track of tracks) {
      for (const clip of track.clips || []) maxFrame = Math.max(maxFrame, clip.start_frame + clip.duration_frames);
      for (const caption of track.captions || []) maxFrame = Math.max(maxFrame, caption.end_frame);
    }
    const minFrames = Math.ceil(MIN_DURATION_SECONDS * fps.numerator / fps.denominator);
    const durationFrames = Math.max(maxFrame, minFrames);
    const durationSeconds = frameSeconds(durationFrames, fps.numerator, fps.denominator);
    const targetTickSeconds = durationSeconds / 8;
    const niceSteps = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600];
    const tickSeconds = niceSteps.find(step => step >= targetTickSeconds) || Math.ceil(targetTickSeconds / 600) * 600;
    const tickFrames = Math.max(1, Math.round(tickSeconds * fps.value));
    const ticks = [];
    for (let frame = 0; frame <= durationFrames; frame += tickFrames) {
      ticks.push({ frame, leftPx: frameSeconds(frame, fps.numerator, fps.denominator) * scale,
        label: formatTime(frame, fps.numerator, fps.denominator) });
    }
    if (ticks.at(-1)?.frame !== durationFrames) {
      ticks.push({ frame: durationFrames, leftPx: durationSeconds * scale,
        label: formatTime(durationFrames, fps.numerator, fps.denominator) });
    }
    const rows = tracks.map(track => {
      const type = track.type;
      const items = type === 'CAPTION' ? (track.captions || []).map((item, index) => ({
        type, index, id: item.id, startFrame: item.start_frame,
        durationFrames: item.end_frame - item.start_frame, text: item.text,
      })) : (track.clips || []).map((item, index) => ({
        type, index, id: item.id, startFrame: item.start_frame,
        durationFrames: item.duration_frames, text: '',
      }));
      return { id: track.id, type, items: items.map(item => ({
        ...item,
        leftPx: frameSeconds(item.startFrame, fps.numerator, fps.denominator) * scale,
        widthPx: frameSeconds(item.durationFrames, fps.numerator, fps.denominator) * scale,
        startTime: formatTime(item.startFrame, fps.numerator, fps.denominator),
        durationTime: formatTime(item.durationFrames, fps.numerator, fps.denominator),
      })) };
    });
    return { fps, scale, maxFrame, durationFrames, durationSeconds,
      widthPx: durationSeconds * scale, tickFrames, tickPx: frameSeconds(tickFrames, fps.numerator, fps.denominator) * scale,
      ticks, rows };
  }

  return { layoutTimeline, frameSeconds, framesForPixelDelta, formatTime, fpsOf, snapMoveStart, clipsAtFrame, resolveInsertTarget };
});

(() => {
  if (typeof document === 'undefined') return;
  const mount = document.querySelector('#videoTimelineMount');
  if (!mount) return;
  const $ = selector => document.querySelector(selector);
  let project = null;
  let history = { can_undo: false, can_redo: false };
  let requestVersion = 0;
  let busy = false;
  let playheadFrame = 0;
  let selectedClipId = null;
  let pointerGesture = null;
  let suppressClipClickId = null;
  let magneticSnapping = true;

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, char => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    })[char]);
  }

  function setStatus(message = '', kind = '') {
    const status = $('#videoProjectStatus');
    if (!status) return;
    status.textContent = message;
    status.dataset.kind = kind;
  }

  function setControls() {
    $('#videoUndo').disabled = busy || !project || !history.can_undo;
    $('#videoRedo').disabled = busy || !project || !history.can_redo;
    const snapButton = $('#videoSnapToggle');
    if (snapButton) {
      snapButton.disabled = busy || !project;
      snapButton.setAttribute('aria-pressed', String(magneticSnapping));
      snapButton.textContent = `Magnes: ${magneticSnapping ? 'Wł.' : 'Wył.'}`;
    }
    $('#videoRevision').hidden = !project;
    $('#videoRevision').textContent = project ? `Revision ${project.revision}` : '';
    for (const button of mount.querySelectorAll('[data-clip-action]')) {
      button.disabled = busy || (button.id === 'videoSplitClip' && splitFrameFor() === null);
    }
    for (const input of mount.querySelectorAll('[data-frame-value]')) input.disabled = busy;
  }

  function findClip(clipId = selectedClipId) {
    if (!project || !clipId) return null;
    for (let trackIndex = 0; trackIndex < project.document.tracks.length; trackIndex += 1) {
      const track = project.document.tracks[trackIndex];
      if (track.type === 'CAPTION') continue;
      const clip = (track.clips || []).find(item => item.id === clipId);
      if (clip) return { track, trackIndex, clip };
    }
    return null;
  }

  function splitFrameFor(selection = findClip()) {
    if (!selection) return null;
    const endFrame = selection.clip.start_frame + selection.clip.duration_frames;
    return selection.clip.start_frame < playheadFrame && playheadFrame < endFrame ? playheadFrame : null;
  }

  function renderEmpty(title = 'Nie otwarto projektu', body = 'Wpisz ID zapisanej osi czasu w sekcji Developer, aby ją otworzyć.') {
    mount.innerHTML = `<div class="video-studio-empty"><strong>${escapeHtml(title)}</strong><p>${escapeHtml(body)}</p></div>`;
  }

  function trackName(type, index) {
    const names = { VIDEO: 'Wideo', AUDIO: 'Audio', CAPTION: 'Napisy' };
    return `${names[type] || 'Ścieżka'} ${index + 1}`;
  }

  function renderProjectTimeline() {
    if (!project) return;
    const layout = window.VideoStudioTimeline.layoutTimeline(project.document);
    const gridWidth = Math.max(1, Math.ceil(layout.widthPx));
    const playhead = Math.max(0, Math.min(playheadFrame, layout.durationFrames));
    const playheadLeft = playhead / layout.durationFrames * gridWidth;
    const ticks = layout.ticks.map(tick =>
      `<div class="video-ruler-tick" style="left:${tick.leftPx.toFixed(2)}px"><span>${escapeHtml(tick.label)}</span></div>`
    ).join('');
    const trackCounts = {};
    const rows = layout.rows.map(row => {
      const trackIndex = trackCounts[row.type] || 0;
      trackCounts[row.type] = trackIndex + 1;
      const items = row.items.map(item => {
        const label = row.type === 'CAPTION' ? item.text : `${row.type === 'AUDIO' ? 'Audio' : 'Wideo'} ${item.index + 1}`;
        const durationLabel = `${item.durationTime} · ${item.durationFrames} kl.`;
        const description = `${trackName(row.type, trackIndex)}, początek ${item.startTime}, czas ${item.durationTime}${row.type === 'CAPTION' ? `, ${item.text}` : ''}`;
        if (row.type === 'CAPTION') return `<div class="video-timeline-item" data-type="CAPTION" style="left:${item.leftPx.toFixed(2)}px;width:${item.widthPx.toFixed(2)}px" title="${escapeHtml(description)}"><span>${escapeHtml(label)}</span><small>${escapeHtml(durationLabel)}</small></div>`;
        const selected = item.id === selectedClipId;
        return `<button type="button" class="video-timeline-item" data-type="${row.type}" data-clip-id="${escapeHtml(item.id)}" data-frame-start="${item.startFrame}" data-frame-end="${item.startFrame + item.durationFrames}" data-selected="${selected}" aria-pressed="${selected}" style="left:${item.leftPx.toFixed(2)}px;width:${item.widthPx.toFixed(2)}px" title="${escapeHtml(description)}" aria-label="${escapeHtml(description)}"><span>${escapeHtml(label)}</span><small>${escapeHtml(durationLabel)}</small>${selected ? '<span class="video-trim-handle video-trim-handle-start" data-trim-edge="start" aria-hidden="true"></span><span class="video-trim-handle video-trim-handle-end" data-trim-edge="end" aria-hidden="true"></span>' : ''}</button>`;
      }).join('');
      return `<div class="video-timeline-track"><div class="video-timeline-label">${escapeHtml(trackName(row.type, trackIndex))}</div><div class="video-track-lane" style="width:${gridWidth}px;background-size:${layout.tickPx.toFixed(2)}px 100%">${items}<div class="video-playhead" style="left:${playheadLeft.toFixed(2)}px"></div></div></div>`;
    }).join('');
    const selection = findClip();
    const splitFrame = splitFrameFor(selection);
    const selectionPanel = selection ? `<section class="video-clip-selection" aria-labelledby="videoClipSelectionTitle">
      <h4 id="videoClipSelectionTitle">Wybrany klip</h4>
      <dl class="video-clip-facts">
        <div><dt>Ścieżka</dt><dd>${escapeHtml(trackName(selection.track.type, project.document.tracks.filter(track => track.type === selection.track.type).findIndex(track => track.id === selection.track.id)))}</dd></div>
        <div><dt>Pozycja</dt><dd>${escapeHtml(window.VideoStudioTimeline.formatTime(selection.clip.start_frame, layout.fps.numerator, layout.fps.denominator))} · klatka ${selection.clip.start_frame}</dd></div>
        <div><dt>Długość</dt><dd>${escapeHtml(window.VideoStudioTimeline.formatTime(selection.clip.duration_frames, layout.fps.numerator, layout.fps.denominator))} · ${selection.clip.duration_frames} kl.</dd></div>
      </dl>
      <div class="video-clip-actions"><button class="button secondary" id="videoSplitClip" data-clip-action type="button" ${splitFrame === null ? 'disabled' : ''}>Podziel</button><button class="button secondary" id="videoDeleteClip" data-clip-action type="button">Usuń klip</button><button class="button danger" id="videoRippleDeleteClip" data-clip-action type="button">Ripple Delete</button></div>
      <p class="video-clip-hint">Podział użyje głowicy: ${splitFrame === null ? 'ustaw ją wewnątrz klipu, z dala od granic' : `klatka ${splitFrame}`}.</p>
      <div class="video-frame-editors" aria-label="Edycja klatek">
        <form data-frame-edit="move"><label for="videoMoveStartFrame">Pozycja początkowa (klatka)</label><div><input id="videoMoveStartFrame" data-frame-value type="number" min="0" step="1" required value="${selection.clip.start_frame}"><button class="button secondary" id="videoMoveClip" data-clip-action type="submit">Ustaw pozycję</button></div></form>
        <form data-frame-edit="trim"><label>Zakres przycięcia (klatki)</label><div><input aria-label="Początek przycięcia, klatka" data-frame-value name="start_frame" type="number" min="${selection.clip.start_frame}" max="${selection.clip.start_frame + selection.clip.duration_frames - 1}" step="1" required value="${selection.clip.start_frame}"><input aria-label="Koniec przycięcia, klatka" data-frame-value name="end_frame" type="number" min="${selection.clip.start_frame + 1}" max="${selection.clip.start_frame + selection.clip.duration_frames}" step="1" required value="${selection.clip.start_frame + selection.clip.duration_frames}"><button class="button secondary" id="videoTrimClip" data-clip-action type="submit">Zastosuj przycięcie</button></div></form>
      </div>
    </section>` : '<p class="video-clip-selection-hint">Wybierz klip wideo lub audio, aby zobaczyć szczegóły i dostępne akcje. Napisy są tylko do odczytu.</p>';
    mount.innerHTML = `<article class="video-timeline-card">
      <header class="video-project-heading"><div><h3>${escapeHtml(project.title)}</h3><p>${layout.fps.numerator}/${layout.fps.denominator} FPS · ${layout.fps.value.toFixed(3)} kl./s</p></div><button class="button secondary video-snap-toggle" id="videoSnapToggle" type="button" aria-pressed="${magneticSnapping}" aria-label="Magnetyczne przyciąganie klipów">Magnes: ${magneticSnapping ? 'Wł.' : 'Wył.'}</button></header>
      <div class="video-timeline-scroll" aria-label="Oś czasu projektu">
        <div class="video-timeline" style="width:${104 + gridWidth}px" data-duration-frames="${layout.durationFrames}" data-fps-num="${layout.fps.numerator}" data-fps-den="${layout.fps.denominator}">
          <div class="video-timeline-ruler-row"><div class="video-timeline-label">Czas</div><div class="video-timeline-ruler" style="width:${gridWidth}px" role="slider" tabindex="0" aria-label="Głowica osi czasu" aria-valuemin="0" aria-valuemax="${layout.durationFrames}" aria-valuenow="${playhead}">${ticks}<div class="video-playhead" style="left:${playheadLeft.toFixed(2)}px"></div></div></div>
          ${rows || `<div class="video-studio-empty"><strong>Projekt nie ma jeszcze klipów ani napisów</strong><p>Załaduj dokument z klipami, aby zobaczyć ścieżki.</p></div>`}
        </div>
      </div>
      <p class="video-frame-readout">Głowica: ${escapeHtml(window.VideoStudioTimeline.formatTime(playhead, layout.fps.numerator, layout.fps.denominator))} · klatka ${playhead}</p>
      ${selectionPanel}
    </article>`;
  }

  function clearProject(message = '') {
    cancelPointerGesture();
    requestVersion += 1;
    busy = false;
    project = null;
    history = { can_undo: false, can_redo: false };
    playheadFrame = 0;
    selectedClipId = null;
    renderEmpty();
    setStatus(message);
    setControls();
  }

  function checkProjectScope(data) {
    const context = window.contentOS?.state || {};
    if (data.workspace_id !== context.workspaceId || data.profile_id !== context.profileId) {
      const error = new Error('Projekt nie należy do aktywnego workspace i profilu.');
      error.status = 404;
      throw error;
    }
  }

  async function fetchCurrentProject(projectId, expectedVersion) {
    const app = window.contentOS;
    if (!app?.api) throw new Error('Aplikacja nie jest gotowa. Odśwież stronę i spróbuj ponownie.');
    const data = await app.api(`/api/video/projects/${encodeURIComponent(projectId)}`);
    if (expectedVersion !== requestVersion) return;
    checkProjectScope(data);
    const status = await app.api(`/api/video/projects/${encodeURIComponent(projectId)}/history`);
    if (expectedVersion !== requestVersion) return;
    project = data;
    history = status;
    if (selectedClipId && !findClip(selectedClipId)) selectedClipId = null;
    playheadFrame = Math.min(playheadFrame, window.VideoStudioTimeline.layoutTimeline(data.document).durationFrames);
    renderProjectTimeline();
    setControls();
  }

  function explainLoadError(error) {
    if (error?.status === 403) return 'Brak dostępu do tego projektu w aktywnym workspace.';
    if (error?.status === 404) return 'Nie znaleziono projektu w aktywnym workspace i profilu.';
    if (error?.status === 409) return 'Projekt zmienił się w innym miejscu. Odśwież projekt i spróbuj ponownie.';
    return error?.message || 'Nie udało się załadować projektu.';
  }

  async function openProject(value) {
    const projectId = String(value || '').trim();
    if (!/^\d+$/.test(projectId) || Number(projectId) < 1) {
      setStatus('Wpisz dodatnie ID projektu.', 'error');
      return;
    }
    const version = ++requestVersion;
    busy = true;
    project = null;
    history = { can_undo: false, can_redo: false };
    selectedClipId = null;
    renderEmpty('Ładowanie projektu', 'Pobieram zapisany VideoProject z aktywnego workspace…');
    setStatus('');
    setControls();
    try {
      await fetchCurrentProject(projectId, version);
      if (version === requestVersion) setStatus('Projekt załadowany.');
    } catch (error) {
      if (version !== requestVersion) return;
      renderEmpty(error?.status === 403 ? 'Brak dostępu' : 'Nie udało się otworzyć projektu', explainLoadError(error));
      setStatus(explainLoadError(error), 'error');
    } finally {
      if (version === requestVersion) { busy = false; setControls(); }
    }
  }

  async function refreshCurrentProject(message = '', kind = '') {
    if (!project) return;
    const version = requestVersion;
    try {
      await fetchCurrentProject(project.id, version);
      if (version === requestVersion) setStatus(message, kind);
    } catch (error) {
      if (version !== requestVersion) return;
      setStatus(explainLoadError(error), 'error');
    }
  }

  async function changeHistory(action) {
    if (!project || busy) return;
    const version = requestVersion;
    busy = true;
    setControls();
    setStatus(action === 'undo' ? 'Cofam zmianę…' : 'Ponawiam zmianę…');
    try {
      await window.contentOS.api(`/api/video/projects/${encodeURIComponent(project.id)}/${action}`, {
        method: 'POST', body: JSON.stringify({ revision: project.revision }),
      });
      if (version !== requestVersion) return;
      await refreshCurrentProject(action === 'undo' ? 'Zmiana cofnięta.' : 'Zmiana ponowiona.');
    } catch (error) {
      if (version !== requestVersion) return;
      if (error?.status === 409) {
        await refreshCurrentProject('Projekt zmienił się w innym miejscu. Załadowałem aktualny stan; wybierz Undo lub Redo ponownie.', 'notice');
      } else {
        setStatus(explainLoadError(error), 'error');
      }
    } finally {
      if (version === requestVersion) { busy = false; setControls(); }
    }
  }

  async function applyClipOperation(operation) {
    const selection = findClip();
    if (!project || !selection || busy) return;
    if (operation.op === 'ripple_delete' && !window.confirm('Ripple Delete usunie ten klip i przesunie późniejsze klipy oraz napisy na wszystkich ścieżkach. Operacja zostanie odrzucona, jeśli materiał przecina usuwany zakres. Kontynuować?')) return;
    const version = requestVersion;
    const projectId = project.id;
    busy = true;
    pointerGesture = null;
    renderProjectTimeline();
    setControls();
    const workingMessage = ({ split_clip: 'Dzielę klip…', delete_clip: 'Usuwam zaznaczony klip…',
      ripple_delete: 'Przesuwam późniejszy materiał…', move_clip: 'Przesuwam klip…', insert_clip: 'Wstawiam klip...', trim_clip: 'Przycinam klip…' })[operation.op];
    setStatus(workingMessage || 'Zapisuję oś czasu…');
    try {
      await window.contentOS.api(`/api/video/projects/${encodeURIComponent(projectId)}/operations`, {
        method: 'POST', body: JSON.stringify({ revision: project.revision, operation }),
      });
      if (version !== requestVersion) return;
      await fetchCurrentProject(projectId, version);
      if (version === requestVersion) setStatus(({ split_clip: 'Klip podzielony.', delete_clip: 'Klip usunięty.',
        ripple_delete: 'Ripple Delete wykonany.', move_clip: 'Pozycja klipu zmieniona.', insert_clip: 'Klip wstawiony.', trim_clip: 'Klip przycięty.' })[operation.op]);
    } catch (error) {
      if (version !== requestVersion) return;
      if (error?.status === 409) {
        await refreshCurrentProject('Projekt zmienił się w innym miejscu. Załadowałem aktualny stan; sprawdź wybór i wykonaj akcję ponownie.', 'notice');
      } else if (error?.status === 403 || error?.status === 404) {
        clearProject(explainLoadError(error));
        setStatus(explainLoadError(error), 'error');
      } else if (error?.status === 422 && String(error.message).includes('ripple_delete overlaps')) {
        setStatus('Ripple Delete zablokowany: inny klip lub napis przecina ten zakres. Żadne zmiany nie zostały zapisane.', 'error');
      } else if (error?.status === 422 && String(error.message).includes('AUDIO or CAPTION')) {
        setStatus('Wstawianie zablokowane: projekt zawiera materia\u0142 AUDIO lub napisy. Zmiany nie zosta\u0142y zapisane.', 'error');
      } else if (error?.status === 422 && String(error.message).includes('clip_id must identify exactly one clip')) {
        await refreshCurrentProject('Zaznaczony klip już nie istnieje. Załadowałem aktualny projekt.', 'notice');
      } else if (error?.status === 422) {
        await refreshCurrentProject('Edycja odrzucona: zakres jest nieprawidłowy lub koliduje z innym klipem. Załadowałem stan serwera.', 'error');
      } else {
        setStatus(explainLoadError(error), 'error');
      }
    } finally {
      if (version === requestVersion) { busy = false; renderProjectTimeline(); setControls(); }
    }
  }

  function cancelPointerGesture() {
    if (!pointerGesture) return;
    const gesture = pointerGesture;
    pointerGesture = null;
    gesture.element.classList.remove('video-drag-preview');
    gesture.element.style.left = `${gesture.originalStart * gesture.pixelsPerFrame}px`;
    gesture.element.style.width = `${(gesture.originalEnd - gesture.originalStart) * gesture.pixelsPerFrame}px`;
    delete gesture.element.dataset.previewStart;
    delete gesture.element.dataset.previewEnd;
    gesture.targetElement?.classList.remove('video-insert-target');
    for (const element of gesture.ambiguousElements || []) element.classList.remove('video-insert-target-ambiguous');
    gesture.lane?.querySelector('.video-snap-guide')?.remove();
    gesture.lane?.querySelector('.video-insert-guide')?.remove();
    if (gesture.element.hasPointerCapture?.(gesture.pointerId)) gesture.element.releasePointerCapture(gesture.pointerId);
  }

  function gestureFrames(gesture, event) {
    const scroll = mount.querySelector('.video-timeline-scroll');
    const scrollLeft = scroll?.scrollLeft || 0;
    const contentX = event.clientX + scrollLeft;
    const delta = window.VideoStudioTimeline.framesForPixelDelta(contentX - gesture.startContentX,
      gesture.fps.numerator, gesture.fps.denominator);
    if (gesture.edge === 'move') {
      gesture.rawStart = Math.max(0, gesture.originalStart + delta);
      gesture.rawEnd = gesture.rawStart + (gesture.originalEnd - gesture.originalStart);
      gesture.nextStart = gesture.rawStart;
      gesture.nextEnd = gesture.rawEnd;
      gesture.snapFrame = null;
      gesture.insertTargetId = null;
      gesture.insertPosition = null;
      gesture.insertAmbiguous = false;
      gesture.ambiguousTargetIds = [];
      const track = project.document.tracks.find(item => item.id === gesture.trackId);
      if (track?.type === 'VIDEO') {
        const target = window.VideoStudioTimeline.resolveInsertTarget(
          gesture.rawStart, gesture.rawEnd, track.clips || [], gesture.clipId);
        gesture.insertTargetId = target?.targetClipId || null;
        gesture.insertPosition = target?.position || null;
        gesture.insertAmbiguous = Boolean(target?.ambiguous);
        gesture.ambiguousTargetIds = target?.targetClipIds || [];
      }
      if (magneticSnapping && !gesture.insertTargetId && !gesture.insertAmbiguous) {
        const snapped = window.VideoStudioTimeline.snapMoveStart(gesture.nextStart, gesture.originalEnd - gesture.originalStart,
          track?.clips || [], gesture.clipId, gesture.pixelsPerFrame, 8);
        if (snapped !== null) {
          gesture.nextStart = snapped;
          gesture.nextEnd = snapped + (gesture.originalEnd - gesture.originalStart);
          gesture.snapFrame = gesture.nextStart === 0 ? 0 : gesture.nextStart;
          const peers = (track?.clips || []).filter(item => item.id !== gesture.clipId);
          for (const peer of peers) {
            if (peer.start_frame === gesture.nextStart || peer.start_frame + peer.duration_frames === gesture.nextStart) gesture.snapFrame = gesture.nextStart;
            if (peer.start_frame === gesture.nextEnd || peer.start_frame + peer.duration_frames === gesture.nextEnd) gesture.snapFrame = gesture.nextEnd;
          }
        }
      }
    } else if (gesture.edge === 'start') {
      gesture.nextStart = Math.max(gesture.originalStart, Math.min(gesture.originalEnd - 1, gesture.originalStart + delta));
      gesture.nextEnd = gesture.originalEnd;
    } else {
      gesture.nextStart = gesture.originalStart;
      gesture.nextEnd = Math.min(gesture.originalEnd, Math.max(gesture.originalStart + 1, gesture.originalEnd + delta));
    }
  }

  function previewPointerGesture(gesture) {
    const start = gesture.nextStart;
    const end = gesture.nextEnd;
    gesture.element.style.left = `${start * gesture.pixelsPerFrame}px`;
    gesture.element.style.width = `${(end - start) * gesture.pixelsPerFrame}px`;
    gesture.element.dataset.previewStart = String(start);
    gesture.element.dataset.previewEnd = String(end);
    gesture.element.classList.add('video-drag-preview');
    gesture.targetElement?.classList.remove('video-insert-target');
    gesture.targetElement = null;
    for (const element of gesture.ambiguousElements || []) element.classList.remove('video-insert-target-ambiguous');
    gesture.ambiguousElements = [];
    gesture.lane?.querySelector('.video-snap-guide')?.remove();
    gesture.lane?.querySelector('.video-insert-guide')?.remove();
    if (gesture.insertTargetId) {
      const track = project.document.tracks.find(item => item.id === gesture.trackId);
      const target = track?.clips?.find(item => item.id === gesture.insertTargetId);
      if (target) {
        gesture.targetElement = [...(gesture.lane?.querySelectorAll('.video-timeline-item[data-clip-id]') || [])]
          .find(element => element.dataset.clipId === target.id) || null;
        gesture.targetElement?.classList.add('video-insert-target');
        const guide = document.createElement('span');
        guide.className = 'video-insert-guide';
        guide.dataset.label = gesture.insertPosition === 'before' ? 'Wstaw przed klipem' : 'Wstaw po klipie';
        guide.setAttribute('aria-hidden', 'true');
        const frame = gesture.insertPosition === 'before' ? target.start_frame : target.start_frame + target.duration_frames;
        guide.style.left = `${frame * gesture.pixelsPerFrame}px`;
        gesture.lane?.append(guide);
      }
    } else if (gesture.insertAmbiguous) {
      gesture.ambiguousElements = [...(gesture.lane?.querySelectorAll('.video-timeline-item[data-clip-id]') || [])]
        .filter(element => gesture.ambiguousTargetIds.includes(element.dataset.clipId));
      for (const element of gesture.ambiguousElements) element.classList.add('video-insert-target-ambiguous');
      const guide = document.createElement('span');
      guide.className = 'video-insert-guide video-insert-ambiguity-guide';
      guide.dataset.label = 'Wybierz jeden klip docelowy';
      guide.setAttribute('aria-hidden', 'true');
      guide.style.left = `${((gesture.rawStart + gesture.rawEnd) / 2) * gesture.pixelsPerFrame}px`;
      gesture.lane?.append(guide);
    }
    if (gesture.snapFrame !== null && gesture.snapFrame !== undefined) {
      const guide = document.createElement('span');
      guide.className = 'video-snap-guide';
      guide.setAttribute('aria-hidden', 'true');
      guide.style.left = `${gesture.snapFrame * gesture.pixelsPerFrame}px`;
      gesture.lane?.append(guide);
    }
  }

  mount.addEventListener('pointerdown', event => {
    const clip = event.target.closest('.video-timeline-item[data-clip-id]');
    if (!clip || !project || busy || event.button !== 0 || event.pointerType === 'touch') return;
    const start = Number(clip.dataset.frameStart);
    const end = Number(clip.dataset.frameEnd);
    if (!Number.isInteger(start) || !Number.isInteger(end) || end <= start) return;
    const layout = window.VideoStudioTimeline.layoutTimeline(project.document);
    const scroll = mount.querySelector('.video-timeline-scroll');
    const track = project.document.tracks.find(item => item.clips?.some(candidate => candidate.id === clip.dataset.clipId));
    pointerGesture = { pointerId: event.pointerId, clipId: clip.dataset.clipId, trackId: track?.id,
      lane: clip.closest('.video-track-lane'), element: clip,
      edge: event.target.closest('[data-trim-edge]')?.dataset.trimEdge || 'move',
      startContentX: event.clientX + (scroll?.scrollLeft || 0), startX: event.clientX,
      originalStart: start, originalEnd: end, nextStart: start, nextEnd: end,
      rawStart: start, rawEnd: end, insertTargetId: null, insertPosition: null,
      insertAmbiguous: false, ambiguousTargetIds: [], targetElement: null, ambiguousElements: [],
      pixelsPerFrame: layout.scale * layout.fps.denominator / layout.fps.numerator,
      fps: layout.fps, started: false };
    clip.setPointerCapture?.(event.pointerId);
  });

  mount.addEventListener('pointermove', event => {
    const gesture = pointerGesture;
    if (!gesture || event.pointerId !== gesture.pointerId) return;
    if (!gesture.started && Math.abs(event.clientX - gesture.startX) < 3) return;
    gesture.started = true;
    event.preventDefault();
    gestureFrames(gesture, event);
    previewPointerGesture(gesture);
  });

  mount.addEventListener('pointerup', event => {
    const gesture = pointerGesture;
    if (!gesture || event.pointerId !== gesture.pointerId) return;
    if (gesture.started) {
      gestureFrames(gesture, event);
      previewPointerGesture(gesture);
    }
    pointerGesture = null;
    gesture.element.classList.remove('video-drag-preview');
    gesture.targetElement?.classList.remove('video-insert-target');
    for (const element of gesture.ambiguousElements || []) element.classList.remove('video-insert-target-ambiguous');
    gesture.lane?.querySelector('.video-snap-guide')?.remove();
    gesture.lane?.querySelector('.video-insert-guide')?.remove();
    delete gesture.element.dataset.previewStart;
    delete gesture.element.dataset.previewEnd;
    if (gesture.element.hasPointerCapture?.(gesture.pointerId)) gesture.element.releasePointerCapture(gesture.pointerId);
    if (gesture.insertAmbiguous) {
      renderProjectTimeline();
      setStatus('Nie mo\u017cna ustali\u0107 jednego klipu docelowego. Wybierz jeden klip, aby wstawi\u0107.', 'error');
      return;
    }
    if (!gesture.started || (!gesture.insertTargetId && gesture.nextStart === gesture.originalStart && gesture.nextEnd === gesture.originalEnd)) return;
    selectedClipId = gesture.clipId;
    suppressClipClickId = gesture.clipId;
    window.setTimeout(() => { if (suppressClipClickId === gesture.clipId) suppressClipClickId = null; }, 0);
    const operation = gesture.edge === 'move' && gesture.insertTargetId
      ? { op: 'insert_clip', clip_id: gesture.clipId, target_clip_id: gesture.insertTargetId, position: gesture.insertPosition }
      : gesture.edge === 'move'
        ? { op: 'move_clip', clip_id: gesture.clipId, start_frame: gesture.nextStart }
      : { op: 'trim_clip', clip_id: gesture.clipId, start_frame: gesture.nextStart, end_frame: gesture.nextEnd };
    applyClipOperation(operation);
  });

  mount.addEventListener('pointercancel', event => {
    if (pointerGesture?.pointerId === event.pointerId) cancelPointerGesture();
  });
  mount.addEventListener('lostpointercapture', event => {
    if (pointerGesture?.pointerId === event.pointerId) cancelPointerGesture();
  });

  function setPlayhead(frame) {
    if (!project) return;
    const layout = window.VideoStudioTimeline.layoutTimeline(project.document);
    playheadFrame = Math.max(0, Math.min(layout.durationFrames, Math.round(frame)));
    renderProjectTimeline();
  }

  mount.addEventListener('click', event => {
    const clip = event.target.closest('.video-timeline-item[data-clip-id]');
    if (clip && project && !busy) {
      if (suppressClipClickId === clip.dataset.clipId) {
        suppressClipClickId = null;
        event.preventDefault();
        event.stopPropagation();
        return;
      }
      selectedClipId = selectedClipId === clip.dataset.clipId ? null : clip.dataset.clipId;
      renderProjectTimeline();
      setControls();
      [...mount.querySelectorAll('[data-clip-id]')].find(item => item.dataset.clipId === selectedClipId)?.focus();
      return;
    }
    const ruler = event.target.closest('.video-timeline-ruler');
    if (!ruler || !project) return;
    const rect = ruler.getBoundingClientRect();
    if (!rect.width) return;
    const duration = Number(ruler.closest('.video-timeline').dataset.durationFrames);
    setPlayhead((event.clientX - rect.left) / rect.width * duration);
  });
  function hasTextInputFocus(target) {
    return target instanceof HTMLElement && (
      target.isContentEditable || target.closest('input, textarea, select, [contenteditable]:not([contenteditable="false"])')
    );
  }

  function hasActiveDialog() {
    return [...document.querySelectorAll('dialog[open], [role="dialog"], [role="alertdialog"], [aria-modal="true"]')].some(element => {
      const style = window.getComputedStyle(element);
      return !element.hidden && style.display !== 'none' && style.visibility !== 'hidden' && element.getClientRects().length > 0;
    });
  }

  document.addEventListener('keydown', event => {
    if (pointerGesture && event.key === 'Escape') {
      event.preventDefault();
      cancelPointerGesture();
      return;
    }
    if (!project || busy || !$('#videoView').classList.contains('active') || event.altKey || hasTextInputFocus(event.target) || hasActiveDialog()) return;
    if (pointerGesture) return;
    const key = event.key.toLowerCase();
    const modifier = event.ctrlKey || event.metaKey;
    const selection = findClip();
    const rulerFocused = event.target instanceof Element && Boolean(event.target.closest('.video-timeline-ruler'));

    if (modifier && key === 'z') {
      const action = event.shiftKey ? 'redo' : 'undo';
      if (history[action === 'undo' ? 'can_undo' : 'can_redo']) {
        event.preventDefault();
        changeHistory(action);
      }
      return;
    }
    if (modifier) return;

    if ((key === 'home' || key === 'end') && rulerFocused) {
      const layout = window.VideoStudioTimeline.layoutTimeline(project.document);
      setPlayhead(key === 'home' ? 0 : layout.durationFrames);
      event.preventDefault();
      mount.querySelector('.video-timeline-ruler')?.focus();
    } else if (key === 'arrowleft' || key === 'arrowright') {
      const layout = window.VideoStudioTimeline.layoutTimeline(project.document);
      const step = event.shiftKey ? Math.max(1, Math.round(layout.fps.value)) : 1;
      setPlayhead(playheadFrame + (key === 'arrowright' ? step : -step));
      event.preventDefault();
      mount.querySelector('.video-timeline-ruler')?.focus();
    } else if (key === 'escape' && selectedClipId) {
      const previousClipId = selectedClipId;
      selectedClipId = null;
      renderProjectTimeline();
      setControls();
      [...mount.querySelectorAll('[data-clip-id]')].find(item => item.dataset.clipId === previousClipId)?.focus();
      event.preventDefault();
    } else if (key === 's') {
      event.preventDefault();
      let target = selection && splitFrameFor(selection) !== null ? selection : null;
      if (!target) {
        const candidates = window.VideoStudioTimeline.clipsAtFrame(project.document.tracks, playheadFrame);
        if (candidates.length === 1) target = candidates[0];
        else if (candidates.length > 1) {
          setStatus('Wybierz konkretny klip pod głowicą — jest tam kilka klipów.', 'notice');
          return;
        }
      }
      if (!target) {
        setStatus('Pod głowicą nie ma klipu do podziału. Ustaw ją ściśle wewnątrz klipu.', 'notice');
        return;
      }
      selectedClipId = target.clip.id;
      applyClipOperation({ op: 'split_clip', clip_id: target.clip.id, split_frame: playheadFrame, new_clip_id: `clip-${crypto.randomUUID()}` });
    } else if (key === 'delete' && selection) {
      event.preventDefault();
      applyClipOperation({ op: event.shiftKey ? 'ripple_delete' : 'delete_clip', clip_id: selection.clip.id });
    }
  });
  $('#videoProjectOpenForm')?.addEventListener('submit', event => {
    event.preventDefault();
    openProject($('#videoProjectId')?.value);
  });
  $('#videoUndo')?.addEventListener('click', () => changeHistory('undo'));
  $('#videoRedo')?.addEventListener('click', () => changeHistory('redo'));
  mount.addEventListener('click', event => {
    if (event.target.closest('#videoSnapToggle')) {
      magneticSnapping = !magneticSnapping;
      setControls();
      setStatus(`Magnes ${magneticSnapping ? 'włączony' : 'wyłączony'}.`);
    }
  });
  mount.addEventListener('click', event => {
    const button = event.target.closest('[data-clip-action]');
    if (!button || !selectedClipId || !project || busy) return;
    const selection = findClip();
    if (!selection) return;
    if (button.id === 'videoSplitClip') {
      const splitFrame = splitFrameFor(selection);
      if (splitFrame === null) return;
      applyClipOperation({ op: 'split_clip', clip_id: selection.clip.id, split_frame: splitFrame, new_clip_id: `clip-${crypto.randomUUID()}` });
    } else if (button.id === 'videoDeleteClip') {
      applyClipOperation({ op: 'delete_clip', clip_id: selection.clip.id });
    } else if (button.id === 'videoRippleDeleteClip') {
      applyClipOperation({ op: 'ripple_delete', clip_id: selection.clip.id });
    }
  });
  mount.addEventListener('submit', event => {
    const form = event.target.closest('[data-frame-edit]');
    if (!form || !project || busy) return;
    event.preventDefault();
    const selection = findClip();
    if (!selection) return;
    if (form.dataset.frameEdit === 'move') {
      const startFrame = Number(form.querySelector('#videoMoveStartFrame')?.value);
      if (!Number.isInteger(startFrame) || startFrame < 0 || startFrame === selection.clip.start_frame) return;
      applyClipOperation({ op: 'move_clip', clip_id: selection.clip.id, start_frame: startFrame });
    } else {
      const startFrame = Number(form.elements.start_frame.value);
      const endFrame = Number(form.elements.end_frame.value);
      const currentEnd = selection.clip.start_frame + selection.clip.duration_frames;
      if (!Number.isInteger(startFrame) || !Number.isInteger(endFrame) ||
          startFrame < selection.clip.start_frame || endFrame > currentEnd || endFrame <= startFrame ||
          (startFrame === selection.clip.start_frame && endFrame === currentEnd)) return;
      applyClipOperation({ op: 'trim_clip', clip_id: selection.clip.id, start_frame: startFrame, end_frame: endFrame });
    }
  });
  document.addEventListener('contentos:viewchange', event => {
    if (event.detail?.view === 'video' && $('#videoProjectId')?.value) openProject($('#videoProjectId').value);
  });
  document.addEventListener('contentos:workspacechange', () => {
    $('#videoProjectId').value = '';
    clearProject('Profil lub workspace został zmieniony. Otwórz projekt ponownie.');
  });
  setControls();
})();
