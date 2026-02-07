const socket = io();
const statusDot = document.getElementById('status-dot');
const statusText = document.getElementById('status-text');
const themeToggle = document.getElementById('theme-toggle');

const state = {
    emails: [],
    selectedEmailId: null,
    expandedEmailId: null,
    search: '',
    selectedIds: new Set(),
    currentFolder: 'inbox',
    replyBoxOpen: {},           // { emailId: true/false }
    conversationHistory: {},     // { conversationId: [ { id, sender_name, body_text, received_date, response? }, ... ] }
    pendingReplies: {},          // { emailId: { body, status: 'pending'|'sending'|'error', error?: string } }
    contacts: [],                // Liste des contacts (pour filtre direct)
};

const THEME_KEY = 'MailPilot-theme';

function applyTheme(theme) {
    const body = document.body;
    if (theme === 'dark') {
        body.classList.add('theme-dark');
        if (themeToggle) themeToggle.textContent = 'Mode clair';
    } else {
        body.classList.remove('theme-dark');
        if (themeToggle) themeToggle.textContent = 'Mode sombre';
    }
    updateSettingsThemeDisplay();
}

/** Met à jour l'affichage du thème courant sur la page Paramètres */
function updateSettingsThemeDisplay() {
    const el = document.getElementById('settings-theme-display');
    if (!el) return;
    el.textContent = document.body.classList.contains('theme-dark') ? 'Mode sombre' : 'Mode clair';
}

// Thème initial
(function initTheme() {
    const saved = localStorage.getItem(THEME_KEY) || 'light';
    applyTheme(saved);
})();

if (themeToggle) {
    themeToggle.addEventListener('click', () => {
        const isDark = document.body.classList.contains('theme-dark');
        const next = isDark ? 'light' : 'dark';
        localStorage.setItem(THEME_KEY, next);
        applyTheme(next);
    });
}

// Navigation simple (boutons avec data-page uniquement ; "Nouveau message" ouvre la modale)
document.querySelectorAll('.nav-button').forEach(btn => {
    btn.addEventListener('click', () => {
        const page = btn.getAttribute('data-page');
        if (!page) return;
        document.querySelectorAll('.nav-button').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
        const target = document.getElementById('page-' + page);
        if (target) target.classList.add('active');
        if (page === 'stats') {
            loadStats();
        }
        if (page === 'contacts') {
            loadContacts();
        }
        if (page === 'inbox') {
            state.currentFolder = 'inbox';
            if (refreshBtn) refreshBtn.click();
        }
        if (page === 'sent') {
            state.currentFolder = 'sent';
            loadSentEmails();
        }
        if (page === 'spam') {
            state.currentFolder = 'spam';
            loadSpamEmails();
        }
        if (page === 'trash') {
            state.currentFolder = 'trash';
            loadTrashEmails();
        }
        if (page === 'settings') {
            updateSettingsThemeDisplay();
        }
    });
});

// Modale Nouveau message
const modalNewMessage = document.getElementById('modal-new-message');
const btnNewMessage = document.getElementById('btn-new-message');
const formNewMessage = document.getElementById('form-new-message');
const toggleCc = document.getElementById('toggle-cc');
const toggleBcc = document.getElementById('toggle-bcc');
const groupCc = document.getElementById('group-cc');
const groupBcc = document.getElementById('group-bcc');

/** Charge les contacts si besoin (pour l'autocomplétion du champ À) */
function ensureContactsForNewMessage() {
    if (state.contacts && state.contacts.length > 0) return;
    fetch('/api/contacts?limit=500')
        .then(function (r) { return r.json(); })
        .then(function (data) { state.contacts = data.contacts || []; })
        .catch(function () { state.contacts = []; });
}

function openNewMessageModal() {
    if (modalNewMessage) {
        modalNewMessage.classList.add('is-open');
        modalNewMessage.setAttribute('aria-hidden', 'false');
        if (groupCc) groupCc.hidden = true;
        if (groupBcc) groupBcc.hidden = true;
        if (toggleCc) toggleCc.textContent = 'Ajouter Cc';
        if (toggleBcc) toggleBcc.textContent = 'Ajouter Bcc';
        if (formNewMessage) formNewMessage.reset();
        ensureContactsForNewMessage();
        hideToAutocomplete();
        document.body.style.overflow = 'hidden';
    }
}

function closeNewMessageModal() {
    if (modalNewMessage) {
        modalNewMessage.classList.remove('is-open');
        modalNewMessage.setAttribute('aria-hidden', 'true');
        document.body.style.overflow = '';
    }
}

if (btnNewMessage) {
    btnNewMessage.addEventListener('click', openNewMessageModal);
}

document.querySelectorAll('[data-action="close-new-message-modal"]').forEach(el => {
    el.addEventListener('click', closeNewMessageModal);
});

if (toggleCc) {
    toggleCc.addEventListener('click', function () {
        if (groupCc) {
            const show = groupCc.hidden;
            groupCc.hidden = !show;
            toggleCc.textContent = show ? 'Masquer Cc' : 'Ajouter Cc';
        }
    });
}
if (toggleBcc) {
    toggleBcc.addEventListener('click', function () {
        if (groupBcc) {
            const show = groupBcc.hidden;
            groupBcc.hidden = !show;
            toggleBcc.textContent = show ? 'Masquer Bcc' : 'Ajouter Bcc';
        }
    });
}

document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && modalNewMessage && modalNewMessage.classList.contains('is-open')) {
        var toDrop = document.getElementById('new-msg-to-autocomplete');
        if (toDrop && toDrop.classList.contains('is-open')) {
            hideToAutocomplete();
            e.preventDefault();
            return;
        }
        closeNewMessageModal();
    }
});

/** Filtre les contacts pour l'autocomplétion du champ À (email, nom, entreprise) */
function getContactsForToAutocomplete(term) {
    var list = state.contacts || [];
    if (!term) return list.slice(0, 10);
    var t = term.toLowerCase();
    return list.filter(function (c) {
        var email = (c.email || '').toLowerCase();
        var display = (c.display_name || '').toLowerCase();
        var company = (c.company || '').toLowerCase();
        var first = (c.first_name || '').toLowerCase();
        var last = (c.last_name || '').toLowerCase();
        return email.indexOf(t) !== -1 || display.indexOf(t) !== -1 ||
            company.indexOf(t) !== -1 || first.indexOf(t) !== -1 || last.indexOf(t) !== -1;
    }).slice(0, 10);
}

var toAutocompleteIndex = -1;
var toAutocompleteHideTimer = null;
var TO_AUTOCOMPLETE_MAX = 10;

function hideToAutocomplete() {
    var toInput = document.getElementById('new-msg-to');
    var toDrop = document.getElementById('new-msg-to-autocomplete');
    if (toAutocompleteHideTimer) clearTimeout(toAutocompleteHideTimer);
    toAutocompleteHideTimer = null;
    toAutocompleteIndex = -1;
    if (toDrop) {
        toDrop.classList.remove('is-open');
        toDrop.innerHTML = '';
        toDrop.setAttribute('aria-hidden', 'true');
    }
    if (toInput) toInput.setAttribute('aria-expanded', 'false');
}

function showToAutocomplete(list, selectedIndex) {
    var toInput = document.getElementById('new-msg-to');
    var toDrop = document.getElementById('new-msg-to-autocomplete');
    if (!toDrop || !toInput) return;
    if (selectedIndex < 0) selectedIndex = 0;
    if (selectedIndex >= list.length) selectedIndex = list.length - 1;
    toAutocompleteIndex = list.length ? selectedIndex : -1;
    toDrop.innerHTML = '';
    if (list.length === 0) {
        toDrop.appendChild(document.createElement('div')).className = 'autocomplete-empty';
        toDrop.lastChild.textContent = 'Aucun contact trouvé';
    } else {
        list.forEach(function (c, i) {
            var btn = document.createElement('button');
            btn.type = 'button';
            btn.className = 'autocomplete-item' + (i === toAutocompleteIndex ? ' active' : '');
            btn.setAttribute('role', 'option');
            btn.setAttribute('data-email', c.email || '');
            var primary = (c.display_name || c.first_name || c.last_name || '').trim() || (c.email || '');
            var secondary = c.email || '';
            btn.innerHTML = '<span class="autocomplete-item-primary">' + escapeHtml(primary) + '</span><span class="autocomplete-item-secondary">' + escapeHtml(secondary) + '</span>';
            toDrop.appendChild(btn);
        });
    }
    toDrop.classList.add('is-open');
    toDrop.setAttribute('aria-hidden', 'false');
    toInput.setAttribute('aria-expanded', 'true');
}

