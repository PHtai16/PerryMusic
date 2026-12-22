const PIN_STORAGE_KEY = 'perryRemotePin';
const RECONNECT_DELAY_MS = 2000;

let ws = null;
let activePin = '';
let reconnectTimer = null;
let isDraggingSeek = false;
let isDraggingVolume = false;
let latestDuration = 0;
let lastVolumeSendAt = 0;
let toastTimer = null;

const pinScreen = document.getElementById('pin-screen');
const remoteApp = document.getElementById('remote-app');
const pinForm = document.getElementById('pin-form');
const pinInput = document.getElementById('pin-input');
const pinError = document.getElementById('pin-error');
const connBadge = document.getElementById('conn-badge');
const artImg = document.getElementById('remote-art');
const titleEl = document.getElementById('remote-title');
const sourceEl = document.getElementById('remote-source');
const seekInput = document.getElementById('remote-seek');
const timeCurEl = document.getElementById('remote-time-cur');
const timeDurEl = document.getElementById('remote-time-dur');
const playIcon = document.getElementById('icon-remote-play');
const loopBtn = document.getElementById('btn-remote-loop');
const likeIcon = document.getElementById('icon-remote-like');
const volumeInput = document.getElementById('remote-volume');
const volText = document.getElementById('remote-vol-text');
const muteIcon = document.getElementById('icon-remote-mute');
const linkInput = document.getElementById('remote-link-input');
const queueCountEl = document.getElementById('remote-queue-count');
const queueListEl = document.getElementById('remote-queue-list');
const toastEl = document.getElementById('remote-toast');

function formatSeconds(sec) {
    if (!Number.isFinite(sec) || sec < 0) return '00:00';
    const total = Math.floor(sec);
    const hours = Math.floor(total / 3600);
    const mins = Math.floor((total % 3600) / 60);
    const rem = total % 60;
    const mm = String(mins).padStart(2, '0');
    const ss = String(rem).padStart(2, '0');
    return hours > 0 ? `${hours}:${mm}:${ss}` : `${mm}:${ss}`;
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

function safeImageUrl(rawUrl) {
    const fallback = 'https://via.placeholder.com/150?text=Music';
    if (typeof rawUrl !== 'string' || !rawUrl.trim()) return fallback;
    const trimmed = rawUrl.trim();
    if (trimmed.startsWith('/')) return trimmed;
    try {
        const parsed = new URL(trimmed);
        return (parsed.protocol === 'http:' || parsed.protocol === 'https:') ? trimmed : fallback;
    } catch {
        return fallback;
    }
}

function detectSourceName(url) {
    if (!url) return 'Music';
    const lower = url.toLowerCase();
    if (lower.includes('spotify.com') || lower.includes('spotify.link') || lower.includes('spoti.fi')) return 'Spotify';
    if (lower.includes('soundcloud.com')) return 'SoundCloud';
    if (lower.includes('bandcamp.com')) return 'Bandcamp';
    if (lower.includes('youtube.com') || lower.includes('youtu.be')) return 'YouTube';
    return 'Audio';
}

function showRemoteToast(message) {
    if (!toastEl) return;
    toastEl.textContent = message;
    toastEl.classList.remove('hidden');
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.add('hidden'), 2400);
}

function setConnectionBadge(label, styleClass) {
    if (!connBadge) return;
    connBadge.textContent = label;
    connBadge.className = `text-[11px] font-black px-3 py-1 rounded-full ${styleClass}`;
}

function showPinError(msg) {
    if (!pinError) return;
    if (!msg) {
        pinError.classList.add('hidden');
        pinError.textContent = '';
        return;
    }
    pinError.textContent = msg;
    pinError.classList.remove('hidden');
}

function showPinScreen(errorMsg = '') {
    pinScreen.classList.remove('hidden');
    remoteApp.classList.add('hidden');
    showPinError(errorMsg);
    if (pinInput) {
        pinInput.value = '';
        pinInput.focus();
    }
}

function showRemoteScreen() {
    pinScreen.classList.add('hidden');
    remoteApp.classList.remove('hidden');
    showPinError('');
}

function sendCommand(action, extra = {}) {
    if (!ws || ws.readyState !== WebSocket.OPEN) {
        showRemoteToast('Chưa kết nối tới máy tính');
        return;
    }
    ws.send(JSON.stringify({ type: 'command', payload: { action, ...extra } }));
}

