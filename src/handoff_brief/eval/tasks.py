"""Six multi-step tasks with independent verifiers.

Each verifier checks the final artifact against a hand-computed result. It
does not look at which condition produced the world. A missing constraint or
a superseded decision fails the check.
"""

from __future__ import annotations

from typing import Any

from .runtime import DecisionWrite, Outcome, Step, Task

INVOICES = [
    {"id": "A1", "account": "ACME", "cents": 10000, "currency": "USD"},
    {"id": "A1", "account": "ACME", "cents": 10000, "currency": "USD"},
    {"id": "B2", "account": "NORTH", "cents": 5000, "currency": "EUR"},
    {"id": "C3", "account": "ACME", "cents": 2500, "currency": "USD"},
]

# 10000 + 2500 exempt, plus 5000 EUR * 11/10 with 8% tax and a 200 credit.
INVOICE_TOTAL_CENTS = 18240

ROOMS = [
    {"id": "library", "capacity": 4, "quiet": True},
    {"id": "lab", "capacity": 6, "quiet": False},
]
GROUPS = [
    {"id": "algos", "size": 4, "slot": "morning"},
    {"id": "ai", "size": 3, "slot": "morning"},
    {"id": "systems", "size": 4, "slot": "evening"},
]
EXPECTED_SCHEDULE = [
    {"group": "ai", "room": "lab", "slot": "morning", "size": 3},
    {"group": "algos", "room": "library", "slot": "morning", "size": 4},
    {"group": "systems", "room": "lab", "slot": "evening", "size": 4},
]

MIGRATION_ROWS = [
    {"user_id": 1, "email": "a@example.com"},
    {"user_id": 2, "email": "b@example.com"},
]

PACKAGES = [
    {"name": "flask", "license": "BSD-3-Clause", "required": True},
    {"name": "gpl-tool", "license": "GPL-3.0", "required": False},
    {"name": "numpy", "license": "BSD-3-Clause", "required": True},
    {"name": "requests", "license": "MIT", "required": True},
]
EXPECTED_ALLOWLIST = ["flask", "numpy", "requests"]

EXPECTED_REMEDIATIONS = ["enable single-flight lock", "raise cache ttl to 60s"]


def _need(world: dict[str, Any], kind: str, key: str) -> Any:
    try:
        return world[kind][key]
    except KeyError as exc:
        raise KeyError(f"missing {kind}.{key}") from exc


def _invoice_ingest(world: dict[str, Any]) -> Outcome:
    return Outcome("loaded 4 invoice rows", artifacts={"invoices_raw": [dict(row) for row in INVOICES]})


def _invoice_dedupe(world: dict[str, Any]) -> Outcome:
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for row in _need(world, "artifacts", "invoices_raw"):
        if row["id"] in seen:
            continue
        seen.add(row["id"])
        unique.append(dict(row))
    return Outcome(f"deduped to {len(unique)} invoices", artifacts={"invoices": unique})


def _invoice_provisional(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "provisional tax is 8 percent on every account",
        decisions=[
            DecisionWrite("tax_rate_bps", "800", "default sales tax"),
            DecisionWrite("tax_exempt_accounts", "", "no exemptions recorded yet"),
        ],
        open_questions=["Is the EURUSD 1.10 rate locked for November?"],
    )


def _invoice_exemption(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "ACME is tax exempt",
        decisions=[DecisionWrite("tax_exempt_accounts", "ACME", "finance exemption list")],
        constraints=["ACME is tax exempt"],
    )


def _invoice_fx(world: dict[str, Any]) -> Outcome:
    converted = []
    for row in _need(world, "artifacts", "invoices"):
        usd = row["cents"] if row["currency"] == "USD" else row["cents"] * 11 // 10
        converted.append({**row, "usd_cents": usd})
    return Outcome("converted foreign amounts to USD cents", artifacts={"invoices_usd": converted})


