"""Веб-страница, которую открывает телефон.

Страница намеренно использует штатную камеру телефона через
<input capture="environment">: камера внутри браузера (getUserMedia)
требует HTTPS, а программа работает по обычному HTTP в локальной
сети.

Снимки складываются в список — можно снять или выбрать несколько
фото подряд, а потом отправить их. Отправка идёт только по кнопке:
на iOS файл попадает в форму лишь после подтверждения системного
окна. Прогресс отправки показывается по каждому файлу отдельно —
для этого используется XMLHttpRequest, fetch прогресса не даёт.
"""

from __future__ import annotations

import json

import i18n

INDEX_HTML = """<!DOCTYPE html>
<html lang="__HTML_LANG__">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Photodrop</title>
<style>
  :root { color-scheme: light dark; }
  * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
  body {
    margin: 0; padding: 16px 14px 32px;
    font-family: -apple-system, "Segoe UI", Roboto, sans-serif;
    background: #10131a; color: #eef1f6;
    display: flex; flex-direction: column; gap: 14px;
  }
  h1 { font-size: 19px; margin: 0; font-weight: 600; letter-spacing: .2px; }
  h2 { font-size: 15px; margin: 0; font-weight: 600; }
  .sub { font-size: 13px; color: #8d97ab; margin: -6px 0 0; }
  .card {
    background: #1a1f2b; border: 1px solid #262d3d; border-radius: 14px;
    padding: 14px; display: flex; flex-direction: column; gap: 10px;
  }
  button {
    font: inherit; font-weight: 600; border: 0; border-radius: 12px;
    padding: 15px 16px; cursor: pointer; color: #0d1117;
    background: #4da3ff; width: 100%;
  }
  button.ghost { background: #262d3d; color: #eef1f6; }
  button.small { padding: 9px 12px; font-size: 13px; width: auto; }
  button:disabled { opacity: .45; }
  input[type=file] { display: none; }
  textarea {
    font: inherit; font-size: 14px; color: #eef1f6; background: #141922;
    border: 1px solid #232a38; border-radius: 10px; padding: 10px 12px;
    width: 100%; resize: vertical; min-height: 76px; line-height: 1.4;
  }
  textarea:focus { outline: none; border-color: #4da3ff; }
  .row { display: flex; gap: 10px; }
  .row button { flex: 1; }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
  li {
    display: flex; align-items: center; gap: 10px;
    background: #141922; border: 1px solid #232a38; border-radius: 10px;
    padding: 8px 10px; font-size: 13px; flex-wrap: wrap;
  }
  li .name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  li .state { font-size: 12px; color: #8d97ab; white-space: nowrap; }
  li.saved .state { color: #4ade80; }
  li.rejected .state { color: #f87171; }
  li.failed .state { color: #f87171; }
  li .thumb {
    width: 38px; height: 38px; border-radius: 8px; object-fit: cover;
    background: #232a38; flex: 0 0 auto;
  }
  .bar {
    width: 100%; height: 4px; border-radius: 3px; background: #232a38;
    overflow: hidden; margin-top: 2px;
  }
  .bar > i { display: block; height: 100%; width: 0; background: #4da3ff; transition: width .15s; }
  li.saved .bar > i { width: 100%; background: #4ade80; }
  li.rejected .bar > i, li.failed .bar > i { width: 100%; background: #f87171; }
  li.pending .bar > i { width: 100%; background: #4da3ff; animation: pulse 1.2s ease-in-out infinite; }
  @keyframes pulse { 0%, 100% { opacity: .35; } 50% { opacity: 1; } }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: #4ade80; flex: 0 0 auto; }
  .dot.off { background: #f87171; }
  .hint { font-size: 12px; color: #8d97ab; }
  .empty { color: #6f7889; font-size: 13px; padding: 4px 2px; }
  .counter { font-size: 12px; color: #8d97ab; }
  .pct { font-size: 12px; color: #4da3ff; min-width: 38px; text-align: right; }
  a.dl {
    display: inline-block; padding: 9px 12px; font-size: 13px; font-weight: 600;
    background: #4da3ff; color: #0d1117; border-radius: 12px; text-decoration: none;
  }
  pre.pctext {
    margin: 0; white-space: pre-wrap; word-break: break-word;
    background: #141922; border: 1px solid #232a38; border-radius: 10px;
    padding: 10px 12px; font-size: 13px; font-family: inherit; color: #eef1f6;
  }
  .toprow { display: flex; align-items: center; gap: 10px; }
  .langs { margin-left: auto; display: flex; gap: 6px; }
  button.lang {
    width: auto; padding: 4px 10px; font-size: 12px; border-radius: 8px;
    background: #262d3d; color: #8d97ab; font-weight: 600;
  }
  button.lang.active { background: #4da3ff; color: #0d1117; }
</style>
</head>
<body>
  <div>
    <div class="toprow">
      <h1>Photodrop</h1>
      <div class="langs" id="langs">
        <button class="lang" data-lang="ru">RU</button>
        <button class="lang" data-lang="en">EN</button>
        <button class="lang" data-lang="zh">中文</button>
      </div>
    </div>
    <p class="sub"><span data-i18n="folder">Папка на компьютере:</span> <b id="folder">…</b></p>
  </div>

  <div class="card">
    <button id="btnCamera" data-i18n="btn_camera">Сделать фото</button>
    <button id="btnGallery" class="ghost" data-i18n="btn_gallery">Выбрать из галереи</button>
    <button id="btnFiles" class="ghost" data-i18n="btn_files">Выбрать файлы (любые)</button>
    <input type="file" id="fileCamera" accept="image/*" capture="environment">
    <input type="file" id="fileGallery" accept="image/*" multiple>
    <input type="file" id="fileFiles" multiple>
  </div>

  <div class="card">
    <div class="row">
      <h2 data-i18n="picked">Выбрано</h2>
      <span class="counter" id="pickCount" style="flex:1;text-align:right"></span>
    </div>
    <ul id="pickedList"><li class="empty">Пока ничего не выбрано</li></ul>
    <div class="row">
      <button id="btnSend" disabled data-i18n="btn_send">Отправить на компьютер</button>
      <button id="btnClear" class="ghost" style="flex:0 0 auto; width:auto" disabled data-i18n="btn_clear">Очистить</button>
    </div>
  </div>

  <div class="card">
    <h2 data-i18n="text_title">Отправить текст или ссылку</h2>
    <textarea id="textInput" rows="3" data-i18n-placeholder="text_placeholder"
              placeholder="Вставьте текст, пароль или ссылку"></textarea>
    <button id="btnSendText" data-i18n="btn_send_text">Отправить текст</button>
  </div>

  <div class="card">
    <h2 data-i18n="frompc_title">С компьютера</h2>
    <div class="row" style="display:none;" id="pcTextWrap">
      <pre class="pctext" id="pcText"></pre>
    </div>
    <ul id="pcList"><li class="empty">Пока пусто</li></ul>
    <div class="row" style="display:none;" id="pcActions">
      <button id="btnCopyPcText" class="ghost" data-i18n="frompc_copy_text">Копировать текст</button>
      <button id="btnDownloadAll" data-i18n="frompc_download_all">Скачать всё</button>
    </div>
  </div>

  <div class="card">
    <h2 data-i18n="sent">Отправленные</h2>
    <ul id="sentList"><li class="empty">Пока пусто</li></ul>
    <div class="hint"><span class="dot" id="liveDot"></span> <span id="liveText">связь…</span></div>
  </div>

<script>
const TOKEN = "__TOKEN__";
const I18N = __I18N__;
let LANG = "__LANG__";
let picked = [];   // выбранные, но ещё не отправленные
let sent = [];     // отправленные, с текущим статусом
let busy = false;

const el = id => document.getElementById(id);

// Перевод по ключу: ключ есть во всех языках, иначе — русский.
function t(key) {
  const table = I18N[LANG] || I18N.ru || {};
  return table[key] || (I18N.ru && I18N.ru[key]) || key;
}

function applyLanguage() {
  document.querySelectorAll('[data-i18n]').forEach(node => {
    node.textContent = t(node.getAttribute('data-i18n'));
  });
  document.querySelectorAll('[data-i18n-placeholder]').forEach(node => {
    node.setAttribute('placeholder', t(node.getAttribute('data-i18n-placeholder')));
  });
  document.querySelectorAll('.lang').forEach(button => {
    button.classList.toggle('active', button.getAttribute('data-lang') === LANG);
  });
  renderPicked();
  renderSent();
}

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[ch]));
}

function humanSize(size) {
  if (size < 1024) return size + ' ' + t('size_b');
  if (size < 1048576) return Math.round(size / 1024) + ' KB';
  return (size / 1048576).toFixed(1) + ' MB';
}

function statusText(status) {
  if (status === 'saved') return t('st_saved');
  if (status === 'rejected') return t('st_rejected');
  if (status === 'failed') return t('st_failed');
  if (status === 'uploading') return t('st_uploading');
  return t('st_pending');
}

/* ---------------- Выбор файлов ---------------- */

function makeName(file, index) {
  const type = (file.type || '').toLowerCase();

  // Не фото — сохраняем исходное имя: у документа или архива
  // имя файла важнее даты съёмки.
  if (!type.startsWith('image/')) {
    const original = (file.name || '').trim();
    if (original && original !== 'blob' && original !== 'image.jpg') {
      return original;
    }
    return 'file_' + Date.now() + '_' + (index + 1);
  }

  // Снимок с телефона часто приходит с безликим именем image.jpg —
  // даём своё, с датой и временем съёмки.
  const now = new Date();
  const pad = n => String(n).padStart(2, '0');
  const stamp = now.getFullYear() + pad(now.getMonth() + 1) + pad(now.getDate()) +
                '_' + pad(now.getHours()) + pad(now.getMinutes()) + pad(now.getSeconds());

  let ext = '.jpg';
  if (type === 'image/png') ext = '.png';
  else if (type === 'image/heic' || type === 'image/heif') ext = '.heic';
  else if (type === 'image/webp') ext = '.webp';
  else {
    const match = /\\.([a-z0-9]{2,5})$/i.exec(file.name || '');
    if (match) ext = '.' + match[1].toLowerCase();
  }
  return 'IMG_' + stamp + '_' + (index + 1) + ext;
}

function fileIcon(item) {
  // Для не-фото превью-картинки нет — показываем значок по расширению.
  const match = /\\.([a-z0-9]{1,5})$/i.exec(item.name || '');
  const ext = match ? match[1].toLowerCase() : '';
  const icons = {
    pdf: '📕', doc: '📘', docx: '📘', xls: '📗', xlsx: '📗',
    ppt: '📙', pptx: '📙', zip: '🗜️', rar: '🗜️', '7z': '🗜️',
    txt: '📄', csv: '📊', mp3: '🎵', mp4: '🎬', apk: '📦'
  };
  return icons[ext] || '📄';
}

function isImage(item) {
  const type = (item.file && item.file.type ? item.file.type : '').toLowerCase();
  if (type.startsWith('image/')) return true;
  return /\\.(jpe?g|png|gif|webp|bmp|heic|heif)$/i.test(item.name || '');
}

function addFiles(fileList) {
  for (const file of fileList) {
    const name = makeName(file, picked.length);
    picked.push({
      file: file,
      url: URL.createObjectURL(file),
      name: name,
      size: file.size,
      progress: 0,
      state: 'new'
    });
  }
  renderPicked();
}

function renderPicked() {
  const list = el('pickedList');
  el('pickCount').textContent = picked.length
    ? t('file_count').replace('{count}', picked.length) : '';
  el('btnSend').disabled = picked.length === 0 || busy;
  el('btnClear').disabled = picked.length === 0 || busy;

  if (!picked.length) {
    list.innerHTML = '<li class="empty">' + t('empty_picked') + '</li>';
    return;
  }
  list.innerHTML = picked.map((item, index) =>
    '<li>' +
      (isImage(item)
        ? '<img class="thumb" src="' + item.url + '">'
        : '<span class="drop">' + fileIcon(item) + '</span>') +
      '<span class="name">' + escapeHtml(item.name) + '<br>' +
        '<span class="counter">' + humanSize(item.size) + '</span></span>' +
      (item.state === 'uploading'
        ? '<span class="pct">' + item.progress + '%</span>' : '') +
      '<button class="small ghost" data-remove="' + index + '"' +
        (item.state === 'uploading' ? ' disabled' : '') + '>✕</button>' +
      '<div class="bar"><i style="width:' + item.progress + '%"></i></div>' +
    '</li>'
  ).join('');

  list.querySelectorAll('[data-remove]').forEach(button => {
    button.addEventListener('click', () => {
      const index = Number(button.getAttribute('data-remove'));
      URL.revokeObjectURL(picked[index].url);
      picked.splice(index, 1);
      renderPicked();
    });
  });
}

/* ---------------- Отправка ---------------- */

function uploadOne(item) {
  // XMLHttpRequest, а не fetch: только он сообщает о прогрессе отправки.
  return new Promise(resolve => {
    const form = new FormData();
    form.append('file', item.file, item.name);

    const request = new XMLHttpRequest();
    request.open('POST', '/api/upload?t=' + TOKEN);

    request.upload.onprogress = event => {
      if (event.lengthComputable) {
        item.progress = Math.min(99, Math.round(event.loaded / event.total * 100));
        renderPicked();
      }
    };

    request.onload = () => {
      item.progress = 100;
      if (request.status === 200) {
        try {
          const data = JSON.parse(request.responseText);
          const ids = data.ids || (data.id ? [data.id] : []);
          item.id = ids[0];
          item.state = 'done';
          sent.unshift({id: item.id, name: item.name, status: 'pending'});
        } catch (err) {
          item.state = 'failed';
        }
      } else {
        item.state = 'failed';
      }
      renderPicked();
      renderSent();
      resolve();
    };

    request.onerror = () => {
      item.state = 'failed';
      item.progress = 100;
      renderPicked();
      resolve();
    };

    item.state = 'uploading';
    item.progress = 0;
    renderPicked();
    request.send(form);
  });
}

async function sendAll() {
  if (busy || !picked.length) return;
  busy = true;
  el('btnSend').disabled = true;

  const batch = picked.slice();
  for (const item of batch) {
    await uploadOne(item);
  }

  // Отправленные убираем из списка выбранных.
  batch.forEach(item => {
    URL.revokeObjectURL(item.url);
    const position = picked.indexOf(item);
    if (position >= 0) picked.splice(position, 1);
  });
  renderPicked();
  busy = false;
  el('btnSend').disabled = picked.length === 0;

  batch.forEach(item => {
    if (item.id) waitForDecision(item.id);
  });
}

function renderSent() {
  const list = el('sentList');
  if (!sent.length) {
    list.innerHTML = '<li class="empty">' + t('empty_sent') + '</li>';
    return;
  }
  list.innerHTML = sent.slice(0, 30).map(item =>
    '<li class="' + item.status + '">' +
      '<span class="dot' + (item.status === 'saved' ? '' : ' off') + '"></span>' +
      '<span class="name">' + (item.text ? '📝 ' : '') + escapeHtml(item.name) + '</span>' +
      '<span class="state">' + statusText(item.status) + '</span>' +
      '<div class="bar"><i></i></div>' +
    '</li>'
  ).join('');
}

/* ---------------- Отправка текста ---------------- */

async function sendText() {
  const box = el('textInput');
  const value = (box.value || '').trim();
  if (!value) {
    el('liveText').textContent = t('text_empty');
    return;
  }
  el('btnSendText').disabled = true;
  try {
    const response = await fetch('/api/text?t=' + TOKEN, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({text: value})
    });
    if (!response.ok) throw new Error('failed');
    const data = await response.json();
    box.value = '';
    sent.unshift({
      id: data.id,
      name: value.split('\\n')[0],
      status: 'pending',
      text: true
    });
    renderSent();
    waitForDecision(data.id);
    el('liveText').textContent = t('text_sent');
  } catch (err) {
    el('liveText').textContent = t('st_failed');
  }
  el('btnSendText').disabled = false;
}

/* ---------------- Файлы с компьютера ---------------- */

let pcItems = [];
// Подпись текущего списка: пока она не изменилась, разметку не трогаем.
// Иначе список перерисовывался бы каждые три секунды, и кнопка
// «Скачать» уезжала бы из-под пальца.
let outboxSignature = '';

// Умеет ли браузер отдать файл в мессенджер (Web Share API).
function canShareFiles() {
  try {
    if (!navigator.canShare) return false;
    const probe = new File([new Blob([''])], 'probe.txt', { type: 'text/plain' });
    return navigator.canShare({ files: [probe] });
  } catch (err) {
    return false;
  }
}

async function loadOutbox() {
  try {
    const response = await fetch('/api/outbox?t=' + TOKEN);
    if (!response.ok) return;
    const data = await response.json();
    renderOutbox(data.items || []);
  } catch (err) {
    // Связи нет: показываем то, что уже на экране.
  }
}

function renderOutbox(items) {
  pcItems = items;
  const signature = items.map(item => item.id + ':' + item.state).join('|');
  if (signature === outboxSignature) return;
  outboxSignature = signature;

  const list = el('pcList');
  const files = items.filter(item => item.kind !== 'text');
  const texts = items.filter(item => item.kind === 'text');

  if (!items.length) {
    list.innerHTML = '<li class="empty">' + escapeHtml(t('frompc_empty')) + '</li>';
  } else {
    list.innerHTML = files.map(item => {
      const name = escapeHtml(item.name);
      const share = canShareFiles()
        ? '<button class="ghost small" data-share="' + item.id + '">' +
          escapeHtml(t('frompc_share')) + '</button>'
        : '';
      return '<li>' +
        '<span class="name">' + name + '</span>' +
        '<span class="state">' + humanSize(item.size) + '</span>' +
        '<a class="dl" href="/dl/' + item.id + '?t=' + TOKEN + '" download="' +
          escapeHtml(item.name) + '">' + escapeHtml(t('frompc_download')) + '</a>' +
        share +
      '</li>';
    }).join('');
  }

  const wrap = el('pcTextWrap');
  const actions = el('pcActions');
  if (texts.length) {
    wrap.style.display = 'flex';
    actions.style.display = 'flex';
    el('pcText').textContent = texts.map(item => item.text || '').join('\\n\\n');
  } else {
    wrap.style.display = 'none';
    actions.style.display = files.length ? 'flex' : 'none';
  }
}

async function shareItem(id) {
  const item = pcItems.find(entry => entry.id === id);
  if (!item) return;
  try {
    const response = await fetch('/share/' + id + '?t=' + TOKEN);
    if (!response.ok) throw new Error('failed');
    const blob = await response.blob();
    const file = new File([blob], item.name, { type: blob.type || 'application/octet-stream' });
    if (!navigator.canShare || !navigator.canShare({ files: [file] })) {
      el('liveText').textContent = t('frompc_share_failed');
      return;
    }
    await navigator.share({ files: [file], title: item.name });
  } catch (err) {
    // Пользователь отменил отправку — молча выходим.
  }
}

async function downloadAll() {
  const files = pcItems.filter(item => item.kind !== 'text');
  for (const item of files) {
    const link = document.createElement('a');
    link.href = '/dl/' + item.id + '?t=' + TOKEN;
    link.download = item.name;
    document.body.appendChild(link);
    link.click();
    link.remove();
    await new Promise(resolve => setTimeout(resolve, 400));
  }
}

async function copyPcText() {
  const value = el('pcText').textContent || '';
  if (!value) return;
  try {
    await navigator.clipboard.writeText(value);
    el('liveText').textContent = t('frompc_copy_done');
  } catch (err) {
    // В обычном HTTP буфер обмена недоступен: выделяем текст руками.
    const box = el('pcText');
    const range = document.createRange();
    range.selectNodeContents(box);
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    el('liveText').textContent = t('frompc_copy_failed');
  }
}

function waitForDecision(fileId) {
  const timer = setInterval(async () => {
    try {
      const response = await fetch(
        '/api/status?t=' + TOKEN + '&id=' + encodeURIComponent(fileId));
      if (!response.ok) { clearInterval(timer); return; }
      const data = await response.json();
      const entry = sent.find(item => item.id === fileId);
      if (entry) {
        entry.status = data.status;
        renderSent();
      }
      if (data.status === 'saved' || data.status === 'rejected') {
        clearInterval(timer);
        if (data.status === 'saved') {
          el('liveText').textContent = t('saved_to').replace('{path}', data.path || '');
        }
      }
    } catch (err) {
      clearInterval(timer);
      const entry = sent.find(item => item.id === fileId);
      if (entry && entry.status === 'pending') {
        entry.status = 'failed';
        renderSent();
      }
    }
  }, 1200);
}

/* ---------------- Служебное ---------------- */

async function heartbeat() {
  try {
    const response = await fetch('/api/heartbeat?t=' + TOKEN);
    if (response.ok) {
      const data = await response.json();
      el('liveDot').classList.remove('off');
      el('liveText').textContent = t('live_online');
      if (data.folder) el('folder').textContent = data.folder;
    }
  } catch (err) {
    el('liveDot').classList.add('off');
    el('liveText').textContent = t('live_offline');
  }
}

el('btnCamera').addEventListener('click', () => el('fileCamera').click());
el('btnGallery').addEventListener('click', () => el('fileGallery').click());
el('btnFiles').addEventListener('click', () => el('fileFiles').click());

el('fileCamera').addEventListener('change', ev => {
  if (ev.target.files && ev.target.files.length) addFiles(ev.target.files);
  ev.target.value = '';   // чтобы следующий снимок снова сработал
});
el('fileGallery').addEventListener('change', ev => {
  if (ev.target.files && ev.target.files.length) addFiles(ev.target.files);
  ev.target.value = '';
});
el('fileFiles').addEventListener('change', ev => {
  if (ev.target.files && ev.target.files.length) addFiles(ev.target.files);
  ev.target.value = '';
});

el('btnSend').addEventListener('click', sendAll);
el('btnSendText').addEventListener('click', sendText);
el('btnCopyPcText').addEventListener('click', copyPcText);
el('btnDownloadAll').addEventListener('click', downloadAll);

// Кнопка «Поделиться» появляется в списке динамически — ловим клик
// на самом списке.
el('pcList').addEventListener('click', event => {
  const target = event.target.closest('[data-share]');
  if (target) shareItem(target.getAttribute('data-share'));
});
el('btnClear').addEventListener('click', () => {
  picked.forEach(item => URL.revokeObjectURL(item.url));
  picked = [];
  renderPicked();
});

// Переключение языка прямо на странице телефона.
document.querySelectorAll('.lang').forEach(button => {
  button.addEventListener('click', () => {
    LANG = button.getAttribute('data-lang');
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('lang', LANG);
      window.history.replaceState({}, '', url.toString());
    } catch (err) {
      // Старые браузеры не умеют replaceState — это не мешает смене языка.
    }
    applyLanguage();
  });
});

setInterval(heartbeat, 5000);
setInterval(renderSent, 3000);
setInterval(loadOutbox, 3000);
applyLanguage();
heartbeat();
renderPicked();
renderSent();
loadOutbox();
</script>
</body>
</html>
"""


def render_index(token: str, folder_name: str = "", lang: str = "ru") -> bytes:
    """Готовит страницу с подставленным токеном и языком."""
    language = i18n.normalize(lang)
    page = INDEX_HTML.replace("__TOKEN__", token)
    page = page.replace("__LANG__", language)
    page = page.replace("__HTML_LANG__", i18n.HTML_LANG.get(language, "ru"))
    page = page.replace(
        "__I18N__", json.dumps(i18n.WEB, ensure_ascii=False).replace("</", "<\\/")
    )
    return page.encode("utf-8")
