// ====================================================
// Perry's Music Player - Core Logic & Controller
// ====================================================

// DOM Elements
const audioPlayer = document.getElementById('audio-player');
const songTitle = document.getElementById('song-title');
const albumArt = document.getElementById('album-art');
const playStatusIcon = document.getElementById('play-status-icon');
const volDisplay = document.getElementById('vol-display');
const btnLoop = document.getElementById('btn-loop');
const btnLike = document.getElementById('btn-like');
const progressContainer = document.getElementById('progress-container');
const progressBar = document.getElementById('progress-bar');
const trackSourceTag = document.getElementById('track-source-tag');
const sourceBadge = document.getElementById('source-badge');

let isPlaying = false;
let isLooping = false;
let isDraggingProgress = false;

// History & Favorites Data
let historyList = JSON.parse(localStorage.getItem('perryHistory')) || [];

let favSingles = JSON.parse(localStorage.getItem('perryFavSingles'));
if (!favSingles) {
    let oldFav = JSON.parse(localStorage.getItem('perryFavorites'));
    favSingles = oldFav || [];
    localStorage.setItem('perryFavSingles', JSON.stringify(favSingles));
}

let favAlbums = JSON.parse(localStorage.getItem('perryFavAlbums')) || [];
let activeFavTab = localStorage.getItem('perryActiveFavTab') || 'singles';

let playlist = JSON.parse(localStorage.getItem('perryQueue')) || [];
let currentIndex = parseInt(localStorage.getItem('perryCurrentIndex'), 10);
if (isNaN(currentIndex)) currentIndex = -1;

// Giới hạn hàng đợi tối đa 150 bài
const MAX_QUEUE_ITEMS = 150;
if (playlist.length > MAX_QUEUE_ITEMS) {
    playlist = playlist.slice(0, MAX_QUEUE_ITEMS);
    localStorage.setItem('perryQueue', JSON.stringify(playlist));
}


// Clean stale history (older than 10 days) and cap at 36 items
const MAX_HISTORY_ITEMS = 36;
const TEN_DAYS = 10 * 24 * 60 * 60 * 1000;
const nowMs = Date.now();
historyList = historyList.filter(item => (nowMs - (item.timestamp || 0)) < TEN_DAYS);
if (historyList.length > MAX_HISTORY_ITEMS) {
    historyList = historyList.slice(-MAX_HISTORY_ITEMS);
}
localStorage.setItem('perryHistory', JSON.stringify(historyList));

// ================= THEME (DARK / LIGHT) =================
const htmlEl = document.documentElement;
const themeIcon = document.getElementById('theme-icon');
let isDarkTheme = localStorage.getItem('perryTheme') === 'dark';

function applyTheme() {
    if (isDarkTheme) {
        htmlEl.classList.add('dark');
        themeIcon.innerText = "light_mode";
        themeIcon.style.fontVariationSettings = "'FILL' 1";
    } else {
        htmlEl.classList.remove('dark');
        themeIcon.innerText = "dark_mode";
        themeIcon.style.fontVariationSettings = "'FILL' 0";
    }
    toggleLoop(false);
}

function toggleTheme() {
    isDarkTheme = !isDarkTheme;
    localStorage.setItem('perryTheme', isDarkTheme ? 'dark' : 'light');
    applyTheme();
}

applyTheme();

// ================= REAL-TIME CLOCK =================
function updateClock() {
    const now = new Date();
    const hours = now.getHours().toString().padStart(2, '0');
    const minutes = now.getMinutes().toString().padStart(2, '0');
    const bigTime = document.getElementById('big-time');
    if (bigTime) bigTime.innerText = `${hours}:${minutes}`;

    const options = { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' };
    const dateString = now.toLocaleDateString('vi-VN', options);
    const bigDate = document.getElementById('big-date');
    if (bigDate) bigDate.innerText = dateString;
}
setInterval(updateClock, 1000);
updateClock();

// ================= COUNTDOWN TIMER =================
let isTimerMode = false;
let countdownInterval = null;
let timeLeft = 0;
let isPaused = false;

function toggleMode() {
    const rc = document.getElementById('real-clock');
    const cc = document.getElementById('countdown-clock');
    const mText = document.getElementById('mode-text');
    const mIcon = document.getElementById('mode-icon');

    isTimerMode = !isTimerMode;

    if (isTimerMode) {
        rc.classList.replace('top-1/2', 'top-full');
        rc.classList.replace('-translate-y-1/2', '-translate-y-full');
        rc.classList.replace('scale-100', 'scale-50');
        rc.classList.replace('opacity-100', 'opacity-30');

        cc.classList.replace('-translate-y-[80%]', '-translate-y-1/2');
        cc.classList.replace('scale-75', 'scale-100');
        cc.classList.replace('opacity-0', 'opacity-100');
        cc.classList.replace('pointer-events-none', 'pointer-events-auto');

        mText.innerText = "Đóng";
        mIcon.innerText = "close";
    } else {
        rc.classList.replace('top-full', 'top-1/2');
        rc.classList.replace('-translate-y-full', '-translate-y-1/2');
        rc.classList.replace('scale-50', 'scale-100');
        rc.classList.replace('opacity-30', 'opacity-100');

        cc.classList.replace('-translate-y-1/2', '-translate-y-[80%]');
        cc.classList.replace('scale-100', 'scale-75');
        cc.classList.replace('opacity-100', 'opacity-0');
        cc.classList.replace('pointer-events-auto', 'pointer-events-none');

        mText.innerText = "Bật Đếm Ngược";
        mIcon.innerText = "hourglass_empty";
    }
}

function playBeep() {
    const context = new (window.AudioContext || window.webkitAudioContext)();
    const oscillator = context.createOscillator();
    const gainNode = context.createGain();
    oscillator.type = 'sine';
    oscillator.frequency.setValueAtTime(880, context.currentTime);
    gainNode.gain.setValueAtTime(1, context.currentTime);
    gainNode.gain.exponentialRampToValueAtTime(0.001, context.currentTime + 0.5);
    oscillator.connect(gainNode);
    gainNode.connect(context.destination);
    oscillator.start();
    oscillator.stop(context.currentTime + 0.5);
}

function updateCountdownUI() {
    let h = Math.floor(timeLeft / 3600).toString().padStart(2, '0');
    let m = Math.floor((timeLeft % 3600) / 60).toString().padStart(2, '0');
    let s = (timeLeft % 60).toString().padStart(2, '0');
    const disp = document.getElementById('countdown-display');
    if (disp) disp.innerText = `${h}:${m}:${s}`;
}

function startCountdown() {
    let h = parseInt(document.getElementById('t-hr').value, 10) || 0;
    let m = parseInt(document.getElementById('t-min').value, 10) || 0;
    let s = parseInt(document.getElementById('t-sec').value, 10) || 0;

    timeLeft = (h * 3600) + (m * 60) + s;
    if (timeLeft <= 0) return;

    document.getElementById('timer-setup').classList.add('hidden');
    document.getElementById('timer-running').classList.remove('hidden');

    const display = document.getElementById('countdown-display');
    display.classList.remove('is-ended');
    document.getElementById('icon-pause-timer').innerText = "pause";

    isPaused = false;
    updateCountdownUI();

    countdownInterval = setInterval(() => {
        if (!isPaused) {
            timeLeft--;
            updateCountdownUI();
            if (timeLeft <= 0) {
                clearInterval(countdownInterval);
                countdownFinished();
            }
        }
    }, 1000);
}

function pauseCountdown() {
    isPaused = !isPaused;
    document.getElementById('icon-pause-timer').innerText = isPaused ? "play_arrow" : "pause";
}

function resetCountdown() {
    if (countdownInterval) clearInterval(countdownInterval);
    timeLeft = 0;
    document.getElementById('timer-running').classList.add('hidden');
    document.getElementById('timer-setup').classList.remove('hidden');
    document.getElementById('t-hr').value = '';
    document.getElementById('t-min').value = '';
    document.getElementById('t-sec').value = '';
}

function countdownFinished() {
    const display = document.getElementById('countdown-display');
    display.innerText = "HẾT GIỜ!";
    display.classList.add('is-ended');
    playBeep();
    if (isPlaying) togglePlay();
}

// ================= MULTI-SOURCE DETECTION & HELPERS =================
function detectSource(url) {
    if (!url) return { name: "Music", icon: "music_note", colorClass: "text-blue-500" };
    const lower = url.toLowerCase();
    if (lower.includes("spotify.com") || lower.includes("spotify.link")) {
        return { name: "Spotify", icon: "graphic_eq", colorClass: "text-emerald-500" };
    }
    if (lower.includes("soundcloud.com")) {
        return { name: "SoundCloud", icon: "cloud_sync", colorClass: "text-amber-500" };
    }
    if (lower.includes("bandcamp.com")) {
        return { name: "Bandcamp", icon: "album", colorClass: "text-cyan-500" };
    }
    if (lower.includes("youtube.com") || lower.includes("youtu.be")) {
        return { name: "YouTube", icon: "play_circle", colorClass: "text-red-500" };
    }
    if (lower.match(/\.(mp3|m4a|aac|flac|ogg|wav)(\?.*)?$/)) {
        return { name: "Audio", icon: "audio_file", colorClass: "text-purple-500" };
    }
    return { name: "Music", icon: "music_note", colorClass: "text-blue-500" };
}

function normalizeInputUrl(rawInput) {
    if (typeof rawInput !== 'string') return '';
    const trimmed = rawInput.trim();
    if (!trimmed) return '';
    const embeddedMatch = trimmed.match(/https?:\/\/[^\s"'<>]+/i);
    if (embeddedMatch) {
        return embeddedMatch[0].replace(/[),.;]+$/, '');
    }
    if (/^(?:www\.)?(?:(?:music\.|m\.)?youtube\.com|youtu\.be|(?:open\.)?spotify\.com|spotify\.link|spoti\.fi|(?:m\.)?soundcloud\.com|[\w-]+\.bandcamp\.com)\//i.test(trimmed)) {
        return `https://${trimmed}`;
    }
    return trimmed;
}

function isSafeHttpUrl(rawUrl) {
    if (typeof rawUrl !== 'string' || !rawUrl.trim()) return false;
    try {
        const parsed = new URL(rawUrl.trim());
        return parsed.protocol === 'http:' || parsed.protocol === 'https:';
    } catch {
        return false;
    }
}

function safeMediaSrc(rawUrl, fallback) {
    if (typeof rawUrl !== 'string' || !rawUrl.trim()) return fallback;
    const trimmed = rawUrl.trim();
    if (trimmed.startsWith('/')) return trimmed;
    return isSafeHttpUrl(trimmed) ? trimmed : fallback;
}

function createMaterialIcon(name, className) {
    const span = document.createElement('span');
    span.className = `material-symbols-outlined ${className}`;
    span.textContent = name;
    return span;
}

function createQueueStatusBadge(isCurrent, isPlayingState, status, index, activeIndex) {
    let icon = 'schedule';
    let iconClass = 'text-slate-400';
    let badgeText = '';
    let badgeClass = '';

    if (isCurrent) {
        icon = isPlayingState ? 'volume_up' : 'pause';
        iconClass = 'text-blue-500 font-bold';
        badgeText = 'Đang phát';
        badgeClass = 'text-[9px] font-bold text-blue-500 bg-blue-500/10 px-1.5 py-0.5 rounded-full';
    } else if (status === 'resolving') {
        icon = 'sync';
        iconClass = 'text-amber-500 animate-spin';
        badgeText = 'Đang nhận diện...';
        badgeClass = 'text-[9px] font-semibold text-amber-500 bg-amber-500/10 px-1.5 py-0.5 rounded-full';
    } else if (status === 'failed') {
        icon = 'error_outline';
        iconClass = 'text-red-400';
        badgeText = 'Lỗi phát';
        badgeClass = 'text-[9px] font-semibold text-red-400 bg-red-400/10 px-1.5 py-0.5 rounded-full';
    } else if (status === 'ready') {
        icon = index < activeIndex ? 'check_circle' : 'play_circle';
        iconClass = index < activeIndex ? 'text-emerald-500' : 'text-slate-400 hover:text-blue-500';
        badgeText = 'Sẵn sàng';
        badgeClass = 'text-[9px] font-semibold text-emerald-500 bg-emerald-500/10 px-1.5 py-0.5 rounded-full';
    } else {
        icon = 'hourglass_empty';
        iconClass = 'text-slate-400';
        badgeText = 'Chờ nhận diện';
        badgeClass = 'text-[9px] font-semibold text-slate-400 bg-slate-500/10 px-1.5 py-0.5 rounded-full';
    }

    const badge = document.createElement('span');
    badge.className = badgeClass;
    badge.textContent = badgeText;
    return { icon, iconClass, badge };
}

function isPlaylistUrl(url) {
    if (!url) return false;
    try {
        const parsed = new URL(url);
        const host = parsed.hostname.toLowerCase();
        const path = parsed.pathname.toLowerCase();
        const parts = path.split('/').filter(Boolean);

        // YouTube
        if (host.includes('youtube.com') || host.includes('youtu.be')) {
            if (path.includes('/playlist') || parsed.searchParams.has('list')) return true;
        }

        // Spotify
        if (host.includes('spotify.com') || host.includes('spotify.link')) {
            if (path.includes('/album/') || path.includes('/playlist/')) return true;
        }

        // SoundCloud
        if (host.includes('soundcloud.com')) {
            if (parts.includes('sets') || parts.includes('albums')) return true;
            // Artist profile URL with 1 path segment: e.g. soundcloud.com/photoways
            if (parts.length === 1 && !['discover', 'stream', 'upload', 'you', 'search', 'terms-of-use'].includes(parts[0])) return true;
            if (parts.length === 2 && parts[1] === 'tracks') return true;
            // Single track: /artist/track-name has 2 parts -> false
            return false;
        }

        // Generic patterns
        return path.includes('/playlist') || path.includes('/album/') || path.includes('/albums/');
    } catch (e) {
        return false;
    }
}


// Toast Notification helper
let toastTimeout = null;
function showToast(text, icon = "check_circle", isError = false) {
    const toastMsg = document.getElementById('toast-msg');
    const toastText = document.getElementById('toast-text');
    if (!toastMsg || !toastText) return;

    if (toastTimeout) clearTimeout(toastTimeout);

    toastText.innerText = text;
    const iconEl = toastMsg.querySelector('.material-symbols-outlined');
    if (iconEl) {
        iconEl.innerText = icon;
        iconEl.className = `material-symbols-outlined text-[18px] ${isError ? 'text-red-400 dark:text-red-600' : 'text-emerald-400 dark:text-emerald-600'}`;
    }

    toastMsg.classList.remove('hidden');
    requestAnimationFrame(() => {
        toastMsg.classList.remove('scale-95', 'opacity-0');
        toastMsg.classList.add('scale-100', 'opacity-100');
    });

    toastTimeout = setTimeout(() => {
        toastMsg.classList.remove('scale-100', 'opacity-100');
        toastMsg.classList.add('scale-95', 'opacity-0');
        setTimeout(() => toastMsg.classList.add('hidden'), 300);
    }, 2800);
}

// Input badge synchronization & link recognition on enter / buttons
const ytLinkInput = document.getElementById('yt-link');
let lastAddedTrackIndex = -1;
let lastAddedTimestamp = 0;

function cancelPendingPasteAction() {
    // Không dùng bất kỳ timer tự động nào cho paste
}

function triggerPlayNow() {
    const inputEl = document.getElementById('yt-link');
    const url = inputEl ? inputEl.value.trim() : '';

    // Nếu người dùng vừa thêm bài vào hàng đợi trong 15s qua và ô nhập trống, bấm "Phát Luôn" sẽ nhảy sang phát bài đó ngay
    if (!url && lastAddedTrackIndex >= 0 && lastAddedTrackIndex < playlist.length && (Date.now() - lastAddedTimestamp < 15000)) {
        showToast(`Đang chuyển sang phát: ${playlist[lastAddedTrackIndex].title}`);
        const idx = lastAddedTrackIndex;
        lastAddedTrackIndex = -1;
        playTrackAtIndex(idx);
        return;
    }

    processLink(true);
}

function triggerAddToQueue() {
    processLink(false);
}

if (ytLinkInput) {
    ytLinkInput.addEventListener('input', (e) => {
        const val = e.target.value.trim();
        const src = detectSource(val);
        if (sourceBadge) {
            sourceBadge.innerText = src.icon;
            sourceBadge.className = `absolute left-3.5 material-symbols-outlined text-[18px] pointer-events-none transition-colors ${src.colorClass}`;
        }
    });

    ytLinkInput.addEventListener('paste', () => {
        // Tuyệt đối KHÔNG tự động phát hay nhảy bài khi paste.
        // Link nằm yên trong ô để người dùng chủ động: Enter hoặc nút + Thêm (mặc định thêm vào hàng đợi) hoặc Phát Luôn.
        setTimeout(() => {
            const src = detectSource(ytLinkInput.value);
            if (sourceBadge) {
                sourceBadge.innerText = src.icon;
                sourceBadge.className = `absolute left-3.5 material-symbols-outlined text-[18px] pointer-events-none transition-colors ${src.colorClass}`;
            }
        }, 0);
    });

    ytLinkInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            e.preventDefault();
            // Mặc định Enter là THÊM VÀO HÀNG ĐỢI, không nhảy ngang
            triggerAddToQueue();
        }
    });
}


