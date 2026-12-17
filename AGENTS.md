# MagneticPlayer working agreements

Reply to the owner in Polish. Write repository docs, code comments and logs in English.
Start with the reported symptom. For a live incident, check the deployed version and evidence
before assuming the current checkout matches the machine.

## Shared procedures

Open the relevant skill when needed. Paths are relative to the repository root.

| Request | Procedure |
| --- | --- |
| A file failed again, a task stalled, playback or server trouble | [magneticplayer-diagnosis](.agents/skills/magneticplayer-diagnosis/SKILL.md) |
| Compile the phone app, test UI, choose a device or emulator | [magneticplayer-android](.agents/skills/magneticplayer-android/SKILL.md) |
| Deploy an agent, publish an app update, check a release or recover a failed step | [magneticplayer-release](.agents/skills/magneticplayer-release/SKILL.md) |

Keep these procedures shared with Claude. Update the relevant skill when a workflow changes.
Keep local device details, research handoffs and incident histories out of these files.

## Where to start

- Agent entry point, version and capabilities live in `server/magneticplayer_agent.py`.
  Follow `server/mp_api_*.py` from the route to the implementation. Check [API contracts](docs/api.md)
  and [architecture](docs/architecture.md) for cross-component changes.
- Library jobs run through `mp_api_tasks.py`, `mp_tasks_jobs.py` and `mp_tasks.py`.
  Check `mp_scope.py` for selection, `mp_tasks_facts.py` for background indexing,
  `mp_tasks_shrink.py` for encoding and verification, and `mp_detached.py` for process lifetime.
- Android sources live in `phone/app/src/main/java/net/treetank/magneticplayer/`.
  Follow `Api.kt` and the relevant screen, especially `LibraryJobs.kt` and `LibraryTasks.kt`.
  The web client lives in `server/web/index.html`.
- Consult [device notes](docs/devices.md) for casting, [subtitle timing](docs/subtitle-timing.md)
  before changing alignment, and [LAN security](docs/network-and-security.md) for access changes.
  Check plans against the implementation before relying on their status.

## Working safely

- The repository is public. Keep personal titles, paths, device identifiers, credentials,
  dumps and signing material out of commits, examples and CI output. Use synthetic fixtures.
- Treat the shared PC and library as live. A diagnosis permits inspection. Keep originals,
  active streams, queues and unrelated changes intact. Scope expensive scans to the request.
  Follow the owner's current authorization for publication, device actions and deployment.
- Keep clients compatible with older agents. Advertise features and gate UI on capability
  flags. Supply English and Polish UI strings together with Android `values` and `values-pl`,
  agent `mp_i18n.T`, web `tr()` / `data-i18n`, or installer `say` / `Say`.
- Update affected docs and [hardware checks](docs/test-plan.md) with behavior changes.
  Mark only observed checks complete. For server changes run each command from the repo root.

  ```bash
  python3 -m py_compile server/*.py
  python3 -m unittest discover -s server/tests
  ```

  Codec tests bind a local HTTP server on loopback. Run the Android checks after the final
  UI or resource edit. Run `git diff --check` and inspect the staged changes before committing.
  Report what was tested locally, deployed, published and observed on a device separately.