function updateToAutocompleteFromInput() {
    var toInput = document.getElementById('new-msg-to');
    var toDrop = document.getElementById('new-msg-to-autocomplete');
    if (!toInput || !toDrop) return;
    var term = toInput.value.trim();
    var list = getContactsForToAutocomplete(term);
    if (list.length === 0 && !term) {
        hideToAutocomplete();
        return;
    }
    showToAutocomplete(list, 0);
}

(function initToAutocomplete() {
    var toInput = document.getElementById('new-msg-to');
    var toDrop = document.getElementById('new-msg-to-autocomplete');
    if (!toInput || !toDrop) return;

    toInput.addEventListener('input', function () {
        if (toAutocompleteHideTimer) clearTimeout(toAutocompleteHideTimer);
        updateToAutocompleteFromInput();
    });

    toInput.addEventListener('focus', function () {
        if (toAutocompleteHideTimer) clearTimeout(toAutocompleteHideTimer);
        updateToAutocompleteFromInput();
    });

    toInput.addEventListener('blur', function () {
        toAutocompleteHideTimer = setTimeout(hideToAutocomplete, 200);
    });

    toInput.addEventListener('keydown', function (e) {
        if (!toDrop.classList.contains('is-open')) return;
        var list = getContactsForToAutocomplete(toInput.value.trim());
        if (e.key === 'ArrowDown') {
            e.preventDefault();
            toAutocompleteIndex = Math.min(toAutocompleteIndex + 1, list.length - 1);
            showToAutocomplete(list, toAutocompleteIndex);
            return;
        }
        if (e.key === 'ArrowUp') {
            e.preventDefault();
            toAutocompleteIndex = Math.max(toAutocompleteIndex - 1, 0);
            showToAutocomplete(list, toAutocompleteIndex);
            return;
        }
        if (e.key === 'Enter' && list.length > 0 && toAutocompleteIndex >= 0 && toAutocompleteIndex < list.length) {
            e.preventDefault();
            toInput.value = list[toAutocompleteIndex].email || '';
            hideToAutocomplete();
            return;
        }
        if (e.key === 'Escape') {
            e.preventDefault();
            hideToAutocomplete();
        }
    });

    toDrop.addEventListener('mousedown', function (e) {
        e.preventDefault();
        var btn = e.target.closest('.autocomplete-item');
        if (btn && btn.getAttribute('data-email')) {
            toInput.value = btn.getAttribute('data-email');
            hideToAutocomplete();
        }
    });
})();

if (formNewMessage) {
    formNewMessage.addEventListener('submit', function (e) {
        e.preventDefault();
        const to = (formNewMessage.querySelector('#new-msg-to') || {}).value || '';
        const cc = (formNewMessage.querySelector('#new-msg-cc') || {}).value || '';
        const bcc = (formNewMessage.querySelector('#new-msg-bcc') || {}).value || '';
        const subject = (formNewMessage.querySelector('#new-msg-subject') || {}).value || '';
        const body = (formNewMessage.querySelector('#new-msg-body') || {}).value || '';
        const sendBtn = formNewMessage.querySelector('#new-msg-send');
        if (sendBtn) {
            sendBtn.disabled = true;
            sendBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Envoi...';
        }
        fetch('/api/emails/send', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ to: to.trim(), cc: cc.trim() || undefined, bcc: bcc.trim() || undefined, subject: subject.trim(), body: body.trim() }),
        })
            .then(function (r) {
                return r.json().then(function (data) {
                    if (!r.ok) throw data;
                    return data;
                });
            })
            .then(function () {
                closeNewMessageModal();
                showToast('Message envoyé. Il est maintenant visible dans Envoyés.', 'success');
                if (state.currentFolder === 'sent') loadSentEmails();
            })
            .catch(function (err) {
                const msg = (err && err.error) ? err.error : 'Erreur lors de l\'envoi.';
                showToast(msg, 'error');
            })
            .finally(function () {
                if (sendBtn) {
                    sendBtn.disabled = false;
                    sendBtn.innerHTML = '<i class="fa-solid fa-paper-plane"></i> Envoyer';
                }
            });
    });
}

// Recherche
const searchInput = document.getElementById('search-input');
if (searchInput) {
    searchInput.addEventListener('input', () => {
        state.search = searchInput.value || '';
        renderEmailList();
    });
}

const searchSentInput = document.getElementById('search-sent-input');
if (searchSentInput) {
    searchSentInput.addEventListener('input', () => {
        state.search = searchSentInput.value || '';
        renderEmailList();
    });
}

const searchSpamInput = document.getElementById('search-spam-input');
if (searchSpamInput) {
    searchSpamInput.addEventListener('input', () => {
        state.search = searchSpamInput.value || '';
        renderEmailList();
    });
}

const searchTrashInput = document.getElementById('search-trash-input');
if (searchTrashInput) {
    searchTrashInput.addEventListener('input', () => {
        state.search = searchTrashInput.value || '';
        renderEmailList();
    });
}

// Socket.IO
socket.on('connect', () => {
    if (statusDot) statusDot.classList.add('connected');
    if (statusText) statusText.textContent = 'Connecté';
});

socket.on('disconnect', () => {
    if (statusDot) statusDot.classList.remove('connected');
    if (statusText) statusText.textContent = 'Déconnecté';
});

socket.on('email_received', (data) => {
    if (!data) return;
    // Sécurité: si le backend envoie un event incomplet, on évite de casser l'UI
    if (typeof data.id !== 'number') {
        // Fallback: on rafraîchit juste le dossier courant
        if (state.currentFolder === 'sent') loadSentEmails();
        else if (state.currentFolder === 'spam') loadSpamEmails();
        else if (state.currentFolder === 'trash') loadTrashEmails();
        else if (refreshBtn) refreshBtn.click();
        return;
    }
    // Ne pollue pas le dossier courant avec des events d'un autre dossier
    const folder = (data.folder || 'inbox').toLowerCase();
    if (folder !== (state.currentFolder || 'inbox')) {
        return;
    }
    addEmailToState(data);
    renderEmailList();
});

socket.on('email_processing', (data) => {
    // À brancher plus tard si tu veux afficher la progression fine
    console.log('Traitement email:', data);
});

socket.on('email_updated', (data) => {
    if (!data || typeof data.id !== 'number') return;
    const email = state.emails.find(e => e.id === data.id);
    if (!email) return;
    if (typeof data.is_read === 'boolean') {
        email.is_read = data.is_read;
    }
    if (typeof data.is_replied === 'boolean') {
        email.is_replied = data.is_replied;
    }
    if (typeof data.is_processed === 'boolean' && data.is_processed) {
        state.emails = state.emails.filter(e => e.id !== data.id);
    }
    renderEmailList();
});

socket.on('email_removed', (data) => {
    if (!data || typeof data.id !== 'number') return;
    state.emails = state.emails.filter(e => e.id !== data.id);
    if (state.selectedEmailId === data.id) state.selectedEmailId = null;
    if (state.expandedEmailId === data.id) state.expandedEmailId = null;
    if (state.selectedIds) state.selectedIds.delete(data.id);
    renderEmailList();
});

socket.on('conversation_updated', (data) => {
    if (!data || typeof data.conversation_id !== 'number') return;
    const convId = data.conversation_id;
    if (state.conversationHistory && state.conversationHistory[convId]) {
        delete state.conversationHistory[convId];
    }
    const expanded = state.emails.find(e => e.id === state.expandedEmailId);
    if (expanded && expanded.conversation_id === convId) {
        fetchConversationHistory(convId, state.expandedEmailId);
    } else {
        renderEmailList();
    }
});

// Emails
const refreshBtn = document.getElementById('refresh-emails');
if (refreshBtn) {
    refreshBtn.addEventListener('click', () => {
        state.currentFolder = 'inbox';
        fetch('/api/emails?folder=inbox')
            .then(r => r.json())
            .then(data => {
                state.emails = data.emails || [];
                state.selectedEmailId = null;
                state.expandedEmailId = null;
                renderEmailList();
            })
            .catch(err => console.error(err));
    });
}

const refreshSentBtn = document.getElementById('refresh-sent');
if (refreshSentBtn) {
    refreshSentBtn.addEventListener('click', () => {
        state.currentFolder = 'sent';
        loadSentEmails();
    });
}

function loadSentEmails() {
    fetch('/api/emails?folder=sent')
        .then(r => r.json())
        .then(data => {
            state.emails = data.emails || [];
            state.selectedEmailId = null;
            state.expandedEmailId = null;
            renderEmailList();
        })
        .catch(err => console.error(err));
}

const refreshSpamBtn = document.getElementById('refresh-spam');
if (refreshSpamBtn) {
    refreshSpamBtn.addEventListener('click', () => {
        state.currentFolder = 'spam';
        loadSpamEmails();
    });
}

