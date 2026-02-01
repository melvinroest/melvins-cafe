from .client import connection, execute


def save(
    *, domain, ip, vpn_config, started_at, ended_at, requests_made, jobs_found, outcome
):
    """Save a scrape session to the database."""
    execute(
        """
        INSERT INTO scrape_sessions (domain, ip, vpn_config, started_at, ended_at, requests_made, jobs_found, outcome)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """,
        (
            domain,
            ip,
            vpn_config,
            started_at,
            ended_at,
            requests_made,
            jobs_found,
            outcome,
        ),
    )


def get_latest_session_times():
    """Return latest started_at and ended_at per VPN config."""
    with connection() as conn:
        cursor = conn.execute(
            """
            SELECT vpn_config, MAX(started_at), MAX(ended_at)
            FROM scrape_sessions
            WHERE vpn_config IS NOT NULL
            GROUP BY vpn_config
        """
        )
        return {
            row[0]: {"last_started_at": row[1], "last_ended_at": row[2]}
            for row in cursor.fetchall()
            if row[0]
        }


# TODO: need to create it for jobdetails here as well
