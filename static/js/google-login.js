const button = document.getElementById('googleLogin');
const message = document.getElementById('googleStatus');
const fallback = 'Google sign-in is unavailable. Try again or use your email and password.';
const errors = {
    'auth/popup-closed-by-user': 'Google sign-in was cancelled. You can try again.',
    'auth/cancelled-popup-request': 'Google sign-in was cancelled. You can try again.',
    'auth/popup-blocked': 'Allow pop-ups for HabitOS, then try again in your browser.',
    'auth/web-storage-unsupported': 'Open HabitOS in your browser and allow site storage.',
    'auth/operation-not-supported-in-this-environment': 'Open HabitOS in your browser to use Google.',
    'auth/account-exists-with-different-credential': 'This email already has a sign-in method. Use your original sign-in or reset your password.',
    'auth/network-request-failed': 'Check your connection and try again.',
    'auth/too-many-requests': 'Please wait a few minutes before trying again.',
};

async function prepareGoogle() {
    const [{ initializeApp }, sdk] = await Promise.all([
        import('https://www.gstatic.com/firebasejs/13.5.1/firebase-app.js'),
        import('https://www.gstatic.com/firebasejs/13.5.1/firebase-auth.js'),
    ]);
    const { project, apiKey, endpoint, csrf } = button.dataset;
    const app = initializeApp({ projectId: project, apiKey, authDomain: project + '.firebaseapp.com' });
    // Keep Firebase credentials in this tab only. Flask owns the durable session.
    const auth = sdk.initializeAuth(app, {
        persistence: sdk.inMemoryPersistence,
        popupRedirectResolver: sdk.browserPopupRedirectResolver,
    });
    const provider = new sdk.GoogleAuthProvider();
    provider.setCustomParameters({ prompt: 'select_account' });
    button.disabled = false;
    button.addEventListener('click', async () => {
        button.disabled = true;
        message.textContent = 'Choose a Google account to continue.';
        try {
            const result = await sdk.signInWithPopup(auth, provider);
            message.textContent = 'Signing in…';
            const response = await fetch(endpoint, {
                method: 'POST',
                credentials: 'same-origin',
                mode: 'same-origin',
                redirect: 'error',
                body: new URLSearchParams({ auth_csrf: csrf, id_token: await result.user.getIdToken() }),
                signal: AbortSignal.timeout?.(35000),
            });
            const data = await response.json();
            if (response.ok && data.redirect) {
                window.location.replace(data.redirect);
                return;
            }
            message.textContent = data.error || fallback;
        } catch (error) {
            message.textContent = errors[error.code] || fallback;
        } finally {
            await sdk.signOut(auth).catch(() => {});
            button.disabled = false;
        }
    });
}

prepareGoogle().catch(() => { message.textContent = fallback; });
