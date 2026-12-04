# applinks

Which links the streaming services' Android apps take, for the phone's "Watch on" button (`Where.kt`, design in
`docs/plan-streaming.md`). Runs once a month as the GitLab job `applinks` (pipeline schedule on the 3rd of each
month at 04:00) and by hand:

```bash
tools/applinks/applinks.py                       # all apps, newest APKs (APKPure, APKMirror); exit 1 = look at it
tools/applinks/applinks.py --only tv.wuaki       # one app
tools/applinks/applinks.py --apk tv.wuaki=x.apkm # a local APK or bundle (e.g. `adb pull` of an installed app)
tools/applinks/applinks.py --write               # after checking: save the new snapshot.json
```

- `apps.json`: the apps, their APKMirror page (fallback), the maker's certificate (SHA-256), `expect` (links the phone hands the
  app, after the rewrites in `Where.kt`) and `not` (links the phone rewrites because the app ignores them). Made-up ids.
- `snapshot.json`: the link filters last seen (VIEW intent filters with http/https, per activity).
- `UNAVAILABLE`: no source had the app this time (APKPure has no Crunchyroll; APKMirror blocks servers); fails the
  job only when most apps are missing. An Android TV build under the same package (APKPure has only that one of SkyShowtime
  and Max) is `UNAVAILABLE` too; an older build than the snapshot's (by version code) is ignored with a note.
- `PROBLEM` lines: an expected link stopped matching, a rewritten one matches as it is, a wrong signer, a failed
  download. `CHANGED`: a filter differs from the snapshot. A filter says only that the app accepts the link: test a
  new rewrite in the app before releasing it.

Source: APKPure's direct download by package name; APKMirror (`apkmirror` page in apps.json) when that fails, though it
answers 403 to servers' IPs and to bursts. `APPLINKS_PAUSE` seconds (10) between apps. SDK tools come from
`$ANDROID_BUILD_TOOLS` or the `ghcr.io/cirruslabs/android-sdk` image. APKs are data only: never installed or run.
