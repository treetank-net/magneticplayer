---
name: magneticplayer-android
description: Compile and validate MagneticPlayer's Android client in Docker, check localized resources and compatibility, or test UI and playback on a phone or emulator. Use before releasing phone changes.
---

# Android client checks

From the repository root, inspect `phone/app/build.gradle.kts`, `phone/tools/build-apk.sh`
and `phone/tools/release-ci.sh` for current SDK, variants and build conventions.
Use the same image as the project. Local Gradle and the emulator SDK may lack the required
platform and plugins. The wrapper can download its distribution even in offline mode.

## Compile after the last edit

Check for an existing build using the same project and Gradle cache. Avoid concurrent builds
and emulator runs on this laptop. Wait for a conflicting build without stopping other projects.

```bash
docker ps --filter ancestor=ghcr.io/cirruslabs/android-sdk:36
```

On Linux run the following from the repository root. Mounting the phone directory preserves
the project cache. Using the local UID and GID keeps generated files writable.

```bash
docker run --rm --cpus=3 --memory=6g --user "$(id -u):$(id -g)" \
  -e GRADLE_USER_HOME=/w/.gradle-home -v "$PWD/phone:/w" -w /w \
  ghcr.io/cirruslabs/android-sdk:36 ./gradlew --no-daemon --max-workers=3 \
  :app:processDebugResources :app:compileDebugKotlin
```

Use `--offline` only with a populated cache. Check the exit status. If edits landed during
the build, rerun it. When a new string is missing, check both language files, the generated
`R.txt` under `phone/app/build/intermediates/` and whether the correct checkout was mounted.
Check format arguments and plurals in English and Polish. Check release-specific code in
the release variant when affected. Debug compilation alone does not establish signing or
device behavior. The local APK build script can generate a key if properties are absent.
Use [the release procedure](../magneticplayer-release/SKILL.md) for updates to existing phones.

## Exercise affected paths

- Check feature discovery through `Api.kt` and the server's `features`. Test with the capability
  present and absent. For jobs, trace list, scope, preview, item selection, action and task
  details. A preview should leave the queue untouched. Use disposable fixtures for writes.
- On an authorized phone, verify the target with `adb devices -l`. Wi-Fi debugging ports change.
  Specify the serial with `adb -s SERIAL`. Avoid interrupting playback or exposing notifications.
  A black screenshot may mean the screen is off. Leave locked devices locked. Use a scoped UI
  dump when appropriate and keep private output out of git.
- For the local emulator, follow the [laptop limits and launch instructions](../../../CLAUDE.md#emulator-when-the-phone-is-busy).
  Check that the local SDK and helper exist and VirtualBox is idle. Leave other people's VMs
  alone. Stop the emulator you started after testing. The emulator can reach the live LAN.
- For playback regressions, check rendered frames and A/V sync on the affected device.
  For Media3 notification regressions, check session registration and background behavior.
  Report which screens, locales, devices and server versions were actually exercised.