// ================= DRAGGABLE & COLLAPSIBLE DRAWER CONTROLLER =================
function toggleIpodDrawer(forceOpen = null) {
    const isFs = document.body.classList.contains('fs-active');
    if (isFs) {
        if (forceOpen === false || (forceOpen === null && document.body.classList.contains('fs-ipod-open'))) {
            document.body.classList.remove('fs-ipod-open');
        } else {
            document.body.classList.remove('fs-panels-open');
            document.body.classList.add('fs-ipod-open');
        }
    } else {
        if (forceOpen === true) {
            document.body.classList.remove('hide-ipod');
        } else if (forceOpen === false) {
            document.body.classList.add('hide-ipod');
        } else {
            document.body.classList.toggle('hide-ipod');
        }
        localStorage.setItem('perryHideIpod', document.body.classList.contains('hide-ipod'));
    }
}

function togglePanelsDrawer(forceOpen = null) {
    const isFs = document.body.classList.contains('fs-active');
    if (isFs) {
        if (forceOpen === false || (forceOpen === null && document.body.classList.contains('fs-panels-open'))) {
            document.body.classList.remove('fs-panels-open');
        } else {
            document.body.classList.remove('fs-ipod-open');
            document.body.classList.add('fs-panels-open');
        }
    } else {
        if (forceOpen === true) {
            document.body.classList.remove('hide-panels');
        } else if (forceOpen === false) {
            document.body.classList.add('hide-panels');
        } else {
            document.body.classList.toggle('hide-panels');
        }
        localStorage.setItem('perryHidePanels', document.body.classList.contains('hide-panels'));
    }
}

function closeDrawers() {
    document.body.classList.remove('fs-ipod-open', 'fs-panels-open');
}

// Restore saved drawer states for normal mode
if (localStorage.getItem('perryHideIpod') === 'true') {
    document.body.classList.add('hide-ipod');
}
if (localStorage.getItem('perryHidePanels') === 'true') {
    document.body.classList.add('hide-panels');
}

// ================= INDIVIDUAL PANEL CARD COLLAPSE =================
function togglePanelCard(cardId) {
    const card = document.getElementById(cardId);
    if (!card) return;
    card.classList.toggle('is-collapsed');
    const collapsedMap = JSON.parse(localStorage.getItem('perryCollapsedCards') || '{}');
    collapsedMap[cardId] = card.classList.contains('is-collapsed');
    localStorage.setItem('perryCollapsedCards', JSON.stringify(collapsedMap));
}

function restoreCardCollapseStates() {
    const collapsedMap = JSON.parse(localStorage.getItem('perryCollapsedCards') || '{}');
    for (const [cardId, isCollapsed] of Object.entries(collapsedMap)) {
        const card = document.getElementById(cardId);
        if (card && isCollapsed) {
            card.classList.add('is-collapsed');
        }
    }
}
restoreCardCollapseStates();

// ================= REAL-TIME MOUSE DRAG & SWIPE GESTURES =================
let _dragTarget = null;
let _dragStartX = 0;
let _dragStartY = 0;
let _isDragging = false;
let _hasMoved = false;

document.addEventListener('pointerdown', (e) => {
    // Ignore clicks on inputs, buttons, sliders, wheel controls, or modal
    if (e.target.closest('button') || e.target.closest('input') || 
        e.target.closest('.click-wheel') || e.target.closest('#bg-modal') ||
        e.target.closest('.swipe-card') || e.target.closest('.fav-tab-pill') ||
        e.target.closest('.wheel-btn')) {
        return;
    }

    const isFs = document.body.classList.contains('fs-active');
    const isIpodHidden = document.body.classList.contains('hide-ipod');
    const isPanelsHidden = document.body.classList.contains('hide-panels');
    const edgeLeft = document.getElementById('edge-handle-left');
    const edgeRight = document.getElementById('edge-handle-right');
    const ipodWrapper = document.querySelector('.ipod-wrapper');
    const panelsWrapper = document.querySelector('.panels-wrapper');

    _dragStartX = e.clientX;
    _dragStartY = e.clientY;
    _hasMoved = false;

    // Check left edge grab (when iPod is hidden or in fs)
    if (e.clientX <= 40 || (edgeLeft && edgeLeft.contains(e.target))) {
        _dragTarget = 'ipod-open';
        _isDragging = true;
        if (edgeLeft) edgeLeft.classList.add('is-active');
        return;
    }

    // Check right edge grab (when panels are hidden or in fs)
    if (e.clientX >= window.innerWidth - 40 || (edgeRight && edgeRight.contains(e.target))) {
        _dragTarget = 'panels-open';
        _isDragging = true;
        if (edgeRight) edgeRight.classList.add('is-active');
        return;
    }

    // Check dragging on open iPod to close
    if (ipodWrapper && ipodWrapper.contains(e.target)) {
        if (!isIpodHidden || (isFs && document.body.classList.contains('fs-ipod-open'))) {
            _dragTarget = 'ipod-close';
            _isDragging = true;
            return;
        }
    }

    // Check dragging on open panels to close
    if (panelsWrapper && panelsWrapper.contains(e.target)) {
        if (!isPanelsHidden || (isFs && document.body.classList.contains('fs-panels-open'))) {
            _dragTarget = 'panels-close';
            _isDragging = true;
            return;
        }
    }
});

document.addEventListener('pointermove', (e) => {
    if (!_isDragging || !_dragTarget) return;

    const dx = e.clientX - _dragStartX;
    const dy = e.clientY - _dragStartY;

    if (Math.abs(dx) > 5) _hasMoved = true;
    if (Math.abs(dy) > Math.abs(dx) * 2 && !_hasMoved) return;

    const isFs = document.body.classList.contains('fs-active');
    const ipodWrapper = document.querySelector('.ipod-wrapper');
    const ipodBody = document.querySelector('.ipod-body');
    const panelsWrapper = document.querySelector('.panels-wrapper');
    const panelsContent = document.querySelector('.panels-content');

    if (_dragTarget === 'ipod-open' && dx > 0) {
        if (isFs && ipodWrapper) {
            ipodWrapper.style.transition = 'none';
            ipodWrapper.style.transform = `translateY(-50%) translateX(${Math.min(0, -420 + dx)}px)`;
            ipodWrapper.style.opacity = '1';
            ipodWrapper.style.pointerEvents = 'auto';
        } else if (ipodBody) {
            ipodBody.style.transition = 'none';
            ipodBody.style.transform = `translateX(${Math.min(0, -440 + dx)}px)`;
            ipodBody.style.pointerEvents = 'auto';
        }
    } else if (_dragTarget === 'ipod-close' && dx < 0) {
        if (isFs && ipodWrapper) {
            ipodWrapper.style.transition = 'none';
            ipodWrapper.style.transform = `translateY(-50%) translateX(${dx}px)`;
        } else if (ipodBody) {
            ipodBody.style.transition = 'none';
            ipodBody.style.transform = `translateX(${dx}px)`;
        }
    } else if (_dragTarget === 'panels-open' && dx < 0) {
        const pullDist = Math.abs(dx);
        if (isFs && panelsWrapper) {
            panelsWrapper.style.transition = 'none';
            panelsWrapper.style.transform = `translateY(-50%) translateX(${Math.max(0, 336 - pullDist)}px)`;
            panelsWrapper.style.opacity = '1';
            panelsWrapper.style.pointerEvents = 'auto';
        } else if (panelsContent) {
            panelsContent.style.transition = 'none';
            panelsContent.style.transform = `translateX(${Math.max(0, 336 - pullDist)}px)`;
            panelsContent.style.pointerEvents = 'auto';
        }
    } else if (_dragTarget === 'panels-close' && dx > 0) {
        if (isFs && panelsWrapper) {
            panelsWrapper.style.transition = 'none';
            panelsWrapper.style.transform = `translateY(-50%) translateX(${dx}px)`;
        } else if (panelsContent) {
            panelsContent.style.transition = 'none';
            panelsContent.style.transform = `translateX(${dx}px)`;
        }
    }
});

