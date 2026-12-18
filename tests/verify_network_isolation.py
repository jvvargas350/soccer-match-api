"""Verify the CI container's network boundary before loading pytest guards."""

import socket

from psycopg.pq import ConnStatus, PGconn


def main() -> None:
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Test container must have only a loopback interface.")

    # A numeric TEST-NET address avoids DNS and cannot reach a database from
    # the isolated namespace. Exercise both libpq entry points without patches.
    conninfo = b"hostaddr=192.0.2.1 port=5432 dbname=isolation_probe connect_timeout=2"
    for connect in (PGconn.connect, PGconn.connect_start):
        connection = connect(conninfo)
        try:
            if connection.status != ConnStatus.BAD:
                raise RuntimeError("Native PostgreSQL egress was not blocked immediately.")
        finally:
            connection.finish()

    print("Network namespace verified. Native libpq egress blocked.", flush=True)


if __name__ == "__main__":
    main()
