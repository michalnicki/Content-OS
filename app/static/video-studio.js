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

  return { layoutTimeline, frameSeconds, formatTime, fpsOf };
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
    $('#videoRevision').hidden = !project;
    $('#videoRevision').textContent = project ? `Revision ${project.revision}` : '';
    for (const button of mount.querySelectorAll('[data-clip-action]')) {
      button.disabled = busy || (button.id === 'videoSplitClip' && splitFrameFor() === null);
    }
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
        return `<button type="button" class="video-timeline-item" data-type="${row.type}" data-clip-id="${escapeHtml(item.id)}" data-selected="${selected}" aria-pressed="${selected}" style="left:${item.leftPx.toFixed(2)}px;width:${item.widthPx.toFixed(2)}px" title="${escapeHtml(description)}" aria-label="${escapeHtml(description)}"><span>${escapeHtml(label)}</span><small>${escapeHtml(durationLabel)}</small></button>`;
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
    </section>` : '<p class="video-clip-selection-hint">Wybierz klip wideo lub audio, aby zobaczyć szczegóły i dostępne akcje. Napisy są tylko do odczytu.</p>';
    mount.innerHTML = `<article class="video-timeline-card">
      <header class="video-project-heading"><div><h3>${escapeHtml(project.title)}</h3><p>${layout.fps.numerator}/${layout.fps.denominator} FPS · ${layout.fps.value.toFixed(3)} kl./s</p></div></header>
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
    requestVersion += 1;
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
    renderProjectTimeline();
    setControls();
    setStatus(operation.op === 'split_clip' ? 'Dzielę klip…' : operation.op === 'delete_clip' ? 'Usuwam zaznaczony klip…' : 'Przesuwam późniejszy materiał…');
    try {
      await window.contentOS.api(`/api/video/projects/${encodeURIComponent(projectId)}/operations`, {
        method: 'POST', body: JSON.stringify({ revision: project.revision, operation }),
      });
      if (version !== requestVersion) return;
      await fetchCurrentProject(projectId, version);
      if (version === requestVersion) setStatus(operation.op === 'split_clip' ? 'Klip podzielony.' : operation.op === 'delete_clip' ? 'Klip usunięty.' : 'Ripple Delete wykonany.');
    } catch (error) {
      if (version !== requestVersion) return;
      if (error?.status === 409) {
        await refreshCurrentProject('Projekt zmienił się w innym miejscu. Załadowałem aktualny stan; sprawdź wybór i wykonaj akcję ponownie.', 'notice');
      } else if (error?.status === 422 && String(error.message).includes('ripple_delete overlaps')) {
        setStatus('Ripple Delete zablokowany: inny klip lub napis przecina ten zakres. Żadne zmiany nie zostały zapisane.', 'error');
      } else if (error?.status === 422 && String(error.message).includes('clip_id must identify exactly one clip')) {
        await refreshCurrentProject('Zaznaczony klip już nie istnieje. Załadowałem aktualny projekt.', 'notice');
      } else {
        setStatus(explainLoadError(error), 'error');
      }
    } finally {
      if (version === requestVersion) { busy = false; renderProjectTimeline(); setControls(); }
    }
  }

  function setPlayhead(frame) {
    if (!project) return;
    const layout = window.VideoStudioTimeline.layoutTimeline(project.document);
    playheadFrame = Math.max(0, Math.min(layout.durationFrames, Math.round(frame)));
    renderProjectTimeline();
  }

  mount.addEventListener('click', event => {
    const clip = event.target.closest('.video-timeline-item[data-clip-id]');
    if (clip && project && !busy) {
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
    if (!project || busy || !$('#videoView').classList.contains('active') || event.altKey || hasTextInputFocus(event.target) || hasActiveDialog()) return;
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
    } else if (key === 's' && selection && splitFrameFor(selection) !== null) {
      event.preventDefault();
      applyClipOperation({ op: 'split_clip', clip_id: selection.clip.id, split_frame: splitFrameFor(selection), new_clip_id: `clip-${crypto.randomUUID()}` });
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
  document.addEventListener('contentos:viewchange', event => {
    if (event.detail?.view === 'video' && $('#videoProjectId')?.value) openProject($('#videoProjectId').value);
  });
  document.addEventListener('contentos:workspacechange', () => {
    $('#videoProjectId').value = '';
    clearProject('Profil lub workspace został zmieniony. Otwórz projekt ponownie.');
  });
  setControls();
})();