const refreshTrashBtn = document.getElementById('refresh-trash');
if (refreshTrashBtn) {
    refreshTrashBtn.addEventListener('click', () => {
        state.currentFolder = 'trash';
        loadTrashEmails();
    });
}

function loadSpamEmails() {
    fetch('/api/emails?folder=spam')
        .then(r => r.json())
        .then(data => {
            state.emails = data.emails || [];
            state.selectedEmailId = null;
            state.expandedEmailId = null;
            renderEmailList();
        })
        .catch(err => console.error(err));
}

function loadTrashEmails() {
    fetch('/api/emails?folder=trash')
        .then(r => r.json())
        .then(data => {
            state.emails = data.emails || [];
            state.selectedEmailId = null;
            state.expandedEmailId = null;
            renderEmailList();
        })
        .catch(err => console.error(err));
}

function addEmailToState(email) {
    if (!email || !email.message_id) return;
    const exists = state.emails.find(e => e.message_id === email.message_id);
    if (!exists) {
        state.emails.unshift(email);
    }
}

/**
 * Échappe du texte pour éviter l'injection HTML dans le rendu.
 * @param {string} input
 * @returns {string}
 */
function escapeHtml(input) {
    return String(input || '')
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
        .replaceAll("'", '&#039;');
}

/**
 * Affiche un toast (info / succès / erreur).
 * @param {string} message
 * @param {'info'|'success'|'error'} type
 */
function showToast(message, type) {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const el = document.createElement('div');
    let cls = 'toast';
    if (type === 'success') cls += ' toast-success';
    else if (type === 'error') cls += ' toast-error';
    el.className = cls;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
        el.classList.add('toast-hide');
    }, 3000);
    setTimeout(() => {
        if (el.parentNode) {
            el.parentNode.removeChild(el);
        }
    }, 3400);
}

/**
 * Parse une date ISO renvoyée par le serveur.
 * Le backend envoie l'heure Europe/Paris (naive, ex. "2026-01-29T18:14:38") pour les dates
 * créées par l'app ; les dates avec offset ou "Z" sont laissées telles quelles.
 * Sans timezone, le navigateur interprète en heure locale (correct pour Paris).
 * @param {string} iso
 * @returns {Date|null}
 */
function parseUtcDate(iso) {
    if (!iso) return null;
    const s = String(iso).trim();
    if (!s) return null;
    return new Date(s);
}

/**
 * Formatte une date en \"il y a X\" simple (fr).
 * @param {string} iso
 * @returns {string}
 */
function formatRelativeTime(iso) {
    if (!iso) return '';
    const d = parseUtcDate(iso);
    if (!d || isNaN(d.getTime())) return '';
    const diffMs = Date.now() - d.getTime();
    const sec = Math.floor(diffMs / 1000);
    if (sec < 45) return "à l'instant";
    const min = Math.floor(sec / 60);
    if (min < 60) return 'il y a ' + min + ' min';
    const h = Math.floor(min / 60);
    if (h < 24) return 'il y a ' + h + ' h';
    const j = Math.floor(h / 24);
    if (j === 1) return 'hier';
    if (j < 7) return 'il y a ' + j + ' j';
    const sem = Math.floor(j / 7);
    if (sem < 4) return 'il y a ' + sem + ' sem';
    const mois = Math.floor(j / 30);
    if (mois < 12) return 'il y a ' + mois + ' mois';
    const ans = Math.floor(j / 365);
    return 'il y a ' + ans + ' an' + (ans > 1 ? 's' : '');
}

