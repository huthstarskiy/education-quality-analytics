// Поведение интерфейса не зависит от внешних сетевых библиотек.
document.addEventListener('DOMContentLoaded', () => {
  const menuButton = document.querySelector('[data-menu]');
  const sidebar = document.getElementById('sidebar');

  function setMenu(isOpen) {
    document.body.classList.toggle('menu-open', isOpen);
    if (menuButton) menuButton.setAttribute('aria-expanded', String(isOpen));
    if (isOpen && sidebar) sidebar.querySelector('a')?.focus();
    if (!isOpen && menuButton && window.innerWidth <= 780) menuButton.focus();
  }

  if (menuButton) {
    menuButton.addEventListener('click', () => setMenu(!document.body.classList.contains('menu-open')));
    document.querySelector('[data-close-menu]')?.addEventListener('click', () => setMenu(false));
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && document.body.classList.contains('menu-open')) {
        setMenu(false);
      }
    });
    window.addEventListener('resize', () => {
      if (window.innerWidth > 780) document.body.classList.remove('menu-open');
    });
  }

  // Учебные учетные записи заполняют поля, но не отправляют форму автоматически.
  document.querySelectorAll('[data-demo-user]').forEach(button => {
    button.addEventListener('click', () => {
      const form = button.closest('form');
      form.elements.username.value = button.dataset.demoUser;
      form.elements.password.value = button.dataset.demoPassword;
      form.querySelector('button[type=submit], .login-submit')?.focus();
    });
  });

  document.querySelectorAll('[data-dismiss]').forEach(button => {
    button.addEventListener('click', () => button.closest('.flash')?.remove());
  });

  document.querySelectorAll('[data-back]').forEach(button => {
    button.addEventListener('click', () => window.history.back());
  });

  document.querySelectorAll('[data-confirm]').forEach(button => {
    button.addEventListener('click', event => {
      if (!window.confirm(button.dataset.confirm)) event.preventDefault();
    });
  });

  // Не допускаем повторной отправки длительных операций.
  document.querySelectorAll('form[data-busy]').forEach(form => {
    form.addEventListener('submit', event => {
      if (form.dataset.running === '1') {
        event.preventDefault();
        return;
      }
      form.dataset.running = '1';
      form.setAttribute('aria-busy', 'true');
      const submit = form.querySelector('button:not([type=button])');
      if (submit) submit.disabled = true;
      const status = form.querySelector('.busy-text');
      if (status) status.hidden = false;
    });
  });

  // Восстанавливаем доступность форм после возврата через историю браузера.
  window.addEventListener('pageshow', event => {
    if (!event.persisted) return;
    document.querySelectorAll('form[data-busy]').forEach(form => {
      delete form.dataset.running;
      form.removeAttribute('aria-busy');
      form.querySelectorAll('button').forEach(button => { button.disabled = false; });
      const status = form.querySelector('.busy-text');
      if (status) status.hidden = true;
    });
  });

  // Графики строятся из переданных сервером фактических рядов.
  document.querySelectorAll('.chart-wrap').forEach(wrapper => {
    const target = wrapper.querySelector('.plotly-target');
    const script = wrapper.querySelector('.chart-data');
    if (!target || !script) return;
    if (typeof Plotly === 'undefined') {
      target.textContent = 'График недоступен. Значения приведены в таблице.';
      return;
    }
    try {
      const figure = JSON.parse(script.textContent);
      // На узком экране уменьшаем число делений времени и оставляем место легенде.
      if (wrapper.clientWidth < 500 && figure.layout.xaxis?.dtick === 1) {
        figure.layout.xaxis.dtick = 2;
        figure.layout.xaxis.tickangle = 0;
        figure.layout.margin.t = Math.max(figure.layout.margin.t || 0, 62);
      }
      Plotly.newPlot(target, figure.data, figure.layout, {
        responsive: true,
        displaylogo: false,
        displayModeBar: 'hover',
        modeBarButtonsToRemove: ['lasso2d', 'select2d'],
        toImageButtonOptions: { format: 'png', filename: 'eduquality_chart', scale: 2 },
        locale: 'ru'
      }).catch(() => {
        target.textContent = 'Не удалось построить график. Значения приведены в таблице.';
      });
      if (typeof ResizeObserver !== 'undefined') {
        const observer = new ResizeObserver(() => {
          if (target.data && target.clientWidth > 0) Plotly.Plots.resize(target);
        });
        observer.observe(wrapper);
      }
    } catch (error) {
      target.textContent = 'Не удалось прочитать данные графика.';
    }
  });
});
