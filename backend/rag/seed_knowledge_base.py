"""
BlackStores AI Platform — Knowledge Base Seed Script

Creates 15 realistic knowledge base documents, embeds them,
and upserts to Azure AI Search for RAG retrieval.

Usage:
    python -m backend.rag.seed_knowledge_base
"""

from __future__ import annotations

from backend.config.settings import setup_logger
from backend.rag.embeddings import EmbeddingClient
from backend.rag.search_client import AzureSearchClient

logger = setup_logger("blackstores.rag.seed")

# ---------------------------------------------------------------------------
# Knowledge Base Documents (15 total)
# ---------------------------------------------------------------------------

KNOWLEDGE_DOCS = [
    # ── Return Policy (3 docs) ──────────────────────────────────────────
    {
        "id": "return-policy-general",
        "source": "BlackStores Return Policy v2.1",
        "category": "return_policy",
        "content": (
            "BlackStores Return & Refund Policy — General Guidelines\n\n"
            "Customers may request a return or refund within 24 hours of delivery "
            "for any product that arrives damaged, expired, or significantly different "
            "from its listing. To initiate a return, open the BlackStores app, navigate "
            "to 'My Orders', select the order, and tap 'Request Return'. Attach a photo "
            "of the product showing the issue.\n\n"
            "Refunds are processed within 2-3 business days to the original payment method. "
            "For COD orders, the refund is credited as BlackStores Wallet balance. "
            "Partial refunds are available if only some items in an order are affected."
        ),
    },
    {
        "id": "return-policy-perishables",
        "source": "BlackStores Return Policy v2.1",
        "category": "return_policy",
        "content": (
            "Return Policy — Perishable Items (Dairy, Fruits & Vegetables)\n\n"
            "All perishable items must be reported within 4 hours of delivery. "
            "Dairy products (milk, curd, cheese, butter) are eligible for full "
            "replacement or refund if delivered past their expiry date or with "
            "broken cold chain (warm on arrival).\n\n"
            "Fruits and vegetables can be returned if they show visible signs of "
            "damage, mould, or overripeness. Customers must submit a photograph "
            "within the app. Our quality team reviews and approves refunds within "
            "30 minutes during operating hours (6 AM – 12 AM)."
        ),
    },
    {
        "id": "return-policy-non-returnable",
        "source": "BlackStores Return Policy v2.1",
        "category": "return_policy",
        "content": (
            "Non-Returnable Items\n\n"
            "The following categories are not eligible for return once delivered:\n"
            "- Personal care items (opened/used)\n"
            "- Customised or bundled offer products\n"
            "- Gift cards and promotional vouchers\n"
            "- Items marked 'Final Sale' in the app\n\n"
            "Exceptions are made only when the product is defective, damaged during "
            "delivery, or incorrect (wrong item delivered). In such cases contact "
            "support within 24 hours."
        ),
    },

    # ── Delivery Zones & ETAs (3 docs) ──────────────────────────────────
    {
        "id": "delivery-zones-hyderabad",
        "source": "BlackStores Delivery SLA Document",
        "category": "delivery",
        "content": (
            "BlackStores Delivery Zones — Hyderabad\n\n"
            "BlackStores operates five dark stores across Hyderabad, each serving "
            "a 5 km delivery radius:\n\n"
            "1. DarkStore Madhapur — Serves: Madhapur, Hitech City, Jubilee Hills, "
            "Kavuri Hills, Durgam Cheruvu\n"
            "2. DarkStore Kondapur — Serves: Kondapur, Kothaguda, Masjid Banda, "
            "Botanical Garden\n"
            "3. DarkStore Gachibowli — Serves: Gachibowli, Nanakramguda, Financial "
            "District, Narsingi\n"
            "4. DarkStore Kukatpally — Serves: Kukatpally, KPHB, Bachupally, "
            "Miyapur, Chandanagar\n"
            "5. DarkStore Secunderabad — Serves: Secunderabad, Bowenpally, "
            "Trimulgherry, Alwal, Tarnaka"
        ),
    },
    {
        "id": "delivery-eta-standard",
        "source": "BlackStores Delivery SLA Document",
        "category": "delivery",
        "content": (
            "Delivery ETA — Standard & Express\n\n"
            "Standard Delivery: Orders are delivered within 10-15 minutes from "
            "order placement. This is the default delivery mode.\n\n"
            "Express Priority: Available for a ₹19 surcharge, guarantees delivery "
            "within 8 minutes. Express orders are picked and packed immediately "
            "and assigned to the nearest available rider.\n\n"
            "Scheduled Delivery: Customers can schedule delivery in 1-hour slots "
            "up to 24 hours in advance. Available for all zones.\n\n"
            "Operating Hours: 6:00 AM to 12:00 AM (midnight), 7 days a week."
        ),
    },
    {
        "id": "delivery-delays-policy",
        "source": "BlackStores Delivery SLA Document",
        "category": "delivery",
        "content": (
            "Late Delivery Compensation\n\n"
            "If a Standard Delivery exceeds 20 minutes, the customer automatically "
            "receives a ₹30 BlackStores coupon for their next order. If an Express "
            "Delivery exceeds 12 minutes, the ₹19 surcharge is refunded and a ₹50 "
            "coupon is issued.\n\n"
            "Common delay reasons: heavy rain, traffic congestion near IT corridor, "
            "high-demand slots (11 AM–1 PM, 6 PM–8 PM). Customers are notified "
            "in real-time via the app with updated ETA."
        ),
    },

    # ── Product Quality Guarantees (2 docs) ─────────────────────────────
    {
        "id": "quality-guarantee-freshness",
        "source": "BlackStores Quality Assurance Charter",
        "category": "quality",
        "content": (
            "Freshness Guarantee\n\n"
            "BlackStores guarantees that all perishable products have a minimum "
            "remaining shelf life at the time of delivery:\n"
            "- Milk & Curd: at least 3 days\n"
            "- Bread & Bakery: at least 2 days\n"
            "- Fruits & Vegetables: harvested within last 48 hours\n"
            "- Cheese & Butter: at least 30 days\n\n"
            "Products failing this guarantee are eligible for instant replacement "
            "at no additional charge. Our dark stores maintain cold chain "
            "temperatures between 2°C and 8°C for dairy and 10°C-15°C for produce."
        ),
    },
    {
        "id": "quality-guarantee-packaging",
        "source": "BlackStores Quality Assurance Charter",
        "category": "quality",
        "content": (
            "Packaging & Handling Standards\n\n"
            "All orders are packed in insulated, food-grade bags. Fragile items "
            "(eggs, glass bottles, chips) are wrapped in bubble padding. Frozen "
            "items are packed with gel ice packs to maintain temperature during "
            "transit.\n\n"
            "Riders are trained to keep delivery bags upright and avoid stacking "
            "heavy items on fragile ones. Any item damaged during transit is "
            "eligible for immediate replacement."
        ),
    },

    # ── Warehouse Operations SOPs (4 docs) ──────────────────────────────
    {
        "id": "sop-receiving-inventory",
        "source": "BlackStores Warehouse SOP Manual",
        "category": "internal",
        "content": (
            "SOP: Receiving Inventory at Dark Store\n\n"
            "1. Verify delivery truck documents (invoice, batch numbers, quantities).\n"
            "2. Check temperature log for cold chain items (reject if log shows "
            "any break above 10°C for dairy).\n"
            "3. Count all cases and match against Purchase Order.\n"
            "4. Inspect for damaged cases — log damages in the system immediately.\n"
            "5. Scan each item barcode into the WMS (Warehouse Management System).\n"
            "6. Place perishables in cold storage within 10 minutes of unloading.\n"
            "7. Update inventory counts in the BlackStores system.\n"
            "8. File signed GRN (Goods Receipt Note) with shift supervisor."
        ),
    },
    {
        "id": "sop-order-picking",
        "source": "BlackStores Warehouse SOP Manual",
        "category": "internal",
        "content": (
            "SOP: Order Picking & Packing\n\n"
            "Target: Complete pick-and-pack within 3 minutes per order.\n\n"
            "1. Receive order on handheld scanner.\n"
            "2. Follow optimised pick path displayed on screen (zone-based).\n"
            "3. Pick items in sequence: ambient → chilled → frozen.\n"
            "4. Verify each item barcode against order.\n"
            "5. Check expiry dates — never pick items expiring within 24 hours.\n"
            "6. Place items in correct bag: insulated bag for chilled/frozen, "
            "standard bag for ambient.\n"
            "7. Seal bag with order QR sticker.\n"
            "8. Place on dispatch rack assigned to rider zone."
        ),
    },
    {
        "id": "sop-anomaly-response",
        "source": "BlackStores Warehouse SOP Manual",
        "category": "internal",
        "content": (
            "SOP: Anomaly & Shrinkage Response\n\n"
            "When the AI anomaly system flags an alert:\n\n"
            "CRITICAL alerts (stock-out risk, suspected theft):\n"
            "- Immediately notify shift supervisor and area manager.\n"
            "- Conduct physical count of flagged SKUs within 30 minutes.\n"
            "- Lock affected zone in WMS until resolved.\n"
            "- File incident report with photos.\n\n"
            "MEDIUM alerts (demand spike, forecast deviation):\n"
            "- Review during next shift handover meeting.\n"
            "- Adjust reorder quantities if pattern persists 3+ days.\n\n"
            "LOW alerts (minor variance):\n"
            "- Log for monthly review. No immediate action required."
        ),
    },
    {
        "id": "sop-expiry-management",
        "source": "BlackStores Warehouse SOP Manual",
        "category": "internal",
        "content": (
            "SOP: Expiry Date Management\n\n"
            "Daily expiry sweep (performed at 6 AM before store opens):\n\n"
            "1. Run expiry report from WMS — lists all items expiring in 3 days.\n"
            "2. Physically verify flagged items on shelves.\n"
            "3. Items expiring today: remove from shelves immediately. Log as waste.\n"
            "4. Items expiring tomorrow: move to 'Quick Sale' zone with 30% discount.\n"
            "5. Items expiring in 2-3 days: mark with yellow 'Use Soon' sticker.\n"
            "6. Update inventory system with removals.\n"
            "7. Supervisor signs off on daily expiry log.\n\n"
            "FIFO (First In, First Out) must be followed for all restocking."
        ),
    },

    # ── Subscription & Offers FAQ (3 docs) ──────────────────────────────
    {
        "id": "subscription-blackpass",
        "source": "BlackStores Subscription FAQ",
        "category": "offers",
        "content": (
            "BlackPass Subscription\n\n"
            "BlackPass is BlackStores' premium subscription at ₹99/month:\n\n"
            "Benefits:\n"
            "- Free delivery on all orders (no minimum order value)\n"
            "- 5% extra discount on all products\n"
            "- Priority order picking (orders picked first)\n"
            "- Exclusive access to flash sales (every Friday)\n"
            "- Free Express delivery upgrade (worth ₹19 per order)\n\n"
            "Cancel anytime from the app. No refunds for partial months. "
            "Auto-renews monthly unless cancelled."
        ),
    },
    {
        "id": "offers-daily-deals",
        "source": "BlackStores Offers Guide",
        "category": "offers",
        "content": (
            "Daily Deals & Promotions\n\n"
            "BlackStores runs category-specific deals every day:\n"
            "- Monday: Dairy Day — 10% off all dairy products\n"
            "- Tuesday: Snack Attack — Buy 2 Get 1 free on snacks\n"
            "- Wednesday: Fresh Wednesday — 15% off fruits & vegetables\n"
            "- Thursday: Personal Care Day — 20% off personal care range\n"
            "- Friday: BlackPass Flash Sale — exclusive to subscribers\n"
            "- Saturday & Sunday: Weekend Basket — flat ₹50 off on orders above ₹499\n\n"
            "All deals are applied automatically at checkout. Deals cannot be combined "
            "with other promo codes."
        ),
    },
    {
        "id": "offers-referral-program",
        "source": "BlackStores Offers Guide",
        "category": "offers",
        "content": (
            "Referral Program\n\n"
            "Share your referral code with friends and both of you earn rewards:\n"
            "- You (referrer): ₹100 BlackStores credit after friend's first order\n"
            "- Friend (referee): ₹75 off their first order (min order ₹299)\n\n"
            "Find your referral code in App → Profile → Refer & Earn.\n"
            "There is no limit on the number of referrals. Credits expire after "
            "90 days. Referral credits cannot be withdrawn as cash — they can "
            "only be used for BlackStores orders."
        ),
    },
]


# ---------------------------------------------------------------------------
# Seed Script
# ---------------------------------------------------------------------------

def seed_knowledge_base() -> None:
    """Embed all knowledge docs and upsert to Azure AI Search."""
    logger.info("=== Seeding BlackStores Knowledge Base ===")

    # Initialise clients
    embedding_client = EmbeddingClient()
    search_client = AzureSearchClient(embedding_client=embedding_client)

    # Ensure index exists
    if not search_client.create_index_if_not_exists():
        logger.error("Failed to create or verify search index. Aborting seed.")
        return

    # Prepare documents (chunk + embed)
    logger.info("Preparing %d documents...", len(KNOWLEDGE_DOCS))
    prepared = embedding_client.prepare_documents(KNOWLEDGE_DOCS)

    if not prepared:
        logger.error("No documents prepared. Aborting seed.")
        return

    # Upsert to index
    indexed = search_client.upsert_documents(prepared)
    logger.info(
        "=== Seeding Complete: %d / %d chunks indexed ===",
        indexed, len(prepared),
    )


if __name__ == "__main__":
    seed_knowledge_base()