function renderEmailList() {
    let listId = 'email-list';
    if (state.currentFolder === 'sent') listId = 'sent-list';
    else if (state.currentFolder === 'spam') listId = 'spam-list';
    else if (state.currentFolder === 'trash') listId = 'trash-list';
    const list = document.getElementById(listId);
    if (!list) return;
    list.innerHTML = '';
    const term = (state.search || '').toLowerCase();
    const emails = term
        ? state.emails.filter(e => {
              const from = (e.sender_name || e.sender_email || '').toLowerCase();
              const subj = (e.subject || '').toLowerCase();
              return from.includes(term) || subj.includes(term);
          })
        : state.emails;

    if (!emails.length) {
        list.innerHTML = '<p style="color:#6b7280;text-align:center;padding:20px;">Aucun email pour le moment</p>';
        return;
    }
    emails.forEach(email => {
        const isUnread = !email.is_read;
        const isExpanded = state.expandedEmailId === email.id;
        const isSelected = state.selectedIds && state.selectedIds.has(email.id);
        const item = document.createElement('div');
        item.className = 'email-item' +
            (isUnread ? ' unread' : '') +
            ((state.selectedEmailId === email.id || isSelected) ? ' selected' : '');
        item.dataset.id = email.id;
        const dateRel = formatRelativeTime(email.received_date);
        const from = escapeHtml(email.sender_name || email.sender_email);
        const subject = escapeHtml(email.subject || 'Sans objet');
        const body = escapeHtml(email.body_text || '');
        // Plus d'affichage du bloc "Réponse envoyée" : seul le message "Vous (envoyé par vous)" dans le fil suffit
        const responseHtml = '';

        // Réponse en attente (pending/sending/error)
        const pendingReply = state.pendingReplies && state.pendingReplies[email.id];
        let pendingReplyHtml = '';
        if (pendingReply) {
            const pendingBody = escapeHtml(pendingReply.body || '');
            const pendingClass = pendingReply.status === 'error' ? 'reply-sent-error' : 
                                 pendingReply.status === 'sending' ? 'reply-sent-sending' : 
                                 'reply-sent-pending';
            const pendingLabel = pendingReply.status === 'error' ? 'Erreur d\'envoi' :
                                 pendingReply.status === 'sending' ? 'Envoi en cours...' :
                                 'En attente d\'envoi...';
            pendingReplyHtml = `
                <div class="reply-sent ${pendingClass}">
                    <div class="reply-sent-head">
                        <span>${pendingLabel}</span>
                        ${pendingReply.status === 'error' && pendingReply.error ? `<span class="reply-error-msg">${escapeHtml(pendingReply.error)}</span>` : ''}
                    </div>
                    <div class="reply-sent-body">${pendingBody}</div>
                </div>
            `;
        }

        // Historique complet de la conversation (si chargé)
        const history = email.conversation_id && state.conversationHistory && state.conversationHistory[email.conversation_id];
        let conversationBodyHtml = '';
        if (history && history.length > 0) {
            conversationBodyHtml = history.map(msg => {
                const isSentByMe = (msg.folder || '').toLowerCase() === 'sent';
                const msgFrom = isSentByMe ? 'Vous' : escapeHtml(msg.sender_name || msg.sender_email || '');
                const msgDate = msg.received_date ? (parseUtcDate(msg.received_date) || { toLocaleString: () => '' }).toLocaleString('fr-FR') : '';
                const msgBody = escapeHtml(msg.body_text || '');
                const sentClass = isSentByMe ? ' conversation-message-sent' : '';
                return `
                    <div class="conversation-message${sentClass}">
                        <div class="conversation-message-header">
                            <span class="conversation-message-from">${msgFrom}${isSentByMe ? ' <span class="conversation-message-sent-label">(envoyé par vous)</span>' : ''}</span>
                            <span class="conversation-message-date">${msgDate}</span>
                        </div>
                        <div class="conversation-message-body">${msgBody}</div>
                    </div>
                `;
            }).join('');
            // Ajouter la réponse pending à la fin de l'historique si elle existe
            if (pendingReplyHtml) {
                conversationBodyHtml += `<div class="conversation-message">${pendingReplyHtml}</div>`;
            }
        } else {
            conversationBodyHtml = `<div class="email-body">${body}</div>${pendingReplyHtml}${responseHtml}`;
        }
        let osintHtml = '';
        const osint = email.osint || email.osint_data;
        if (osint && (osint.sources || osint.social_profiles || osint.breach_data)) {
            const sources = Array.isArray(osint.sources) ? osint.sources.length : 0;
            const profiles = osint.social_profiles ? Object.keys(osint.social_profiles).length : 0;
            const breaches = osint.breach_data && osint.breach_data.breaches ? osint.breach_data.breaches.length : 0;
            const parts = [];
            if (profiles) parts.push(`${profiles} profils trouvés`);
            if (breaches) parts.push(`${breaches} services compromis`);
            const summary = parts.join(' · ') || 'Aucun signal fort détecté';
            osintHtml = `
                <div class="osint-banner">
                    <div class="osint-header">
                        <span class="osint-title">
                            <i class="fa-solid fa-user-secret"></i>
                            Profil OSINT
                        </span>
                        <span class="osint-badge">${sources || 0} source(s)</span>
                    </div>
                    <div class="osint-body">${escapeHtml(summary)}</div>
                </div>
            `;
        }

        // Label de classification (humain/robot, commercial, entreprise)
        let classificationLabel = '';
        const cls = email.classification;
        if (cls) {
            const labels = [];
            if (cls.sender_type === 'robot') {
                labels.push('<span class="classification-badge badge-robot"><i class="fa-solid fa-robot"></i> Robot</span>');
            } else if (cls.sender_type === 'human') {
                labels.push('<span class="classification-badge badge-human"><i class="fa-solid fa-user"></i> Humain</span>');
            }
            if (cls.is_commercial) {
                labels.push('<span class="classification-badge badge-commercial"><i class="fa-solid fa-tag"></i> Commercial</span>');
            }
            if (cls.company_name) {
                labels.push('<span class="classification-badge badge-company"><i class="fa-solid fa-building"></i> ' + escapeHtml(cls.company_name) + '</span>');
            }
            if (labels.length > 0) {
                classificationLabel = '<div class="email-classification-labels">' + labels.join('') + '</div>';
            }
        }

        // Badge de tracking lu/non lu pour les emails envoyés avec tracking
        let trackingBadgeHtml = '';
        if (email.response && email.response.tracking_token) {
            const opens = (email.response.tracking && email.response.tracking.opens) || 0;
            if (opens > 0) {
                trackingBadgeHtml = '<span class="tracking-badge tracking-badge-read" title="Email lu par le destinataire"><i class="fa-solid fa-eye"></i> Lu</span>';
            } else {
                trackingBadgeHtml = '<span class="tracking-badge tracking-badge-unread" title="Email non lu"><i class="fa-regular fa-eye-slash"></i> Non lu</span>';
            }
        }
        // Stats de tracking (ouvertures, clics) si une réponse a été envoyée avec tracking
        let trackingHtml = '';
        if (email.response && email.response.tracking) {
            const opens = email.response.tracking.opens || 0;
            const clicks = email.response.tracking.clicks || 0;
            if (opens > 0 || clicks > 0) {
                const parts = [];
                if (opens > 0) parts.push(opens + ' ouverture(s)');
                if (clicks > 0) parts.push(clicks + ' clic(s)');
                trackingHtml = `<div class="email-tracking-stats"><i class="fa-solid fa-chart-simple"></i> ${parts.join(', ')}</div>`;
            }
        }
        // Vérifier si la boîte de réponse est ouverte pour cet email
        const replyBoxOpen = state.replyBoxOpen && state.replyBoxOpen[email.id];
        
        item.innerHTML = `
            <div class="email-actions">
                <button class="icon-btn" data-action="read" title="Marquer comme lu"><i class="fa-solid fa-envelope-open"></i></button>
                <button class="icon-btn" data-action="unread" title="Marquer comme non lu"><i class="fa-solid fa-envelope"></i></button>
                <button class="icon-btn" data-action="archive" title="Archiver"><i class="fa-solid fa-box-archive"></i></button>
                <button class="icon-btn" data-action="delete" title="Supprimer"><i class="fa-solid fa-trash"></i></button>
            </div>
            <div class="email-top">
                <div class="email-left">
                    <div class="email-select">
                        <label class="checkbox">
                            <input type="checkbox" data-select="${email.id}" ${isSelected ? 'checked' : ''}>
                            <span class="checkbox-box"></span>
                        </label>
                    </div>
                    <div class="email-avatar">${getInitials(email.sender_name || email.sender_email)}</div>
                    <div class="email-from">${from}</div>
                    ${classificationLabel}
                    <div class="email-subject">${subject}</div>
                </div>
                <div class="email-meta">
                    ${trackingBadgeHtml}
                    <span>${dateRel}</span>
                </div>
            </div>
            ${isExpanded ? `
                ${osintHtml}
                <div class="conversation-thread">${conversationBodyHtml}</div>
                ${trackingHtml}
                ${replyBoxOpen ? `
                    <div class="reply-box" data-email-id="${email.id}">
                        <div class="reply-recipient">
                            <i class="fa-solid fa-reply"></i>
                            <span>A : <strong>${escapeHtml(email.sender_name || email.sender_email)}</strong></span>
                        </div>
                        <textarea class="reply-textarea" placeholder="Ecrivez votre reponse..." data-reply="${email.id}">${(state.pendingReplies && state.pendingReplies[email.id] && state.pendingReplies[email.id].status === 'error' && state.pendingReplies[email.id].body) ? escapeHtml(state.pendingReplies[email.id].body) : ''}</textarea>
                        <div class="reply-toolbar">
                            <div class="reply-toolbar-left">
                                <button class="toolbar-btn" title="Formatage" disabled><i class="fa-solid fa-bold"></i></button>
                                <button class="toolbar-btn" title="Piece jointe" disabled><i class="fa-solid fa-paperclip"></i></button>
                                <button class="toolbar-btn" title="Lien" disabled><i class="fa-solid fa-link"></i></button>
                                <button class="toolbar-btn" title="Emoji" disabled><i class="fa-regular fa-face-smile"></i></button>
                            </div>
                            <div class="reply-toolbar-right">
                                <button class="toolbar-btn" data-action="close-reply" data-id="${email.id}" title="Annuler">
                                    <i class="fa-solid fa-xmark"></i>
                                </button>
                                <button class="primary-btn" data-action="send-reply" data-id="${email.id}">
                                    <i class="fa-solid fa-paper-plane"></i>
                                    Envoyer
                                </button>
                            </div>
                        </div>
                    </div>
                ` : `
                    <button class="reply-trigger" data-action="open-reply" data-id="${email.id}">
                        <i class="fa-solid fa-reply"></i>
                        Repondre
                    </button>
                `}
            ` : ''}
        `;
        item.addEventListener('click', (e) => {
            const target = e.target;
            // Ne jamais fermer l'email quand on interagit avec le contenu ouvert
            // (ex: cliquer dans la zone de réponse, scroller le message, etc.)
            const inExpandedArea = target.closest && (
                target.closest('.reply-box') ||
                target.closest('.reply-sent') ||
                target.closest('.reply-trigger') ||
                target.closest('.email-body') ||
                target.closest('.osint-banner')
            );
            if (inExpandedArea) {
                // Mais gérer quand même les actions (send-reply, close-reply, etc.)
                const actionBtn = target.closest ? target.closest('[data-action]') : null;
                if (actionBtn) {
                    e.stopPropagation();
                    const action = actionBtn.getAttribute('data-action');
                    const id = parseInt(actionBtn.getAttribute('data-id'), 10) || email.id;
                    handleRowAction(action, id);
                }
                return;
            }
            const actionBtn = target.closest ? target.closest('[data-action]') : null;
            if (actionBtn) {
                e.stopPropagation();
                const action = actionBtn.getAttribute('data-action');
                handleRowAction(action, email.id);
                return;
            }
            const selectInput = target.closest ? target.closest('input[type="checkbox"][data-select]') : null;
            if (selectInput) {
                e.stopPropagation();
                const checked = !!selectInput.checked;
                toggleSelect(email.id, checked);
                return;
            }
            const alreadyExpanded = state.expandedEmailId === email.id;
            const previousExpandedId = state.expandedEmailId;
            state.expandedEmailId = alreadyExpanded ? null : email.id;
            state.selectedEmailId = alreadyExpanded ? null : email.id;
            // En changeant de conversation, fermer le carrousel et remettre la boîte de réponse comme avant
            if (previousExpandedId != null && state.replyBoxOpen) {
                state.replyBoxOpen[previousExpandedId] = false;
            }
            if (isUnread) {
                // Optimiste: marque comme lu localement
                email.is_read = true;
                markRead(email.id, true, false);
            }
            if (!alreadyExpanded) {
                fetchEmailDetail(email.id);
                if (email.conversation_id) {
                    fetchConversationHistory(email.conversation_id, email.id);
                }
            }
            renderEmailList();

            // Quand on ouvre un mail, on cale le scroll "général" sur lui
            if (!alreadyExpanded) {
                setTimeout(() => {
                    const row = document.querySelector('.email-item[data-id="' + email.id + '"]');
                    if (row && row.scrollIntoView) {
                        row.scrollIntoView({ behavior: 'smooth', block: 'start' });
                    }
                }, 0);
            }
        });
        list.appendChild(item);
    });
}

/**
 * Récupère le détail d'un email (inclut la réponse si elle existe).
 * @param {number} id
 */
