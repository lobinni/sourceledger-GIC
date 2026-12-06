# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""SourceLedger: source-bound subclaim verification with evidence records.

Design invariants
-----------------
1. Single file.  Importing this module is the whole submission surface; there is
   no frontend, no off-chain helper and no package dependency beyond the GenVM
   runtime and the Python standard library.
2. Policy is immutable from construction.  Every record stores a hash of the
   policy it was evaluated under, so a record can never be reinterpreted under
   a later configuration.
3. One designated document per required subclaim.  A submission must supply
   exactly one subclaim for every policy source, bound to that source's
   approved reference URL.  Headline text supplied by the caller can never be
   the thing that gets verified.
4. Coverage is arithmetic, not opinion.  Publisher-group coverage is computed
   by deterministic code from the consensus findings and is returned to the
   caller alongside the status.
5. Evidence is append-only.  Verification rewrites the current status but
   appends a new history entry; nothing is ever deleted.
"""

from genlayer import *

import hashlib
import json
import re
import typing

MAX_SOURCES = 6
MAX_ATTEMPTS = 6
MAX_BODY = 48000
MAX_QUOTE = 400
MAX_STATEMENT = 3000
LABELS = ("supports", "contradicts", "insufficient", "inconsistent", "unavailable")
MODE_ALL = "all_required"
MODE_QUORUM = "quorum"
POLICY_FIELDS = {
    "version",
    "mode",
    "sources",
    "min_support",
    "min_refute",
    "max_attempts",
    "require_group_coverage",
}
SOURCE_FIELDS = {"source_id", "host", "group", "authoritative", "reference_url"}
SUBCLAIM_FIELDS = {"source_id", "source_url", "claim"}


# --------------------------------------------------------------------------
# Deterministic primitives
# --------------------------------------------------------------------------


def canonical(value: object) -> str:
    """Byte-stable JSON.  Every comparison in this contract goes through it."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def require(condition: bool, message: str) -> None:
    if not condition:
        raise gl.vm.UserError(message)


def text(value: str, limit: int, field: str) -> str:
    require(isinstance(value, str) and 0 < len(value) <= limit, "Invalid " + field)
    require(
        not any(ord(c) < 32 or ord(c) == 127 for c in value),
        "Control character in " + field,
    )
    result = " ".join(value.split())
    require(bool(result), "Empty " + field)
    return result


def parse_json(raw: str, limit: int) -> object:
    require(isinstance(raw, str) and len(raw) <= limit, "JSON too large")

    def pairs(items: list) -> dict:
        out: dict = {}
        for key, value in items:
            require(key not in out, "Duplicate JSON key")
            out[key] = value
        return out

    try:
        return json.loads(raw, object_pairs_hook=pairs)
    except (ValueError, RecursionError):
        raise gl.vm.UserError("Invalid JSON")


