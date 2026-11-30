"""Opt-in search index sync, independent of SLA monitoring."""

import asyncio
import logging
import os

from contextlib import suppress

import httpx

from ams_api import AMSApi
from services.similar_ticket_service import _clean_text, _redact_for_embedding, _ticket_keys, _value, _vector_documents
from services.similar_ticket_vectors import SimilarTicketVectors

logger = logging.getLogger(__name__)


def _entries(name):
    return {entry.strip().casefold() for entry in os.getenv(name, "").split(",") if entry.strip()}


def _enabled(name):
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes"}


def _approved(row):
    clients = _entries("AMS_RAG_SYNC_APPROVED_CLIENTS")
    ids = _entries("AMS_RAG_SYNC_APPROVED_TICKETS")
    client = (_value(row, "clientName") or "").casefold()
    return bool(client and client in clients or ids & {key.casefold() for key in _ticket_keys(row)})


async def _sync(ticket_ids=None):
    email = os.getenv("AMS_RAG_SYNC_EMAIL", "").strip()
    password = os.getenv("AMS_RAG_SYNC_PASSWORD", "")
    if not email or not password:
        raise ValueError("A dedicated AMS indexing account is required.")
    ams = AMSApi(email=email, password=password)
    await ams.authenticate()
    rows, details = await asyncio.gather(ams.get_tickets(), ams.get_ticket_details())
    approved = {
        _value(row, "ticketNo", "ticketId").upper(): row
        for row in rows
        if _approved(row) and _value(row, "ticketNo", "ticketId")
        and (ticket_ids is None or _ticket_keys(row) & ticket_ids)
    }
    from services.ticket_index_metadata import reconcile_records
    async with httpx.AsyncClient(timeout=30) as client:
        count = await reconcile_records(SimilarTicketVectors(client), list(approved.values()), details)
    logger.info("AMS similarity sync reconciled %d approved records.", count)


class SimilaritySyncWorker:
    def __init__(self):
        self._task = None
        self._wake = None
        self._pending = set()

    async def start(self):
        if self._task or not _enabled("AMS_RAG_SYNC_ENABLED"):
            return
        if not (_entries("AMS_RAG_SYNC_APPROVED_CLIENTS") or _entries("AMS_RAG_SYNC_APPROVED_TICKETS")):
            logger.warning("AMS similarity sync disabled because no data scope was approved.")
            return
        self._wake = asyncio.Event()
        self._task = asyncio.create_task(self._run(), name="ams-similarity-sync")

    def enqueue(self, ticket_id):
        if self._task and not self._task.done() and ticket_id:
            self._pending.add(str(ticket_id).strip().upper())
            self._wake.set()

    async def _run(self):
        loop = asyncio.get_running_loop()
        deadline = loop.time()
        while True:
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=max(0, deadline - loop.time()))
            except asyncio.TimeoutError:
                pass
            self._wake.clear()
            if loop.time() >= deadline:
                ids = None
                deadline = loop.time() + 600
            else:
                ids = set(self._pending)
            self._pending.clear()
            if ids == set():
                continue
            try:
                await _sync(ids)
            except Exception as error:
                logger.warning("AMS similarity sync failed (%s); the next full pass will retry.", type(error).__name__)

    async def stop(self):
        if self._task:
            self._task.cancel()
            with suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        self._pending.clear()
        self._wake = None


similarity_sync_worker = SimilaritySyncWorker()