function fetchEmailDetail(id) {
    const email = state.emails.find(e => e.id === id);
    if (!email) return;
    if (email._detailLoaded) return;
    email._detailLoaded = true;

    fetch('/api/emails/' + id)
        .then(r => r.json())
        .then(data => {
            if (!data || data.error) return;
            email.body_text = data.body_text || email.body_text;
            email.is_read = typeof data.is_read === 'boolean' ? data.is_read : email.is_read;
            if (data.conversation_id != null) email.conversation_id = data.conversation_id;
            if (data.osint && data.osint.data) {
                email.osint = data.osint.data;
            } else if (data.osint_data) {
                email.osint = data.osint_data;
            }
            if (data.response) {
                email.response = {
                    id: data.response.id,
                    subject: data.response.subject,
                    body: data.response.body,
                    is_sent: data.response.is_sent,
                    sent_date: data.response.sent_date,
                    tracking_token: data.response.tracking_token || null,
                    tracking: data.response.tracking || null,
                };
            }
            if (data.classification) email.classification = data.classification;
            if (state.expandedEmailId === id) {
                if (email.conversation_id) {
                    fetchConversationHistory(email.conversation_id, id);
                } else {
                    renderEmailList();
                }
            }
        })
        .catch(err => console.error(err));
}

/**
 * Charge l'historique complet d'une conversation et met à jour l'affichage.
 * @param {number} conversationId
 * @param {number} expandedEmailId - email actuellement ouvert (pour rerender)
 */
function fetchConversationHistory(conversationId, expandedEmailId) {
    if (state.conversationHistory[conversationId]) {
        if (state.expandedEmailId === expandedEmailId) renderEmailList();
        return;
    }
    fetch('/api/conversations/' + conversationId + '?limit=100')
        .then(r => r.json())
        .then(data => {
            if (!data || !data.history) return;
            state.conversationHistory[conversationId] = data.history;
            if (state.expandedEmailId === expandedEmailId) renderEmailList();
        })
        .catch(err => console.error(err));
}

/**
 * Gère les actions sur une ligne (hover actions).
 * @param {string} action
 * @param {number} id
 */
function handleRowAction(action, id) {
    if (!action || !id) return;
    if (action === 'read') {
        markRead(id, true);
        return;
    }
    if (action === 'unread') {
        markRead(id, false);
        return;
    }
    if (action === 'archive') {
        archiveEmail(id);
        return;
    }
    if (action === 'delete') {
        deleteEmail(id);
        return;
    }
    if (action === 'send-reply') {
        sendReply(id);
        return;
    }
    if (action === 'open-reply') {
        openReplyBox(id);
        return;
    }
    if (action === 'close-reply') {
        closeReplyBox(id);
        return;
    }
}

/**
 * Ouvre la boîte de réponse pour un email.
 * @param {number} emailId
 */
function openReplyBox(emailId) {
    if (!state.replyBoxOpen) state.replyBoxOpen = {};
    state.replyBoxOpen[emailId] = true;
    renderEmailList();
    setTimeout(() => {
        const textarea = document.querySelector(`textarea.reply-textarea[data-reply="${emailId}"]`);
        if (textarea) textarea.focus();
    }, 50);
}

/**
 * Ferme la boîte de réponse pour un email.
 * @param {number} emailId
 */
function closeReplyBox(emailId) {
    if (!state.replyBoxOpen) state.replyBoxOpen = {};
    state.replyBoxOpen[emailId] = false;
    renderEmailList();
}

/**
 * Bascule la sélection d'un email dans l'état.
 * @param {number} id
 * @param {boolean} checked
 */
function toggleSelect(id, checked) {
    if (!state.selectedIds) {
        state.selectedIds = new Set();
    }
    if (checked) {
        state.selectedIds.add(id);
    } else {
        state.selectedIds.delete(id);
    }
}

/**
 * Calcule les initiales à partir du nom ou de l'email.
 * @param {string} value
 * @returns {string}
 */
function getInitials(value) {
    if (!value) return '?';
    const v = value.trim();
    // Si c'est un email
    if (v.includes('@')) {
        const before = v.split('@')[0];
        if (!before) return '?';
        const parts = before.split(/[._\- ]+/).filter(Boolean);
        if (parts.length === 1) {
            return parts[0].slice(0, 2).toUpperCase();
        }
        return (parts[0][0] + parts[1][0]).toUpperCase();
    }
    // Sinon, un nom
    const parts = v.split(' ').filter(Boolean);
    if (parts.length === 1) {
        return parts[0].slice(0, 2).toUpperCase();
    }
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

// Stats - instances globales des graphiques pour les detruire avant recreation
let chartActivity = null;
let chartDistribution = null;

/**
 * Charge et affiche les statistiques completes avec graphiques.
 */
function loadStats() {
    fetch('/api/stats')
        .then(r => r.json())
        .then(data => {
            if (!data || data.error) {
                console.error('Erreur chargement stats:', data);
                return;
            }
            
            const totals = data.totals || {};
            const tracking = data.tracking || {};
            const activity = data.activity_7days || [];
            const topSenders = data.top_senders || [];
            const distribution = data.distribution || {};
            
            // Cartes principales
            const statTotal = document.getElementById('stat-total-emails');
            const statTotalSub = document.getElementById('stat-total-emails-sub');
            if (statTotal) statTotal.textContent = totals.received || 0;
            if (statTotalSub) statTotalSub.textContent = (totals.unreplied || 0) + ' sans reponse';
            
            const statSent = document.getElementById('stat-sent-emails');
            const statSentSub = document.getElementById('stat-sent-emails-sub');
            if (statSent) statSent.textContent = totals.sent || 0;
            if (statSentSub) statSentSub.textContent = 'Emails envoyes';
            
            const statConv = document.getElementById('stat-conversations');
            const statConvSub = document.getElementById('stat-conversations-sub');
            if (statConv) statConv.textContent = totals.conversations || 0;
            if (statConvSub) statConvSub.textContent = (totals.conversations_active || 0) + ' actives';
            
            const statPending = document.getElementById('stat-pending-responses');
            const statPendingSub = document.getElementById('stat-pending-responses-sub');
            if (statPending) statPending.textContent = totals.pending || 0;
            if (statPendingSub) statPendingSub.textContent = totals.pending ? 'A valider' : 'Aucune';
            
            // Stats tracking
            const openRate = tracking.open_rate || 0;
            const clickRate = tracking.click_rate || 0;
            
            const elOpenRate = document.getElementById('stat-open-rate');
            if (elOpenRate) elOpenRate.textContent = openRate + '%';
            
            const elOpenedCount = document.getElementById('stat-opened-count');
            if (elOpenedCount) elOpenedCount.textContent = tracking.opened_count || 0;
            
            const elTrackedTotal = document.getElementById('stat-tracked-total');
            if (elTrackedTotal) elTrackedTotal.textContent = tracking.tracked_total || 0;
            
            const elOpenProgress = document.getElementById('stat-open-progress');
            if (elOpenProgress) elOpenProgress.style.width = Math.min(openRate, 100) + '%';
            
            const elClickRate = document.getElementById('stat-click-rate');
            if (elClickRate) elClickRate.textContent = clickRate + '%';
            
            const elClickedCount = document.getElementById('stat-clicked-count');
            if (elClickedCount) elClickedCount.textContent = tracking.clicked_count || 0;
            
            const elOpenedForClick = document.getElementById('stat-opened-for-click');
            if (elOpenedForClick) elOpenedForClick.textContent = tracking.opened_count || 0;
            
            const elClickProgress = document.getElementById('stat-click-progress');
            if (elClickProgress) elClickProgress.style.width = Math.min(clickRate, 100) + '%';
            
            // Graphique activite 7 jours
            renderActivityChart(activity);
            
            // Graphique repartition
            renderDistributionChart(distribution);
            
            // Top expediteurs
            renderTopSenders(topSenders);
        })
        .catch(err => {
            console.error('Erreur stats:', err);
        });
}

/**
 * Affiche le graphique d'activite sur 7 jours (barres empilees).
 * @param {Array} activity - Tableau des donnees par jour
 */
function renderActivityChart(activity) {
    const canvas = document.getElementById('chart-activity');
    if (!canvas) return;
    
    // Detruire le graphique existant s'il existe
    if (chartActivity) {
        chartActivity.destroy();
        chartActivity = null;
    }
    
    const ctx = canvas.getContext('2d');
    const labels = activity.map(d => d.date);
    const received = activity.map(d => d.received);
    const sent = activity.map(d => d.sent);
    
    const isDark = document.body.classList.contains('theme-dark');
    const gridColor = isDark ? 'rgba(255,255,255,0.08)' : 'rgba(0,0,0,0.06)';
    const textColor = isDark ? '#94a3b8' : '#6b7280';
    
    chartActivity = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [
                {
                    label: 'Recus',
                    data: received,
                    backgroundColor: isDark ? 'rgba(59, 130, 246, 0.7)' : 'rgba(59, 130, 246, 0.8)',
                    borderRadius: 4,
                },
                {
                    label: 'Envoyes',
                    data: sent,
                    backgroundColor: isDark ? 'rgba(34, 197, 94, 0.7)' : 'rgba(34, 197, 94, 0.8)',
                    borderRadius: 4,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'top',
                    align: 'end',
                    labels: {
                        color: textColor,
                        usePointStyle: true,
                        pointStyle: 'circle',
                        padding: 16,
                        font: { size: 12 },
                    },
                },
            },
            scales: {
                x: {
                    grid: { display: false },
                    ticks: { color: textColor, font: { size: 11 } },
                },
                y: {
                    beginAtZero: true,
                    grid: { color: gridColor },
                    ticks: { color: textColor, font: { size: 11 }, stepSize: 1 },
                },
            },
        },
    });
}