function sendLink(url, playImmediately) {
    const normalized = normalizeInputUrl(url);
    if (!normalized) {
        showRemoteToast('Vui lòng dán link nhạc hợp lệ');
        return;
    }
    if (!ws || ws.readyState !== WebSocket.OPEN) {
        showRemoteToast('Chưa kết nối tới máy tính');
        return;
    }
    ws.send(JSON.stringify({
        type: 'add_link',
        payload: { url: normalized, playImmediately: Boolean(playImmediately) },
    }));
    showRemoteToast(playImmediately ? 'Đã gửi lệnh phát lên PC' : 'Đã thêm vào hàng đợi PC');
}

function renderQueue(queue, currentIdx) {
    if (!queueListEl) return;
    queueListEl.replaceChildren();
    if (queueCountEl) queueCountEl.textContent = String(queue.length);

    if (queue.length === 0) {
        const empty = document.createElement('p');
        empty.className = 'text-xs text-slate-500 text-center py-4 font-semibold';
        empty.textContent = 'Hàng đợi đang trống';
        queueListEl.append(empty);
        return;
    }

    queue.forEach((song, index) => {
        const isCurrent = Boolean(song.isCurrent) || index === currentIdx;
        const row = document.createElement('div');
        row.className = `flex items-center gap-2.5 p-2.5 rounded-2xl ${isCurrent ? 'bg-blue-600/20 border border-blue-500/40' : 'bg-slate-800/60'}`;

        const mainBtn = document.createElement('button');
        mainBtn.type = 'button';
        mainBtn.className = 'flex-1 min-w-0 text-left flex items-center gap-2.5';
        mainBtn.addEventListener('click', () => sendCommand('jumpToTrack', { index }));

        const numEl = document.createElement('span');
        numEl.className = `text-xs font-black w-5 text-center flex-shrink-0 ${isCurrent ? 'text-blue-400' : 'text-slate-500'}`;
        numEl.textContent = String(index + 1);

        const nameEl = document.createElement('span');
        nameEl.className = `text-xs font-bold truncate ${isCurrent ? 'text-white' : 'text-slate-200'}`;
        nameEl.textContent = song.title || 'Không rõ tên';

        mainBtn.append(numEl, nameEl);
        row.append(mainBtn);

        if (index > currentIdx) {
            const delBtn = document.createElement('button');
            delBtn.type = 'button';
            delBtn.className = 'w-7 h-7 rounded-full flex items-center justify-center text-slate-400 hover:text-red-400 flex-shrink-0';
            const delIcon = document.createElement('span');
            delIcon.className = 'material-symbols-outlined text-[16px]';
            delIcon.textContent = 'close';
            delBtn.append(delIcon);
            delBtn.addEventListener('click', () => sendCommand('removeFromQueue', { index }));
            row.append(delBtn);
        }

        queueListEl.append(row);
    });
}

function applyState(state) {
    if (!state) return;

    if (state.currentSong) {
        titleEl.textContent = state.currentSong.title || 'Chưa có bài hát';
        artImg.src = safeImageUrl(state.currentSong.thumbnail);
        sourceEl.textContent = detectSourceName(state.currentSong.yt_url);
    } else {
        titleEl.textContent = 'Chưa có bài hát';
        sourceEl.textContent = 'Music';
    }

    playIcon.textContent = state.isPlaying ? 'pause' : 'play_arrow';

    latestDuration = Number(state.duration) || 0;
    const currentTime = Number(state.currentTime) || 0;
    if (!isDraggingSeek) {
        const progress = latestDuration > 0 ? Math.max(0, Math.min(1, currentTime / latestDuration)) : 0;
        seekInput.value = String(Math.round(progress * 1000));
        timeCurEl.textContent = formatSeconds(currentTime);
    }
    timeDurEl.textContent = formatSeconds(latestDuration);

    const rawVol = typeof state.volume === 'number' ? Math.max(0, Math.min(1, state.volume)) : 1;
    const isMuted = Boolean(state.isMuted) || rawVol === 0;
    const volPercent = isMuted ? 0 : Math.round(rawVol * 100);
    if (!isDraggingVolume) {
        volumeInput.value = String(volPercent);
        volText.textContent = `${volPercent}%`;
    }
    muteIcon.textContent = isMuted ? 'volume_off' : (volPercent < 50 ? 'volume_down' : 'volume_up');

    loopBtn.className = state.isLooping
        ? 'w-8 h-8 rounded-full bg-blue-600/30 flex items-center justify-center text-blue-400 active:scale-90 transition'
        : 'w-8 h-8 rounded-full bg-slate-800/80 flex items-center justify-center text-slate-400 active:scale-90 transition';

    const isLiked = Boolean(
        state.currentSong &&
        Array.isArray(state.favSingles) &&
        state.favSingles.some((f) => f.yt_url === state.currentSong.yt_url)
    );
    likeIcon.textContent = isLiked ? 'favorite' : 'favorite_border';
    likeIcon.className = isLiked
        ? 'material-symbols-outlined text-[18px] text-red-400'
        : 'material-symbols-outlined text-[18px]';

    if (Array.isArray(state.queue)) {
        renderQueue(state.queue, typeof state.currentIndex === 'number' ? state.currentIndex : -1);
    }
}