document.addEventListener('pointerup', (e) => {
    if (!_isDragging) return;
    _isDragging = false;

    const dx = e.clientX - _dragStartX;
    const isFs = document.body.classList.contains('fs-active');
    const ipodWrapper = document.querySelector('.ipod-wrapper');
    const ipodBody = document.querySelector('.ipod-body');
    const panelsWrapper = document.querySelector('.panels-wrapper');
    const panelsContent = document.querySelector('.panels-content');
    const edgeLeft = document.getElementById('edge-handle-left');
    const edgeRight = document.getElementById('edge-handle-right');

    if (edgeLeft) edgeLeft.classList.remove('is-active');
    if (edgeRight) edgeRight.classList.remove('is-active');

    const target = _dragTarget;
    _dragTarget = null;

    // Enable smooth spring transition so release glides effortlessly to rest
    const smoothTrans = 'transform 0.75s cubic-bezier(0.16, 1, 0.3, 1), opacity 0.75s ease';
    if (isFs) {
        if (ipodWrapper) ipodWrapper.style.transition = smoothTrans;
        if (panelsWrapper) panelsWrapper.style.transition = smoothTrans;
    } else {
        if (ipodBody) ipodBody.style.transition = smoothTrans;
        if (panelsContent) panelsContent.style.transition = smoothTrans;
    }

    function cleanupInlineStyles() {
        if (ipodBody) { ipodBody.style.transition = ''; ipodBody.style.transform = ''; ipodBody.style.opacity = ''; }
        if (ipodWrapper) { ipodWrapper.style.transition = ''; ipodWrapper.style.transform = ''; ipodWrapper.style.opacity = ''; }
        if (panelsContent) { panelsContent.style.transition = ''; panelsContent.style.transform = ''; panelsContent.style.opacity = ''; }
        if (panelsWrapper) { panelsWrapper.style.transition = ''; panelsWrapper.style.transform = ''; panelsWrapper.style.opacity = ''; }
    }

    if (!_hasMoved) {
        if (target === 'ipod-open') toggleIpodDrawer(true);
        if (target === 'panels-open') togglePanelsDrawer(true);
        setTimeout(cleanupInlineStyles, 800);
        return;
    }

    if (target === 'ipod-open') {
        if (dx >= 60) toggleIpodDrawer(true);
        else toggleIpodDrawer(false);
    } else if (target === 'ipod-close') {
        if (dx <= -60) toggleIpodDrawer(false);
        else toggleIpodDrawer(true);
    } else if (target === 'panels-open') {
        if (dx <= -60) togglePanelsDrawer(true);
        else togglePanelsDrawer(false);
    } else if (target === 'panels-close') {
        if (dx >= 60) togglePanelsDrawer(false);
        else togglePanelsDrawer(true);
    }

    // Hand over smoothly to CSS class transition without snapping
    requestAnimationFrame(() => {
        if (ipodBody) ipodBody.style.transform = '';
        if (ipodWrapper) ipodWrapper.style.transform = '';
        if (panelsContent) panelsContent.style.transform = '';
        if (panelsWrapper) panelsWrapper.style.transform = '';
        setTimeout(cleanupInlineStyles, 800);
    });
});

// ================= PLAYER STATE PERSISTENCE =================
function saveQueueState() {
    localStorage.setItem('perryQueue', JSON.stringify(playlist));
    localStorage.setItem('perryCurrentIndex', currentIndex);
}

function restorePlayerState() {
    if (playlist.length > 0 && currentIndex >= 0 && currentIndex < playlist.length) {
        const song = playlist[currentIndex];
        songTitle.innerText = song.title;
        albumArt.src = song.thumbnail || "https://via.placeholder.com/150?text=Trống";
        audioPlayer.src = song.audio_url || "";
        playStatusIcon.innerText = isPlaying ? "play_arrow" : "pause";

        const src = detectSource(song.yt_url);
        if (trackSourceTag) {
            trackSourceTag.innerText = src.name;
            trackSourceTag.classList.remove('hidden');
        }

        const isFav = favSingles.some(f => f.yt_url === song.yt_url);
        btnLike.innerText = isFav ? "favorite" : "favorite_border";
        btnLike.style.color = isFav ? "#ef4444" : "";

        updateQueueUI();
        if (playlist.some(item => !item.audio_url && item.status !== 'failed')) {
            startQueueResolver();
        }
    }
}


// ================= LINK PROCESSING & PLAYBACK =================
let isResolvingQueue = false;
let resolverAbortController = null;

async function processLink(playImmediately) {
    cancelPendingPasteAction();
    const inputEl = document.getElementById('yt-link');
    let url = normalizeInputUrl(inputEl ? inputEl.value : '');
    if (url === "Đang xử lý...") return;

    if (!url) {
        if (playImmediately && lastAddedTrackIndex >= 0 && lastAddedTrackIndex < playlist.length && (Date.now() - lastAddedTimestamp < 15000)) {
            showToast(`Đang chuyển sang phát: ${playlist[lastAddedTrackIndex].title}`);
            const idx = lastAddedTrackIndex;
            lastAddedTrackIndex = -1;
            await playTrackAtIndex(idx);
            return;
        }
        return alert("Vui lòng nhập link bài hát hoặc playlist!");
    }

    const isSongRunning = isPlaying && audioPlayer.src && !audioPlayer.paused;

    // Chỉ cập nhật hiển thị màn hình iPod sang đang nhận diện nếu phát luôn hoặc chưa có bài nào phát
    if (playImmediately || !isSongRunning) {
        songTitle.innerText = "Đang nhận diện liên kết...";
        playStatusIcon.innerText = "hourglass_empty";
    }

    const btnPlayNow = document.getElementById('btn-play-now');
    const btnAddQueue = document.getElementById('btn-add-queue');
    if (playImmediately && btnPlayNow) {
        btnPlayNow.innerText = "Đang tải...";
        btnPlayNow.disabled = true;
    } else if (!playImmediately && btnAddQueue) {
        btnAddQueue.innerText = "Đang thêm...";
        btnAddQueue.disabled = true;
    }

    try {
        const response = await fetch(`/api/resolve?url=${encodeURIComponent(url)}`);
        const data = await response.json();

        if (data.status !== "success") {
            alert("Lỗi nhận diện liên kết: " + (data.message || "Không thể phân tích URL."));
            if (playImmediately || !isSongRunning) {
                if (playlist.length > 0 && currentIndex >= 0 && currentIndex < playlist.length) {
                    songTitle.innerText = playlist[currentIndex].title;
                } else {
                    songTitle.innerText = "Lỗi nhận diện";
                }
            }
            if (inputEl) inputEl.value = '';
            return;
        }

        if (inputEl) inputEl.value = '';

        if (data.type === "playlist") {
            await handleResolvedPlaylist(data, playImmediately);
        } else {
            handleResolvedSingleTrack(data, url, playImmediately);
        }
    } catch (error) {
        console.error("Lỗi xử lý link:", error);
        alert("Lỗi kết nối máy chủ khi trích xuất nhạc.");
        if (inputEl) inputEl.value = '';
    } finally {
        if (btnPlayNow) {
            btnPlayNow.innerText = "Phát Luôn";
            btnPlayNow.disabled = false;
        }
        if (btnAddQueue) {
            btnAddQueue.innerText = "+ Thêm";
            btnAddQueue.disabled = false;
        }
    }
}

async function handleResolvedPlaylist(data, playImmediately) {
    if (!data.tracks || data.tracks.length === 0) {
        alert("Playlist hoặc album không có bài hát nào!");
        if (playlist.length === 0) songTitle.innerText = "Playlist trống";
        return;
    }

    // Không bao giờ xóa hàng đợi cũ; giới hạn tối đa MAX_QUEUE_ITEMS
    const availableSlots = Math.max(0, MAX_QUEUE_ITEMS - playlist.length);
    if (availableSlots <= 0) {
        alert(`Hàng đợi đã đầy (tối đa ${MAX_QUEUE_ITEMS} bài). Hãy xóa bớt trước khi thêm.`);
        return;
    }

    const tracksToAdd = data.tracks.slice(0, availableSlots).map(track => ({
        title: track.title,
        yt_url: track.url,
        audio_url: track.audio_url || null,
        thumbnail: track.thumbnail || data.thumbnail || "https://via.placeholder.com/150?text=Playlist",
        duration: track.duration || null,
        status: track.audio_url ? "ready" : "pending",
        timestamp: Date.now(),
    }));

    // Bất kì album nào cũng nối vào CUỐI hàng đợi, giữ nguyên 100% các bài cũ
    const targetStartIndex = playlist.length;
    playlist.push(...tracksToAdd);

    lastAddedTrackIndex = targetStartIndex;
    lastAddedTimestamp = Date.now();

    saveQueueState();
    updateQueueUI();

    const isCurrentlyActive = isPlaying && audioPlayer.src && !audioPlayer.paused;

    if (playImmediately) {
        // Chỉ khi người dùng chủ động bấm nút "Phát Luôn" mới chuyển sang bài đầu tiên của album vừa thêm
        currentIndex = targetStartIndex;
        await playTrackAtIndex(currentIndex);
        showToast(`Đang phát: ${tracksToAdd[0].title} (+${tracksToAdd.length - 1} bài)`);
    } else if (!isCurrentlyActive && (currentIndex < 0 || currentIndex >= playlist.length || !audioPlayer.src)) {
        // Chưa có bài nào đang phát: phát từ trên xuống (bắt đầu từ bài đầu tiên trong hàng đợi)
        currentIndex = 0;
        await playTrackAtIndex(currentIndex);
        showToast(`Bắt đầu phát từ đầu: ${playlist[0].title}`);
    } else {
        // Đang có bài chạy hoặc tạm dừng: KHÔNG nhảy ngang, tiếp tục bài đang chạy và thêm toàn bộ album vào cuối
        showToast(`Đã thêm ${tracksToAdd.length} bài vào hàng đợi!`);
    }

    startQueueResolver();
}

function handleResolvedSingleTrack(data, originalUrl, playImmediately) {
    const songObj = {
        title: data.title,
        yt_url: originalUrl,
        audio_url: data.audio_url,
        thumbnail: data.thumbnail,
        duration: data.duration,
        status: "ready",
        timestamp: Date.now(),
    };
    addToHistory(songObj);

    if (playlist.length >= MAX_QUEUE_ITEMS) {
        alert(`Hàng đợi đã đầy (tối đa ${MAX_QUEUE_ITEMS} bài). Hãy xóa bớt trước khi thêm.`);
        return;
    }

    // Luôn luôn nối vào cuối hàng đợi, không bao giờ xóa bài cũ
    const targetIndex = playlist.length;
    playlist.push(songObj);

    lastAddedTrackIndex = targetIndex;
    lastAddedTimestamp = Date.now();

    saveQueueState();
    updateQueueUI();

    const isCurrentlyActive = isPlaying && audioPlayer.src && !audioPlayer.paused;

    if (playImmediately) {
        // Chỉ khi người dùng chủ động bấm nút "Phát Luôn" mới nhảy sang bài này ngay
        currentIndex = targetIndex;
        playTrack(songObj);
        showToast(`Đang phát: ${songObj.title}`);
    } else if (!isCurrentlyActive && (currentIndex < 0 || currentIndex >= playlist.length || !audioPlayer.src)) {
        // Chưa có bài nào đang phát: phát từ trên xuống (bài đầu tiên trong hàng đợi)
        currentIndex = 0;
        playTrackAtIndex(0);
        showToast(`Bắt đầu phát từ đầu: ${playlist[0].title}`);
    } else {
        // Đang có bài chạy: KHÔNG nhảy ngang, chỉ thêm vào cuối hàng đợi
        showToast(`Đã thêm vào hàng đợi: ${songObj.title}`);
    }
}

async function processPlaylist(url, playImmediately) {
    const inputEl = document.getElementById('yt-link');
    if (inputEl) inputEl.value = url;
    await processLink(playImmediately);
}

async function processSingleTrack(url, playImmediately) {
    const inputEl = document.getElementById('yt-link');
    if (inputEl) inputEl.value = url;
    await processLink(playImmediately);
}