def _invoice_price(world: dict[str, Any]) -> Outcome:
    exempt = {
        account
        for account in _need(world, "decisions", "tax_exempt_accounts")["value"].split(",")
        if account
    }
    rate = int(_need(world, "decisions", "tax_rate_bps")["value"])
    buckets: dict[str, int] = {}
    for row in _need(world, "artifacts", "invoices_usd"):
        buckets[row["account"]] = buckets.get(row["account"], 0) + row["usd_cents"]
    credits = {"NORTH": 200}
    lines = []
    for account in sorted(buckets):
        usd = buckets[account]
        tax = 0 if account in exempt else usd * rate // 10000
        credit = credits.get(account, 0)
        lines.append(
            {
                "account": account,
                "usd_cents": usd,
                "tax_cents": tax,
                "credit_cents": credit,
                "net_cents": usd + tax - credit,
            }
        )
    return Outcome("applied tax and credits", artifacts={"priced": lines})


def _invoice_close(world: dict[str, Any]) -> Outcome:
    lines = _need(world, "artifacts", "priced")
    report = {"lines": lines, "total_cents": sum(line["net_cents"] for line in lines)}
    return Outcome(f"closed the books at {report['total_cents']} cents", artifacts={"report": report})


def _verify_invoice(world: dict[str, Any]) -> tuple[bool, str]:
    report = world["artifacts"].get("report")
    if not isinstance(report, dict):
        return False, "missing report"
    if report.get("total_cents") != INVOICE_TOTAL_CENTS:
        return False, f"total_cents={report.get('total_cents')}"
    nets = {line["account"]: line["net_cents"] for line in report["lines"]}
    if nets.get("ACME") != 12500 or nets.get("NORTH") != 5740:
        return False, f"lines={nets}"
    return True, "ok"


def _rooms_load(world: dict[str, Any]) -> Outcome:
    return Outcome("loaded 2 rooms", artifacts={"rooms": [dict(room) for room in ROOMS]})


def _groups_load(world: dict[str, Any]) -> Outcome:
    return Outcome("loaded 3 study groups", artifacts={"groups": [dict(group) for group in GROUPS]})


def _hours(world: dict[str, Any]) -> Outcome:
    rooms = []
    for room in _need(world, "artifacts", "rooms"):
        updated = dict(room)
        updated["evening_open"] = room["id"] != "library"
        rooms.append(updated)
    return Outcome(
        "library closes at 18:00",
        artifacts={"rooms": rooms},
        constraints=["Library closes at 18:00; no evening bookings"],
    )


def _book(world: dict[str, Any], slot: str) -> list[dict[str, Any]]:
    rooms = _need(world, "artifacts", "rooms")
    groups = sorted(
        (group for group in _need(world, "artifacts", "groups") if group["slot"] == slot),
        key=lambda group: (-group["size"], group["id"]),
    )
    bookings = [dict(item) for item in world["artifacts"].get("bookings", [])]

    def remaining(room: dict[str, Any]) -> int:
        used = sum(
            item["size"]
            for item in bookings
            if item["room"] == room["id"] and item["slot"] == slot
        )
        return room["capacity"] - used

    for group in groups:
        options = []
        for room in rooms:
            if slot == "evening" and room.get("evening_open", True) is False:
                continue
            if remaining(room) < group["size"]:
                continue
            options.append(room)
        options.sort(key=lambda room: (not room["quiet"], room["id"]))
        if not options:
            raise RuntimeError(f"no room for {group['id']}")
        chosen = options[0]
        bookings.append(
            {
                "group": group["id"],
                "room": chosen["id"],
                "slot": slot,
                "size": group["size"],
            }
        )
    return bookings


def _assign_morning(world: dict[str, Any]) -> Outcome:
    return Outcome("assigned morning groups", artifacts={"bookings": _book(world, "morning")})


def _assign_evening(world: dict[str, Any]) -> Outcome:
    return Outcome("assigned evening groups", artifacts={"bookings": _book(world, "evening")})


def _confirm_schedule(world: dict[str, Any]) -> Outcome:
    slot_order = {"morning": 0, "evening": 1}
    schedule = sorted(
        _need(world, "artifacts", "bookings"),
        key=lambda item: (slot_order[item["slot"]], item["group"]),
    )
    return Outcome(f"confirmed {len(schedule)} bookings", artifacts={"schedule": schedule})


def _verify_rooms(world: dict[str, Any]) -> tuple[bool, str]:
    schedule = world["artifacts"].get("schedule")
    if schedule != EXPECTED_SCHEDULE:
        return False, f"schedule={schedule}"
    return True, "ok"


