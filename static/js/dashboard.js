document.addEventListener('DOMContentLoaded', function () {
    // 1. Dark Mode Toggle Logic
    const themeToggleBtn = document.getElementById('themeToggle');
    if (themeToggleBtn) {
        // Check current local storage setting
        const currentTheme = localStorage.getItem('theme');
        if (currentTheme === 'dark') {
            document.body.classList.add('dark-mode');
            themeToggleBtn.innerHTML = '<i class="bi bi-sun-fill"></i>';
        } else {
            document.body.classList.remove('dark-mode');
            themeToggleBtn.innerHTML = '<i class="bi bi-moon-fill"></i>';
        }

        themeToggleBtn.addEventListener('click', function () {
            document.body.classList.toggle('dark-mode');
            
            let theme = 'light';
            if (document.body.classList.contains('dark-mode')) {
                theme = 'dark';
                themeToggleBtn.innerHTML = '<i class="bi bi-sun-fill"></i>';
            } else {
                themeToggleBtn.innerHTML = '<i class="bi bi-moon-fill"></i>';
            }
            localStorage.setItem('theme', theme);
        });
    }

    // 2. Sidebar Collapse Toggle
    const sidebarCollapseBtn = document.getElementById('sidebarCollapse');
    const sidebar = document.getElementById('sidebar');
    if (sidebarCollapseBtn && sidebar) {
        sidebarCollapseBtn.addEventListener('click', function () {
            sidebar.classList.toggle('active');
        });
    }
    
    const sidebarCollapseMobileBtn = document.getElementById('sidebarCollapseMobile');
    if (sidebarCollapseMobileBtn && sidebar) {
        sidebarCollapseMobileBtn.addEventListener('click', function () {
            sidebar.classList.toggle('active');
        });
    }

    // 3. Auto-hide messages (Toasts / Alerts) after 5 seconds
    const alerts = document.querySelectorAll('.alert-dismissible');
    alerts.forEach(function (alert) {
        setTimeout(function () {
            // Check if bootstrap is available to close it nicely
            if (window.bootstrap && bootstrap.Alert) {
                const bsAlert = new bootstrap.Alert(alert);
                bsAlert.close();
            } else {
                alert.style.transition = 'opacity 0.5s ease';
                alert.style.opacity = '0';
                setTimeout(() => alert.remove(), 500);
            }
        }, 5000);
    });

    // 4. Live Leave Duration Calculator on Apply Page
    const startDateInput = document.getElementById('id_start_date');
    const endDateInput = document.getElementById('id_end_date');
    const durationDisplay = document.getElementById('calculated_duration');

    if (startDateInput && endDateInput && durationDisplay) {
        function calculateDuration() {
            const startVal = startDateInput.value;
            const endVal = endDateInput.value;
            if (startVal && endVal) {
                const start = new Date(startVal);
                const end = new Date(endVal);
                if (start <= end) {
                    const diffTime = Math.abs(end - start);
                    const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24)) + 1;
                    durationDisplay.textContent = `${diffDays} Day(s)`;
                } else {
                    durationDisplay.textContent = 'Invalid Date Range (Start > End)';
                }
            } else {
                durationDisplay.textContent = '0 Days';
            }
        }

        startDateInput.addEventListener('change', calculateDuration);
        endDateInput.addEventListener('change', calculateDuration);
    }
});