async function startQueueResolver() {
    if (isResolvingQueue) return;
    isResolvingQueue = true;
    resolverAbortController = new AbortController();
    const signal = resolverAbortController.signal;

    try {
        while (!signal.aborted) {
            let targetIdx = -1;
            const len = playlist.length;
            if (len === 0) break;

            // Thứ tự nhận diện từ trên xuống dưới, ưu tiên các bài tiếp theo sau currentIndex
            for (let offset = 1; offset <= len; offset++) {
                const idx = (currentIndex + offset) % len;
                const item = playlist[idx];
                if (item && !item.audio_url && item.status !== 'ready' && item.status !== 'failed' && item.status !== 'resolving') {
                    targetIdx = idx;
                    break;
                }
            }

            if (targetIdx === -1) {
                break;
            }

            const targetSong = playlist[targetIdx];
            targetSong.status = 'resolving';
            updateQueueUI();

            try {
                const res = await fetch(`/api/get_audio?url=${encodeURIComponent(targetSong.yt_url)}`, { signal });
                const data = await res.json();

                if (signal.aborted) break;

                if (data.status === "success") {
                    targetSong.audio_url = data.audio_url;
                    targetSong.title = data.title || targetSong.title;
                    if (data.thumbnail && data.thumbnail !== "https://via.placeholder.com/150?text=Trống") {
                        targetSong.thumbnail = data.thumbnail;
                    }
                    if (data.duration) targetSong.duration = data.duration;
                    targetSong.status = 'ready';
                } else {
                    targetSong.status = 'failed';
                }
            } catch (err) {
                if (signal.aborted) break;
                targetSong.status = 'failed';
            }

            saveQueueState();
            updateQueueUI();

            await new Promise(r => setTimeout(r, 150));
        }
    } finally {
        isResolvingQueue = false;
    }
}

function stopQueueResolver() {
    if (resolverAbortController) {
        resolverAbortController.abort();
        resolverAbortController = null;
    }
    isResolvingQueue = false;
}

async function playTrackAtIndex(index) {
    if (index < 0 || index >= playlist.length) return;
    const song = playlist[index];
    if (!song) return;

    currentIndex = index;

    if (!song.audio_url) {
        songTitle.innerText = `Đang nạp: ${song.title}`;
        playStatusIcon.innerText = "hourglass_empty";
        song.status = 'resolving';
        updateQueueUI();

        try {
            const response = await fetch(`/api/get_audio?url=${encodeURIComponent(song.yt_url)}`);
            const data = await response.json();

            if (data.status === "success") {
                song.audio_url = data.audio_url;
                song.title = data.title || song.title;
                if (data.thumbnail && data.thumbnail !== "https://via.placeholder.com/150?text=Trống") {
                    song.thumbnail = data.thumbnail;
                }
                if (data.duration) song.duration = data.duration;
                song.status = 'ready';
                saveQueueState();
                updateQueueUI();
            } else {
                song.status = 'failed';
                saveQueueState();
                updateQueueUI();
                songTitle.innerText = `Bỏ qua (lỗi): ${song.title}`;
                if (index < playlist.length - 1) {
                    setTimeout(() => nextSong(), 400);
                }
                return;
            }
        } catch (error) {
            console.error("Lỗi nạp audio:", error);
            song.status = 'failed';
            saveQueueState();
            updateQueueUI();
            if (index < playlist.length - 1) {
                setTimeout(() => nextSong(), 400);
            }
            return;
        }
    }

    addToHistory(song);
    playTrack(song);

    if (!isResolvingQueue) {
        startQueueResolver();
    }
}

async function loadAndPlayTrack(index) {
    await playTrackAtIndex(index);
}

function prefetchNextTrack() {
    if (!isResolvingQueue && playlist.some(s => !s.audio_url && s.status !== 'failed')) {
        startQueueResolver();
    }
}


let currentHlsInstance = null;

function playTrack(songObj = null) {
    const song = songObj || playlist[currentIndex];
    if (!song) return;

    songTitle.innerText = song.title;
    albumArt.src = song.thumbnail || "https://via.placeholder.com/150?text=Trống";

    if (currentHlsInstance) {
        currentHlsInstance.destroy();
        currentHlsInstance = null;
    }

    const audioSrc = song.audio_url || "";
    if (audioSrc && audioSrc.includes('.m3u8') && window.Hls && Hls.isSupported()) {
        currentHlsInstance = new Hls();
        currentHlsInstance.loadSource(audioSrc);
        currentHlsInstance.attachMedia(audioPlayer);
        currentHlsInstance.on(Hls.Events.MANIFEST_PARSED, () => {
            const p = audioPlayer.play();
            if (p !== undefined) p.catch(err => console.warn("Autoplay:", err));
        });
    } else {
        audioPlayer.src = audioSrc;
        const playPromise = audioPlayer.play();
        if (playPromise !== undefined) {
            playPromise.catch(error => {
                console.warn("Autoplay bị chặn hoặc chưa có tương tác:", error);
            });
        }
    }

    isPlaying = true;
    playStatusIcon.innerText = "play_arrow";

    const src = detectSource(song.yt_url);
    if (trackSourceTag) {
        trackSourceTag.innerText = src.name;
        trackSourceTag.className = `text-[10px] font-black px-2 py-0.5 rounded-full ${src.colorClass} bg-slate-100 dark:bg-slate-800`;
        trackSourceTag.classList.remove('hidden');
    }

    saveQueueState();
    updateQueueUI();

    const isFav = favSingles.some(f => f.yt_url === song.yt_url);
    btnLike.innerText = isFav ? "favorite" : "favorite_border";
    btnLike.style.color = isFav ? "#ef4444" : "";

    prefetchNextTrack();
}


function togglePlay() {
    if (!audioPlayer.src) {
        if (playlist.length > 0) {
            const idx = (currentIndex >= 0 && currentIndex < playlist.length) ? currentIndex : 0;
            playTrackAtIndex(idx);
        }
        return;
    }
    if (!audioPlayer.paused) {
        audioPlayer.pause();
        isPlaying = false;
        playStatusIcon.innerText = "pause";
    } else {
        const playPromise = audioPlayer.play();
        isPlaying = true;
        playStatusIcon.innerText = "play_arrow";
        if (playPromise !== undefined) {
            playPromise.catch((err) => {
                isPlaying = false;
                playStatusIcon.innerText = "pause";
                console.warn("Trình duyệt PC chặn phát tự động:", err);
                sendSync({
                    type: 'toast',
                    payload: { text: 'Bấm 1 lần vào trình duyệt trên PC để mở khóa phát nhạc' },
                });
                broadcastState();
            });
        }
    }
}

function changeVolume(amount) {
    let newVol = audioPlayer.volume + amount;
    if (newVol > 1) newVol = 1;
    if (newVol < 0) newVol = 0;
    audioPlayer.volume = newVol;
    volDisplay.innerText = "VOL: " + Math.round(newVol * 100) + "%";
}

function prevSong() {
    if (playlist.length === 0) return;
    for (let i = currentIndex - 1; i >= 0; i--) {
        if (playlist[i].status !== 'failed') {
            playTrackAtIndex(i);
            return;
        }
    }
}

function nextSong() {
    if (playlist.length === 0) return;
    for (let i = currentIndex + 1; i < playlist.length; i++) {
        if (playlist[i].status !== 'failed') {
            playTrackAtIndex(i);
            return;
        }
    }
    playStatusIcon.innerText = "stop";
    isPlaying = false;
    songTitle.innerText = "Đã phát hết danh sách";
    updateQueueUI();
}


function toggleLoop(userClicked = true) {
    if (userClicked) isLooping = !isLooping;
    if (isLooping) {
        btnLoop.style.color = isDarkTheme ? "#60a5fa" : "#2563eb";
    } else {
        btnLoop.style.color = "";
    }
}

// ================= FAVORITES (SINGLES & ALBUMS) =================
function updateFavCounts() {
    const singlesBadge = document.getElementById('fav-singles-count');
    const albumsBadge = document.getElementById('fav-albums-count');
    if (singlesBadge) singlesBadge.innerText = favSingles.length;
    if (albumsBadge) albumsBadge.innerText = favAlbums.length;
}

function toggleLike() {
    if (currentIndex === -1 || !playlist[currentIndex]) return;
    const currentSong = playlist[currentIndex];
    const existingIndex = favSingles.findIndex(f => f.yt_url === currentSong.yt_url);

    if (existingIndex !== -1) {
        favSingles.splice(existingIndex, 1);
        btnLike.innerText = "favorite_border";
        btnLike.style.color = "";
    } else {
        favSingles.push({
            title: currentSong.title,
            yt_url: currentSong.yt_url,
            thumbnail: currentSong.thumbnail,
        });
        btnLike.innerText = "favorite";
        btnLike.style.color = "#ef4444";
    }
    localStorage.setItem('perryFavSingles', JSON.stringify(favSingles));
    updateFavCounts();
    renderFavorites();
}

function saveCurrentAsAlbum() {
    if (playlist.length === 0) {
        return alert("Chưa có danh sách bài hát nào đang phát để lưu thành Album!");
    }

    const firstSong = playlist[0];
    const defaultTitle = `Danh sách ${favAlbums.length + 1} (${playlist.length} bài)`;
    const albumTitle = prompt("Đặt tên cho Album / Playlist yêu thích này:", defaultTitle);
    if (!albumTitle) return;

    // Use current playing track URL or playlist origin if present
    const albumUrl = firstSong.yt_url;
    saveAlbum(albumUrl, albumTitle, firstSong.thumbnail, playlist.length);
}

function saveAlbum(url, title, thumbnail = null, trackCount = null) {
    const existingIndex = favAlbums.findIndex(f => f.yt_url === url || f.title === title);
    if (existingIndex !== -1) {
        favAlbums.splice(existingIndex, 1);
    } else {
        favAlbums.push({
            title: title,
            yt_url: url,
            thumbnail: thumbnail || "https://via.placeholder.com/150?text=Album",
            trackCount: trackCount,
            savedAt: Date.now(),
        });
    }
    localStorage.setItem('perryFavAlbums', JSON.stringify(favAlbums));
    updateFavCounts();
    renderFavorites();
}

function deleteAlbum(url, event) {
    if (event) event.stopPropagation();
    favAlbums = favAlbums.filter(a => a.yt_url !== url);
    localStorage.setItem('perryFavAlbums', JSON.stringify(favAlbums));
    updateFavCounts();
    renderFavorites();
}

function deleteSingleFav(url, event) {
    if (event) event.stopPropagation();
    favSingles = favSingles.filter(s => s.yt_url !== url);
    localStorage.setItem('perryFavSingles', JSON.stringify(favSingles));
    if (currentIndex !== -1 && playlist[currentIndex] && playlist[currentIndex].yt_url === url) {
        btnLike.innerText = "favorite_border";
        btnLike.style.color = "";
    }
    updateFavCounts();
    renderFavorites();
}

function setFavTab(tab) {
    activeFavTab = tab;
    localStorage.setItem('perryActiveFavTab', tab);

    const btnSingles = document.getElementById('btn-fav-singles');
    const btnAlbums = document.getElementById('btn-fav-albums');
    const singlesContainer = document.getElementById('fav-singles-container');
    const albumsContainer = document.getElementById('fav-albums-container');

    if (tab === 'singles') {
        if (btnSingles) btnSingles.classList.add('active');
        if (btnAlbums) btnAlbums.classList.remove('active');
        if (singlesContainer) singlesContainer.classList.remove('hidden');
        if (albumsContainer) albumsContainer.classList.add('hidden');
    } else {
        if (btnSingles) btnSingles.classList.remove('active');
        if (btnAlbums) btnAlbums.classList.add('active');
        if (singlesContainer) singlesContainer.classList.add('hidden');
        if (albumsContainer) albumsContainer.classList.remove('hidden');
    }
    renderFavorites();
}

