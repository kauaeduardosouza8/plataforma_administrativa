"""
PBMS Tracker — Business Domain Services
Headless business logic services for queue management and reception processing.
Completely decoupled from presentation layer (0% Qt dependency).
"""

from __future__ import annotations

import sqlite3
from datetime import date, datetime
from typing import List, Optional, Union

from .database import get_connection, transaction
from .models import STATUS_PENDING, STATUS_RECEIVED, STATUS_WAITING, PendingItem, ReceivedHistory, parse_iso_datetime, positive_integer
from .repositories import (
    PendingItemRepository,
    ProductRepository,
    ReceivedHistoryRepository,
    SupplierRepository,
)


class QueueService:
    """
    Business service managing the PBM replenishment queue (Dashboard R1/R2).
    Coordinates adding products to the pending queue, retrieving active queue items,
    and removing items from the queue.
    """

    def __init__(
        self,
        conn: Optional[sqlite3.Connection] = None,
        pending_repo: Optional[PendingItemRepository] = None,
        product_repo: Optional[ProductRepository] = None,
    ):
        if conn is None and pending_repo is not None:
            self.conn = pending_repo.conn
        elif conn is None and product_repo is not None:
            self.conn = product_repo.conn
        elif conn is None:
            self.conn = get_connection()
        else:
            self.conn = conn

        self.pending_repo = pending_repo or PendingItemRepository(self.conn)
        self.product_repo = product_repo or ProductRepository(self.conn)

    def add_to_queue(
        self,
        product_code: int,
        notes: str = "",
        quantity: int = 1,
        sale_date: Optional[Union[str, date, datetime]] = None,
    ) -> PendingItem:
        """
        Adds a product to the pending queue awaiting replenishment.

        Parameters:
        - product_code: Code of product from master catalog.
        - notes: Optional notes/observations.
        - quantity: Quantity of product sold via PBM (default: 1).
        - sale_date: Date when the sale was made. Used as the start date for
                     the wait days counter. Defaults to current date/time.

        Returns the persisted PendingItem entity with hydrated Product relationship.
        Raises ValueError if product_code is invalid or product does not exist.
        """
        p_code = positive_integer(product_code, "Código do produto")

        if p_code <= 0:
            raise ValueError(f"Product code must be a positive integer, got {p_code}")

        product = self.product_repo.get_by_code(p_code)
        if product is None:
            raise ValueError(f"Product with code {p_code} does not exist in the catalog")

        clean_qty = positive_integer(quantity, "Quantidade")
        if clean_qty > 99999:
            raise ValueError("A quantidade deve ser de no máximo 99.999 unidades.")

        if sale_date is None:
            added_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        elif isinstance(sale_date, datetime):
            added_iso = sale_date.strftime("%Y-%m-%dT%H:%M:%S")
        elif isinstance(sale_date, date):
            added_iso = f"{sale_date.isoformat()}T00:00:00"
        elif isinstance(sale_date, str) and sale_date.strip():
            try:
                added_iso = datetime.fromisoformat(sale_date.strip()).strftime("%Y-%m-%dT%H:%M:%S")
            except ValueError:
                raise ValueError("Data da venda inválida; use uma data ISO válida.") from None
        else:
            raise ValueError("Data da venda inválida.")
        if datetime.fromisoformat(added_iso).date() > date.today():
            raise ValueError("A data da venda não pode estar no futuro.")

        item = PendingItem(
            product_code=p_code,
            product=product,
            quantity=clean_qty,
            added_at=added_iso,
            status=STATUS_PENDING,
            notes=(notes or "").strip(),
        )

        saved_item = self.pending_repo.add(item, commit=True)
        return saved_item

    def get_pending_items(
        self, as_of: Optional[Union[datetime, date]] = None
    ) -> List[PendingItem]:
        """
        Loads all active pending items from the queue with hydrated product details.
        Ordered by added_at ASC (oldest items first, FIFO).

        If `as_of` date is provided, overrides wait_days calculation relative to that date
        (useful for deterministic unit testing and time-lapse simulations).
        """
        items = self.pending_repo.list_pending()
        if as_of is not None:
            for item in items:
                item._wait_days_override = item.compute_wait_days(as_of=as_of)
        return items

    def get_by_id(self, pending_id: int) -> Optional[PendingItem]:
        """
        Retrieves a pending item by its ID.
        """
        try:
            p_id = int(pending_id)
        except (ValueError, TypeError):
            raise ValueError(f"Pending item ID must be an integer, got {pending_id!r}")
        return self.pending_repo.get_by_id(p_id)

    def remove_from_queue(self, pending_id: int) -> bool:
        """
        Removes an item from the pending queue.

        Returns True upon successful removal.
        Returns False if the item does not exist or is not in active pending status.
        """
        try:
            p_id = int(pending_id)
        except (ValueError, TypeError):
            return False

        existing = self.pending_repo.get_by_id(p_id)
        if existing is None:
            return False

        if existing.status not in (
            STATUS_PENDING,
            STATUS_WAITING,
            "pending",
            "aguardando_recebimento",
        ):
            return False

        return self.pending_repo.delete(p_id, commit=True)

    def count_pending(self) -> int:
        """
        Returns the total number of items currently in pending status.
        """
        return self.pending_repo.count_pending()


