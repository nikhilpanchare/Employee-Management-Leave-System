/* ==========================================================
   ELMS Dashboard JS — Premium Interactions
   ========================================================== */

document.addEventListener('DOMContentLoaded', function () {

  /* ── 1. Dark Mode Toggle ──────────────────────────────── */
  const themeToggleBtn = document.getElementById('themeToggle');
  if (themeToggleBtn) {
    const applyTheme = (isDark) => {
      document.body.classList.toggle('dark-mode', isDark);
      themeToggleBtn.innerHTML = isDark
        ? '<i class="bi bi-sun-fill"></i>'
        : '<i class="bi bi-moon-fill"></i>';
      themeToggleBtn.title = isDark ? 'Switch to Light Mode' : 'Switch to Dark Mode';
    };
    applyTheme(localStorage.getItem('theme') === 'dark');
    themeToggleBtn.addEventListener('click', () => {
      const isDark = !document.body.classList.contains('dark-mode');
      applyTheme(isDark);
      localStorage.setItem('theme', isDark ? 'dark' : 'light');
    });
  }

  /* ── 2. Sidebar Collapse ──────────────────────────────── */
  const sidebar = document.getElementById('sidebar');
  const collapseBtn = document.getElementById('sidebarCollapse');
  const collapseMobileBtn = document.getElementById('sidebarCollapseMobile');

  if (collapseBtn && sidebar) {
    collapseBtn.addEventListener('click', () => sidebar.classList.toggle('active'));
  }
  if (collapseMobileBtn && sidebar) {
    collapseMobileBtn.addEventListener('click', () => sidebar.classList.toggle('active'));
  }

  // Close sidebar on outside click (mobile)
  document.addEventListener('click', (e) => {
    if (window.innerWidth < 992 && sidebar && sidebar.classList.contains('active')) {
      if (!sidebar.contains(e.target) && e.target !== collapseMobileBtn && !collapseMobileBtn?.contains(e.target)) {
        sidebar.classList.remove('active');
      }
    }
  });

  /* ── 3. Auto-dismiss Toasts ───────────────────────────── */
  const toastAlerts = document.querySelectorAll('.toast-alert');
  toastAlerts.forEach((toast, i) => {
    setTimeout(() => {
      toast.classList.add('hiding');
      setTimeout(() => toast.remove(), 300);
    }, 4500 + i * 300);

    // Close button
    const closeBtn = toast.querySelector('.btn-close');
    if (closeBtn) {
      closeBtn.addEventListener('click', () => {
        toast.classList.add('hiding');
        setTimeout(() => toast.remove(), 300);
      });
    }
  });

  /* ── 4. Animated Stat Counters ────────────────────────── */
  const counters = document.querySelectorAll('.stat-counter');
  if (counters.length > 0) {
    const animateCounter = (el) => {
      const target = parseFloat(el.getAttribute('data-target') || el.innerText);
      if (isNaN(target)) return;
      const duration = 1200;
      const start = performance.now();
      const startVal = 0;
      const isDecimal = String(target).includes('.');
      const update = (now) => {
        const elapsed = now - start;
        const progress = Math.min(elapsed / duration, 1);
        const eased = 1 - Math.pow(1 - progress, 3); // ease-out cubic
        const val = startVal + (target - startVal) * eased;
        el.textContent = isDecimal ? val.toFixed(1) : Math.floor(val);
        if (progress < 1) requestAnimationFrame(update);
        else el.textContent = isDecimal ? target.toFixed(1) : target;
      };
      requestAnimationFrame(update);
    };

    const counterObserver = new IntersectionObserver((entries) => {
      entries.forEach(entry => {
        if (entry.isIntersecting) {
          animateCounter(entry.target);
          counterObserver.unobserve(entry.target);
        }
      });
    }, { threshold: 0.3 });

    counters.forEach(c => {
      c.setAttribute('data-target', c.innerText.replace(/[^0-9.]/g, ''));
      counterObserver.observe(c);
    });
  }

  /* ── 5. Leave Duration Calculator ────────────────────── */
  const startDateInput  = document.getElementById('id_start_date');
  const endDateInput    = document.getElementById('id_end_date');
  const durationDisplay = document.getElementById('calculated_duration');

  if (startDateInput && endDateInput && durationDisplay) {
    function calculateDuration() {
      const s = startDateInput.value, e = endDateInput.value;
      if (s && e) {
        const start = new Date(s), end = new Date(e);
        if (start <= end) {
          const days = Math.ceil(Math.abs(end - start) / (1000 * 60 * 60 * 24)) + 1;
          durationDisplay.textContent = `${days} Day${days !== 1 ? 's' : ''}`;
          durationDisplay.style.color = 'var(--primary-color)';
        } else {
          durationDisplay.textContent = 'Invalid range';
          durationDisplay.style.color = 'var(--danger-color)';
        }
      } else {
        durationDisplay.textContent = '0 Days';
        durationDisplay.style.color = '';
      }
    }
    startDateInput.addEventListener('change', calculateDuration);
    endDateInput.addEventListener('change', calculateDuration);
  }

  /* ── 6. Password Visibility Toggle ───────────────────── */
  document.querySelectorAll('.pwd-toggle-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const input = btn.closest('.input-group')?.querySelector('input[type="password"], input[type="text"]');
      if (!input) return;
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.querySelector('i').className = show ? 'bi bi-eye-slash' : 'bi bi-eye';
    });
  });

  /* ── 7. OTP Digit Box Auto-focus ─────────────────────── */
  const otpBoxes = document.querySelectorAll('.otp-box');
  if (otpBoxes.length > 0) {
    otpBoxes.forEach((box, idx) => {
      box.addEventListener('input', (e) => {
        const val = e.target.value.replace(/\D/g, '');
        e.target.value = val.slice(-1);
        if (val && idx < otpBoxes.length - 1) otpBoxes[idx + 1].focus();
        syncOtpHidden();
      });
      box.addEventListener('keydown', (e) => {
        if (e.key === 'Backspace' && !box.value && idx > 0) otpBoxes[idx - 1].focus();
        if (e.key === 'ArrowLeft'  && idx > 0) otpBoxes[idx - 1].focus();
        if (e.key === 'ArrowRight' && idx < otpBoxes.length - 1) otpBoxes[idx + 1].focus();
      });
      box.addEventListener('paste', (e) => {
        e.preventDefault();
        const pasted = (e.clipboardData || window.clipboardData).getData('text').replace(/\D/g, '');
        [...pasted].forEach((ch, i) => { if (otpBoxes[idx + i]) otpBoxes[idx + i].value = ch; });
        const nextEmpty = [...otpBoxes].findIndex((b, i) => i >= idx && !b.value);
        if (nextEmpty !== -1) otpBoxes[nextEmpty].focus();
        else otpBoxes[otpBoxes.length - 1].focus();
        syncOtpHidden();
      });
    });

    function syncOtpHidden() {
      const hiddenInput = document.getElementById('id_otp_code');
      if (hiddenInput) hiddenInput.value = [...otpBoxes].map(b => b.value).join('');
    }
  }

  /* ── 8. Button Loading States ─────────────────────────── */
  document.querySelectorAll('form[data-loading]').forEach(form => {
    form.addEventListener('submit', () => {
      const btn = form.querySelector('button[type="submit"]');
      if (btn) {
        const originalText = btn.innerHTML;
        btn.classList.add('loading');
        btn.innerHTML = '<span>Processing...</span>';
        btn.disabled = true;
        // Restore after 10s (safety net)
        setTimeout(() => {
          btn.classList.remove('loading');
          btn.innerHTML = originalText;
          btn.disabled = false;
        }, 10000);
      }
    });
  });

  /* ── 9. Scroll Reveal Animation ──────────────────────── */
  const revealEls = document.querySelectorAll('.reveal');
  if (revealEls.length > 0) {
    const revealObserver = new IntersectionObserver((entries) => {
      entries.forEach((entry, i) => {
        if (entry.isIntersecting) {
          setTimeout(() => entry.target.classList.add('visible'), i * 80);
          revealObserver.unobserve(entry.target);
        }
      });
    }, { threshold: 0.15 });
    revealEls.forEach(el => revealObserver.observe(el));
  }

  /* ── 10. Search Filter for Tables ─────────────────────── */
  const tableSearchInput = document.getElementById('tableSearch');
  if (tableSearchInput) {
    tableSearchInput.addEventListener('input', function () {
      const q = this.value.toLowerCase();
      const rows = document.querySelectorAll('#searchableTable tbody tr');
      let visibleCount = 0;
      rows.forEach(row => {
        const match = row.textContent.toLowerCase().includes(q);
        row.style.display = match ? '' : 'none';
        if (match) visibleCount++;
      });
      const emptyMsg = document.getElementById('tableEmptyMsg');
      if (emptyMsg) emptyMsg.style.display = visibleCount === 0 ? '' : 'none';
    });
  }

  /* ── 11. Auto-expand Textarea ────────────────────────── */
  document.querySelectorAll('textarea.auto-expand').forEach(ta => {
    ta.style.overflow = 'hidden';
    const resize = () => { ta.style.height = 'auto'; ta.style.height = ta.scrollHeight + 'px'; };
    ta.addEventListener('input', resize);
    resize();
  });

  /* ── 12. Confirm Dialogs ──────────────────────────────── */
  document.querySelectorAll('[data-confirm]').forEach(el => {
    el.addEventListener('click', (e) => {
      if (!confirm(el.getAttribute('data-confirm'))) e.preventDefault();
    });
  });

});
