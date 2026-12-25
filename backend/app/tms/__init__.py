"""Resilient Dellivery Mock TMS client, rate limiter, and crash-safe write outbox."""

from app.tms.client import (
    ALLOWED_WRITE_ACTIONS,
    TMSAmbiguousOutcomeError,
    TMSClient,
    TMSClientError,
    TMSConflictError,
    TMSError,
    TMSRetryExhaustedError,
    parse_retry_after,
    scrub_secrets,
)
from app.tms.outbox import (
    OutboxResult,
    TMSWriteInFlightError,
    claim_retryable_intents,
    execute_tms_write,
    make_idempotency_key,
    reconcile_via_shipment_get,
    retry_write_intent,
    shipment_matches_payload,
)
from app.tms.rate_limiter import PerKeyRateLimiter, tenant_hash_for_key

__all__ = [
    "ALLOWED_WRITE_ACTIONS",
    "OutboxResult",
    "PerKeyRateLimiter",
    "TMSAmbiguousOutcomeError",
    "TMSClient",
    "TMSClientError",
    "TMSConflictError",
    "TMSError",
    "TMSRetryExhaustedError",
    "TMSWriteInFlightError",
    "claim_retryable_intents",
    "execute_tms_write",
    "make_idempotency_key",
    "parse_retry_after",
    "reconcile_via_shipment_get",
    "retry_write_intent",
    "scrub_secrets",
    "shipment_matches_payload",
    "tenant_hash_for_key",
]
