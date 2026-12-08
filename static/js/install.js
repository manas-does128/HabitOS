let installPrompt;
window.addEventListener('beforeinstallprompt', event => {
  event.preventDefault(); installPrompt = event;
  document.getElementById('install-app').hidden = false;
});
document.getElementById('install-app')?.addEventListener('click', async () => {
  if (!installPrompt) return;
  await installPrompt.prompt(); installPrompt = null;
  document.getElementById('install-app').hidden = true;
});
document.getElementById('payment-region')?.addEventListener('change', event => {
  if (event.target.value) event.target.form.requestSubmit();
});
