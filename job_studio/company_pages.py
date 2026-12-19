"""Bounded directory reads. Never rebuild a workspace-wide activity table per page."""

# Slices are selected before reading contact data, event history and job links.
# CROSS JOIN keeps the small set of company IDs on the outside of index lookups.
_PAGE = """
WITH {filter_cte}
page AS (
    SELECT c.id, c.identity, {rank} AS rating
    FROM {candidates} c
    {visible}
    ORDER BY {order} c.identity LIMIT :limit OFFSET :offset
),
members(root, member) AS (
    SELECT id,id FROM page
    UNION ALL
    SELECT p.id,a.alias FROM page p CROSS JOIN company_alias a WHERE a.target=p.id
),
activity AS (
    SELECT m.root, max(e.id) AS revision,
        max(e.state IN ('contacted','replied','interview','offer','rejected')) AS contacted
    FROM members m CROSS JOIN outreach_events e
    WHERE e.owner=:owner AND e.company=m.member GROUP BY m.root
),
links AS (
    SELECT m.root,s.applied FROM members m CROSS JOIN outreach_sources s
    WHERE s.company=m.member AND NOT EXISTS (
        SELECT 1 FROM company_split x WHERE x.job_id=s.job_id)
    UNION ALL
    SELECT m.root,s.applied FROM members m CROSS JOIN company_split x
    CROSS JOIN outreach_sources s WHERE x.target=m.member AND s.job_id=x.job_id
),
counts AS (
    SELECT root,count(*) AS jobs,sum(applied) AS applied FROM links GROUP BY root
)
SELECT totals.total, c.id, {fields}, coalesce(e.state,'new') AS state,
       coalesce(a.revision,0) AS revision,coalesce(a.contacted,0) AS contacted,
       coalesce(n.jobs,0) AS jobs, CASE WHEN :owner=1 THEN coalesce(n.applied,0) ELSE 0 END AS applied
FROM (SELECT {total} AS total) totals
LEFT JOIN page p ON 1
LEFT JOIN outreach_companies c ON c.id=p.id
LEFT JOIN activity a ON a.root=p.id
LEFT JOIN outreach_events e ON e.id=a.revision
LEFT JOIN counts n ON n.root=p.id
ORDER BY p.rating DESC,p.identity
"""

_VISIBLE = "WHERE c.id NOT IN (SELECT alias FROM company_alias)"
_NAME = """ AND (instr(c.identity,:query) OR EXISTS (
    SELECT 1 FROM company_alias a JOIN outreach_companies x ON x.id=a.alias
    WHERE a.target=c.id AND instr(x.identity,:query)))"""
_STATE = """ AND coalesce((SELECT state FROM outreach_events WHERE id=(
    SELECT max(id) FROM outreach_events WHERE owner=:owner AND company IN (
        SELECT c.id UNION ALL SELECT alias FROM company_alias WHERE target=c.id
    ))),'new')=:state"""


def page(db, owner, query, state, offset, limit, scores, compact):
    # The unfiltered count uses SQLite's fast count on both tables. Aliases are
    # unique, and cannot be removed by undo while identity history exists.
    cte, candidates, visible = "", "outreach_companies", _VISIBLE
    total = "(SELECT count(*) FROM outreach_companies) - (SELECT count(*) FROM company_alias)"
    if query or state:
        predicate = _VISIBLE + (_NAME if query else "") + (_STATE if state else "")
        cte = f"filtered AS (SELECT c.id,c.identity FROM outreach_companies c {predicate}),"
        candidates, visible, total = "filtered", "", "(SELECT count(*) FROM filtered)"
    fields = "substr(c.name,1,120) name" if compact else "c.name,c.website,c.checked"
    fields += ",json_array_length(c.contacts) contacts"
    ranked = scores is not None
    sql = _PAGE.format(filter_cte=cte, candidates=candidates, visible=visible, total=total,
                       fields=fields, rank="company_rating(c.id)" if ranked else "0",
                       order="rating DESC," if ranked else "")
    if ranked:
        # Keep scores in the existing map instead of inserting one row per employer.
        db.create_function("company_rating", 1, lambda cid: scores.get(cid, {}).get("score", 0))
    try:
        rows = db.execute(sql, dict(owner=owner, query=query, state=state,
                                    limit=limit, offset=offset)).fetchall()
    finally:
        if ranked:
            db.create_function("company_rating", 1, None)
    # The outer join supplies a total even for an offset past the last company.
    items = [dict(row) for row in rows if row["id"] is not None]
    for item in items:
        del item["total"]
    return rows[0]["total"], items
