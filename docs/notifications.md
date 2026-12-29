# Weekly XC reports

[Project overview](../readme.md) · [Report thread](https://github.com/cjessett/WN3-PG/issues/2) · [Actions runs](https://github.com/cjessett/WN3-PG/actions/workflows/training.yml)

## Receive email

Open issue #2 and choose **Subscribe** if you are not already subscribed. In [GitHub notification settings](https://github.com/settings/notifications), enable email for participating conversations and issue comments. You can unsubscribe without affecting anyone else. Closing the issue stops reports for everyone.

The existing installation has an issue and a Google identity provider. Readers do not need Cloud Shell, a token or a new issue. A successful GitHub comment confirms posting. Email delivery depends on each subscriber's settings.

## Read the report

| Field | Meaning |
|---|---|
| Run | Sunday starting the Pacific training week. Older receipts can say biweekly. The date identifies the window, not the newest flight. |
| Latest recorded flight | Most recent Pacific day with a recorded flight among the rows actually added to this training build. A frozen challenger or active model can be older. |
| Latest training date | Includes checked days with no recorded flights. An unavailable day is excluded. |
| Latest paired date | Newest forecast target with a matched comparison across any lead. Individual leads can lag. |
| Rows beyond baseline | Total eligible date and direct lead pairs added to the original model in this build. One date can contribute several rows. This is not the weekly increase or pilot count. |
| Preliminary days | Matched forecasts aged 2–15 Pacific calendar days. Late claims can change the next weekly calculation. |
| Final days | Matched forecasts at least 16 days old with both required archive checks. Missing checks block release. |
| Hold | Continue serving the incumbent. Read the reason to distinguish sparse evidence from a failed performance check. |
| Promote | A specific lead passed the release checks. Look for a separate publication confirmation. |

D+0 means the initialization date. D+3 means three days later. A paired day requires both versions to have issued eligible forecasts before the cutoff. Zero pairs means there is no comparison yet. A blank decision can mean the challenger was just staged.

In the performance table, **2/3 (1)** means two hits in three recorded event days and one false alert. Compare base and candidate for the same lead, distance and status. Route accuracy measures the share of correct flight types on XC60 days. Launch MAE is the mean absolute error in minutes. Preliminary metrics cover 100 km. Final comparisons include 100 and 120 km. Earlier reports may lack newer fields.

## Read the short-range comparison

The **Private HRRR neighbor trial** table compares the original frozen KNN configuration with the previous ratings and other experiments. A weekly WN3 **hold** can coexist with live KNN. The WN3 promotion decision and the KNN rollback check are independent.

| Row | Today (D+0) | Tomorrow (D+1) |
|---|---|---|
| Previous model | WN3 + HRRR boosted trees | WN3 |
| Route 30 | Selected | Comparison |
| Standard 30 | Comparison | Selected |
| Route + lapse 30 | Comparison | Comparison |

**Available** counts timely predictions over eligible cycles, including days awaiting flight data. **Paired** counts published dates with finalized outcomes. **AP** measures how well the displayed percentiles rank days with a recorded flight of at least 60 XContest points. Higher is better. **Excellent** shows XC60 hits divided by all Excellent alerts. The triangle columns divide hits by recorded events instead. For example, 7/7 means every recorded event was flagged, even if other alerts were false.

Once a lead has 30 finalized pairs, five events and 95% availability, two consecutive qualifying reviews with new pairs and AP more than 5% below its previous model trigger rollback for that lead. A blocked lead stays blocked. A configured model can still miss an individual cycle. [Check actual selection and fallback](https://github.com/cjessett/WN3-PG/blob/work/sb-baseline/docs/retraining-runbook.md#confirm-actual-selection) before diagnosing a forecast.

The [publication check](../check_publication.py) fails the scheduled workflow during October–May if it cannot find a completed XC publication from the last 21 hours. Check Actions directly for this warning. It does not send an issue comment by itself.

## When to expect a comment

[The workflow](../.github/workflows/training.yml) runs on main at minute 37 every three hours UTC, or manually through **Run workflow**. The Sunday job is scheduled for 04:17 Pacific. Results appear on a later successful poll. Polling does not retrain the model.

[notify.py](../notify.py) reads the latest receipt, checks prior bot comments for duplicate markers and posts changes. It looks back eight six-hour cycles for a matching served model and a published target. It can flag overdue training after 07:00 Pacific Sunday, paused releases and errors reading status. An overdue alert alone cannot diagnose a failed job. A pause alone cannot prove which lead was rolled back. If polling stops, inspect Actions directly. This is a latest-state monitor, not a complete event log.

## Troubleshoot in order

1. Check Actions on main. A scheduled run can exit successfully while waiting for an open issue by cjessett titled exactly **XC training updates**. Reopen #2 if it was closed unintentionally.
2. Check the existing comments. Rerunning a workflow for the same receipt normally posts nothing. Keep the hidden markers intact.
3. For missing dates or stale results, inspect the [Cloud Run receipt and execution](https://github.com/cjessett/WN3-PG/blob/work/sb-baseline/docs/retraining-runbook.md#inspect-and-roll-back). Deploying the reporter alone cannot add fields to an old receipt.
4. For access failures, verify the provider's repository, branch, workflow path and event conditions. The workflow needs permission to request an identity token and write issue comments. The Google grant permits reads of automatic state and dated forecast objects. Never paste private state, credentials or raw records in a public issue.

## Recreate access only if needed

An authorized project administrator can inspect [setup-notifications.sh](../setup-notifications.sh) and run it from main. It enables APIs and creates project-specific identity resources and a conditional bucket binding. It assumes the existing project, repository and owner IDs. It does not repair settings on a provider that already exists.

From a Cloud Shell checkout tracking only the model branch, use the fetched commit directly without switching branches.

```bash
git fetch origin main &&
git show FETCH_HEAD:setup-notifications.sh > /tmp/wn3pg-setup-notifications.sh &&
bash /tmp/wn3pg-setup-notifications.sh
```

After permissions propagate, run the workflow on main. For local report development use `python3 -m unittest test_notify`. Running the reporter itself requires the Actions environment and can post a public comment.

## HRRR automatic learning

The weekly issue has four independent decisions for today’s route-weighted KNN, tomorrow’s standard KNN and the two launch corrections. The heading describes WN3 only. The private neighbor experiment still compares frozen models separately.

The latest flight is the newest finalized day with a recorded flight in the weekly training data. KNN also counts covered no-flight days. A fixed challenger can be older than the newest weekly build. AP measures how well the rating ranks days with a flight scoring at least 60 points. Higher is better. Launch MAE is average absolute error in minutes. Lower is better.

A promotion selects a model for a future eligible forecast. A separate confirmation requires a matching version in a published 12 UTC row. See the [release criteria and rollback procedure](https://github.com/cjessett/WN3-PG/blob/work/sb-baseline/docs/retraining-runbook.md#weekly-hrrr-learning).