function disconnectSocket() {
    if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
    }
    if (ws) {
        ws.onclose = null;
        ws.close();
        ws = null;
    }
}

function connectWithPin(pin) {
    const cleaned = String(pin || '').trim();
    if (!/^\d{4}$/.test(cleaned)) {
        showPinScreen('Mã PIN phải gồm đúng 4 chữ số.');
        return;
    }

    disconnectSocket();
    activePin = cleaned;
    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${location.host}/ws/sync?role=remote&pin=${encodeURIComponent(cleaned)}`;
    setConnectionBadge('Đang kết nối...', 'bg-amber-500/20 text-amber-300');

    const socket = new WebSocket(wsUrl);
    ws = socket;

    socket.onmessage = (event) => {
        let data;
        try {
            data = JSON.parse(event.data);
        } catch {
            return;
        }

        switch (data.type) {
            case 'role_assigned':
                sessionStorage.setItem(PIN_STORAGE_KEY, activePin);
                showRemoteScreen();
                if (data.payload && data.payload.hostConnected) {
                    setConnectionBadge('Đã kết nối PC', 'bg-emerald-500/20 text-emerald-300');
                } else {
                    setConnectionBadge('Chờ PC mở nhạc', 'bg-amber-500/20 text-amber-300');
                }
                break;
            case 'host_connected':
                setConnectionBadge('Đã kết nối PC', 'bg-emerald-500/20 text-emerald-300');
                showRemoteToast('Máy tính đã kết nối');
                break;
            case 'host_disconnected':
                setConnectionBadge('PC đã ngắt kết nối', 'bg-amber-500/20 text-amber-300');
                showRemoteToast('Máy tính đã đóng trình phát');
                break;
            case 'state_sync':
                setConnectionBadge('Đã kết nối PC', 'bg-emerald-500/20 text-emerald-300');
                applyState(data.payload);
                break;
            case 'toast':
                if (data.payload && data.payload.text) {
                    showRemoteToast(data.payload.text);
                }
                break;
        }
    };

    socket.onclose = (event) => {
        if (event.code === 4001) {
            sessionStorage.removeItem(PIN_STORAGE_KEY);
            activePin = '';
            showPinScreen('Mã PIN không đúng hoặc đã được đổi trên máy tính.');
            return;
        }
        setConnectionBadge('Mất kết nối, thử lại...', 'bg-red-500/20 text-red-300');
        if (activePin) {
            reconnectTimer = setTimeout(() => connectWithPin(activePin), RECONNECT_DELAY_MS);
        }
    };

    socket.onerror = () => {
        setConnectionBadge('Lỗi kết nối', 'bg-red-500/20 text-red-300');
    };
}

pinForm.addEventListener('submit', (event) => {
    event.preventDefault();
    connectWithPin(pinInput.value);
});

pinInput.addEventListener('input', () => {
    pinInput.value = pinInput.value.replace(/\D/g, '').slice(0, 4);
    if (pinInput.value.length === 4) {
        connectWithPin(pinInput.value);
    }
});

document.getElementById('btn-logout-pin').addEventListener('click', () => {
    disconnectSocket();
    sessionStorage.removeItem(PIN_STORAGE_KEY);
    activePin = '';
    showPinScreen('');
});

document.getElementById('btn-remote-play').addEventListener('click', () => sendCommand('togglePlay'));
document.getElementById('btn-remote-prev').addEventListener('click', () => sendCommand('prevSong'));
document.getElementById('btn-remote-next').addEventListener('click', () => sendCommand('nextSong'));
document.getElementById('btn-remote-back10').addEventListener('click', () => sendCommand('seekDelta', { delta: -10 }));
document.getElementById('btn-remote-fwd10').addEventListener('click', () => sendCommand('seekDelta', { delta: 10 }));
document.getElementById('btn-remote-loop').addEventListener('click', () => sendCommand('toggleLoop'));
document.getElementById('btn-remote-like').addEventListener('click', () => sendCommand('toggleLike'));
document.getElementById('btn-remote-mute').addEventListener('click', () => sendCommand('toggleMute'));
document.getElementById('btn-remote-voldown').addEventListener('click', () => sendCommand('changeVolume', { amount: -0.1 }));
document.getElementById('btn-remote-volup').addEventListener('click', () => sendCommand('changeVolume', { amount: 0.1 }));
document.getElementById('btn-remote-clearqueue').addEventListener('click', () => sendCommand('clearQueue'));

let lastSeekSendAt = 0;

function commitSeek() {
    const frac = Math.max(0, Math.min(1, Number(seekInput.value) / 1000));
    isDraggingSeek = false;
    sendCommand('seek', { position: frac });
}

function commitVolume() {
    const pct = Math.max(0, Math.min(100, Number(volumeInput.value)));
    isDraggingVolume = false;
    volText.textContent = `${pct}%`;
    sendCommand('setVolume', { volume: pct / 100 });
}

seekInput.addEventListener('pointerdown', () => {
    isDraggingSeek = true;
});
seekInput.addEventListener('touchstart', () => {
    isDraggingSeek = true;
}, { passive: true });
seekInput.addEventListener('input', () => {
    isDraggingSeek = true;
    const frac = Math.max(0, Math.min(1, Number(seekInput.value) / 1000));
    timeCurEl.textContent = formatSeconds(frac * latestDuration);
    const now = Date.now();
    if (now - lastSeekSendAt >= 120) {
        lastSeekSendAt = now;
        sendCommand('seek', { position: frac });
    }
});
seekInput.addEventListener('change', commitSeek);
seekInput.addEventListener('pointerup', () => {
    if (isDraggingSeek) commitSeek();
});
seekInput.addEventListener('touchend', () => {
    if (isDraggingSeek) commitSeek();
});
seekInput.addEventListener('pointercancel', () => {
    isDraggingSeek = false;
});
seekInput.addEventListener('touchcancel', () => {
    isDraggingSeek = false;
});

volumeInput.addEventListener('pointerdown', () => {
    isDraggingVolume = true;
});
volumeInput.addEventListener('touchstart', () => {
    isDraggingVolume = true;
}, { passive: true });
volumeInput.addEventListener('input', () => {
    isDraggingVolume = true;
    const pct = Math.max(0, Math.min(100, Number(volumeInput.value)));
    volText.textContent = `${pct}%`;
    const now = Date.now();
    if (now - lastVolumeSendAt >= 80) {
        lastVolumeSendAt = now;
        sendCommand('setVolume', { volume: pct / 100 });
    }
});
volumeInput.addEventListener('change', commitVolume);
volumeInput.addEventListener('pointerup', () => {
    if (isDraggingVolume) commitVolume();
});
volumeInput.addEventListener('touchend', () => {
    if (isDraggingVolume) commitVolume();
});
volumeInput.addEventListener('pointercancel', () => {
    isDraggingVolume = false;
});
volumeInput.addEventListener('touchcancel', () => {
    isDraggingVolume = false;
});

document.getElementById('btn-remote-playlink').addEventListener('click', () => {
    sendLink(linkInput.value, true);
    linkInput.value = '';
});
document.getElementById('btn-remote-queuelink').addEventListener('click', () => {
    sendLink(linkInput.value, false);
    linkInput.value = '';
});
linkInput.addEventListener('keydown', (event) => {
    if (event.key === 'Enter') {
        event.preventDefault();
        sendLink(linkInput.value, false);
        linkInput.value = '';
    }
});

(function bootstrapRemote() {
    const params = new URLSearchParams(location.search);
    const urlPin = params.get('pin');
    if (urlPin && /^\d{4}$/.test(urlPin)) {
        history.replaceState(null, '', '/remote');
        connectWithPin(urlPin);
        return;
    }
    const savedPin = sessionStorage.getItem(PIN_STORAGE_KEY);
    if (savedPin && /^\d{4}$/.test(savedPin)) {
        connectWithPin(savedPin);
        return;
    }
    showPinScreen('');
})();
