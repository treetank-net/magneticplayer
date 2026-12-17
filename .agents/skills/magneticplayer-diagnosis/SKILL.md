---
name: magneticplayer-diagnosis
description: Investigate MagneticPlayer task failures, repeated encodes, damaged media, playback issues and agent status on jmpc. Use for read-only triage before changing the queue, library or service.
---

# Diagnose a live report

Run local commands from the repository root. Check the right server and time window first.
The helper runs on the PC, reads its local CLI token and emits selected fields only.
The first command reports versions and active tasks. The second takes a task ID and shows
running or failed items by index, including error text that may contain private details.

```bash
ssh jmpc python3 - < .agents/skills/magneticplayer-diagnosis/scripts/status.py
ssh jmpc python3 - TASK_ID < .agents/skills/magneticplayer-diagnosis/scripts/status.py
```

For a historical report, use `GET /api/tasks?brief=1` or search
`~/.config/magneticplayer/tasks.json` on the host. Match the root ID and relative path across
attempts. A completed batch can still have failed items. Compare states, per-item errors,
codec, timestamps and settings. Avoid dumping the library. See [API shapes](../../../docs/api.md).
Keep the token from `~/.config/magneticplayer/cli-token` on the host, out of shell arguments,
traces, logs and chat. The old shared config token is obsolete.

## Locate the failing stage

- Read the user journal with a bounded time range. Use task IDs and both start and finish
  lines. If journal pattern matching misses a known line, filter the bounded output locally.
  Check service restarts, space on the actual mount and kernel I/O errors when relevant.
- Separate library encoding from live casting (`mp_live.py`), preparation (`mp_media.py`)
  and playback (`mp_mpv.py`). Check `/api/player/status` on the right screen server.
  A file server and a playback target can be different machines.
- During an encode, correlate item `job` with `~/.config/magneticplayer/encodes/<job>/`.
  Inspect `pid`, `out`, `err` and `rc` if present. The worker removes these after collection.
  Compare progress twice. Check holds, allowed hours, idle settings and verification before
  diagnosing a hang. Check `readlink /proc/<pid>/exe` on Linux. Agent-installed FFmpeg can
  precede the shell version on PATH (`server/mp_codecs.py`).
- Follow source probing and audio checks, encoding, output verification and replacement in
  `server/mp_tasks_shrink.py`. Interpret FFmpeg lines with `server/mp_tasks_common.py`.
  A repetition count alone cannot identify the original error. Distinguish input decoder
  complaints, timestamp warnings, encoder failures, storage errors and cancellation.

## Confirm with minimal impact

Probe streams and duration first. On the host, replace the placeholders with the verified
binary and safely quoted source. Start with a short interval around a suspected fault.

```bash
nice -n 19 /path/to/ffmpeg -nostdin -v error -ss 00:01:00 -threads 2 -i '/path/to/input' -t 20 -map 0:V -map '0:a?' -f null -
```

Capture stderr and the actual exit status. Decoder errors can coexist with exit code zero.
A clean sample covers only that interval. Separate evidence of damaged data from the cause
of an encode exit or a hardware failure. Check the mounted device before attributing I/O logs.

For an authorized wider check, look for `verify` in `/api/info` → `features.jobs`.
Preview with `POST /api/library/plan` and a narrow `scope.files` or `scope.roots`.
Poll `GET /api/library/plan/<id>` and verify the selection. Only `POST /api/tasks`
queues that preview. The check decodes video and audio, advances per file and can take hours.
The background audio cache in `audio-checks.json` covers selected codecs only.
Report confirmed findings, uncertainty and any operations still running.