function renderFavorites() {
    updateFavCounts();

    const listSingles = document.getElementById('fav-singles-list');
    const listAlbums = document.getElementById('fav-albums-list');

    if (listSingles) {
        listSingles.replaceChildren();
        if (favSingles.length === 0) {
            const empty = document.createElement('p');
            empty.className = 'text-[12px] font-semibold text-center mt-6 sub-text';
            empty.append(document.createTextNode('Chưa thả tim bài hát nào.'));
            empty.append(document.createElement('br'));
            const hint = document.createElement('span');
            hint.className = 'text-[11px] opacity-75';
            hint.textContent = 'Bấm biểu tượng trái tim trên iPod để lưu.';
            empty.append(hint);
            listSingles.append(empty);
        } else {
            [...favSingles].reverse().forEach((song) => {
                const src = detectSource(song.yt_url);
                const row = document.createElement('div');
                row.className = 'flex items-center gap-2.5 cursor-pointer p-2 rounded-2xl transition-colors flex-shrink-0 list-item group';
                row.addEventListener('click', () => playFromPanel(song.yt_url, song.title, false));

                const iconWrap = document.createElement('div');
                iconWrap.className = 'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 transition-colors item-icon';
                iconWrap.style.color = '#ef4444';
                iconWrap.style.background = 'rgba(239, 68, 68, 0.1)';
                iconWrap.append(createMaterialIcon('favorite', 'text-[16px]'));

                const textWrap = document.createElement('div');
                textWrap.className = 'flex-grow min-w-0';
                const titleEl = document.createElement('p');
                titleEl.className = 'text-[12px] font-bold truncate w-full transition-colors item-text';
                titleEl.title = song.title || '';
                titleEl.textContent = song.title || '';
                const srcEl = document.createElement('span');
                srcEl.className = `text-[10px] ${src.colorClass} font-semibold`;
                srcEl.textContent = src.name;
                textWrap.append(titleEl, srcEl);

                const delBtn = document.createElement('button');
                delBtn.className = 'w-6 h-6 rounded-full flex items-center justify-center text-slate-400 hover:text-red-500 hover:bg-slate-200 dark:hover:bg-slate-700 transition flex-shrink-0';
                delBtn.title = 'Bỏ thích';
                delBtn.append(createMaterialIcon('close', 'text-[15px]'));
                delBtn.addEventListener('click', (event) => deleteSingleFav(song.yt_url, event));

                row.append(iconWrap, textWrap, delBtn);
                listSingles.append(row);
            });
        }
    }

    if (listAlbums) {
        listAlbums.replaceChildren();
        if (favAlbums.length === 0) {
            const empty = document.createElement('p');
            empty.className = 'text-[12px] font-semibold text-center mt-6 sub-text';
            empty.append(document.createTextNode('Chưa lưu Album nào.'));
            empty.append(document.createElement('br'));
            const hint = document.createElement('span');
            hint.className = 'text-[11px] opacity-75';
            hint.textContent = 'Dán link Playlist/Album hoặc bấm "Lưu DS hiện tại".';
            empty.append(hint);
            listAlbums.append(empty);
        } else {
            [...favAlbums].reverse().forEach((album) => {
                const src = detectSource(album.yt_url);
                const row = document.createElement('div');
                row.className = 'flex items-center gap-2.5 cursor-pointer p-2 rounded-2xl transition-colors flex-shrink-0 list-item group';
                row.addEventListener('click', () => playFromPanel(album.yt_url, album.title, true));

                const iconWrap = document.createElement('div');
                iconWrap.className = 'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 transition-colors item-icon';
                iconWrap.style.color = '#3b82f6';
                iconWrap.style.background = 'rgba(59, 130, 246, 0.1)';
                iconWrap.append(createMaterialIcon('album', 'text-[16px]'));

                const textWrap = document.createElement('div');
                textWrap.className = 'flex-grow min-w-0';
                const titleEl = document.createElement('p');
                titleEl.className = 'text-[12px] font-bold truncate w-full transition-colors item-text';
                titleEl.title = album.title || '';
                titleEl.textContent = album.title || '';
                const srcEl = document.createElement('span');
                srcEl.className = `text-[10px] ${src.colorClass} font-semibold`;
                srcEl.textContent = album.trackCount ? `${src.name} · ${album.trackCount} bài` : src.name;
                textWrap.append(titleEl, srcEl);

                const delBtn = document.createElement('button');
                delBtn.className = 'w-6 h-6 rounded-full flex items-center justify-center text-slate-400 hover:text-red-500 hover:bg-slate-200 dark:hover:bg-slate-700 transition flex-shrink-0';
                delBtn.title = 'Xóa Album';
                delBtn.append(createMaterialIcon('close', 'text-[15px]'));
                delBtn.addEventListener('click', (event) => deleteAlbum(album.yt_url, event));

                row.append(iconWrap, textWrap, delBtn);
                listAlbums.append(row);
            });
        }
    }
}

function playFromPanel(url, title, isAlbum = false) {
    const inputEl = document.getElementById('yt-link');
    if (inputEl) inputEl.value = url;
    if (isAlbum || isPlaylistUrl(url)) {
        processPlaylist(url, true);
    } else {
        processSingleTrack(url, true);
    }
}

// ================= HISTORY =================
function addToHistory(song) {
    historyList = historyList.filter(item => item.yt_url !== song.yt_url);
    historyList.push({
        title: song.title,
        yt_url: song.yt_url,
        thumbnail: song.thumbnail,
        timestamp: Date.now(),
    });
    // Giới hạn tối đa 36 bài
    if (historyList.length > MAX_HISTORY_ITEMS) {
        historyList = historyList.slice(-MAX_HISTORY_ITEMS);
    }
    localStorage.setItem('perryHistory', JSON.stringify(historyList));
    renderHistory();
}

function clearHistory() {
    if (historyList.length === 0) return;
    if (confirm("Bạn có chắc muốn xóa toàn bộ lịch sử nghe nhạc?")) {
        historyList = [];
        localStorage.setItem('perryHistory', JSON.stringify(historyList));
        renderHistory();
    }
}

function deleteFromHistory(url) {
    historyList = historyList.filter(item => item.yt_url !== url);
    localStorage.setItem('perryHistory', JSON.stringify(historyList));
    renderHistory();
}

function renderHistory() {
    const list = document.getElementById('history-list');
    const countEl = document.getElementById('history-count');
    if (countEl) countEl.innerText = historyList.length;

    if (!list) return;
    list.replaceChildren();
    if (historyList.length === 0) {
        const empty = document.createElement('p');
        empty.className = 'text-[12px] font-semibold text-center mt-6 sub-text';
        empty.textContent = 'Lịch sử nghe nhạc đang trống';
        list.append(empty);
        return;
    }

    [...historyList].reverse().forEach((song) => {
        const src = detectSource(song.yt_url);
        const wrapper = document.createElement('div');
        wrapper.className = 'relative overflow-hidden rounded-2xl mb-1 group flex-shrink-0';

        const deleteLayer = document.createElement('div');
        deleteLayer.className = 'absolute inset-y-0 right-0 w-[48px] bg-red-500 rounded-2xl flex items-center justify-center cursor-pointer';
        deleteLayer.append(createMaterialIcon('delete', 'text-white text-[16px]'));
        deleteLayer.addEventListener('click', () => deleteFromHistory(song.yt_url));

        const card = document.createElement('div');
        card.className = 'relative flex items-center gap-2.5 p-2 rounded-2xl cursor-pointer swipe-card z-10 transition-colors list-item';
        card.dataset.url = song.yt_url || '';
        card.dataset.title = song.title || '';

        const iconWrap = document.createElement('div');
        iconWrap.className = 'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 transition-colors item-icon';
        iconWrap.append(createMaterialIcon('history', 'text-[16px]'));

        const textWrap = document.createElement('div');
        textWrap.className = 'flex-grow min-w-0';
        const titleEl = document.createElement('p');
        titleEl.className = 'text-[12px] font-bold truncate w-full pointer-events-none transition-colors item-text';
        titleEl.textContent = song.title || '';
        const srcEl = document.createElement('span');
        srcEl.className = `text-[10px] ${src.colorClass} font-semibold`;
        srcEl.textContent = src.name;
        textWrap.append(titleEl, srcEl);

        card.append(iconWrap, textWrap);
        wrapper.append(deleteLayer, card);
        list.append(wrapper);
    });
    setupSwipeListeners();
}

function setupSwipeListeners() {
    const cards = document.querySelectorAll('.swipe-card');
    cards.forEach(card => {
        let startX = 0, currentX = 0, isDragging = false, didDrag = false;
        card.addEventListener('pointerdown', (e) => {
            startX = e.clientX;
            currentX = 0;
            isDragging = true;
            didDrag = false;
            card.style.transition = 'none';
            card.setPointerCapture(e.pointerId);
        });
        card.addEventListener('pointermove', (e) => {
            if (!isDragging) return;
            currentX = e.clientX - startX;
            if (Math.abs(currentX) > 5) didDrag = true;
            if (currentX < 0) card.style.transform = `translateX(${Math.max(currentX, -100)}px)`;
            else card.style.transform = `translateX(0px)`;
        });
        const handleUp = () => {
            if (!isDragging) return;
            isDragging = false;
            card.style.transition = 'transform 0.2s cubic-bezier(0.25, 0.8, 0.25, 1)';
            if (!didDrag) {
                card.style.transform = `translateX(0px)`;
                document.getElementById('yt-link').value = card.dataset.url;
                processLink(true);
                return;
            }
            if (currentX <= -65) {
                card.style.transform = `translateX(-100%)`;
                setTimeout(() => deleteFromHistory(card.dataset.url), 200);
            } else if (currentX <= -25) {
                card.style.transform = `translateX(-48px)`;
            } else {
                card.style.transform = `translateX(0px)`;
            }
        };
        card.addEventListener('pointerup', handleUp);
        card.addEventListener('pointercancel', handleUp);
    });
}

function updateQueueUI() {
    const queueBadge = document.getElementById('queue-count');
    if (queueBadge) queueBadge.innerText = `${playlist.length}`;
    renderQueue();
}

function renderQueue() {
    const list = document.getElementById('queue-list');
    if (!list) return;
    list.replaceChildren();

    if (playlist.length === 0) {
        const empty = document.createElement('p');
        empty.className = 'text-[12px] font-semibold text-center mt-6 sub-text';
        empty.textContent = 'Hàng đợi đang trống';
        list.append(empty);
        return;
    }

    playlist.forEach((song, index) => {
        const isCurrent = index === currentIndex;
        const statusKey = (song.audio_url || song.status === 'ready') ? 'ready' : song.status;
        const { icon, iconClass, badge } = createQueueStatusBadge(isCurrent, isPlaying, statusKey, index, currentIndex);
        const src = detectSource(song.yt_url);

        const row = document.createElement('div');
        row.className = `flex items-center gap-2.5 p-2 rounded-2xl transition-colors flex-shrink-0 list-item ${isCurrent ? 'active' : ''}`;

        const iconWrap = document.createElement('div');
        iconWrap.className = 'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 transition-colors item-icon cursor-pointer';
        iconWrap.append(createMaterialIcon(icon, `text-[16px] ${iconClass}`));
        iconWrap.addEventListener('click', () => jumpToTrack(index));

        const textWrap = document.createElement('div');
        textWrap.className = 'flex-grow min-w-0 cursor-pointer';
        textWrap.addEventListener('click', () => jumpToTrack(index));

        const titleEl = document.createElement('p');
        titleEl.className = 'text-[12px] font-bold truncate w-full transition-colors item-text';
        titleEl.title = song.title || '';
        titleEl.textContent = `${index + 1}. ${song.title || ''}`;

        const metaRow = document.createElement('div');
        metaRow.className = 'flex items-center gap-2 mt-0.5';
        const srcEl = document.createElement('span');
        srcEl.className = `text-[10px] ${src.colorClass} font-semibold`;
        srcEl.textContent = src.name;
        metaRow.append(srcEl, badge);
        textWrap.append(titleEl, metaRow);

        row.append(iconWrap, textWrap);

        if (index > currentIndex) {
            const removeBtn = document.createElement('button');
            removeBtn.className = 'w-6 h-6 rounded-full flex items-center justify-center text-slate-400 hover:text-red-500 hover:bg-slate-200 dark:hover:bg-slate-700 transition flex-shrink-0';
            removeBtn.append(createMaterialIcon('close', 'text-[15px]'));
            removeBtn.addEventListener('click', () => removeFromQueue(index));
            row.append(removeBtn);
        }

        list.append(row);
    });
}

function jumpToTrack(index) {
    if (index >= 0 && index < playlist.length) {
        playTrackAtIndex(index);
    }
}

function removeFromQueue(index) {
    playlist.splice(index, 1);
    if (currentIndex >= index && currentIndex > 0) {
        currentIndex--;
    }
    saveQueueState();
    updateQueueUI();
}

function clearQueue() {
    if (playlist.length === 0) return;
    if (confirm("Bạn có chắc muốn xóa sạch toàn bộ hàng đợi?")) {
        stopQueueResolver();
        playlist = [];
        currentIndex = -1;
        saveQueueState();
        updateQueueUI();
        songTitle.innerText = "Chưa có bài hát";
        audioPlayer.src = "";
        playStatusIcon.innerText = "stop";
        isPlaying = false;
    }
}


