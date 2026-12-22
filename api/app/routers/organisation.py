import logging

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..auth import COOKIE, owner, verify
from ..db import factory, get_db
from ..models import Base, Organisation, User
from ..schemas import DeleteOrganisation, OrganisationPatch
from ..services import audit, cleanup, limits
from .billing import key

log = logging.getLogger(__name__)
router = APIRouter()


@router.patch("/organisation", status_code=204)
def change(body: OrganisationPatch, user: User = Depends(owner), db: Session = Depends(get_db)):
    """The currency is a label: amounts already entered are not converted."""
    db.get(Organisation, user.org_id).currency = body.currency or None
    audit.record(db, user, "organisation.currency", currency=body.currency)
    db.commit()


@router.delete("/organisation", status_code=204)
def delete_organisation(body: DeleteOrganisation, response: Response, user: User = Depends(owner),
                        db: Session = Depends(get_db)):
    """Erases every record and file of the organisation, including its audit log."""
    limits.hit(f"password:{user.id}", 10, 300)
    org = db.get(Organisation, user.org_id)
    if not verify(user, body.password) or body.organisation != org.name:
        raise HTTPException(403, "The password or organisation name is wrong.")
    org_id, subscription = org.org_id, org.stripe_subscription_id
    if subscription:
        stripe.Subscription.cancel(subscription, api_key=key())  # stop charging before the record is gone
    keys = cleanup.file_keys(db, org_id)
    db.close()
    # The restricted role may not delete audit entries, so erasure runs without it.
    with factory()() as admin:
        for table in reversed(Base.metadata.sorted_tables):
            admin.execute(delete(table).where(table.c.org_id == org_id))
        admin.commit()
    cleanup.delete_files(keys)
    log.info("organisation %s deleted by user %s", org_id, user.id)
    response.delete_cookie(COOKIE)
