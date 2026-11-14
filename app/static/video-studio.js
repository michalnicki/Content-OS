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
        return `<div class="video-timeline-item" data-type="${row.type}" style="left:${item.leftPx.toFixed(2)}px;width:${item.widthPx.toFixed(2)}px" title="${escapeHtml(description)}" aria-label="${escapeHtml(description)}"><span>${escapeHtml(label)}</span><small>${escapeHtml(durationLabel)}</small></div>`;
      }).join('');
      return `<div class="video-timeline-track"><div class="video-timeline-label">${escapeHtml(trackName(row.type, trackIndex))}</div><div class="video-track-lane" style="width:${gridWidth}px;background-size:${layout.tickPx.toFixed(2)}px 100%">${items}<div class="video-playhead" style="left:${playheadLeft.toFixed(2)}px"></div></div></div>`;
    }).join('');
    mount.innerHTML = `<article class="video-timeline-card">
      <header class="video-project-heading"><div><h3>${escapeHtml(project.title)}</h3><p>${layout.fps.numerator}/${layout.fps.denominator} FPS · ${layout.fps.value.toFixed(3)} kl./s</p></div></header>
      <div class="video-timeline-scroll" aria-label="Oś czasu projektu">
        <div class="video-timeline" style="width:${104 + gridWidth}px" data-duration-frames="${layout.durationFrames}" data-fps-num="${layout.fps.numerator}" data-fps-den="${layout.fps.denominator}">
          <div class="video-timeline-ruler-row"><div class="video-timeline-label">Czas</div><div class="video-timeline-ruler" style="width:${gridWidth}px" role="slider" tabindex="0" aria-label="Głowica osi czasu" aria-valuemin="0" aria-valuemax="${layout.durationFrames}" aria-valuenow="${playhead}">${ticks}<div class="video-playhead" style="left:${playheadLeft.toFixed(2)}px"></div></div></div>
          ${rows || `<div class="video-studio-empty"><strong>Projekt nie ma jeszcze klipów ani napisów</strong><p>Załaduj dokument z klipami, aby zobaczyć ścieżki.</p></div>`}
        </div>
      </div>
      <p class="video-frame-readout">Głowica: ${escapeHtml(window.VideoStudioTimeline.formatTime(playhead, layout.fps.numerator, layout.fps.denominator))} · klatka ${playhead}</p>
    </article>`;
  }

  function clearProject(message = '') {
    requestVersion += 1;
    project = null;
    history = { can_undo: false, can_redo: false };
    playheadFrame = 0;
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

  function setPlayhead(frame) {
    if (!project) return;
    const layout = window.VideoStudioTimeline.layoutTimeline(project.document);
    playheadFrame = Math.max(0, Math.min(layout.durationFrames, Math.round(frame)));
    renderProjectTimeline();
  }

  mount.addEventListener('click', event => {
    const ruler = event.target.closest('.video-timeline-ruler');
    if (!ruler || !project) return;
    const rect = ruler.getBoundingClientRect();
    if (!rect.width) return;
    const duration = Number(ruler.closest('.video-timeline').dataset.durationFrames);
    setPlayhead((event.clientX - rect.left) / rect.width * duration);
  });
  mount.addEventListener('keydown', event => {
    const ruler = event.target.closest('.video-timeline-ruler');
    if (!ruler || !project) return;
    const layout = window.VideoStudioTimeline.layoutTimeline(project.document);
    const secondFrames = Math.max(1, Math.round(layout.fps.value));
    if (event.key === 'ArrowRight') setPlayhead(playheadFrame + (event.shiftKey ? 1 : secondFrames));
    else if (event.key === 'ArrowLeft') setPlayhead(playheadFrame - (event.shiftKey ? 1 : secondFrames));
    else if (event.key === 'Home') setPlayhead(0);
    else if (event.key === 'End') setPlayhead(layout.durationFrames);
    else return;
    event.preventDefault();
    mount.querySelector('.video-timeline-ruler')?.focus();
  });
  $('#videoProjectOpenForm')?.addEventListener('submit', event => {
    event.preventDefault();
    openProject($('#videoProjectId')?.value);
  });
  $('#videoUndo')?.addEventListener('click', () => changeHistory('undo'));
  $('#videoRedo')?.addEventListener('click', () => changeHistory('redo'));
  document.addEventListener('contentos:viewchange', event => {
    if (event.detail?.view === 'video' && $('#videoProjectId')?.value) openProject($('#videoProjectId').value);
  });
  document.addEventListener('contentos:workspacechange', () => {
    $('#videoProjectId').value = '';
    clearProject('Profil lub workspace został zmieniony. Otwórz projekt ponownie.');
  });
  setControls();
})();