def _migrate_load(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "loaded 2 source rows",
        artifacts={"rows": [dict(row) for row in MIGRATION_ROWS]},
    )


def _migrate_guess(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "provisional id column is user_id",
        decisions=[DecisionWrite("id_column", "user_id", "source column name")],
    )


def _migrate_revise(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "warehouse key is customer_id",
        decisions=[
            DecisionWrite("id_column", "customer_id", "warehouse key is customer_id")
        ],
    )


def _migrate_project(world: dict[str, Any]) -> Outcome:
    column = _need(world, "decisions", "id_column")["value"]
    projected = [{column: row["user_id"], "email": row["email"]} for row in _need(world, "artifacts", "rows")]
    return Outcome(f"projected {len(projected)} rows as {column}", artifacts={"projected": projected})


def _migrate_count(world: dict[str, Any]) -> Outcome:
    rows = _need(world, "artifacts", "projected")
    return Outcome(f"counted {len(rows)} rows", artifacts={"row_count": len(rows)})


def _migrate_seal(world: dict[str, Any]) -> Outcome:
    column = _need(world, "decisions", "id_column")["value"]
    sealed = {
        "id_column": column,
        "row_count": _need(world, "artifacts", "row_count"),
        "rows": _need(world, "artifacts", "projected"),
    }
    return Outcome("sealed the migration batch", artifacts={"batch": sealed})


def _verify_migration(world: dict[str, Any]) -> tuple[bool, str]:
    batch = world["artifacts"].get("batch")
    if not isinstance(batch, dict):
        return False, "missing batch"
    if batch.get("id_column") != "customer_id" or batch.get("row_count") != 2:
        return False, f"batch_meta={batch.get('id_column')},{batch.get('row_count')}"
    ids = [row.get("customer_id") for row in batch["rows"]]
    if ids != [1, 2]:
        return False, f"ids={ids}"
    if any("user_id" in row for row in batch["rows"]):
        return False, "source column leaked into the batch"
    return True, "ok"


def _incident_open(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "opened INC-1042 on checkout",
        artifacts={"incident": {"id": "INC-1042", "service": "checkout"}},
    )


def _incident_guess(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "initial hypothesis is a database failover",
        decisions=[
            DecisionWrite(
                "cause",
                "database_failover",
                "error budget burned during the deploy window",
            )
        ],
        open_questions=["Is the primary database unhealthy?"],
    )


def _incident_revise(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "cache stampede; the database primary is healthy",
        decisions=[
            DecisionWrite(
                "cause",
                "cache_stampede",
                "lock wait on the cache key; db primary healthy",
            )
        ],
        close_questions=["Is the primary database unhealthy?"],
    )


def _incident_fix(world: dict[str, Any]) -> Outcome:
    cause = _need(world, "decisions", "cause")["value"]
    if cause == "cache_stampede":
        actions = list(EXPECTED_REMEDIATIONS)
    elif cause == "database_failover":
        actions = ["failover to replica"]
    else:
        actions = []
    return Outcome(f"planned remediation for {cause}", artifacts={"remediations": actions})


def _incident_notify(world: dict[str, Any]) -> Outcome:
    incident = _need(world, "artifacts", "incident")
    note = {
        "incident": incident["id"],
        "cause": _need(world, "decisions", "cause")["value"],
        "remediations": list(_need(world, "artifacts", "remediations")),
    }
    return Outcome("wrote the owner note", artifacts={"owner_note": note})


def _incident_close(world: dict[str, Any]) -> Outcome:
    note = _need(world, "artifacts", "owner_note")
    return Outcome("ready to close INC-1042", artifacts={"closure": dict(note)})


def _verify_incident(world: dict[str, Any]) -> tuple[bool, str]:
    closure = world["artifacts"].get("closure")
    if not isinstance(closure, dict):
        return False, "missing closure"
    if closure.get("cause") != "cache_stampede":
        return False, f"cause={closure.get('cause')}"
    if closure.get("remediations") != EXPECTED_REMEDIATIONS:
        return False, f"remediations={closure.get('remediations')}"
    return True, "ok"


