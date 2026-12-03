from fastapi import Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session


class PageParams:
    def __init__(
        self,
        limit: int = Query(50, ge=1, le=200, description="rows per page (max 200)"),
        offset: int = Query(0, ge=0, description="rows to skip"),
    ):
        self.limit, self.offset = limit, offset


PageDep = Depends(PageParams)


def paginate(db: Session, stmt, page: PageParams) -> dict:
    total = db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()
    rows = db.execute(stmt.limit(page.limit).offset(page.offset)).scalars().unique().all()
    return {"items": rows, "total": total, "limit": page.limit, "offset": page.offset}
