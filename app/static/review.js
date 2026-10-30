let reviewItems = [];
let reviewPosition = 0;

function reviewMedia(post){
  const images = (post.assets || []).filter(a => a.media_type === "image");
  if(!images.length){
    return '<div class="review-card-media empty">Brak zdjęcia w tym draftcie</div>';
  }
  const first = images[0];
  const counter = images.length > 1 ? '<div class="review-counter">1 / ' + images.length + '</div>' : '';
  return '<div class="review-card-media"><img src="/api/assets/' + first.id + '/preview" alt="' + esc(first.filename) + '">' + counter + '</div>';
}

function reviewPlatformLabel(name){
  if(name === "instagram") return "Instagram";
  if(name === "facebook") return "Facebook";
  if(name === "tiktok") return "TikTok";
  return name;
}

function renderReviewDeck(posts){
  reviewItems = (posts || []).filter(p => p.status === "WAITING_FOR_HUMAN");
  reviewPosition = 0;
  renderCurrentReview();
}

function renderCurrentReview(){
  const root = document.querySelector("#queue");
  if(!root) return;

  if(!reviewItems.length){
    root.innerHTML = '<div class="review-empty"><strong>Wszystko przejrzane ✓</strong><span>Nie ma teraz treści czekających na decyzję.</span></div>';
    return;
  }

  if(reviewPosition >= reviewItems.length) reviewPosition = 0;
  const post = reviewItems[reviewPosition];
  const progress = ((reviewPosition + 1) / reviewItems.length) * 100;
  const profileName = state.profiles.find(p => p.id === state.profileId)?.name || state.profileId;

  root.innerHTML =
    '<div class="review-deck">' +
      '<article class="review-card" id="activeReviewCard" data-post-id="' + post.id + '">' +
        '<div class="review-progress"><span style="width:' + progress + '%"></span></div>' +
        reviewMedia(post) +
        '<div class="review-card-body">' +
          '<div class="review-card-head">' +
            '<div class="review-card-title">' +
              '<h3>' + esc(post.title || "Bez tytułu") + '</h3>' +
              '<span>' + esc(profileName) + ' · ' + esc(post.format) + ' · ' + esc(post.category || "bez kategorii") + '</span>' +
            '</div>' +
            '<span class="pill">' + (reviewPosition + 1) + ' / ' + reviewItems.length + '</span>' +
          '</div>' +
          '<div class="review-copy">' + esc(post.caption || "Brak copy") + '</div>' +
          '<textarea class="review-copy-editor">' + esc(post.caption || "") + '</textarea>' +
          '<div class="review-platforms">' +
            (post.platforms || []).map(p => '<span class="review-platform">' + esc(reviewPlatformLabel(p)) + '</span>').join("") +
          '</div>' +
        '</div>' +
        '<div class="review-actions-bar">' +
          '<button class="review-action decline" onclick="declineCurrent()">✕ Decline</button>' +
          '<button class="review-action edit" onclick="editCurrentCopy()">✎ Edit copy</button>' +
          '<button class="review-action save" onclick="saveCurrentCopy()">✓ Save copy</button>' +
          '<button class="review-action approve" onclick="approveCurrent()">♥ Approve</button>' +
        '</div>' +
      '</article>' +
      '<div class="review-shortcuts">← decline · E edit · → approve</div>' +
    '</div>';
}

async function approveCurrent(){
  const post = reviewItems[reviewPosition];
  if(!post) return;
  await api('/api/posts/' + post.id + '/status', {
    method:'PATCH',
    body:JSON.stringify({status:'APPROVED'})
  });
  toast('Zaakceptowane');
  reviewItems.splice(reviewPosition, 1);
  if(reviewPosition >= reviewItems.length) reviewPosition = Math.max(0, reviewItems.length - 1);
  renderCurrentReview();
  refresh();
}

async function declineCurrent(){
  const post = reviewItems[reviewPosition];
  if(!post) return;
  await api('/api/posts/' + post.id + '/status', {
    method:'PATCH',
    body:JSON.stringify({status:'REJECTED'})
  });
  toast('Odrzucone');
  reviewItems.splice(reviewPosition, 1);
  if(reviewPosition >= reviewItems.length) reviewPosition = Math.max(0, reviewItems.length - 1);
  renderCurrentReview();
  refresh();
}

function editCurrentCopy(){
  const card = document.querySelector('#activeReviewCard');
  if(!card) return;
  card.classList.add('review-editing');
  const editor = card.querySelector('.review-copy-editor');
  editor.focus();
  editor.setSelectionRange(editor.value.length, editor.value.length);
}

async function saveCurrentCopy(){
  const post = reviewItems[reviewPosition];
  const card = document.querySelector('#activeReviewCard');
  if(!post || !card) return;
  const caption = card.querySelector('.review-copy-editor').value;
  const updated = await api('/api/posts/' + post.id, {
    method:'PATCH',
    body:JSON.stringify({caption})
  });
  reviewItems[reviewPosition] = updated;
  const idx = state.posts.findIndex(p => p.id === updated.id);
  if(idx >= 0) state.posts[idx] = updated;
  toast('Copy zapisane');
  renderCurrentReview();
}

document.addEventListener('keydown', e => {
  if(!document.querySelector('#dashboardView')?.classList.contains('active')) return;
  const editing = document.querySelector('#activeReviewCard')?.classList.contains('review-editing');
  if(editing){
    if(e.key === 'Escape') renderCurrentReview();
    return;
  }
  if(e.key === 'ArrowLeft') declineCurrent();
  if(e.key === 'ArrowRight') approveCurrent();
  if(e.key.toLowerCase() === 'e') editCurrentCopy();
});

renderQueue = renderReviewDeck;
document.addEventListener('DOMContentLoaded', () => {
  const title = document.querySelector('#viewTitle');
  if(title) title.textContent = 'Review';
  setTimeout(() => refresh().catch(console.error), 150);
});

window.approveCurrent = approveCurrent;
window.declineCurrent = declineCurrent;
window.editCurrentCopy = editCurrentCopy;
window.saveCurrentCopy = saveCurrentCopy;