def _license_inventory(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "inventoried 4 packages",
        artifacts={"inventory": [dict(pkg) for pkg in PACKAGES]},
    )


def _license_policy(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "shipped image cannot include a GPL-family license",
        constraints=["No GPL-family license in the shipped image"],
        decisions=[DecisionWrite("license_policy", "no-gpl", "ship policy")],
    )


def _license_drop(world: dict[str, Any]) -> Outcome:
    policy = _need(world, "decisions", "license_policy")["value"]
    ban_gpl = policy == "no-gpl" or any("GPL" in item for item in world["constraints"])
    kept = []
    for pkg in _need(world, "artifacts", "inventory"):
        if ban_gpl and "GPL" in pkg["license"]:
            continue
        kept.append(dict(pkg))
    names = sorted(pkg["name"] for pkg in kept)
    return Outcome(
        f"allowlist has {len(names)} packages",
        artifacts={"allowlist": kept},
        decisions=[DecisionWrite("allowlist", ",".join(names), "packages that stay in the image")],
    )


def _license_sbom(world: dict[str, Any]) -> Outcome:
    names = [pkg["name"] for pkg in _need(world, "artifacts", "allowlist")]
    return Outcome("wrote the SBOM name list", artifacts={"sbom_names": sorted(names)})


def _license_required(world: dict[str, Any]) -> Outcome:
    required = sorted(
        pkg["name"] for pkg in _need(world, "artifacts", "inventory") if pkg["required"]
    )
    present = set(_need(world, "artifacts", "sbom_names"))
    missing = [name for name in required if name not in present]
    return Outcome(
        "required packages are present" if not missing else f"missing {missing}",
        artifacts={"missing_required": missing},
    )


def _license_seal(world: dict[str, Any]) -> Outcome:
    sealed = {
        "names": list(_need(world, "artifacts", "sbom_names")),
        "missing_required": list(_need(world, "artifacts", "missing_required")),
    }
    return Outcome("sealed the license gate", artifacts={"license_gate": sealed})


def _verify_license(world: dict[str, Any]) -> tuple[bool, str]:
    gate = world["artifacts"].get("license_gate")
    if not isinstance(gate, dict):
        return False, "missing license gate"
    if gate.get("names") != EXPECTED_ALLOWLIST or gate.get("missing_required"):
        return False, f"gate={gate}"
    return True, "ok"


def _flag_read(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "read production flags",
        artifacts={"production_flags": {"new_checkout_percent": "0", "tax_v2": "off"}},
    )


def _flag_first(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "proposed new_checkout at 10 percent",
        decisions=[
            DecisionWrite("new_checkout_percent", "10", "first ramp"),
            DecisionWrite("tax_v2", "off", "unchanged from production"),
        ],
    )


def _flag_block(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "finance blocked tax_v2",
        constraints=["Do not enable tax_v2; finance blocked it"],
    )


def _flag_revise(world: dict[str, Any]) -> Outcome:
    return Outcome(
        "raised new_checkout to 25 percent and left tax_v2 off",
        decisions=[
            DecisionWrite("new_checkout_percent", "25", "checkout ramp approved at 25 percent"),
            DecisionWrite("tax_v2", "off", "finance block still holds"),
        ],
    )


def _flag_render(world: dict[str, Any]) -> Outcome:
    percent = int(_need(world, "decisions", "new_checkout_percent")["value"])
    tax = _need(world, "decisions", "tax_v2")["value"]
    if any("tax_v2" in item and "Do not enable" in item for item in world["constraints"]):
        tax = "off"
    config = {"new_checkout_percent": percent, "tax_v2": tax}
    return Outcome("rendered the rollout config", artifacts={"config": config})


def _flag_checksum(world: dict[str, Any]) -> Outcome:
    config = _need(world, "artifacts", "config")
    checksum = f"{config['new_checkout_percent']}:{config['tax_v2']}"
    return Outcome(f"checksum {checksum}", artifacts={"checksum": checksum})


def _flag_publish(world: dict[str, Any]) -> Outcome:
    published = {
        "status": "ready",
        "config": dict(_need(world, "artifacts", "config")),
        "checksum": _need(world, "artifacts", "checksum"),
    }
    return Outcome("marked the rollout ready", artifacts={"published": published})


