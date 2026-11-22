// Queens Town Smart PG Management System - Frontend Application Logic

(function() {
  'use strict';

  // Global State
  const state = {
    token: localStorage.getItem('qt_token') || null,
    currentUser: null,
    residents: [],
    vacatedResidents: [],
    complaints: [],
    wardenComplaints: [],
    activeMealDate: getTodayString(),
    kitchenDate: getTodayString(),
    menuData: null,
    bookingData: null,
    movementStatus: null,
    weeklyMenu: [],
    cutoffHour: 13,
    cutoffPassed: false,
    notifications: [],
    unreadNotifCount: 0,
    remindedStages: {}
  };

  // ------------------ AUDIO CHIME & WEB NOTIFICATIONS ------------------
  function playNotificationChime() {
    try {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtx) return;
      const ctx = new AudioCtx();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(587.33, ctx.currentTime); // D5
      osc.frequency.setValueAtTime(880, ctx.currentTime + 0.12); // A5
      gain.gain.setValueAtTime(0.18, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.5);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.5);
    } catch (e) {
      console.warn("Audio chime not available:", e);
    }
  }

  async function requestBrowserNotificationPermission() {
    if (!('Notification' in window)) {
      showToast('Browser notifications are not supported in this browser.', 'info');
      return;
    }
    const perm = await Notification.requestPermission();
    if (perm === 'granted') {
      showToast('Cutoff reminders enabled! You will be alerted before 1:00 PM.', 'success');
      playNotificationChime();
      try {
        new Notification('Queens Town PG Cutoff Alert', {
          body: 'Cutoff alerts are active. You will be reminded before 1:00 PM so you never miss meals!'
        });
      } catch (e) {}
      const banner = document.getElementById('reminderOptInBanner');
      if (banner) banner.style.display = 'none';
    } else {
      showToast('Notification permission was denied or dismissed.', 'info');
    }
  }

  function triggerCutoffNotification(title, body) {
    playNotificationChime();
    showToast(`${title}: ${body}`, 'warning');
    if ('Notification' in window && Notification.permission === 'granted') {
      try {
        new Notification(title, { body });
      } catch (e) {}
    }
  }

  // Helper date functions
  function getTodayString() {
    const now = new Date();
    return now.toISOString().split('T')[0];
  }

  function getTomorrowString() {
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    return tomorrow.toISOString().split('T')[0];
  }

  function formatDateTime(dtStr) {
    if (!dtStr) return '-';
    const d = new Date(dtStr.replace(' ', 'T'));
    if (isNaN(d)) return dtStr;
    return d.toLocaleString('en-IN', {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hour12: true
    });
  }

  // Toast System - Clean, professional indicators
  function showToast(message, type = 'success') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    const icon = type === 'success' ? '✓' : type === 'error' ? '✕' : 'ℹ';
    toast.innerHTML = `<span style="font-weight:700;">[${icon}]</span> <span>${message}</span>`;
    container.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transition = 'opacity 0.4s ease';
      setTimeout(() => toast.remove(), 400);
    }, 3500);
  }

  // Live Cutoff Countdown Timer
  function updateCutoffCountdown() {
    const now = new Date();
    const cutoff = new Date();
    cutoff.setHours(state.cutoffHour, 0, 0, 0);

    const timerPill = document.getElementById('cutoffTimer');
    const alertBar = document.getElementById('cutoffAlertBar');

    if (now > cutoff) {
      state.cutoffPassed = true;
      timerPill.innerText = `LOCKED (${state.cutoffHour}:00 Passed)`;
      timerPill.style.background = '#DC2626';
      alertBar.style.background = 'linear-gradient(90deg, #FEE2E2, #FECACA)';
      alertBar.style.color = '#991B1B';
    } else {
      state.cutoffPassed = false;
      const diffMs = cutoff - now;
      const totalMinutes = Math.floor(diffMs / (1000 * 60));
      const hours = Math.floor(diffMs / (1000 * 60 * 60));
      const minutes = Math.floor((diffMs % (1000 * 60 * 60)) / (1000 * 60));
      const seconds = Math.floor((diffMs % (1000 * 60)) / 1000);

      timerPill.innerText = `${String(hours).padStart(2, '0')}h ${String(minutes).padStart(2, '0')}m ${String(seconds).padStart(2, '0')}s`;

      if (totalMinutes <= 15) {
        timerPill.style.background = '#DC2626';
        alertBar.style.background = 'linear-gradient(90deg, #FEE2E2, #FECACA)';
        alertBar.style.color = '#991B1B';
      } else if (totalMinutes <= 60) {
        timerPill.style.background = '#D97706';
        alertBar.style.background = 'linear-gradient(90deg, #FEF3C7, #FDE68A)';
        alertBar.style.color = '#92400E';
      } else {
        timerPill.style.background = '#1a433e';
        alertBar.style.background = 'linear-gradient(90deg, #eaf0ef, #e6e4d1)';
        alertBar.style.color = '#1a433e';
      }

      // Proactive Notification Triggers at milestones: 60m, 30m, 15m, 5m
      const milestones = [60, 30, 15, 5];
      for (const m of milestones) {
        if (totalMinutes === m && !state.remindedStages[m]) {
          state.remindedStages[m] = true;
          triggerCutoffNotification(
            `${m} Minutes to 1:00 PM Cutoff`,
            `Tomorrow's food booking closes in ${m} minutes. Review or adjust your meals now.`
          );
        }
      }
    }
  }

  // API Call Wrapper with Authorization Header
  async function api(endpoint, method = 'GET', body = null) {
    try {
      const headers = { 'Content-Type': 'application/json' };
      if (state.token) {
        headers['Authorization'] = `Bearer ${state.token}`;
      }

      const options = { method, headers };
      if (body) options.body = JSON.stringify(body);

      const res = await fetch(endpoint, options);
      const data = await res.json();

      if (!res.ok) {
        if (res.status === 401) {
          handleSignOut();
        }
        throw new Error(data.error || 'Server error');
      }
      return data;
    } catch (err) {
      console.error(`API Error on ${endpoint}:`, err);
      showToast(err.message, 'error');
      throw err;
    }
  }

  // ------------------ INITIALIZATION & AUTH ------------------
  async function init() {
    setupEventListeners();
    updateCutoffCountdown();
    setInterval(updateCutoffCountdown, 1000);

    document.getElementById('customMealDate').value = state.activeMealDate;
    document.getElementById('kitchenCustomDate').value = state.kitchenDate;
    document.getElementById('overrideDate').value = getTomorrowString();

    if (state.token) {
      try {
        const authData = await api('/api/auth/me');
        state.currentUser = authData.user;
        renderAuthenticatedUI();
      } catch (err) {
        handleSignOut();
      }
    } else {
      renderLoggedOutUI();
    }
  }

  function renderLoggedOutUI() {
    document.getElementById('loginScreen').style.display = 'flex';
    document.getElementById('appContainer').style.display = 'none';
    document.getElementById('headerAuthSection').style.display = 'none';
    document.getElementById('cutoffAlertBar').style.display = 'none';
  }

  async function renderAuthenticatedUI() {
    const user = state.currentUser;
    if (!user) return;

    document.getElementById('loginScreen').style.display = 'none';
    document.getElementById('appContainer').style.display = 'block';
    document.getElementById('headerAuthSection').style.display = 'flex';
    document.getElementById('cutoffAlertBar').style.display = 'flex';

    document.getElementById('headerUserName').textContent = user.name;
    document.getElementById('headerUserAvatar').textContent = user.name.charAt(0);
    document.getElementById('headerUserAvatar').style.backgroundColor = user.avatar_color || '#1a433e';

    const roleBadges = {
      resident: `Resident (${user.room_number || 'Room'})`,
      warden: 'Head Warden Mary',
      kitchen: 'Kitchen Staff',
      admin: 'System Admin'
    };
    document.getElementById('headerUserRole').textContent = roleBadges[user.role] || user.role;

    // Load Settings
    try {
      const setRes = await api('/api/admin/settings');
      if (setRes.settings && setRes.settings.cutoff_hour) {
        state.cutoffHour = parseInt(setRes.settings.cutoff_hour, 10) || 13;
      }
    } catch (e) {}

    await loadWeeklyMenu();
    await loadNotifications();

    // Hide all view sections first
    document.getElementById('residentView').style.display = 'none';
    document.getElementById('kitchenView').style.display = 'none';
    document.getElementById('wardenView').style.display = 'none';
    document.getElementById('adminView').style.display = 'none';

    // Strictly separate views based on role
    if (user.role === 'resident') {
      document.getElementById('residentView').style.display = 'block';
      await loadResidentData();
    } else if (user.role === 'kitchen') {
      document.getElementById('kitchenView').style.display = 'block';
      await loadKitchenData();
    } else if (user.role === 'warden') {
      document.getElementById('wardenView').style.display = 'block';
      await loadWardenData();
    } else if (user.role === 'admin') {
      document.getElementById('adminView').style.display = 'block';
      await loadAdminData();
    }
  }

  function switchAuthTab(mode) {
    const tabLogin = document.getElementById('tabBtnLogin');
    const tabReg = document.getElementById('tabBtnRegister');
    const loginBox = document.getElementById('loginContainer');
    const regBox = document.getElementById('registerContainer');

    if (mode === 'register') {
      tabLogin.classList.remove('active');
      tabReg.classList.add('active');
      loginBox.style.display = 'none';
      regBox.style.display = 'block';
    } else {
      tabReg.classList.remove('active');
      tabLogin.classList.add('active');
      regBox.style.display = 'none';
      loginBox.style.display = 'block';
    }
  }

  async function handleLoginSubmit(e) {
    e.preventDefault();
    const username = document.getElementById('loginUsername').value.trim();
    const password = document.getElementById('loginPassword').value;

    try {
      const res = await api('/api/auth/login', 'POST', { username, password });
      state.token = res.token;
      state.currentUser = res.user;
      localStorage.setItem('qt_token', res.token);
      showToast(res.message, 'success');
      renderAuthenticatedUI();
    } catch (err) {}
  }

  async function handleRegisterSubmit(e) {
    e.preventDefault();
    const payload = {
      name: document.getElementById('regName').value.trim(),
      room_number: document.getElementById('regRoom').value.trim(),
      phone: document.getElementById('regPhone').value.trim(),
      emergency_contact: document.getElementById('regEmergency').value.trim(),
      college_work: document.getElementById('regCollege').value.trim(),
      username: document.getElementById('regUsername').value.trim(),
      password: document.getElementById('regPassword').value.trim()
    };

    if (payload.password.length < 4) {
      showToast('Password should be at least 4 characters.', 'error');
      return;
    }

    try {
      const res = await api('/api/auth/register', 'POST', payload);
      document.getElementById('registerForm').reset();
      playNotificationChime();

      const successBox = document.getElementById('registrationSuccessAlert');
      const msgSpan = document.getElementById('regSuccessMsg');
      if (successBox && msgSpan) {
        msgSpan.textContent = res.message;
        successBox.style.display = 'block';
      }

      switchAuthTab('login');
      document.getElementById('loginUsername').value = payload.username || payload.room_number;
      showToast('Registration submitted for Warden approval.', 'success');
    } catch (err) {}
  }

  function handleSignOut() {
    state.token = null;
    state.currentUser = null;
    localStorage.removeItem('qt_token');
    renderLoggedOutUI();
    showToast('Signed out successfully.', 'info');
  }

  function fillDemoLogin(username, password) {
    switchAuthTab('login');
    document.getElementById('loginUsername').value = username;
    document.getElementById('loginPassword').value = password;
  }

  // ------------------ 1. RESIDENT PORTAL ------------------
  async function loadResidentData() {
    const user = state.currentUser;
    if (!user) return;

    const data = await api('/api/residents');
    state.residents = data.residents || [];
    const currentRes = state.residents.find(r => r.id === user.resident_id);

    if (!currentRes) return;

    document.getElementById('resName').textContent = currentRes.name;
    document.getElementById('resRoom').textContent = currentRes.room_number;
    document.getElementById('resDept').textContent = currentRes.college_work || 'Queens Town Resident';

    const avatar = document.getElementById('resAvatar');
    avatar.textContent = currentRes.name.charAt(0);
    avatar.style.backgroundColor = currentRes.avatar_color || '#1a433e';

    // Status Badge & Action Buttons
    const statusBadge = document.getElementById('resStatusBadge');
    const actionsContainer = document.getElementById('resQuickActions');
    actionsContainer.innerHTML = '';

    statusBadge.className = `status-badge ${currentRes.current_status}`;

    if (currentRes.current_status === 'inside') {
      statusBadge.innerHTML = 'Inside Hostel';
      actionsContainer.innerHTML = `
        <button class="btn btn-outline btn-sm" id="btnHeroExit">Log Day Exit</button>
        <button class="btn btn-outline btn-sm" id="btnHeroOvernight">Going Home / Overnight</button>
      `;
      document.getElementById('btnHeroExit').onclick = () => openExitModal();
      document.getElementById('btnHeroOvernight').onclick = () => openOvernightModal();
    } else if (currentRes.current_status === 'outside') {
      statusBadge.innerHTML = 'Outside (Day Exit)';
      actionsContainer.innerHTML = `
        <button class="btn btn-success btn-sm" id="btnHeroReturn">I Have Returned (Check In)</button>
      `;
      document.getElementById('btnHeroReturn').onclick = () => confirmReturnCheckIn();
    } else if (currentRes.current_status === 'overnight') {
      statusBadge.innerHTML = 'Away Overnight';
      actionsContainer.innerHTML = `
        <button class="btn btn-success btn-sm" id="btnHeroReturn">Returned to Hostel (Check In)</button>
      `;
      document.getElementById('btnHeroReturn').onclick = () => confirmReturnCheckIn();
    }

    await loadMealPollData();
    await loadResidentHistory();
    await loadResidentComplaints();
  }

  async function loadMealPollData() {
    const dateStr = state.activeMealDate;
    const user = state.currentUser;
    if (!user) return;

    const dateDisplay = document.getElementById('mealDateDisplay');
    if (dateStr === getTodayString()) {
      dateDisplay.textContent = `Today (${dateStr})`;
    } else if (dateStr === getTomorrowString()) {
      dateDisplay.textContent = `Tomorrow (${dateStr})`;
    } else {
      dateDisplay.textContent = dateStr;
    }

    // Daily Menu
    const menuRes = await api(`/api/menu?date=${dateStr}`);
    state.menuData = menuRes.menu;

    document.getElementById('menuBreakfast').textContent = state.menuData.breakfast;
    document.getElementById('menuLunch').textContent = `${state.menuData.lunch_non_veg} / ${state.menuData.lunch_veg}`;
    document.getElementById('menuDinner').textContent = `${state.menuData.dinner_non_veg} / ${state.menuData.dinner_veg}`;

    // Resident Booking
    const bookingRes = await api(`/api/meals/resident?resident_id=${user.resident_id}&date=${dateStr}`);
    state.bookingData = bookingRes.booking;

    const bCheck = document.getElementById('toggleBreakfast');
    const lCheck = document.getElementById('toggleLunch');
    const dCheck = document.getElementById('toggleDinner');

    bCheck.checked = state.bookingData.breakfast === 1;
    lCheck.checked = state.bookingData.lunch === 1;
    dCheck.checked = state.bookingData.dinner === 1;

    updateMealCardVisual('cardBreakfast', 'labelBreakfast', bCheck.checked);
    updateMealCardVisual('cardLunch', 'labelLunch', lCheck.checked);
    updateMealCardVisual('cardDinner', 'labelDinner', dCheck.checked);

    const lPref = state.bookingData.lunch_pref || 'non_veg';
    if (lPref === 'veg') {
      document.getElementById('lunch_veg').checked = true;
    } else {
      document.getElementById('lunch_nonveg').checked = true;
    }

    const lRice = state.bookingData.lunch_rice || 'kerala_rice';
    if (lRice === 'small_rice') {
      document.getElementById('rice_small').checked = true;
    } else {
      document.getElementById('rice_kerala').checked = true;
    }

    const dPref = state.bookingData.dinner_pref || 'non_veg';
    if (dPref === 'veg') {
      document.getElementById('dinner_veg').checked = true;
    } else {
      document.getElementById('dinner_nonveg').checked = true;
    }
  }

  function updateMealCardVisual(cardId, labelId, isOptedIn) {
    const card = document.getElementById(cardId);
    const label = document.getElementById(labelId);
    if (isOptedIn) {
      card.className = 'meal-card opted-in';
      label.textContent = 'Taking Meal';
      label.style.color = 'var(--success)';
    } else {
      card.className = 'meal-card opted-out';
      label.textContent = 'Skipping Meal';
      label.style.color = 'var(--text-muted)';
    }
  }

  async function saveResidentMealPreferences() {
    const user = state.currentUser;
    if (!user) return;

    const payload = {
      resident_id: user.resident_id,
      date: state.activeMealDate,
      breakfast: document.getElementById('toggleBreakfast').checked,
      lunch: document.getElementById('toggleLunch').checked,
      dinner: document.getElementById('toggleDinner').checked,
      lunch_pref: document.querySelector('input[name="lunch_pref"]:checked')?.value || 'non_veg',
      lunch_rice: document.querySelector('input[name="lunch_rice"]:checked')?.value || 'kerala_rice',
      dinner_pref: document.querySelector('input[name="dinner_pref"]:checked')?.value || 'non_veg',
      is_warden: false
    };

    try {
      const res = await api('/api/meals/resident', 'POST', payload);
      showToast(res.message, 'success');
      await loadMealPollData();
    } catch (err) {}
  }

  async function loadResidentHistory() {
    const user = state.currentUser;
    if (!user) return;

    const data = await api(`/api/movement/history?resident_id=${user.resident_id}`);
    const tbody = document.getElementById('residentHistoryBody');
    tbody.innerHTML = '';

    if (!data.history || data.history.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; color:var(--text-muted); padding:20px;">No movement history records found.</td></tr>';
      return;
    }

    data.history.forEach(item => {
      const tr = document.createElement('tr');
      const typeBadge = item.type === 'overnight'
        ? '<span class="status-badge overnight">Home / Overnight</span>'
        : '<span class="status-badge outside">Day Exit</span>';

      let statusBadge = '<span class="status-badge inside">Returned</span>';
      if (item.status === 'active') {
        statusBadge = '<span class="status-badge outside">Currently Out</span>';
      }

      tr.innerHTML = `
        <td>${typeBadge}</td>
        <td><strong>${formatDateTime(item.departure_time)}</strong></td>
        <td>${item.expected_return || '-'}</td>
        <td>${formatDateTime(item.actual_return)}</td>
        <td>
          <strong>${item.purpose}</strong>
          ${item.destination ? `<br><small style="color:var(--text-muted);">Destination: ${item.destination}</small>` : ''}
          ${item.notes ? `<br><small style="color:var(--text-muted); font-style:italic;">"${item.notes}"</small>` : ''}
        </td>
        <td>${statusBadge}</td>
      `;
      tbody.appendChild(tr);
    });
  }

  // ------------------ RESIDENT COMPLAINTS & REQUESTS ------------------
  async function loadResidentComplaints() {
    if (!state.currentUser || state.currentUser.role !== 'resident') return;
    try {
      const data = await api('/api/complaints');
      state.complaints = data.complaints || [];
      renderResidentComplaints(state.complaints);
    } catch (e) {
      console.warn("Could not load resident complaints:", e);
    }
  }

  function renderResidentComplaints(list) {
    const tbody = document.getElementById('residentComplaintsTableBody');
    if (!tbody) return;
    tbody.innerHTML = '';

    if (list.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--text-muted);">No maintenance requests or complaints submitted yet.</td></tr>';
      return;
    }

    list.forEach(item => {
      const tr = document.createElement('tr');
      let badgeClass = 'complaint-badge-open';
      if (item.status === 'In Progress') badgeClass = 'complaint-badge-progress';
      if (item.status === 'Resolved') badgeClass = 'complaint-badge-resolved';

      tr.innerHTML = `
        <td><small>${formatDateTime(item.created_at)}</small></td>
        <td><span class="tag-badge">${item.category}</span></td>
        <td><strong>${item.subject}</strong></td>
        <td style="max-width:280px; font-size:12px; color:var(--text-muted);">${item.description}</td>
        <td><span class="${badgeClass}">${item.status}</span></td>
        <td><small style="color:var(--text-main);">${item.warden_remarks || '<span style="color:var(--text-light);">-</span>'}</small></td>
        <td><small style="color:var(--text-muted);">${formatDateTime(item.resolved_at)}</small></td>
      `;
      tbody.appendChild(tr);
    });
  }

  function openComplaintModal() {
    document.getElementById('formComplaint').reset();
    document.getElementById('modalComplaint').classList.add('active');
  }

  async function handleComplaintSubmit(e) {
    e.preventDefault();
    const payload = {
      category: document.getElementById('complaintCategory').value,
      subject: document.getElementById('complaintSubject').value.trim(),
      description: document.getElementById('complaintDescription').value.trim()
    };

    try {
      const res = await api('/api/complaints', 'POST', payload);
      showToast(res.message, 'success');
      closeModal('modalComplaint');
      playNotificationChime();
      await loadResidentComplaints();
    } catch (err) {}
  }

  // ------------------ 2. KITCHEN STAFF VIEW ------------------
  async function loadKitchenData() {
    const dateStr = state.kitchenDate;
    document.getElementById('kitchenDateTitle').textContent = `(${dateStr === getTodayString() ? 'Today' : dateStr === getTomorrowString() ? 'Tomorrow' : dateStr})`;
    document.getElementById('printHeaderDate').textContent = `Date: ${dateStr}`;

    const data = await api(`/api/meals/kitchen?date=${dateStr}`);
    const menuRes = await api(`/api/menu?date=${dateStr}`);

    document.getElementById('kitchBreakfastTotal').textContent = data.breakfast.total;
    document.getElementById('kitchBreakfastOptOut').textContent = `Opted out: ${data.breakfast.opted_out}`;
    document.getElementById('kitchBreakfastDish').textContent = menuRes.menu?.breakfast || 'Hostel Breakfast';
    document.getElementById('kitchResidentTotal1').textContent = data.total_residents;

    document.getElementById('kitchLunchTotal').textContent = data.lunch.total;
    document.getElementById('kitchLunchOptOut').textContent = `Opted out: ${data.lunch.opted_out}`;
    document.getElementById('kitchLunchNonVeg').textContent = data.lunch.non_veg_total;
    document.getElementById('kitchLunchNV_Kerala').textContent = data.lunch.non_veg_kerala_rice;
    document.getElementById('kitchLunchNV_Small').textContent = data.lunch.non_veg_small_rice;
    document.getElementById('kitchLunchVeg').textContent = data.lunch.veg_total;
    document.getElementById('kitchLunchV_Kerala').textContent = data.lunch.veg_kerala_rice;
    document.getElementById('kitchLunchV_Small').textContent = data.lunch.veg_small_rice;

    document.getElementById('kitchDinnerTotal').textContent = data.dinner.total;
    document.getElementById('kitchDinnerOptOut').textContent = `Opted out: ${data.dinner.opted_out}`;
    document.getElementById('kitchDinnerNonVeg').textContent = data.dinner.non_veg;
    document.getElementById('kitchDinnerVeg').textContent = data.dinner.veg;

    renderKitchenChecklist(data.records);
  }

  function renderKitchenChecklist(records) {
    const tbody = document.getElementById('kitchenChecklistBody');
    const searchFilter = document.getElementById('kitchenSearchInput').value.toLowerCase();
    tbody.innerHTML = '';

    const filtered = records.filter(r => 
      r.room_number.toLowerCase().includes(searchFilter) ||
      r.name.toLowerCase().includes(searchFilter)
    );

    if (filtered.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; padding:20px; color:var(--text-muted);">No matching resident records found.</td></tr>';
      return;
    }

    filtered.forEach(r => {
      const tr = document.createElement('tr');

      const bTag = r.computed_breakfast === 1 
        ? '<span style="color:var(--success); font-weight:700;">YES</span>'
        : '<span style="color:var(--danger); font-weight:700;">Skip</span>';

      let lTag = '<span style="color:var(--danger); font-weight:700;">Skip</span>';
      let lRice = '-';
      if (r.computed_lunch === 1) {
        lTag = r.lunch_pref === 'veg' 
          ? '<span style="color:var(--veg-color); font-weight:700;">Veg</span>'
          : '<span style="color:var(--nonveg-color); font-weight:700;">Non-Veg</span>';
        lRice = r.lunch_rice === 'small_rice' ? 'Small' : 'Kerala Red';
      }

      let dTag = '<span style="color:var(--danger); font-weight:700;">Skip</span>';
      if (r.computed_dinner === 1) {
        dTag = r.dinner_pref === 'veg'
          ? '<span style="color:var(--veg-color); font-weight:700;">Veg</span>'
          : '<span style="color:var(--nonveg-color); font-weight:700;">Non-Veg</span>';
      }

      const statusTag = `<span class="status-badge ${r.current_status}">${r.current_status}</span>`;

      tr.innerHTML = `
        <td><strong>${r.room_number}</strong></td>
        <td>${r.name}</td>
        <td>${bTag}</td>
        <td>${lTag}</td>
        <td>${lRice}</td>
        <td>${dTag}</td>
        <td>${statusTag}</td>
      `;
      tbody.appendChild(tr);
    });
  }

  // ------------------ 3. WARDEN DASHBOARD ------------------
  async function loadWardenData() {
    const data = await api('/api/movement/status');
    state.movementStatus = data;

    document.getElementById('wardenInsideCount').textContent = data.counts.inside || 0;
    document.getElementById('wardenOutsideCount').textContent = data.counts.outside || 0;
    document.getElementById('wardenOvernightCount').textContent = data.counts.overnight || 0;
    document.getElementById('wardenOverdueCount').textContent = data.overdue_count || 0;

    const overdueContainer = document.getElementById('wardenOverdueContainer');
    const overdueBody = document.getElementById('wardenOverdueTableBody');
    overdueBody.innerHTML = '';

    if (data.overdue_list && data.overdue_list.length > 0) {
      overdueContainer.style.display = 'block';
      data.overdue_list.forEach(item => {
        const tr = document.createElement('tr');
        tr.style.backgroundColor = '#FEF2F2';
        tr.innerHTML = `
          <td><strong>${item.room_number}</strong></td>
          <td><strong>${item.name}</strong></td>
          <td><span class="status-badge overdue">${item.type === 'overnight' ? 'Overnight' : 'Day Exit'}</span></td>
          <td>${formatDateTime(item.departure_time)}</td>
          <td><strong style="color:var(--danger);">${item.expected_return}</strong></td>
          <td>${item.purpose || item.destination || '-'}</td>
          <td><a href="tel:${item.phone}" style="color:var(--primary); font-weight:600;">${item.phone}</a></td>
          <td>
            <button class="btn btn-success btn-sm" onclick="QueensTownApp.wardenConfirmReturn(${item.resident_id})">Check In</button>
          </td>
        `;
        overdueBody.appendChild(tr);
      });
    } else {
      overdueContainer.style.display = 'none';
    }

    const outsideBody = document.getElementById('wardenOutsideTableBody');
    outsideBody.innerHTML = '';
    document.getElementById('outsideCountLabel').textContent = `${data.active_exits.length} Residents`;

    if (data.active_exits.length === 0) {
      outsideBody.innerHTML = '<tr><td colspan="7" style="text-align:center; padding:20px; color:var(--text-muted);">No residents currently outside on day exit.</td></tr>';
    } else {
      data.active_exits.forEach(item => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td><strong>${item.room_number}</strong></td>
          <td>${item.name}</td>
          <td>${formatDateTime(item.departure_time)}</td>
          <td><strong>${item.expected_return}</strong></td>
          <td>${item.purpose}</td>
          <td><a href="tel:${item.phone}" style="color:var(--primary);">${item.phone}</a></td>
          <td>
            <button class="btn btn-outline btn-sm" onclick="QueensTownApp.wardenConfirmReturn(${item.resident_id})">Mark Returned</button>
          </td>
        `;
        outsideBody.appendChild(tr);
      });
    }

    const overnightBody = document.getElementById('wardenOvernightTableBody');
    overnightBody.innerHTML = '';
    document.getElementById('overnightCountLabel').textContent = `${data.active_overnight.length} Residents`;

    if (data.active_overnight.length === 0) {
      overnightBody.innerHTML = '<tr><td colspan="7" style="text-align:center; padding:20px; color:var(--text-muted);">No residents currently away overnight.</td></tr>';
    } else {
      data.active_overnight.forEach(item => {
        const tr = document.createElement('tr');
        tr.innerHTML = `
          <td><strong>${item.room_number}</strong></td>
          <td>${item.name}</td>
          <td>${formatDateTime(item.departure_time)}</td>
          <td><strong>${item.expected_return}</strong></td>
          <td>${item.destination} (${item.purpose})</td>
          <td>${item.emergency_contact || item.phone}</td>
          <td>
            <button class="btn btn-outline btn-sm" onclick="QueensTownApp.wardenConfirmReturn(${item.resident_id})">Mark Returned</button>
          </td>
        `;
        overnightBody.appendChild(tr);
      });
    }

    // Embed Kitchen View in Warden Tab
    const kitchenClone = document.getElementById('kitchenView').cloneNode(true);
    kitchenClone.style.display = 'block';
    kitchenClone.id = 'embeddedWardenKitchen';
    const wardenKitchenContainer = document.getElementById('wardenKitchenContainer');
    wardenKitchenContainer.innerHTML = '';
    wardenKitchenContainer.appendChild(kitchenClone);

    await loadPendingApprovals();
    await loadWardenComplaints();
    await loadWardenVacateData();
    await loadAuditLogs('wardenAuditTableBody');
  }

  // ------------------ PENDING RESIDENT APPROVALS ------------------
  async function loadPendingApprovals() {
    try {
      const data = await api('/api/warden/pending-residents');
      const pendingList = data.pending_residents || [];
      const count = data.count || 0;

      const badge = document.getElementById('wardenPendingBadge');
      if (badge) {
        if (count > 0) {
          badge.style.display = 'inline-block';
          badge.textContent = count;
        } else {
          badge.style.display = 'none';
        }
      }

      const countLabel = document.getElementById('pendingCountLabel');
      if (countLabel) {
        countLabel.textContent = `${count} Pending Verification`;
      }

      const tbody = document.getElementById('wardenPendingTableBody');
      if (!tbody) return;
      tbody.innerHTML = '';

      if (pendingList.length === 0) {
        tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; padding:24px; color:var(--text-muted);">No pending resident registrations. All registrations are verified!</td></tr>';
        return;
      }

      pendingList.forEach(item => {
        const tr = document.createElement('tr');
        const phoneClean = (item.phone || '').replace(/[^0-9]/g, '');
        const waMsg = encodeURIComponent(`Hello ${item.name}, this is Warden Mary from Queens Town Ladies Hostel Kakkanad regarding your registration for ${item.room_number}.`);
        const waLink = phoneClean ? `https://api.whatsapp.com/send?phone=91${phoneClean}&text=${waMsg}` : '#';

        tr.innerHTML = `
          <td><strong style="color:var(--primary); font-size:14px;">${item.room_number}</strong></td>
          <td>
            <div style="font-weight:700;">${item.name}</div>
            <small style="color:var(--text-muted);">Username: ${item.username}</small>
          </td>
          <td>
            <a href="tel:${item.phone}" style="color:var(--text-main); font-weight:600;">${item.phone}</a>
            ${phoneClean ? `<br><a href="${waLink}" target="_blank" style="color:#059669; font-size:11px; font-weight:700;">Verify on WhatsApp</a>` : ''}
          </td>
          <td>
            <a href="tel:${item.emergency_contact}" style="color:var(--text-muted); font-size:12px;">${item.emergency_contact || '-'}</a>
          </td>
          <td><small>${item.college_work || '-'}</small></td>
          <td><small style="color:var(--text-muted);">${formatDateTime(item.registered_at)}</small></td>
          <td>
            <div style="display:flex; gap:6px;">
              <button class="btn btn-success btn-sm" onclick="QueensTownApp.approveResident(${item.id}, '${item.name}', '${item.room_number}')">
                Approve & Activate
              </button>
              <button class="btn btn-outline btn-sm" style="color:var(--danger);" onclick="QueensTownApp.rejectResident(${item.id}, '${item.name}')">
                Decline
              </button>
            </div>
          </td>
        `;
        tbody.appendChild(tr);
      });
    } catch (e) {
      console.warn("Could not load pending approvals:", e);
    }
  }

  async function approveResident(resId, name, room) {
    try {
      const res = await api('/api/warden/approve-resident', 'POST', {
        resident_id: resId,
        action: 'approve'
      });
      showToast(res.message, 'success');
      playNotificationChime();
      await loadPendingApprovals();
      await loadWardenVacateData();
    } catch (e) {}
  }

  async function rejectResident(resId, name) {
    if (!confirm(`Are you sure you want to decline registration for '${name}'?`)) {
      return;
    }
    try {
      const res = await api('/api/warden/approve-resident', 'POST', {
        resident_id: resId,
        action: 'reject'
      });
      showToast(res.message, 'info');
      await loadPendingApprovals();
    } catch (e) {}
  }

  // ------------------ WARDEN COMPLAINTS MANAGEMENT ------------------
  async function loadWardenComplaints() {
    try {
      const data = await api('/api/complaints');
      state.wardenComplaints = data.complaints || [];

      const openCount = state.wardenComplaints.filter(c => c.status === 'Open').length;
      const badge = document.getElementById('wardenComplaintsBadge');
      if (badge) {
        if (openCount > 0) {
          badge.style.display = 'inline-block';
          badge.textContent = openCount;
        } else {
          badge.style.display = 'none';
        }
      }

      renderWardenComplaintsList();
    } catch (e) {
      console.warn("Could not load warden complaints:", e);
    }
  }

  function renderWardenComplaintsList() {
    const tbody = document.getElementById('wardenComplaintsTableBody');
    if (!tbody) return;
    const filter = document.getElementById('wardenComplaintFilter')?.value || 'all';
    tbody.innerHTML = '';

    const list = filter === 'all'
      ? state.wardenComplaints
      : state.wardenComplaints.filter(c => c.status === filter);

    if (list.length === 0) {
      tbody.innerHTML = '<tr><td colspan="9" style="text-align:center; padding:24px; color:var(--text-muted);">No complaints matching current filter.</td></tr>';
      return;
    }

    list.forEach(item => {
      const tr = document.createElement('tr');
      let badgeClass = 'complaint-badge-open';
      if (item.status === 'In Progress') badgeClass = 'complaint-badge-progress';
      if (item.status === 'Resolved') badgeClass = 'complaint-badge-resolved';

      tr.innerHTML = `
        <td>#${item.id}</td>
        <td><strong style="color:var(--primary);">${item.room_number || '-'}</strong></td>
        <td>
          <div style="font-weight:600;">${item.resident_name || '-'}</div>
          ${item.resident_phone ? `<small style="color:var(--text-muted);">Phone: ${item.resident_phone}</small>` : ''}
        </td>
        <td><small style="color:var(--text-muted);">${formatDateTime(item.created_at)}</small></td>
        <td><span class="tag-badge">${item.category}</span></td>
        <td>
          <strong>${item.subject}</strong><br>
          <small style="color:var(--text-muted);">${item.description}</small>
        </td>
        <td><span class="${badgeClass}">${item.status}</span></td>
        <td><small>${item.warden_remarks || '<span style="color:var(--text-light);">-</span>'}</small></td>
        <td>
          <button class="btn btn-outline btn-sm" onclick="QueensTownApp.openUpdateComplaintModal(${item.id})">
            Update Status
          </button>
        </td>
      `;
      tbody.appendChild(tr);
    });
  }

  function openUpdateComplaintModal(complaintId) {
    const item = state.wardenComplaints.find(c => c.id === complaintId);
    if (!item) return;

    document.getElementById('updateComplaintId').value = item.id;
    document.getElementById('updateComplaintResident').value = `${item.room_number || ''} - ${item.resident_name || ''}`;
    document.getElementById('updateComplaintSubject').value = `[${item.category}] ${item.subject}`;
    document.getElementById('updateComplaintDesc').textContent = item.description;
    document.getElementById('updateComplaintStatus').value = item.status;
    document.getElementById('updateComplaintRemarks').value = item.warden_remarks || '';

    document.getElementById('modalUpdateComplaint').classList.add('active');
  }

  async function handleUpdateComplaintSubmit(e) {
    e.preventDefault();
    const payload = {
      complaint_id: document.getElementById('updateComplaintId').value,
      status: document.getElementById('updateComplaintStatus').value,
      warden_remarks: document.getElementById('updateComplaintRemarks').value.trim()
    };

    try {
      const res = await api('/api/complaints/update', 'POST', payload);
      showToast(res.message, 'success');
      closeModal('modalUpdateComplaint');
      await loadWardenComplaints();
    } catch (err) {}
  }

  // ------------------ WARDEN VACATE & CLEARANCE MANAGEMENT ------------------
  async function loadWardenVacateData() {
    try {
      const resData = await api('/api/residents');
      state.residents = resData.residents || [];

      const vacData = await api('/api/warden/vacated-residents');
      state.vacatedResidents = vacData.vacated_residents || [];

      renderWardenVacateActiveList();
      renderWardenVacateArchiveList();
    } catch (e) {
      console.warn("Could not load vacate data:", e);
    }
  }

  function renderWardenVacateActiveList() {
    const tbody = document.getElementById('wardenVacateActiveTableBody');
    if (!tbody) return;
    const search = (document.getElementById('wardenVacateSearch')?.value || '').toLowerCase();
    tbody.innerHTML = '';

    const active = state.residents.filter(r => 
      r.is_active !== 0 &&
      r.current_status !== 'vacated' &&
      (r.room_number.toLowerCase().includes(search) || r.name.toLowerCase().includes(search) || (r.phone && r.phone.includes(search)))
    );

    if (active.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; padding:20px; color:var(--text-muted);">No active residents found.</td></tr>';
      return;
    }

    active.forEach(r => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><strong>${r.room_number}</strong></td>
        <td><strong>${r.name}</strong></td>
        <td>${r.phone || '-'}</td>
        <td>${r.emergency_contact || '-'}</td>
        <td><small>${r.college_work || '-'}</small></td>
        <td><span class="status-badge ${r.current_status}">${r.current_status}</span></td>
        <td>
          <button class="btn btn-danger btn-sm" onclick="QueensTownApp.openVacateModal(${r.id})">
            Process Vacate
          </button>
        </td>
      `;
      tbody.appendChild(tr);
    });
  }

  function renderWardenVacateArchiveList() {
    const tbody = document.getElementById('wardenVacateArchiveTableBody');
    if (!tbody) return;
    tbody.innerHTML = '';

    if (state.vacatedResidents.length === 0) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center; padding:20px; color:var(--text-muted);">No vacated residents recorded in archive.</td></tr>';
      return;
    }

    state.vacatedResidents.forEach(r => {
      const tr = document.createElement('tr');
      const clearanceBadge = r.clearance_status === 'Cleared'
        ? '<span class="status-badge inside" style="background:#ECFDF5; color:#065F46;">Cleared</span>'
        : `<span class="status-badge" style="background:#FFFBEB; color:#92400E;">${r.clearance_status || 'Pending'}</span>`;

      tr.innerHTML = `
        <td><strong>${r.room_number}</strong></td>
        <td><strong>${r.name}</strong></td>
        <td><small>${r.vacate_date || '-'}</small></td>
        <td>${r.vacate_reason || 'Course Completed / Relocated'}</td>
        <td>${clearanceBadge}</td>
        <td>
          <button class="btn btn-outline btn-sm" onclick="QueensTownApp.reinstateResident(${r.id}, '${r.name}')">
            Reinstate Resident
          </button>
        </td>
      `;
      tbody.appendChild(tr);
    });
  }

  function openVacateModal(residentId) {
    const r = state.residents.find(x => x.id === residentId);
    if (!r) return;

    document.getElementById('formVacateResident').reset();
    document.getElementById('vacateResidentId').value = r.id;
    document.getElementById('vacateResidentDisplay').value = `${r.room_number} - ${r.name}`;
    document.getElementById('vacateDate').value = getTodayString();
    document.getElementById('chkKeysHanded').checked = true;
    document.getElementById('chkRoomInspected').checked = true;
    document.getElementById('chkDuesCleared').checked = true;
    document.getElementById('chkDepositProcessed').checked = false;
    document.getElementById('vacateClearanceStatus').value = 'Cleared';
    document.getElementById('vacateRemarks').value = '';

    document.getElementById('modalVacateResident').classList.add('active');
  }

  async function handleVacateSubmit(e) {
    e.preventDefault();
    const resId = document.getElementById('vacateResidentId').value;
    const vacateDate = document.getElementById('vacateDate').value;
    const vacateReason = document.getElementById('vacateReason').value;
    const clearanceStatus = document.getElementById('vacateClearanceStatus').value;
    const remarks = document.getElementById('vacateRemarks').value.trim();

    const payload = {
      resident_id: parseInt(resId, 10),
      vacate_date: vacateDate,
      vacate_reason: remarks ? `${vacateReason} (${remarks})` : vacateReason,
      clearance_status: clearanceStatus
    };

    try {
      const res = await api('/api/warden/vacate-resident', 'POST', payload);
      showToast(res.message, 'success');
      closeModal('modalVacateResident');
      await loadWardenVacateData();
      await loadWardenData();
    } catch (err) {}
  }

  async function reinstateResident(residentId, residentName) {
    if (!confirm(`Are you sure you want to reinstate resident '${residentName}'? Their room access will be re-activated.`)) {
      return;
    }

    try {
      const res = await api('/api/warden/reinstate-resident', 'POST', { resident_id: residentId });
      showToast(res.message, 'success');
      await loadWardenVacateData();
      await loadWardenData();
    } catch (err) {}
  }

  // ------------------ 4. SYSTEM ADMIN PANEL ------------------
  async function loadAdminData() {
    await loadAdminResidentsTable();
    await loadAdminMenuTemplate();
    await loadAdminSettings();
    await loadAuditLogs('adminAuditTableBody');
  }

  async function loadAdminResidentsTable() {
    const data = await api('/api/residents');
    state.residents = data.residents || [];
    renderAdminResidentsList(state.residents);
  }

  function renderAdminResidentsList(residents) {
    const tbody = document.getElementById('adminResidentsTableBody');
    const searchFilter = (document.getElementById('adminResidentSearch')?.value || '').toLowerCase();
    tbody.innerHTML = '';

    const filtered = residents.filter(r => 
      r.room_number.toLowerCase().includes(searchFilter) ||
      r.name.toLowerCase().includes(searchFilter) ||
      (r.phone && r.phone.includes(searchFilter))
    );

    if (filtered.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" style="text-align:center; padding:20px; color:var(--text-muted);">No residents found.</td></tr>';
      return;
    }

    filtered.forEach(r => {
      const tr = document.createElement('tr');
      const statusBadge = `<span class="status-badge ${r.current_status}">${r.current_status}</span>`;

      tr.innerHTML = `
        <td><strong>${r.room_number}</strong></td>
        <td>
          <div style="font-weight:700;">${r.name}</div>
          <small style="color:var(--text-muted);">Username: ${r.room_number.toLowerCase().replace(' ', '')}</small>
        </td>
        <td><a href="tel:${r.phone}">${r.phone || '-'}</a></td>
        <td>${r.emergency_contact || '-'}</td>
        <td>${r.college_work || '-'}</td>
        <td>${statusBadge}</td>
        <td>
          <div style="display:flex; gap:6px;">
            <button class="btn btn-outline btn-sm" onclick="QueensTownApp.openEditResidentModal(${r.id})">Edit</button>
            <button class="btn btn-danger btn-sm" onclick="QueensTownApp.openVacateModal(${r.id})">Process Vacate</button>
          </div>
        </td>
      `;
      tbody.appendChild(tr);
    });
  }

  async function loadAdminMenuTemplate() {
    const data = await api('/api/weekly-menu');
    state.weeklyMenu = data.weekly_menu || [];
    const tbody = document.getElementById('adminMenuTemplateBody');
    tbody.innerHTML = '';

    state.weeklyMenu.forEach(item => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><strong>${item.day_name}</strong></td>
        <td>${item.breakfast}</td>
        <td>${item.lunch_veg}</td>
        <td>${item.lunch_non_veg}</td>
        <td>${item.dinner_veg}</td>
        <td>${item.dinner_non_veg}</td>
        <td>
          <button class="btn btn-outline btn-sm" onclick="QueensTownApp.openEditMenuDayModal(${item.day_of_week})">Edit</button>
        </td>
      `;
      tbody.appendChild(tr);
    });
  }

  async function loadAdminSettings() {
    const data = await api('/api/admin/settings');
    const s = data.settings || {};
    if (s.cutoff_hour) document.getElementById('settingCutoffHour').value = s.cutoff_hour;
    if (s.hostel_name) document.getElementById('settingHostelName').value = s.hostel_name;
    if (s.hostel_location) document.getElementById('settingHostelLocation').value = s.hostel_location;
    if (s.warden_phone) document.getElementById('settingWardenPhone').value = s.warden_phone;
  }

  async function handleAdminSettingsSubmit(e) {
    e.preventDefault();
    const settings = {
      cutoff_hour: document.getElementById('settingCutoffHour').value,
      hostel_name: document.getElementById('settingHostelName').value,
      hostel_location: document.getElementById('settingHostelLocation').value,
      warden_phone: document.getElementById('settingWardenPhone').value
    };

    try {
      const res = await api('/api/admin/settings', 'POST', { settings });
      showToast(res.message, 'success');
      state.cutoffHour = parseInt(settings.cutoff_hour, 10) || 13;
      updateCutoffCountdown();
    } catch (err) {}
  }

  // ------------------ ADMIN RESIDENT ACTIONS ------------------
  function openAddResidentModal() {
    document.getElementById('formAddResident').reset();
    document.getElementById('newResPassword').value = 'pass123';
    document.getElementById('modalAddResident').classList.add('active');
  }

  async function handleAddResidentSubmit(e) {
    e.preventDefault();
    const payload = {
      name: document.getElementById('newResName').value.trim(),
      room_number: document.getElementById('newResRoom').value.trim(),
      phone: document.getElementById('newResPhone').value.trim(),
      emergency_contact: document.getElementById('newResEmergency').value.trim(),
      college_work: document.getElementById('newResCollege').value.trim(),
      username: document.getElementById('newResUsername').value.trim(),
      password: document.getElementById('newResPassword').value.trim()
    };

    try {
      const res = await api('/api/admin/residents', 'POST', payload);
      showToast(res.message, 'success');
      closeModal('modalAddResident');
      await loadAdminResidentsTable();
    } catch (err) {}
  }

  function openEditResidentModal(resId) {
    const r = state.residents.find(x => x.id === resId);
    if (!r) return;

    document.getElementById('editResId').value = r.id;
    document.getElementById('editResName').value = r.name;
    document.getElementById('editResRoom').value = r.room_number;
    document.getElementById('editResPhone').value = r.phone || '';
    document.getElementById('editResEmergency').value = r.emergency_contact || '';
    document.getElementById('editResCollege').value = r.college_work || '';
    document.getElementById('editResPassword').value = '';

    document.getElementById('modalEditResident').classList.add('active');
  }

  async function handleEditResidentSubmit(e) {
    e.preventDefault();
    const payload = {
      id: document.getElementById('editResId').value,
      name: document.getElementById('editResName').value.trim(),
      room_number: document.getElementById('editResRoom').value.trim(),
      phone: document.getElementById('editResPhone').value.trim(),
      emergency_contact: document.getElementById('editResEmergency').value.trim(),
      college_work: document.getElementById('editResCollege').value.trim(),
      password: document.getElementById('editResPassword').value.trim()
    };

    try {
      const res = await api('/api/admin/residents', 'PUT', payload);
      showToast(res.message, 'success');
      closeModal('modalEditResident');
      await loadAdminResidentsTable();
    } catch (err) {}
  }

  // ------------------ ADMIN MASTER MENU ACTIONS ------------------
  function openEditMenuDayModal(dayOfWeek) {
    const item = state.weeklyMenu.find(x => x.day_of_week === dayOfWeek);
    if (!item) return;

    document.getElementById('editMenuDayTitle').textContent = `Edit ${item.day_name} Master Menu`;
    document.getElementById('editDayOfWeek').value = item.day_of_week;
    document.getElementById('editDayBreakfast').value = item.breakfast;
    document.getElementById('editDayLunchVeg').value = item.lunch_veg;
    document.getElementById('editDayLunchNonVeg').value = item.lunch_non_veg;
    document.getElementById('editDayDinnerVeg').value = item.dinner_veg;
    document.getElementById('editDayDinnerNonVeg').value = item.dinner_non_veg;

    document.getElementById('modalEditMenuDay').classList.add('active');
  }

  async function handleEditMenuDaySubmit(e) {
    e.preventDefault();
    const payload = {
      day_of_week: document.getElementById('editDayOfWeek').value,
      breakfast: document.getElementById('editDayBreakfast').value,
      lunch_veg: document.getElementById('editDayLunchVeg').value,
      lunch_non_veg: document.getElementById('editDayLunchNonVeg').value,
      dinner_veg: document.getElementById('editDayDinnerVeg').value,
      dinner_non_veg: document.getElementById('editDayDinnerNonVeg').value
    };

    try {
      const res = await api('/api/admin/menu/template', 'POST', payload);
      showToast(res.message, 'success');
      closeModal('modalEditMenuDay');
      await loadWeeklyMenu();
      await loadAdminMenuTemplate();
    } catch (err) {}
  }

  // ------------------ MOVEMENT REGISTERS & MODALS ------------------
  function openExitModal() {
    const user = state.currentUser;
    if (!user) return;

    document.getElementById('exitResidentDisplay').value = `${user.room_number || ''} - ${user.name}`;
    
    const returnTime = new Date();
    returnTime.setHours(returnTime.getHours() + 3);
    const timeStr = `${String(returnTime.getHours()).padStart(2, '0')}:${String(returnTime.getMinutes()).padStart(2, '0')}`;
    document.getElementById('exitExpectedReturn').value = timeStr;

    document.getElementById('modalExit').classList.add('active');
  }

  function openOvernightModal() {
    const user = state.currentUser;
    if (!user) return;

    document.getElementById('overnightResidentDisplay').value = `${user.room_number || ''} - ${user.name}`;
    
    const dep = new Date();
    dep.setMinutes(dep.getMinutes() - dep.getTimezoneOffset());
    document.getElementById('overnightDepDateTime').value = dep.toISOString().slice(0, 16);

    const exp = new Date();
    exp.setDate(exp.getDate() + 2);
    exp.setHours(20, 0, 0, 0);
    exp.setMinutes(exp.getMinutes() - exp.getTimezoneOffset());
    document.getElementById('overnightExpectedReturn').value = exp.toISOString().slice(0, 16);

    document.getElementById('modalOvernight').classList.add('active');
  }

  function closeModal(modalId) {
    document.getElementById(modalId).classList.remove('active');
  }

  async function handleExitSubmit(e) {
    e.preventDefault();
    const expTime = document.getElementById('exitExpectedReturn').value;
    const today = getTodayString();
    const fullExpectedReturn = `${today} ${expTime}`;

    const payload = {
      resident_id: state.currentUser.resident_id,
      purpose: document.getElementById('exitPurpose').value,
      expected_return: fullExpectedReturn,
      notes: document.getElementById('exitNotes').value
    };

    try {
      const res = await api('/api/movement/exit', 'POST', payload);
      showToast(res.message, 'success');
      closeModal('modalExit');
      await loadResidentData();
    } catch (err) {}
  }

  async function handleOvernightSubmit(e) {
    e.preventDefault();
    const depVal = document.getElementById('overnightDepDateTime').value.replace('T', ' ') + ':00';
    const expVal = document.getElementById('overnightExpectedReturn').value.replace('T', ' ');

    const payload = {
      resident_id: state.currentUser.resident_id,
      destination: document.getElementById('overnightDestination').value,
      purpose: document.getElementById('overnightPurpose').value,
      departure_datetime: depVal,
      expected_return: expVal,
      notes: document.getElementById('overnightNotes').value,
      opt_out_meals: document.getElementById('overnightOptOutMeals').checked
    };

    try {
      const res = await api('/api/movement/overnight', 'POST', payload);
      showToast(res.message, 'success');
      closeModal('modalOvernight');
      await loadResidentData();
    } catch (err) {}
  }

  async function confirmReturnCheckIn() {
    try {
      const res = await api('/api/movement/return', 'POST', { resident_id: state.currentUser.resident_id });
      showToast(res.message, 'success');
      await loadResidentData();
    } catch (err) {}
  }

  async function wardenConfirmReturn(resId) {
    try {
      const res = await api('/api/movement/return', 'POST', { resident_id: resId });
      showToast('Resident check-in confirmed!', 'success');
      await loadWardenData();
    } catch (err) {}
  }

  async function handleMenuOverrideSubmit(e) {
    e.preventDefault();
    const payload = {
      date: document.getElementById('overrideDate').value,
      breakfast: document.getElementById('overrideBreakfast').value,
      lunch_veg: document.getElementById('overrideLunchVeg').value,
      lunch_non_veg: document.getElementById('overrideLunchNonVeg').value,
      dinner_veg: document.getElementById('overrideDinnerVeg').value,
      dinner_non_veg: document.getElementById('overrideDinnerNonVeg').value,
      special_note: document.getElementById('overrideNote').value
    };

    try {
      const res = await api('/api/menu/override', 'POST', payload);
      showToast(res.message, 'success');
      await loadWardenData();
    } catch (err) {}
  }

  // ------------------ NOTIFICATION MANAGEMENT ------------------
  async function loadNotifications() {
    if (!state.token) return;
    try {
      const data = await api('/api/notifications');
      state.notifications = data.notifications || [];
      state.unreadNotifCount = data.unread_count || 0;

      const badge = document.getElementById('notifBadge');
      if (state.unreadNotifCount > 0) {
        badge.style.display = 'flex';
        badge.textContent = state.unreadNotifCount > 9 ? '9+' : state.unreadNotifCount;
      } else {
        badge.style.display = 'none';
      }

      renderNotificationList();
    } catch (e) {
      console.warn("Could not load notifications:", e);
    }
  }

  function renderNotificationList() {
    const container = document.getElementById('notifListContainer');
    if (!container) return;
    container.innerHTML = '';

    if (state.notifications.length === 0) {
      container.innerHTML = '<div style="padding: 24px; text-align: center; color: var(--text-muted); font-size: 13px;">No notifications yet.</div>';
      return;
    }

    state.notifications.forEach(n => {
      const item = document.createElement('div');
      const isUnread = n.is_read === 0;
      const isCutoff = n.type === 'cutoff_warning';
      item.className = `notif-item ${isUnread ? 'unread' : ''} ${isCutoff ? 'cutoff-alert' : ''}`;

      item.innerHTML = `
        <div class="notif-title-row">
          <span style="font-weight:600;">${n.title}</span>
          ${isUnread ? '<span style="display:inline-block; width:8px; height:8px; border-radius:50%; background:var(--primary);"></span>' : ''}
        </div>
        <div class="notif-msg">${n.message}</div>
        <div class="notif-time">${formatDateTime(n.created_at)}</div>
      `;
      container.appendChild(item);
    });
  }

  function toggleNotificationDropdown() {
    const dropdown = document.getElementById('notifDropdown');
    dropdown.classList.toggle('active');
  }

  async function markNotificationsRead() {
    try {
      await api('/api/notifications/mark-read', 'POST', { all: true });
      state.unreadNotifCount = 0;
      state.notifications.forEach(n => n.is_read = 1);
      const badge = document.getElementById('notifBadge');
      if (badge) badge.style.display = 'none';
      renderNotificationList();
      showToast('All notifications marked as read.', 'info');
    } catch (e) {}
  }

  async function handleBroadcastAlertSubmit(e) {
    e.preventDefault();
    const title = document.getElementById('broadcastTitle').value.trim();
    const message = document.getElementById('broadcastMessage').value.trim();

    try {
      const res = await api('/api/notifications/broadcast', 'POST', {
        title,
        message,
        type: 'cutoff_warning'
      });
      showToast(res.message, 'success');
      playNotificationChime();
      await loadNotifications();
    } catch (e) {}
  }

  function handleWhatsAppShare() {
    const text = `Queens Town Premium Ladies Hostel, Kakkanad\n\nFriendly Cutoff Reminder: Tomorrow's meal booking cutoff is at 1:00 PM today.\n\nRemember, meals are booked by default! If you plan to skip or want Veg / Non-Veg options, please update on the portal before 1:00 PM:\nhttp://localhost:8080\n\n- Queens Town Warden Mary`;
    const url = `https://api.whatsapp.com/send?text=${encodeURIComponent(text)}`;
    window.open(url, '_blank');
  }

  // ------------------ AUDIT LOGS & WEEKLY MENU ------------------
  async function loadWeeklyMenu() {
    const data = await api('/api/weekly-menu');
    state.weeklyMenu = data.weekly_menu || [];
    const tbody = document.getElementById('weeklyMenuTableBody');
    tbody.innerHTML = '';
    state.weeklyMenu.forEach(item => {
      const tr = document.createElement('tr');
      const riceBadge = item.lunch_has_rice_choice ? '<br><small style="color:#0284C7;">Kerala Red Rice & Small Rice</small>' : '';
      tr.innerHTML = `
        <td><strong>${item.day_name}</strong></td>
        <td>${item.breakfast}</td>
        <td>
          <div style="color:var(--nonveg-color); font-weight:600;">${item.lunch_non_veg}</div>
          <div style="color:var(--veg-color); font-size:12px; margin-top:2px;">${item.lunch_veg}</div>
          ${riceBadge}
        </td>
        <td>
          <div style="color:var(--nonveg-color); font-weight:600;">${item.dinner_non_veg}</div>
          <div style="color:var(--veg-color); font-size:12px; margin-top:2px;">${item.dinner_veg}</div>
        </td>
      `;
      tbody.appendChild(tr);
    });
  }

  async function loadAuditLogs(targetTbodyId) {
    const tbody = document.getElementById(targetTbodyId);
    if (!tbody) return;
    const data = await api('/api/audit-logs');
    tbody.innerHTML = '';

    if (!data.audit_logs || data.audit_logs.length === 0) {
      tbody.innerHTML = '<tr><td colspan="4" style="text-align:center; padding:20px; color:var(--text-muted);">No audit events recorded yet.</td></tr>';
      return;
    }

    data.audit_logs.forEach(log => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><small>${formatDateTime(log.timestamp)}</small></td>
        <td><span class="tag-badge">${log.user_role}</span></td>
        <td><strong>${log.action}</strong></td>
        <td>${log.details}</td>
      `;
      tbody.appendChild(tr);
    });
  }

  // ------------------ EVENT LISTENERS SETUP ------------------
  function setupEventListeners() {
    // Auth & Registration Tabs
    document.getElementById('loginForm')?.addEventListener('submit', handleLoginSubmit);
    document.getElementById('registerForm')?.addEventListener('submit', handleRegisterSubmit);
    document.getElementById('btnSignOut')?.addEventListener('click', handleSignOut);

    document.getElementById('tabBtnLogin')?.addEventListener('click', () => switchAuthTab('login'));
    document.getElementById('tabBtnRegister')?.addEventListener('click', () => switchAuthTab('register'));
    document.getElementById('linkGoToRegister')?.addEventListener('click', () => switchAuthTab('register'));
    document.getElementById('linkGoToLogin')?.addEventListener('click', () => switchAuthTab('login'));

    // Tab buttons handler
    document.addEventListener('click', (e) => {
      const tabBtn = e.target.closest('.tab-btn');
      if (tabBtn && tabBtn.dataset.tab) {
        const parentSection = tabBtn.closest('.view-section');
        parentSection.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
        parentSection.querySelectorAll('.tab-content').forEach(c => c.style.display = 'none');

        tabBtn.classList.add('active');
        const target = document.getElementById(tabBtn.dataset.tab);
        if (target) target.style.display = 'block';
      }
    });

    // Resident Meal Date Toggles
    document.getElementById('btnDateToday').addEventListener('click', () => {
      document.getElementById('btnDateToday').classList.add('active');
      document.getElementById('btnDateTomorrow').classList.remove('active');
      state.activeMealDate = getTodayString();
      document.getElementById('customMealDate').value = state.activeMealDate;
      loadMealPollData();
    });

    document.getElementById('btnDateTomorrow').addEventListener('click', () => {
      document.getElementById('btnDateTomorrow').classList.add('active');
      document.getElementById('btnDateToday').classList.remove('active');
      state.activeMealDate = getTomorrowString();
      document.getElementById('customMealDate').value = state.activeMealDate;
      loadMealPollData();
    });

    document.getElementById('customMealDate').addEventListener('change', (e) => {
      document.getElementById('btnDateToday').classList.remove('active');
      document.getElementById('btnDateTomorrow').classList.remove('active');
      state.activeMealDate = e.target.value;
      loadMealPollData();
    });

    // Kitchen Date Buttons
    document.getElementById('btnKitchenToday').addEventListener('click', () => {
      document.getElementById('btnKitchenToday').classList.add('active');
      document.getElementById('btnKitchenTomorrow').classList.remove('active');
      state.kitchenDate = getTodayString();
      document.getElementById('kitchenCustomDate').value = state.kitchenDate;
      loadKitchenData();
    });

    document.getElementById('btnKitchenTomorrow').addEventListener('click', () => {
      document.getElementById('btnKitchenTomorrow').classList.add('active');
      document.getElementById('btnKitchenToday').classList.remove('active');
      state.kitchenDate = getTomorrowString();
      document.getElementById('kitchenCustomDate').value = state.kitchenDate;
      loadKitchenData();
    });

    document.getElementById('kitchenCustomDate').addEventListener('change', (e) => {
      document.getElementById('btnKitchenToday').classList.remove('active');
      document.getElementById('btnKitchenTomorrow').classList.remove('active');
      state.kitchenDate = e.target.value;
      loadKitchenData();
    });

    // Filters
    document.getElementById('kitchenSearchInput').addEventListener('input', () => loadKitchenData());
    document.getElementById('adminResidentSearch')?.addEventListener('input', () => {
      renderAdminResidentsList(state.residents);
    });
    document.getElementById('wardenComplaintFilter')?.addEventListener('change', renderWardenComplaintsList);
    document.getElementById('wardenVacateSearch')?.addEventListener('input', renderWardenVacateActiveList);

    // Visual card sync
    document.getElementById('toggleBreakfast').addEventListener('change', (e) => {
      updateMealCardVisual('cardBreakfast', 'labelBreakfast', e.target.checked);
    });
    document.getElementById('toggleLunch').addEventListener('change', (e) => {
      updateMealCardVisual('cardLunch', 'labelLunch', e.target.checked);
    });
    document.getElementById('toggleDinner').addEventListener('change', (e) => {
      updateMealCardVisual('cardDinner', 'labelDinner', e.target.checked);
    });

    // Submit actions
    document.getElementById('btnSaveMealPreferences').addEventListener('click', saveResidentMealPreferences);
    document.getElementById('formExit').addEventListener('submit', handleExitSubmit);
    document.getElementById('formOvernight').addEventListener('submit', handleOvernightSubmit);
    document.getElementById('menuOverrideForm').addEventListener('submit', handleMenuOverrideSubmit);
    document.getElementById('btnOpenExitModal').addEventListener('click', openExitModal);

    // Complaints events
    document.getElementById('btnOpenComplaintModal')?.addEventListener('click', openComplaintModal);
    document.getElementById('formComplaint')?.addEventListener('submit', handleComplaintSubmit);
    document.getElementById('formUpdateComplaint')?.addEventListener('submit', handleUpdateComplaintSubmit);

    // Vacate events
    document.getElementById('formVacateResident')?.addEventListener('submit', handleVacateSubmit);

    // Admin modals
    document.getElementById('btnOpenAddResidentModal').addEventListener('click', openAddResidentModal);
    document.getElementById('formAddResident').addEventListener('submit', handleAddResidentSubmit);
    document.getElementById('formEditResident').addEventListener('submit', handleEditResidentSubmit);
    document.getElementById('formEditMenuDay').addEventListener('submit', handleEditMenuDaySubmit);
    document.getElementById('adminSettingsForm').addEventListener('submit', handleAdminSettingsSubmit);

    // Close modals
    document.querySelectorAll('[data-close-modal]').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.modal-overlay').forEach(m => m.classList.remove('active'));
      });
    });

    // Notification event listeners
    document.getElementById('btnNotifBell')?.addEventListener('click', (e) => {
      e.stopPropagation();
      toggleNotificationDropdown();
    });

    document.getElementById('btnMarkAllRead')?.addEventListener('click', (e) => {
      e.stopPropagation();
      markNotificationsRead();
    });

    document.getElementById('btnEnableBrowserNotif')?.addEventListener('click', () => {
      requestBrowserNotificationPermission();
    });

    document.getElementById('btnTestSound')?.addEventListener('click', () => {
      playNotificationChime();
      showToast('Chime sound played successfully.', 'info');
    });

    document.getElementById('formBroadcastAlert')?.addEventListener('submit', handleBroadcastAlertSubmit);
    document.getElementById('btnShareWhatsApp')?.addEventListener('click', handleWhatsAppShare);

    // Close notification dropdown when clicking outside
    document.addEventListener('click', (e) => {
      const dropdown = document.getElementById('notifDropdown');
      const bell = document.getElementById('btnNotifBell');
      if (dropdown && dropdown.classList.contains('active') && !dropdown.contains(e.target) && e.target !== bell) {
        dropdown.classList.remove('active');
      }
    });
  }

  // Global methods for inline HTML events
  window.QueensTownApp = {
    fillDemoLogin,
    switchAuthTab,
    wardenConfirmReturn,
    openEditResidentModal,
    openEditMenuDayModal,
    approveResident,
    rejectResident,
    openComplaintModal,
    openUpdateComplaintModal,
    openVacateModal,
    reinstateResident
  };

  document.addEventListener('DOMContentLoaded', init);
})();
