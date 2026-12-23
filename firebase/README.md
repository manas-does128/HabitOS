# HabitOS planner

[Open HabitOS](https://habitosdaily.web.app/)

The Firebase web client uses the existing Google and email sign-ins. Only verified accounts can access their own records. The release document selects a previously verified import. Plan grants and recovery data are inaccessible to client writes. Existing accounts retain their Firebase UIDs, plan level and historical timestamps.

HabitOS uses the local 2 a.m. day boundary. Weekly schedules, links, task stages, attachments, completion history, daily analytics, account export and themes run in the browser. Attachments are split into private Firestore documents of at most 512 KiB. Schedules remain visible, while closed-app reminders and new purchases are paused.

## Development

Use the Firebase CLI, a recent Node version, Java 21 or newer, and Brave or a compatible browser. From this directory, obtain the public web configuration using an authorized Firebase account.

```sh
npm ci --legacy-peer-deps
firebase apps:sdkconfig WEB 1:968478147030:web:1879b684b50121cefb6477 --project habitos-85e44 --out webconfig.json
npm test
npm run build
```

Tests use a local demo Firebase project. Override BRAVE_PATH to select the browser executable. Compiled assets in public are the only deployment files. Check the project and site before releasing.

```sh
firebase deploy --only hosting --project habitos-85e44
```

For access-rule changes run the emulator suite before deploying firestore:rules separately. Keep all server credentials, payment keys, migration tools and database exports outside the Hosting directory and repository. The earlier MongoDB dataset is a recovery source. Reopening the old writer would split user history. Restore a prior Firebase Hosting release for a frontend rollback and preserve the active Firestore data.