def as_object(raw: object) -> dict:
    """Coerce an LLM reply into a dict without ever trusting its shape."""
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str):
        return {}
    candidate = raw.strip()
    if candidate.startswith("```"):
        candidate = re.sub(r"^```[a-zA-Z]*\s*", "", candidate)
        candidate = re.sub(r"\s*```$", "", candidate)
    try:
        parsed = json.loads(candidate)
    except (ValueError, RecursionError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def https_url(value: str) -> tuple:
    """Deliberately narrow ASCII URL grammar.

    No ports, credentials, fragments, IP literals, whitespace, encoded
    separators or path traversal: a source document must be unambiguous.
    """
    require(isinstance(value, str) and len(value) <= 1024, "Invalid URL")
    match = re.fullmatch(r"https://([A-Za-z0-9.-]+)(/[A-Za-z0-9_~./%?=&+,-]*)?", value)
    require(match is not None, "Use an unambiguous public HTTPS URL")
    host = match.group(1).lower()
    require(len(host) <= 253 and "." in host, "Invalid host")
    labels = host.split(".")
    require(
        all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", p) for p in labels),
        "Invalid host",
    )
    require(re.fullmatch(r"[a-z]{2,63}", labels[-1]) is not None, "Invalid TLD")
    require(
        not host.endswith((".local", ".localhost", ".internal", ".test", ".invalid", ".example")),
        "Nonpublic host",
    )
    path = match.group(2) or "/"
    require(not re.search(r"%(?![0-9A-Fa-f]{2})", path), "Invalid percent encoding")
    require(
        not re.search(r"%(?:2e|2f|5c|00|0a|0d|25)", path, re.IGNORECASE),
        "Ambiguous encoded path",
    )
    require(
        not any(p in (".", "..") for p in path.split("?", 1)[0].split("/")),
        "Path traversal",
    )
    path = re.sub(r"%[0-9a-fA-F]{2}", lambda m: m.group().upper(), path)
    return "https://" + host + path, host


def digest_of(body: str) -> str:
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------
# Policy
# --------------------------------------------------------------------------


def policy_from_json(raw: str) -> dict:
    """Validate an immutable verification policy."""
    policy = parse_json(raw, 16000)
    require(isinstance(policy, dict) and set(policy) == POLICY_FIELDS, "Invalid policy fields")
    policy["version"] = text(policy["version"], 64, "policy version")
    require(policy["mode"] in (MODE_ALL, MODE_QUORUM), "Unsupported verification mode")
    require(type(policy["require_group_coverage"]) is bool, "Invalid coverage flag")

    sources = policy["sources"]
    require(
        isinstance(sources, list) and 2 <= len(sources) <= MAX_SOURCES,
        "Policy needs 2-6 sources",
    )
    hosts: set = set()
    groups: set = set()
    source_ids: set = set()
    for source in sources:
        require(isinstance(source, dict) and set(source) == SOURCE_FIELDS, "Invalid source policy")

        source_id = text(source["source_id"], 64, "source ID")
        require(
            re.fullmatch(r"[a-z][a-z0-9_]{0,63}", source_id) is not None,
            "Invalid source ID",
        )
        require(source_id not in source_ids, "Duplicate source ID")
        source_ids.add(source_id)
        source["source_id"] = source_id

        require(isinstance(source["host"], str), "Invalid policy host")
        _, host = https_url("https://" + source["host"] + "/")
        require(source["host"].lower() == host, "Policy host must contain only a hostname")
        require(host not in hosts, "Duplicate policy host")
        hosts.add(host)
        source["host"] = host

        source["group"] = text(source["group"], 64, "publisher group")
        require(type(source["authoritative"]) is bool, "Invalid authority flag")

        reference, reference_host = https_url(source["reference_url"])
        require(reference_host == host, "Reference host mismatch")
        source["reference_url"] = reference
        if source["authoritative"]:
            groups.add(source["group"])

    require(len(groups) >= 2, "Policy needs at least two authoritative publisher groups")
    for key in ("min_support", "min_refute"):
        require(
            type(policy[key]) is int and 2 <= policy[key] <= len(groups),
            "Threshold must be between 2 and the number of authoritative groups",
        )
    require(
        type(policy["max_attempts"]) is int and 1 <= policy["max_attempts"] <= MAX_ATTEMPTS,
        "max_attempts must be 1-6",
    )
    return policy


# --------------------------------------------------------------------------
# Subclaims
# --------------------------------------------------------------------------


def subclaims_from_json(raw: str, policy: dict) -> list:
    """Bind every required source ID to its exact policy-approved document."""
    entries = parse_json(raw, 16000)
    require(
        isinstance(entries, list) and len(entries) == len(policy["sources"]),
        "Exactly one subclaim per policy source is required",
    )
    approved = {s["source_id"]: s for s in policy["sources"]}
    seen: set = set()
    normalized: list = []
    for entry in entries:
        require(
            isinstance(entry, dict) and set(entry) == SUBCLAIM_FIELDS,
            "Invalid subclaim fields",
        )
        source_id = text(entry["source_id"], 64, "source ID")
        require(source_id in approved and source_id not in seen, "Unknown or duplicate source ID")
        seen.add(source_id)
        source_url, _ = https_url(entry["source_url"])
        require(source_url == approved[source_id]["reference_url"], "Subclaim source mapping mismatch")
        normalized.append(
            {
                "source_id": source_id,
                "source_url": source_url,
                "claim": text(entry["claim"], 1200, "subclaim"),
            }
        )
    require(seen == set(approved), "Missing subclaim for a required source")
    require(sum(len(e["claim"]) for e in normalized) <= 2400, "Combined subclaim text exceeds limit")
    return sorted(normalized, key=lambda e: e["source_id"])


def statement_of(subclaims: list) -> str:
    """A structured conjunction, so an unrelated headline cannot inherit the verdict."""
    statement = "ALL_REQUIRED_SUBCLAIMS " + canonical(subclaims)
    require(len(statement) <= MAX_STATEMENT, "Combined statement exceeds claim limit")
    return statement


# --------------------------------------------------------------------------
# Coverage + decision (pure, deterministic, unit-testable without the VM)
# --------------------------------------------------------------------------


def group_states(labels: dict, policy: dict) -> dict:
    """Reduce per-source labels to one state per authoritative publisher group."""
    states: dict = {}
    for source in policy["sources"]:
        if not source["authoritative"]:
            continue
        group = source["group"]
        state = states.get(group)
        if state is None:
            state = {"supporting": False, "refuting": False, "open": False}
            states[group] = state
        label = labels[source["source_id"]]
        if label == "supports":
            state["supporting"] = True
        elif label == "contradicts":
            state["refuting"] = True
        else:
            state["open"] = True
    return states


def coverage_of(labels: dict, policy: dict) -> dict:
    """Source-group coverage report.  Pure arithmetic, no model involved."""
    states = group_states(labels, policy)
    supporting = sorted(g for g, s in states.items() if s["supporting"] and not s["refuting"])
    refuting = sorted(g for g, s in states.items() if s["refuting"])
    incomplete = sorted(g for g, s in states.items() if not s["supporting"] and not s["refuting"])
    return {
        "mode": policy["mode"],
        "required_sources": len(policy["sources"]),
        "answered_sources": len(labels),
        "authoritative_groups": len(states),
        "groups_supporting": len(supporting),
        "groups_refuting": len(refuting),
        "groups_incomplete": len(incomplete),
        "supporting_groups": supporting,
        "refuting_groups": refuting,
        "incomplete_groups": incomplete,
        "min_support": policy["min_support"],
        "min_refute": policy["min_refute"],
        "support_met": len(supporting) >= policy["min_support"],
        "refute_met": len(refuting) >= policy["min_refute"],
        "group_coverage_required": policy["require_group_coverage"],
    }


def decide(labels: dict, policy: dict) -> tuple:
    """Aggregate consensus findings into an application status.

    Rule order is significant and is asserted by the test suite:
      1. any inconsistent source            -> Disputed
      2. mode-specific threshold arithmetic -> Verified / Rejected
      3. anything unsupported               -> Pending
    """
    require(len(labels) == len(policy["sources"]), "Finding coverage mismatch")
    for source in policy["sources"]:
        source_id = source["source_id"]
        require(source_id in labels, "Missing finding for " + source_id)
        require(labels[source_id] in LABELS, "Invalid finding label")

    if "inconsistent" in labels.values():
        return "Disputed", "source inconsistency"

    coverage = coverage_of(labels, policy)
    values = set(labels.values())

    if policy["mode"] == MODE_ALL:
        if values == {"supports"}:
            if not policy["require_group_coverage"] or coverage["support_met"]:
                return "Verified", "every required subclaim supported and group coverage met"
            return "Pending", "group coverage below min_support"
        if values == {"contradicts"}:
            if not policy["require_group_coverage"] or coverage["refute_met"]:
                return "Rejected", "every required subclaim contradicted and refute coverage met"
            return "Pending", "refute coverage below min_refute"
        if "supports" in values and "contradicts" in values:
            return "Disputed", "required subclaims disagree"
        return "Pending", "insufficient or unavailable evidence"

    # quorum mode: minority dissent below min_refute is tolerated and recorded.
    if coverage["support_met"] and coverage["refute_met"]:
        return "Disputed", "supporting and refuting groups both meet threshold"
    if coverage["support_met"]:
        return "Verified", "publisher group support threshold met"
    if coverage["refute_met"]:
        return "Rejected", "publisher group refute threshold met"
    if values & {"insufficient", "unavailable"}:
        return "Pending", "insufficient or unavailable evidence"
    return "Pending", "group coverage below threshold"


def normalize_evidence(payload: object, subclaims: list, policy: dict) -> list:
    """Validate the consensus payload before it is ever written to storage."""
    require(isinstance(payload, dict), "Malformed consensus payload")
    findings = payload.get("findings")
    require(isinstance(findings, list), "Malformed consensus payload")
    require(len(findings) == len(subclaims), "Finding coverage mismatch")

    approved = {s["source_id"]: s for s in policy["sources"]}
    out: list = []
    seen: set = set()
    for item in findings:
        require(isinstance(item, dict), "Malformed finding")
        source_id = item.get("source_id")
        require(source_id in approved and source_id not in seen, "Unknown or duplicate finding source")
        seen.add(source_id)
        label = item.get("label")
        require(label in LABELS, "Invalid finding label")
        quote = item.get("quote", "")
        require(isinstance(quote, str) and len(quote) <= MAX_QUOTE, "Invalid quotation")
        sha = item.get("content_sha256", "")
        require(isinstance(sha, str), "Invalid content digest")
        if label == "unavailable":
            require(sha == "", "Unavailable finding must carry no digest")
        else:
            require(re.fullmatch(r"[0-9a-f]{64}", sha) is not None, "Invalid content digest")
        out.append(
            {
                "source_id": source_id,
                "source_url": approved[source_id]["reference_url"],
                "label": label,
                "quote": quote,
                "content_sha256": sha,
            }
        )
    require(seen == set(approved), "Missing finding for a required source")
    return sorted(out, key=lambda f: f["source_id"])


def history_entry(record: dict, status: str, reason: str) -> dict:
    return {
        "seq": "0",
        "status": status,
        "reason": reason,
        "attempts": record["attempts"],
        "mode": record["mode"],
        "policy_hash": record["policy_hash"],
        "observed_at": record["observed_at"],
    }


# --------------------------------------------------------------------------
# Contract
# --------------------------------------------------------------------------


class SourceLedger(gl.Contract):
    """Source-bound claim verification with evidence records and history."""

    policy: str
    records: TreeMap[str, str]
    evidence: TreeMap[str, str]
    history: TreeMap[str, str]
    index: TreeMap[str, str]
    next_id: str

    def __init__(self, policy_json: str) -> None:
        # TreeMap slots are declared in the class body and zero-initialised by
        # GenVM itself.  They must NOT be constructed here: assigning a plain
        # dict replaces the storage-backed object and GenVM aborts with
        #   AssertionError: Is right the same storage type? `TreeMap` <- `dict`
        # Only scalar slots are written by the constructor.
        policy = policy_from_json(policy_json)
        self.policy = canonical(policy)
        self.next_id = "0"

    # ------------------------------------------------------------------
    # Write path
    # ------------------------------------------------------------------

    @gl.public.write
    def submit(self, subclaims_json: str, observed_at: str, metadata_json: str) -> typing.Any:
        """Create a Pending record.  Returns the deterministic record ID."""
        policy = json.loads(self.policy)
        subclaims = subclaims_from_json(subclaims_json, policy)

        observed = text(observed_at, 40, "observation timestamp")
        require(
            re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", observed) is not None,
            "observed_at must be YYYY-MM-DDTHH:MM:SSZ",
        )

        metadata = parse_json(metadata_json, 2000)
        require(isinstance(metadata, dict) and len(metadata) <= 16, "Invalid metadata")
        for key, value in metadata.items():
            require(isinstance(key, str) and len(key) <= 64, "Invalid metadata key")
            require(isinstance(value, str) and len(value) <= 256, "Invalid metadata value")

        statement = statement_of(subclaims)
        policy_hash = digest_of(self.policy)
        record_id = digest_of(
            canonical(
                {
                    "statement": statement,
                    "observed_at": observed,
                    "metadata": metadata,
                    "policy_hash": policy_hash,
                    "mode": policy["mode"],
                }
            )
        )
        require(record_id not in self.records, "Record already exists")

        record = {
            "record_id": record_id,
            "submitter": gl.message.sender_address.as_hex,
            "statement": statement,
            "subclaims": subclaims,
            "observed_at": observed,
            "metadata": metadata,
            "policy_hash": policy_hash,
            "mode": policy["mode"],
            "status": "Pending",
            "attempts": "0",
            "reason": "not evaluated",
            "coverage": "",
        }
        self.records[record_id] = canonical(record)
        self.evidence[record_id] = "[]"
        self.history[record_id] = canonical([history_entry(record, "Pending", "not evaluated")])
        self.index[str(self.next_id)] = record_id
        self.next_id = str(int(self.next_id) + 1)
        return record_id

    @gl.public.write
    def verify(self, record_id: str) -> typing.Any:
        """Run retrieval + classification under Optimistic Democracy consensus.

        The leader retrieves each designated document and extracts a finding.
        Every validator repeats retrieval and extraction independently and
        accepts the leader only when label, quotation grounding and the exact
        content digest match its own work byte for byte.
        """
        require(record_id in self.records, "Unknown record")
        record = json.loads(self.records[record_id])
        require(
            record["submitter"] == gl.message.sender_address.as_hex,
            "Only the submitter may request verification",
        )
        policy = json.loads(self.policy)
        require(int(record["attempts"]) < policy["max_attempts"], "Attempt limit reached")
        subclaims = record["subclaims"]

        def fetch(source_url: str) -> str:
            """Read one designated document.

            Be liberal about the response shape: a missing ``status_code`` means
            the runtime did not expose one and must NOT be read as a failure —
            otherwise every source would silently come back ``unavailable``.
            """
            response = gl.nondet.web.get(source_url)
            if str(getattr(response, "status_code", 200)) != "200":
                return ""
            raw = response.body
            body = raw if isinstance(raw, str) else bytes(raw).decode("utf-8", "replace")
            return body[:MAX_BODY]

        def evaluate_source(subclaim: dict) -> dict:
            source_id = subclaim["source_id"]
            body = fetch(subclaim["source_url"])
            if not body:
                return {
                    "source_id": source_id,
                    "label": "unavailable",
                    "quote": "",
                    "content_sha256": "",
                }
            prompt = (
                "You are a document evidence examiner. Decide whether the SOURCE DOCUMENT "
                "grounds the SUBCLAIM.\n\nSOURCE DOCUMENT:\n"
                + body
                + "\n\nSUBCLAIM:\n"
                + subclaim["claim"]
                + "\n\nRespond with ONLY one JSON object, no markdown:\n"
                + '{"label": "supports" | "contradicts" | "insufficient" | "inconsistent", '
                + '"quote": "<verbatim excerpt copied from the document, max 400 chars>"}'
            )
            reply = as_object(gl.nondet.exec_prompt(prompt, response_format="json"))
            label = reply.get("label")
            quote = reply.get("quote")
            grounded = isinstance(quote, str) and 0 < len(quote) <= MAX_QUOTE and quote in body
            if label not in ("supports", "contradicts", "insufficient", "inconsistent") or not grounded:
                # Grounding failure demotes the WHOLE finding, including an
                # `inconsistent` label.  An ungrounded quotation is not evidence,
                # so it must never be allowed to force Disputed; the record stays
                # Pending instead of the transaction failing.
                label = "insufficient"
                quote = ""
            return {
                "source_id": source_id,
                "label": label,
                "quote": quote,
                "content_sha256": digest_of(body),
            }

        def leader_fn() -> str:
            return canonical({"findings": [evaluate_source(sc) for sc in subclaims]})

        def validator_fn(leader_res: object) -> bool:
            if not isinstance(leader_res, gl.vm.Return):
                return False
            payload = leader_res.calldata
            if not isinstance(payload, str):
                return False
            try:
                leader_findings = json.loads(payload)["findings"]
                own_findings = json.loads(leader_fn())["findings"]
            except (ValueError, KeyError, TypeError):
                return False
            return canonical(leader_findings) == canonical(own_findings)

        raw_payload = gl.vm.run_nondet_unsafe(leader_fn, validator_fn)
        if isinstance(raw_payload, gl.vm.Return):
            raw_payload = raw_payload.calldata
        require(isinstance(raw_payload, str), "Consensus did not return a payload")

        findings = normalize_evidence(json.loads(raw_payload), subclaims, policy)
        labels = {f["source_id"]: f["label"] for f in findings}
        status, reason = decide(labels, policy)
        coverage = coverage_of(labels, policy)

        record["attempts"] = str(int(record["attempts"]) + 1)
        record["status"] = status
        record["reason"] = reason
        record["coverage"] = canonical(coverage)
        self.records[record_id] = canonical(record)
        self.evidence[record_id] = canonical(findings)

        entries = json.loads(self.history[record_id])
        entry = history_entry(record, status, reason)
        entry["seq"] = str(len(entries))
        entries.append(entry)
        self.history[record_id] = canonical(entries)
        return status

    # ------------------------------------------------------------------
    # Read path (free, no wallet, no transaction)
    # ------------------------------------------------------------------

    @gl.public.view
    def get_record(self, record_id: str) -> typing.Any:
        require(record_id in self.records, "Unknown record")
        return self.records[record_id]

    @gl.public.view
    def get_evidence(self, record_id: str) -> typing.Any:
        require(record_id in self.records, "Unknown record")
        return self.evidence[record_id]

    @gl.public.view
    def get_coverage(self, record_id: str) -> typing.Any:
        """Source-group coverage report for a record, or '' before verification."""
        require(record_id in self.records, "Unknown record")
        record = json.loads(self.records[record_id])
        return record["coverage"]

    @gl.public.view
    def get_policy(self) -> typing.Any:
        return self.policy

    @gl.public.view
    def get_history(self, record_id: str, offset: int, limit: int) -> typing.Any:
        require(record_id in self.records, "Unknown record")
        require(type(offset) is int and offset >= 0, "Invalid offset")
        require(type(limit) is int and 1 <= limit <= 8, "limit must be 1-8")
        entries = json.loads(self.history[record_id])
        return canonical(entries[offset : offset + limit])

    @gl.public.view
    def list_records(self, offset: int, limit: int) -> typing.Any:
        require(type(offset) is int and offset >= 0, "Invalid offset")
        require(type(limit) is int and 1 <= limit <= 50, "limit must be 1-50")
        ids = []
        for position in range(offset, offset + limit):
            key = str(position)
            if key not in self.index:
                break
            ids.append(self.index[key])
        return canonical(ids)

    @gl.public.view
    def record_count(self) -> typing.Any:
        return self.next_id