class ReceptionService:
    """
    Business service managing the physical reception and fulfillment of PBM items (R1).
    Ensures ACID transaction boundaries when transitioning pending items to received history.
    """

    def __init__(
        self,
        conn: Optional[sqlite3.Connection] = None,
        history_repo: Optional[ReceivedHistoryRepository] = None,
        pending_repo: Optional[PendingItemRepository] = None,
        supplier_repo: Optional[SupplierRepository] = None,
        product_repo: Optional[ProductRepository] = None,
    ):
        if conn is None and history_repo is not None:
            self.conn = history_repo.conn
        elif conn is None and pending_repo is not None:
            self.conn = pending_repo.conn
        elif conn is None:
            self.conn = get_connection()
        else:
            self.conn = conn

        self.history_repo = history_repo or ReceivedHistoryRepository(self.conn)
        self.pending_repo = pending_repo or PendingItemRepository(self.conn)
        self.supplier_repo = supplier_repo or SupplierRepository(self.conn)
        self.product_repo = product_repo or ProductRepository(self.conn)

    def receive_item(
        self,
        pending_item_id: int,
        supplier_id: Optional[int] = None,
        notes: str = "",
        received_at: Optional[str] = None,
    ) -> ReceivedHistory:
        """
        Processes the physical delivery and receipt of a pending item.

        Executes within an atomic SQLite transaction:
        1. Validates pending item exists and is currently pending.
        2. Validates supplier exists if supplier_id is provided.
        3. Updates pending item status to 'received' (commit=False).
        4. Calculates final wait_days between added_at and received_at.
        5. Inserts immutable audit record into received_history (commit=False).
        6. Commits transaction or rolls back entirely if any error occurs.

        Returns the created ReceivedHistory entity with hydrated product and supplier metadata.
        Raises ValueError for invalid IDs, non-existent entities, or already fulfilled items.
        """
        # 1. Validate pending_item_id
        try:
            p_id = int(pending_item_id)
        except (ValueError, TypeError):
            raise ValueError(f"Pending item ID must be an integer, got {pending_item_id!r}")

        item = self.pending_repo.get_by_id(p_id)
        if item is None:
            raise ValueError(f"Pending item with ID {p_id} not found")

        if item.status not in (
            STATUS_PENDING,
            STATUS_WAITING,
            "pending",
            "aguardando_recebimento",
        ):
            raise ValueError(
                f"Pending item {p_id} cannot be received: item is already processed with status '{item.status}'"
            )

        # 2. Validate supplier_id if supplied
        clean_supplier_id: Optional[int] = None
        supplier_name = ""
        if supplier_id is not None and str(supplier_id).strip() != "":
            try:
                clean_supplier_id = int(supplier_id)
            except (ValueError, TypeError):
                raise ValueError(f"Supplier ID must be an integer, got {supplier_id!r}")

            supplier = self.supplier_repo.get_by_id(clean_supplier_id)
            if supplier is None:
                raise ValueError(f"Supplier with ID {clean_supplier_id} not found")
            supplier_name = supplier.name

        # 3. Timestamps and wait_days calculation
        received_timestamp = received_at or datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        added_dt = parse_iso_datetime(item.added_at)
        received_dt = parse_iso_datetime(received_timestamp)
        wait_days = max(0, (received_dt.date() - added_dt.date()).days)

        merged_notes = notes.strip() if notes else item.notes

        # 4. Atomic transaction execution
        with transaction(self.conn):
            # A. Update pending item status
            updated = self.pending_repo.update_status(
                item_id=p_id,
                status=STATUS_RECEIVED,
                notes=merged_notes,
                commit=False,
                expected_status=item.status,
            )
            if not updated:
                raise ValueError(f"O item {p_id} já foi processado em outra operação.")

            # B. Insert history audit record
            history_record = ReceivedHistory(
                pending_item_id=p_id,
                product_code=item.product_code,
                supplier_id=clean_supplier_id,
                supplier_name=supplier_name,
                quantity=getattr(item, "quantity", 1),
                added_at=item.added_at,
                received_at=received_timestamp,
                wait_days=wait_days,
                notes=merged_notes,
                product=item.product,
            )
            saved_history = self.history_repo.add(history_record, commit=False)

        return saved_history

    def get_history(self, limit: int = 100, offset: int = 0) -> List[ReceivedHistory]:
        """
        Loads received history audit records with joined product and supplier metadata.
        Ordered by received_at DESC, id DESC.
        """
        return self.history_repo.list_history(limit=limit, offset=offset)

    def get_history_by_id(self, history_id: int) -> Optional[ReceivedHistory]:
        """
        Retrieves a single received history record by its ID.
        """
        try:
            h_id = int(history_id)
        except (ValueError, TypeError):
            raise ValueError(f"History ID must be an integer, got {history_id!r}")
        return self.history_repo.get_by_id(h_id)

    def count_history(self) -> int:
        """
        Returns total number of received history records.
        """
        return self.history_repo.count()
