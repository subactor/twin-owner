---
{
  "schema": "wellmanifest.docs/document/v1",
  "id": "owner-qualification",
  "kind": "analysis",
  "version": 1,
  "title": "Twin Owner release and qualification report",
  "status": "proposed",
  "owner": "subactor/twin-owner",
  "scope": "repository",
  "created": "2026-12-30",
  "updated": "2026-12-30",
  "review_after": "2027-01-31",
  "source_revision": "de6396f0e1f150ca0fe1c8045b612a66decb9f63",
  "affected_repositories": [
    "subactor/twin-owner"
  ],
  "evidence": [
    "https://pypi.org/project/twin-owner/0.6.0/",
    "https://github.com/subactor/twin-owner/pull/1",
    "https://github.com/subactor/twin-owner/pull/8",
    "https://github.com/subactor/twin-owner/pull/10",
    "https://github.com/subactor/twin-owner/pull/20",
    "https://github.com/subactor/twin-owner/pull/22",
    "https://github.com/subactor/twin-owner/issues/11",
    "https://github.com/subactor/twin-owner/issues/12",
    "https://github.com/subactor/twin-owner/issues/23",
    "https://github.com/subactor/twin-owner/pull/25"
  ]
}
---

# Twin Owner release and qualification report

<!-- docs:section question -->
## Question

Which operations have been demonstrated, and what is still required before a limited pilot? The recommendation at this 2026-12-30 checkpoint is **HOLD**. Keep the observer isolated and all recommendations subject to independent review.

<!-- docs:section scope -->
## Scope

