(() => {
  const saved = localStorage.getItem('bazax-language');
  let language = saved || 'es';
  const toggle = document.getElementById('langToggle');
  function applyLanguage() {
    document.documentElement.lang = language;
    document.querySelectorAll('[data-es][data-en]').forEach(el => {
      el.innerHTML = el.dataset[language];
    });
    if (toggle) toggle.textContent = language === 'es' ? 'EN' : 'ES';
    localStorage.setItem('bazax-language', language);
  }
  toggle?.addEventListener('click', () => {
    language = language === 'es' ? 'en' : 'es';
    applyLanguage();
  });
  document.getElementById('menuToggle')?.addEventListener('click', () => {
    document.querySelector('.nav')?.classList.toggle('nav-open');
  });
  document.getElementById('year') && (document.getElementById('year').textContent = new Date().getFullYear());
  const form = document.getElementById('contactForm');
  const feedback = document.getElementById('formFeedback');
  form?.addEventListener('submit', event => {
    event.preventDefault();
    const data = new FormData(form);
    const subject = encodeURIComponent('Consulta desde BAZAX Technologies');
    const body = encodeURIComponent(`Nombre: ${data.get('name')}\nEmail: ${data.get('email')}\nTema: ${data.get('topic')}\n\n${data.get('message')}`);
    const mailtoUrl = `mailto:jlbazaco@bazaxtechnologies.es?subject=${subject}&body=${body}`;
    if (feedback) {
      feedback.textContent = language === 'en'
        ? 'Opening your email client to jlbazaco@bazaxtechnologies.es...'
        : 'Abriendo tu cliente de correo hacia jlbazaco@bazaxtechnologies.es...';
    }
    window.location.href = mailtoUrl;
  });
  applyLanguage();
})();