/**
 * Affiche le graphique de repartition (camembert).
 * @param {Object} distribution - Donnees de repartition
 */
function renderDistributionChart(distribution) {
    const canvas = document.getElementById('chart-distribution');
    if (!canvas) return;
    
    // Detruire le graphique existant s'il existe
    if (chartDistribution) {
        chartDistribution.destroy();
        chartDistribution = null;
    }
    
    const ctx = canvas.getContext('2d');
    const human = distribution.human || 0;
    const robot = distribution.robot || 0;
    const commercial = distribution.commercial || 0;
    
    const isDark = document.body.classList.contains('theme-dark');
    const textColor = isDark ? '#94a3b8' : '#6b7280';
    
    chartDistribution = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: ['Humains', 'Robots', 'Commerciaux'],
            datasets: [{
                data: [human, robot, commercial],
                backgroundColor: [
                    isDark ? 'rgba(34, 197, 94, 0.8)' : 'rgba(34, 197, 94, 0.9)',
                    isDark ? 'rgba(148, 163, 184, 0.6)' : 'rgba(107, 114, 128, 0.7)',
                    isDark ? 'rgba(251, 191, 36, 0.8)' : 'rgba(245, 158, 11, 0.9)',
                ],
                borderWidth: 0,
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '60%',
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: {
                        color: textColor,
                        usePointStyle: true,
                        pointStyle: 'circle',
                        padding: 16,
                        font: { size: 12 },
                    },
                },
            },
        },
    });
}

/**
 * Affiche la liste des top expediteurs.
 * @param {Array} topSenders - Liste des top expediteurs
 */
function renderTopSenders(topSenders) {
    const container = document.getElementById('stat-top-senders');
    if (!container) return;
    
    if (!topSenders || topSenders.length === 0) {
        container.innerHTML = '<p class="stat-empty">Aucun expediteur pour le moment</p>';
        return;
    }
    
    container.innerHTML = topSenders.map((sender, idx) => {
        const rankClass = idx === 0 ? 'stat-top-rank-1' : (idx === 1 ? 'stat-top-rank-2' : (idx === 2 ? 'stat-top-rank-3' : ''));
        return `
            <div class="stat-top-item">
                <div class="stat-top-rank ${rankClass}">${idx + 1}</div>
                <div class="stat-top-info">
                    <div class="stat-top-email">${escapeHtml(sender.email)}</div>
                    ${sender.name ? `<div class="stat-top-name">${escapeHtml(sender.name)}</div>` : ''}
                </div>
                <div class="stat-top-count">${sender.count} email${sender.count > 1 ? 's' : ''}</div>
            </div>
        `;
    }).join('');
}

// Contacts
function getFilteredContacts() {
    var searchInput = document.getElementById('contacts-search');
    var term = (searchInput ? searchInput.value : '').trim().toLowerCase();
    if (!term) return state.contacts || [];
    var list = state.contacts || [];
    return list.filter(function (c) {
        var email = (c.email || '').toLowerCase();
        var display = (c.display_name || '').toLowerCase();
        var company = (c.company || '').toLowerCase();
        var first = (c.first_name || '').toLowerCase();
        var last = (c.last_name || '').toLowerCase();
        var notes = (c.notes || '').toLowerCase();
        var cls = (c.data && c.data.classification) ? c.data.classification : {};
        var companyName = (cls.company_name || '').toLowerCase();
        return email.indexOf(term) !== -1 || display.indexOf(term) !== -1 ||
            company.indexOf(term) !== -1 || first.indexOf(term) !== -1 || last.indexOf(term) !== -1 ||
            notes.indexOf(term) !== -1 || companyName.indexOf(term) !== -1;
    });
}

function getContactInitials(c) {
    var name = (c.display_name || c.first_name || c.last_name || '').trim();
    if (name) {
        var parts = name.split(/\s+/).filter(Boolean);
        if (parts.length >= 2) return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
        if (parts[0].length >= 2) return parts[0].substring(0, 2).toUpperCase();
        return parts[0][0].toUpperCase();
    }
    var email = (c.email || '').trim();
    if (email) {
        var local = email.split('@')[0] || '';
        if (local.length >= 2) return local.substring(0, 2).toUpperCase();
        return (local[0] || '?').toUpperCase();
    }
    return '?';
}

function formatContactClassification(cls) {
    if (!cls || typeof cls !== 'object') return '';
    var html = [];
    var st = cls.sender_type;
    if (st === 'human') html.push('<span class="contact-card-badge contact-card-badge-human"><i class="fa-solid fa-user"></i> Humain</span>');
    else if (st === 'robot') html.push('<span class="contact-card-badge contact-card-badge-robot"><i class="fa-solid fa-robot"></i> Robot</span>');
    if (cls.is_commercial) html.push('<span class="contact-card-badge contact-card-badge-commercial"><i class="fa-solid fa-bullhorn"></i> Commercial</span>');
    if (cls.company_name) html.push('<span class="contact-card-badge contact-card-badge-company"><i class="fa-solid fa-building"></i> ' + escapeHtml(cls.company_name) + '</span>');
    if (html.length === 0) return '';
    return '<div class="contact-card-classification">' + html.join('') + '</div>';
}

function formatContactOsint(data) {
    if (!data || typeof data !== 'object') return '';
    var html = [];
    var sources = data.sources;
    if (Array.isArray(sources) && sources.length) {
        html.push('<div class="contact-card-osint-title">Sources OSINT</div>');
        html.push('<div class="contact-card-osint-badges">' + sources.map(function (s) { return '<span class="contact-card-osint-badge">' + escapeHtml(s) + '</span>'; }).join('') + '</div>');
    }
    var social = data.social_profiles;
    if (social && typeof social === 'object' && Object.keys(social).length) {
        html.push('<div class="contact-card-osint-title">Profils</div>');
        html.push('<div class="contact-card-osint-links">');
        Object.keys(social).slice(0, 5).forEach(function (k) {
            var url = social[k];
            if (typeof url === 'string') html.push('<a href="' + escapeHtml(url) + '" target="_blank" rel="noopener">' + escapeHtml(k) + '</a> ');
        });
        html.push('</div>');
    }
    var breach = data.breach_data;
    if (breach && breach.breaches && Array.isArray(breach.breaches) && breach.breaches.length) {
        html.push('<div class="contact-card-osint-title">Fuites</div>');
        html.push('<div class="contact-card-osint-badges">' + breach.breaches.slice(0, 5).map(function (b) { return '<span class="contact-card-osint-badge">' + escapeHtml(b) + '</span>'; }).join('') + '</div>');
    }
    return html.length ? '<div class="contact-card-osint">' + html.join('') + '</div>' : '';
}