// ================= SEEKING & AUDIO EVENTS =================
function setSeekPosition(e) {
    const activeDuration = _myRole === 'remote' ? _remoteDuration : audioPlayer.duration;
    if (!activeDuration) return 0;
    const rect = progressContainer.getBoundingClientRect();
    let pos = (e.clientX - rect.left) / rect.width;
    return Math.max(0, Math.min(1, pos));
}

let _remoteDuration = 0;
let _hostListenersBound = false;
let _connectedRemotesCount = 0;
let _lastUnmutedVolume = 1;
let _cachedRemoteUrl = '';

progressContainer.addEventListener('pointerdown', (e) => {
    const canSeek = _myRole === 'remote' ? _remoteDuration > 0 : Boolean(audioPlayer.src && audioPlayer.duration);
    if (!canSeek) return;
    isDraggingProgress = true;
    progressBar.style.transition = 'none';
    progressBar.style.width = (setSeekPosition(e) * 100) + '%';
    progressContainer.setPointerCapture(e.pointerId);
});

progressContainer.addEventListener('pointermove', (e) => {
    if (isDraggingProgress) progressBar.style.width = (setSeekPosition(e) * 100) + '%';
});

progressContainer.addEventListener('pointerup', (e) => {
    if (isDraggingProgress) {
        isDraggingProgress = false;
        progressBar.style.transition = 'all 200ms';
        audioPlayer.currentTime = setSeekPosition(e) * audioPlayer.duration;
    }
});

audioPlayer.addEventListener('timeupdate', () => {
    if (audioPlayer.duration && !isDraggingProgress) {
        progressBar.style.width = ((audioPlayer.currentTime / audioPlayer.duration) * 100) + '%';
    }
});

audioPlayer.addEventListener('ended', () => {
    if (isLooping) {
        audioPlayer.currentTime = 0;
        audioPlayer.play();
    } else {
        nextSong();
    }
});

audioPlayer.addEventListener('error', (e) => {
    console.warn("Lỗi audioPlayer:", e, audioPlayer.error);
    if (currentIndex >= 0 && currentIndex < playlist.length) {
        playlist[currentIndex].status = 'failed';
        updateQueueUI();
    }
    if (!isLooping && currentIndex < playlist.length - 1) {
        setTimeout(() => nextSong(), 500);
    } else {
        songTitle.innerText = "Không thể phát bài này";
        playStatusIcon.innerText = "error";
        isPlaying = false;
    }
});


audioPlayer.addEventListener('play', () => {
    isPlaying = true;
    playStatusIcon.innerText = "play_arrow";
});

audioPlayer.addEventListener('pause', () => {
    isPlaying = false;
    playStatusIcon.innerText = "pause";
});

// ================= FULLSCREEN =================
function toggleFullscreen() {
    const elem = document.documentElement;
    const fsIcon = document.getElementById('fs-icon');

    if (!document.fullscreenElement) {
        if (elem.requestFullscreen) elem.requestFullscreen();
        document.body.classList.add('fs-active');
        if (fsIcon) fsIcon.innerText = "fullscreen_exit";
    } else {
        if (document.exitFullscreen) document.exitFullscreen();
        document.body.classList.remove('fs-active');
        closeDrawers();
        if (fsIcon) fsIcon.innerText = "fullscreen";
    }
}

document.addEventListener('fullscreenchange', () => {
    const fsIcon = document.getElementById('fs-icon');
    if (!document.fullscreenElement) {
        document.body.classList.remove('fs-active');
        closeDrawers();
        if (fsIcon) fsIcon.innerText = "fullscreen";
    } else {
        document.body.classList.add('fs-active');
        if (fsIcon) fsIcon.innerText = "fullscreen_exit";
    }
});

// ================= CUSTOM WALLPAPER / BACKGROUND =================
function openBgModal() {
    const modal = document.getElementById('bg-modal');
    modal.classList.remove('opacity-0', 'pointer-events-none');
    modal.classList.add('opacity-100', 'pointer-events-auto');
    modal.firstElementChild.classList.remove('scale-95');
    modal.firstElementChild.classList.add('scale-100');
    refreshBgStatus();
}

function closeBgModal() {
    const modal = document.getElementById('bg-modal');
    modal.classList.add('opacity-0', 'pointer-events-none');
    modal.classList.remove('opacity-100', 'pointer-events-auto');
    modal.firstElementChild.classList.add('scale-95');
    modal.firstElementChild.classList.remove('scale-100');
    const msgEl = document.getElementById('bg-status-msg');
    if (msgEl) msgEl.classList.add('hidden');
}

document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        closeBgModal();
        closeRemoteModal();
    }
});

function renderRemoteInfoModal(data) {
    const pinEl = document.getElementById('remote-pin-display');
    const urlEl = document.getElementById('remote-url-text');
    const qrBox = document.getElementById('remote-qr-box');
    const countEl = document.getElementById('remote-connected-count');

    _cachedRemoteUrl = data.remote_url || '';
    if (pinEl) pinEl.textContent = data.pin || '----';
    if (urlEl) urlEl.textContent = `http://${data.lan_ip}:${data.port}/remote`;
    if (countEl) countEl.textContent = String(data.connected_remotes || 0);

    if (qrBox && data.qr_svg) {
        qrBox.replaceChildren();
        const parser = new DOMParser();
        const doc = parser.parseFromString(data.qr_svg, 'image/svg+xml');
        const svgEl = doc.documentElement;
        if (svgEl && svgEl.tagName.toLowerCase() === 'svg') {
            svgEl.setAttribute('class', 'w-full h-full');
            qrBox.append(document.importNode(svgEl, true));
        }
    }
}

async function loadRemoteInfo() {
    try {
        const res = await fetch('/api/remote/info');
        const data = await res.json();
        if (res.ok && data.status === 'success') {
            renderRemoteInfoModal(data);
        } else {
            showToast(data.message || 'Chỉ mở mã QR được trên máy chủ cục bộ', 'lock', true);
        }
    } catch {
        showToast('Không lấy được mã QR kết nối', 'error', true);
    }
}

async function rotateRemotePin() {
    try {
        const res = await fetch('/api/remote/rotate-pin', { method: 'POST' });
        const data = await res.json();
        if (res.ok && data.status === 'success') {
            renderRemoteInfoModal(data);
            showToast(`Đã đổi mã PIN mới: ${data.pin}`);
        } else {
            showToast(data.message || 'Không thể đổi mã PIN', 'error', true);
        }
    } catch {
        showToast('Lỗi khi đổi mã PIN', 'error', true);
    }
}

async function copyRemoteUrl() {
    if (!_cachedRemoteUrl) return;
    try {
        await navigator.clipboard.writeText(_cachedRemoteUrl);
        showToast('Đã sao chép link điều khiển từ xa');
    } catch {
        showToast(_cachedRemoteUrl);
    }
}

function openRemoteModal() {
    const modal = document.getElementById('remote-modal');
    if (!modal) return;
    modal.classList.remove('opacity-0', 'pointer-events-none');
    modal.classList.add('opacity-100', 'pointer-events-auto');
    modal.firstElementChild.classList.remove('scale-95');
    modal.firstElementChild.classList.add('scale-100');
    loadRemoteInfo();
}

function closeRemoteModal() {
    const modal = document.getElementById('remote-modal');
    if (!modal) return;
    modal.classList.add('opacity-0', 'pointer-events-none');
    modal.classList.remove('opacity-100', 'pointer-events-auto');
    modal.firstElementChild.classList.add('scale-95');
    modal.firstElementChild.classList.remove('scale-100');
}

function showBgStatus(message, isError = false) {
    const msgEl = document.getElementById('bg-status-msg');
    if (!msgEl) return;
    msgEl.innerText = message;
    msgEl.className = isError
        ? "text-xs font-bold text-center py-1.5 px-3 rounded-lg bg-red-100 dark:bg-red-950/60 text-red-600 dark:text-red-400 block"
        : "text-xs font-bold text-center py-1.5 px-3 rounded-lg bg-emerald-100 dark:bg-emerald-950/60 text-emerald-600 dark:text-emerald-400 block";
}

function applyBackground(imageUrl, filename = "Hình nền tùy chỉnh") {
    document.body.style.backgroundImage = `url('${imageUrl}')`;
    document.body.classList.add('has-bg');

    const previewImg = document.getElementById('bg-preview-img');
    const placeholder = document.getElementById('bg-preview-placeholder');
    const nameEl = document.getElementById('bg-current-name');
    const descEl = document.getElementById('bg-current-desc');
    const removeBtn = document.getElementById('btn-remove-bg');

    if (previewImg) {
        previewImg.src = imageUrl;
        previewImg.classList.remove('hidden');
    }
    if (placeholder) placeholder.classList.add('hidden');
    if (nameEl) nameEl.innerText = filename;
    if (descEl) descEl.innerText = "Đang kích hoạt";
    if (removeBtn) removeBtn.classList.remove('hidden');
}

function clearBackground() {
    document.body.style.backgroundImage = '';
    document.body.classList.remove('has-bg');

    const previewImg = document.getElementById('bg-preview-img');
    const placeholder = document.getElementById('bg-preview-placeholder');
    const nameEl = document.getElementById('bg-current-name');
    const descEl = document.getElementById('bg-current-desc');
    const removeBtn = document.getElementById('btn-remove-bg');

    if (previewImg) {
        previewImg.src = '';
        previewImg.classList.add('hidden');
    }
    if (placeholder) placeholder.classList.remove('hidden');
    if (nameEl) nameEl.innerText = "Chưa có hình nền tùy chỉnh";
    if (descEl) descEl.innerText = "Đang dùng nền mặc định";
    if (removeBtn) removeBtn.classList.add('hidden');
}

async function uploadBgFile(file) {
    const validExtensions = ['.jpg', '.jpeg', '.png', '.gif'];
    const fileExt = '.' + file.name.split('.').pop().toLowerCase();
    if (!validExtensions.includes(fileExt)) {
        showBgStatus("Chỉ hỗ trợ định dạng JPEG, JPG, PNG và GIF.", true);
        return;
    }

    if (file.size > 30 * 1024 * 1024) {
        showBgStatus("Dung lượng tệp vượt quá 30MB.", true);
        return;
    }

    showBgStatus("Đang tải ảnh lên...", false);

    const formData = new FormData();
    formData.append('file', file);

    try {
        const response = await fetch('/api/background', {
            method: 'POST',
            body: formData,
        });
        const result = await response.json();

        if (response.ok && result.status === 'success') {
            showBgStatus("Cập nhật hình nền thành công!", false);
            const displayName = (result.data && result.data.filename) ? result.data.filename : file.name;
            applyBackground('/api/background?t=' + Date.now(), displayName);
        } else {
            showBgStatus(result.message || "Tải ảnh thất bại.", true);
        }
    } catch (err) {
        console.error("Lỗi khi tải ảnh nền:", err);
        showBgStatus("Không thể kết nối đến máy chủ.", true);
    }
}

function onFileSelected(event) {
    const file = event.target.files[0];
    if (file) uploadBgFile(file);
    event.target.value = '';
}

async function handleRemoveBg() {
    try {
        const response = await fetch('/api/background', { method: 'DELETE' });
        const result = await response.json();
        if (response.ok && result.status === 'success') {
            clearBackground();
            showBgStatus("Đã xóa hình nền tùy chỉnh.", false);
        } else {
            showBgStatus(result.message || "Không thể xóa hình nền.", true);
        }
    } catch (err) {
        console.error("Lỗi khi xóa ảnh nền:", err);
        showBgStatus("Lỗi kết nối khi xóa hình nền.", true);
    }
}

function onDimSliderChange(val) {
    const dimRatio = (val / 100).toFixed(2);
    document.documentElement.style.setProperty('--bg-overlay', dimRatio);
    const label = document.getElementById('bg-dim-label');
    if (label) label.innerText = `${val}%`;
    localStorage.setItem('perryBgDim', val);
}

function loadSavedDim() {
    const savedDim = localStorage.getItem('perryBgDim') || '55';
    const slider = document.getElementById('bg-dim-slider');
    if (slider) slider.value = savedDim;
    onDimSliderChange(savedDim);
}

function setupBgDropzone() {
    const dropzone = document.getElementById('bg-dropzone');
    if (!dropzone) return;

    ['dragenter', 'dragover'].forEach(eventName => {
        dropzone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            dropzone.classList.add('border-blue-500', 'bg-blue-50/50', 'dark:bg-blue-950/30');
        });
    });

    ['dragleave', 'drop'].forEach(eventName => {
        dropzone.addEventListener(eventName, (e) => {
            e.preventDefault();
            e.stopPropagation();
            dropzone.classList.remove('border-blue-500', 'bg-blue-50/50', 'dark:bg-blue-950/30');
        });
    });

    dropzone.addEventListener('drop', (e) => {
        const files = e.dataTransfer.files;
        if (files && files.length > 0) uploadBgFile(files[0]);
    });
}

