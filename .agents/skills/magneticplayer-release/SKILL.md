---
name: magneticplayer-release
description: Deploy MagneticPlayer's Python agent to jmpc or publish and verify a signed Android update through GitLab CI and GitHub. Use for deployment requests, release failures and post-restart queue checks.
---

# Deploy the requested components

Distinguish a local change, a push, a live agent update and a public release. Apply only
the requested operations. A tag triggers distribution to other installations. Confirm the
target and existing authorization before changing external state. See
[installation and updates](../../../docs/install-and-maintenance.md).

## Prepare the exact revision

1. Inspect `git status --short --branch`, the diff and recent commits. For a release, fetch
   `origin main` and inspect everything since the preceding tag, including earlier changes.
   Check `VERSION` in `server/magneticplayer_agent.py` against the last release and the deployed
   agent. The updater requires a higher version for new agent code.
2. Run the [repository checks](../../../AGENTS.md) and applicable
   [Android checks](../magneticplayer-android/SKILL.md) on the final edits. Exercise affected
   flows where possible. Address failures before tagging. Keep documentation and test plans
   current. Stage only intended files, using `git add -p` for shared files. Inspect
   `git diff --cached` for private data and unrelated changes. Run `git diff --cached --stat`
   and `git diff --cached --check` separately.
3. For an authorized release, commit and push to `origin main`. Confirm the intended commit
   matches `origin/main`. If unrelated tracked edits remain, use a temporary clean
   `git worktree add --detach PATH COMMIT` and run the release tools there. Preserve the main
   checkout. Remove only the worktree you created after checking its state.

## Update a live Linux agent

- Inspect the target service with `ssh jmpc systemctl --user show magneticplayer -p ExecStart -p ActiveState`.
  Check the [status helper](../magneticplayer-diagnosis/SKILL.md), player status and streams.
  Sample `ssh jmpc 'ss -tniH state established "( sport = :8765 )"'` twice a few seconds apart.
  Check sustained transfer alongside playback. Idle connections alone prove little.
- Avoid cutting active streams or interrupting copies, moves, verification, replacement and
  replication. Consult `Tasks.busy()` in `server/mp_tasks.py`. For a detached encode record
  task ID, job ID, PID and progress. Confirm the job is live before restart. A foreground
  FFmpeg process alone gives no assurance of reattachment.
- Compare target files with the expected base before overwriting. The installer source copy
  is `jmpc:.local/src/MagneticPlayer/server/`. The running service loads
  `jmpc:.local/share/magneticplayer/`. Sync changed runtime files from the tested revision
  to both destinations, preserving subdirectories and executable bits. Include web assets
  and installer inputs where affected. Handle new dependencies via the installer. Keep
  configuration, virtualenv, APKs and library intact. Avoid a directory-wide delete.
- Check syntax with the target Python. Restart separately with
  `ssh jmpc systemctl --user restart magneticplayer`. Check
  `ssh jmpc journalctl --user -u magneticplayer -n 50 --no-pager`, API version, features and
  a targeted smoke test. Verify reattachment by job ID and progress or confirm the item
  finished and the queue advanced. If startup fails, inspect the journal and restore the
  known working runtime files when safe. Avoid repeated restarts or duplicate jobs.

## Publish the signed update

1. From the clean pushed revision run `phone/tools/tag-release.sh "Short public summary"`.
   Record the exact tag. The script checks tracked changes, remote HEAD and the agent version.
   Inspect [.gitlab-ci.yml](../../../.gitlab-ci.yml) and `phone/tools/release-ci.sh` for current
   mirroring, signing and publication. Keep CI keys out of local commands.
2. Follow the [GitLab pipelines](https://gitlab.com/treetank/magneticplayer/-/pipelines).
   Query `https://gitlab.com/api/v4/projects/treetank%2Fmagneticplayer/pipelines?ref=TAG`,
   match the commit SHA, then poll that pipeline ID at reasonable intervals. Check the release
   job and GitHub assets. A pushed tag alone does not establish success. On failure inspect
   the failed stage and existing assets before retrying. Avoid blindly creating another tag.
3. For immediate distribution to the PC, check the installed app version first to avoid a
   downgrade. Run `phone/tools/publish.sh --release TAG jmpc` with that exact tag. This writes
   `phone/out/` and publishes the APK before its metadata. Compare the downloaded SHA-256 with
   `ssh jmpc sha256sum .local/share/magneticplayer/apk/MagneticPlayer.apk`. Confirm
   `GET /api/app/version` and `GET /api/info` via the status helper.
4. Report agent version, app version, tested behavior and pending checks. Confirm phone
   installation separately only when requested and observed.