function renderContactCards(contacts) {
    var listEl = document.getElementById('contacts-list');
    if (!listEl) return;
    if (!contacts || contacts.length === 0) {
        var searchInput = document.getElementById('contacts-search');
        var term = (searchInput ? searchInput.value : '').trim();
        var msg = term ? 'Aucun contact ne correspond à la recherche.' : 'Aucun contact à afficher. Les contacts sont créés à la réception et à l\'envoi de messages, et enrichis par OSINT et la classification.';
        listEl.innerHTML = '<p class="contacts-empty">' + msg + '</p>';
        return;
    }
    listEl.innerHTML = contacts.map(function (c) {
        var name = c.display_name || c.email;
        var meta = [c.company, c.phone].filter(Boolean).join(' · ');
        var initials = getContactInitials(c);
        var osintHtml = formatContactOsint(c.data);
        var classificationHtml = formatContactClassification(c.data && c.data.classification ? c.data.classification : null);
        return '<div class="contact-card" data-id="' + c.id + '">' +
            '<div class="contact-card-avatar" title="' + escapeHtml(name) + '">' + escapeHtml(initials) + '</div>' +
            '<div class="contact-card-body">' +
            '<div class="contact-card-name">' + escapeHtml(name) + '</div>' +
            '<div class="contact-card-email">' + escapeHtml(c.email) + '</div>' +
            (meta ? '<div class="contact-card-meta">' + escapeHtml(meta) + '</div>' : '') +
            classificationHtml +
            (c.notes ? '<div class="contact-card-meta">' + escapeHtml((c.notes || '').substring(0, 80)) + (c.notes.length > 80 ? '...' : '') + '</div>' : '') +
            osintHtml +
            '</div>' +
            '<div class="contact-card-actions">' +
            '<button type="button" class="icon-btn contact-edit" data-id="' + c.id + '" title="Modifier"><i class="fa-solid fa-pen"></i></button>' +
            '<button type="button" class="icon-btn icon-btn-delete contact-delete" data-id="' + c.id + '" title="Supprimer"><i class="fa-solid fa-trash-can"></i></button>' +
            '</div>' +
            '</div>';
    }).join('');
    listEl.querySelectorAll('.contact-edit').forEach(function (btn) {
        btn.addEventListener('click', function () { openEditContactModal(parseInt(btn.getAttribute('data-id'), 10)); });
    });
    listEl.querySelectorAll('.contact-delete').forEach(function (btn) {
        btn.addEventListener('click', function (e) { e.stopPropagation(); deleteContact(parseInt(btn.getAttribute('data-id'), 10)); });
    });
}

function loadContacts() {
    var listEl = document.getElementById('contacts-list');
    if (!listEl) return;
    listEl.innerHTML = '<p class="contacts-empty">Chargement...</p>';
    fetch('/api/contacts?limit=500').then(function (r) { return r.json(); }).then(function (data) {
        state.contacts = data.contacts || [];
        renderContactCards(getFilteredContacts());
    }).catch(function () {
        listEl.innerHTML = '<p class="contacts-empty">Erreur lors du chargement des contacts.</p>';
    });
}

const modalEditContact = document.getElementById('modal-edit-contact');
const formEditContact = document.getElementById('form-edit-contact');

function openEditContactModal(id) {
    if (!modalEditContact || !id) return;
    fetch('/api/contacts/' + id).then(function (r) { return r.json(); }).then(function (c) {
        if (c.error) { showToast(c.error, 'error'); return; }
        document.getElementById('edit-contact-id').value = c.id;
        document.getElementById('edit-contact-email').value = c.email || '';
        document.getElementById('edit-contact-display-name').value = c.display_name || '';
        document.getElementById('edit-contact-first-name').value = c.first_name || '';
        document.getElementById('edit-contact-last-name').value = c.last_name || '';
        document.getElementById('edit-contact-company').value = c.company || '';
        document.getElementById('edit-contact-phone').value = c.phone || '';
        document.getElementById('edit-contact-notes').value = c.notes || '';
        modalEditContact.classList.add('is-open');
        modalEditContact.setAttribute('aria-hidden', 'false');
        document.body.style.overflow = 'hidden';
    }).catch(function () { showToast('Erreur chargement contact.', 'error'); });
}

function closeEditContactModal() {
    if (modalEditContact) {
        modalEditContact.classList.remove('is-open');
        modalEditContact.setAttribute('aria-hidden', 'true');
        document.body.style.overflow = '';
    }
}

document.querySelectorAll('[data-action="close-edit-contact-modal"]').forEach(function (el) {
    el.addEventListener('click', closeEditContactModal);
});

if (formEditContact) {
    formEditContact.addEventListener('submit', function (e) {
        e.preventDefault();
        const id = parseInt(document.getElementById('edit-contact-id').value, 10);
        const payload = {
            display_name: (document.getElementById('edit-contact-display-name').value || '').trim() || undefined,
            first_name: (document.getElementById('edit-contact-first-name').value || '').trim() || undefined,
            last_name: (document.getElementById('edit-contact-last-name').value || '').trim() || undefined,
            company: (document.getElementById('edit-contact-company').value || '').trim() || undefined,
            phone: (document.getElementById('edit-contact-phone').value || '').trim() || undefined,
            notes: (document.getElementById('edit-contact-notes').value || '').trim() || undefined,
        };
        fetch('/api/contacts/' + id, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        }).then(function (r) { return r.json(); }).then(function (data) {
            if (data.error) { showToast(data.error, 'error'); return; }
            closeEditContactModal();
            loadContacts();
            showToast('Contact enregistré.', 'success');
        }).catch(function () { showToast('Erreur lors de l\'enregistrement.', 'error'); });
    });
}

function deleteContact(id) {
    if (!id || !confirm('Supprimer ce contact ?')) return;
    fetch('/api/contacts/' + id, { method: 'DELETE' }).then(function (r) {
        if (r.status === 204 || r.ok) {
            loadContacts();
            showToast('Contact supprimé.', 'success');
        } else return r.json();
    }).then(function (data) {
        if (data && data.error) showToast(data.error, 'error');
    }).catch(function () { showToast('Erreur lors de la suppression.', 'error'); });
}

document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape' && modalEditContact && modalEditContact.classList.contains('is-open')) closeEditContactModal();
});

document.body.addEventListener('input', function (e) {
    if (e.target && e.target.id === 'contacts-search') {
        if ((state.contacts || []).length === 0) return;
        renderContactCards(getFilteredContacts());
    }
});
document.body.addEventListener('keyup', function (e) {
    if (e.target && e.target.id === 'contacts-search') {
        if ((state.contacts || []).length === 0) return;
        renderContactCards(getFilteredContacts());
    }
});
const contactsExportVcf = document.getElementById('contacts-export-vcf');
if (contactsExportVcf) {
    contactsExportVcf.addEventListener('click', function () {
        window.location.href = '/api/contacts/export/vcf';
        showToast('Export vCard téléchargé.', 'success');
    });
}

// Sélection globale + actions groupées
const selectAll = document.getElementById('select-all-emails');
if (selectAll) {
    selectAll.addEventListener('change', () => {
        const checked = !!selectAll.checked;
        if (!state.selectedIds) {
            state.selectedIds = new Set();
        }
        state.selectedIds.clear();
        if (checked) {
            state.emails.forEach(e => state.selectedIds.add(e.id));
        }
        renderEmailList();
    });
}

const selectAllSent = document.getElementById('select-all-sent');
if (selectAllSent) {
    selectAllSent.addEventListener('change', () => {
        const checked = !!selectAllSent.checked;
        if (!state.selectedIds) {
            state.selectedIds = new Set();
        }
        state.selectedIds.clear();
        if (checked) {
            state.emails.forEach(e => state.selectedIds.add(e.id));
        }
        renderEmailList();
    });
}

const selectAllSpam = document.getElementById('select-all-spam');
if (selectAllSpam) {
    selectAllSpam.addEventListener('change', () => {
        const checked = !!selectAllSpam.checked;
        if (!state.selectedIds) {
            state.selectedIds = new Set();
        }
        state.selectedIds.clear();
        if (checked) {
            state.emails.forEach(e => state.selectedIds.add(e.id));
        }
        renderEmailList();
    });
}

const selectAllTrash = document.getElementById('select-all-trash');
if (selectAllTrash) {
    selectAllTrash.addEventListener('change', () => {
        const checked = !!selectAllTrash.checked;
        if (!state.selectedIds) {
            state.selectedIds = new Set();
        }
        state.selectedIds.clear();
        if (checked) {
            state.emails.forEach(e => state.selectedIds.add(e.id));
        }
        renderEmailList();
    });
}

document.querySelectorAll('[data-bulk]').forEach(btn => {
    btn.addEventListener('click', () => {
        const action = btn.getAttribute('data-bulk');
        if (!state.selectedIds || state.selectedIds.size === 0) return;
        const ids = Array.from(state.selectedIds);
        if (action === 'read') {
            ids.forEach(id => markRead(id, true, true));
            return;
        }
        if (action === 'unread') {
            ids.forEach(id => markRead(id, false, true));
            return;
        }
        if (action === 'archive') {
            ids.forEach(id => archiveEmail(id));
            return;
        }
        if (action === 'delete') {
            ids.forEach(id => deleteEmail(id));
        }
    });
});

// Actions groupées pour la page Envoyés
function bulkApply(action) {
    if (!state.selectedIds || state.selectedIds.size === 0) return;
    const ids = Array.from(state.selectedIds);
    if (action === 'read') {
        ids.forEach(id => markRead(id, true, true));
        return;
    }
    if (action === 'unread') {
        ids.forEach(id => markRead(id, false, true));
        return;
    }
    if (action === 'archive') {
        ids.forEach(id => archiveEmail(id));
        return;
    }
    if (action === 'delete') {
        ids.forEach(id => deleteEmail(id));
    }
}

