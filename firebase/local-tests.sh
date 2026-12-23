set -eu
node build.cjs --test
firebase emulators:exec --only firestore,auth,hosting --project demo-habitos --config emulator.json 'node acl.cjs && node e2e.cjs && node lifecycle.cjs'
