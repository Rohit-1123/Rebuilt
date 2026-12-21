"""Plans. "simulated" changes the plan with no payment; "stripe" uses Stripe Checkout with test keys only."""
import json
import logging
import uuid

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current_user, owner
from ..config import settings
from ..db import get_db
from ..models import Organisation, User
from ..schemas import BillingOut, PlanChoice, Redirect
from ..services import audit, plans

log = logging.getLogger(__name__)
router = APIRouter(prefix="/billing")


def key() -> str:
    value = settings().stripe_secret_key
    if not value.startswith(("sk_test_", "rk_test_")):
        raise HTTPException(503, "Payments need a Stripe test-mode key. Live keys are not accepted yet.")
    return value


def price_of(plan: str) -> str:
    return {"pro": settings().stripe_price_pro, "business": settings().stripe_price_business}.get(plan, "")


@router.get("", response_model=BillingOut)
def billing(user: User = Depends(current_user), db: Session = Depends(get_db)):
    org = db.get(Organisation, user.org_id)
    return BillingOut(mode=settings().billing, plan=org.plan, plans=plans.PLANS,
                      usage=plans.usage(db, user.org_id), has_subscription=bool(org.stripe_subscription_id))


@router.post("/checkout", response_model=Redirect)
def checkout(body: PlanChoice, user: User = Depends(owner), db: Session = Depends(get_db)):
    org = db.get(Organisation, user.org_id)
    if settings().billing == "simulated":
        org.plan = body.plan
        audit.record(db, user, "billing.simulated_change", plan=body.plan)
        db.commit()
        return Redirect(url=None)
    if settings().billing != "stripe":
        raise HTTPException(503, "Payments are not set up.")
    if org.stripe_subscription_id:
        raise HTTPException(409, "Use Manage subscription to change an existing subscription.")
    if not price_of(body.plan):
        raise HTTPException(422, "That plan cannot be bought.")
    tag = {"org_id": str(org.org_id)}
    session = stripe.checkout.Session.create(
        api_key=key(), mode="subscription", line_items=[{"price": price_of(body.plan), "quantity": 1}],
        success_url=f"{settings().web_url}/billing?paid=1", cancel_url=f"{settings().web_url}/billing",
        client_reference_id=str(org.org_id), metadata=tag, subscription_data={"metadata": tag},
        **({"customer": org.stripe_customer_id} if org.stripe_customer_id else {"customer_email": user.email}))
    audit.record(db, user, "billing.checkout_started", plan=body.plan)
    db.commit()
    return Redirect(url=session.url)


@router.post("/portal", response_model=Redirect)
def portal(user: User = Depends(owner), db: Session = Depends(get_db)):
    org = db.get(Organisation, user.org_id)
    if settings().billing != "stripe" or not org.stripe_customer_id:
        raise HTTPException(409, "There is no subscription to manage.")
    session = stripe.billing_portal.Session.create(api_key=key(), customer=org.stripe_customer_id,
                                                   return_url=f"{settings().web_url}/billing")
    return Redirect(url=session.url)


@router.post("/webhook", status_code=204)
async def webhook(request: Request, db: Session = Depends(get_db)):
    """Called by Stripe, not by a signed-in user: trusted only if the signature checks out."""
    payload = await request.body()
    if settings().billing != "stripe" or not settings().stripe_webhook_secret:
        raise HTTPException(404, "Not found.")
    try:
        stripe.Webhook.construct_event(payload, request.headers.get("stripe-signature", ""),
                                       settings().stripe_webhook_secret)
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(400, "Bad signature.")
    event = json.loads(payload)
    if event.get("livemode"):
        raise HTTPException(400, "Live events are not accepted.")
    apply(db, event["type"], event["data"]["object"])


def apply(db: Session, kind: str, obj: dict) -> None:
    if not kind.startswith("customer.subscription."):
        return  # the subscription events carry the price and status, so they are the only source of truth
    org_id = (obj.get("metadata") or {}).get("org_id")
    org = org_id and db.scalar(select(Organisation).where(Organisation.org_id == uuid.UUID(org_id))
                               .with_for_update())
    if not org:
        log.warning("subscription %s has no known organisation", obj.get("id"))
        return
    active = kind != "customer.subscription.deleted" and obj.get("status") in ("active", "trialing")
    if not active and org.stripe_subscription_id not in (None, obj["id"]):
        return  # an old subscription ending must not cancel the current one
    prices = {price_of(p): p for p in ("pro", "business") if price_of(p)}
    bought = next((prices[i["price"]["id"]] for i in obj["items"]["data"] if i["price"]["id"] in prices), None)
    org.plan = bought if active and bought else "free"
    org.stripe_customer_id = obj.get("customer")
    org.stripe_subscription_id = obj["id"] if active else None
    db.commit()
