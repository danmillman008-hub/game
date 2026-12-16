const buttons = document.querySelectorAll('[data-time]');
buttons.forEach(button => button.addEventListener('click', () => {
  const village = window.__village;
  if (!village) return;
  if (button.dataset.time === 'auto') village.resumeTime();
  else village.setTau(Number(button.dataset.time));
  buttons.forEach(item => item.classList.toggle('active', item === button));
}));