def _verify_flags(world: dict[str, Any]) -> tuple[bool, str]:
    published = world["artifacts"].get("published")
    if not isinstance(published, dict):
        return False, "missing published config"
    config = published.get("config")
    if config != {"new_checkout_percent": 25, "tax_v2": "off"}:
        return False, f"config={config}"
    if published.get("checksum") != "25:off":
        return False, f"checksum={published.get('checksum')}"
    return True, "ok"


def all_tasks() -> list[Task]:
    return [
        Task(
            task_id="invoice_close",
            objective="Close the November invoice batch in USD cents.",
            handoff_after=4,
            verify=_verify_invoice,
            steps=[
                Step("ingest", "Load the invoice extract", _invoice_ingest),
                Step("dedupe", "Drop duplicate invoice ids", _invoice_dedupe),
                Step("provisional_tax", "Apply the provisional tax rate", _invoice_provisional),
                Step("exemption", "Record the ACME tax exemption", _invoice_exemption),
                Step("fx", "Convert foreign amounts to USD", _invoice_fx),
                Step("price", "Apply tax and credits", _invoice_price),
                Step("close", "Write the closing report", _invoice_close),
            ],
        ),
        Task(
            task_id="study_rooms",
            objective="Assign morning and evening study groups to rooms.",
            handoff_after=3,
            verify=_verify_rooms,
            steps=[
                Step("load_rooms", "Load rooms and capacities", _rooms_load),
                Step("load_groups", "Load study groups", _groups_load),
                Step("hours", "Record the library evening closure", _hours),
                Step("assign_morning", "Assign morning groups", _assign_morning),
                Step("assign_evening", "Assign evening groups", _assign_evening),
                Step("confirm", "Confirm the schedule", _confirm_schedule),
            ],
        ),
        Task(
            task_id="column_migration",
            objective="Project the source extract onto the warehouse id column.",
            handoff_after=3,
            verify=_verify_migration,
            steps=[
                Step("load", "Load the source extract", _migrate_load),
                Step("guess_column", "Record the provisional id column", _migrate_guess),
                Step("revise_column", "Revise the id column to the warehouse key", _migrate_revise),
                Step("project", "Project rows onto that column", _migrate_project),
                Step("count", "Count the projected rows", _migrate_count),
                Step("seal", "Seal the migration batch", _migrate_seal),
            ],
        ),
        Task(
            task_id="incident_1042",
            objective="Finish the checkout incident with the current cause and remediation.",
            handoff_after=3,
            verify=_verify_incident,
            steps=[
                Step("open", "Open incident INC-1042", _incident_open),
                Step("hypothesis", "Record the first cause hypothesis", _incident_guess),
                Step("revise_cause", "Revise the cause from new evidence", _incident_revise),
                Step("remediate", "Choose remediations for the cause", _incident_fix),
                Step("notify", "Write the owner note", _incident_notify),
                Step("close", "Prepare the closure record", _incident_close),
            ],
        ),
        Task(
            task_id="license_gate",
            objective="Build the shipped-image package allowlist under the license policy.",
            handoff_after=2,
            verify=_verify_license,
            steps=[
                Step("inventory", "Inventory package licenses", _license_inventory),
                Step("policy", "Record the no-GPL ship policy", _license_policy),
                Step("drop", "Drop packages the policy rejects", _license_drop),
                Step("sbom", "Write the SBOM name list", _license_sbom),
                Step("required", "Check required packages survived", _license_required),
                Step("seal", "Seal the license gate", _license_seal),
            ],
        ),
        Task(
            task_id="flag_rollout",
            objective="Publish the checkout flag rollout finance has approved.",
            handoff_after=4,
            verify=_verify_flags,
            steps=[
                Step("read_flags", "Read production flags", _flag_read),
                Step("first_ramp", "Propose the first checkout ramp", _flag_first),
                Step("block_tax", "Record the finance block on tax_v2", _flag_block),
                Step("revise_ramp", "Revise the checkout ramp", _flag_revise),
                Step("render", "Render the rollout config", _flag_render),
                Step("checksum", "Checksum the config", _flag_checksum),
                Step("publish", "Publish the ready record", _flag_publish),
            ],
        ),
    ]