const sentMarkRead = document.getElementById('sent-mark-read');
if (sentMarkRead) {
    sentMarkRead.addEventListener('click', () => bulkApply('read'));
}
const sentMarkUnread = document.getElementById('sent-mark-unread');
if (sentMarkUnread) {
    sentMarkUnread.addEventListener('click', () => bulkApply('unread'));
}
const sentArchive = document.getElementById('sent-archive');
if (sentArchive) {
    sentArchive.addEventListener('click', () => bulkApply('archive'));
}
const sentDelete = document.getElementById('sent-delete');
if (sentDelete) {
    sentDelete.addEventListener('click', () => bulkApply('delete'));
}

// OSINT email
const osintForm = document.getElementById('osint-form');
if (osintForm) {
    osintForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const emailInput = document.getElementById('osint-email');
        const result = document.getElementById('osint-result');
        const value = emailInput.value.trim();
        if (!value) return;
        result.textContent = 'Analyse en cours...';
        fetch('/api/osint/email', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email: value }),
        })
            .then(r => r.json())
            .then(data => {
                result.textContent = JSON.stringify(data, null, 2);
            })
            .catch(err => {
                console.error(err);
                result.textContent = 'Erreur lors de l\'analyse OSINT.';
            });
    });
}

// Actions de la toolbar (marquer lu / non lu / archiver / supprimer)
/**
 * Marque un email lu / non lu côté serveur, puis met à jour l'état.
 * @param {number} id
 * @param {boolean} read
 * @param {boolean} rerender
 */
function markRead(id, read, rerender = true) {
    setEmailPending(id, true);
    fetch('/api/emails/' + id + '/mark-read', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ read }),
    }).then(async (r) => {
        let data = {};
        try {
            data = await r.json();
        } catch (e) {
            data = {};
        }
        if (!r.ok || (data && data.error)) {
            return;
        }
        const email = state.emails.find(e => e.id === id);
        if (email && data && typeof data.is_read === 'boolean') {
            email.is_read = data.is_read;
            if (rerender) renderEmailList();
        }
    })
      .catch(err => {
          console.error(err);
      })
      .finally(() => {
          setEmailPending(id, false);
      });
}

function archiveEmail(id) {
    setEmailPending(id, true);
    fetch('/api/emails/' + id + '/archive', { method: 'POST' })
        .then(async (r) => {
            let data = {};
            try {
                data = await r.json();
            } catch (e) {
                data = {};
            }
            if (!r.ok || (data && data.error)) {
                showToast('Impossible d\'archiver l\'email.', 'error');
                return;
            }
            state.emails = state.emails.filter(e => e.id !== id);
            if (state.selectedEmailId === id) state.selectedEmailId = null;
            if (state.expandedEmailId === id) state.expandedEmailId = null;
            if (state.selectedIds) state.selectedIds.delete(id);
            showToast('Email archivé.', 'success');
            renderEmailList();
        })
        .catch(err => {
            console.error(err);
            showToast('Erreur réseau lors de l\'archivage.', 'error');
        })
        .finally(() => {
            setEmailPending(id, false);
        });
}

function deleteEmail(id) {
    setEmailPending(id, true);
    fetch('/api/emails/' + id, { method: 'DELETE' })
        .then(async (r) => {
            let data = {};
            try {
                data = await r.json();
            } catch (e) {
                data = {};
            }
            if (!r.ok || (data && data.error)) {
                showToast('Impossible de supprimer l\'email.', 'error');
                return;
            }
            state.emails = state.emails.filter(e => e.id !== id);
            if (state.selectedEmailId === id) state.selectedEmailId = null;
            if (state.expandedEmailId === id) state.expandedEmailId = null;
            if (state.selectedIds) state.selectedIds.delete(id);
            showToast('Email supprimé.', 'success');
            renderEmailList();
        })
        .catch(err => {
            console.error(err);
            showToast('Erreur réseau lors de la suppression.', 'error');
        })
        .finally(() => {
            setEmailPending(id, false);
        });
}

/**
 * Marque une ligne comme en cours de traitement (pending).
 * @param {number} id
 * @param {boolean} pending
 */
function setEmailPending(id, pending) {
    const email = state.emails.find(e => e.id === id);
    if (email) {
        email._pending = pending;
    }
    const row = document.querySelector('.email-item[data-id="' + id + '"]');
    if (!row) return;
    if (pending) {
        row.classList.add('pending');
    } else {
        row.classList.remove('pending');
    }
}

function sendReply(emailId) {
    const textarea = document.querySelector(`textarea.reply-textarea[data-reply="${emailId}"]`);
    if (!textarea) {
        showToast('Zone de réponse introuvable.', 'error');
        return;
    }
    const body = textarea.value.trim();
    if (!body) {
        showToast('Veuillez saisir un message.', 'error');
        textarea.focus();
        return;
    }

    // Ajouter immédiatement la réponse en état "pending" pour l'afficher
    if (!state.pendingReplies) state.pendingReplies = {};
    state.pendingReplies[emailId] = {
        body: body,
        status: 'pending'
    };
    renderEmailList();

    const sendBtn = document.querySelector(`button[data-action="send-reply"][data-id="${emailId}"]`);
    let originalBtnText = '';
    if (sendBtn) {
        originalBtnText = sendBtn.textContent || 'Envoyer';
        sendBtn.disabled = true;
        sendBtn.textContent = 'Envoi...';
    }
    
    textarea.disabled = true;
    
    // Mettre à jour le statut à "sending" et réinitialiser le bloc réponse (fermer la boîte)
    if (state.pendingReplies[emailId]) {
        state.pendingReplies[emailId].status = 'sending';
    }
    if (state.replyBoxOpen) state.replyBoxOpen[emailId] = false;
    renderEmailList();

    fetch('/api/emails/' + emailId + '/reply', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ body }),
    })
        .then(r => {
            if (!r.ok) {
                return r.json().then(err => Promise.reject(err || { error: `HTTP ${r.status}` }));
            }
            return r.json();
        })
        .then((data) => {
            if (data && data.success) {
                // Retirer la réponse pending
                if (state.pendingReplies && state.pendingReplies[emailId]) {
                    delete state.pendingReplies[emailId];
                }
                
                const email = state.emails.find(e => e.id === emailId);
                if (email) {
                    email.is_replied = true;
                    email.is_read = true;
                    email.response = {
                        body,
                        is_sent: true,
                        sent_date: new Date().toISOString(),
                    };
                }
                textarea.value = '';
                textarea.disabled = false;
                if (sendBtn) {
                    sendBtn.disabled = false;
                    sendBtn.textContent = originalBtnText;
                }
                showToast('Réponse envoyée avec succès.', 'success');
                
                // Réinitialiser la boîte de réponse (remettre le bouton "Répondre")
                if (state.replyBoxOpen) state.replyBoxOpen[emailId] = false;
                
                // Invalider le cache de l'historique pour recharger et afficher la réponse à la suite
                if (email && email.conversation_id && state.conversationHistory) {
                    delete state.conversationHistory[email.conversation_id];
                }
                fetchEmailDetail(emailId);
                if (email && email.conversation_id) {
                    fetchConversationHistory(email.conversation_id, emailId);
                }
                renderEmailList();
            } else {
                const errorMsg = (data && data.error) ? data.error : 'Erreur lors de l\'envoi.';
                if (state.pendingReplies && state.pendingReplies[emailId]) {
                    state.pendingReplies[emailId].status = 'error';
                    state.pendingReplies[emailId].error = errorMsg;
                }
                // Rouvrir le bloc réponse avec le texte non envoyé (prérempli dans le template)
                if (state.replyBoxOpen) state.replyBoxOpen[emailId] = true;
                renderEmailList();
                console.error('Erreur sendReply:', data);
                showToast(errorMsg, 'error');
                textarea.disabled = false;
                if (sendBtn) {
                    sendBtn.disabled = false;
                    sendBtn.textContent = originalBtnText;
                }
            }
        })
        .catch(err => {
            console.error('Erreur sendReply:', err);
            const errorMsg = (err && err.error) ? err.error : 'Erreur réseau lors de l\'envoi.';
            if (state.pendingReplies && state.pendingReplies[emailId]) {
                state.pendingReplies[emailId].status = 'error';
                state.pendingReplies[emailId].error = errorMsg;
            }
            // Rouvrir le bloc réponse avec le texte non envoyé (prérempli dans le template)
            if (state.replyBoxOpen) state.replyBoxOpen[emailId] = true;
            renderEmailList();
            showToast(errorMsg, 'error');
            textarea.disabled = false;
            if (sendBtn) {
                sendBtn.disabled = false;
                sendBtn.textContent = originalBtnText;
            }
        });
}

// Chargement initial
if (refreshBtn) {
    refreshBtn.click();
}