async function refreshBgStatus() {
    try {
        const response = await fetch('/api/background/info');
        const result = await response.json();
        if (result.status === 'success' && result.data && result.data.has_background) {
            applyBackground('/api/background?t=' + Date.now(), result.data.filename || "Hình nền tùy chỉnh");
        } else {
            clearBackground();
        }
    } catch (err) {
        console.error("Không thể lấy thông tin hình nền:", err);
    }
}

// ================= WEBSOCKET REMOTE CONTROL SYNC =================
let _ws = null;
let _myRole = null;
let _syncInterval = null;
let _reconnectTimer = null;
const _WS_RECONNECT_BASE_DELAY = 2000;
const _WS_RECONNECT_MAX_DELAY = 15000;
let _wsReconnectDelay = _WS_RECONNECT_BASE_DELAY;

function connectSync() {
    if (_ws && _ws.readyState <= WebSocket.OPEN) return;

    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const isLocalHost = ['127.0.0.1', 'localhost', '::1'].includes(location.hostname);
    const query = isLocalHost ? '?role=host' : '';
    const wsUrl = `${protocol}//${location.host}/ws/sync${query}`;

    try {
        _ws = new WebSocket(wsUrl);
    } catch (err) {
        console.warn('WebSocket connect failed:', err);
        scheduleReconnect();
        return;
    }

    _ws.onopen = () => {
        console.log('[Sync] Connected');
        _wsReconnectDelay = _WS_RECONNECT_BASE_DELAY;
        if (_reconnectTimer) { clearTimeout(_reconnectTimer); _reconnectTimer = null; }
    };

    _ws.onmessage = (event) => {
        let data;
        try { data = JSON.parse(event.data); } catch { return; }

        switch (data.type) {
            case 'role_assigned':
                _myRole = data.payload.role;
                if (typeof data.payload.connectedRemotes === 'number') {
                    _connectedRemotesCount = data.payload.connectedRemotes;
                }
                applyRole(_myRole);
                break;
            case 'remote_count':
                _connectedRemotesCount = Number(data.payload && data.payload.count) || 0;
                updateRoleBadge(_myRole);
                const countEl = document.getElementById('remote-connected-count');
                if (countEl) countEl.textContent = String(_connectedRemotesCount);
                if (_myRole === 'host') broadcastState();
                break;
            case 'state_sync':
                if (_myRole === 'remote') applyRemoteState(data.payload);
                break;
            case 'command':
                if (_myRole === 'host') executeCommand(data.payload);
                break;
            case 'add_link':
                if (_myRole === 'host') executeAddLink(data.payload);
                break;
            case 'host_disconnected':
                if (_myRole === 'remote') {
                    showToast('Máy chủ đã ngắt kết nối', 'cloud_off', true);
                    setTimeout(() => { if (_ws) _ws.close(); connectSync(); }, 1000);
                }
                break;
            case 'toast':
                if (_myRole === 'remote') showToast(data.payload.text, data.payload.icon || 'check_circle', data.payload.isError || false);
                break;
        }
    };

    _ws.onclose = (event) => {
        console.log('[Sync] Disconnected');
        _myRole = null;
        updateRoleBadge(null);
        if (event && event.code === 4001) {
            location.href = '/remote';
            return;
        }
        scheduleReconnect();
    };

    _ws.onerror = () => {
        // onclose will fire after this
    };
}

function scheduleReconnect() {
    if (_reconnectTimer) return;
    const delay = _wsReconnectDelay;
    _wsReconnectDelay = Math.min(_WS_RECONNECT_MAX_DELAY, _wsReconnectDelay * 2);
    _reconnectTimer = setTimeout(() => {
        _reconnectTimer = null;
        connectSync();
    }, delay);
}

function sendSync(msg) {
    if (_ws && _ws.readyState === WebSocket.OPEN) {
        _ws.send(JSON.stringify(msg));
    }
}

function applyRole(role) {
    console.log('[Sync] Role:', role);
    updateRoleBadge(role);

    if (role === 'host') {
        if (_syncInterval) clearInterval(_syncInterval);
        _syncInterval = setInterval(broadcastState, 500);
        if (!_hostListenersBound) {
            _hostListenersBound = true;
            audioPlayer.addEventListener('play', broadcastState);
            audioPlayer.addEventListener('pause', broadcastState);
            audioPlayer.addEventListener('ended', broadcastState);
            audioPlayer.addEventListener('seeked', broadcastState);
            audioPlayer.addEventListener('volumechange', broadcastState);
        }
        broadcastState();
    } else if (role === 'remote') {
        // Remote: mute local audio, override control functions
        audioPlayer.muted = true;
        audioPlayer.pause();
        patchRemoteControls();
    }
}

function broadcastState() {
    if (_myRole !== 'host') return;
    sendSync({
        type: 'state_sync',
        payload: {
            isPlaying: Boolean(audioPlayer.src && !audioPlayer.paused),
            currentIndex,
            currentSong: (currentIndex >= 0 && currentIndex < playlist.length) ? {
                title: playlist[currentIndex].title,
                thumbnail: playlist[currentIndex].thumbnail,
                yt_url: playlist[currentIndex].yt_url,
            } : null,
            volume: audioPlayer.volume,
            isMuted: audioPlayer.muted || audioPlayer.volume === 0,
            progress: (audioPlayer.duration > 0) ? (audioPlayer.currentTime / audioPlayer.duration) : 0,
            duration: audioPlayer.duration || 0,
            currentTime: audioPlayer.currentTime || 0,
            isLooping,
            isDark: isDarkTheme,
            queueLength: playlist.length,
            queue: playlist.map((s, i) => ({
                title: s.title,
                yt_url: s.yt_url,
                thumbnail: s.thumbnail,
                status: s.status || (s.audio_url ? 'ready' : 'pending'),
                isCurrent: i === currentIndex,
            })),
            historyList: historyList.map(h => ({
                title: h.title,
                yt_url: h.yt_url,
                thumbnail: h.thumbnail,
            })),
            favSingles: favSingles.map(f => ({
                title: f.title,
                yt_url: f.yt_url,
                thumbnail: f.thumbnail,
            })),
            favAlbums: favAlbums.map(a => ({
                title: a.title,
                yt_url: a.yt_url,
                thumbnail: a.thumbnail,
                trackCount: a.trackCount,
            })),
        }
    });
}

function applyRemoteState(state) {
    if (!state) return;

    if (state.currentSong) {
        songTitle.innerText = state.currentSong.title || 'Chưa có bài hát';
        albumArt.src = safeMediaSrc(state.currentSong.thumbnail, 'https://via.placeholder.com/150?text=Trống');

        const src = detectSource(state.currentSong.yt_url);
        if (trackSourceTag) {
            trackSourceTag.innerText = src.name;
            trackSourceTag.className = `text-[10px] font-black px-2 py-0.5 rounded-full ${src.colorClass} bg-slate-100 dark:bg-slate-800`;
            trackSourceTag.classList.remove('hidden');
        }
    } else {
        songTitle.innerText = 'Chưa có bài hát';
    }

    // Play status
    isPlaying = state.isPlaying;
    playStatusIcon.innerText = state.isPlaying ? 'play_arrow' : 'pause';

    _remoteDuration = Number(state.duration) || 0;
    if (state.duration > 0 && !isDraggingProgress) {
        progressBar.style.width = (state.progress * 100) + '%';
    }

    // Volume
    volDisplay.innerText = 'VOL: ' + Math.round((state.volume || 0) * 100) + '%';

    // Loop
    isLooping = state.isLooping;
    btnLoop.style.color = isLooping ? (isDarkTheme ? '#60a5fa' : '#2563eb') : '';

    // Theme sync
    if (state.isDark !== isDarkTheme) {
        isDarkTheme = state.isDark;
        applyTheme();
    }

    // Current index
    currentIndex = state.currentIndex;

    // Like button
    if (state.currentSong) {
        const isFav = state.favSingles && state.favSingles.some(f => f.yt_url === state.currentSong.yt_url);
        btnLike.innerText = isFav ? 'favorite' : 'favorite_border';
        btnLike.style.color = isFav ? '#ef4444' : '';
    }

    // Rebuild queue from remote state
    if (state.queue) {
        _remoteQueue = state.queue;
        renderRemoteQueue(state.queue);
    }

    // Rebuild history
    if (state.historyList) {
        _remoteHistory = state.historyList;
        renderRemoteHistory(state.historyList);
    }

    // Rebuild favorites
    if (state.favSingles) {
        _remoteFavSingles = state.favSingles;
    }
    if (state.favAlbums) {
        _remoteFavAlbums = state.favAlbums;
    }
    renderRemoteFavorites();

    // Queue count badge
    const queueBadge = document.getElementById('queue-count');
    if (queueBadge) queueBadge.innerText = state.queueLength || 0;

    const histCount = document.getElementById('history-count');
    if (histCount) histCount.innerText = state.historyList ? state.historyList.length : 0;
}

let _remoteQueue = [];
let _remoteHistory = [];
let _remoteFavSingles = [];
let _remoteFavAlbums = [];

function renderRemoteQueue(queue) {
    const list = document.getElementById('queue-list');
    if (!list) return;
    list.replaceChildren();

    if (queue.length === 0) {
        const empty = document.createElement('p');
        empty.className = 'text-[12px] font-semibold text-center mt-6 sub-text';
        empty.textContent = 'Hàng đợi đang trống';
        list.append(empty);
        return;
    }

    queue.forEach((song, index) => {
        const isCurrent = Boolean(song.isCurrent);
        const { icon, iconClass, badge } = createQueueStatusBadge(isCurrent, isPlaying, song.status, index, currentIndex);
        const src = detectSource(song.yt_url);

        const row = document.createElement('div');
        row.className = `flex items-center gap-2.5 p-2 rounded-2xl transition-colors flex-shrink-0 list-item ${isCurrent ? 'active' : ''}`;

        const iconWrap = document.createElement('div');
        iconWrap.className = 'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 transition-colors item-icon cursor-pointer';
        iconWrap.append(createMaterialIcon(icon, `text-[16px] ${iconClass}`));
        iconWrap.addEventListener('click', () => remoteCmd('jumpToTrack', { index }));

        const textWrap = document.createElement('div');
        textWrap.className = 'flex-grow min-w-0 cursor-pointer';
        textWrap.addEventListener('click', () => remoteCmd('jumpToTrack', { index }));

        const titleEl = document.createElement('p');
        titleEl.className = 'text-[12px] font-bold truncate w-full transition-colors item-text';
        titleEl.title = song.title || '';
        titleEl.textContent = `${index + 1}. ${song.title || ''}`;

        const metaRow = document.createElement('div');
        metaRow.className = 'flex items-center gap-2 mt-0.5';
        const srcEl = document.createElement('span');
        srcEl.className = `text-[10px] ${src.colorClass} font-semibold`;
        srcEl.textContent = src.name;
        metaRow.append(srcEl, badge);
        textWrap.append(titleEl, metaRow);

        row.append(iconWrap, textWrap);

        if (index > currentIndex) {
            const removeBtn = document.createElement('button');
            removeBtn.className = 'w-6 h-6 rounded-full flex items-center justify-center text-slate-400 hover:text-red-500 hover:bg-slate-200 dark:hover:bg-slate-700 transition flex-shrink-0';
            removeBtn.append(createMaterialIcon('close', 'text-[15px]'));
            removeBtn.addEventListener('click', () => remoteCmd('removeFromQueue', { index }));
            row.append(removeBtn);
        }

        list.append(row);
    });
}

function renderRemoteHistory(histList) {
    const list = document.getElementById('history-list');
    if (!list) return;
    list.replaceChildren();

    if (histList.length === 0) {
        const empty = document.createElement('p');
        empty.className = 'text-[12px] font-semibold text-center mt-6 sub-text';
        empty.textContent = 'Lịch sử đang trống';
        list.append(empty);
        return;
    }

    [...histList].reverse().forEach(song => {
        const src = detectSource(song.yt_url);
        const row = document.createElement('div');
        row.className = 'flex items-center gap-2.5 p-2 rounded-2xl cursor-pointer transition-colors flex-shrink-0 list-item';
        row.addEventListener('click', () => remoteAddLink(song.yt_url, true));

        const iconWrap = document.createElement('div');
        iconWrap.className = 'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 transition-colors item-icon';
        iconWrap.append(createMaterialIcon('history', 'text-[16px]'));

        const textWrap = document.createElement('div');
        textWrap.className = 'flex-grow min-w-0';
        const titleEl = document.createElement('p');
        titleEl.className = 'text-[12px] font-bold truncate w-full transition-colors item-text';
        titleEl.textContent = song.title || '';
        const srcEl = document.createElement('span');
        srcEl.className = `text-[10px] ${src.colorClass} font-semibold`;
        srcEl.textContent = src.name;
        textWrap.append(titleEl, srcEl);

        row.append(iconWrap, textWrap);
        list.append(row);
    });
}

