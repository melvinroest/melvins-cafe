from db import get_connection


def q_log_scrape_session(domain, ip, vpn_config, started_at, ended_at, requests_made, jobs_found, outcome):
    """Log a scrape session to the database."""
    conn = get_connection()
    conn.execute("""
        INSERT INTO scrape_sessions (domain, ip, vpn_config, started_at, ended_at, requests_made, jobs_found, outcome)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (domain, ip, vpn_config, started_at, ended_at, requests_made, jobs_found, outcome))
    conn.commit()
    conn.close()
