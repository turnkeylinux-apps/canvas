# Canvas release acceptance

Use this checklist for each release candidate and for each backport. Record
the exact image hash, format, RAM, swap, CPU count, Canvas and RCE revisions,
browser, deployment hostname, and test date. Keep sanitized evidence per row.
A failed or missing row blocks release approval. A successful health response
or converter invocation covers only that component.

| User task | Required evidence |
| --- | --- |
| Transfer course materials | From a teacher account, export a course with a page, file and graded quiz. Download and import into a clean course. Compare page body, attachment bytes, quiz question, options and grading. |
| Transfer files | Export files as ZIP and extract into a clean course. Import a separate known-good ZIP with a nested directory. Download and compare each file with its original. |
| Transfer quizzes | Export a classic quiz as QTI. Import it and a separate known-good legacy QTI package. Open, answer and grade each quiz. |
| Insert an assignment image | In a browser on a separate client, use Insert → Image to upload a PNG with alt text. Insert an existing course image too. Verify both render after saving and reopening in a fresh session. |
| Insert assignment media | Upload a short supported clip using the editor. Save, reload and play it. Record provider and browser format support. A missing required provider is a blocker. |

## Procedure

1. Boot with the published resource defaults and complete first boot with the
   advertised hostname. Use standard browser TLS validation on both HTTPS
   endpoints. Repeat on an upgraded installation with existing course data
   when shipping an upgrade or repair.
2. Run `tests/v19.sh` in the isolated v19 appliance harness. Include
   `tests/content_transfers.py` in the mounted test directory. It follows
   each export and import for up to 180 seconds and checks the destination.
   This uses the local test login and downloads and re-uploads each export
   through the Canvas API. The browser tests above also cover teacher permissions.
3. Record the job IDs, state transitions and times. For a stall, capture
   redacted worker logs, queued job counts and kernel memory events before
   restarting any service. For editor failures record the HTTP status of
   the RCE request, callback TLS error and saved attachment result. Never
   include session cookies, authorization headers, signed URLs or user data.
4. Repeat after a restart and after any change to the candidate. Require the
   same formerly failing workflow to pass before reporting the issue fixed.
   Keep the old report as historical evidence only.