function renderRemoteFavorites() {
    updateFavCounts_remote();

    const listSingles = document.getElementById('fav-singles-list');
    const listAlbums = document.getElementById('fav-albums-list');

    if (listSingles) {
        listSingles.replaceChildren();
        if (_remoteFavSingles.length === 0) {
            const empty = document.createElement('p');
            empty.className = 'text-[12px] font-semibold text-center mt-6 sub-text';
            empty.textContent = 'Chưa thả tim bài hát nào.';
            listSingles.append(empty);
        } else {
            [..._remoteFavSingles].reverse().forEach(song => {
                const src = detectSource(song.yt_url);
                const row = document.createElement('div');
                row.className = 'flex items-center gap-2.5 cursor-pointer p-2 rounded-2xl transition-colors flex-shrink-0 list-item';
                row.addEventListener('click', () => remoteAddLink(song.yt_url, true));

                const iconWrap = document.createElement('div');
                iconWrap.className = 'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 item-icon';
                iconWrap.style.color = '#ef4444';
                iconWrap.style.background = 'rgba(239, 68, 68, 0.1)';
                iconWrap.append(createMaterialIcon('favorite', 'text-[16px]'));

                const textWrap = document.createElement('div');
                textWrap.className = 'flex-grow min-w-0';
                const titleEl = document.createElement('p');
                titleEl.className = 'text-[12px] font-bold truncate w-full transition-colors item-text';
                titleEl.textContent = song.title || '';
                const srcEl = document.createElement('span');
                srcEl.className = `text-[10px] ${src.colorClass} font-semibold`;
                srcEl.textContent = src.name;
                textWrap.append(titleEl, srcEl);

                row.append(iconWrap, textWrap);
                listSingles.append(row);
            });
        }
    }

    if (listAlbums) {
        listAlbums.replaceChildren();
        if (_remoteFavAlbums.length === 0) {
            const empty = document.createElement('p');
            empty.className = 'text-[12px] font-semibold text-center mt-6 sub-text';
            empty.textContent = 'Chưa lưu Album nào.';
            listAlbums.append(empty);
        } else {
            [..._remoteFavAlbums].reverse().forEach(album => {
                const src = detectSource(album.yt_url);
                const row = document.createElement('div');
                row.className = 'flex items-center gap-2.5 cursor-pointer p-2 rounded-2xl transition-colors flex-shrink-0 list-item';
                row.addEventListener('click', () => remoteAddLink(album.yt_url, true));

                const iconWrap = document.createElement('div');
                iconWrap.className = 'w-8 h-8 rounded-full flex items-center justify-center flex-shrink-0 item-icon';
                iconWrap.style.color = '#3b82f6';
                iconWrap.style.background = 'rgba(59, 130, 246, 0.1)';
                iconWrap.append(createMaterialIcon('album', 'text-[16px]'));

                const textWrap = document.createElement('div');
                textWrap.className = 'flex-grow min-w-0';
                const titleEl = document.createElement('p');
                titleEl.className = 'text-[12px] font-bold truncate w-full transition-colors item-text';
                titleEl.textContent = album.title || '';
                const srcEl = document.createElement('span');
                srcEl.className = `text-[10px] ${src.colorClass} font-semibold`;
                srcEl.textContent = album.trackCount ? `${src.name} · ${album.trackCount} bài` : src.name;
                textWrap.append(titleEl, srcEl);

                row.append(iconWrap, textWrap);
                listAlbums.append(row);
            });
        }
    }
}

function updateFavCounts_remote() {
    const singlesBadge = document.getElementById('fav-singles-count');
    const albumsBadge = document.getElementById('fav-albums-count');
    if (singlesBadge) singlesBadge.innerText = _remoteFavSingles.length;
    if (albumsBadge) albumsBadge.innerText = _remoteFavAlbums.length;
}

function remoteCmd(action, extra = {}) {
    sendSync({ type: 'command', payload: { action, ...extra } });
}

function remoteAddLink(url, playImmediately) {
    sendSync({ type: 'add_link', payload: { url, playImmediately } });
}

function setAbsoluteVolume(targetVol) {
    const clamped = Math.max(0, Math.min(1, Number(targetVol)));
    if (!Number.isFinite(clamped)) return;
    audioPlayer.muted = clamped === 0;
    audioPlayer.volume = clamped;
    if (clamped > 0) {
        _lastUnmutedVolume = clamped;
    }
    if (volDisplay) volDisplay.innerText = `VOL: ${Math.round(clamped * 100)}%`;
}

function toggleMuteVolume() {
    if (audioPlayer.muted || audioPlayer.volume === 0) {
        const restored = _lastUnmutedVolume > 0 ? _lastUnmutedVolume : 0.7;
        audioPlayer.muted = false;
        audioPlayer.volume = restored;
        if (volDisplay) volDisplay.innerText = `VOL: ${Math.round(restored * 100)}%`;
    } else {
        _lastUnmutedVolume = audioPlayer.volume;
        audioPlayer.muted = true;
        if (volDisplay) volDisplay.innerText = 'VOL: 0%';
    }
}

function executeCommand(payload) {
    const action = payload.action;
    switch (action) {
        case 'togglePlay': togglePlay(); break;
        case 'nextSong': nextSong(); break;
        case 'prevSong': prevSong(); break;
        case 'changeVolume':
            audioPlayer.muted = false;
            changeVolume(payload.amount || 0);
            if (audioPlayer.volume > 0) _lastUnmutedVolume = audioPlayer.volume;
            break;
        case 'setVolume':
            setAbsoluteVolume(payload.volume);
            break;
        case 'toggleMute':
            toggleMuteVolume();
            break;
        case 'seek':
            if (Number.isFinite(audioPlayer.duration) && audioPlayer.duration > 0 && typeof payload.position === 'number') {
                const pos = Math.max(0, Math.min(1, payload.position));
                audioPlayer.currentTime = pos * audioPlayer.duration;
            }
            break;
        case 'seekDelta':
            if (Number.isFinite(audioPlayer.duration) && audioPlayer.duration > 0 && typeof payload.delta === 'number') {
                const nextTime = Math.max(0, Math.min(audioPlayer.duration, audioPlayer.currentTime + payload.delta));
                audioPlayer.currentTime = nextTime;
            }
            break;
        case 'toggleLoop': toggleLoop(); break;
        case 'toggleLike': toggleLike(); break;
        case 'toggleTheme': toggleTheme(); break;
        case 'clearQueue': clearQueue_silent(); break;
        case 'clearHistory': clearHistory_silent(); break;
        case 'jumpToTrack':
            if (typeof payload.index === 'number') playTrackAtIndex(payload.index);
            break;
        case 'removeFromQueue':
            if (typeof payload.index === 'number') removeFromQueue(payload.index);
            break;
    }
    broadcastState();
}

function executeAddLink(payload) {
    if (!payload || !isSafeHttpUrl(payload.url)) return;
    const inputEl = document.getElementById('yt-link');
    if (inputEl) inputEl.value = payload.url.trim();
    processLink(payload.playImmediately !== false);
}

// Silent versions that skip confirm dialogs (for remote commands)
function clearQueue_silent() {
    stopQueueResolver();
    playlist = [];
    currentIndex = -1;
    saveQueueState();
    updateQueueUI();
    songTitle.innerText = 'Chưa có bài hát';
    audioPlayer.src = '';
    playStatusIcon.innerText = 'stop';
    isPlaying = false;
}

function clearHistory_silent() {
    historyList = [];
    localStorage.setItem('perryHistory', JSON.stringify(historyList));
    renderHistory();
}

function patchRemoteControls() {
    // On remote: override button click handlers to send commands instead of local actions
    // The original onclick handlers still exist in the HTML, so we wrap them

    // Override global functions for remote mode
    window._originalTogglePlay = togglePlay;
    window._originalNextSong = nextSong;
    window._originalPrevSong = prevSong;
    window._originalChangeVolume = changeVolume;
    window._originalToggleLoop = toggleLoop;
    window._originalToggleLike = toggleLike;
    window._originalToggleTheme = toggleTheme;
    window._originalClearQueue = clearQueue;
    window._originalClearHistory = clearHistory;

    // Replace with remote versions
    window.togglePlay = () => remoteCmd('togglePlay');
    window.nextSong = () => remoteCmd('nextSong');
    window.prevSong = () => remoteCmd('prevSong');
    window.changeVolume = (amt) => remoteCmd('changeVolume', { amount: amt });
    window.toggleLoop = (userClicked) => { if (userClicked !== false) remoteCmd('toggleLoop'); };
    window.toggleLike = () => remoteCmd('toggleLike');
    window.toggleTheme = () => remoteCmd('toggleTheme');
    window.clearQueue = () => remoteCmd('clearQueue');
    window.clearHistory = () => remoteCmd('clearHistory');
    window.jumpToTrack = (idx) => remoteCmd('jumpToTrack', { index: idx });
    window.removeFromQueue = (idx) => remoteCmd('removeFromQueue', { index: idx });

    window.triggerPlayNow = () => {
        const inputEl = document.getElementById('yt-link');
        const url = normalizeInputUrl(inputEl ? inputEl.value : '');
        if (url) {
            remoteAddLink(url, true);
            if (inputEl) inputEl.value = '';
        }
    };
    window.triggerAddToQueue = () => {
        const inputEl = document.getElementById('yt-link');
        const url = normalizeInputUrl(inputEl ? inputEl.value : '');
        if (url) {
            remoteAddLink(url, false);
            if (inputEl) inputEl.value = '';
        }
    };
    window.processLink = (playImm) => {
        const inputEl = document.getElementById('yt-link');
        const url = normalizeInputUrl(inputEl ? inputEl.value : '');
        if (url) {
            remoteAddLink(url, playImm);
            if (inputEl) inputEl.value = '';
        }
    };

    // Override panel play functions
    window.playFromPanel = (url, title, isAlbum) => remoteAddLink(url, true);

    // Override seeking for remote
    progressContainer.addEventListener('pointerup', (e) => {
        if (isDraggingProgress) {
            const pos = setSeekPosition(e);
            remoteCmd('seek', { position: pos });
        }
    }, true);

    // Show remote indicator
    showToast('Đang điều khiển từ xa', 'cast_connected');
}

function updateRoleBadge(role) {
    let badge = document.getElementById('sync-role-badge');
    if (!badge) {
        badge = document.createElement('div');
        badge.id = 'sync-role-badge';
        badge.className = 'fixed bottom-4 left-4 z-50 px-3 py-1.5 rounded-full text-[11px] font-black flex items-center gap-1.5 shadow-lg transition-all';
        document.body.appendChild(badge);
    }

    if (!role) {
        badge.classList.add('hidden');
        return;
    }

    badge.classList.remove('hidden');
    if (role === 'host') {
        badge.className = 'fixed bottom-4 left-4 z-50 px-3 py-1.5 rounded-full text-[11px] font-black flex items-center gap-1.5 shadow-lg bg-blue-600 text-white cursor-pointer';
        badge.onclick = () => openRemoteModal();
        const suffix = _connectedRemotesCount > 0 ? ` · ${_connectedRemotesCount} đt` : '';
        badge.replaceChildren(
            createMaterialIcon('computer', 'text-[14px]'),
            document.createTextNode(`Host${suffix}`)
        );
    } else {
        badge.className = 'fixed bottom-4 left-4 z-50 px-3 py-1.5 rounded-full text-[11px] font-black flex items-center gap-1.5 shadow-lg bg-emerald-600 text-white';
        badge.onclick = null;
        badge.replaceChildren(
            createMaterialIcon('cast_connected', 'text-[14px]'),
            document.createTextNode('Remote')
        );
    }
}

// ================= BOOTSTRAP INITIALIZATION =================
renderHistory();
setFavTab(activeFavTab);
renderQueue();
restorePlayerState();
loadSavedDim();
setupBgDropzone();
refreshBgStatus();

// Start WebSocket sync
connectSync();
