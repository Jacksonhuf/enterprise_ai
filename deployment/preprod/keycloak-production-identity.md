# Keycloak Pre-Production Identity Persistence and Admin Boundary

## MySQL

Keycloak uses the independently granted `keycloak` MySQL database through the
`keycloak_app` account. Credentials are stored in `/etc/keycloak/db.env`, which
is loaded by the systemd drop-in `/etc/systemd/system/keycloak.service.d/db.conf`.

The MySQL JDBC driver is deployed as:

```text
/opt/keycloak/providers/mysql-connector-j.jar
```

The database contains the `master` and `cognara` realms. Realm migration is
performed from a `kc.sh export --realm cognara --users same_file` artifact and
must be verified by checking realm/client/user counts and a real OIDC login
after restart.

## Admin Gateway

Keycloak listens only on:

```text
127.0.0.1:18085
```

`keycloak-admin-gateway.service` listens on `127.0.0.1:8085`, proxies normal
OIDC routes to Keycloak, and returns 404 for every `/admin` path. Cloudflare
Tunnel continues to route `idp.bennusoar.com` to the gateway.

Administrators use an SSH tunnel:

```bash
ssh -L 18085:127.0.0.1:18085 root@<host>
```

Then open:

```text
http://127.0.0.1:18085/admin/master/console/
```

The public endpoint must always return:

```text
https://idp.bennusoar.com/admin/... -> 404
https://idp.bennusoar.com/realms/cognara/... -> 200
```

## Rollback

The migration transaction keeps the pre-migration H2 database, Keycloak
configuration and environment files in a root-only backup directory. To return
to the previous H2 runtime:

1. Stop `cognara-weknora`, `keycloak-admin-gateway` and `keycloak`.
2. Restore the backed-up `keycloak.conf`, `/etc/keycloak` and `data/h2`.
3. Restore `http-port=8085`, rebuild the optimized Keycloak image, and start
   Keycloak.
4. Remove or disable the gateway and start `cognara-weknora` and
   `cloudflared`.

The MySQL database can remain in place for forensic inspection until rollback
is accepted.