This report separates the original v0.5 service, the 0.6.0 distribution and later source changes through [de6396f](https://github.com/subactor/twin-owner/commit/de6396f0e1f150ca0fe1c8045b612a66decb9f63). It covers local qualification and repository delivery. No production queue, live owner data, real model inference or host reboot was used.

<!-- docs:section method -->
## Method

Check the observer with disposable state, duplicate snapshots, a wrong base, corrected input, a stale heartbeat and restore to a separate file. Compare the same advisory fixtures and CoTutorial plan before and after the disabled-profile fix. Check receipt integrity, individual probe exits, their output digests and the corresponding Wellman execution records. Keep failed observations alongside subsequent successful runs.

<!-- docs:section evidence -->
## Evidence

- [Publication PR #1](https://github.com/subactor/twin-owner/pull/1) and [PyPI 0.6.0](https://pypi.org/project/twin-owner/0.6.0/) identify the released source and downloadable artifacts. The public wheel and source archive matched their recorded SHA-256 digests on 2026-12-30.
- [Cohort evaluation #8](https://github.com/subactor/twin-owner/pull/8), [source version #9](https://github.com/subactor/twin-owner/pull/9) and [nested input contracts #10](https://github.com/subactor/twin-owner/pull/10) are later changes. The source at the cutoff declares 0.6.1. The index check at 17:35 UTC still showed only 0.6.0.
- [Disabled profiles #20](https://github.com/subactor/twin-owner/pull/20) and [documentation adoption #22](https://github.com/subactor/twin-owner/pull/22) received independent repository review. Each final PR head passed three required GitHub checks and four OneDev commands on its corresponding base. Local test results and these reviews do not constitute owner acceptance.
- The [operating guide](../information/owner-cotutorial.md), [CoTutorial plan](../../lab/cotutorial/owner-ops.json) and [tests](../../tests/test_lab.py) reproduce the local checks. Public material excludes machine-specific paths, private inputs and raw operational logs.

<!-- docs:section facts -->
## Findings

| Area | Observed result | Remaining limit |
| --- | --- | --- |
| Original v0.5 | 39 tests passed and five known historical steps matched. A repeated snapshot left one event. Backup and restore succeeded. | The replay used familiar examples. |
| Released 0.6.0 | 44 source tests passed at release. The downloaded wheel and source distribution each passed 17 installation checks. A paired hour-long run preserved 211 events per instance without duplicates. | No exact OneDev result was observed for PR #1. Later verification cannot supply that historical receipt. |
| Continuity and rollback | A stale heartbeat raised an alarm in a disposable instance. The v0.5 to 0.6.0 application round trip preserved the event ledger. The original development build missed a separate timing bound. | The isolated v0.5 service was still inside its 24-hour observation window. Host restart recovery remains untested. |
| Operational checks | The lab stored three distinct inputs, including one held revision. Restore preserved the checkpoint and replay added no duplicate. | A separate first-output timeout occurred under load. |
| Decision checks | Five synthetic inputs yielded one recommendation for review, two holds and two referrals. An empty cohort had zero eligible pairs and six unknown metrics. | No improvement in real owner time, quality, cost, rework or risk has been established. |

On [e5cbfb6](https://github.com/subactor/twin-owner/commit/e5cbfb63fa4e49427cf1bdffbc37e17077cac43b), the cohort step failed under a disabled profile. CoTutorial blocked the dependent review. After [#20](https://github.com/subactor/twin-owner/pull/20), the same four steps completed against the in-progress monitor. The action was `CONTINUE_OBSERVATION`. With shell probes disabled no commands ran. With a simulated alert the review failed, and with no monitor the action was `COLLECT_EVIDENCE`.

One local run of the 67-test suite on [21a626c](https://github.com/subactor/twin-owner/commit/21a626c4e1dc5696fb0010c2634cb679ecd549a3) exceeded the existing 10 s first-output bound. The unchanged suite subsequently passed all 67 tests and 46 subtests. In a separate measurement, the first observation took 0.371 s and the repeat took 0.180 s, leaving one event. The original timeout remains recorded in [#23](https://github.com/subactor/twin-owner/issues/23).

In a later 75-test run on the documentation and CoTutorial candidate, the G23 test read the committed event before the first heartbeat was published. A read at the file-write boundary confirmed the same event count before and after the heartbeat appeared. [#24](https://github.com/subactor/twin-owner/issues/24) tracks synchronization of the two independent observations. [PR #25](https://github.com/subactor/twin-owner/pull/25) requires a matching checkpoint and heartbeat and two new replay cycles after restart. With that change the candidate passed 77 tests under strict resource warnings and all four CoTutorial steps. This finding does not explain the earlier first-output timeout.

<!-- docs:section hypotheses -->
## Hypotheses to test

Storage latency may affect cold startup. Measure database initialization, durable writes and first output separately before assigning a cause. For decisions, test whether fixed policy checks and semantic matching reduce missed blockers or owner time on a held-out cohort. Compare identical cases and versions against a frozen baseline. Include refusals and false recommendations.

<!-- docs:section limitations -->
## Limitations

The monitor summary and unsigned CoTutorial receipts contain local observations. They cannot establish provenance, production readiness, independent acceptance or a complete fleet view. A passing package test does not qualify an installation on every host. The documentation pin and local checks do not prove independent CI deployment. No common blind benchmark or live OQLLM result is claimed.

<!-- docs:section recommendations -->
## Work remaining

| Priority | Work and completion evidence |
| --- | --- |
| P0 | [#11](https://github.com/subactor/twin-owner/issues/11) verifies the completed observation, restore and independent pairs. [#13](https://github.com/subactor/twin-owner/issues/13) covers a scheduled reboot, explicit stop and rollback. [#14](https://github.com/subactor/twin-owner/issues/14) requires an authorized, anonymized read-only export. |
| P1 | [#15](https://github.com/subactor/twin-owner/issues/15) reconciles the metrics and freezes the benchmark. [#16](https://github.com/subactor/twin-owner/issues/16) isolates model and Compose checks. [#17](https://github.com/subactor/twin-owner/issues/17) tracks the late OneDev profile CI failure. [#21](https://github.com/subactor/twin-owner/issues/21) tracks documentation checks. [#23](https://github.com/subactor/twin-owner/issues/23) covers startup under load. [#24](https://github.com/subactor/twin-owner/issues/24) records the G23 test ordering correction in [#25](https://github.com/subactor/twin-owner/pull/25). |
| P2 | [#18](https://github.com/subactor/twin-owner/issues/18) requires a separate pilot decision once the preceding evidence and independent acceptance are available. |

Use [#12](https://github.com/subactor/twin-owner/issues/12) to track this operating procedure and [#19](https://github.com/subactor/twin-owner/issues/19) for the original disabled-profile defect. No step in this procedure changes permissions or submits work to a live queue.
