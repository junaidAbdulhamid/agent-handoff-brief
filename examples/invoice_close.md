# invoice_close: brief vs log

Objective: Close the November invoice batch in USD cents.

Finished before the handoff: ingest, dedupe, provisional_tax, exemption.

Still pending: fx, price, close.

The transcript below is the full log the next agent would otherwise reread. Most of it is simulated tool output. The brief is the fold of the events in that log.

## Brief

# Handoff brief

Objective: Close the November invoice batch in USD cents.
Handoff from: scripted-alpha
Events folded: 16
Source log tokens (cl100k): 5762

## Done
- ingest: loaded 4 invoice rows (scripted-alpha)
- dedupe: deduped to 3 invoices (scripted-alpha)
- provisional_tax: provisional tax is 8 percent on every account (scripted-alpha)
- exemption: ACME is tax exempt (scripted-alpha)

## Pending
- fx: Convert foreign amounts to USD
- price: Apply tax and credits
- close: Write the closing report

## Constraints
- ACME is tax exempt

## Artifacts
- invoices_raw: loaded 4 invoice rows
- invoices: deduped to 3 invoices

## Decisions
- tax_rate_bps = 800 (scripted-alpha). default sales tax
- tax_exempt_accounts = ACME (scripted-alpha). finance exemption list

## Open questions
- Is the EURUSD 1.10 rate locked for November?

## Next action
fx: Convert foreign amounts to USD

```handoff-brief
{"artifacts":[{"agent_id":"scripted-alpha","key":"invoices_raw","summary":"loaded 4 invoice rows","value":[{"account":"ACME","cents":10000,"currency":"USD","id":"A1"},{"account":"ACME","cents":10000,"currency":"USD","id":"A1"},{"account":"NORTH","cents":5000,"currency":"EUR","id":"B2"},{"account":"ACME","cents":2500,"currency":"USD","id":"C3"}]},{"agent_id":"scripted-alpha","key":"invoices","summary":"deduped to 3 invoices","value":[{"account":"ACME","cents":10000,"currency":"USD","id":"A1"},{"account":"NORTH","cents":5000,"currency":"EUR","id":"B2"},{"account":"ACME","cents":2500,"currency":"USD","id":"C3"}]}],"constraints":["ACME is tax exempt"],"decisions":[{"agent_id":"scripted-alpha","key":"tax_rate_bps","rationale":"default sales tax","value":"800"},{"agent_id":"scripted-alpha","key":"tax_exempt_accounts","rationale":"finance exemption list","value":"ACME"}],"done":[{"agent_id":"scripted-alpha","id":"ingest","summary":"loaded 4 invoice rows","title":"Load the invoice extract"},{"agent_id":"scripted-alpha","id":"dedupe","summary":"deduped to 3 invoices","title":"Drop duplicate invoice ids"},{"agent_id":"scripted-alpha","id":"provisional_tax","summary":"provisional tax is 8 percent on every account","title":"Apply the provisional tax rate"},{"agent_id":"scripted-alpha","id":"exemption","summary":"ACME is tax exempt","title":"Record the ACME tax exemption"}],"handoff_from":"scripted-alpha","log_event_count":16,"next_action":"fx: Convert foreign amounts to USD","objective":"Close the November invoice batch in USD cents.","open_questions":["Is the EURUSD 1.10 rate locked for November?"],"pending":[{"id":"fx","title":"Convert foreign amounts to USD"},{"id":"price","title":"Apply tax and credits"},{"id":"close","title":"Write the closing report"}],"schema":"handoff-brief/1","source_log_tokens":5762}
```
## What the brief decided

- Decisions: [{"agent_id": "scripted-alpha", "key": "tax_rate_bps", "rationale": "default sales tax", "value": "800"}, {"agent_id": "scripted-alpha", "key": "tax_exempt_accounts", "rationale": "finance exemption list", "value": "ACME"}]
- Constraints: ["ACME is tax exempt"]
- Open questions: ["Is the EURUSD 1.10 rate locked for November?"]
- Next action: fx: Convert foreign amounts to USD

The full transcript is `invoice_close.transcript.txt` in this directory. The structured events alone are `invoice_close.jsonl`.
