let installPrompt;
let installationKnown = false;
try { installationKnown = localStorage.getItem('habitos-installed') === 'yes'; } catch (_) {}
const rememberInstallation = () => {
  installationKnown = true;
  try { localStorage.setItem('habitos-installed', 'yes'); } catch (_) {}
};
const installButton = document.getElementById('install-app');
const installed = () => installationKnown || window.matchMedia('(display-mode: standalone)').matches || window.navigator.standalone === true;
const updateInstallButton = () => {
  if (installed()) { rememberInstallation(); document.documentElement.classList.add('app-installed'); }
  if (installButton) installButton.hidden = installed();
  document.querySelector('.install-help')?.toggleAttribute('hidden', installed());
};
window.addEventListener('beforeinstallprompt', event => {
  event.preventDefault();
  installationKnown = false;
  try { localStorage.removeItem('habitos-installed'); } catch (_) {}
  document.documentElement.classList.remove('app-installed');
  installPrompt = event;
  updateInstallButton();
});
installButton?.addEventListener('click', async () => {
  if (installed()) return;
  if (!installPrompt) {
    const help = document.querySelector('.install-help');
    if (help) { help.hidden = false; help.open = true; help.scrollIntoView({behavior: 'smooth', block: 'nearest'}); }
    return;
  }
  const prompt = installPrompt;
  installPrompt = null;
  updateInstallButton();
  await prompt.prompt();
  await prompt.userChoice;
  updateInstallButton();
});
window.addEventListener('appinstalled', () => {
  rememberInstallation();
  installPrompt = null;
  document.documentElement.classList.add('app-installed');
  updateInstallButton();
});
window.matchMedia('(display-mode: standalone)').addEventListener?.('change', updateInstallButton);
updateInstallButton();
document.getElementById('payment-region')?.addEventListener('change', event => {
  if (event.target.value) event.target.form.requestSubmit();
});
